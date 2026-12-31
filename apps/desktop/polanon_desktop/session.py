"""One case of PolAnon Desktop: the files and the text on the page, and the labels they share.

The files are masked first, in the order they were added, and the text typed on the page after them
with their mapping. A person therefore has one label in every file and in the text, and typing does
not mask the files again. The mapping lives in memory alone. The files lie in a temporary directory
of the session, under names that say nothing, and go with it when the session is closed.

The browser tool runs the same logic in Pyodide with the rules alone; what a method here returns has
the same shape as what its worker sends, so one interface serves both.
"""

from __future__ import annotations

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
    mask_file,
    masked_name,
    ocr_available,
)
from polanon.policy import LABEL_TO_ENTITY

logger = logging.getLogger(__name__)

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


class TooManyFilesError(ValueError):
    """Raised for a file past :data:`MAX_FILES`."""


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

    @staticmethod
    def _load(*, with_ner: bool) -> list[Guard]:
        guards = default_guards(with_ner=with_ner)
        Anonymizer(guards).anonymize_sync(_WARM_UP)
        return guards

    @property
    def version(self) -> str:
        """The version of the polanon package that masks."""
        return polanon.__version__

    def anonymizer(self, hidden: Iterable[str], kept: Iterable[str]) -> Anonymizer:
        """An anonymizer that also hides `hidden` and leaves the names in `kept`."""
        denylist = DenylistGuard(list(hidden))
        guards = [denylist if isinstance(g, DenylistGuard) else g for g in self._guards]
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
    #: Entries of the mapping this file was last masked, or looked through, with.
    seen: int = 0


