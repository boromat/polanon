"""The chat in a real browser, against the app's own server and an invented provider.

    pytest apps/desktop/tests/test_chat_ui.py --browser chromium --browser firefox --browser webkit

All data is invented.
"""

import json
import re
from pathlib import Path

import pytest
from fake_ai import KEY, MemoryStore

pytest.importorskip("playwright")

from playwright.sync_api import Page, expect

from polanon_desktop.server import Server
from polanon_desktop.vault import Vault

LONG = 60_000


@pytest.fixture(autouse=True)
def _nothing_leaves(page: Page, request):
    """Holds for every test here: no request to another origin, and no error in the console."""
    requested, errors = [], []
    page.on("request", lambda sent: requested.append(sent.url))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield
    own = {url.rsplit("/", 2)[0] for url in requested if url.endswith("/chat.js")}
    allowed = tuple(f"{origin}/" for origin in own)
    assert [url for url in requested if not url.removeprefix("blob:").startswith(allowed)] == []
    if request.node.get_closest_marker("console_errors") is None:
        assert errors == []


@pytest.fixture
def start(engine, fake, tmp_path):
    running, store = [], MemoryStore()

    def run(loaded=engine, language="pl", lasting=True):
        vault = Vault("test", store if lasting else None)
        given = {"data": tmp_path / "data", "vault": vault, "language": language}
        running.append(Server(load=lambda: loaded, **given))
        return running[-1]

    yield run
    for one in running:
        one.close()


def open_page(page: Page, server: Server) -> None:
    page.goto(server.url)
    page.wait_for_selector("body[data-started]")


def connect(page: Page, provider="openai") -> None:
    page.click(f"[data-provider={provider}] .card-head")
    page.fill("#key", KEY)
    page.click("#check")
    page.select_option("#default-model", "model-a")
    page.click("#save-connection")
    expect(page.locator("#chat")).to_be_visible()
    expect(page.locator("#status")).not_to_have_attribute("data-state", "loading", timeout=LONG)


@pytest.fixture
def chat(page: Page, start):
    """A page with an AI connected, in an empty conversation."""
    open_page(page, start())
    connect(page)
    return page


def write(page: Page, text: str, *, review=None) -> None:
    """Send a message, and agree to the look before when there is one."""
    page.fill("#input", text)
    page.press("#input", "Enter")
    if review:
        page.click("dialog [data-yes]")


def answered(page: Page, count=1):
    expect(page.locator(".msg.is-ai:not(.is-live)")).to_have_count(count, timeout=LONG)
    expect(page.locator("#send")).to_have_attribute("aria-label", re.compile("Wyślij|Send"))
    return page.locator(".msg.is-ai").last


def sent(fake):
    return fake.asked()[-1]["messages"][-1]["content"]


# ---------- Connecting ----------


@pytest.mark.console_errors
def test_the_first_screen_connects_an_ai(page: Page, start, fake) -> None:
    server = start()
    open_page(page, server)
    expect(page.locator("#settings h1")).to_have_text("Połącz swoje AI")
    expect(page.locator("#subscription")).to_contain_text("ChatGPT Plus")
    expect(page.locator("#subscription")).to_contain_text("Claude Pro")
    page.click("[data-provider=openai] .card-head")
    page.fill("#key", "wrong")
    page.press("#key", "Enter")
    expect(page.locator(".card-said")).to_contain_text("odrzucił klucz")
    page.fill("#key", KEY)
    page.click("#check")
    expect(page.locator(".card-said")).to_contain_text("Modele: 2")
    expect(page.locator("#save-connection")).to_be_disabled()
    page.select_option("#default-model", "model-b")
    page.click("#save-connection")
    expect(page.locator("#model option:checked")).to_have_text("model-b")
    expect(page.locator("#footer")).to_contain_text(f"127.0.0.1:{fake.port}")
    page.click("#open-settings")
    expect(page.locator("[data-provider=openai] .card-status")).to_have_text(
        f"Połączono, klucz zapisany, kończy się na …{KEY[-4:]} · używane"
    )
    # The saved key is nowhere in the page, nor in its storage, nor in an address.
    page.click("[data-provider=openai] .card-head")
    assert page.input_value("#key") == ""
    held = page.evaluate(
        "() => document.documentElement.outerHTML + JSON.stringify({...sessionStorage})"
        " + JSON.stringify({...localStorage}) + document.cookie + location.href"
    )
    assert KEY not in held
    page.click("#disconnect")
    expect(page.locator("[data-provider=openai] .card-status")).to_have_count(0)


