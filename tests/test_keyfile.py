"""The key file: a mapping saved under a password, read back with it, and refused without it."""

import getpass
import importlib
import json
import os
import stat
import subprocess
import sys
import unicodedata
import warnings
from pathlib import Path

import pytest

import polanon.__main__ as cli
from polanon import Anonymizer, default_guards, keyfile
from polanon.__main__ import PASSWORD_VARIABLE, main
from polanon.keyfile import (
    MAGIC,
    CorruptKeyFileError,
    KeyFileError,
    UnsupportedKeyFileError,
    WrongPasswordError,
    load_mapping,
    save_mapping,
)

try:
    importlib.import_module("cryptography.hazmat.primitives.kdf.argon2")
except ImportError:
    HAVE_CRYPTOGRAPHY = False
else:
    HAVE_CRYPTOGRAPHY = True

needs_cryptography = pytest.mark.skipif(
    not HAVE_CRYPTOGRAPHY, reason='needs the keyfile extra: pip install "polanon[keyfile]"'
)

MAPPING = {
    "<OSOBA_1>": "Łukasz Wiśniewski",
    "<PESEL_1>": "50810112354",
    "<EMAIL_1>": "lukasz.wisniewski@example.com",
}
PASSWORD = "długie hasło do pliku z kluczem"

#: The magic, the version byte, the salt, the nonce: the header. Then the check, then the rest.
HEADER = len(MAGIC) + 1 + 16 + 12
CHECK = HEADER + 16

#: A password in bytes that are no text.
BINARY = b"\x00\xffbinarne, nie tekst"

TEXT = "Jan Kowalski, PESEL 50810112354, mail jan@example.com"


def _flipped(data: bytes, at: int) -> bytes:
    changed = bytearray(data)
    changed[at] ^= 0x01
    return bytes(changed)


@pytest.fixture
def saved(tmp_path):
    path = tmp_path / "umowa.key"
    save_mapping(MAPPING, path, PASSWORD)
    return path


@needs_cryptography
def test_a_saved_mapping_loads_back_as_it_was(saved):
    loaded = load_mapping(saved, PASSWORD)
    assert loaded == MAPPING
    assert list(loaded) == list(MAPPING)


@needs_cryptography
def test_a_path_may_be_given_as_text(tmp_path):
    path = str(tmp_path / "umowa.key")
    save_mapping(MAPPING, path, PASSWORD)
    assert load_mapping(path, PASSWORD) == MAPPING


#: A surname written alone, which the mapping holds under its person's token.
LONE = "Umowę podpisał Jan Kowalski. Kowalskiemu przekazano klucze."


@needs_cryptography
def test_a_surname_s_token_loads_back_and_restores_the_text_exactly(tmp_path):
    result = Anonymizer(default_guards(with_ner=False)).anonymize_sync(LONE)
    assert result.mapping == {
        "<OSOBA_1>": "Jan Kowalski",
        "<OSOBA_1:nazwisko:celownik>": "Kowalskiemu",
    }
    path = tmp_path / "umowa.key"
    save_mapping(result.mapping, path, PASSWORD)
    loaded = load_mapping(path, PASSWORD)
    assert list(loaded.items()) == list(result.mapping.items())
    assert Anonymizer.restore(result.anonymized, loaded) == LONE


@needs_cryptography
def test_the_file_holds_neither_a_value_nor_a_token_in_the_clear(saved):
    data = saved.read_bytes()
    assert data.startswith(MAGIC + b"\x01")
    for text in [*MAPPING, *MAPPING.values()]:
        assert text.encode("utf-8") not in data
        assert text.encode("utf-16-le") not in data


@needs_cryptography
def test_each_save_has_a_salt_and_a_nonce_of_its_own(tmp_path):
    first, second = tmp_path / "a.key", tmp_path / "b.key"
    save_mapping(MAPPING, first, PASSWORD)
    save_mapping(MAPPING, second, PASSWORD)
    one, two = first.read_bytes(), second.read_bytes()
    assert one[len(MAGIC) + 1 : HEADER] != two[len(MAGIC) + 1 : HEADER]
    assert one[CHECK:] != two[CHECK:]
    assert load_mapping(first, PASSWORD) == load_mapping(second, PASSWORD) == MAPPING


@needs_cryptography
def test_a_wrong_password_is_told_apart_from_a_damaged_file(saved):
    with pytest.raises(WrongPasswordError) as raised:
        load_mapping(saved, PASSWORD + "!")
    assert isinstance(raised.value, KeyFileError)
    assert isinstance(raised.value, ValueError)
    message = str(raised.value)
    assert str(saved) in message
    assert PASSWORD not in message
    assert not any(value in message for value in MAPPING.values())


