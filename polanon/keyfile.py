"""A mapping saved under a password: a file to keep, to back up or to move to another machine.

The mapping is the key that undoes the masking, as sensitive as the original document.
:func:`save_mapping` writes it to a file encrypted with AES-256-GCM under a key that Argon2id
derives from a password, and :func:`load_mapping` reads it back, on any machine, with the same
password::

    from polanon.keyfile import load_mapping, save_mapping

    save_mapping(result.mapping, "umowa.key", password)
    mapping = load_mapping("umowa.key", password)
    Anonymizer.restore(answer, mapping)

It needs the keyfile extra, ``pip install "polanon[keyfile]"``: the cryptography package, version
44 or newer. ``import polanon`` loads none of it, and neither does importing this module.

A key file of format 1 holds, in this order:

- ``POLANON-KEY``, 11 bytes, then the format version, one byte: 1;
- the salt for Argon2id, 16 random bytes, and the nonce for AES-GCM, 12 random bytes;
- a check of 16 bytes, which tells a wrong password from a damaged file;
- the mapping as UTF-8 JSON, encrypted, with the 16-byte tag of AES-GCM at the end.

Everything up to the nonce is the header, and AES-GCM authenticates it as associated data: a
changed byte anywhere in the header or the mapping stops the file from opening. Argon2id derives
48 bytes from the password and the salt, with 64 MiB of memory, 3 passes and 4 lanes, the second
setting RFC 9106 recommends: the first 32 are the AES-256 key, the last 16 the check. The check is
not needed to open the file. It is compared only when the file does not open, to say whether the
password was wrong or the file was damaged, so a file whose check is damaged still opens with the
right password. Each password an attacker tries against a stolen file costs that same Argon2id
run, about a tenth of a second: four digits fall in some twenty minutes. A long passphrase is what
keeps it shut, and :func:`save_mapping` warns about a password that does not.

A later format with other settings will get another version number, and format 1 stays readable.
"""

from __future__ import annotations

import hmac
import importlib
import json
import os
import re
import secrets
import unicodedata
import warnings
from collections.abc import Mapping
from dataclasses import dataclass

from polanon._private_file import write_whole
from polanon.types import as_path, mapping_hint

#: The first bytes of every key file.
MAGIC = b"POLANON-KEY"

#: The format :func:`save_mapping` writes, and the newest one :func:`load_mapping` reads.
VERSION = 1

_SALT_BYTES = 16
_NONCE_BYTES = 12
_KEY_BYTES = 32
_CHECK_BYTES = 16
_TAG_BYTES = 16
#: The magic, the version, the salt and the nonce: what AES-GCM authenticates as associated data.
_HEADER_BYTES = len(MAGIC) + 1 + _SALT_BYTES + _NONCE_BYTES
#: The shortest file that can hold a mapping: the header, the check and the tag.
_SHORTEST = _HEADER_BYTES + _CHECK_BYTES + _TAG_BYTES

#: A password shorter than this gets a warning, and so does a longer one of digits alone.
SHORT_PASSWORD = 12
_SHORT_NUMBER = 16
_FEW_CHARACTERS = 5
#: Characters a password has to add to a common word and to a row of keys: "password1234" adds none.
_ADDED = 5
#: The words lists of leaked passwords begin with, Polish and English, without Polish letters.
_COMMON = (
    "administrator", "password", "football", "baseball", "sunshine", "princess", "internet",
    "samsung", "superman", "kochanie", "welcome", "letmein", "trustno", "komputer", "polska",
    "master", "dragon", "monkey", "shadow", "secret", "haslo", "admin", "login", "wiosna",
    "jesien", "lato", "zima", "misiek", "kasia", "basia", "bartek", "lukasz", "michal", "marcin",
    "mateusz", "iloveyou", "kocham", "test", "user", "root", "pass",
)  # fmt: skip
#: Keys side by side, in rows and in columns, the alphabet and the digits; read backwards as well.
_ROWS = (
    "qwertyuiop", "qwertzuiop", "asdfghjkl", "zxcvbnm", "yxcvbnm", "abcdefghijklmnopqrstuvwxyz",
    "01234567890", "1qaz2wsx3edc4rfv5tgb6yhn7ujm", "zaq12wsxcde34rfvbgt56yhnmju7",
    "zaq1xsw2cde3vfr4bgt5nhy6", "1q2w3e4r5t6y7u8i9o0p",
)  # fmt: skip
_SHORTEST_ROW = 3
_YEAR = re.compile(r"(?:19|20)[0-9]{2}")
#: Letters often written as a sign or a digit: "P@ssw0rd". Polish letters lose their marks.
_READ_AS = str.maketrans("@$ąćęłńóśźż", "asacelnoszz")
_DIGIT_AS_LETTER = str.maketrans("013457", "oieast")

