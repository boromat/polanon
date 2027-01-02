"""The interface in a real browser against the app's own server.

    pytest apps/desktop/tests/test_ui.py --browser chromium --browser firefox --browser webkit

All data is invented.
"""

import html
import json
import re
import threading
import time
import zipfile
from pathlib import Path

import pytest
from conftest import SECRETS

pytest.importorskip("playwright")

from playwright.sync_api import Page, expect

from polanon_desktop.server import Server, ui_folder
from polanon_desktop.session import Session


@pytest.fixture(autouse=True)
def _nothing_leaves(page: Page, request):
    """Holds for every test here: no request to another origin, and no error in the console."""
    requested, errors = [], []
    page.on("request", lambda sent: requested.append(sent.url))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield
    # The page's own origin is the one its script came from.
    own = {url.rsplit("/", 2)[0] for url in requested if url.endswith("/tool.js")}
    assert len(own) == 1, own
    allowed = (f"{own.pop()}/",)
    refused = request.node.get_closest_marker("tries_another_origin")
    outside = [url for url in requested if not url.removeprefix("blob:").startswith(allowed)]
    assert outside == ([] if refused is None else list(refused.args))
    if request.node.get_closest_marker("console_errors") is None:
        assert errors == []


def wait_for_tool(page: Page) -> None:
    """Go from the chat, which the page opens with, to the tool."""
    page.wait_for_selector("body[data-started]")
    menu = page.locator(".menu-button:visible")
    if menu.count():  # in a narrow window the way there is behind a button
        menu.click()
    page.click("#open-tool")
    page.wait_for_selector('#try-state[data-state="ready"]', timeout=60_000)


EXAMPLE = (
    "Faktura dla Jana Kowalskiego, PESEL 50810112354, e-mail jan.kowalski@example.com, "
    "konto PL61 1090 1014 0000 0712 1981 2874."
)


def open_tool(page: Page, server: Server) -> None:
    """Open the page, and wait until PolAnon has masked a text.

    The waits read the page through locators: its own security rule forbids evaluating a string as
    a script, which is how a browser would otherwise be polled.
    """
    page.goto(server.url)
    wait_for_tool(page)
    page.fill("#try-input", EXAMPLE)
    expect(page.locator("#try-masked code.tok").first).to_be_visible(timeout=60_000)


def add_files(page: Page, *paths: Path) -> None:
    rows = page.locator("#try-file-list li")
    before = rows.count()
    page.set_input_files("#try-files", [str(path) for path in paths])
    expect(rows).to_have_count(before + len(paths))
    expect(page.locator('#try-file-list li[data-state="pending"]')).to_have_count(0, timeout=60_000)


def unpacked(path: Path) -> str:
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            parts = [archive.read(n).decode("utf-8", "replace") for n in archive.namelist()]
        return html.unescape("\n".join(parts))
    return path.read_bytes().decode("utf-8", "replace")


def download(page: Page, name: str, folder: Path) -> Path:
    row = page.locator("#try-file-list li", has_text=name)
    with page.expect_download() as caught:
        row.locator("button[data-download]").click()
    target = folder / caught.value.suggested_filename
    caught.value.save_as(target)
    return target


# ---------- Text ----------


#: What explains, in the form the website shows. The app shows none of it.
PROSE = [
    *(".panel-title .n", ".chips button", "#try-input-hint", "#try-hide-hint", "#try-keep-hint"),
    *("#try-answer-hint", "#try-private", "#try-table-title span"),
]


def test_the_app_shows_the_working_parts_alone(page: Page, server) -> None:
    page.goto(server.url)
    wait_for_tool(page)
    for field in ("#try-input", "#try-answer"):
        expect(page.locator(field)).to_have_value("")
    expect(page.locator("#try-masked")).to_have_text("")
    page.fill("#try-input", EXAMPLE)
    expect(page.locator("#try-table")).to_be_visible()
    for selector in PROSE:
        expect(page.locator(f"#tool-page {selector}")).to_have_count(0)
    expect(page.locator("#tool-page [aria-describedby]")).to_have_count(1)  # the kinds of files
    expect(page.locator("#try-mode")).to_be_hidden()
    # The state, and one note.
    expect(page.locator("#tool-page p:not(.sr-only):visible")).to_have_count(2)
    for part in ("input", "drop", "copy", "term", "hide", "keep", "answer", "copy-restored"):
        expect(page.locator(f"#try-{part}")).to_be_visible()


