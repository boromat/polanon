"""Neutral names for masked copies: the table mask_files fills, and --neutral-names."""

import json
import os

import pytest

from polanon import Anonymizer, default_guards
from polanon.__main__ import main
from polanon.docs import UnsupportedFileError, mask_files, original_name, restore_file
from tests.docs_files import docx_of, pdf_with_text

PASSWORD = "zmyślone hasło do testu"
TEXT = "Umowę podpisała Anna Nowak."


@pytest.fixture(scope="module")
def anonymizer():
    return Anonymizer(default_guards(with_ner=False))


def _write(path, text=TEXT):
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_the_copies_are_numbered_in_order_and_the_table_names_the_originals(tmp_path, anonymizer):
    pytest.importorskip("docx")
    pytest.importorskip("pypdf")
    contract = tmp_path / "umowa Anna Nowak.DOCX"
    docx_of(contract, f"<w:p><w:r><w:t>{TEXT}</w:t></w:r></w:p>")
    scan = tmp_path / "aneks Nowak.pdf"
    pdf_with_text(scan, "Aneks: Anna Nowak")
    note = _write(tmp_path / "notatka.v2.md")
    names = {}
    mapping = mask_files([contract, scan, note], tmp_path / "out", anonymizer, neutral_names=names)
    assert mapping == {"<OSOBA_1>": "Anna Nowak"}  # what it returned before
    assert names == {
        "dokument-1.DOCX": "umowa Anna Nowak.DOCX",
        "dokument-2.txt": "aneks Nowak.pdf",
        "dokument-3.md": "notatka.v2.md",
    }
    assert list(names) == ["dokument-1.DOCX", "dokument-2.txt", "dokument-3.md"]
    assert sorted(os.listdir(tmp_path / "out")) == sorted(names)
    assert original_name("gotowe/dokument-2.txt", names) == "aneks Nowak.txt"
    back = tmp_path / original_name("dokument-3.md", names).replace("v2", "v3")
    restore_file(tmp_path / "out" / "dokument-3.md", back, mapping)
    assert back.read_text(encoding="utf-8") == TEXT


def test_without_a_table_the_copies_keep_their_names(tmp_path, anonymizer):
    note = _write(tmp_path / "Anna Nowak.txt")
    assert mask_files([note], tmp_path / "out", anonymizer) == {"<OSOBA_1>": "Anna Nowak"}
    assert os.listdir(tmp_path / "out") == ["Anna Nowak.txt"]


def test_two_files_of_one_name_get_two_numbers_and_a_case_goes_on(tmp_path, anonymizer):
    first, second = _write(tmp_path / "a" / "n.txt"), _write(tmp_path / "b" / "n.txt")
    names = {}
    mapping = mask_files([first, second], tmp_path / "out", anonymizer, neutral_names=names)
    mask_files([first], tmp_path / "out", anonymizer, mapping, neutral_names=names)
    assert names == dict.fromkeys(["dokument-1.txt", "dokument-2.txt", "dokument-3.txt"], "n.txt")


def test_a_copy_of_another_case_is_not_written_over(tmp_path, anonymizer):
    note = _write(tmp_path / "Anna Nowak.txt")
    there = _write(tmp_path / "out" / "dokument-1.txt", "inna sprawa")
    names = {}
    with pytest.raises(FileExistsError) as caught:
        mask_files([note], tmp_path / "out", anonymizer, neutral_names=names)
    assert caught.value.filename == str(there)
    assert "Nowak" not in str(caught.value)
    assert there.read_text(encoding="utf-8") == "inna sprawa"
    assert names == {}


def test_a_failure_leaves_no_copy_without_its_name(tmp_path, anonymizer):
    good, bad = _write(tmp_path / "a.txt"), tmp_path / "b.txt"
    bad.write_bytes(b"PESEL \x81\x90")
    names = {}
    with pytest.raises(UnsupportedFileError):
        mask_files([good, bad], tmp_path / "out", anonymizer, neutral_names=names)
    assert names == {}
    assert os.listdir(tmp_path / "out") == []