_INSTALL = 'pip install "polanon[keyfile]"'


@dataclass(frozen=True)
class _Cost:
    """What deriving the key costs: memory in KiB, passes over it, and lanes."""

    memory_kib: int
    iterations: int
    lanes: int


#: Format 1's setting: 64 MiB, 3 passes, 4 lanes.
_ARGON2 = _Cost(memory_kib=64 * 1024, iterations=3, lanes=4)


class KeyFileError(ValueError):
    """A key file could not be opened. The message names the file, never a value or the password."""


class WrongPasswordError(KeyFileError):
    """The password is not the one the key file was saved with.

    A file whose salt was damaged reads the same way, since the right password then derives another
    key; no file format can tell the two apart.
    """


class CorruptKeyFileError(KeyFileError):
    """The file is no key file, is cut short, or was changed after it was saved."""


class UnsupportedKeyFileError(KeyFileError):
    """The key file is in a format this polanon cannot read, one a newer polanon wrote."""


def save_mapping(
    mapping: Mapping[str, str], path: str | os.PathLike[str], password: str | bytes
) -> None:
    """Save a mapping to a file, encrypted under a password.

    The file is written whole or not at all: a new file takes the place of an existing one only
    once everything is on disk, so a failed save leaves the old key file as it was. It is readable
    by its owner only where the operating system allows. Where `path` is a symbolic link, the file
    it points to is replaced and the link stays.

    A password that is quick to guess, one shorter than 12 characters, a number shorter than 16
    digits, a few characters repeated or a common word such as "password1234", gets a
    ``UserWarning``, and the file is written: whoever has the file can try passwords against it for
    as long as they like.

    Args:
        mapping: token -> original value, such as ``result.mapping`` or ``turn.mapping``.
        path: where to write the file.
        password: the password, as text or bytes. Text is normalised to NFC first, so the same
            password typed with its Polish letters composed or decomposed opens the file.

    Raises:
        ModuleNotFoundError: when the keyfile extra, the cryptography package, is not installed.
        TypeError: when the mapping holds anything but text tokens and text values.
        ValueError: for an empty password.
        OSError: when the file cannot be written.
    """
    plaintext = _serialised(mapping)
    path = as_path("path", path)
    secret = _password_bytes(password)
    _require_cryptography()
    weakness = password_weakness(password)
    if weakness is not None:
        warnings.warn(weakness, UserWarning, stacklevel=2)
    write_whole(os.path.realpath(path), _sealed(plaintext, secret))


def password_weakness(password: str | bytes) -> str | None:
    """Say why a password is quick to guess, without quoting it, or None when nothing shows it.

    It catches the plainest cases only: a short one, a number, a few characters repeated, and a
    common word or a row of keys with little added, "password1234", "qwertyuiop12". "None" is no
    praise: a list of leaked passwords holds many that pass, and so does a book of quotations.
    """
    if not isinstance(password, str | bytes):
        raise TypeError(f"the password is text or bytes, not {type(password).__name__}")
    if len(password) < SHORT_PASSWORD:
        why = f"is shorter than {SHORT_PASSWORD} characters"
    elif len(password) < _SHORT_NUMBER and password.isdigit():
        why = "is a short number"
    elif len(set(password)) < _FEW_CHARACTERS:
        why = "repeats a few characters"
    elif _adds_little(password):
        why = "is a common word or a row of keys with little added"
    else:
        return None
    return (
        f"the key file's password {why}: whoever gets the file can guess it offline; "
        "use a passphrase of several words"
    )