class Session:
    """The files, the text and the words of one case. Its methods may be called from any thread."""

    def __init__(self, engine: Engine) -> None:
        """Start an empty case with a temporary directory of its own."""
        self._engine = engine
        self._lock = threading.RLock()
        self.folder = Path(tempfile.mkdtemp(prefix="polanon-desktop-"))
        self._uploads = 0
        self._hidden: list[str] = []
        self._kept: list[str] = []
        self._anonymizer = engine.anonymizer((), ())
        # A dict keeps the order the files were added in.
        self._files: dict[str, _File] = {}
        self._files_mapping: dict[str, str] = {}
        self._text = ""
        self._mapping: dict[str, str] = {}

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
        """Forget everything and delete the temporary directory. A second call does nothing."""
        with self._lock:
            self._files.clear()
            self._files_mapping, self._mapping, self._text = {}, {}, ""
            # Windows does not delete an open file, and a virus scanner may hold one a moment.
            for _ in range(20):
                shutil.rmtree(self.folder, ignore_errors=True)
                if not self.folder.exists():
                    return
                time.sleep(0.1)
            logger.warning("a temporary directory could not be deleted: %s", self.folder)

    # ---------- Text ----------

    def mask(self, text: str) -> dict[str, Any]:
        """Mask `text` after the files and keep the mapping for :meth:`restore`.

        `still` names the words the person asked to leave that this text hides all the same.
        """
        with self._lock:
            self._text = text
            result = self._anonymizer.anonymize_sync(text, self._files_mapping)
            self._mapping = dict(result.mapping)
            still = []
            for word in self._kept:
                tokens = _tokens_for(Allowlist([word]), self._mapping)
                if tokens:
                    still.append({"word": word, "reason": _reason(tokens)})
            return {"masked": result.anonymized, "mapping": dict(self._mapping), "still": still}

    def restore(self, text: str) -> list[list[str | None]]:
        """Put the real values back into an answer, as [text, token or None] segments.

        polanon restores each token itself, so the page can highlight what came back. Should the
        pieces ever disagree with restoring the whole text, the whole text wins, without highlights.
        """
        with self._lock:
            mapping = self._mapping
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
        with self._lock:
            self._uploads += 1
            return self.folder / f"upload-{self._uploads}"

    def add_file(self, file_id: str, name: str, upload: Path) -> dict[str, Any]:
        """Take the file written at `upload` into the case under its own `name`, and mask it.

        The name is only ever shown: on disk the file is called after its number, so no name can
        lead out of the directory. A kind of file polanon does not mask is deleted at once.

        Raises:
            ValueError: for an id that is no id.
            TooManyFilesError: when the case is full.
        """
        with self._lock:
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
                record.out = Path(shown).stem + record.target.suffix
                if record.target.suffix == suffix:
                    record.out = shown
                self._mask(record)
                self._settle()
            else:
                upload.unlink(missing_ok=True)
                record.error = "unsupported"
            return self.files()

    def remove_file(self, file_id: str) -> dict[str, Any]:
        """Forget a file and what was made of it, and mask the rest again from the first label."""
        with self._lock:
            _check_id(file_id)
            if file_id in self._files:
                self._drop(file_id)
                self._mask_again()
            return self.files()

    def masked_file(self, file_id: str) -> Path | None:
        """The masked copy of a file, or None when there is none."""
        with self._lock:
            record = self._files.get(file_id)
            return None if record is None or record.error else record.target

    def files(self) -> dict[str, Any]:
        """The person's own words, and each file's name, masked name, count and preview."""
        with self._lock:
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
                    }
                    for file_id, record in self._files.items()
                ],
            }

    def _drop(self, file_id: str) -> None:
        record = self._files.pop(file_id)
        if record.source is not None:
            shutil.rmtree(record.source.parent, ignore_errors=True)

    def _mask(self, record: _File) -> None:
        """Mask one file with the mapping so far, and take over what it adds."""
        if record.source is None or record.target is None:
            return
        record.error = record.original = record.masked = ""
        try:
            result = mask_file(record.source, record.target, self._anonymizer, self._files_mapping)
        except UnsupportedFileError as exc:
            # The reason is one of polanon's own words and never quotes the file.
            record.error = exc.reason
        except Exception as exc:
            # A parser's message can hold a piece of the document, so only its type is logged.
            logger.warning("a file could not be masked (%s)", type(exc).__name__)
            record.error = "failed"
        else:
            self._files_mapping = dict(result.mapping)
            record.original, record.masked = result.original, result.anonymized
        if record.error:
            record.target.unlink(missing_ok=True)
        record.seen = len(self._files_mapping)

    def _settle(self) -> None:
        """Mask again each file that holds a value only a later one gave away."""
        for _ in range(_SETTLING_PASSES):
            changed = False
            for record in self._files.values():
                if record.error or record.seen == len(self._files_mapping):
                    continue
                record.seen = len(self._files_mapping)
                if mask_known_values(record.masked, self._files_mapping) != record.masked:
                    self._mask(record)
                    changed = True
            if not changed:
                return

    def _mask_again(self) -> None:
        self._files_mapping = {}
        for record in self._files.values():
            self._mask(record)
        self._settle()

    # ---------- The person's own words ----------

    def set_terms(self, words: Iterable[object]) -> dict[str, Any]:
        """Replace the words to hide and mask the files again. Hiding wins over leaving."""
        with self._lock:
            self._hidden = [word for word in _cleaned(words) if _usable(word)][:MAX_TERMS]
            self._kept = [word for word in self._kept if not self._is_hidden_by_hand(word)]
            self._anonymizer = self._engine.anonymizer(self._hidden, self._kept)
            self._mask_again()
            return self.files()

    def set_kept(self, words: Iterable[object]) -> dict[str, Any]:
        """Replace the words to leave as they are, and mask the files again.

        A word is taken only when that uncovers it. `refused` says why for each of the others: the
        engine's allowlist releases names a model read by mistake, never an identifier and never a
        person the name rules have evidence for.
        """
        with self._lock:
            wanted = _cleaned(words)[:MAX_TERMS]
            kept = [word for word in self._kept if word in wanted]
            refused = []
            for word in wanted:
                if word in kept:
                    continue
                reason = self._refusal(word, kept)
                if reason:
                    refused.append({"word": word, "reason": reason})
                else:
                    kept.append(word)
            if kept != self._kept:
                self._kept = kept
                self._anonymizer = self._engine.anonymizer(self._hidden, kept)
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
        before = self._trial(self._engine.anonymizer(self._hidden, kept))
        whole = _tokens_for(allowed, before)
        alone = self._tokens_alone(word, kept, before)
        if not whole and not alone:
            return _reason_for_a_part(word, before) or NOT_HIDDEN
        after = self._trial(self._engine.anonymizer(self._hidden, [*kept, word]))
        left = _tokens_for(allowed, after) | self._tokens_alone(word, [*kept, word], after)
        if left:
            return _reason(left)
        return "" if whole else _reason_for_a_part(word, after)

    def _trial(self, anonymizer: Anonymizer) -> dict[str, str]:
        """The mapping the case would have with this anonymizer; no file is written."""
        mapping: dict[str, str] = {}
        for text in [*(r.original for r in self._files.values() if not r.error), self._text]:
            mapping = dict(anonymizer.anonymize_sync(text, mapping).mapping)
        return mapping

    def _tokens_alone(self, word: str, kept: list[str], mapping: dict[str, str]) -> set[str]:
        """The tokens `word` becomes by itself: a form the mapping has under another one."""
        anonymizer = self._engine.anonymizer(self._hidden, kept)
        masked = anonymizer.anonymize_sync(word, mapping).anonymized
        return {match.group() for match in _TOKEN.finditer(masked)}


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