@pytest.fixture
def whole(page: Page):
    """The form the website shows, on the app's engine: without the switch the app sets."""

    def without_the_switch(route):
        answer = route.fetch()
        assert answer.text().count("    compact: true,\n") == 1
        route.fulfill(response=answer, body=answer.text().replace("    compact: true,\n", ""))

    page.route("**/engine-http.js", without_the_switch)


def open_whole(page: Page, server: Server) -> None:
    page.goto(server.url)
    wait_for_tool(page)
    expect(page.locator("#try-masked code.tok").first).to_be_visible(timeout=60_000)


def test_without_the_switch_everything_is_explained(page: Page, server, whole) -> None:
    open_whole(page, server)
    for selector in PROSE:
        expect(page.locator(f"#tool-page {selector}").first).to_be_visible()
    assert page.locator(".panel-title .n").all_inner_texts() == ["1", "2", "3"]
    for field, hint in (("input", "input"), ("term", "hide"), ("keep", "keep")):
        described = f"try-{hint}-hint"
        expect(page.locator(f"#try-{field}")).to_have_attribute("aria-describedby", described)
    expect(page.locator("#try-answer-hint")).to_contain_text("To udawana odpowiedź")
    page.fill("#try-input", "Anna Nowak")
    expect(page.locator("#try-answer-hint")).to_contain_text("Wklej odpowiedź ze swojego czatu")
    expect(page.locator("#try-mode")).to_contain_text("Model językowy działa")


def test_the_website_draws_the_whole_tool(page: Page) -> None:
    """As a website has it: this file alone, and a Worker beside it, which here says nothing."""
    files = {name: (ui_folder() / name).read_text("utf-8") for name in ("tool.js", "tool.css")}
    files[""] = (
        '<!doctype html><html lang="pl"><head><link rel="stylesheet" href="tool.css">'
        '<link rel="icon" href="data:,"></head>'
        '<body><div id="tool"></div><script src="tool.js"></script></body></html>'
    )
    kinds = {"": "text/html", "tool.js": "text/javascript", "tool.css": "text/css"}

    def give(route):
        name = route.request.url.rsplit("/", 1)[1]
        route.fulfill(body=files[name], content_type=f"{kinds[name]}; charset=utf-8")

    page.route("http://website.test/**", give)
    page.add_init_script("window.Worker = class { postMessage() {} terminate() {} };")
    page.goto("http://website.test/")
    expect(page.locator(".panel-title .n")).to_have_count(3)
    expect(page.locator(".chips button")).to_have_count(4)
    expect(page.locator("#try-input")).not_to_have_value("")
    for hint in ("input", "hide", "answer"):
        expect(page.locator(f"#try-{hint}-hint")).to_be_visible()
    expect(page.locator("#try-private")).to_be_visible()


def test_example_is_masked_and_restored(page: Page, server, whole) -> None:
    open_whole(page, server)
    masked = page.inner_text("#try-masked")
    for token in ("<OSOBA_1:dopełniacz>", "<PESEL_1>", "<IBAN_1>"):
        assert token in masked
    assert "Kowalskiego" not in masked
    assert "50810112354" not in masked
    expect(page.locator("#try-table tbody tr")).to_have_count(4)
    expect(page.locator("#try-restored")).to_contain_text("Jana Kowalskiego")
    expect(page.locator("#try-count")).to_have_text("Zamaskowano: 4")


def test_every_example_masks_something(page: Page, server, whole) -> None:
    open_whole(page, server)
    chips = page.locator(".chips button")
    expect(chips).to_have_count(4)
    for index in range(4):
        chips.nth(index).click()
        expect(chips.nth(index)).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#try-table tbody tr").nth(2)).to_be_visible()
        expect(page.locator("#try-answer")).not_to_have_value("")


def test_own_text_and_a_pasted_answer(page: Page, server) -> None:
    open_tool(page, server)
    page.fill("#try-input", "Odpisz Janowi Kowalskiemu, tel. 600 100 200.")
    expect(page.locator("#try-masked")).to_have_text("Odpisz <OSOBA_1:celownik>, tel. <TELEFON_1>.")
    expect(page.locator("#try-answer")).to_have_value("")
    page.fill("#try-answer", "Szanowny Panie <OSOBA_1:wołacz>, oddzwonię pod <TELEFON_1>.")
    expect(page.locator("#try-restored")).to_have_text(
        "Szanowny Panie Janie Kowalski, oddzwonię pod 600 100 200."
    )
    expect(page.locator("#try-restored mark")).to_have_count(2)


