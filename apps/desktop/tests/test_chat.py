"""The chat over the app's own API, against an invented provider. All data is invented.

What counts is what the provider received: no original value, in no request, in any shape.
"""

import itertools
import json
import logging
import random
import re
import threading
import time
import unicodedata
from urllib.parse import quote, unquote

import pytest
from conftest import pdf_with_text
from fake_ai import KEY, MemoryStore
from polanon import restore

from polanon_desktop import storage
from polanon_desktop.__main__ import main
from polanon_desktop.self_test import Client
from polanon_desktop.server import CHAT_HEADER, FILE_NAME_HEADER, Server
from polanon_desktop.vault import Vault

TOKEN = re.compile(r"<[A-ZĄĆĘŁŃÓŚŹŻ]+(?:_[A-ZĄĆĘŁŃÓŚŹŻ]+)*_\d+>")


class Chat(Client):
    """What the page's script does for one conversation."""

    def __init__(self, server, provider="openai"):
        super().__init__(server)
        self.server = server
        self.provider, self.model, self.id = provider, "model-a", ""

    def ready(self):
        while json.loads(self.request("GET", "/api/status")[2])["state"] == "loading":
            pass
        return self

    def connect(self, provider=None, key=KEY, base=""):
        self.provider = provider or self.provider
        account = {"provider": self.provider, "key": key, "base": base}
        self.job("chat/check", **account)
        return self.job("chat/save", model=self.model, **account)

    def new(self):
        self.id = self.job("chat/new")["id"]
        return self

    def chat(self, name, **fields):
        return self.job(f"chat/{name}", id=self.id, **fields)

    def open(self, name=None):
        self.id = name or self.id
        return self.chat("open")

    def attach(self, name, body):
        headers = {CHAT_HEADER: self.id, FILE_NAME_HEADER: quote(name)}
        headers["Content-Length"] = str(len(body))
        status, _, answer = self.request("POST", "/api/chat/attach", body, headers)
        return self._result(status, answer)

    def prepare(self, text):
        return self.chat("prepare", text=text, provider=self.provider, model=self.model)

    def events(self, name, **fields):
        fields = {"id": self.id, "provider": self.provider, "model": self.model, **fields}
        status, _, body = self.request("POST", f"/api/chat/{name}", json.dumps(fields).encode())
        if status != 200:
            self._result(status, body)
        return [json.loads(line) for line in body.decode().splitlines()]

    def send(self, text):
        return self.events("send", prepared=self.prepare(text)["prepared"])

    def words(self, hidden=(), kept=()):
        return self.chat("words", hidden=list(hidden), kept=list(kept))


def shown(events):
    """What the person read while it was written."""
    return "".join(piece[0] for e in events if e["type"] == "text" for piece in e["segments"])


def final(events):
    return "".join(piece[0] for piece in events[-1]["message"]["segments"])


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def start(engine, fake, tmp_path, store):
    """Starts a server with the same folder and store each time, as the program does."""
    running = []

    def run(loaded=engine, lasting=True):
        vault = Vault("test", store if lasting else None)
        running.append(Server(load=lambda: loaded, data=tmp_path / "data", vault=vault))
        return running[-1]

    yield run
    for one in running:
        one.close()


@pytest.fixture
def chat(start):
    talking = Chat(start()).ready()
    talking.connect()
    return talking.new()


# ---------- One message and its answer ----------


@pytest.mark.parametrize("provider", ["openai", "anthropic", "openrouter"])
@pytest.mark.parametrize("streams", [True, False])
def test_the_provider_gets_labels_and_the_person_real_text(chat, fake, provider, streams):
    chat.connect(provider)
    fake.streams = streams
    text = "Napisz do Jana Kowalskiego, PESEL 50810112354, tel. 600 100 200."
    events = chat.send(text)
    assert shown(events) == final(events) == f"Rozumiem: {text}"
    (asked,) = fake.asked()
    assert "<OSOBA_1:" in asked["messages"][-1]["content"]
    for secret in ("Kowalsk", "50810112354", "600 100 200"):
        assert secret not in fake.everything()
    assert events[0]["message"]["text"] == text
    assert events[-1]["message"]["end"] == "stop"


def test_without_labels_nothing_is_added(chat, fake):
    chat.send("Ile to jest dwa razy dwa?")
    assert fake.asked()[0]["messages"] == [{"role": "user", "content": "Ile to jest dwa razy dwa?"}]


def test_the_model_is_told_what_labels_are(chat, fake):
    chat.send("Jan Kowalski pyta o termin.")
    first = fake.asked()[0]["messages"][0]
    assert first["role"] == "system"
    assert "Kowalski" not in first["content"]


def test_what_the_ai_sees_is_exactly_what_it_got(chat, fake):
    events = chat.send("Jan Kowalski, PESEL 50810112354")
    seen = chat.chat("seen", message=events[0]["message"]["id"])
    told, asked = fake.asked()[0]["messages"]
    assert seen == {"sent": asked["content"], "again": "", "instructions": told["content"]}
    answer = chat.chat("seen", message=events[-1]["message"]["id"])["sent"]
    assert answer == f"Rozumiem: {seen['sent']}"


