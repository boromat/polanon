"""One case of PolAnon Desktop: the files and the text on the page, and the labels they share.

A case has one register of labels, for the text and the files alike, in the order the values first
appeared. It only grows: a label that was shown once stands for the same value until the case ends,
whatever is added, edited or removed, so an answer to a text copied earlier comes back right. A
value known anywhere in the case is masked everywhere in it. The register lives in memory alone. The
files lie in a temporary directory of the session, under names that say nothing, and go with it when
the session is closed.

The browser tool runs the same logic in Pyodide with the rules alone; what a method here returns has
the same shape as what its worker sends, so one interface serves both.
"""

from __future__ import annotations

import itertools
import logging
import re
import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any, TypeVar

import polanon
from polanon import (
    Allowlist,
    AnonymizationResult,
    Anonymizer,
    DenylistGuard,
    Guard,
    NerModelUnavailableError,
    default_guards,
    mask_known_values,
)
from polanon.docs import (
    MASKABLE_SUFFIXES,
    UnsupportedFileError,
    extract_text,
    mask_file,
    masked_name,
    ocr_available,
)
from polanon.docs.extract import IMAGE_SUFFIXES
from polanon.policy import LABEL_TO_ENTITY

logger = logging.getLogger(__name__)

_Result = TypeVar("_Result", bound=AnonymizationResult)

#: A token as PolAnon and a model write it: <OSOBA_1>, <OSOBA_1:celownik> for a name in another
#: case, <OSOBA_1:nazwisko> and <OSOBA_1:nazwisko:celownik> for the surname alone.
_TOKEN = re.compile(r"<[A-Z_]+_\d+(?::[a-ząćęłńóśźż]+){0,2}>")
#: The token alone, as the mapping names it, and its label.
_TOKEN_NAME = re.compile(r"<([A-Z_]+)_\d+")
_FILE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")

#: Characters of a masked file shown on the page; the file itself is whole.
PREVIEW_CHARS = 4000
#: Words a person may add to hide or to leave, and the longest of them.
MAX_TERMS = 200
MAX_TERM_CHARS = 200
MAX_FILES = 50
#: Characters masked at once. With the model PolAnon reads some 25 000 a second, so the longest text
#: takes about ten seconds and the longest file about a minute.
MAX_TEXT_CHARS = 200_000
MAX_FILE_CHARS = 1_000_000

#: The types an allowlist may release; see polanon.allowlist for why there are no others.
_NAME_TYPES = frozenset({"PERSON", "ORG", "LOCATION", "OTHER"})
#: Times the files are gone through when one of them brings values the others hold too.
_SETTLING_PASSES = 4
#: Masked once at the start, which loads the model.
_WARM_UP = "Spotkanie w Gdańsku."

#: Why a word named under "Don't hide this" stays hidden. The page has a sentence for each.
INVALID = "invalid"  # one character, or a label in place of a word
YOURS = "yours"  # on the person's own list of words to hide
IDENTIFIER = "identifier"  # a number, an address, an e-mail: never released
PERSON = "person"  # the name rules have evidence that this is somebody
PART = "part"  # only a piece of a longer hidden name
NOT_HIDDEN = "not_hidden"  # nothing hides it
STILL_HIDDEN = "still_hidden"  # any other reason the engine keeps it
TOO_MANY = "too_many"  # the list is full

#: What a masked copy adds to its name, so that nobody sends the original in its place.
_MASKED = {"pl": "zamaskowany", "en": "masked"}


class TooManyFilesError(ValueError):
    """Raised for a file past :data:`MAX_FILES`."""


class TextTooLongError(ValueError):
    """Raised for a text past :data:`MAX_TEXT_CHARS`."""


class SessionClosedError(RuntimeError):
    """Raised by a job that was still running, or came, when the case was closed."""


