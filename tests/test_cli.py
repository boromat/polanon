"""The `python -m polanon` entry point, which is the library's shop window."""

import argparse
import io
import json
import sys

import pytest

import polanon.__main__ as cli
from polanon import DEFAULT_ENABLED, Guard, Span, __version__, default_guards, ner_available
from polanon.__main__ import main

TEXT = "Jan Kowalski, PESEL 50810112354, mail jan@example.com"


def test_arguments_are_masked_on_stdout_and_the_mapping_goes_to_stderr(capsys):
    assert main([TEXT]) == 0
    captured = capsys.readouterr()
    assert "<PESEL_1>" in captured.out
    assert "50810112354" not in captured.out
    assert json.loads(captured.err)["<PESEL_1>"] == "50810112354"


def test_several_arguments_are_joined_into_one_text(capsys):
    assert main(["PESEL", "50810112354"]) == 0
    assert "<PESEL_1>" in capsys.readouterr().out


def test_text_is_read_from_standard_input_when_no_argument_is_given(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(TEXT))
    assert main([]) == 0
    assert "<EMAIL_1>" in capsys.readouterr().out


def test_empty_input_explains_itself_and_fails(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("   \n"))
    assert main([]) == 2
    assert "nothing to mask" in capsys.readouterr().err


def test_version_exits_cleanly(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == f"polanon {__version__}"
    assert captured.err == ""


def test_help_exits_cleanly(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    assert "--ner" in capsys.readouterr().out


class PipedInput:
    """Standard input the way a pipe delivers it: bytes, whatever the console's code page."""

    def __init__(self, data: bytes) -> None:
        self.buffer = io.BytesIO(data)


def test_piped_utf8_is_read_as_utf8_whatever_the_console(capsys, monkeypatch):
    """Windows decoded pipes with the ANSI code page, and garbled names went out unmasked."""
    monkeypatch.setattr("sys.stdin", PipedInput("Umowę podpisał Łukasz Wiśniewski.".encode()))
    assert main([]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "Umowę podpisał <OSOBA_1>."
    assert json.loads(captured.err) == {"<OSOBA_1>": "Łukasz Wiśniewski"}


def test_a_cp1250_file_from_older_software_is_read_too(capsys, monkeypatch):
    text = "Umowę podpisał Łukasz Wiśniewski."
    monkeypatch.setattr("sys.stdin", PipedInput(text.encode("cp1250")))
    assert main([]) == 0
    assert capsys.readouterr().out.strip() == "Umowę podpisał <OSOBA_1>."


def test_ner_without_spacy_says_what_to_install(capsys, monkeypatch):
    monkeypatch.setattr("importlib.util.find_spec", lambda name: None)
    assert main(["--ner", "Jan Kowalski"]) == 3
    assert "polanon[ner]" in capsys.readouterr().err


def test_paranoid_reaches_the_spacy_guard(capsys, monkeypatch):
    import polanon.__main__ as cli
    from polanon import default_guards

    asked = []

    def spy(**kwargs):
        asked.append(kwargs)
        return default_guards(with_ner=False)

    monkeypatch.setattr(cli, "default_guards", spy)
    assert main(["--ner", "--paranoid", TEXT]) == 0
    assert main(["--ner", TEXT]) == 0
    assert [call["mode"] for call in asked] == ["paranoid", "normal"]


def test_paranoid_without_the_model_is_refused(capsys):
    with pytest.raises(SystemExit):
        main(["--paranoid", TEXT])
    assert "--paranoid needs --ner" in capsys.readouterr().err


def test_the_command_runs_with_docstrings_stripped():
    """python -OO removes docstrings, and the description used to be read from one."""
    import subprocess
    import sys

    completed = subprocess.run(
        [sys.executable, "-OO", "-m", "polanon", "PESEL 50810112354"],
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0
    assert b"<PESEL_1>" in completed.stdout


def test_output_is_utf8_whatever_the_console_encoding():
    """With a cp1250 console the mapping came out in cp1250 and was no longer valid UTF-8 JSON."""
    import os
    import subprocess
    import sys

    env = {**os.environ, "PYTHONIOENCODING": "cp1250"}
    env.pop("PYTHONUTF8", None)
    completed = subprocess.run(
        [sys.executable, "-m", "polanon", "Umowę podpisał Łukasz Wiśniewski."],
        capture_output=True,
        check=False,
        env=env,
    )
    assert completed.returncode == 0
    assert completed.stdout.decode("utf-8").strip() == "Umowę podpisał <OSOBA_1>."
    assert json.loads(completed.stderr.decode("utf-8")) == {"<OSOBA_1>": "Łukasz Wiśniewski"}


def test_the_masked_text_comes_before_the_mapping_where_both_reach_one_place():
    """Standard output is buffered and standard error is not, so in one terminal, or with both
    sent to one file, the mapping came out first and the masked text after it."""
    import subprocess

    completed = subprocess.run(
        [sys.executable, "-m", "polanon", "Umowę podpisał Łukasz Wiśniewski."],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    assert completed.returncode == 0
    both = completed.stdout.decode("utf-8")
    assert both.index("Umowę podpisał <OSOBA_1>.") < both.index("{")


def test_a_utf8_file_is_masked_with_file_option(capsys, tmp_path):
    path = tmp_path / "umowa.txt"
    path.write_bytes("Umowę podpisał Łukasz Wiśniewski.".encode())
    assert main(["--file", str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "Umowę podpisał <OSOBA_1>."
    assert json.loads(captured.err) == {"<OSOBA_1>": "Łukasz Wiśniewski"}


def test_a_cp1250_file_is_masked_with_file_option(capsys, tmp_path):
    path = tmp_path / "umowa.txt"
    path.write_bytes("Umowę podpisał Łukasz Wiśniewski.".encode("cp1250"))
    assert main(["--file", str(path)]) == 0
    assert capsys.readouterr().out.strip() == "Umowę podpisał <OSOBA_1>."


def test_a_missing_file_is_reported_and_fails(capsys, tmp_path):
    assert main(["--file", str(tmp_path / "missing.txt")]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_file_option_refuses_text_arguments(capsys, tmp_path):
    path = tmp_path / "umowa.txt"
    path.write_text("Jan Kowalski", encoding="utf-8")
    with pytest.raises(SystemExit) as exit_info:
        main(["--file", str(path), "Jan Kowalski"])
    assert exit_info.value.code == 2
    assert "cannot be combined" in capsys.readouterr().err


SIGNED = "Umowę podpisał Łukasz Wiśniewski, PESEL 50810112354."
SIGNED_MASKED = "Umowę podpisał <OSOBA_1>, PESEL <PESEL_1>."


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(SIGNED.encode("utf-16"), id="utf-16 with a byte order mark"),
        pytest.param(SIGNED.encode("utf-16-le"), id="utf-16-le without one"),
        pytest.param(SIGNED.encode("utf-16-be"), id="utf-16-be without one"),
        pytest.param(SIGNED.encode("utf-32"), id="utf-32 with a byte order mark"),
        pytest.param(SIGNED.encode("utf-8-sig"), id="utf-8 with a byte order mark"),
    ],
)
def test_unicode_files_are_decoded_by_their_bytes(data, capsys, tmp_path):
    """Windows PowerShell 5.1 writes UTF-16 with `>`, and its NULs used to hide every value."""
    path = tmp_path / "umowa.txt"
    path.write_bytes(data)
    assert main(["--file", str(path)]) == 0
    assert capsys.readouterr().out.strip() == SIGNED_MASKED


def test_piped_utf16_is_decoded_too(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", PipedInput(SIGNED.encode("utf-16")))
    assert main([]) == 0
    assert capsys.readouterr().out.strip() == SIGNED_MASKED


def test_one_cp1250_line_does_not_garble_a_utf8_file(capsys, tmp_path):
    """Decoding the whole file as cp1250 turned its UTF-8 names into mojibake that went out."""
    path = tmp_path / "umowa.txt"
    path.write_bytes((SIGNED + "\n").encode() + "Kwota: 100 zł.\n".encode("cp1250"))
    assert main(["--file", str(path)]) == 0
    assert capsys.readouterr().out.rstrip("\n").splitlines() == [SIGNED_MASKED, "Kwota: 100 zł."]


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        pytest.param(b"\x00\x01\x02 binary \x00\xff\x00", "NUL", id="binary"),
        pytest.param(b"Umowa \x81 podpisana", "neither UTF-8 nor cp1250", id="undefined in cp1250"),
        pytest.param(b"\xff\xfeU\x00m\x00o", "UTF-16", id="truncated utf-16"),
    ],
)
def test_input_that_cannot_be_decoded_for_certain_is_refused(data, reason, capsys, tmp_path):
    path = tmp_path / "umowa.txt"
    path.write_bytes(data)
    assert main(["--file", str(path)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert reason in captured.err


def test_crlf_line_endings_come_out_as_they_went_in(tmp_path):
    """Windows text mode turned CRLF into CR CR LF, double-spacing the masked document."""
    import subprocess
    import sys

    (tmp_path / "umowa.txt").write_bytes(b"PESEL 50810112354\r\nKoniec\r\n")
    completed = subprocess.run(
        [sys.executable, "-m", "polanon", "--file", "umowa.txt"],
        capture_output=True,
        check=False,
        cwd=tmp_path,
    )
    assert completed.returncode == 0
    assert completed.stdout == b"PESEL <PESEL_1>\r\nKoniec\r\n\n"


def test_mapping_option_writes_the_mapping_to_a_file(capsys, tmp_path):
    mapping = tmp_path / "mapping.json"
    assert main(["--mapping", str(mapping), SIGNED]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == SIGNED_MASKED
    assert captured.err == ""
    assert json.loads(mapping.read_text(encoding="utf-8")) == {
        "<OSOBA_1>": "Łukasz Wiśniewski",
        "<PESEL_1>": "50810112354",
    }


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_a_mapping_written_over_an_existing_file_is_readable_by_its_owner_only(tmp_path):
    """The mapping holds the originals, and a file that already existed kept its 0644."""
    mapping = tmp_path / "mapping.json"
    mapping.write_text("{}", encoding="utf-8")
    mapping.chmod(0o644)
    assert main(["--mapping", str(mapping), SIGNED]) == 0
    assert mapping.stat().st_mode & 0o777 == 0o600


def test_an_unwritable_mapping_fails_before_any_masked_text(capsys, tmp_path):
    assert main(["--mapping", str(tmp_path), SIGNED]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "cannot write" in captured.err


def test_a_directory_given_as_the_file_is_reported_with_a_reason(capsys, tmp_path):
    assert main(["--file", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "cannot read" in err
    assert "None" not in err


def test_no_standard_input_at_all_explains_itself(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", None)
    assert main([]) == 2
    assert "nothing to mask" in capsys.readouterr().err


# --- --restore and --json ---

MAPPING = {"<OSOBA_1>": "Łukasz Wiśniewski", "<PESEL_1>": "50810112354"}


def _mapping_file(tmp_path, mapping=MAPPING):
    path = tmp_path / "mapping.json"
    path.write_text(json.dumps(mapping, ensure_ascii=False), encoding="utf-8")
    return path


def test_restore_puts_the_originals_back_in_every_case(capsys, tmp_path):
    """An answer the model wrote comes back as the reader should see it, a person declined too."""
    path = _mapping_file(tmp_path)
    answer = "Odpisz <OSOBA_1:celownik>, PESEL <PESEL_1>."
    assert main(["--restore", "--mapping", str(path), answer]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "Odpisz Łukaszowi Wiśniewskiemu, PESEL 50810112354."
    assert captured.err == ""


def test_a_masked_file_comes_back_whole_with_its_mapping(capsys, tmp_path):
    mapping = tmp_path / "mapping.json"
    assert main(["--mapping", str(mapping), SIGNED]) == 0
    masked = tmp_path / "masked.txt"
    masked.write_text(capsys.readouterr().out, encoding="utf-8")
    assert main(["--restore", "--mapping", str(mapping), "--file", str(masked)]) == 0
    assert capsys.readouterr().out.strip() == SIGNED


def test_restore_leaves_a_token_the_mapping_does_not_hold_as_it_is(capsys, tmp_path):
    path = _mapping_file(tmp_path)
    assert main(["--restore", "--mapping", str(path), "<OSOBA_1> i <OSOBA_2>"]) == 0
    assert capsys.readouterr().out.strip() == "Łukasz Wiśniewski i <OSOBA_2>"


def test_restore_without_a_mapping_is_refused(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--restore", "<OSOBA_1>"])
    assert exit_info.value.code == 2
    assert "--restore needs --mapping" in capsys.readouterr().err


def test_restore_takes_no_option_of_the_masking(capsys, tmp_path):
    with pytest.raises(SystemExit):
        main(["--restore", "--ner", "--mapping", str(_mapping_file(tmp_path)), "<OSOBA_1>"])
    assert "--restore" in capsys.readouterr().err


@pytest.mark.parametrize("content", ['["<OSOBA_1>"]', '{"<OSOBA_1>": 7}', "nie json"])
def test_a_file_that_is_no_mapping_is_refused_without_quoting_it(capsys, tmp_path, content):
    path = tmp_path / "mapping.json"
    path.write_text(content, encoding="utf-8")
    assert main(["--restore", "--mapping", str(path), "<OSOBA_1>"]) == 2
    err = capsys.readouterr().err
    assert "is not a mapping" in err
    assert "OSOBA" not in err


def test_json_gives_the_masked_text_and_the_mapping_as_one_object(capsys):
    """A script reads one object from stdout instead of the text there and the mapping on
    stderr."""
    assert main(["--json", SIGNED]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"text": SIGNED_MASKED, "mapping": MAPPING}
    assert captured.err == ""


def test_json_with_a_mapping_file_keeps_the_mapping_out_of_stdout(capsys, tmp_path):
    mapping = tmp_path / "mapping.json"
    assert main(["--json", "--mapping", str(mapping), SIGNED]) == 0
    assert json.loads(capsys.readouterr().out) == {"text": SIGNED_MASKED}
    assert json.loads(mapping.read_text(encoding="utf-8")) == MAPPING


def test_json_with_restore_gives_the_restored_text(capsys, tmp_path):
    path = _mapping_file(tmp_path)
    assert main(["--restore", "--json", "--mapping", str(path), SIGNED_MASKED]) == 0
    assert json.loads(capsys.readouterr().out) == {"text": SIGNED}


def test_a_mapping_file_that_is_not_there_is_reported(capsys, tmp_path):
    assert main(["--restore", "--mapping", str(tmp_path / "missing.json"), "<OSOBA_1>"]) == 2
    assert "cannot read" in capsys.readouterr().err


# --- what is masked: --institutions and --skip ---

LETTER = "Pismo do Sądu Rejonowego w Rzeszowie, I Wydział Cywilny."
LETTER_READABLE = "Pismo do Sądu Rejonowego w <MIEJSCE_1>, I Wydział Cywilny."
PLOT = "Działka: GPS 50.0413, 21.9990, księga wieczysta WA1M/00012345/1, PESEL 50810112354."


class CourtModel(Guard):
    """Stands in for the spaCy model, which reads a court and its department as organisations."""

    name = "spacy_ner"

    def detect(self, text, enabled):
        if "ORG" not in enabled:
            return []
        found = []
        for phrase in ("Sądu Rejonowego w Rzeszowie", "I Wydział Cywilny"):
            start = text.find(phrase)
            if start >= 0:
                found.append(Span(start, start + len(phrase), "ORG", 0.85, self.name))
        return found


@pytest.fixture
def court_model(monkeypatch):
    """The command's guards with the stand-in for the model that --ner loads."""
    monkeypatch.setattr(
        cli, "default_guards", lambda **options: [*default_guards(with_ner=False), CourtModel()]
    )


@pytest.mark.usefixtures("court_model")
@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        pytest.param([], LETTER_READABLE, id="readable by default"),
        pytest.param(["--institutions", "readable"], LETTER_READABLE, id="readable"),
        pytest.param(["--institutions", "readable_with_town"], LETTER, id="readable_with_town"),
        pytest.param(["--institutions", "masked"], "Pismo do <FIRMA_1>, <FIRMA_2>.", id="masked"),
    ],
)
def test_institutions_says_what_a_court_s_name_becomes(argv, expected, capsys):
    assert main(["--ner", *argv, LETTER]) == 0
    assert capsys.readouterr().out.strip() == expected


def test_an_institutions_value_that_is_none_of_the_three_is_refused(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--institutions", "readable_with_towns", LETTER])
    assert exit_info.value.code == 2
    assert "readable_with_town" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["GPS", "gps", "COORDINATES", "Coordinates"])
def test_skip_leaves_a_type_readable_by_its_name_or_its_token_s_label(name, capsys):
    assert main(["--skip", name, PLOT]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == (
        "Działka: GPS 50.0413, 21.9990, księga wieczysta <KW_1>, PESEL <PESEL_1>."
    )
    assert json.loads(captured.err) == {"<KW_1>": "WA1M/00012345/1", "<PESEL_1>": "50810112354"}


def test_skip_may_be_given_many_times(capsys):
    assert main(["--skip", "GPS", "--skip", "land_register", PLOT]) == 0
    assert capsys.readouterr().out.strip() == (
        "Działka: GPS 50.0413, 21.9990, księga wieczysta WA1M/00012345/1, PESEL <PESEL_1>."
    )


def test_skip_takes_away_from_the_default_and_never_turns_a_type_on(monkeypatch):
    """DATE is off by default and stays off; a type a custom guard declares stays on."""

    class EmployeeGuard(Guard):
        name = "employee"
        entity_types = frozenset({"EMPLOYEE_ID"})

        def detect(self, text, enabled):
            return []

    monkeypatch.setattr(
        cli, "default_guards", lambda **options: [*default_guards(with_ner=False), EmployeeGuard()]
    )
    options = argparse.Namespace(
        ner=False,
        spacy_model="pl_core_news_md",
        paranoid=False,
        institutions="readable",
        skip=["COORDINATES", "DATE", "COORDINATES"],
    )
    anonymizer = cli._anonymizer(options)
    assert anonymizer.enabled == (DEFAULT_ENABLED | {"EMPLOYEE_ID"}) - {"COORDINATES"}
    assert cli._anonymizer(argparse.Namespace(**{**vars(options), "skip": []})).enabled == (
        DEFAULT_ENABLED | {"EMPLOYEE_ID"}
    )


@pytest.mark.parametrize("name", ["GSP", "PERSONS", ""])
def test_a_type_that_is_none_is_refused_with_every_name_that_is(name, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--skip", name, PLOT])
    assert exit_info.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "is no entity type" in captured.err
    assert "COORDINATES (GPS)" in captured.err
    assert "LAND_REGISTER (KW)" in captured.err


def test_restore_takes_no_choice_of_what_to_mask(capsys, tmp_path):
    for option in (["--skip", "GPS"], ["--institutions", "masked"]):
        with pytest.raises(SystemExit):
            main(["--restore", *option, "--mapping", str(_mapping_file(tmp_path)), "<OSOBA_1>"])
        assert "--restore finds nothing" in capsys.readouterr().err


@pytest.fixture(scope="module")
def polish():
    """The guards with pl_core_news_md, which loads once for the module."""
    return default_guards()


@pytest.mark.slow
@pytest.mark.skipif(not ner_available(), reason="pl_core_news_md is not installed")
def test_the_polish_model_leaves_a_court_s_name_as_institutions_says(polish, capsys, monkeypatch):
    monkeypatch.setattr(cli, "default_guards", lambda **options: polish)
    assert main(["--ner", LETTER]) == 0
    assert capsys.readouterr().out.strip() == LETTER_READABLE
    assert main(["--ner", "--institutions", "readable_with_town", LETTER]) == 0
    assert capsys.readouterr().out.strip() == LETTER
    assert main(["--ner", "--institutions", "masked", LETTER]) == 0
    masked = capsys.readouterr().out
    assert "<FIRMA_1>" in masked
    assert not any(word in masked for word in ("Sądu", "Rzeszow", "Wydział"))


@pytest.mark.parametrize("options", [[], ["--restore", "--mapping", "mapping.json"], ["--json"]])
def test_a_file_named_without_its_option_is_refused(options, tmp_path, monkeypatch, capsys):
    """``polanon umowa.txt`` masked the name of the file, printed it and ended with 0."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "umowa.txt").write_text(TEXT, encoding="utf-8")
    (tmp_path / "mapping.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as exit_info:
        main([*options, "umowa.txt"])
    assert exit_info.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "name it with --file umowa.txt" in captured.err


def test_words_that_are_no_file_are_masked_as_before(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "umowa.txt").write_text(TEXT, encoding="utf-8")
    (tmp_path / "Kowalski").mkdir()
    for words in (["Umowa", "umowa.txt"], ["Kowalski"], ["brak.txt"], ["x" * 5000], ["a\0b"]):
        assert main(words) == 0
        assert capsys.readouterr().out == " ".join(words) + "\n"
    # The way the message gives to mask the name itself.
    monkeypatch.setattr("sys.stdin", io.StringIO("umowa.txt"))
    assert main([]) == 0
    assert capsys.readouterr().out == "umowa.txt\n"


def test_an_empty_file_is_named_not_answered_with_the_option_it_came_by(tmp_path, capsys):
    path = tmp_path / "pusty.txt"
    path.write_text(" \n", encoding="utf-8")
    assert main(["--file", str(path)]) == 2
    assert capsys.readouterr().err == f"nothing to mask: {path} holds no text\n"