def test_the_whole_conversation_goes_again_with_the_same_labels(chat, fake):
    chat.send("Jan Kowalski pyta o termin.")
    chat.send("A Anna Nowak o cenę. Odpisz Janowi Kowalskiemu.")
    messages = fake.asked()[1]["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert messages[1]["content"] == fake.asked()[0]["messages"][1]["content"]
    assert "<OSOBA_1:" in messages[3]["content"]
    assert "<OSOBA_2>" in messages[3]["content"]
    assert "Nowak" not in fake.everything()


def test_every_split_of_an_answer_restores_the_same(chat, fake):
    chat.send("Jan Kowalski, PESEL 50810112354")
    answer = "Dla <OSOBA_1>: **<PESEL_1>**, a <OSOBA_9> i < 5 <b>."
    wanted = "Dla Jan Kowalski: **50810112354**, a <OSOBA_9> i < 5 <b>."
    fake.reply = lambda said: answer
    cuts = [[answer[:i], answer[i:]] for i in range(1, len(answer))]
    cuts += [list(answer), [answer]]
    draw = random.Random(5)  # noqa: S311
    for _ in range(20):
        places = sorted(draw.sample(range(1, len(answer)), 6))
        ends = [0, *places, len(answer)]
        cuts.append([answer[a:b] for a, b in itertools.pairwise(ends)])
    for cut in cuts:
        fake.pieces = lambda text, cut=cut: cut
        events = chat.events("again")
        assert shown(events) == final(events) == wanted, cut
        for event in events:
            for text, token in event.get("segments", []):
                # Never half of a label, which would jump to a name a moment later.
                assert token or not re.search(r"<(?:OSOBA|PESEL)(?:_1)?$", text), cut


def test_a_label_the_person_types_is_text_and_no_persons_name(chat, fake):
    chat.send("Jan Kowalski")
    events = chat.send("Co znaczy <OSOBA_1>?")
    assert events[0]["message"]["text"] == "Co znaczy <OSOBA_1>?"
    assert fake.asked()[1]["messages"][-1]["content"] == "Co znaczy [OSOBA_1]?"


def test_a_label_the_model_invents_never_becomes_somebody(chat, fake):
    fake.reply = lambda said: "Może <OSOBA_2> albo <OSOBA_3>."
    chat.send("Jan Kowalski pyta.")
    fake.reply = lambda said: "Dobrze."
    chat.send("Anna Nowak też.")
    opened = chat.open()
    assert opened["messages"][1]["segments"] == [["Może <OSOBA_2> albo <OSOBA_3>.", None]]
    assert "<OSOBA_4>" in fake.asked()[1]["messages"][-1]["content"]


def test_a_second_answer_takes_the_place_of_the_first(chat, fake):
    chat.send("Jan Kowalski pyta.")
    fake.reply = lambda said: "Inaczej, <OSOBA_1>."
    chat.events("again")
    messages = chat.open()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[1]["segments"] == [
        ["Inaczej, ", None],
        ["Jan Kowalski", "<OSOBA_1>"],
        [".", None],
    ]
    fake.status = 500
    events = chat.events("again")
    assert [e["type"] for e in events] == ["start", "error", "end"]
    assert chat.open()["messages"] == messages


# ---------- Random conversations ----------

PEOPLE = ["Jan Kowalski", "Anna Nowak", "Piotr Wiśniewski", "Zofia Mazur", "Gerwazy Ćwikliński"]
NUMBERS = ["50810112354", "600 100 200", "jan.kowalski@example.com", "501 222 333"]
PLACES = ["ul. Lipowa 5, 00-950 Warszawa", "ul. Polna 12/3, 30-001 Kraków"]
CODENAMES = ["Operacja Zimorodek", "projekt Kormoran"]
FRAMES = [
    "Napisz do: {}.",
    "{} prosi o kontakt, {}.",
    "Umowa z {} ({}), adres: {}.",
    "Czy {} i {} się znają?",
    "{}\n- {}\n- {}",
    "Streść to jednym zdaniem.",
]


def squeezed(text):
    """Without spaces and accents, in lower case: a value in another shape is still that value."""
    plain = unicodedata.normalize("NFKD", unquote(text).casefold())
    return "".join(c for c in plain if c.isalnum())


@pytest.mark.parametrize("seed", range(40))
def test_no_random_conversation_gives_a_value_away(start, fake, seed):
    draw = random.Random(seed)  # noqa: S311
    chat = Chat(start(), draw.choice(["openai", "anthropic"])).ready()
    chat.connect()
    chat.new()
    used, values, open_now = set(), {}, set()
    hidden, kept, open_kept, files = [], [], set(), 0

    def check():
        everything = fake.everything()
        flat = squeezed(everything)
        for value in used:
            assert value not in everything, value
            assert squeezed(value) not in flat, value
        for entry in chat.open()["table"]:
            # A label never changes its value.
            assert values.setdefault(entry["token"], entry["value"]) == entry["value"]

    for _ in range(9):
        step = draw.random()
        pool = PEOPLE + NUMBERS + PLACES + hidden
        frame = draw.choice(FRAMES)
        picked = [draw.choice(pool) for _ in range(frame.count("{}"))]
        text = frame.format(*picked)
        if step < 0.35:
            # The engine finds most of these by itself too, and then they stay hidden.
            if hidden and draw.random() < 0.5:
                word = hidden.pop(draw.randrange(len(hidden)))
                if word in CODENAMES:
                    open_now.add(word)
            else:
                word = draw.choice(CODENAMES + PEOPLE + NUMBERS[:2])
                if word not in hidden:
                    hidden.append(word)
                open_now.discard(word)
            if draw.random() < 0.4:
                kept = [draw.choice([*PEOPLE, "Kowalski", "Nowak", "Mazur", "Kraków"])]
            # A name that only the model saw may be uncovered, and goes out from then on.
            open_kept = set(chat.words(hidden, kept)["kept"])
            continue
        if step < 0.65:
            name = f"{draw.choice(PEOPLE)} {draw.randrange(99)}.txt"
            chat.attach(name, f"{text}\n{draw.choice(PEOPLE)}".encode())
            files += 1
            used.update(p for p in PEOPLE if p in name)
            if draw.random() < 0.5:
                # Hidden and uncovered with the file there, which once put the value back in.
                word = draw.choice(PEOPLE + NUMBERS[:2])
                chat.words([*hidden, word], kept)
                chat.words(hidden, kept)
        if step > 0.9:
            fake.reply = lambda said: "Może <OSOBA_7>? " + said
        # Each request holds the whole conversation. An older one may show what was open then.
        fake.requests.clear()
        used.update(picked)
        used -= open_now | open_kept
        events = chat.send(text)
        assert shown(events) == final(events)
        assert len(fake.requests) == 1
        check()
        opened = chat.open()
        assert opened["messages"][-2]["text"] == text
        sent = fake.asked()[-1]["messages"][-1]["content"]
        assert final(events).endswith(restore(sent, values))
        if draw.random() < 0.2:
            chat.events("again")
            check()


def test_hiding_a_word_later_hides_it_in_what_was_said_before(chat, fake):
    chat.send("Hasło kormoran rusza jutro.")
    assert "kormoran" in fake.everything()
    fake.requests.clear()
    chat.words(["Hasło kormoran"])
    chat.send("Kiedy?")
    assert "kormoran" not in fake.everything()
    assert chat.chat("seen", message=1)["sent"] == "Hasło kormoran rusza jutro."
    assert "kormoran" not in chat.chat("seen", message=1)["again"]
    assert chat.open()["messages"][0]["text"] == "Hasło kormoran rusza jutro."
    assert final([{"message": chat.open()["messages"][1]}]) == (
        "Rozumiem: Hasło kormoran rusza jutro."
    )


def test_uncovering_a_word_works_from_the_next_message(chat, fake):
    chat.send("Spotkanie w Gdańsku.")
    table = chat.open()["table"]
    assert [entry["value"] for entry in table] == ["Gdańsku"]
    label = table[0]["token"]
    assert chat.words(kept=["Gdańsku"])["refused"] == []
    chat.send("Spotkanie w Gdańsku o 10.")
    messages = fake.asked()[1]["messages"]
    assert "w Gdańsku o 10" in messages[-1]["content"]
    assert label in messages[1]["content"]
    assert chat.open()["messages"][0]["text"] == "Spotkanie w Gdańsku."


@pytest.mark.parametrize(
    ("word", "reason"),
    [("50810112354", "identifier"), ("Jan Kowalski", "person"), ("nieobecny", "not_hidden")],
)
def test_what_may_not_be_uncovered_stays_and_says_why(chat, word, reason):
    chat.send("Jan Kowalski, PESEL 50810112354")
    answer = chat.words(kept=[word])
    assert answer["refused"] == [{"word": word, "reason": reason}]
    assert answer["kept"] == []


# ---------- Files ----------


def test_files_are_masked_and_deleted(chat, fake, samples, start):
    for name in (
        "umowa.docx",
        "klienci.xlsx",
        "pismo.pdf",
        "lista.csv",
        "dane.json",
        "notatka.txt",
    ):
        answer = chat.attach(name, (samples / name).read_bytes())
        assert answer["attached"][-1]["error"] == "", name
        assert answer["attached"][-1]["count"] > 0, name
    ready = chat.prepare("Streść te pliki.")
    assert ready["review"]
    events = chat.events("send", prepared=ready["prepared"])
    assert [f["name"] for f in events[0]["message"]["files"]][:2] == ["umowa.docx", "klienci.xlsx"]
    sent = fake.asked()[0]["messages"][-1]["content"]
    assert sent.count("[Załączony plik: ") == 6
    for secret in ("Kowalsk", "50810112354", "example.com", "600 100 200", "1090 1014"):
        assert secret not in fake.everything()
    folder = chat.server._workspace.folder
    assert [p.name for p in folder.iterdir() if p.name.startswith("chat-")] == []
    assert chat.open()["attached"] == []


def test_a_name_in_a_file_name_is_masked_too(chat, fake):
    chat.attach("Gerwazy Ćwikliński - umowa.txt", "Gerwazy Ćwikliński podpisał.".encode())
    chat.send("Co tu jest?")
    assert "wikli" not in fake.everything()


def test_what_a_file_gives_away_is_hidden_in_the_message(chat, fake):
    chat.attach("a.txt", b"Klient: Zdzislaw Brzeczyszczykiewicz, PESEL 50810112354")
    chat.send("50810112354 i Brzeczyszczykiewicz")
    assert "Brzeczyszczykiewicz" not in fake.everything()


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("stary.doc", "unsupported"),
        ("skan.jpg", "ocr_unavailable"),
        ("zepsuty.docx", None),
        ("bez-rozszerzenia", "unsupported"),
    ],
)
def test_a_file_that_cannot_be_read_says_so_and_is_not_sent(chat, fake, samples, name, reason):
    body = (samples / name).read_bytes() if (samples / name).exists() else b"Jan Kowalski"
    error = chat.attach(name, body)["attached"][0]["error"]
    assert error
    assert reason is None or error == reason
    with pytest.raises(RuntimeError, match="empty"):
        chat.prepare("")
    chat.send("Sam tekst")
    assert "plik" not in fake.asked()[0]["messages"][-1]["content"]