def test_an_own_server_needs_its_address(page: Page, start, fake) -> None:
    open_page(page, start())
    page.click("[data-provider=custom] .card-head")
    page.fill("#base", fake.base)
    page.fill("#key", KEY)
    page.click("#check")
    page.select_option("#default-model", "model-a")
    page.click("#save-connection")
    expect(page.locator("#footer")).to_contain_text("program")


@pytest.mark.console_errors
def test_plain_http_to_another_computer_is_refused(page: Page, start, fake) -> None:
    open_page(page, start())
    page.click("[data-provider=custom] .card-head")
    page.fill("#base", "http://ai.example.com/v1")
    page.click("#check")
    expect(page.locator(".card-said")).to_contain_text("Użyj https")
    assert fake.requests == []


def test_a_local_model_is_found_when_it_is_asked_for(page: Page, start, fake) -> None:
    fake.key = ""
    open_page(page, start())
    assert fake.requests == []
    page.click("[data-provider=ollama] .card-head")
    page.select_option("#default-model", "model-a")
    page.click("#save-connection")
    expect(page.locator("#status")).to_have_attribute("data-state", "ready", timeout=LONG)
    write(page, "Cześć")
    expect(answered(page)).to_contain_text("Rozumiem: Cześć")


def test_a_local_program_that_is_off_is_said_to_be(page: Page, start, fake) -> None:
    server = start()
    fake.close()
    open_page(page, server)
    page.click("[data-provider=lmstudio] .card-head")
    expect(page.locator(".card-said")).to_contain_text("LM Studio nie działa", timeout=LONG)


# ---------- A conversation ----------


@pytest.mark.parametrize("provider", ["openai", "anthropic"])
def test_a_message_goes_masked_and_the_answer_comes_back_real(
    page: Page, start, fake, provider
) -> None:
    open_page(page, start())
    connect(page, provider)
    page.fill("#input", "Jan Kowalski, PESEL 50810112354")
    page.press("#input", "Shift+Enter")
    page.type("#input", "druga linia")
    page.press("#input", "Enter")
    dialog = page.locator("dialog")
    expect(dialog.locator(".review-to")).to_contain_text(f"127.0.0.1:{fake.port}")
    expect(dialog.locator(".review-count")).to_have_text("Zamaskowano: 2")
    expect(dialog.locator(".preview")).to_have_text("<OSOBA_1>, PESEL <PESEL_1>\ndruga linia")
    assert fake.asked() == []
    dialog.locator("[data-yes]").click()
    answer = answered(page)
    expect(answer.locator(".msg-body")).to_contain_text("Rozumiem: Jan Kowalski, PESEL 50810112354")
    expect(answer.locator("mark").first).to_have_text("Jan Kowalski")
    assert sent(fake) == "<OSOBA_1>, PESEL <PESEL_1>\ndruga linia"
    for secret in ("Kowalski", "50810112354"):
        assert secret not in fake.everything()
    # Exactly what was sent, and exactly what came.
    mine = page.locator(".msg.is-mine")
    mine.get_by_text("Co widzi AI").click()
    expect(mine.locator(".labelled").first).to_have_text(sent(fake))
    answer.get_by_text("Co widzi AI").click()
    expect(answer.locator(".labelled")).to_have_text(f"Rozumiem: {sent(fake)}")
    # The second message needs no look any more.
    write(page, "Jan Kowalski znowu")
    answered(page, 2)
    assert sent(fake) == "<OSOBA_1> znowu"


def test_enter_twice_does_not_agree_to_what_nobody_read(chat: Page, fake) -> None:
    chat.fill("#input", "Jan Kowalski")
    chat.press("#input", "Enter")
    expect(chat.locator("dialog")).to_be_visible()
    chat.keyboard.press("Enter")
    chat.keyboard.press("Enter")
    expect(chat.locator("dialog")).to_be_visible()
    assert fake.asked() == []
    chat.keyboard.press("Escape")
    expect(chat.locator("dialog")).to_have_count(0)
    assert chat.input_value("#input") == "Jan Kowalski"
    assert fake.asked() == []


def test_a_word_is_hidden_in_the_look_before_sending(chat: Page, fake) -> None:
    chat.fill("#input", "Jan Kowalski i hasło kormoran")
    chat.press("#input", "Enter")
    dialog = chat.locator("dialog")
    expect(dialog.locator(".preview")).to_contain_text("kormoran")
    dialog.locator("#hide-term").fill("kormoran")
    dialog.locator("#hide-button").click()
    expect(dialog.locator(".preview")).not_to_contain_text("kormoran")
    dialog.locator("[data-yes]").click()
    expect(answered(chat)).to_contain_text("hasło kormoran")
    assert "kormoran" not in fake.everything()


