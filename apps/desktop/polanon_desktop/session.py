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
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any

import polanon
from polanon import (
    Allowlist,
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

from polanon_desktop.masker import (
    MAX_TERM_CHARS,
    TOKEN,
    TOO_MANY,
    Masker,
    readable,
    reason,
    restored_segments,
    tokens_for,
    tokens_in,
    usable,
)

logger = logging.getLogger(__name__)

_FILE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")

#: Characters of a masked file shown on the page; the file itself is whole.
PREVIEW_CHARS = 4000
#: Words a person may add to hide or to leave.
MAX_TERMS = 200
MAX_FILES = 50
#: Characters masked at once. With the model PolAnon reads some 25 000 a second, so the longest text
#: takes about ten seconds and the longest file about a minute.
MAX_TEXT_CHARS = 200_000
MAX_FILE_CHARS = 1_000_000

#: Times the files are gone through when one of them brings values the others hold too.
_SETTLING_PASSES = 4
#: Masked once at the start, which loads the model.
_WARM_UP = "Spotkanie w Gdańsku."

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
        self._masker = Masker(engine)
        # A dict keeps the order the files were added in.
        self._files: dict[str, _File] = {}
        self._text = ""
        self._masked = ""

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
                self._masker = Masker(self._engine)
                self._text = self._masked = ""
            finally:
                self._lock.release()

    def _check_open(self) -> None:
        if self._closed.is_set():
            raise SessionClosedError

    # ---------- Masking with the one register ----------

    def _in_use(self) -> dict[str, str]:
        """The labels that stand in the text, the files and their names, with their values."""
        shown = [self._masked]
        for record in self._files.values():
            shown += [record.masked, record.masked_stem]
        used = {token for text in shown for token in tokens_in(text)}
        return {
            token: value
            for token, value in self._masker.register.values.items()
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
            before = tokens_in(self._masked)
            masked = self._masker.mask(text, self._check_open)
            self._text, self._masked = text, masked
            self._forget_what_was_being_typed(before)
            mapping = self._in_use()
            still = []
            for word in self._masker.kept:
                tokens = tokens_for(Allowlist([word]), mapping)
                if tokens:
                    still.append({"word": word, "reason": reason(tokens)})
            settle = any(self._stale(record) for record in self._files.values())
            return {
                "masked": masked,
                "mapping": mapping,
                "still": still,
                "settle": settle,
            }

    def _forget_what_was_being_typed(self, before: set[str]) -> None:
        """Stop masking the beginnings of a value the person was still typing.

        The page masks as they type, so "Anna Nowa" was a name for a moment. Its label stays its
        own, but "Nowa" is not a name to look for in every file. A value a file holds stays.
        """
        values = self._masker.register.values
        now = tokens_in(self._masked)
        elsewhere = {
            token
            for record in self._files.values()
            for token in tokens_in(record.masked + record.masked_stem)
        }
        finished = [values[token].casefold() for token in now if token in values]
        self._masker.register.retire(
            token
            for token in before - now - elsewhere
            if token in values
            and any(
                longer != values[token].casefold() and longer.startswith(values[token].casefold())
                for longer in finished
            )
        )

    def restore(self, text: str) -> list[list[str | None]]:
        """Put the real values back into an answer, as [text, token or None] segments."""
        with self._lock:
            self._check_open()
            mapping = dict(self._masker.register.values)
        return restored_segments(text, mapping)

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
            shown = bare_name(name)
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
                "terms": list(self._masker.hidden),
                "kept": list(self._masker.kept),
                "files": [
                    {
                        "id": file_id,
                        "name": record.name,
                        "out": "" if record.error else record.out,
                        "count": len(tokens_in(record.masked)),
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
            if has_too_much_text(source, ocr=self._engine.ocr):
                record.error = "too_much_text"
            else:
                result = self._masker.with_register(
                    lambda mapping: mask_file(source, target, self._masker.anonymizer, mapping),
                    self._check_open,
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
        record.seen = self._masker.register.version

    def _name(self, record: _File, suffix: str) -> None:
        """Give the masked copy its name: the original's with the labels in it, and marked."""
        # Nothing hidden: the name keeps its underscores.
        record.masked_stem = self._masker.mask_name(Path(record.name).stem, self._check_open)
        # A file name cannot hold "<", ">" or ":", so "<OSOBA_1:celownik>" is written OSOBA_1.
        plain = TOKEN.sub(lambda m: m.group()[1:-1].split(":")[0], record.masked_stem)
        record.out = f"{plain} ({self._mark}){suffix}"

    def _stale(self, record: _File) -> bool:
        """Whether a file, or its name, holds a value the register got after it was masked."""
        if record.error or record.seen == self._masker.register.version:
            return False
        known = self._masker.active()
        if any(
            mask_known_values(text, known) != text
            for text in (record.masked, _stem_as_text(record.masked_stem))
        ):
            return True
        record.seen = self._masker.register.version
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
            wanted = [word for word in cleaned(words) if usable(word)]
            hidden = wanted[:MAX_TERMS]
            # Their labels rest, unless a rule or the model finds the word by itself.
            self._masker.retire_words(word for word in self._masker.hidden if word not in hidden)
            self._masker.set_words(hidden, self._masker.kept)
            kept = [w for w in self._masker.kept if not self._masker.is_hidden_by_hand(w)]
            self._masker.set_words(hidden, kept)
            self._mask_again()
            return {**self.files(), "dropped": wanted[MAX_TERMS:]}

    def set_kept(self, words: Iterable[object]) -> dict[str, Any]:
        """Replace the words to leave as they are, and mask the files again.

        A word is taken only when that uncovers it. `refused` says why for each of the others: the
        engine's allowlist releases names a model read by mistake, never an identifier and never a
        person the name rules have evidence for.
        """
        with self._lock:
            self._check_open()
            wanted = cleaned(words)
            kept = [word for word in self._masker.kept if word in wanted]
            refused = []
            for word in wanted:
                if word in kept:
                    continue
                why = TOO_MANY if len(kept) >= MAX_TERMS else self._refusal(word, kept)
                if why:
                    refused.append({"word": word, "reason": why})
                else:
                    kept.append(word)
            if kept != self._masker.kept:
                self._masker.set_words(self._masker.hidden, kept)
                self._mask_again()
            return {**self.files(), "refused": refused}

    def _refusal(self, word: str, kept: list[str]) -> str:
        """Why leaving `word` would uncover nothing in this case, or "" when it uncovers it."""
        texts = [*(r.original for r in self._files.values() if not r.error), self._text]
        return self._masker.refusal(word, kept, texts, self._check_open)


def _stem_as_text(stem: str) -> str:
    """The same for a name that may hold labels already; one that does was made readable before."""
    return stem if TOKEN.search(stem) else readable(stem)


def has_too_much_text(source: Path, *, ocr: bool) -> bool:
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


def bare_name(name: str) -> str:
    """The last part of a file's name, whichever system's separators it came with, to be shown."""
    bare = name.replace("\\", "/").rsplit("/", 1)[-1]
    bare = "".join(char for char in bare if char.isprintable()).strip()
    return bare if bare.strip(".") else "plik"


def cleaned(words: Iterable[object]) -> list[str]:
    """The words with single spaces, cut to length, each once."""
    shortened = (" ".join(str(word).split())[:MAX_TERM_CHARS] for word in words)
    return list(dict.fromkeys(word for word in shortened if word))