def test_fast_typing_ends_with_the_whole_text_masked(page: Page, server) -> None:
    open_tool(page, server)
    page.click("#try-clear")
    page.locator("#try-input").press_sequentially("Anna Nowak, tel. 600 700 800.", delay=5)
    # "Clear everything" began a new case, so the numbers start again.
    expect(page.locator("#try-masked")).to_have_text("<OSOBA_1>, tel. <TELEFON_1>.")


def test_clear_empties_the_tool(page: Page, server) -> None:
    open_tool(page, server)
    page.click("#try-clear")
    expect(page.locator("#try-masked")).to_have_text("")
    expect(page.locator("#try-table")).to_be_hidden()
    expect(page.locator("#try-copy")).to_be_disabled()


def test_text_typed_as_markup_stays_text(page: Page, server) -> None:
    open_tool(page, server)
    page.fill("#try-input", '<img src=x onerror="document.title=1"> <b>Jan Kowalski</b>')
    expect(page.locator("#try-masked")).to_contain_text("<img src=x")
    assert page.locator("#try-masked img, #try-masked b").count() == 0
    assert page.title() == "PolAnon"


def test_a_text_that_cannot_be_masked_leaves_no_earlier_result(page: Page, server) -> None:
    open_tool(page, server)
    # Not a status of 500: the browser itself would log that as an error.
    page.route(
        "**/api/mask", lambda route: route.fulfill(status=200, body="", content_type="text/plain")
    )
    page.fill("#try-input", "Anna Nowak")
    expect(page.locator("#try-masked")).to_have_text(
        "Tego tekstu nie udało się zamaskować. Nie wysyłaj go do AI."
    )
    expect(page.locator("#try-copy")).to_be_disabled()
    expect(page.locator("#try-table")).to_be_hidden()


def test_an_answer_to_a_text_copied_earlier_comes_back_right(
    page: Page, server, tmp_path: Path
) -> None:
    open_tool(page, server)
    page.click("#try-clear")
    page.fill("#try-input", "Klient Jan Kowalski prosi o zwrot.")
    expect(page.locator("#try-masked")).to_have_text("Klient <OSOBA_1> prosi o zwrot.")
    other = tmp_path / "a.txt"
    other.write_text("Klientka Anna Nowak.", encoding="utf-8")
    add_files(page, other)
    page.fill("#try-input", "Pani Maria Zielińska i Jan Kowalski proszą o zwrot.")
    expect(page.locator("#try-masked")).to_contain_text("<OSOBA_3>")
    page.fill("#try-answer", "Zwrot dla <OSOBA_1> zatwierdzony.")
    expect(page.locator("#try-restored")).to_have_text("Zwrot dla Jan Kowalski zatwierdzony.")


def test_nothing_is_handed_over_while_a_job_is_under_way(
    page: Page, server, samples: Path, monkeypatch
) -> None:
    open_tool(page, server)
    add_files(page, samples / "notatka.txt")
    page.fill("#try-answer", "Gotowe, <OSOBA_1>.")
    copy, restored = page.locator("#try-copy"), page.locator("#try-copy-restored")
    download = page.locator("button[data-download]")
    for button in (copy, restored, download):
        expect(button).to_be_enabled()

    go = threading.Event()
    real = Session.mask

    def slowly(self, text):
        go.wait(20)
        return real(self, text)

    monkeypatch.setattr(Session, "mask", slowly)
    page.fill("#try-input", "Odpisz: Anna Nowak.")
    # At once, and not when the text is sent: until then the old result stands there.
    assert [button.is_disabled() for button in (copy, restored, download)] == [True] * 3
    expect(page.locator("#try-count")).to_contain_text("Maskuję…")
    expect(page.locator("#try-outputs")).to_have_attribute("aria-busy", "true")
    page.fill("#try-input", "Odpisz: Piotr Wiśniewski.")
    go.set()
    expect(page.locator("#try-masked")).to_contain_text("Odpisz: <OSOBA_")
    expect(page.locator("#try-table")).to_contain_text("Piotr Wiśniewski")
    expect(page.locator("#try-table")).not_to_contain_text("Anna Nowak")
    for button in (copy, restored, download):
        expect(button).to_be_enabled()