def test_the_look_can_be_turned_off_and_on(chat: Page, fake) -> None:
    chat.fill("#input", "Jan Kowalski")
    chat.press("#input", "Enter")
    chat.check("#review-off")
    chat.click("dialog [data-yes]")
    answered(chat)
    chat.click("#new-chat")
    write(chat, "Anna Nowak")
    answered(chat)
    chat.click("#open-settings")
    expect(chat.locator("#set-review")).not_to_be_checked()
    chat.check("#set-review")
    chat.click("#new-chat")
    chat.fill("#input", "Anna Nowak")
    chat.press("#input", "Enter")
    expect(chat.locator("dialog")).to_be_visible()


def test_hiding_and_uncovering_in_a_conversation(chat: Page, fake) -> None:
    write(chat, "Hasło kormoran, spotkanie w Gdańsku", review=True)
    answered(chat)
    chat.click("#words")
    dialog = chat.locator("dialog")
    expect(dialog).to_contain_text("Tego, co już wysłano, nie da się cofnąć")
    dialog.locator("#hide-term").fill("kormoran")
    dialog.locator("#hide-term").press("Enter")
    expect(dialog.locator(".pills li")).to_have_count(1)
    dialog.get_by_role("button", name="Odkryj: Gdańsku").click()
    expect(dialog.locator(".pills li")).to_have_count(2)
    dialog.locator("[data-no]").click()
    write(chat, "Jeszcze raz: kormoran w Gdańsku")
    answered(chat, 2)
    last = fake.asked()[-1]["messages"]
    assert "kormoran" not in json.dumps(last, ensure_ascii=False)
    assert last[-1]["content"].endswith("w Gdańsku")
    first = chat.locator(".msg.is-mine").first
    first.get_by_text("Co widzi AI").click()
    expect(first.locator(".labelled").first).to_contain_text("kormoran")
    expect(first.locator(".labelled").last).not_to_contain_text("kormoran")
    chat.click("#words")
    dialog.get_by_role("button", name="Ukrywaj znowu: Gdańsku").click()
    expect(dialog.locator(".pills li")).to_have_count(1)


def test_what_stays_hidden_says_why(chat: Page) -> None:
    write(chat, "PESEL 50810112354", review=True)
    answered(chat)
    chat.click("#words")
    chat.get_by_role("button", name="Odkryj: 50810112354").click()
    expect(chat.locator("dialog .note")).to_contain_text("nigdy nie odkrywa")


def test_an_answer_is_seen_while_it_is_written_and_can_be_stopped(chat: Page, fake) -> None:
    fake.delay = 0.03
    fake.reply = lambda said: "<OSOBA_1> i dalej " * 200
    write(chat, "Jan Kowalski", review=True)
    live = chat.locator(".msg.is-live .msg-body")
    expect(live).to_contain_text("Jan Kowalski i dalej Jan Kowalski", timeout=LONG)
    expect(chat.locator("#send")).to_have_attribute("aria-label", "Zatrzymaj")
    chat.click("#send")
    expect(answered(chat).locator(".msg-end")).to_have_text("Zatrzymano.")
    fake.reset()
    chat.click("#again")
    expect(chat.locator(".msg-end")).to_have_count(0, timeout=LONG)
    expect(answered(chat).locator(".msg-body")).to_have_text("Rozumiem: Jan Kowalski")


def test_another_chat_can_be_read_while_an_answer_is_written(chat: Page, fake) -> None:
    write(chat, "Pierwszy czat")
    answered(chat)
    chat.click("#new-chat")
    fake.hold.clear()
    write(chat, "Drugi czat")
    expect(chat.locator(".msg.is-live")).to_be_visible()
    chat.locator(".chat-row", has_text="Pierwszy").click()
    expect(chat.locator(".msg.is-ai")).to_contain_text("Rozumiem: Pierwszy czat")
    fake.hold.set()
    chat.locator(".chat-row", has_text="Drugi").click()
    expect(answered(chat)).to_contain_text("Rozumiem: Drugi czat")


def test_a_reload_in_the_middle_keeps_what_came(chat: Page, fake) -> None:
    fake.delay = 0.03
    fake.reply = lambda said: "słowo " * 400
    write(chat, "Napisz dużo")
    expect(chat.locator(".msg.is-live .msg-body")).to_contain_text("słowo", timeout=LONG)
    chat.reload()
    chat.wait_for_selector("body[data-started]")
    chat.locator(".chat-row").click()
    expect(answered(chat).locator(".msg-end")).to_have_text("Zatrzymano.", timeout=LONG)