class Engine:
    """PolAnon's guards, loaded once for every case, and what this computer has for them."""

    def __init__(self, *, with_ner: bool = True) -> None:
        """Load the spaCy model when it is installed, or fall back to the rules alone.

        Args:
            with_ner: False leaves the model out even where it is installed.
        """
        self.ner = with_ner
        self.ocr = ocr_available()
        try:
            self._guards = self._load(with_ner=with_ner)
        except NerModelUnavailableError:
            logger.info("the spaCy model is not installed: masking with the rules alone")
            self.ner = False
            self._guards = self._load(with_ner=False)
        except Exception as exc:
            # A model that is there and does not load, such as one made for another spaCy.
            logger.warning("the spaCy model did not load (%s)", type(exc).__name__)
            self.ner = False
            self._guards = self._load(with_ner=False)
        self._rules = self._load(with_ner=False) if self.ner else self._guards

    @staticmethod
    def _load(*, with_ner: bool) -> list[Guard]:
        guards = default_guards(with_ner=with_ner)
        Anonymizer(guards).anonymize_sync(_WARM_UP)
        return guards

    @property
    def version(self) -> str:
        """The version of the polanon package that masks."""
        return polanon.__version__

    def anonymizer(
        self, hidden: Iterable[str], kept: Iterable[str], *, with_ner: bool = True
    ) -> Anonymizer:
        """An anonymizer that also hides `hidden` and leaves the names in `kept`.

        Without the model it is for names of files: two or three words are no sentence, and what
        the model takes for a name there would be masked in every document of the case.
        """
        denylist = DenylistGuard(list(hidden))
        given = self._guards if with_ner else self._rules
        guards = [denylist if isinstance(g, DenylistGuard) else g for g in given]
        return Anonymizer(guards, allowlist=list(kept))


@dataclass
class _File:
    """A file of the case and what masking made of it."""

    name: str
    source: Path | None = None
    target: Path | None = None
    out: str = ""
    error: str = ""
    original: str = ""
    masked: str = ""
    #: The version of the register this file was last masked, or looked through, with.
    seen: int = -1
    #: The stem of its name with the labels, "Umowa <OSOBA_1>".
    masked_stem: str = ""
    #: What was masked, and under which name, when the person last took the copy.
    taken: tuple[str, str] | None = None


class _Register:
    """Every label of the case with its value, and which of the values are masked at present.

    A label is never given to a second value. A value that is no longer masked, such as a word
    taken off the person's list, keeps its label: the engine is told the label stands for itself,
    which is how it reserves one, and the value gets the same label should it be found again.
    """

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self._retired: set[str] = set()
        #: Goes up with each change of what is masked.
        self.version = 0

    def active(self, allowed: Allowlist | None, back: Iterable[str] = ()) -> dict[str, str]:
        """The mapping to mask with, without the names `allowed` leaves, except those in `back`."""
        returned = set(back)
        return {
            token: token if self._resting(token, value, allowed, returned) else value
            for token, value in self.values.items()
            # A surname's label belongs to its person's, which reserves the number.
            if _base(token) == token or not self._resting(token, value, allowed, returned)
        }

    def _resting(self, token: str, value: str, allowed: Allowlist | None, back: set[str]) -> bool:
        base = _base(token)
        if token in back or base in back:
            return False
        if token in self._retired or base in self._retired:
            return True
        return allowed is not None and (
            allowed.allows(value) or allowed.allows(self.values.get(base, value))
        )

    def known_again(self, mapping: dict[str, str], given: dict[str, str]) -> set[str]:
        """The resting labels whose values masking just found again and gave new ones."""
        fresh = {
            (_label(token), _folded(value))
            for token, value in mapping.items()
            if token not in given and value != token
        }
        return {
            token
            for token, value in self.values.items()
            if ":" not in token
            and given[token] == token
            and value != token
            and (_label(token), _folded(value)) in fresh
        }

    def take(self, mapping: dict[str, str], back: Iterable[str]) -> None:
        """Take over the labels masking added."""
        returned = {token for token in back if token in self._retired}
        added = {token: value for token, value in mapping.items() if token not in self.values}
        self._retired -= returned
        self.values.update(added)
        if returned or added:
            self.version += 1

    def retire(self, tokens: Iterable[str]) -> None:
        """Stop masking the values of these labels, unless masking finds them by itself."""
        given = {token for token in tokens if token in self.values} - self._retired
        if given:
            self._retired |= given
            self.version += 1