def test_a_table_that_is_no_dict_and_a_file_it_does_not_name_are_refused(tmp_path, anonymizer):
    note = _write(tmp_path / "a.txt")
    with pytest.raises(TypeError, match="neutral_names is a dict"):
        mask_files([note], tmp_path / "out", anonymizer, neutral_names=True)
    with pytest.raises(ValueError, match="no such file"):
        original_name("dokument-9.txt", {"dokument-1.txt": "a.txt"})
    with pytest.raises(TypeError, match="neutral_names is the dict"):
        original_name("dokument-9.txt", ["a.txt"])


def test_a_name_in_the_table_never_leads_out_of_the_directory():
    assert original_name("dokument-1.txt", {"dokument-1.txt": "../../tajne/a.txt"}) == "a.txt"


# --- the command line ---


def _cli(*args):
    return main([str(arg) for arg in args])


def test_the_command_keeps_the_names_off_the_terminal_and_gives_them_back(tmp_path, capsys):
    note = _write(tmp_path / "umowa Anna Nowak.txt")
    out, back = tmp_path / "out", tmp_path / "gotowe"
    names, mapping = tmp_path / "nazwy.json", tmp_path / "m.json"
    kept = ["--neutral-names", names, "--mapping", mapping]
    assert _cli("--file", note, "--out", out, *kept) == 0
    shown = capsys.readouterr()
    assert shown.out.splitlines() == [str(out / "dokument-1.txt")]
    assert shown.err == ""
    table = json.loads(names.read_text(encoding="utf-8"))
    assert table == {"dokument-1.txt": "umowa Anna Nowak.txt"}

    copy = out / "dokument-1.txt"
    assert _cli("--restore", "--file", copy, "--out", back, *kept) == 0
    shown = capsys.readouterr()
    assert shown.out.splitlines() == [str(back)]
    assert (back / "umowa Anna Nowak.txt").read_text(encoding="utf-8") == TEXT
    # The second time the file is there, and the message does not say what it is called.
    assert _cli("--restore", "--file", copy, "--out", back, *kept) == 2
    again = capsys.readouterr()
    assert f"cannot write {copy} into {back}" in again.err
    assert "Nowak" not in shown.out + shown.err + again.out + again.err


def test_beside_a_key_file_the_table_is_encrypted_and_goes_on(tmp_path, capsys, monkeypatch):
    pytest.importorskip("cryptography")
    from polanon.keyfile import load_mapping

    monkeypatch.setenv("POLANON_KEY_PASSWORD", PASSWORD)
    first, second = _write(tmp_path / "Anna Nowak.txt"), _write(tmp_path / "Nowak.md")
    out, key, names = tmp_path / "out", tmp_path / "s.key", tmp_path / "n.key"
    kept = ["--out", out, "--save-key", key, "--neutral-names", names]
    assert _cli("--file", first, *kept) == 0
    assert b"Nowak" not in names.read_bytes()
    assert _cli("--file", second, "--key", key, *kept) == 0
    assert load_mapping(names, PASSWORD) == {
        "dokument-1.txt": "Anna Nowak.txt",
        "dokument-2.md": "Nowak.md",
    }
    assert capsys.readouterr().out.splitlines() == [
        str(out / "dokument-1.txt"),
        str(out / "dokument-2.md"),
    ]
    # Without the key of the case the table is neither read nor written over.
    written = names.read_bytes()
    plain = ["--mapping", tmp_path / "m.json", "--neutral-names", names]
    assert _cli("--file", first, "--out", out, *plain) == 2
    assert "is encrypted" in capsys.readouterr().err
    assert names.read_bytes() == written
    # Restoring with a plain mapping takes the password for the table alone.
    (tmp_path / "m.json").write_text('{"<OSOBA_1>": "Anna Nowak"}', encoding="utf-8")
    back = tmp_path / "gotowe"
    assert _cli("--restore", "--file", out / "dokument-2.md", "--out", back, *plain) == 0
    assert os.listdir(back) == ["Nowak.md"]