def test_a_file_can_be_left_out(chat, fake):
    added = chat.attach("a.txt", b"Jan Kowalski")["attached"][0]
    assert chat.chat("detach", file=added["id"])["attached"] == []
    chat.send("Nic")
    assert fake.asked()[0]["messages"][-1]["content"] == "Nic"


def test_ten_files_and_no_more(chat):
    for number in range(10):
        chat.attach(f"{number}.txt", b"x")
    with pytest.raises(RuntimeError, match="too_many"):
        chat.attach("11.txt", b"x")


# ---------- The look before sending ----------


def test_the_first_message_with_labels_is_shown_before_it_goes(chat, fake):
    assert not chat.prepare("Dwa razy dwa?")["review"]
    ready = chat.prepare("Jan Kowalski")
    assert ready["review"]
    assert (ready["sent"], ready["count"]) == ("<OSOBA_1>", 1)
    assert ready["to"] == f"http://127.0.0.1:{fake.port}"
    chat.events("send", prepared=ready["prepared"])
    assert not chat.prepare("Jan Kowalski i Anna Nowak")["review"]
    chat.attach("a.txt", b"nic")
    assert chat.prepare("x")["review"]
    chat.job("chat/set", review=False)
    assert not chat.prepare("x")["review"]


def test_what_was_shown_is_what_goes(chat, fake):
    old = chat.prepare("Jan Kowalski")["prepared"]
    chat.prepare("Anna Nowak")
    with pytest.raises(RuntimeError, match="changed"):
        chat.events("send", prepared=old)
    now = chat.prepare("Anna Nowak")["prepared"]
    chat.words(["Nowak"])
    with pytest.raises(RuntimeError, match="changed"):
        chat.events("send", prepared=now)
    assert fake.asked() == []


@pytest.mark.parametrize("where", ["mask", "with_register"])
def test_when_masking_fails_nothing_is_sent(chat, fake, monkeypatch, where):
    def broken(*arguments, **more):
        raise RuntimeError("Jan Kowalski")

    monkeypatch.setattr(f"polanon_desktop.masker.Masker.{where}", broken)
    with pytest.raises(RuntimeError, match="masking"):
        chat.prepare("Jan Kowalski")
    assert fake.asked() == []