def test_a_word_hidden_while_files_are_masked_stays_on_the_list(
    page: Page, server, samples: Path, monkeypatch
) -> None:
    open_tool(page, server)
    real = Session.add_file

    def slowly(self, *arguments):
        time.sleep(1)
        return real(self, *arguments)

    monkeypatch.setattr(Session, "add_file", slowly)
    page.set_input_files("#try-files", str(samples / "notatka.txt"))
    for word in ("tulipan", "wrzos"):
        page.fill("#try-term", word)
        page.click("#try-hide")
    expect(page.locator('#try-file-list li[data-state="done"]')).to_have_count(1, timeout=20_000)
    expect(page.locator("#try-terms li")).to_have_count(2)


def test_a_text_past_the_limit_says_so(page: Page, server) -> None:
    open_tool(page, server)
    page.fill("#try-input", "x" * 200_001)
    expect(page.locator("#try-masked")).to_contain_text("ma 200001 znaków, a limit to 200000")
    expect(page.locator("#try-copy")).to_be_disabled()
    page.fill("#try-input", "Jan Kowalski")
    expect(page.locator("#try-masked")).to_have_text("<OSOBA_1>")


# ---------- The language model ----------


def test_places_are_masked_with_the_model_and_the_page_says_it_is_on(page: Page, server) -> None:
    open_tool(page, server)
    expect(page.locator("#status")).to_contain_text("Model języka działa")
    page.fill("#try-input", "Jan Kowalski jest w Gdańsku.")
    expect(page.locator("#try-masked")).to_have_text("<OSOBA_1> jest w <MIEJSCE_1>.")


def test_without_the_model_the_page_warns(page: Page, rules) -> None:
    with Server(load=lambda: rules) as running:
        open_tool(page, running)
        note = page.locator("#try-mode")
        expect(note).to_be_visible()
        expect(note).to_have_attribute("data-ner", "off")
        expect(note).to_contain_text("Działają same reguły")
        page.fill("#try-input", "Jan Kowalski jest w Gdańsku.")
        expect(page.locator("#try-masked")).to_have_text("<OSOBA_1> jest w Gdańsku.")


# ---------- Files ----------


@pytest.mark.parametrize(
    ("name", "saved_as"),
    [
        ("umowa.docx", "umowa (zamaskowany).docx"),
        ("klienci.xlsx", "klienci (zamaskowany).xlsx"),
        ("pismo.pdf", "pismo (zamaskowany).txt"),
        ("lista.csv", "lista (zamaskowany).csv"),
        ("dane.json", "dane (zamaskowany).json"),
        ("notatka.txt", "notatka (zamaskowany).txt"),
    ],
)
def test_a_file_is_masked_and_downloaded(
    page: Page, server, samples: Path, tmp_path: Path, name: str, saved_as: str
) -> None:
    open_tool(page, server)
    add_files(page, samples / name)
    row = page.locator("#try-file-list li", has_text=name)
    expect(row).to_have_attribute("data-state", "done")
    expect(row).to_contain_text("zamaskowano")
    saved = download(page, name, tmp_path)
    assert saved.name == saved_as
    text = unpacked(saved)
    assert "<OSOBA_1" in text
    assert [secret for secret in SECRETS if secret in text] == []
    preview = page.locator("#try-previews details").first
    preview.locator("summary").click()
    shown = preview.inner_text()
    assert "<OSOBA_1" in shown
    assert [secret for secret in SECRETS if secret in shown] == []


def test_word_keeps_its_formatting_and_excel_its_formulas(
    page: Page, server, samples: Path, tmp_path: Path
) -> None:
    from docx import Document
    from openpyxl import load_workbook

    open_tool(page, server)
    add_files(page, samples / "umowa.docx", samples / "klienci.xlsx")
    document = Document(str(download(page, "umowa.docx", tmp_path)))
    assert document.paragraphs[0].style.name == "Heading 1"
    runs = document.paragraphs[1].runs
    assert (runs[1].text, runs[1].bold) == ("<OSOBA_1>", True)
    sheet = load_workbook(str(download(page, "klienci.xlsx", tmp_path))).active
    assert sheet["A2"].value == "<OSOBA_1>"
    assert (sheet["C2"].value, sheet["D2"].value) == (1200.5, "=C2*2")