@pytest.mark.parametrize(
    ("status", "words"), [(429, "limit"), (500, "kłopot"), (401, "klucz API"), (307, "inny adres")]
)
def test_an_error_is_told_and_tried_again(chat: Page, fake, status, words) -> None:
    fake.status = status
    fake.headers = {"Location": "http://192.0.2.1/"} if status == 307 else {}
    write(chat, "Cześć")
    expect(chat.locator("#note")).to_contain_text(words)
    fake.status = 200
    chat.click("#again")
    expect(answered(chat)).to_contain_text("Rozumiem: Cześć")
    expect(chat.locator("#note")).to_be_hidden()


def test_an_answer_that_breaks_off_says_so(chat: Page, fake) -> None:
    fake.cut_after = 3
    write(chat, "Cześć")
    expect(answered(chat).locator(".msg-end")).to_contain_text("przerwało się")


# ---------- Files ----------


@pytest.mark.parametrize(
    "name", ["umowa.docx", "klienci.xlsx", "pismo.pdf", "lista.csv", "dane.json", "notatka.txt"]
)
def test_each_kind_of_file(chat: Page, fake, samples: Path, name) -> None:
    chat.set_input_files("#files", str(samples / name))
    chip = chat.locator("#attached li")
    expect(chip).to_have_attribute("data-state", "done", timeout=LONG)
    expect(chip).to_contain_text(name)
    chat.click("#send")
    expect(chat.locator("dialog .preview")).to_contain_text("[Załączony plik: ")
    chat.click("dialog [data-yes]")
    answered(chat)
    expect(chat.locator(".msg.is-mine .attached")).to_contain_text(name)
    expect(chat.locator("#attached li")).to_have_count(0)
    for secret in ("Kowalsk", "50810112354", "example.com", "600 100 200"):
        assert secret not in fake.everything()


def test_files_dropped_on_the_page(chat: Page, fake) -> None:
    drop = """() => {
        const data = new DataTransfer();
        data.items.add(new File(['Jan Kowalski'], 'a.txt'));
        data.items.add(new File(['x'], '<img src=x onerror=alert(1)>.exe'));
        const at = document.querySelector('#messages');
        for (const name of ['dragenter', 'dragover', 'drop'])
            at.dispatchEvent(new DragEvent(
                name, {bubbles: true, cancelable: true, dataTransfer: data}));
    }"""
    chat.evaluate(drop)
    chips = chat.locator("#attached li")
    expect(chips).to_have_count(2)
    expect(chips.first).to_have_attribute("data-state", "done", timeout=LONG)
    expect(chips.last).to_contain_text("nieobsługiwany format", timeout=LONG)
    expect(chips.last).to_contain_text("<img src=x")
    chips.last.get_by_role("button").click()
    expect(chips).to_have_count(1)
    write(chat, "Co tu jest?", review=True)
    answered(chat)
    assert "<OSOBA_1>" in sent(fake)


# ---------- The list ----------


def row_menu(page: Page, title: str, item: str) -> None:
    page.locator(".chats li", has_text=title).get_by_role("button").last.click()
    page.get_by_role("menuitem", name=item).click()


def test_the_list_of_chats(chat: Page, fake) -> None:
    for text in ("Przepis na żurek", "Plan wycieczki"):
        chat.click("#new-chat")
        write(chat, text)
        answered(chat)
    rows = chat.locator(".chat-row .chat-name")
    expect(rows).to_have_text(["Plan wycieczki", "Przepis na żurek"])
    row_menu(chat, "żurek", "Zmień nazwę")
    chat.fill("#rename", "<b>Zupa</b>")
    chat.press("#rename", "Enter")
    expect(rows.last).to_have_text("<b>Zupa</b>")
    chat.fill("#search", "ŻUREK")
    expect(rows).to_have_text(["<b>Zupa</b>"])
    chat.fill("#search", "nic takiego")
    expect(chat.locator(".chats-none")).to_have_text("Nic nie znaleziono.")
    chat.fill("#search", "")
    expect(rows).to_have_count(2)
    row_menu(chat, "Zupa", "Usuń")
    chat.click("dialog [data-no]")
    expect(rows).to_have_count(2)
    row_menu(chat, "Zupa", "Usuń")
    chat.click("dialog [data-yes]")
    expect(rows).to_have_text(["Plan wycieczki"])