class Session:
    """The files, the text and the words of one case. Its methods may be called from any thread."""

    def __init__(self, engine: Engine, parent: Path | None = None, language: str = "pl") -> None:
        """Start an empty case with a temporary directory of its own.

        Args:
            engine: masks.
            parent: where the directory is made, the system's temporary files by default.
            language: "pl" or "en", for the word a masked copy adds to its name.
        """
        self._engine = engine
        self._lock = threading.RLock()
        self._closed = threading.Event()
        self.folder = Path(tempfile.mkdtemp(prefix="polanon-desktop-case-", dir=parent))
        self._mark = _MASKED["en" if language == "en" else "pl"]
        self._uploads = itertools.count(1)
        self._hidden: list[str] = []
        self._kept: list[str] = []
        self._set_anonymizers()
        # A dict keeps the order the files were added in.
        self._files: dict[str, _File] = {}
        self._register = _Register()
        self._text = ""
        self._masked = ""

    def _set_anonymizers(self) -> None:
        self._allowed = Allowlist(self._kept) if self._kept else None
        self._anonymizer = self._engine.anonymizer(self._hidden, self._kept)
        self._for_names = self._engine.anonymizer(self._hidden, self._kept, with_ner=False)

    def __enter__(self) -> Session:
        """Return the session itself."""
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the session."""
        self.close()

    def close(self) -> None:
        """Delete the temporary directory and forget the case. A second call does nothing.

        It does not wait for a job that is masking: that one finds its directory gone, can write
        nothing any more, and ends with :class:`SessionClosedError`.
        """
        self._closed.set()
        # Windows does not delete an open file, and a virus scanner may hold one a moment.
        for _ in range(50):
            shutil.rmtree(self.folder, ignore_errors=True)
            if not self.folder.exists():
                break
            time.sleep(0.1)
        else:
            logger.warning("a temporary directory could not be deleted: %s", self.folder)
        if self._lock.acquire(blocking=False):
            try:
                self._files.clear()
                self._register, self._text, self._masked = _Register(), "", ""
            finally:
                self._lock.release()

    def _check_open(self) -> None:
        if self._closed.is_set():
            raise SessionClosedError

    # ---------- Masking with the one register ----------

    def _with_register(self, run: Callable[[dict[str, str]], _Result]) -> _Result:
        """Mask with the register's labels, and take the new ones into it.

        A value that rested and was found again would get a second label. It is masked once more
        with its own.
        """
        back: set[str] = set()
        while True:
            self._check_open()
            given = self._register.active(self._allowed, back)
            result = run(given)
            again = self._register.known_again(result.mapping, given) - back
            if not again:
                self._check_open()
                self._register.take(result.mapping, back)
                return result
            back |= again

    def _in_use(self) -> dict[str, str]:
        """The labels that stand in the text, the files and their names, with their values."""
        shown = [self._masked]
        for record in self._files.values():
            shown += [record.masked, record.masked_stem]
        used = {f"{m.group()}>" for text in shown for m in _TOKEN_NAME.finditer(text)}
        return {
            token: value
            for token, value in self._register.values.items()
            if token in used and value != token
        }

    # ---------- Text ----------

    def mask(self, text: str) -> dict[str, Any]:
        """Mask `text` and return it with the labels in use, for the table.

        `still` names the words the person asked to leave that this text hides all the same.
        `settle` says that it gave away a value a file may hold: :meth:`settle` masks those again.

        Raises:
            TextTooLongError: for more than :data:`MAX_TEXT_CHARS`.
        """
        with self._lock:
            if len(text) > MAX_TEXT_CHARS:
                raise TextTooLongError
            before = self._tokens_in(self._masked)
            result = self._with_register(lambda m: self._anonymizer.anonymize_sync(text, m))
            self._text, self._masked = text, result.anonymized
            self._forget_what_was_being_typed(before)
            mapping = self._in_use()
            still = []
            for word in self._kept:
                tokens = _tokens_for(Allowlist([word]), mapping)
                if tokens:
                    still.append({"word": word, "reason": _reason(tokens)})
            settle = any(self._stale(record) for record in self._files.values())
            return {
                "masked": result.anonymized,
                "mapping": mapping,
                "still": still,
                "settle": settle,
            }

    def _tokens_in(self, masked: str) -> set[str]:
        return {f"{match.group()}>" for match in _TOKEN_NAME.finditer(masked)}

    def _forget_what_was_being_typed(self, before: set[str]) -> None:
        """Stop masking the beginnings of a value the person was still typing.

        The page masks as they type, so "Anna Nowa" was a name for a moment. Its label stays its
        own, but "Nowa" is not a name to look for in every file. A value a file holds stays.
        """
        values = self._register.values
        now = self._tokens_in(self._masked)
        elsewhere = {
            token
            for record in self._files.values()
            for token in self._tokens_in(record.masked + record.masked_stem)
        }
        finished = [values[token].casefold() for token in now if token in values]
        self._register.retire(
            token
            for token in before - now - elsewhere
            if token in values
            and any(
                longer != values[token].casefold() and longer.startswith(values[token].casefold())
                for longer in finished
            )
        )

    def restore(self, text: str) -> list[list[str | None]]:
        """Put the real values back into an answer, as [text, token or None] segments.

        polanon restores each token itself, so the page can highlight what came back. Should the
        pieces ever disagree with restoring the whole text, the whole text wins, without highlights.
        """
        with self._lock:
            self._check_open()
            mapping = dict(self._register.values)
        whole = Anonymizer.restore(text, mapping)
        segments: list[list[str | None]] = []
        last = 0
        for match in _TOKEN.finditer(text):
            value = Anonymizer.restore(match.group(), mapping)
            if value == match.group():
                continue
            segments.append([text[last : match.start()], None])
            segments.append([value, match.group()])
            last = match.end()
        segments.append([text[last:], None])
        if "".join(piece or "" for piece, _ in segments) != whole:
            return [[whole, None]]
        return segments

    # ---------- Files ----------

    def upload_path(self) -> Path:
        """A new place in the session's directory to write a file to, before :meth:`add_file`."""
        self._check_open()
        return self.folder / f"upload-{next(self._uploads)}"

    def add_file(self, file_id: str, name: str, upload: Path) -> dict[str, Any]:
        """Take the file written at `upload` into the case under its own `name`, and mask it.

        The name is only ever shown: on disk the file is called after its number, so no name can
        lead out of the directory. A kind of file polanon does not mask is deleted at once.

        Raises:
            ValueError: for an id that is no id.
            TooManyFilesError: when the case is full.
        """
        with self._lock:
            self._check_open()
            _check_id(file_id)
            if file_id in self._files:
                self._drop(file_id)
            if len(self._files) >= MAX_FILES:
                upload.unlink(missing_ok=True)
                raise TooManyFilesError
            shown = _bare_name(name)
            suffix = Path(shown).suffix.lower()
            record = _File(shown)
            self._files[file_id] = record
            if suffix in MASKABLE_SUFFIXES:
                folder = self.folder / upload.name.replace("upload", "file")
                folder.mkdir()
                record.source = folder / f"source{suffix}"
                upload.replace(record.source)
                record.target = folder / masked_name(f"masked{suffix}")
                self._mask(record)
                self._settle()
            else:
                upload.unlink(missing_ok=True)
                record.error = "unsupported"
            return self.files()

    def remove_file(self, file_id: str) -> dict[str, Any]:
        """Forget a file and what was made of it. The labels stay as they are."""
        with self._lock:
            _check_id(file_id)
            if file_id in self._files:
                self._drop(file_id)
            return self.files()

    def masked_file(self, file_id: str) -> Path | None:
        """The masked copy of a file, up to date, or None when there is none."""
        with self._lock:
            self._check_open()
            self._settle()
            record = self._files.get(file_id)
            if record is None or record.error:
                return None
            record.taken = (record.masked, record.out)
            return record.target

    def settle(self) -> dict[str, Any]:
        """Mask again each file that holds a value found since, and return :meth:`files`."""
        return self.files()

    def files(self) -> dict[str, Any]:
        """The person's own words, and each file's name, masked name, count and preview."""
        with self._lock:
            self._check_open()
            self._settle()
            return {
                "terms": list(self._hidden),
                "kept": list(self._kept),
                "files": [
                    {
                        "id": file_id,
                        "name": record.name,
                        "out": "" if record.error else record.out,
                        "count": len({m.group() for m in _TOKEN_NAME.finditer(record.masked)}),
                        "preview": record.masked[:PREVIEW_CHARS],
                        "cut": len(record.masked) > PREVIEW_CHARS,
                        "error": record.error,
                        # The copy the person has is not the one this case has now.
                        "changed": record.taken is not None
                        and record.taken != (record.masked, record.out),
                    }
                    for file_id, record in self._files.items()
                ],
            }

    def _drop(self, file_id: str) -> None:
        record = self._files.pop(file_id)
        if record.source is not None:
            shutil.rmtree(record.source.parent, ignore_errors=True)

    def _mask(self, record: _File) -> None:
        """Mask one file and its name with the labels so far, and take over what they add."""
        source, target = record.source, record.target
        if source is None or target is None:
            return
        record.error = record.original = record.masked = ""
        try:
            if _has_too_much_text(source, ocr=self._engine.ocr):
                record.error = "too_much_text"
            else:
                result = self._with_register(
                    lambda mapping: mask_file(source, target, self._anonymizer, mapping)
                )
                record.original, record.masked = result.original, result.anonymized
        except SessionClosedError:
            raise
        except UnsupportedFileError as exc:
            # The reason is one of polanon's own words and never quotes the file.
            record.error = exc.reason
        except Exception as exc:
            # A parser's message can hold a piece of the document, so only its type is logged.
            self._check_open()  # its directory went while it was being masked
            logger.warning("a file could not be masked (%s)", type(exc).__name__)
            record.error = "failed"
        if record.error:
            target.unlink(missing_ok=True)
        self._name(record, target.suffix)
        record.seen = self._register.version

    def _name(self, record: _File, suffix: str) -> None:
        """Give the masked copy its name: the original's with the labels in it, and marked."""
        stem = _readable(Path(record.name).stem)
        masked = self._with_register(lambda m: self._for_names.anonymize_sync(stem, m)).anonymized
        # Nothing hidden: the name keeps its underscores.
        record.masked_stem = Path(record.name).stem if masked == stem else masked
        # A file name cannot hold "<", ">" or ":", so "<OSOBA_1:celownik>" is written OSOBA_1.
        plain = _TOKEN.sub(lambda m: m.group()[1:-1].split(":")[0], record.masked_stem)
        record.out = f"{plain} ({self._mark}){suffix}"

    def _stale(self, record: _File) -> bool:
        """Whether a file, or its name, holds a value the register got after it was masked."""
        if record.error or record.seen == self._register.version:
            return False
        known = self._register.active(self._allowed)
        if any(
            mask_known_values(text, known) != text
            for text in (record.masked, _stem_as_text(record.masked_stem))
        ):
            return True
        record.seen = self._register.version
        return False

    def _settle(self) -> None:
        """Mask again each file that holds a value only a later one, or the text, gave away."""
        for _ in range(_SETTLING_PASSES):
            stale = [record for record in self._files.values() if self._stale(record)]
            for record in stale:
                self._mask(record)
            if not stale:
                return

    def _mask_again(self) -> None:
        for record in self._files.values():
            self._mask(record)
        self._settle()

    # ---------- The person's own words ----------

    def set_terms(self, words: Iterable[object]) -> dict[str, Any]:
        """Replace the words to hide and mask the files again. Hiding wins over leaving.

        `dropped` lists the words past :data:`MAX_TERMS`, which are not hidden.
        """
        with self._lock:
            self._check_open()
            usable = [word for word in _cleaned(words) if _usable(word)]
            removed = [word for word in self._hidden if word not in usable[:MAX_TERMS]]
            self._hidden = usable[:MAX_TERMS]
            # Their labels rest, unless a rule or the model finds the word by itself.
            gone = {_folded(word) for word in removed}
            self._register.retire(
                [t for t, value in self._register.values.items() if _folded(value) in gone]
            )
            self._kept = [word for word in self._kept if not self._is_hidden_by_hand(word)]
            self._set_anonymizers()
            self._mask_again()
            return {**self.files(), "dropped": usable[MAX_TERMS:]}

    def set_kept(self, words: Iterable[object]) -> dict[str, Any]:
        """Replace the words to leave as they are, and mask the files again.

        A word is taken only when that uncovers it. `refused` says why for each of the others: the
        engine's allowlist releases names a model read by mistake, never an identifier and never a
        person the name rules have evidence for.
        """
        with self._lock:
            self._check_open()
            wanted = _cleaned(words)
            kept = [word for word in self._kept if word in wanted]
            refused = []
            for word in wanted:
                if word in kept:
                    continue
                reason = TOO_MANY if len(kept) >= MAX_TERMS else self._refusal(word, kept)
                if reason:
                    refused.append({"word": word, "reason": reason})
                else:
                    kept.append(word)
            if kept != self._kept:
                self._kept = kept
                self._set_anonymizers()
                self._mask_again()
            return {**self.files(), "refused": refused}

    def _is_hidden_by_hand(self, word: str) -> bool:
        allowed = Allowlist([word])
        return any(allowed.allows(term) for term in self._hidden)

    def _refusal(self, word: str, kept: list[str]) -> str:
        """Why leaving `word` would uncover nothing, or "" when it uncovers it."""
        allowed = Allowlist([word])
        if not _usable(word) or not allowed:
            return INVALID
        if self._is_hidden_by_hand(word):
            return YOURS
        before = self._trial(kept)
        whole = _tokens_for(allowed, before)
        alone = self._tokens_alone(word, kept, before)
        if not whole and not alone:
            return _reason_for_a_part(word, before) or NOT_HIDDEN
        after = self._trial([*kept, word])
        left = _tokens_for(allowed, after) | self._tokens_alone(word, [*kept, word], after)
        if left:
            return _reason(left)
        return "" if whole else _reason_for_a_part(word, after)

    def _trial(self, kept: list[str]) -> dict[str, str]:
        """The labels the case would show if it left `kept`; nothing is written or remembered."""
        anonymizer = self._engine.anonymizer(self._hidden, kept)
        mapping = self._register.active(Allowlist(kept) if kept else None)
        used: set[str] = set()
        for text in [*(r.original for r in self._files.values() if not r.error), self._text]:
            self._check_open()
            result = anonymizer.anonymize_sync(text, mapping)
            mapping = dict(result.mapping)
            used |= self._tokens_in(result.anonymized)
        return {token: mapping[token] for token in mapping if _base(token) in used}

    def _tokens_alone(self, word: str, kept: list[str], mapping: dict[str, str]) -> set[str]:
        """The tokens `word` becomes by itself: a form the mapping has under another one."""
        anonymizer = self._engine.anonymizer(self._hidden, kept)
        masked = anonymizer.anonymize_sync(word, mapping).anonymized
        return {match.group() for match in _TOKEN.finditer(masked)}