def _adds_little(password: str | bytes) -> bool:
    """Whether common words, rows of keys and years leave but a few characters of a password."""
    if isinstance(password, bytes):
        try:
            password = password.decode("utf-8")
        except UnicodeDecodeError:
            return False  # bytes drawn at random, not typed
    plain = unicodedata.normalize("NFC", password).lower().translate(_READ_AS)
    return any(
        len(_without_common(read)) < _ADDED for read in (plain, plain.translate(_DIGIT_AS_LETTER))
    )


def _without_common(text: str) -> str:
    """The text without common words, years and rows of keys, the longest at each place."""
    left = []
    at = 0
    while at < len(text):
        words = [len(word) for word in _COMMON if text.startswith(word, at)]
        year = 4 if _YEAR.match(text, at) else 0
        length = max([*words, year, _row_at(text, at)])
        if not length:
            left.append(text[at])
        at += length or 1
    return "".join(left)


def _row_at(text: str, at: int) -> int:
    """How many characters from `at` on are one key, or keys side by side, or 0 for under three."""
    same = len(text) - at - len(text[at:].lstrip(text[at]))
    longest = same if same >= _SHORTEST_ROW else 0
    for row in (*_ROWS, *(row[::-1] for row in _ROWS)):
        size = max(longest + 1, _SHORTEST_ROW)
        while at + size <= len(text) and text[at : at + size] in row:
            longest = size
            size += 1
    return longest


def load_mapping(path: str | os.PathLike[str], password: str | bytes) -> dict[str, str]:
    """Read a mapping that :func:`save_mapping` saved.

    Args:
        path: the key file.
        password: the password it was saved with, as text or bytes.

    Returns:
        token -> original value, in the order it was saved.

    Raises:
        ModuleNotFoundError: when the keyfile extra, the cryptography package, is not installed.
        WrongPasswordError: when the password is not the one the file was saved with.
        CorruptKeyFileError: when the file is no key file, is cut short or was changed.
        UnsupportedKeyFileError: when a newer polanon wrote the file in a format this one does not
            know.
        ValueError: for an empty password. Every error above is a ValueError too.
        OSError: when the file cannot be read.
    """
    path = as_path("path", path)
    secret = _password_bytes(password)
    _require_cryptography()
    return _opened(path.read_bytes(), secret, os.fspath(path))


def _require_cryptography() -> None:
    """Fail with the command that fixes it, before anything is derived, written or read."""
    try:
        importlib.import_module("cryptography.hazmat.primitives.ciphers.aead")
        importlib.import_module("cryptography.hazmat.primitives.kdf.argon2")
    except ImportError as exc:
        raise ModuleNotFoundError(
            f"the key file needs cryptography 44 or newer: {_INSTALL}", name="cryptography"
        ) from exc