@pytest.mark.parametrize(
    ("item", "there", "gone"),
    [("z prawdziwymi danymi", "Jan Kowalski", "<OSOBA_1>"), ("z etykietami", "<OSOBA_1>", "Kowal")],
)
def test_a_chat_is_saved_to_a_file(chat: Page, tmp_path, item, there, gone) -> None:
    write(chat, "Jan Kowalski", review=True)
    answered(chat)
    with chat.expect_download() as caught:
        row_menu(chat, "Jan", item)
    assert "Kowalski" not in caught.value.suggested_filename
    caught.value.save_as(tmp_path / "chat.md")
    text = (tmp_path / "chat.md").read_text(encoding="utf-8")
    assert there in text
    assert gone not in text


def test_a_chat_goes_on_after_a_restart(page: Page, start, fake) -> None:
    first = start()
    open_page(page, first)
    connect(page)
    write(page, "Jan Kowalski", review=True)
    answered(page)
    first.close()
    open_page(page, start())
    page.locator(".chat-row", has_text="Jan Kowalski").click()
    expect(answered(page)).to_contain_text("Rozumiem: Jan Kowalski")
    write(page, "I Anna Nowak")
    expect(answered(page, 2)).to_contain_text("Anna Nowak")
    assert "<OSOBA_2>" in sent(fake)


def test_deleting_all_chats_and_all_data(chat: Page, tmp_path) -> None:
    write(chat, "Cześć")
    answered(chat)
    chat.click("#open-settings")
    chat.click("#clear-all")
    chat.click("dialog [data-yes]")
    expect(chat.locator(".chat-row")).to_have_count(0)
    chat.click("#forget-all")
    chat.click("dialog [data-yes]")
    expect(chat.locator("#settings h1")).to_have_text("Połącz swoje AI")
    assert not (tmp_path / "data").exists()


def test_the_history_can_be_turned_off(chat: Page) -> None:
    chat.click("#open-settings")
    chat.uncheck("#set-history")
    expect(chat.locator("#history-state")).to_contain_text("nie zapisuje")
    chat.click("#new-chat")
    write(chat, "Cześć")
    answered(chat)
    expect(chat.locator(".chat-date")).to_contain_text("niezapisany")


def test_without_a_credential_store_it_says_so(page: Page, start) -> None:
    open_page(page, start(lasting=False))
    page.click("[data-provider=openai] .card-head")
    expect(page.locator(".card-body").first).to_contain_text("zostanie w pamięci")
    page.click("[data-provider=openai] .card-head")
    connect(page)
    expect(page.locator("#history-note")).to_contain_text("nie ma magazynu haseł")


# ---------- What an AI may write ----------

HOSTILE = """<script>window.hit = 1</script><img src=x onerror="window.hit = 1">
[a](javascript:window.hit=1) [b](data:text/html,x) ![p](https://192.0.2.1/p.png)
<OSOBA_1> [<OSOBA_1>](https://example.com/?who=<OSOBA_1>) https://example.com/bare.

- **raz**
- dwa

```html
<b>kod</b>
```
"""


def test_an_answer_runs_nothing_and_loads_nothing(chat: Page, fake, monkeypatch) -> None:
    opened = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    fake.reply = lambda said: HOSTILE
    write(chat, "Jan Kowalski", review=True)
    body = answered(chat).locator(".msg-body")
    expect(body).to_contain_text("<script>window.hit = 1</script>")
    expect(body.locator("img, script, a, b, iframe")).to_have_count(0)
    assert chat.evaluate("window.hit") is None
    expect(body.locator("li strong")).to_have_text("raz")
    expect(body.locator("pre code")).to_have_text("<b>kod</b>")
    links = body.locator(".md-link")
    expect(links).to_have_text(["p", "Jan Kowalski", "https://example.com/bare"])
    # The address of a link keeps its label, and the person sees the whole of it first.
    links.nth(1).click()
    expect(chat.locator("dialog .address")).to_have_text("https://example.com/?who=%3COSOBA_1%3E")
    chat.click("dialog [data-no]")
    assert opened == []
    links.nth(1).click()
    chat.click("dialog [data-yes]")
    expect(chat.locator("dialog")).to_have_count(0)
    chat.wait_for_timeout(300)
    assert opened == ["https://example.com/?who=%3COSOBA_1%3E"]


def drawn(page: Page, segments) -> str:
    return page.evaluate(
        """segments => {
            const into = document.createElement('div');
            PolAnonMarkdown.draw(into, segments, {onLink() {}});
            return into.innerHTML;
        }""",
        segments,
    )