def test_one_person_has_one_label_in_text_and_files(page: Page, server, samples: Path) -> None:
    open_tool(page, server)
    add_files(page, samples / "umowa.docx", samples / "lista.csv")
    page.fill("#try-input", "Zadzwoń do Jana Kowalskiego pod 600 100 200.")
    masked = page.locator("#try-masked")
    expect(masked).to_have_text("Zadzwoń do <OSOBA_1:dopełniacz> pod <TELEFON_1>.")
    expect(page.locator("#try-table tbody tr", has_text="Jan Kowalski")).to_have_count(1)
    page.locator("#try-file-list button[data-remove]").first.click()
    page.locator("#try-file-list button[data-remove]").first.click()
    expect(page.locator("#try-file-list")).to_be_hidden()
    expect(page.locator("#try-table tbody tr")).to_have_count(2)
    expect(masked).to_have_text("Zadzwoń do <OSOBA_1:dopełniacz> pod <TELEFON_1>.")


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("skan.jpg", "To skan albo zdjęcie"),
        ("skan.pdf", "To skan albo zdjęcie"),
        ("stary.doc", "Tego rodzaju pliku narzędzie nie czyta"),
        ("zepsuty.docx", "uszkodzony albo chroniony hasłem"),
    ],
)
def test_a_file_the_tool_cannot_read_says_why(
    page: Page, server, samples: Path, name: str, message: str
) -> None:
    open_tool(page, server)
    add_files(page, samples / name)
    row = page.locator("#try-file-list li", has_text=name)
    expect(row).to_have_attribute("data-state", "error")
    expect(row).to_contain_text(message)
    expect(row.locator("button[data-download]")).to_have_count(0)
    assert "<OSOBA_1" in page.inner_text("#try-masked")


def test_a_file_that_changed_after_the_download_says_so(page: Page, server, tmp_path: Path) -> None:
    note = tmp_path / "notatka.txt"
    note.write_text("Kod sprawy to tulipan.", encoding="utf-8")
    open_tool(page, server)
    add_files(page, note)
    row = page.locator("#try-file-list li")
    download(page, "notatka.txt", tmp_path)
    expect(row).not_to_contain_text("zmienił się po pobraniu")
    page.fill("#try-term", "tulipan")
    page.click("#try-hide")
    expect(row).to_contain_text("Plik zmienił się po pobraniu, pobierz ponownie.")
    assert "tulipan" not in unpacked(download(page, "notatka.txt", tmp_path))
    expect(row).not_to_contain_text("zmienił się po pobraniu")


def test_a_name_in_the_text_is_masked_in_a_file_added_before(
    page: Page, rules, tmp_path: Path
) -> None:
    note = tmp_path / "a.txt"
    note.write_text("Dzwonił Brzęczyszczykiewicz.", encoding="utf-8")
    with Server(load=lambda: rules) as running:
        open_tool(page, running)
        add_files(page, note)
        page.fill("#try-input", "Klient: pan Adam Brzęczyszczykiewicz.")
        expect(page.locator("#try-previews")).to_contain_text("<OSOBA_")
        assert "Brzęcz" not in unpacked(download(page, "a.txt", tmp_path))


def test_the_list_shows_the_name_the_copy_will_have(page: Page, server, tmp_path: Path) -> None:
    file = tmp_path / "Umowa Jan Kowalski 50810112354 $& $1.txt"
    file.write_text("Jan Kowalski, PESEL 50810112354.", encoding="utf-8")
    open_tool(page, server)
    add_files(page, file)
    name = "Umowa OSOBA_1 PESEL_1 $& $1 (zamaskowany).txt"
    row = page.locator("#try-file-list li")
    expect(row).to_contain_text(f"do pobrania jako „{name}”")
    expect(row.locator("button[data-download]")).to_have_attribute(
        "aria-label", f"Pobierz zamaskowany plik {name}"
    )
    assert download(page, "Umowa", tmp_path).name == name


def test_a_file_over_the_limit_is_not_sent(page: Page, server, tmp_path: Path) -> None:
    large = tmp_path / "wielki.txt"
    with large.open("wb") as file:
        file.truncate(100 * 1024 * 1024 + 1)
    open_tool(page, server)
    sent = []
    page.on("request", lambda request: sent.append(request.url))
    add_files(page, large)
    expect(page.locator("#try-file-list li")).to_contain_text("Plik ma więcej niż 100 MB")
    assert [url for url in sent if "addFile" in url] == []


def test_at_most_fifty_files(page: Page, server, tmp_path: Path) -> None:
    many = []
    for number in range(51):
        many.append(tmp_path / f"notatka-{number}.txt")
        many[-1].write_text(f"Notatka {number} dla Jana Kowalskiego.", encoding="utf-8")
    open_tool(page, server)
    page.set_input_files("#try-files", [str(path) for path in many])
    expect(page.locator('#try-file-list li[data-state="done"]')).to_have_count(50, timeout=60_000)
    expect(page.locator("#try-file-note")).to_contain_text("Najwyżej 50 plików")