def test_the_last_check_refuses_what_masking_let_through(chat, fake, monkeypatch):
    chat.send("Jan Kowalski")
    fake.requests.clear()
    monkeypatch.setattr("polanon_desktop.masker.Masker.cover", lambda self, text: text)
    monkeypatch.setattr("polanon_desktop.masker.Masker.mask", lambda self, text, check=None: text)
    ready = chat.prepare("Jan Kowalski jeszcze raz")
    with pytest.raises(RuntimeError, match="leak"):
        chat.events("send", prepared=ready["prepared"])
    assert fake.requests == []
    assert len(chat.open()["messages"]) == 2


@pytest.mark.parametrize("text", ["", " \n\t "])
def test_nothing_is_no_message(chat, text):
    with pytest.raises(RuntimeError, match="empty"):
        chat.prepare(text)


def test_half_an_emoji_and_a_message_that_is_too_long(chat, fake):
    chat.send("ok \ud83d")
    with pytest.raises(RuntimeError, match="text_too_long"):
        chat.prepare("a" * 200_001)


# ---------- Stop, errors, two at once ----------


def in_the_background(chat, text):
    got = []
    ready = chat.prepare(text)["prepared"]
    thread = threading.Thread(target=lambda: got.extend(chat.events("send", prepared=ready)))
    thread.start()
    return thread, got


def wait_for(condition):
    until = time.monotonic() + 20
    while not condition():
        assert time.monotonic() < until
        time.sleep(0.02)


def test_stop_keeps_what_came(chat, fake):
    fake.delay = 0.05
    fake.reply = lambda said: "Jan " * 500
    thread, got = in_the_background(chat, "Jan Kowalski")
    time.sleep(0.6)
    chat.chat("stop")
    thread.join(10)
    assert got[-1]["stop"] == "stopped"
    assert 0 < len(final(got)) < 1900
    assert not [e for e in got if e["type"] == "error"]
    assert chat.open()["busy"] is False
    fake.reset()
    chat.send("Dalej")
    assert [m["role"] for m in fake.asked()[-1]["messages"]][-3:] == ["user", "assistant", "user"]


def test_one_answer_at_a_time(chat, fake):
    fake.hold.clear()
    thread, _ = in_the_background(chat, "Raz")
    wait_for(lambda: fake.asked())
    for job in (lambda: chat.prepare("Dwa"), lambda: chat.events("again")):
        with pytest.raises(RuntimeError, match="busy"):
            job()
    with pytest.raises(RuntimeError, match="busy"):
        chat.attach("a.txt", b"x")
    fake.hold.set()
    thread.join(10)
    assert len(fake.asked()) == 1


def test_a_page_that_goes_away_leaves_a_whole_conversation(chat, fake):
    import http.client

    fake.delay = 0.02
    fake.reply = lambda said: "słowo " * 3000
    body = {"id": chat.id, "provider": "openai", "model": "model-a"}
    body["prepared"] = chat.prepare("Jan Kowalski")["prepared"]
    connection = http.client.HTTPConnection(chat.host, timeout=20)
    connection.request("POST", "/api/chat/send", json.dumps(body).encode(), chat.headers)
    answer = connection.getresponse()
    answer.read(600)
    answer.close()
    connection.close()
    wait_for(lambda: not chat.open()["busy"])
    messages = chat.open()["messages"]
    assert messages[-1]["end"] == "stopped"
    assert messages[-1]["segments"][0][0].startswith("słowo")


@pytest.mark.parametrize(("status", "word"), [(429, "limit"), (500, "provider"), (402, "credit")])
def test_an_error_is_told_and_the_message_can_be_sent_again(chat, fake, status, word):
    fake.status = status
    events = chat.send("Jan Kowalski")
    assert [e["type"] for e in events] == ["start", "error", "end"]
    assert events[1] == {"type": "error", "word": word, "said": "an invented error"}
    fake.status = 200
    assert shown(chat.events("again")) == "Rozumiem: Jan Kowalski"
    assert len(chat.open()["messages"]) == 2


def test_an_answer_cut_in_a_label_keeps_what_came(chat, fake):
    fake.reply = lambda said: "Pan <OSOBA_1> pyta"
    fake.pieces = lambda text: ["Pan <OSO", "BA_1> pyta"]
    fake.cut_after = 1
    events = chat.send("Jan Kowalski")
    assert events[-2]["type"] == "text"
    assert [e["word"] for e in events if e["type"] == "error"] == ["cut"]
    assert shown(events) == final(events) == "Pan <OSO"
    assert chat.open()["messages"][-1]["end"] == "cut"


def test_two_messages_in_a_row_go_as_one(chat, fake):
    fake.status = 500
    chat.send("Raz")
    fake.status = 200
    chat.send("Dwa")
    assert fake.asked()[-1]["messages"] == [{"role": "user", "content": "Raz\n\nDwa"}]


# ---------- Conversations and the disk ----------


def test_a_conversation_is_there_after_a_restart(chat, fake, start, tmp_path):
    chat.send("Jan Kowalski, PESEL 50810112354")
    chat.words(["Zimorodek"])
    before = chat.open()
    chat.server.close()
    again = Chat(start()).ready()
    (listed,) = again.job("chat/state")["chats"]
    assert listed["title"] == "Jan Kowalski, PESEL 50810112354"
    assert listed["kept"]
    assert again.open(listed["id"]) == before
    again.send("A Anna Nowak i Zimorodek?")
    sent = fake.asked()[-1]["messages"]
    assert "<OSOBA_2>" in sent[-1]["content"]
    assert "Zimorodek" not in fake.everything()
    data = b"".join(p.read_bytes() for p in (tmp_path / "data").iterdir() if p.suffix != ".lock")
    for word in ("Kowalski", "50810112354", "Zimorodek", "Nowak", KEY, KEY[:12]):
        assert word.encode() not in data