def test_no_copy_is_left_when_the_table_cannot_be_kept(tmp_path, capsys):
    note = _write(tmp_path / "a.txt")
    args = ["--neutral-names", tmp_path / "brak" / "n.json", "--mapping", tmp_path / "m.json"]
    assert _cli("--file", note, "--out", tmp_path / "out", *args) == 2
    assert os.listdir(tmp_path / "out") == []
    assert not (tmp_path / "m.json").exists()


def test_a_report_is_not_written_over_a_restored_file(tmp_path, capsys):
    copy = _write(tmp_path / "dokument-1.txt", "<OSOBA_1>")
    (tmp_path / "m.json").write_text('{"<OSOBA_1>": "Anna Nowak"}', encoding="utf-8")
    (tmp_path / "n.json").write_text('{"dokument-1.txt": "Nowak.txt"}', encoding="utf-8")
    out = tmp_path / "out"
    args = ["--mapping", tmp_path / "m.json", "--neutral-names", tmp_path / "n.json"]
    args += ["--report", out / "Nowak.txt"]
    assert _cli("--restore", "--file", copy, "--out", out, *args) == 2
    shown = capsys.readouterr()
    assert "written over a restored file" in shown.err
    assert "Nowak" not in shown.out + shown.err
    assert not out.exists()


def test_a_renamed_answer_keeps_its_name_and_it_is_said(tmp_path, capsys):
    answer = _write(tmp_path / "odpowiedz.txt", "<OSOBA_1>")
    (tmp_path / "m.json").write_text('{"<OSOBA_1>": "Anna Nowak"}', encoding="utf-8")
    (tmp_path / "n.json").write_text('{"dokument-1.txt": "Nowak.txt"}', encoding="utf-8")
    args = ["--mapping", tmp_path / "m.json", "--neutral-names", tmp_path / "n.json"]
    assert _cli("--restore", "--file", answer, "--out", tmp_path / "out", *args) == 0
    shown = capsys.readouterr()
    assert shown.out.splitlines() == [str(tmp_path / "out" / "odpowiedz.txt")]
    assert "it keeps its name" in shown.err


def test_a_file_that_is_no_table_is_not_written_over(tmp_path, capsys):
    """A mapping is a JSON object of texts as well."""
    note = _write(tmp_path / "a.txt")
    for held in ('{"<OSOBA_1>": "Anna Nowak"}', "[1]", "no JSON"):
        other = _write(tmp_path / "inne.json", held)
        args = ["--mapping", tmp_path / "m.json", "--neutral-names", other]
        assert _cli("--file", note, "--out", tmp_path / "out", *args) == 2
        err = capsys.readouterr().err
        assert "is not a table of names" in err
        assert "Nowak" not in err
        assert other.read_text(encoding="utf-8") == held
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--file", "a.txt"], "add --out"),
        (["--file", "a.txt", "--out", "kopia.txt"], "--out is their directory"),
        (["--file", "a.txt", "--out", "out", "--mapping", "n.json"], "would be written over"),
        (
            ["--file", "a.txt", "--out", "out", "--mapping", "out/dokument-7.json"],
            "would be written over",
        ),
        (
            ["--restore", "--file", "a.txt", "--out", "out", "--mapping", "n.json"],
            "would be written over",
        ),
    ],
)
def test_options_that_do_not_go_with_neutral_names_are_refused(
    tmp_path, monkeypatch, capsys, args, message
):
    monkeypatch.chdir(tmp_path)
    if "--restore" in args:
        args = [*args, "--report", "n.json"]
    with pytest.raises(SystemExit):
        _cli(*args, "--neutral-names", "n.json")
    assert message in capsys.readouterr().err