def test_a_file_dropped_beside_the_field_does_not_replace_the_page(page: Page, server) -> None:
    open_tool(page, server)
    left_to_the_browser = page.evaluate(
        """() => document.body.dispatchEvent(
            new DragEvent('drop', {bubbles: true, cancelable: true}))"""
    )
    assert left_to_the_browser is False


# ---------- Hiding by hand ----------


def test_a_word_named_by_hand_is_hidden_everywhere(page: Page, server, tmp_path: Path) -> None:
    note = tmp_path / "notatka.txt"
    note.write_text("Kod sprawy to tulipan.", encoding="utf-8")
    open_tool(page, server)
    add_files(page, note)
    page.fill("#try-input", "Hasło brzmi tulipan.")
    masked = page.locator("#try-masked")
    expect(masked).to_have_text("Hasło brzmi tulipan.")
    page.fill("#try-term", "tulipan")
    page.click("#try-hide")
    expect(page.locator("#try-terms li")).to_have_count(1)
    expect(masked).not_to_contain_text("tulipan")
    expect(page.locator('#try-file-list li[data-state="done"]')).to_have_count(1)
    assert "tulipan" not in unpacked(download(page, "notatka.txt", tmp_path))
    token = page.locator("#try-table tbody tr", has_text="tulipan").locator("code").inner_text()
    page.fill("#try-answer", f"Wpisz {token}.")
    expect(page.locator("#try-restored")).to_have_text("Wpisz tulipan.")
    page.locator("#try-terms button").click()
    expect(page.locator("#try-terms")).to_be_hidden()
    expect(masked).to_have_text("Hasło brzmi tulipan.")


def test_a_selection_in_the_result_fills_the_field(page: Page, server) -> None:
    open_tool(page, server)
    page.fill("#try-input", "Kod sprawy to tulipan.")
    expect(page.locator("#try-masked")).to_contain_text("tulipan")
    page.evaluate(
        """() => {
            const node = document.querySelector('#try-masked').firstChild;
            const start = node.textContent.indexOf('tulipan');
            const range = document.createRange();
            range.setStart(node, start);
            range.setEnd(node, start + 'tulipan'.length);
            const selection = window.getSelection();
            selection.removeAllRanges();
            selection.addRange(range);
        }"""
    )
    expect(page.locator("#try-term")).to_have_value("tulipan")


def test_a_label_or_one_letter_is_not_hidden(page: Page, server) -> None:
    open_tool(page, server)
    for term in ["a", "<OSOBA_1>"]:
        page.fill("#try-term", term)
        page.click("#try-hide")
    expect(page.locator("#try-terms li")).to_have_count(0)


def test_the_word_past_the_limit_is_named(page: Page, server, monkeypatch) -> None:
    monkeypatch.setattr("polanon_desktop.session.MAX_TERMS", 1)
    open_tool(page, server)
    for word in ("tulipan", "$&wrzos"):
        page.fill("#try-term", word)
        page.click("#try-hide")
    expect(page.locator("#try-hide-note")).to_contain_text("Nie ukryto: $&wrzos.")
    expect(page.locator("#try-terms li")).to_have_count(1)


# ---------- Uncovering by hand ----------


def test_a_name_hidden_by_mistake_is_uncovered(page: Page, server, tmp_path: Path) -> None:
    note = tmp_path / "notatka.txt"
    note.write_text("Szkolenie w Gdańsku.", encoding="utf-8")
    open_tool(page, server)
    add_files(page, note)
    page.fill("#try-input", "Spotkanie w Gdańsku z Anną Nowak.")
    masked = page.locator("#try-masked")
    # The first person of the case was in the example.
    expect(masked).to_have_text("Spotkanie w <MIEJSCE_1> z <OSOBA_2:narzędnik>.")

    page.fill("#try-keep", "Gdańsk")
    page.click("#try-keep-btn")
    expect(masked).to_have_text("Spotkanie w Gdańsku z <OSOBA_2:narzędnik>.")
    expect(page.locator("#try-kept li")).to_contain_text("Gdańsk")
    expect(page.locator("#try-keep-note")).to_be_hidden()
    assert "Szkolenie w Gdańsku." in unpacked(download(page, "notatka.txt", tmp_path))

    page.locator("#try-kept button").click()
    expect(page.locator("#try-kept")).to_be_hidden()
    expect(masked).to_have_text("Spotkanie w <MIEJSCE_1> z <OSOBA_2:narzędnik>.")