def test_the_list_search_rename_and_delete(chat):
    chat.send("Umowa z Janem Kowalskim")
    first = chat.id
    chat.new().send("Przepis na żurek")
    assert [c["title"] for c in chat.job("chat/list")["chats"]] == [
        "Przepis na żurek",
        "Umowa z Janem Kowalskim",
    ]
    for wanted, found in (("KOWALSK", 1), ("żurek", 1), ("rozumiem", 2), ("nic takiego", 0)):
        assert len(chat.job("chat/list", wanted=wanted)["chats"]) == found, wanted
    chat.job("chat/rename", id=first, title="  <img src=x>\n" + "a" * 500)
    title = chat.open(first)["title"]
    assert title.startswith("<img src=x> aaa")
    assert len(title) == 120
    chat.job("chat/rename", id=first, title="  ")
    assert chat.open(first)["title"] == title
    assert [c["id"] for c in chat.job("chat/delete", id=first)["chats"]] != [first]
    with pytest.raises(RuntimeError, match="no_chat"):
        chat.open(first)


def test_deleting_takes_it_off_the_disk(chat, start):
    chat.send("Jan Kowalski")
    chat.job("chat/delete", id=chat.id)
    chat.server.close()
    again = Chat(start()).ready()
    assert again.job("chat/state")["chats"] == []


def test_deleting_while_an_answer_is_written_does_not_bring_it_back(chat, fake, start):
    fake.delay = 0.05
    fake.reply = lambda said: "słowo " * 300
    thread, _ = in_the_background(chat, "Jan Kowalski")
    wait_for(lambda: fake.asked())
    chat.job("chat/delete", id=chat.id)
    thread.join(10)
    chat.server.close()
    assert Chat(start()).ready().job("chat/state")["chats"] == []


def test_with_the_history_off_nothing_is_written(start, fake, tmp_path):
    chat = Chat(start()).ready()
    chat.job("chat/set", history=False)
    chat.connect()
    chat.new().send("Jan Kowalski")
    assert [c["kept"] for c in chat.job("chat/state")["chats"]] == [False]
    assert [p.name for p in (tmp_path / "data").iterdir()] == ["settings.json"]
    assert "Kowalski" not in (tmp_path / "data" / "settings.json").read_text(encoding="utf-8")


def test_without_a_credential_store_keys_and_chats_stay_in_memory(start, fake, tmp_path):
    chat = Chat(start(lasting=False)).ready()
    state = chat.connect()
    assert state["ai"]["keeps_keys"] is False
    assert state["history_state"] == "no_store"
    assert state["keeps"] is False
    chat.new().send("Jan Kowalski")
    assert KEY not in (tmp_path / "data" / "settings.json").read_text(encoding="utf-8")
    assert not (tmp_path / "data" / "history.sqlite3").exists()


def test_deleting_all_data(chat, tmp_path, store):
    chat.send("Jan Kowalski")
    state = chat.job("chat/forgetEverything")
    assert state["chats"] == []
    assert not any(p["connected"] for p in state["ai"]["providers"])
    assert store.secrets == {}
    assert not (tmp_path / "data").exists()
    chat.connect()
    chat.new().send("Od nowa")
    assert len(chat.job("chat/state")["chats"]) == 1


def test_the_uninstaller_can_delete_all_data(chat, tmp_path, store, monkeypatch, capsys):
    chat.send("Jan Kowalski")
    monkeypatch.setattr(storage, "vault_for", lambda folder: Vault("test", store))
    arguments = ["--delete-data", "--data-dir", str(tmp_path / "data")]
    assert main(arguments) == 1  # while the program is open
    chat.server.close()
    assert main(arguments) == 0
    assert store.secrets == {}
    assert not (tmp_path / "data").exists()
    assert main(arguments) == 0
    assert "Kowalski" not in capsys.readouterr().out


def test_an_export_with_real_text_and_one_with_labels(chat):
    chat.send("Jan Kowalski")
    real = chat.chat("export", masked=False)["text"]
    assert "Rozumiem: Jan Kowalski" in real
    masked = chat.chat("export", masked=True)["text"]
    assert "Rozumiem: <OSOBA_1>" in masked
    assert "Kowalski" not in masked


# ---------- Keys ----------