@needs_cryptography
@pytest.mark.parametrize("where", ["first", "middle", "tag"])
def test_a_changed_byte_in_the_mapping_is_noticed(saved, where):
    data = saved.read_bytes()
    at = {"first": CHECK, "middle": (CHECK + len(data)) // 2, "tag": len(data) - 1}[where]
    saved.write_bytes(_flipped(data, at))
    with pytest.raises(CorruptKeyFileError, match="password is right"):
        load_mapping(saved, PASSWORD)


@needs_cryptography
def test_the_header_is_authenticated_too(saved):
    """The nonce takes no part in deriving the key, so only the authentication can notice it."""
    data = saved.read_bytes()
    saved.write_bytes(_flipped(data, HEADER - 1))
    with pytest.raises(CorruptKeyFileError):
        load_mapping(saved, PASSWORD)


@needs_cryptography
def test_a_damaged_salt_reads_as_a_wrong_password(saved):
    """The right password and another salt derive another key: no format can tell them apart."""
    saved.write_bytes(_flipped(saved.read_bytes(), len(MAGIC) + 1))
    with pytest.raises(WrongPasswordError):
        load_mapping(saved, PASSWORD)


@needs_cryptography
def test_a_damaged_check_still_opens_with_the_right_password(saved):
    """The check only words the error when the file does not open; it guards nothing."""
    data = _flipped(saved.read_bytes(), HEADER)
    saved.write_bytes(data)
    assert load_mapping(saved, PASSWORD) == MAPPING
    with pytest.raises(WrongPasswordError):
        load_mapping(saved, "inne hasło")


@needs_cryptography
@pytest.mark.parametrize("length", [0, 5, len(MAGIC), len(MAGIC) + 1, HEADER, CHECK + 15, -1])
def test_a_file_cut_short_is_corrupt(saved, length):
    data = saved.read_bytes()
    saved.write_bytes(data[:length])
    with pytest.raises(CorruptKeyFileError):
        load_mapping(saved, PASSWORD)


@needs_cryptography
def test_a_mapping_file_in_plain_json_is_no_key_file(tmp_path):
    path = tmp_path / "mapping.json"
    path.write_text(json.dumps(MAPPING), encoding="utf-8")
    with pytest.raises(CorruptKeyFileError, match="not a polanon key file"):
        load_mapping(path, PASSWORD)


@needs_cryptography
def test_a_file_from_a_newer_polanon_asks_for_an_upgrade(saved):
    data = bytearray(saved.read_bytes())
    data[len(MAGIC)] = 2
    saved.write_bytes(bytes(data))
    with pytest.raises(UnsupportedKeyFileError, match="upgrade polanon"):
        load_mapping(saved, PASSWORD)


@needs_cryptography
def test_a_format_byte_of_zero_is_damage(saved):
    data = bytearray(saved.read_bytes())
    data[len(MAGIC)] = 0
    saved.write_bytes(bytes(data))
    with pytest.raises(CorruptKeyFileError, match="format byte"):
        load_mapping(saved, PASSWORD)


#: A key file of format 1, saved once with "zażółć gęślą jaźń". Every later polanon must open it.
FORMAT_1 = bytes.fromhex(
    "504f4c414e4f4e2d4b455901278e6cb5e3c06df29d736fad4736dbcf13879064"
    "94d07a4a1e645537812d996e0ed8a11e8005f62e6b8936048ec95cdd692f394c"
    "7a60b0a337341828253851dcb63896f2d4860196fb67c7efc4ad044abccba0d5"
    "ddfd686b1b95d3800dcd8b48fbf21494afbd9b17e1c572839a8628c2002f"
)


@needs_cryptography
def test_a_key_file_of_format_1_stays_readable(tmp_path):
    path = tmp_path / "stary.key"
    path.write_bytes(FORMAT_1)
    assert load_mapping(path, "zażółć gęślą jaźń") == {
        "<OSOBA_1>": "Jan Kowalski",
        "<PESEL_1>": "50810112354",
    }


@needs_cryptography
def test_a_password_typed_decomposed_opens_a_file_saved_composed(tmp_path):
    path = tmp_path / "umowa.key"
    composed = "zażółć gęślą jaźń"
    save_mapping(MAPPING, path, composed)
    decomposed = unicodedata.normalize("NFD", composed)
    assert decomposed != composed
    assert load_mapping(path, decomposed) == MAPPING
    assert load_mapping(path, composed.encode("utf-8")) == MAPPING


@needs_cryptography
def test_a_password_in_bytes_works_as_it_is(tmp_path):
    path = tmp_path / "umowa.key"
    save_mapping(MAPPING, path, BINARY)
    assert load_mapping(path, BINARY) == MAPPING


@pytest.mark.parametrize("password", ["", b""])
def test_an_empty_password_is_refused_and_nothing_written(tmp_path, password):
    path = tmp_path / "umowa.key"
    with pytest.raises(ValueError, match="empty"):
        save_mapping(MAPPING, path, password)
    assert not path.exists()
    with pytest.raises(ValueError, match="empty"):
        load_mapping(path, password)


@pytest.mark.parametrize("password", [None, 1234, ["hasło"]])
def test_a_password_of_another_type_is_refused(tmp_path, password):
    with pytest.raises(TypeError, match="text or bytes"):
        save_mapping(MAPPING, tmp_path / "umowa.key", password)


@needs_cryptography
@pytest.mark.parametrize(
    "plaintext", [b"to nie JSON", b"[1, 2]", b'{"<OSOBA_1>": 5}', b"\xff\xfe nie UTF-8"]
)
def test_a_file_that_opens_but_holds_no_mapping_is_corrupt(tmp_path, plaintext):
    """Only someone with the password could write one; save_mapping never does."""
    path = tmp_path / "obcy.key"
    path.write_bytes(keyfile._sealed(plaintext, PASSWORD.encode("utf-8")))
    with pytest.raises(CorruptKeyFileError, match="holds no mapping"):
        load_mapping(path, PASSWORD)


@pytest.mark.parametrize("mapping", [{"<OSOBA_1>": 5}, {1: "Jan Kowalski"}, ["<OSOBA_1>"]])
def test_a_mapping_of_anything_but_text_is_refused(tmp_path, mapping):
    path = tmp_path / "umowa.key"
    with pytest.raises(TypeError) as raised:
        save_mapping(mapping, path, PASSWORD)
    assert "Jan Kowalski" not in str(raised.value)
    assert not path.exists()


@needs_cryptography
def test_saving_again_replaces_the_file_and_leaves_nothing_beside_it(saved):
    save_mapping({"<OSOBA_1>": "Anna Nowak"}, saved, "drugie hasło")
    assert load_mapping(saved, "drugie hasło") == {"<OSOBA_1>": "Anna Nowak"}
    assert [path.name for path in saved.parent.iterdir()] == [saved.name]


@needs_cryptography
def test_a_save_that_fails_leaves_the_old_file_as_it_was(saved, monkeypatch):
    before = saved.read_bytes()

    def full_disk(source, target):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", full_disk)
    with pytest.raises(OSError, match="No space"):
        save_mapping({"<OSOBA_1>": "Anna Nowak"}, saved, PASSWORD)
    assert saved.read_bytes() == before
    assert [path.name for path in saved.parent.iterdir()] == [saved.name]


@needs_cryptography
@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
def test_the_key_file_is_readable_by_its_owner_only(saved):
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600


#: Half an emoji, as a text cut in the middle of one ends: it has no bytes in UTF-8.
HALF = "\ud83d"


@needs_cryptography
def test_a96_a_value_with_half_a_character_is_saved_and_loads_back(tmp_path):
    """It raised a UnicodeEncodeError whose ``object`` and ``repr`` were the whole mapping."""
    path = tmp_path / "umowa.key"
    save_mapping({**MAPPING, "<SEKRET_1>": "Zymuntowna123" + HALF}, path, PASSWORD)
    assert load_mapping(path, PASSWORD) == {**MAPPING, "<SEKRET_1>": "Zymuntowna123" + HALF}


@needs_cryptography
def test_a96_a_password_with_a_byte_that_is_no_text_works_and_is_not_quoted(tmp_path):
    """The environment gives such a byte as a surrogate."""
    path = tmp_path / "umowa.key"
    save_mapping(MAPPING, path, PASSWORD + "\udcff")
    assert load_mapping(path, PASSWORD + "\udcff") == MAPPING
    with pytest.raises(WrongPasswordError):
        load_mapping(path, PASSWORD)


@needs_cryptography
@pytest.mark.parametrize("password", ["x", "1234", "hasło", "123456789012", "ab" * 10, b"1234"])
def test_a98_a_password_quick_to_guess_gets_a_warning_and_is_not_quoted(tmp_path, password):
    path = tmp_path / "umowa.key"
    with pytest.warns(UserWarning, match="guess it offline") as caught:
        save_mapping(MAPPING, path, password)
    said = str(caught[0].message)
    if len(password) > 1:
        shown = password if isinstance(password, str) else password.decode()
        assert shown not in said
    assert caught[0].filename == __file__
    assert load_mapping(path, password) == MAPPING


@needs_cryptography
def test_a98_a_passphrase_gets_none(tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        save_mapping(MAPPING, tmp_path / "umowa.key", PASSWORD)


@needs_cryptography
def test_a98_the_command_line_says_it_once_and_still_writes_the_file(tmp_path, capsys, monkeypatch):
    path = tmp_path / "umowa.key"
    monkeypatch.setenv(PASSWORD_VARIABLE, "1234")
    assert main(["--save-key", str(path), TEXT]) == 0
    said = capsys.readouterr().err
    assert said.count("warning") == 1
    assert "guess it offline" in said
    assert "1234" not in said
    assert load_mapping(path, "1234")["<PESEL_1>"] == "50810112354"
    # To read a file is no time to say it: the password was chosen when it was saved.
    assert main(["--restore", "--key", str(path), "<OSOBA_1>"]) == 0
    assert capsys.readouterr().err == ""


@needs_cryptography
@pytest.mark.skipif(os.name != "posix", reason="symbolic links need a privilege on Windows")
@pytest.mark.parametrize("target_exists", [True, False])
def test_a104_a_save_through_a_link_replaces_the_file_it_points_to(tmp_path, target_exists):
    """The link was replaced, and the file kept the old mapping under the old password."""
    (tmp_path / "sejf").mkdir()
    target, link = tmp_path / "sejf" / "sprawa.key", tmp_path / "sprawa.key"
    if target_exists:
        save_mapping({"<OSOBA_1>": "Anna Nowak"}, target, "stare hasło do pliku")
        target.chmod(0o644)
    link.symlink_to(target)
    save_mapping(MAPPING, link, PASSWORD)
    assert link.is_symlink()
    assert load_mapping(target, PASSWORD) == MAPPING
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert [path.name for path in target.parent.iterdir()] == [target.name]


@needs_cryptography
def test_the_check_of_a_password_is_compared_in_constant_time(saved, monkeypatch):
    compared = []
    real = keyfile.hmac.compare_digest

    def compare(one, other):
        compared.append((len(one), len(other)))
        return real(one, other)

    monkeypatch.setattr(keyfile.hmac, "compare_digest", compare)
    with pytest.raises(WrongPasswordError):
        load_mapping(saved, PASSWORD + "!")
    assert (16, 16) in compared


#: Every module the key file imports from cryptography; None in sys.modules makes it missing.
CRYPTOGRAPHY_MODULES = (
    "cryptography",
    "cryptography.exceptions",
    "cryptography.hazmat.primitives.ciphers.aead",
    "cryptography.hazmat.primitives.kdf.argon2",
)


@pytest.fixture
def without_cryptography(monkeypatch):
    for name in CRYPTOGRAPHY_MODULES:
        monkeypatch.setitem(sys.modules, name, None)


@pytest.mark.usefixtures("without_cryptography")
def test_without_the_extra_saving_says_what_to_install(tmp_path):
    path = tmp_path / "umowa.key"
    with pytest.raises(ModuleNotFoundError, match=r"polanon\[keyfile\]"):
        save_mapping(MAPPING, path, PASSWORD)
    assert not path.exists()


@pytest.mark.usefixtures("without_cryptography")
def test_without_the_extra_loading_says_what_to_install(tmp_path):
    path = tmp_path / "umowa.key"
    path.write_bytes(FORMAT_1)
    with pytest.raises(ModuleNotFoundError, match=r"polanon\[keyfile\]"):
        load_mapping(path, PASSWORD)


def test_importing_polanon_with_the_key_file_loads_no_cryptography():
    """The core stays on the standard library: the extra is imported only to save or load."""
    code = (
        "import sys, polanon, polanon.keyfile, polanon.report, polanon.__main__; "
        "print(sorted(name for name in sys.modules if name.split('.')[0] == 'cryptography'))"
    )
    out = subprocess.run(  # noqa: S603 - the interpreter running these tests
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout
    assert out.strip() == "[]"


# The command line.


@pytest.fixture
def password_in_environment(monkeypatch):
    monkeypatch.setenv(PASSWORD_VARIABLE, PASSWORD)


@pytest.fixture
def no_password_in_environment(monkeypatch):
    monkeypatch.delenv(PASSWORD_VARIABLE, raising=False)


def _typed(monkeypatch, *answers):
    """Answer getpass's prompts with `answers`, in order, as somebody at a terminal would."""
    replies = iter(answers)
    monkeypatch.setattr(cli, "_console_attached", lambda: True)
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(replies))


@needs_cryptography
@pytest.mark.usefixtures("password_in_environment")
def test_save_key_keeps_the_mapping_out_of_the_output_and_restores_an_answer(tmp_path, capsys):
    path = tmp_path / "umowa.key"
    assert main([TEXT, "--save-key", str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "<OSOBA_1>, PESEL <PESEL_1>, mail <EMAIL_1>"
    for value in ("Jan Kowalski", "50810112354", "jan@example.com"):
        assert value not in captured.err
        assert value not in captured.out
    mapping = load_mapping(path, PASSWORD)
    answer = "Dzień dobry <OSOBA_1:wołacz>, PESEL <PESEL_1> sprawdzony."
    assert (
        Anonymizer.restore(answer, mapping)
        == "Dzień dobry Janie Kowalski, PESEL 50810112354 sprawdzony."
    )


@needs_cryptography
@pytest.mark.usefixtures("password_in_environment")
def test_save_key_with_json_writes_the_text_alone(tmp_path, capsys):
    path = tmp_path / "umowa.key"
    assert main([TEXT, "--json", "--save-key", str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "text": "<OSOBA_1>, PESEL <PESEL_1>, mail <EMAIL_1>"
    }
    assert load_mapping(path, PASSWORD)["<PESEL_1>"] == "50810112354"


@needs_cryptography
@pytest.mark.usefixtures("password_in_environment")
def test_save_key_and_mapping_write_both(tmp_path, capsys):
    key, plain = tmp_path / "umowa.key", tmp_path / "mapping.json"
    assert main([TEXT, "--save-key", str(key), "--mapping", str(plain)]) == 0
    assert load_mapping(key, PASSWORD) == json.loads(plain.read_text(encoding="utf-8"))
    assert capsys.readouterr().err == ""


@needs_cryptography
@pytest.mark.usefixtures("password_in_environment")
def test_save_key_and_report_keep_a_surname_s_token_as_the_person_s(tmp_path, capsys):
    key, report = tmp_path / "umowa.key", tmp_path / "zamiany.json"
    assert main([LONE, "--save-key", str(key), "--report", str(report)]) == 0
    masked = capsys.readouterr().out.strip()
    assert masked == "Umowę podpisał <OSOBA_1>. <OSOBA_1:nazwisko:celownik> przekazano klucze."
    assert Anonymizer.restore(masked, load_mapping(key, PASSWORD)) == LONE
    rows = json.loads(report.read_text(encoding="utf-8"))
    assert [(row["token"], row["entity_type"], row["occurrences"]) for row in rows] == [
        ("<OSOBA_1>", "PERSON", 1),
        ("<OSOBA_1:nazwisko:celownik>", "PERSON", 1),
    ]


@needs_cryptography
@pytest.mark.usefixtures("no_password_in_environment")
def test_save_key_asks_for_the_password_twice_at_the_terminal(tmp_path, monkeypatch):
    path = tmp_path / "umowa.key"
    _typed(monkeypatch, "hasło z klawiatury", "hasło z klawiatury")
    assert main([TEXT, "--save-key", str(path)]) == 0
    assert load_mapping(path, "hasło z klawiatury")["<OSOBA_1>"] == "Jan Kowalski"


@needs_cryptography
@pytest.mark.usefixtures("no_password_in_environment")
@pytest.mark.parametrize(
    ("answers", "reason"),
    [(("jedno", "drugie"), "differ"), (("", ""), "empty")],
)
def test_save_key_refuses_a_password_typed_wrong(tmp_path, monkeypatch, capsys, answers, reason):
    path = tmp_path / "umowa.key"
    _typed(monkeypatch, *answers)
    assert main([TEXT, "--save-key", str(path)]) == 2
    captured = capsys.readouterr()
    assert reason in captured.err
    assert captured.out == ""
    assert not path.exists()


@needs_cryptography
@pytest.mark.usefixtures("no_password_in_environment")
def test_save_key_without_a_terminal_names_the_variable(tmp_path, monkeypatch, capsys):
    """getpass warns, then reads standard input, where the password would show as it is typed."""
    path = tmp_path / "umowa.key"

    def no_terminal(prompt=""):
        warnings.warn("Can not control echo on the terminal.", getpass.GetPassWarning, stacklevel=2)
        return "read from standard input"

    monkeypatch.setattr(cli, "_console_attached", lambda: True)
    monkeypatch.setattr(getpass, "getpass", no_terminal)
    assert main([TEXT, "--save-key", str(path)]) == 2
    captured = capsys.readouterr()
    assert PASSWORD_VARIABLE in captured.err
    assert captured.out == ""
    assert not path.exists()


@needs_cryptography
@pytest.mark.usefixtures("no_password_in_environment")
def test_save_key_with_no_console_asks_nobody(tmp_path, monkeypatch, capsys):
    """On Windows getpass waits on a console nobody is at for ever, so it is not called."""
    path = tmp_path / "umowa.key"

    def must_not_ask(prompt=""):
        raise AssertionError("asked for a password with nobody at the console")

    monkeypatch.setattr(cli, "_console_attached", lambda: False)
    monkeypatch.setattr(getpass, "getpass", must_not_ask)
    assert main([TEXT, "--save-key", str(path)]) == 2
    captured = capsys.readouterr()
    assert PASSWORD_VARIABLE in captured.err
    assert captured.out == ""
    assert not path.exists()


@needs_cryptography
def test_save_key_in_a_process_nobody_watches_ends_instead_of_waiting(tmp_path):
    """No terminal and no password in the environment: as in a CI job or a scheduled task.

    Standard input is NUL, which Windows reports as a terminal, and the new session leaves a POSIX
    process without one. Before the console was checked, Windows waited here for ever.
    """
    path = tmp_path / "umowa.key"
    environment = {name: value for name, value in os.environ.items() if name != PASSWORD_VARIABLE}
    completed = subprocess.run(  # noqa: S603 - the interpreter running these tests
        [sys.executable, "-m", "polanon", "--save-key", str(path), TEXT],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
        timeout=120,
        start_new_session=True,
        check=False,
    )
    assert completed.returncode == 2
    assert PASSWORD_VARIABLE in completed.stderr
    assert completed.stdout == ""
    assert not path.exists()


@pytest.mark.usefixtures("without_cryptography", "no_password_in_environment")
def test_save_key_without_the_extra_says_what_to_install_before_asking(
    tmp_path, monkeypatch, capsys
):
    path = tmp_path / "umowa.key"

    def must_not_ask(prompt=""):
        raise AssertionError("asked for a password the key file could not use")

    monkeypatch.setattr(getpass, "getpass", must_not_ask)
    assert main([TEXT, "--save-key", str(path)]) == 3
    captured = capsys.readouterr()
    assert "polanon[keyfile]" in captured.err
    assert captured.out == ""
    assert not path.exists()


@needs_cryptography
@pytest.mark.usefixtures("password_in_environment")
def test_save_key_that_cannot_be_written_prints_no_masked_text(tmp_path, capsys):
    path = tmp_path / "missing" / "umowa.key"
    assert main([TEXT, "--save-key", str(path)]) == 2
    captured = capsys.readouterr()
    assert f"cannot write {path}" in captured.err
    assert captured.out == ""


def test_save_key_does_not_go_with_restore(tmp_path, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["<OSOBA_1>", "--restore", "--mapping", "m.json", "--save-key", "k.key"])
    assert exit_info.value.code == 2
    assert "--save-key" in capsys.readouterr().err


# --key: the key file of a case, read back to restore with it or to mask its next document.

FIRST = "Umowę podpisał Jan Kowalski, PESEL 50810112354.\n"
SECOND = "Aneks podpisali Jan Kowalski i Anna Nowak, mail anna.nowak@example.com.\n"
CASE = {
    "<OSOBA_1>": "Jan Kowalski",
    "<PESEL_1>": "50810112354",
    "<OSOBA_2>": "Anna Nowak",
    "<EMAIL_1>": "anna.nowak@example.com",
}


@needs_cryptography
@pytest.mark.usefixtures("password_in_environment")
def test_key_masks_the_next_document_of_a_case_with_its_tokens_and_restores_both(tmp_path, capsys):
    """A person of the first document keeps <OSOBA_1> in the second, the key file grows in its
    place, and an answer with tokens of both documents comes back whole."""
    first, second, key = tmp_path / "a.txt", tmp_path / "b.txt", tmp_path / "sprawa.key"
    first.write_text(FIRST, encoding="utf-8")
    second.write_text(SECOND, encoding="utf-8")
    assert main(["--file", str(first), "--save-key", str(key)]) == 0
    assert capsys.readouterr().out.strip() == "Umowę podpisał <OSOBA_1>, PESEL <PESEL_1>."
    assert main(["--file", str(second), "--key", str(key), "--save-key", str(key)]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "Aneks podpisali <OSOBA_1> i <OSOBA_2>, mail <EMAIL_1>."
    assert captured.err == ""
    assert load_mapping(key, PASSWORD) == CASE
    assert sorted(path.name for path in tmp_path.iterdir()) == ["a.txt", "b.txt", "sprawa.key"]
    answer = "Pismo do <OSOBA_1:dopełniacz> i <OSOBA_2:dopełniacz>: PESEL <PESEL_1>, <EMAIL_1>."
    assert main(["--restore", "--key", str(key), answer]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == (
        "Pismo do Jana Kowalskiego i Anny Nowak: PESEL 50810112354, anna.nowak@example.com."
    )
    assert captured.err == ""


@needs_cryptography
@pytest.mark.usefixtures("password_in_environment")
def test_key_starts_a_masked_copy_from_the_case_s_mapping(tmp_path, capsys):
    key, second = tmp_path / "sprawa.key", tmp_path / "b.txt"
    save_mapping({"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354"}, key, PASSWORD)
    second.write_text(SECOND, encoding="utf-8")
    copy = tmp_path / "aneks-zamaskowany.txt"
    argv = ["--file", str(second), "--out", str(copy), "--key", str(key), "--save-key", str(key)]
    assert main(argv) == 0
    assert capsys.readouterr().out.strip() == str(copy)
    assert copy.read_text(encoding="utf-8").strip() == (
        "Aneks podpisali <OSOBA_1> i <OSOBA_2>, mail <EMAIL_1>."
    )
    assert load_mapping(key, PASSWORD) == CASE


@needs_cryptography
@pytest.mark.usefixtures("password_in_environment")
def test_key_with_mapping_writes_the_grown_mapping_there_and_leaves_the_key_file(tmp_path, capsys):
    key, plain = tmp_path / "sprawa.key", tmp_path / "mapping.json"
    save_mapping({"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354"}, key, PASSWORD)
    before = key.read_bytes()
    assert main(["--key", str(key), "--mapping", str(plain), SECOND]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "Aneks podpisali <OSOBA_1> i <OSOBA_2>, mail <EMAIL_1>."
    assert captured.err == ""
    assert json.loads(plain.read_text(encoding="utf-8")) == CASE
    assert key.read_bytes() == before


@pytest.mark.usefixtures("password_in_environment")
@pytest.mark.parametrize(
    "argv",
    [
        pytest.param([TEXT], id="text"),
        pytest.param(["--json", TEXT], id="json"),
        pytest.param(["--report", "zamiany.csv", TEXT], id="report"),
        pytest.param(["--file", "b.txt", "--out", "b-masked.txt"], id="masked copy"),
    ],
)
def test_key_when_masking_needs_a_file_for_the_grown_mapping_and_never_prints_it(
    argv, tmp_path, monkeypatch, capsys
):
    """A case kept encrypted never reaches the terminal or a log for want of one option: the
    command is refused before the key file is read or anything is masked or written."""
    monkeypatch.chdir(tmp_path)
    key = tmp_path / "sprawa.key"
    key.write_bytes(b"stands for a key file, which is never read")
    (tmp_path / "b.txt").write_text(SECOND, encoding="utf-8")
    with pytest.raises(SystemExit) as exit_info:
        main(["--key", str(key), *argv])
    assert exit_info.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--key needs --save-key or --mapping when masking" in captured.err
    assert PASSWORD not in captured.err
    assert not any(value in captured.err for value in (*CASE.values(), "Kowalski", "Nowak"))
    assert key.read_bytes() == b"stands for a key file, which is never read"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["b.txt", "sprawa.key"]


@needs_cryptography
@pytest.mark.usefixtures("no_password_in_environment")
def test_key_asks_for_its_password_once_and_saves_the_grown_mapping_under_it(
    tmp_path, monkeypatch, capsys
):
    """The key file tells a wrong password, so there is nothing to type twice."""
    key = tmp_path / "sprawa.key"
    save_mapping({"<OSOBA_1>": "Jan Kowalski"}, key, "hasło z klawiatury")
    asked = []
    monkeypatch.setattr(cli, "_console_attached", lambda: True)
    monkeypatch.setattr(
        getpass, "getpass", lambda prompt="": asked.append(prompt) or "hasło z klawiatury"
    )
    text = "Anna Nowak pisze do Jana Kowalskiego."
    assert main(["--key", str(key), "--save-key", str(key), text]) == 0
    assert capsys.readouterr().out.strip() == "<OSOBA_2> pisze do <OSOBA_1:dopełniacz>."
    assert asked == ["Password for the key file: "]
    assert load_mapping(key, "hasło z klawiatury")["<OSOBA_2>"] == "Anna Nowak"


@needs_cryptography
@pytest.mark.parametrize("restoring", [False, True], ids=["masking", "restoring"])
def test_key_with_a_wrong_password_says_so_and_leaves_everything_as_it_was(
    tmp_path, monkeypatch, capsys, restoring
):
    key, report = tmp_path / "sprawa.key", tmp_path / "zamiany.csv"
    save_mapping(MAPPING, key, PASSWORD)
    before = key.read_bytes()
    monkeypatch.setenv(PASSWORD_VARIABLE, "inne hasło")
    argv = ["--key", str(key), "--report", str(report)]
    argv += ["--restore", "<OSOBA_1>"] if restoring else ["--save-key", str(key), TEXT]
    assert main(argv) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert f"the password does not open {key}" in captured.err
    assert not any(value in captured.err for value in MAPPING.values())
    assert key.read_bytes() == before
    assert not report.exists()


@needs_cryptography
@pytest.mark.usefixtures("password_in_environment")
@pytest.mark.parametrize(
    ("content", "reason"),
    [
        pytest.param(json.dumps(MAPPING).encode(), "is not a polanon key file", id="plain json"),
        pytest.param(MAGIC + b"\x01" + b"\x00" * 30, "is cut short", id="cut short"),
        pytest.param(None, "cannot read", id="missing"),
    ],
)
def test_key_that_does_not_open_says_why_without_quoting_it(tmp_path, capsys, content, reason):
    key, document, copy = tmp_path / "sprawa.key", tmp_path / "b.txt", tmp_path / "b-masked.txt"
    if content is not None:
        key.write_bytes(content)
    document.write_text(SECOND, encoding="utf-8")
    saving = ["--save-key", str(key)]
    for argv in (
        ["--restore", "<OSOBA_1>"],
        [*saving, TEXT],
        [*saving, "--file", str(document), "--out", str(copy)],
    ):
        assert main(["--key", str(key), *argv]) == 2
        captured = capsys.readouterr()
        assert reason in captured.err
        assert str(key) in captured.err
        assert not any(value in captured.err for value in MAPPING.values())
        assert captured.out == ""
    assert not copy.exists()
    if content is None:
        assert not key.exists()
    else:
        assert key.read_bytes() == content


@pytest.mark.usefixtures("without_cryptography", "no_password_in_environment")
def test_key_without_the_extra_says_what_to_install_before_asking(tmp_path, monkeypatch, capsys):
    def must_not_ask(prompt=""):
        raise AssertionError("asked for a password the key file could not use")

    monkeypatch.setattr(getpass, "getpass", must_not_ask)
    assert main(["--restore", "--key", str(tmp_path / "sprawa.key"), "<OSOBA_1>"]) == 3
    captured = capsys.readouterr()
    assert "polanon[keyfile]" in captured.err
    assert captured.out == ""


def test_restore_takes_its_mapping_from_mapping_or_key_never_both(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--restore", "--key", "sprawa.key", "--mapping", "mapping.json", "<OSOBA_1>"])
    assert exit_info.value.code == 2
    assert "--restore reads the mapping from --mapping or from --key, not from both" in (
        capsys.readouterr().err
    )


@pytest.mark.parametrize("option", ["--mapping", "--report"])
def test_nothing_but_save_key_writes_over_the_key_file(option, tmp_path, capsys):
    """--save-key puts the case's grown mapping in its place; anything else would lose it."""
    key, plain = str(tmp_path / "sprawa.key"), str(tmp_path / "mapping.json")
    kept = [] if option == "--mapping" else ["--mapping", plain]
    with pytest.raises(SystemExit) as exit_info:
        main(["--key", key, *kept, option, key, TEXT])
    assert exit_info.value.code == 2
    assert f"{option} {key} would be written over --key {key}" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["--key", key, "--save-key", key, option, key, TEXT])
    refusal = capsys.readouterr().err
    assert "would be written over" in refusal
    assert f"{option} {key}" in refusal
    assert f"--save-key {key}" in refusal


# The example in both READMEs, run as written.

ROOT = Path(__file__).resolve().parent.parent
README_SECTION = {
    "README.md": "## Keeping the mapping: a key file and a report",
    "README.pl.md": "## Przechowywanie mapowania: plik klucza i raport",
}


def _readme_examples(name):
    """The Python blocks of the section on the key file in one of the READMEs, as written there."""
    text = (ROOT / name).read_text(encoding="utf-8")
    section = text[text.index(README_SECTION[name]) :].split("\n## ", 1)[0]
    return [block.split("\n```", 1)[0] for block in section.split("```python\n")[1:]]


@needs_cryptography
@pytest.mark.parametrize("name", sorted(README_SECTION))
def test_the_key_file_example_in_the_readme_runs_as_written(name, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    namespace = {
        "Anonymizer": Anonymizer,
        "result": Anonymizer(default_guards(with_ner=False)).anonymize_sync(TEXT),
        "password": PASSWORD,
        "answer": "Dzień dobry <OSOBA_1:wołacz>.",
    }
    code = _readme_examples(name)[0]
    exec(compile(code, name, "exec"), namespace)  # noqa: S102 - the README's own code
    assert capsys.readouterr().out == "Dzień dobry Janie Kowalski.\n"
    assert load_mapping(tmp_path / "umowa.key", PASSWORD) == namespace["result"].mapping


@pytest.mark.parametrize(
    "password",
    [
        "qwertyuiop12", "password1234", b"password1234", "haslo1234567", "Hasło2026!!!",
        "P@ssw0rd1234", "zaq12wsxcde3", "poiuytrewq!!", "qwertyqwerty", "Zima2026Zima",
        # a year, one key three times and a row at the end add nothing
        "password2026kx7v", "kx7vpassword1998", "passwordxxxkv7m", "kv7mpasswordqwe",
    ],
)  # fmt: skip
def test_a191_a_common_word_or_a_row_of_keys_with_little_added_is_quick_to_guess(password):
    said = keyfile.password_weakness(password)
    assert said is not None
    assert "common word or a row of keys" in said


@pytest.mark.parametrize(
    "password",
    [
        PASSWORD, "haslo-do-bazy-7", "poprawny kon bateria spinacz", "Tr8#kLm2!qPz9",
        "rower2026krzeslo", "passwordkv7mj", "password8375kv", b"\xff\xfepassword1234",
    ],
)  # fmt: skip
def test_a191_a_password_with_more_to_it_gets_no_warning(password):
    assert keyfile.password_weakness(password) is None