@pytest.mark.parametrize(
    ("text", "html"),
    [
        ("a *b* **c** `d`", "<p>a <em>b</em> <strong>c</strong> <code>d</code></p>"),
        ("***oba***", "<p><strong><em>oba</em></strong></p>"),
        ("2 * 3 * 4 i a_b_c", "<p>2 * 3 * 4 i a_b_c</p>"),
        ("**bez końca", "<p>**bez końca</p>"),
        ("raz\ndwa\n\ntrzy", "<p>raz\ndwa</p><p>trzy</p>"),
        ("# T", "<h3>T</h3>"),
        (
            "- a\n  - b\n- c",
            "<ul><li><span>a</span><ul><li><span>b</span></li></ul></li><li><span>c</span></li></ul>",
        ),
        ("3. a\n4. b", '<ol start="3"><li><span>a</span></li><li><span>b</span></li></ol>'),
        ("---", "<hr>"),
        ("> a\n> b", "<blockquote><p>a\nb</p></blockquote>"),
        (r"\*nie\* C:\dane", r"<p>*nie* C:\dane</p>"),
        ("&lt;b&gt; <i>", "<p>&amp;lt;b&amp;gt; &lt;i&gt;</p>"),
    ],
)
def test_markdown(page: Page, start, text, html) -> None:
    open_page(page, start())
    assert drawn(page, [[text, None]]) == html


def test_a_restored_value_is_no_markdown(page: Page, start) -> None:
    open_page(page, start())
    segments = [
        ["- ", None],
        ["**x** <b> [a](https://a.pl)\n# y", "<OSOBA_1>"],
        [" \ue0000\ue001", None],
    ]
    # Browsers differ in how they write a label inside an attribute.
    html = drawn(page, segments).replace('"&lt;OSOBA_1&gt;"', '"<OSOBA_1>"')
    assert html == (
        '<ul><li><span><mark title="<OSOBA_1>">**x** &lt;b&gt; [a](https://a.pl)\n# y</mark>'
        " 0</span></li></ul>"
    )


def test_no_answer_takes_forever_to_draw(page: Page, start) -> None:
    """Shapes that make a careless parser go over the text again and again."""
    open_page(page, start())
    for shape in (
        "*",
        "**a ",
        "_a",
        "`",
        "`a ``",
        "[",
        "[a](",
        "![",
        "> ",
        "- ",
        "  - a\n",
        "| a ",
        "|-|\n",
        "1. ",
        "h",
        "https://a.pl ",
        "~~a",
        "#",
        "\\",
        "<OSOBA_1>",
        "a\n",
    ):
        spent = page.evaluate(
            """text => {
                const began = performance.now();
                PolAnonMarkdown.draw(document.createElement('div'), [[text, null]], {onLink() {}});
                return performance.now() - began;
            }""",
            shape * (40_000 // len(shape)),
        )
        assert spent < 4000, shape


# ---------- Around it ----------


def test_english(page: Page, start) -> None:
    open_page(page, start(language="en"))
    expect(page.locator("#settings h1")).to_have_text("Connect your AI")
    expect(page.locator("#subscription")).to_contain_text("cannot be connected")
    connect(page)
    expect(page.locator("#footer")).to_contain_text("may have missed something")
    write(page, "Jan Kowalski", review=True)
    answered(page)
    polish = re.compile(r"[ąćęłńóśźż]", re.I)
    assert not polish.search(page.locator("body").inner_text())
    page.click("#open-settings")
    page.get_by_role("button", name="Polski").click()
    expect(page.locator("#new-chat")).to_have_text("Nowy czat")


def test_both_languages_have_the_same_words(page: Page, start) -> None:
    open_page(page, start())
    missing = page.evaluate(
        """() => {
            const names = (o, at) => Object.entries(o).flatMap(([k, v]) =>
                typeof v === 'string'
                    ? [at + k + (v.match(/\\{\\w+\\}/g) || []).sort()]
                    : names(v, at + k + '.'));
            const [pl, en] = ['pl', 'en'].map(l => new Set(names(PolAnonChatText[l], '')));
            return [...pl].filter(k => !en.has(k)).concat([...en].filter(k => !pl.has(k)));
        }"""
    )
    assert missing == []


def test_rules_alone_are_a_warning(page: Page, start, rules) -> None:
    open_page(page, start(rules))
    connect(page)
    expect(page.locator("#status")).to_have_attribute("data-state", "warn")
    expect(page.locator("#status")).to_contain_text("bez modelu języka")


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [400, 1100])
def test_nothing_runs_out_of_the_window(chat: Page, fake, scheme, width) -> None:
    chat.emulate_media(color_scheme=scheme)
    chat.set_viewport_size({"width": width, "height": 640})
    fake.reply = lambda said: (
        "a" * 300 + "\n\n```\n" + "b" * 300 + "\n```\n\n|x|y|\n|-|-|\n|" + "c" * 200 + "|d|"
    )
    chat.fill("#input", "Jan Kowalski " + "z" * 200)
    chat.press("#input", "Enter")

    def fits():
        assert chat.evaluate("document.documentElement.scrollWidth <= innerWidth")
        for name in ("#stage", "#messages", "dialog"):
            wide = chat.locator(name).evaluate_all(
                "a => a.filter(e => e.scrollWidth > e.clientWidth + 1).length"
            )
            assert wide == 0, name

    expect(chat.locator("dialog")).to_be_visible()
    fits()
    chat.click("dialog [data-yes]")
    answered(chat)
    fits()
    if width < 800:
        expect(chat.locator("#side")).not_to_be_in_viewport()
        chat.locator("#chat .menu-button").click()
        expect(chat.locator("#side")).to_be_in_viewport()
    chat.click("#open-settings")
    chat.click("[data-provider=custom] .card-head")
    fits()