def test_the_key_goes_to_the_provider_and_nowhere_else(chat, fake, store, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    chat.send("Jan Kowalski")
    fake.status = 401
    fake.error = {"error": {"message": f"wrong key {KEY}"}}
    answers = json.dumps([chat.send("Jeszcze raz"), chat.job("chat/state"), chat.open()])
    assert KEY not in answers
    assert KEY not in caplog.text
    assert "Kowalski" not in caplog.text
    (openai,) = [p for p in chat.job("chat/state")["ai"]["providers"] if p["id"] == "openai"]
    assert (openai["has_key"], openai["key_end"]) == (True, KEY[-4:])
    for path in [*(tmp_path / "data").iterdir(), *chat.server._workspace.folder.rglob("*")]:
        if path.is_file() and path.suffix != ".lock":
            assert KEY.encode() not in path.read_bytes(), path
    assert [place for place, secret in store.secrets.items() if KEY in secret] == [
        ("test/key-openai", "key-openai")
    ]


def test_a_short_key_shows_no_end(chat, fake):
    fake.key = "short"
    state = chat.connect("custom", "short", fake.base)
    (custom,) = [p for p in state["ai"]["providers"] if p["id"] == "custom"]
    assert (custom["has_key"], custom["key_end"]) == (True, "")


def test_a_key_is_not_used_for_another_address(chat, fake):
    chat.connect("custom", KEY, fake.base)
    other = fake.base.replace("127.0.0.1", "localhost")
    fake.requests.clear()
    with pytest.raises(RuntimeError, match="key"):
        chat.job("chat/check", provider="custom", key="", base=other)
    assert KEY not in fake.everything()


def test_a_key_is_forgotten(chat, store):
    state = chat.job("chat/forget", provider="openai")
    assert not any(p["connected"] for p in state["ai"]["providers"])
    assert store.secrets == {}
    with pytest.raises(RuntimeError, match="not_connected"):
        chat.prepare("x")


def test_nothing_is_saved_that_was_not_checked(start, fake, store):
    chat = Chat(start()).ready()
    fields = {"provider": "openai", "key": KEY, "base": "", "model": "model-a"}
    with pytest.raises(RuntimeError, match="not_checked"):
        chat.job("chat/save", **fields)
    for key, word in (("", "no_key"), ("a b", "bad_key"), ("wrong", "key")):
        with pytest.raises(RuntimeError, match=word):
            chat.job("chat/check", provider="openai", key=key, base="")
    assert store.secrets == {}


def test_a_store_that_refuses_is_told(start, fake, store):
    chat = Chat(start()).ready()
    fields = {"provider": "openai", "key": KEY, "base": ""}
    chat.job("chat/check", **fields)
    store.broken = True
    with pytest.raises(RuntimeError, match="store"):
        chat.job("chat/save", model="model-a", **fields)
    assert chat.job("chat/state")["ai"]["active"] == ""


@pytest.mark.parametrize("name", ["ollama", "lmstudio"])
def test_a_local_model_needs_no_key(start, fake, name):
    fake.key = ""
    chat = Chat(start()).ready()
    assert chat.job("chat/detect", provider=name) == {"running": True}
    chat.connect(name, "")
    chat.new().send("Jan Kowalski")
    assert "Authorization" not in fake.requests[-1][2]
    fake.close()
    assert chat.job("chat/detect", provider=name) == {"running": False}


def test_only_a_local_model_is_looked_for(start, fake):
    with pytest.raises(RuntimeError, match="no_provider"):
        Chat(start()).job("chat/detect", provider="custom")


# ---------- The endpoints ----------


@pytest.mark.parametrize(
    "link",
    [
        "javascript:alert(1)",
        "file:///c:/",
        "https://",
        "https://a.pl/ b",
        'https://a"b',
        "x" * 5000,
    ],
)
def test_a_link_that_is_none_is_not_opened(chat, monkeypatch, link):
    opened = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    with pytest.raises(RuntimeError):
        chat.job("chat/link", url=link)
    chat.job("chat/link", url="https://example.com/a?b=1")
    assert opened == ["https://example.com/a?b=1"]


JOBS = ["state", "set", "check", "save", "use", "forget", "forgetEverything", "detect", "list"]
JOBS += ["new", "open", "rename", "delete", "clear", "export", "seen", "detach", "words"]
JOBS += ["prepare", "send", "again", "stop", "link", "attach"]


@pytest.mark.parametrize("job", JOBS)
@pytest.mark.parametrize(
    "headers",
    [
        {"X-PolAnon-Token": "wrong"},
        {"X-PolAnon-Token": ""},
        {"Origin": "https://evil.example"},
        {"Host": "evil.example"},
    ],
)
def test_no_job_runs_for_a_stranger(chat, job, headers):
    status, _, body = chat.request("POST", f"/api/chat/{job}", b"{}", headers)
    assert status in (401, 403, 421), body
    assert set(json.loads(body)) == {"error"}
    status, _, _ = chat.request("GET", f"/api/chat/{job}")
    assert status in (404, 405)


@pytest.mark.parametrize("job", JOBS)
@pytest.mark.parametrize("body", [b"", b"[]", b"{", b'"x"', b"[" * 100_000, b'{"id": 5, "url": 5}'])
def test_nonsense_is_refused_with_a_word(chat, fake, job, body):
    if job in ("state", "new", "clear", "forgetEverything", "set", "list") and body.startswith(
        b'{"'
    ):
        return
    status, _, answer = chat.request("POST", f"/api/chat/{job}", body)
    assert 400 <= status < 500, (status, answer)
    assert json.loads(answer)["error"]


def test_a_body_that_is_too_large_is_not_read(chat):
    headers = {"Content-Length": str(21 * 1024 * 1024)}
    assert chat.request("POST", "/api/chat/prepare", b"{}", headers)[0] == 413
    headers = {"Content-Length": str(101 * 1024 * 1024), CHAT_HEADER: chat.id}
    assert chat.request("POST", "/api/chat/attach", b"x", headers)[0] == 413


def test_while_the_engine_loads_the_list_works_and_the_rest_waits(fake, tmp_path, engine):
    hold = threading.Event()

    def load():
        hold.wait(30)
        return engine

    with Server(load=load, data=tmp_path / "data") as server:
        chat = Chat(server)
        assert chat.job("chat/state")["chats"] == []
        with pytest.raises(RuntimeError, match="loading"):
            chat.new()
        hold.set()
        chat.ready().new()


def test_an_error_inside_is_one_word(chat, monkeypatch, caplog):
    def broken(*arguments):
        raise RuntimeError("Jan Kowalski")

    monkeypatch.setattr("polanon_desktop.chat.Chats.listed", broken)
    status, _, body = chat.request("POST", "/api/chat/list", b"{}")
    assert (status, json.loads(body)) == (500, {"error": "failed"})
    assert "Kowalski" not in caplog.text


def test_closing_the_program_keeps_what_was_written(chat, fake, start):
    fake.delay = 0.05
    fake.reply = lambda said: "słowo " * 500
    thread, _ = in_the_background_quietly(chat, "Jan Kowalski")
    time.sleep(0.5)
    chat.server.close()
    thread.join(10)
    again = Chat(start()).ready()
    (listed,) = again.job("chat/state")["chats"]
    messages = again.open(listed["id"])["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[1]["end"] == "stopped"


def in_the_background_quietly(chat, text):
    ready = chat.prepare(text)["prepared"]

    def run():
        try:
            chat.events("send", prepared=ready)
        except Exception as exc:
            ended.append(type(exc))

    ended = []
    thread = threading.Thread(target=run)
    thread.start()
    return thread, ended


def test_the_language_changes_the_page(chat):
    page = f"/{chat.server.key}/"
    assert b'lang="pl"' in chat.request("GET", page)[2]
    chat.job("chat/set", language="en")
    assert b'lang="en"' in chat.request("GET", page)[2]
    for wrong in ("de", True, 1, None):
        with pytest.raises(RuntimeError, match="json"):
            chat.job("chat/set", language=wrong)
    with pytest.raises(RuntimeError, match="json"):
        chat.job("chat/set", review="tak")


def test_rules_alone_still_mask(start, rules, fake):
    chat = Chat(start(rules)).ready()
    chat.connect()
    chat.new().send("Jan Kowalski, PESEL 50810112354")
    assert "50810112354" not in fake.everything()


# ---------- Words that are hidden and uncovered around files ----------


def let_everything_rest(talk, monkeypatch):
    """Break all that keeps a value hidden but the last check."""
    talk.masker.register._retired = set(talk.masker.register.values)
    talk.masker.register.pinned = set()
    monkeypatch.setattr("polanon_desktop.masker.Masker.cover", lambda self, text: text)


CONTRACT = "Umowa. Zleceniobiorca: Jan Kowalski, PESEL 50810112354, tel. 600 100 200."


def last(fake):
    return fake.asked()[-1]["messages"][-1]["content"]


@pytest.mark.parametrize("first", ["file", "word"])
@pytest.mark.parametrize(
    ("hidden", "then"),
    [
        (["50810112354"], []),
        (["Jan Kowalski"], []),
        (["Kowalski"], []),
        (["600 100 200"], []),
        (["50810112354", "Jan Kowalski"], ["Jan Kowalski"]),
        (["50810112354", "600 100 200"], ["50810112354"]),
    ],
)
def test_taking_a_word_off_the_list_uncovers_nothing_the_engine_finds(
    chat, fake, first, hidden, then
):
    if first == "word":
        chat.words(hidden)
    chat.attach("umowa.txt", CONTRACT.encode())
    chat.words(hidden)
    chat.words(then)
    chat.send("Streść umowę.")
    chat.send("A teraz krócej.")
    for secret in ("Kowalski", "50810112354", "600 100 200"):
        assert secret not in fake.everything()
    values = {entry["value"] for entry in chat.open()["table"]}
    assert {"Jan Kowalski", "50810112354", "600 100 200"} <= values


def test_a_word_only_the_person_hid_is_uncovered_in_a_file_again(chat, fake):
    chat.words(["kormoran"])
    chat.attach("a.txt", b"Haslo kormoran rusza jutro.")
    chat.words([])
    chat.send("Co tu jest?")
    assert "Haslo kormoran rusza" in last(fake)


@pytest.mark.parametrize("name", ["Nowak", "Mazur", "Lis", "Wilk"])
@pytest.mark.parametrize("attached", ["before", "after"])
def test_an_uncovered_name_stays_hidden_where_it_is_surely_a_person(chat, fake, name, attached):
    body = f"Pozwany: pan {name}, PESEL 50810112354. Pan {name} nie stawił się.".encode()
    chat.send(f"Dostawa od {name} w piątek.")
    if attached == "before":
        chat.attach("pozew.txt", body)
    chat.words(kept=[name])
    if attached == "after":
        chat.attach("pozew.txt", body)
    assert chat.open()["still"] == ([name] if attached == "after" else [])
    chat.send("Streść.")
    assert name not in last(fake)
    # Nor in what is written after it, by hand or in the older messages.
    chat.send(f"Czy {name} odpisał?")
    assert name not in json.dumps(fake.asked()[-1], ensure_ascii=False)


def test_a_place_that_was_uncovered_is_uncovered_in_a_file_too(chat, fake):
    chat.send("Spotkanie w Gdańsku.")
    # The older message keeps its label, and that hides the word nowhere else.
    assert chat.words(kept=["Gdańsku"])["still"] == []
    chat.attach("a.txt", "Spotkanie w Gdańsku z panem Janem Kowalskim.".encode())
    chat.send("Streść.")
    assert "Gdańsku" in last(fake)
    assert "Kowalski" not in fake.everything()


@pytest.mark.parametrize(
    "gone", ["Jan Kowalski", "Kowalskiego", "50810112354", "600 100 200", "kormoran"]
)
def test_the_last_check_alone_stops_a_value_that_was_uncovered_again(chat, fake, monkeypatch, gone):
    """Whatever the labels are said to be by then: here they all rest, and the text has a value."""
    chat.attach("a.txt", f"{CONTRACT} Projekt kormoran.".encode())
    chat.words(["50810112354", "kormoran"])
    chat.words(["kormoran"])
    ready = chat.prepare("Streść.")["prepared"]
    talk = chat.server.chat.chats._open[chat.id]
    let_everything_rest(talk, monkeypatch)
    talk.prepared.sent += f" {gone}"
    with pytest.raises(RuntimeError, match="leak"):
        chat.events("send", prepared=ready)
    assert fake.asked() == []


def test_the_last_check_remembers_after_a_restart(chat, fake, start, monkeypatch):
    chat.attach("a.txt", CONTRACT.encode())
    chat.words(["50810112354"])
    chat.words([])
    chat.send("Streść.")
    name = chat.id
    chat.server.close()
    again = Chat(start()).ready()
    again.open(name)
    ready = again.prepare("Dalej")["prepared"]
    talk = again.server.chat.chats._open[name]
    let_everything_rest(talk, monkeypatch)
    talk.prepared.sent += " 50810112354"
    with pytest.raises(RuntimeError, match="leak"):
        again.events("send", prepared=ready)


# ---------- What stands in a file already ----------


def filled(kind, text):
    """An invented file of that kind with `text` in it."""
    import io

    from docx import Document
    from openpyxl import Workbook

    made = io.BytesIO()
    if kind == "docx":
        document = Document()
        document.add_paragraph(text)
        document.save(made)
        return made.getvalue()
    if kind == "xlsx":
        book = Workbook()
        book.active.append([text])
        book.save(made)
        return made.getvalue()
    if kind == "pdf":
        return pdf_with_text(text)
    return (json.dumps({"a": text}) if kind == "json" else text).encode()


@pytest.mark.parametrize("kind", ["txt", "csv", "json", "docx", "xlsx", "pdf"])
@pytest.mark.parametrize("first", ["message", "file"])
def test_a_label_in_a_file_is_text_and_no_persons_name(chat, fake, kind, first):
    body = filled(kind, "Pozwany: <OSOBA_1>. Powod: <OSOBA_2:nazwisko>. Anna Nowak.")
    if first == "message":
        chat.send("Jan Kowalski pyta.")
        chat.attach(f"a.{kind}", body)
    else:
        chat.attach(f"a.{kind}", body)
        chat.prepare("Jan Kowalski pyta.")
    events = chat.send("Jan Kowalski pyta: kto jest pozwany?")
    sent = last(fake)
    assert "[OSOBA_1]" in sent
    assert "[OSOBA_2:nazwisko]" in sent
    assert "Pozwany: [OSOBA_1]" in final(events)
    assert "Nowak" not in fake.everything()


# ---------- Names of files ----------


@pytest.mark.parametrize(
    "name",
    ["Nowak.txt", "Umowa Kowalski.txt", "kowalski_umowa.txt", "JanKowalski.TXT", "50810112354.txt"],
)
def test_the_name_of_a_file_never_leaves(chat, fake, name):
    fake.reply = lambda said: "W plik 1.txt nic nie ma."
    view = chat.attach(name, b"Nic tu nie ma.")["attached"][0]
    assert (view["name"], view["label"]) == (name, "plik 1.txt")
    events = chat.send("Co tu jest?")
    chat.attach("drugi.csv", b"a,b")
    chat.send("A tu?")
    assert squeezed(name.rpartition(".")[0]) not in squeezed(fake.everything())
    assert "[Załączony plik: plik 1.txt]" in fake.asked()[0]["messages"][-1]["content"]
    assert "[Załączony plik: plik 2.csv]" in last(fake)
    (file,) = events[0]["message"]["files"]
    assert (file["name"], file["label"]) == (name, "plik 1.txt")
    assert f"W {name} nic nie ma." in chat.chat("export", masked=False)["text"]
    assert name not in chat.chat("export", masked=True)["text"]


# ---------- Refused, and nothing lost ----------


def test_a_chat_the_disk_did_not_delete_goes_on(chat, fake, monkeypatch):
    chat.send("Raz")
    monkeypatch.setattr(storage.History, "delete", lambda self, name: False)
    with pytest.raises(RuntimeError, match="not_deleted"):
        chat.job("chat/delete", id=chat.id)
    assert [c["id"] for c in chat.job("chat/list")["chats"]] == [chat.id]
    assert shown(chat.send("Dwa")) == "Rozumiem: Dwa"


def test_a_refused_delete_does_not_stop_the_answer(chat, fake, monkeypatch):
    fake.hold.clear()
    thread, got = in_the_background(chat, "Raz")
    wait_for(lambda: fake.asked())
    monkeypatch.setattr(storage.History, "delete", lambda self, name: False)
    with pytest.raises(RuntimeError, match="not_deleted"):
        chat.job("chat/delete", id=chat.id)
    fake.hold.set()
    thread.join(10)
    assert got[-1]["stop"] == "stop"


@pytest.mark.parametrize("job", ["clear", "forgetEverything"])
def test_a_refused_clear_keeps_what_this_window_has(chat, fake, start, job):
    """A second window has the history open, so this one keeps its chats in memory alone."""
    chat.send("Zapisane")
    second = Chat(start()).ready()
    assert second.job("chat/state")["history_state"] == "busy"
    second.connect()
    second.new().send("Tylko w pamięci")
    with pytest.raises(RuntimeError, match="not_deleted"):
        second.job(f"chat/{job}")
    assert [c["title"] for c in second.job("chat/list")["chats"]] == ["Tylko w pamięci"]
    assert shown(second.send("Dalej")) == "Rozumiem: Dalej"


@pytest.mark.parametrize("change", ["provider", "model", "address"])
def test_a_message_goes_only_where_the_person_was_told(chat, fake, change):
    chat.connect("custom", KEY, fake.base)
    chat.connect("openai")
    chat.provider = "custom"
    ready = chat.prepare("Jan Kowalski")["prepared"]
    fields = {}
    if change == "provider":
        fields["provider"] = "openai"
    elif change == "model":
        fields["model"] = "model-b"
    else:
        chat.connect("custom", KEY, fake.base.replace("127.0.0.1", "localhost"))
    with pytest.raises(RuntimeError, match="changed"):
        chat.events("send", prepared=ready, **fields)
    assert fake.asked() == []


def test_the_search_waits_for_a_conversation_that_changes(chat):
    chat.send("Jan Kowalski")
    talk = chat.server.chat.chats._open[chat.id]
    found = []
    with talk.lock:
        thread = threading.Thread(
            target=lambda: found.append(chat.server.chat.chats.listed("rozumiem"))
        )
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
    thread.join(10)
    assert len(found[0]) == 1


def test_an_answer_is_restored_with_the_labels_it_was_asked_with(chat, fake):
    """Words may be hidden while it is written, which adds labels to the register."""
    fake.delay = 0.005
    fake.reply = lambda said: "<OSOBA_1> " * 300
    thread, got = in_the_background(chat, "Jan Kowalski")
    wait_for(lambda: fake.asked())
    for number in range(25):
        chat.words([f"slowo{number}"])
    thread.join(30)
    assert final(got) == "Jan Kowalski " * 300


def test_a_piece_of_the_key_in_an_error_is_not_shown(chat, fake):
    fake.status = 400
    for piece in (KEY[:20], KEY[-9:], KEY[7:15], KEY.upper()[:14]):
        fake.error = {"error": {"message": f"Bad key {piece}*** given"}}
        said = chat.send("x")[1]["said"]
        assert said.startswith("Bad key …"), said
        assert not any(KEY[i : i + 6].lower() in said.lower() for i in range(len(KEY) - 5)), said


def test_the_person_can_read_the_instructions_that_go_along(chat, fake):
    plain = chat.send("Dwa razy dwa?")
    labelled = chat.send("Jan Kowalski")
    assert chat.chat("seen", message=plain[0]["message"]["id"])["instructions"] == ""
    said = chat.chat("seen", message=labelled[0]["message"]["id"])["instructions"]
    assert said == fake.asked()[1]["messages"][0]["content"]


def test_a_chat_kept_before_the_findings_were_hides_everything_again(chat, fake):
    from polanon_desktop.chat import Conversation

    chat.words(hidden=["kormoran"])
    chat.send("Hasło kormoran")
    chat.words()
    chats = chat.server.chat.chats
    talk = chats._open[chat.id]
    kept = talk.state()
    for name in ("found", "uncovered"):
        del kept[name]
    assert kept["register"]["retired"]
    chats._open[chat.id] = Conversation(talk.masker._engine, "pl", kept)
    chat.send("Znowu kormoran")
    assert "kormoran" not in last(fake)