def test_the_table_uncovers_a_name_and_offers_it_for_names_alone(page: Page, server) -> None:
    open_tool(page, server)
    page.fill("#try-input", "Spotkanie w Gdańsku, tel. 600 100 200.")
    rows = page.locator("#try-table tbody tr")
    expect(rows).to_have_count(2)
    expect(rows.filter(has_text="600 100 200").locator("button")).to_have_count(0)
    rows.filter(has_text="Gdańsk").locator("button").click()
    expect(page.locator("#try-masked")).to_have_text("Spotkanie w Gdańsku, tel. <TELEFON_1>.")


@pytest.mark.parametrize(
    ("word", "reason"),
    [
        ("Jan Kowalski", "Takich osób PolAnon nigdy nie odkrywa"),
        ("50810112354", "to numer, adres, e-mail albo inny identyfikator"),
        ("pogoda", "nie jest ukryte"),
        ("x", "Wpisz całe słowo"),
    ],
)
def test_a_word_that_stays_hidden_says_why(page: Page, server, word: str, reason: str) -> None:
    open_tool(page, server)
    before = page.inner_text("#try-masked")
    page.fill("#try-keep", word)
    page.click("#try-keep-btn")
    note = page.locator("#try-keep-note")
    expect(note).to_be_visible()
    expect(note).to_contain_text(reason)
    expect(page.locator("#try-kept li")).to_have_count(0)
    expect(page.locator("#try-masked")).to_have_text(before)


def test_a_word_a_later_text_hides_again_says_why(page: Page, server) -> None:
    open_tool(page, server)
    page.fill("#try-input", "Spotkanie w Gdańsku.")
    page.fill("#try-keep", "Gdańsk")
    page.click("#try-keep-btn")
    expect(page.locator("#try-kept li")).to_have_count(1)
    page.fill("#try-input", "Pani Gdańsk prosi o kontakt.")
    expect(page.locator("#try-kept li")).to_contain_text("reguły rozpoznały osobę")
    page.fill("#try-input", "Spotkanie w Gdańsku.")
    expect(page.locator("#try-kept li")).not_to_contain_text("reguły rozpoznały osobę")


def test_an_engine_that_cannot_uncover_shows_nothing_of_it(page: Page, server) -> None:
    """The browser tool reports no features, and has no such control, and no note on the model."""

    def without_features(route):
        answer = route.fetch()
        status = answer.json()
        status.pop("features", None)
        route.fulfill(response=answer, body=json.dumps(status))

    page.route("**/api/status", without_features)
    open_tool(page, server)
    expect(page.locator("#try-keep-form")).to_be_hidden()
    expect(page.locator("#try-mode")).to_be_hidden()
    expect(page.locator("#try-table button")).to_have_count(0)
    expect(page.locator("#try-hide-form")).to_be_visible()


# ---------- Nothing leaves, nothing stays ----------


def test_the_page_talks_to_its_own_server_and_keeps_secrets_out_of_addresses(
    page: Page, server, samples: Path
) -> None:
    requests = []
    page.on("request", lambda request: requests.append(request))
    open_tool(page, server)
    add_files(page, samples / "umowa.docx", samples / "pismo.pdf")
    page.fill("#try-input", "Jan Kowalski, PESEL 50810112354, tel. 600 100 200.")
    expect(page.locator("#try-masked")).to_contain_text("<PESEL_1>")
    urls = [request.url for request in requests]
    assert len(urls) > 8
    for secret in (*SECRETS, "umowa", server.token):
        # The token is in the fragment of the page's own address, which is not sent.
        assert [url for url in urls if secret in url.partition("#")[0]] == []


def test_the_whole_tool_counts_connections(page: Page, server, whole) -> None:
    open_whole(page, server)
    note = page.locator("#try-private")
    expect(note).to_have_attribute("data-foreign", "0")
    expect(note).to_have_text(
        "Działa na tym komputerze i niczego nie wysyła"
        " · zablokowane próby połączenia poza Twoim AI: 0"
    )


@pytest.mark.console_errors
def test_the_browser_blocks_what_the_page_may_not_do(page: Page, server) -> None:
    open_tool(page, server)
    blocked = page.evaluate(
        """async () => {
            const seen = [];
            document.addEventListener(
                'securitypolicyviolation', e => seen.push(e.effectiveDirective));
            const failed = await fetch('http://192.0.2.1/').then(() => false, () => true);
            await new Promise(resolve => setTimeout(resolve, 200));
            return {seen, failed};
        }"""
    )
    assert blocked == {"seen": ["connect-src"], "failed": True}