def _base(token: str) -> str:
    """<OSOBA_1> for <OSOBA_1:nazwisko:celownik>."""
    return f"{token.partition(':')[0]}>" if ":" in token else token


def _label(token: str) -> str:
    return token[1:].rpartition("_")[0]


def _folded(value: str) -> str:
    return " ".join(value.split()).casefold()


def _readable(stem: str) -> str:
    """A file's name as words: in "Umowa_Jan-Kowalski" no rule sees the name through the marks."""
    return re.sub(r"(?<=[^\W\d_])[-.](?=[^\W\d_])", " ", stem.replace("_", " "))


def _stem_as_text(stem: str) -> str:
    """The same for a name that may hold labels already; one that does was made readable before."""
    return stem if _TOKEN.search(stem) else _readable(stem)


def _has_too_much_text(source: Path, *, ocr: bool) -> bool:
    """Whether a file holds more text than is masked at once.

    How much a scan holds is known only once it is read, and reading it twice takes too long.
    """
    if source.suffix in IMAGE_SUFFIXES or (ocr and source.suffix == ".pdf"):
        return False
    if source.stat().st_size <= MAX_FILE_CHARS // 100:
        return False
    return len(extract_text(source, max_chars=MAX_FILE_CHARS + 1)) > MAX_FILE_CHARS