def _serialised(mapping: Mapping[str, str]) -> bytes:
    """The mapping as compact UTF-8 JSON, the Polish letters as they are.

    Half a character, a surrogate without its pair, has no bytes in UTF-8: it is written as its
    escape in JSON, which reads back as it was.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError(
            f"save_mapping takes a mapping of tokens, not {type(mapping).__name__}"
            f"{mapping_hint(mapping)}"
        )
    for token, value in mapping.items():
        if not isinstance(token, str) or not isinstance(value, str):
            # The pair itself stays out of the message: it may be an original value.
            raise TypeError("a mapping holds text tokens and text values only")
    written = json.dumps(dict(mapping), ensure_ascii=False, separators=(",", ":"))
    return written.encode("utf-8", "backslashreplace")


def _password_bytes(password: str | bytes) -> bytes:
    """The password as bytes: text in NFC, encoded as UTF-8."""
    if isinstance(password, str):
        # A byte of the environment that is no UTF-8 comes as a surrogate; the error it raised
        # held the password.
        secret = unicodedata.normalize("NFC", password).encode("utf-8", "surrogatepass")
    elif isinstance(password, bytes):
        secret = password
    else:
        raise TypeError(f"the password is text or bytes, not {type(password).__name__}")
    if not secret:
        raise ValueError("the password is empty")
    return secret


def _derived(secret: bytes, salt: bytes) -> tuple[bytes, bytes]:
    """The AES-256 key and the check that Argon2id derives from the password and the salt."""
    from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

    derived: bytes = Argon2id(
        salt=salt,
        length=_KEY_BYTES + _CHECK_BYTES,
        iterations=_ARGON2.iterations,
        lanes=_ARGON2.lanes,
        memory_cost=_ARGON2.memory_kib,
    ).derive(secret)
    return derived[:_KEY_BYTES], derived[_KEY_BYTES:]


def _sealed(plaintext: bytes, secret: bytes) -> bytes:
    """A whole key file of format 1, with a new salt and a new nonce."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    salt = secrets.token_bytes(_SALT_BYTES)
    nonce = secrets.token_bytes(_NONCE_BYTES)
    header = MAGIC + bytes([VERSION]) + salt + nonce
    key, check = _derived(secret, salt)
    sealed: bytes = AESGCM(key).encrypt(nonce, plaintext, header)
    return header + check + sealed


def _opened(data: bytes, secret: bytes, name: str) -> dict[str, str]:
    """The mapping in a key file's bytes; `name` is the file, for the messages."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if not data.startswith(MAGIC):
        raise CorruptKeyFileError(f"{name} is not a polanon key file")
    version = data[len(MAGIC)] if len(data) > len(MAGIC) else None
    if version is not None and version > VERSION:
        raise UnsupportedKeyFileError(
            f"{name} is a key file of format {version}, which a newer polanon wrote; this one "
            f"reads format {VERSION}: upgrade polanon to open it"
        )
    if len(data) < _SHORTEST:
        raise CorruptKeyFileError(f"{name} is cut short: a key file has at least {_SHORTEST} bytes")
    if version != VERSION:
        raise CorruptKeyFileError(f"{name} is damaged: its format byte is {version}")
    header = data[:_HEADER_BYTES]
    salt = header[len(MAGIC) + 1 : len(MAGIC) + 1 + _SALT_BYTES]
    nonce = header[-_NONCE_BYTES:]
    stored_check = data[_HEADER_BYTES : _HEADER_BYTES + _CHECK_BYTES]
    key, check = _derived(secret, salt)
    try:
        plaintext: bytes = AESGCM(key).decrypt(nonce, data[_HEADER_BYTES + _CHECK_BYTES :], header)
    except InvalidTag:
        if not hmac.compare_digest(check, stored_check):
            raise WrongPasswordError(f"the password does not open {name}") from None
        raise CorruptKeyFileError(
            f"{name} is damaged: the password is right, but the file was cut short or changed "
            "after it was saved"
        ) from None
    return _mapping_in(plaintext, name)


def _mapping_in(plaintext: bytes, name: str) -> dict[str, str]:
    """The mapping a key file opened to; anything else is a file this module did not write."""
    try:
        mapping = json.loads(plaintext.decode("utf-8"))
    except ValueError:
        mapping = None
    if not isinstance(mapping, dict) or not all(
        isinstance(token, str) and isinstance(value, str) for token, value in mapping.items()
    ):
        raise CorruptKeyFileError(f"{name} opens, but holds no mapping")
    return mapping