def test_nothing_is_kept_in_the_browser(page: Page, server, samples: Path) -> None:
    open_tool(page, server)
    add_files(page, samples / "notatka.txt")
    page.fill("#try-input", "Jan Kowalski, PESEL 50810112354.")
    expect(page.locator("#try-masked")).to_contain_text("<PESEL_1>")
    kept = page.evaluate(
        """async () => ({
            cookies: document.cookie,
            local: localStorage.length,
            session: Object.keys(sessionStorage),
            databases: indexedDB.databases ? (await indexedDB.databases()).length : 0,
            workers: (await navigator.serviceWorker.getRegistrations()).length,
        })"""
    )
    assert kept == {
        "cookies": "",
        "local": 0,
        "session": ["polanon-token"],
        "databases": 0,
        "workers": 0,
    }
    # A reload forgets the case: the page is empty and the files are gone, on the disk too.
    folder = server._session.folder
    page.reload()
    wait_for_tool(page)
    expect(page.locator("#try-file-list")).to_be_hidden()
    expect(page.locator("#try-input")).to_have_value("")
    expect(page.locator("#try-table")).to_be_hidden()
    assert not folder.exists()


@pytest.mark.console_errors
def test_a_page_left_open_says_that_the_program_was_closed(page: Page, engine) -> None:
    running = Server(load=lambda: engine)
    open_tool(page, running)
    running.close()
    page.fill("#try-input", "Anna Nowak")
    expect(page.locator("#try-state")).to_contain_text("PolAnon został zamknięty")
    for name in ("copy", "copy-restored", "input", "files", "hide", "clear"):
        expect(page.locator(f"#try-{name}")).to_be_disabled()


@pytest.mark.console_errors
def test_the_default_browser_is_let_in_once(page: Page, server) -> None:
    url = server.browser_url()
    page.goto(url)
    wait_for_tool(page)
    assert page.url == f"{server.address}/{server.key}/"
    # Loaded again it still works, and going back leads to no address with a secret in it.
    page.reload()
    wait_for_tool(page)
    assert page.evaluate("[document.referrer, location.hash]") == ["", ""]
    page.goto(url)
    expect(page.locator("#refused")).to_be_visible()
    assert page.url == f"{server.address}/start/"


def test_the_token_is_taken_off_the_address(page: Page, server) -> None:
    open_tool(page, server)
    assert page.url == f"{server.address}/{server.key}/"


@pytest.mark.console_errors
def test_a_second_window_takes_over_and_the_first_says_so(page: Page, server, context) -> None:
    open_tool(page, server)
    second = context.new_page()
    open_tool(second, server)
    page.fill("#try-input", "Anna Nowak")
    expect(page.locator("#try-state")).to_contain_text("otwarto w innym oknie")
    second.fill("#try-input", "Anna Nowak")
    expect(second.locator("#try-masked")).to_have_text("<OSOBA_2>")


# ---------- The page ----------


def test_the_english_page(page: Page, engine) -> None:
    with Server(language="en", load=lambda: engine) as running:
        open_tool(page, running)
        expect(page.locator("#try-state")).to_contain_text("is running on this computer")
        expect(page.locator("#try-hide")).to_have_text("Hide this too")
        expect(page.locator("#try-keep-btn")).to_have_text("Don’t hide this")
        expect(page.locator("#try-mode")).to_be_hidden()
        assert page.inner_text("main").count("pseudonymisation, not anonymisation") == 1


def test_the_page_says_once_that_it_is_pseudonymisation(page: Page, server) -> None:
    open_tool(page, server)
    said = re.findall(r"pseudonimizacja, a\s+nie\s+anonimizacja", page.inner_text("main"))
    assert len(said) == 1


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_it_fits_a_narrow_window(page: Page, server, samples: Path, scheme: str) -> None:
    page.set_viewport_size({"width": 375, "height": 812})
    page.emulate_media(color_scheme=scheme)
    open_tool(page, server)
    add_files(page, samples / "umowa.docx")
    page.fill("#try-term", "Lipowa")
    page.click("#try-hide")
    expect(page.locator("#try-terms li")).to_have_count(1)
    wide = page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    assert wide <= 0, f"the page scrolls sideways by {wide}px"
    for selector in [
        "#try-input",
        "#try-drop",
        "#try-masked",
        "#try-hide",
        "#try-keep-btn",
        "#try-answer",
    ]:
        box = page.locator(selector).bounding_box()
        assert box, selector
        assert box["x"] >= 0, selector
        assert box["x"] + box["width"] <= 375, selector