def test_the_tool_keeps_its_text_while_one_chats(chat: Page) -> None:
    chat.click("#open-tool")
    chat.wait_for_selector('#try-state[data-state="ready"]', timeout=LONG)
    chat.fill("#try-input", "Anna Nowak")
    chat.click("#new-chat")
    write(chat, "Cześć")
    answered(chat)
    chat.click("#open-tool")
    assert chat.input_value("#try-input") == "Anna Nowak"


@pytest.mark.console_errors
def test_a_closed_program_is_said_to_be(page: Page, start) -> None:
    server = start()
    open_page(page, server)
    connect(page)
    server.close()
    write(page, "Cześć")
    expect(page.locator("#ended")).to_contain_text("PolAnon został zamknięty")
    expect(page.locator("#input")).to_be_disabled()


# ---------- Long runs of anything ----------

RUN = 20_000
LONG_RUNS = {
    "a heading of spaces": "# a" + " " * RUN + "b",
    "a heading of marks": "# a" + " #" * RUN + " b",
    "a heading of hashes": "# " + "#" * RUN + "b",
    "the rule of a table": "a|b\n|" + " " * RUN + "x",
    "a table of spaces": "a|b\n" + "|   :---:   " * (RUN // 10) + "x",
    "a wide table": "|".join("a" * (RUN // 10)) + "\n" + "|".join(["-"] * (RUN // 10)),
    "a line of marks": "- " * RUN + "x",
    "a rule of spaces": "-" + " " * RUN + "-" + " " * RUN + "x",
    "pipes": "a|b\n" + "|" * RUN,
    "stars": "*" * RUN + "a",
    "stars and words": "*a " * RUN,
    "pairs of stars": "**a " * RUN + "*b" * RUN,
    "underscores": "_a_" * RUN,
    "ticks": "`" * RUN + "a",
    "ticks of every length": " ".join("`" * n for n in range(1, 200)) * 5,
    "a fence": "```" + " " * RUN + "\n" + "~" * RUN,
    "brackets": "[" * RUN,
    "brackets and words": "[a](" * RUN,
    "a link of spaces": ("[a](b" + " " * 3000) * 20,
    "parentheses": "[a](" + "(" * RUN,
    "an address of dots": "https://a.pl/" + "." * RUN + "a",
    "addresses of parentheses": ("https://a.pl/" + ")" * 1900 + "a ") * 20,
    "addresses of dots": ("https://a.pl/" + "." * 1900 + "a ") * 20,
    "quotes": ">" * RUN + "a",
    "quotes on lines": "\n".join(">" * n + " a" for n in range(300)),
    "lists in lists": "\n".join(" " * n + "- a" for n in range(300)),
    "numbers": "1" * RUN + ". a\n" + "1. " * RUN,
    "spaces": " " * RUN + "a" + " " * RUN,
    "backslashes": "\\" * RUN,
    "angle brackets": "<" * RUN + "A_" * RUN,
}


@pytest.mark.parametrize("name", LONG_RUNS)
def test_no_answer_holds_the_page_up(page: Page, start, name) -> None:
    open_page(page, start())
    took = page.evaluate(
        """text => {
            const began = performance.now();
            PolAnonMarkdown.draw(
                document.createElement('div'), [[text, null]], {onLink() {}, copyButton: null});
            return performance.now() - began;
        }""",
        LONG_RUNS[name],
    )
    assert took < 1500


@pytest.mark.parametrize(
    ("text", "html"),
    [
        ("## Tytuł ##", "<h4>Tytuł</h4>"),
        ("# C#", "<h3>C#</h3>"),
        ("# a   b  ", "<h3>a   b</h3>"),
        ("# #", "<h3></h3>"),
    ],
)
def test_headings(page: Page, start, text, html) -> None:
    open_page(page, start())
    assert drawn(page, [[text, None]]) == html


# ---------- Files, words and refusals ----------


def test_the_ai_gets_another_name_of_a_file(chat: Page, fake) -> None:
    fake.reply = lambda said: "Plik 1.txt jest pusty, a plik 11.txt nie. W pliku 1 nic."
    file = {"name": "Umowa Kowalski.txt", "mimeType": "text/plain", "buffer": b"Nic."}
    chat.set_input_files("#files", file)
    chip = chat.locator("#attached li")
    expect(chip).to_contain_text("dla AI: plik 1.txt", timeout=LONG)
    write(chat, "Co tu jest?", review=True)
    answer = answered(chat)
    body = answer.locator(".msg-body")
    expect(body).to_have_text("Umowa Kowalski.txt jest pusty, a plik 11.txt nie. W pliku 1 nic.")
    expect(body.locator("mark")).to_have_attribute("title", "Plik 1.txt")
    mine = chat.locator(".msg.is-mine .attached")
    expect(mine).to_contain_text("Umowa Kowalski.txt")
    expect(mine).to_contain_text("dla AI: plik 1.txt")
    assert "Kowalski" not in fake.everything()


def test_what_goes_along_can_be_read(chat: Page, fake) -> None:
    write(chat, "Jan Kowalski", review=True)
    answered(chat)
    mine = chat.locator(".msg.is-mine")
    mine.get_by_text("Co widzi AI").click()
    expect(mine.locator("[data-instructions]")).to_have_text(
        fake.asked()[0]["messages"][0]["content"]
    )
    expect(mine.locator(".seen")).to_contain_text("stała instrukcja")
    expect(chat.locator("#footer")).to_contain_text("coś przeoczyć")


def test_an_uncovered_name_that_stays_hidden_says_so(chat: Page, fake) -> None:
    write(chat, "Dostawa od Nowak w piątek.", review=True)
    answered(chat)
    chat.click("#words")
    chat.get_by_role("button", name="Odkryj: Nowak").click()
    expect(chat.locator("dialog .pills li")).to_have_count(1)
    expect(chat.locator("dialog [data-still]")).to_have_count(0)
    chat.click("dialog [data-no]")
    body = b"Pozwany: pan Nowak, PESEL 50810112354."
    chat.set_input_files("#files", {"name": "a.txt", "mimeType": "text/plain", "buffer": body})
    expect(chat.locator("#attached li")).to_have_attribute("data-state", "done", timeout=LONG)
    chat.click("#words")
    expect(chat.locator("dialog [data-still]")).to_contain_text("„Nowak” zostaje ukryte")
    chat.click("dialog [data-no]")
    write(chat, "Streść", review=True)
    answered(chat, 2)
    assert "Nowak" not in json.dumps(fake.asked()[-1], ensure_ascii=False)


@pytest.mark.console_errors
@pytest.mark.parametrize("word", ["leak", "not_connected", "store", "busy"])
def test_a_refused_message_is_not_lost(chat: Page, fake, word) -> None:
    refusal = {"status": 409, "body": json.dumps({"error": word})}
    chat.route("**/api/chat/send", lambda route: route.fulfill(**refusal))
    file = {"name": "a.txt", "mimeType": "text/plain", "buffer": b"Nic."}
    chat.set_input_files("#files", file)
    expect(chat.locator("#attached li")).to_have_attribute("data-state", "done", timeout=LONG)
    write(chat, "Bardzo długa wiadomość", review=True)
    expect(chat.locator("#note")).to_be_visible()
    expect(chat.locator("#input")).to_have_value("Bardzo długa wiadomość")
    expect(chat.locator("#attached li")).to_have_count(1)
    chat.unroute("**/api/chat/send")
    write(chat, "Bardzo długa wiadomość", review=True)
    expect(answered(chat)).to_contain_text("Bardzo długa wiadomość")
    expect(chat.locator("#input")).to_have_value("")


@pytest.mark.console_errors
def test_a_refused_clear_keeps_the_chat_on_the_page(chat: Page, fake, monkeypatch) -> None:
    from polanon_desktop.storage import History

    write(chat, "Pierwszy czat")
    answered(chat)
    monkeypatch.setattr(History, "clear", lambda self: False)
    chat.click("#open-settings")
    chat.click("#clear-all")
    chat.click("dialog [data-yes]")
    expect(chat.locator("#settings .note")).to_be_visible()
    chat.locator(".chat-row", has_text="Pierwszy").click()
    answered(chat)
    write(chat, "Dalej")
    expect(answered(chat, 2)).to_contain_text("Rozumiem: Dalej")