def _check_id(file_id: str) -> None:
    if not _FILE_ID.fullmatch(file_id):
        raise ValueError("no file id")


def _bare_name(name: str) -> str:
    """The last part of a file's name, whichever system's separators it came with, to be shown."""
    bare = name.replace("\\", "/").rsplit("/", 1)[-1]
    bare = "".join(char for char in bare if char.isprintable()).strip()
    return bare if bare.strip(".") else "plik"


def _cleaned(words: Iterable[object]) -> list[str]:
    """The words with single spaces, cut to length, each once."""
    cleaned = (" ".join(str(word).split())[:MAX_TERM_CHARS] for word in words)
    return list(dict.fromkeys(word for word in cleaned if word))


def _usable(word: str) -> bool:
    """A label is no word of the text, and one character would match half of it."""
    return len(word) >= 2 and not _TOKEN_NAME.search(word)


def _tokens_for(allowed: Allowlist, mapping: dict[str, str]) -> set[str]:
    return {token for token, value in mapping.items() if allowed.allows(value)}


def _types(tokens: Iterable[str]) -> set[str]:
    labels = (_TOKEN_NAME.match(token) for token in tokens)
    return {LABEL_TO_ENTITY.get(match.group(1), "") for match in labels if match}


def _reason(tokens: set[str]) -> str:
    types = _types(tokens)
    if types - _NAME_TYPES:
        return IDENTIFIER
    return PERSON if "PERSON" in types else STILL_HIDDEN


def _reason_for_a_part(word: str, mapping: dict[str, str]) -> str:
    """Why a word that is only a piece of hidden values stays, or "" when it is in none."""
    piece = re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.IGNORECASE)
    holders = {token for token, value in mapping.items() if piece.search(value)}
    if not holders:
        return ""
    return IDENTIFIER if _types(holders) - _NAME_TYPES else PART
