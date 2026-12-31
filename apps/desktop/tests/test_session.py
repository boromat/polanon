"""One case without a server: files, text, one label for one person, and words added by hand."""

import html
import io
import threading
import zipfile

import pytest
from conftest import SECRETS
from polanon import NerModelUnavailableError

from polanon_desktop import session as module
from polanon_desktop.session import MAX_FILES, Engine, Session, TooManyFilesError


def whole(path):
    """Everything a file holds, as text: every member of an Office file, or the file."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            parts = [archive.read(n).decode("utf-8", "replace") for n in archive.namelist()]
        # XML writes "<OSOBA_1>" as "&lt;OSOBA_1&gt;".
        return html.unescape("\n".join(parts))
    return path.read_bytes().decode("utf-8")


def answer(session, text):
    return "".join(piece for piece, _ in session.restore(text))


# ---------- Text ----------


def test_text_is_masked_and_comes_back(session):
    text = "Faktura dla Jana Kowalskiego, PESEL 50810112354, zamieszkałego w Gdańsku."
    out = session.mask(text)
    assert out["masked"] == (
        "Faktura dla <OSOBA_1:dopełniacz>, PESEL <PESEL_1>, zamieszkałego w <MIEJSCE_1>."
    )
    assert out["mapping"]["<OSOBA_1>"] == "Jan Kowalski"
    assert answer(session, out["masked"]) == text
    assert session.restore("Dla <OSOBA_1:celownik>.") == [
        ["Dla ", None],
        ["Janowi Kowalskiemu", "<OSOBA_1:celownik>"],
        [".", None],
    ]


def test_an_answer_with_a_label_nobody_gave_is_left_alone(session):
    session.mask("Jan Kowalski")
    assert session.restore("<OSOBA_7> i <OSOBA_1>") == [
        ["<OSOBA_7> i ", None],
        ["Jan Kowalski", "<OSOBA_1>"],
        ["", None],
    ]


def test_the_rules_alone_when_the_model_is_not_there(monkeypatch):
    real = module.default_guards

    def without_the_model(*, with_ner):
        if with_ner:
            raise NerModelUnavailableError("not installed")
        return real(with_ner=False)

    monkeypatch.setattr(module, "default_guards", without_the_model)
    fallen_back = Engine()
    assert fallen_back.ner is False
    with Session(fallen_back) as case:
        assert case.mask("Jan Kowalski jest w Gdańsku.")["masked"] == "<OSOBA_1> jest w Gdańsku."


def test_a_model_that_does_not_load_is_no_reason_not_to_start(monkeypatch):
    real = Engine._load

    def broken(*, with_ner):
        if with_ner:
            raise RuntimeError("made for another spaCy")
        return real(with_ner=False)

    monkeypatch.setattr(Engine, "_load", staticmethod(broken))
    assert Engine().ner is False


# ---------- Files ----------


@pytest.mark.parametrize(
    ("name", "out"),
    [
        ("umowa.docx", "umowa.docx"),
        ("klienci.xlsx", "klienci.xlsx"),
        ("pismo.pdf", "pismo.txt"),
        ("lista.csv", "lista.csv"),
        ("dane.json", "dane.json"),
        ("notatka.txt", "notatka.txt"),
    ],
)
def test_every_kind_of_file_is_masked(session, add, samples, name, out):
    entry = add(name, (samples / name).read_bytes())
    assert (entry["error"], entry["out"], entry["cut"]) == ("", out, False)
    assert entry["count"] >= 1
    text = whole(session.masked_file(entry["id"]))
    assert "<OSOBA_1" in text
    assert "<OSOBA_1" in entry["preview"]
    assert [s for s in SECRETS if s in text or s in entry["preview"]] == []


def test_word_keeps_its_formatting(session, add, samples):
    from docx import Document

    entry = add("umowa.docx", (samples / "umowa.docx").read_bytes())
    document = Document(str(session.masked_file(entry["id"])))
    assert document.paragraphs[0].style.name == "Heading 1"
    runs = document.paragraphs[1].runs
    assert (runs[1].text, runs[1].bold) == ("<OSOBA_1>", True)
    assert document.tables[0].cell(0, 1).text == "<EMAIL_1>"


def test_excel_keeps_its_formulas(session, add, samples):
    from openpyxl import load_workbook

    entry = add("klienci.xlsx", (samples / "klienci.xlsx").read_bytes())
    sheet = load_workbook(str(session.masked_file(entry["id"]))).active
    assert sheet["A2"].value == "<OSOBA_1>"
    assert (sheet["C2"].value, sheet["D2"].value) == (1200.5, "=C2*2")


def test_one_person_has_one_label_in_text_and_files(session, add, samples):
    for name in ("umowa.docx", "klienci.xlsx", "pismo.pdf", "lista.csv", "dane.json"):
        assert "<OSOBA_1" in add(name, (samples / name).read_bytes())["preview"]
    out = session.mask("Odpisz Janowi Kowalskiemu i Annie Nowak.")
    assert out["masked"] == "Odpisz <OSOBA_1:celownik> i <OSOBA_2:celownik>."
    people = [value for token, value in out["mapping"].items() if "OSOBA" in token]
    assert people == ["Jan Kowalski", "Anna Nowak"]


def test_a_value_a_later_file_gives_away_is_masked_in_the_earlier_one(rules, add):
    with Session(rules) as case:
        first = add("pierwszy.txt", "Dzwonił Brzęczyszczykiewicz.", into=case)
        assert "Brzęczyszczykiewicz" in first["preview"], "nothing tells a name here yet"
        add("drugi.txt", "Klient: pan Adam Brzęczyszczykiewicz.", into=case)
        listed = case.files()["files"]
        assert "Brzęczyszczykiewicz" not in listed[0]["preview"]
        assert "Brzęczyszczykiewicz" not in whole(case.masked_file(first["id"]))


def test_removing_a_file_forgets_it(session, add):
    first = add("a.txt", "Anna Nowak")
    second = add("b.txt", "Jan Kowalski")
    assert second["preview"] == "<OSOBA_2>"
    folder = session.masked_file(first["id"]).parent
    left = session.remove_file(first["id"])["files"]
    assert [entry["preview"] for entry in left] == ["<OSOBA_1>"]
    assert not folder.exists()
    assert session.masked_file(first["id"]) is None
    assert "Anna Nowak" not in session.mask("x")["mapping"].values()


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("skan.jpg", "ocr_unavailable"),
        ("skan.pdf", "ocr_unavailable"),
        ("stary.doc", "unsupported"),
        ("zepsuty.docx", "unreadable"),
    ],
)
def test_a_file_that_cannot_be_read_says_why(session, add, samples, name, reason):
    entry = add(name, (samples / name).read_bytes())
    assert (entry["error"], entry["out"], entry["preview"]) == (reason, "", "")
    assert session.masked_file(entry["id"]) is None
    # The files beside it are masked all the same.
    assert add("a.txt", "Jan Kowalski")["preview"] == "<OSOBA_1>"


def test_an_error_nobody_expected_is_one_word(session, add, monkeypatch, caplog):
    def broken(*arguments):
        raise ValueError("Jan Kowalski, line 1")

    monkeypatch.setattr(module, "mask_file", broken)
    assert add("a.txt", "Jan Kowalski")["error"] == "failed"
    assert "Kowalski" not in caplog.text


def test_a_scan_is_read_where_ocr_is(session, add, monkeypatch):
    monkeypatch.setattr("polanon.docs.ocr.ocr_available", lambda: True)
    monkeypatch.setattr("polanon.docs.ocr.ocr_image", lambda path: "Jan Kowalski, tel. 600 100 200")
    entry = add("skan.jpg", b"a picture")
    assert (entry["error"], entry["out"]) == ("", "skan.txt")
    assert entry["preview"] == "<OSOBA_1>, tel. <TELEFON_1>"


def test_a_long_file_is_previewed_in_part_and_masked_whole(session, add):
    entry = add("dlugi.txt", "Zwykłe zdanie o pogodzie.\n" * 400 + "Jan Kowalski\n")
    assert entry["cut"]
    assert len(entry["preview"]) == module.PREVIEW_CHARS
    assert entry["count"] == 1
    assert whole(session.masked_file(entry["id"])).endswith("<OSOBA_1>\n")


@pytest.mark.parametrize(
    "name",
    [
        "../../ucieczka.txt",
        "..\\..\\ucieczka.txt",
        "/etc/ucieczka.txt",
        "C:\\Windows\\ucieczka.txt",
        "CON.txt",
        "a:b.txt",
        "x" * 400 + ".txt",
        "nowa\nlinia.txt",
    ],
)
def test_no_name_leads_out_of_the_directory(session, add, name):
    entry = add(name, "Jan Kowalski")
    assert entry["preview"] == "<OSOBA_1>"
    path = session.masked_file(entry["id"])
    assert path.resolve().is_relative_to(session.folder.resolve())
    assert not set("/\\\n") & set(entry["name"] + entry["out"])
    # What a file is called says who it is about, so no name reaches the disk.
    assert {p.name for p in session.folder.rglob("*") if p.is_file()} == {
        "source.txt",
        "masked.txt",
    }


@pytest.mark.parametrize("name", ["", "..", ".", "...", "///"])
def test_a_file_without_a_name_gets_one(session, add, name):
    assert add(name, "x")["name"] == "plik"


def test_an_id_that_is_no_id_is_refused(session):
    for file_id in ("", "../f1", "a b", "f" * 65):
        with pytest.raises(ValueError, match="no file id"):
            session.add_file(file_id, "a.txt", session.upload_path())


def test_the_case_holds_so_many_files_and_no_more(rules, add):
    with Session(rules) as case:
        for number in range(MAX_FILES):
            add(f"{number}.txt", f"Notatka {number}", into=case)
        with pytest.raises(TooManyFilesError):
            add("za-duzo.txt", "x", into=case)
        assert len(case.files()["files"]) == MAX_FILES
        assert not list(case.folder.glob("upload-*"))


def test_nothing_is_left_on_the_disk(engine, samples):
    with Session(engine) as case:
        for number, path in enumerate(sorted(samples.iterdir())):
            upload = case.upload_path()
            upload.write_bytes(path.read_bytes())
            case.add_file(f"f{number}", path.name, upload)
        folder = case.folder
        assert list(folder.iterdir())
    assert not folder.exists()
    case.close()  # twice is as good as once


def test_calls_from_many_threads_leave_one_case(session, add):
    add("a.txt", "Jan Kowalski")
    failures = []

    def work(number):
        try:
            for _ in range(5):
                session.mask(f"Jan Kowalski i Anna Nowak {number}")
                session.set_terms([f"słowo{number}"])
        except Exception as exc:
            failures.append(exc)

    threads = [threading.Thread(target=work, args=(number,)) for number in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert failures == []
    assert session.files()["files"][0]["preview"] == "<OSOBA_1>"


# ---------- Hide this too ----------


def test_a_word_named_by_hand_is_hidden_everywhere(session, add):
    note = add("notatka.txt", "Kod sprawy: tulipan. Dzwonił klient.")
    assert "tulipan" in note["preview"]
    state = session.set_terms(["tulipan", " tulipan ", "x", "<OSOBA_1>", ""])
    assert state["terms"] == ["tulipan"]
    assert "tulipan" not in state["files"][0]["preview"]
    assert "tulipan" not in whole(session.masked_file(note["id"]))
    out = session.mask("Hasło brzmi tulipan.")
    assert "tulipan" not in out["masked"]
    assert answer(session, out["masked"]) == "Hasło brzmi tulipan."
    assert "tulipan" in session.set_terms([])["files"][0]["preview"]


# ---------- Don't hide this ----------


def test_a_name_masked_by_mistake_is_uncovered_everywhere(session, add):
    note = add("notatka.txt", "Szkolenie z programu Zefirex w Gdańsku.")
    text = "Piszemy w Zefirexie, spotkanie w Gdańsku."
    assert "Gdańsk" not in session.mask(text)["masked"]
    state = session.set_kept(["Gdańsk"])
    assert (state["kept"], state["refused"]) == (["Gdańsk"], [])
    # Every case of the word is covered by one of them.
    assert "w Gdańsku" in state["files"][0]["preview"]
    assert "w Gdańsku" in whole(session.masked_file(note["id"]))
    out = session.mask(text)
    assert "w Gdańsku" in out["masked"]
    assert out["still"] == []
    assert "Gdańsk" not in session.set_kept([])["files"][0]["preview"]
    assert "Gdańsk" not in session.mask(text)["masked"]


@pytest.mark.parametrize(
    ("word", "reason"),
    [
        ("Jan Kowalski", "person"),
        ("Kowalski", "person"),
        ("Kowalskiego", "person"),
        ("Ziaja", "person"),
        ("50810112354", "identifier"),
        ("508 101 12354", "identifier"),
        ("jan.kowalski@example.com", "identifier"),
        ("Lipowa", "identifier"),
        ("Kraków", "part"),
        ("pogoda", "not_hidden"),
        ("tulipan", "yours"),
        ("x", "invalid"),
        ("<OSOBA_1>", "invalid"),
    ],
)
def test_what_is_not_uncovered_says_why(session, add, word, reason):
    add("a.txt", "Umowę podpisał Jan Kowalski, PESEL 50810112354, jan.kowalski@example.com.")
    session.set_terms(["tulipan"])
    text = (
        "Pani Ziaja, ul. Lipowa 5, 00-950 Warszawa. Fundacja Zielony Kraków zaprasza. "
        "Jaka pogoda? Kod: tulipan."
    )
    before = session.mask(text)
    state = session.set_kept([word])
    assert state["refused"] == [{"word": word, "reason": reason}]
    assert state["kept"] == []
    assert session.mask(text)["masked"] == before["masked"]


def test_one_word_refused_does_not_take_the_others_with_it(session):
    session.mask("Jan Kowalski mieszka w Gdańsku.")
    state = session.set_kept(["Kowalski", "Gdańsk"])
    assert state["kept"] == ["Gdańsk"]
    assert [entry["word"] for entry in state["refused"]] == ["Kowalski"]


def test_a_word_uncovered_earlier_that_a_new_text_hides_says_so(session):
    session.mask("Kupiłem krem w sklepie Ziaja w Gdańsku.")
    session.set_kept(["Gdańsk"])
    # The same letters are somebody's name here, and the rules have evidence of it.
    out = session.mask("Pani Anna Gdańsk prosi o kontakt.")
    assert "Gdańsk" not in out["masked"]
    session.set_kept(["Gdańsk", "Ziaja"])
    out = session.mask("Pani Gdańsk prosi o kontakt.")
    assert "Gdańsk" not in out["masked"]
    assert {"word": "Gdańsk", "reason": "person"} in out["still"]


def test_hiding_a_word_takes_it_off_the_other_list(session):
    session.mask("Spotkanie w Gdańsku.")
    assert session.set_kept(["Gdańsk"])["kept"] == ["Gdańsk"]
    state = session.set_terms(["Gdańsku"])
    assert (state["terms"], state["kept"]) == (["Gdańsku"], [])
    assert "Gdańsku" not in session.mask("Spotkanie w Gdańsku.")["masked"]


def test_a_workbook_is_masked_again_from_the_original(session, add):
    """Masking a masked copy again would lose what the first label stood for."""
    from openpyxl import Workbook, load_workbook

    book = Workbook()
    book.active.append(["Uwagi", "Siedziba w Gdańsku."])
    held = io.BytesIO()
    book.save(held)
    entry = add("uwagi.xlsx", held.getvalue())
    assert "Gdańsk" not in entry["preview"]
    session.set_terms(["Uwagi"])
    session.set_terms([])
    assert session.set_kept(["Gdańsk"])["kept"] == ["Gdańsk"]
    cells = load_workbook(str(session.masked_file(entry["id"]))).active
    assert [cell.value for cell in cells[1]] == ["Uwagi", "Siedziba w Gdańsku."]
