"""What the fourth check of the audit found beside the fixes it looked at: A203-A212.

Each finding has cases that fail on the code before it, and texts of the same shape that must stay
readable. Invented data only. The numbers are those of ``docs/audyt/ZNALEZISKA.md``.
"""

import json
import time

import httpx
import pytest

from polanon import Anonymizer, MaskedTurn, default_guards, leaked_tokens
from polanon._view import detection_view

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def masked(text):
    result = ANONYMIZER.anonymize_sync(text)
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    return result.anonymized


# --- A203: the marks of Markdown between a label and its value ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("**Hasło:** Zima2026!", "**Hasło:** <SEKRET_1>"),
        ("**Hasło**: Zima2026!", "**Hasło**: <SEKRET_1>"),
        ("*Hasło:* Zima2026!", "*Hasło:* <SEKRET_1>"),
        ("__Hasło:__ Zima2026!", "__Hasło:__ <SEKRET_1>"),
        ("- **Hasło tymczasowe:** Zima2026!", "- **Hasło tymczasowe:** <SEKRET_1>"),
        ("**PIN:** `4321`", "**PIN:** `<SEKRET_1>`"),
        ("**PESEL:** 210112016", "**PESEL:** <PESEL_1>"),
        ("**Data urodzenia:** 12.03.1985", "**Data urodzenia:** <DATA_URODZENIA_1>"),
        ("Data urodzenia: `12.03.1985`", "Data urodzenia: `<DATA_URODZENIA_1>`"),
        ("**Nazwisko:** Żółw", "**Nazwisko:** <OSOBA_1>"),
        ("__Nazwisko:__ Żółw", "__Nazwisko:__ <OSOBA_1>"),
        ("Nazwisko: **Żółw**", "Nazwisko: **<OSOBA_1>**"),
        ("**Miasto:** Radom", "**Miasto:** <MIEJSCE_1>"),
        ("**KRS:** 123456", "**KRS:** <KRS_1>"),
        ("**Hasło:**\u00a0Zima2026!", "**Hasło:**\u00a0<SEKRET_1>"),
    ],
)
def test_a203_a_label_in_bold_names_its_value(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "**Hasło: Zima2026!** Potem Zima2026! dalej",
        "Hasło to **Zima2026!**, potem Zima2026! dalej",
        "Hasło to `Zima2026!`, potem Zima2026! dalej",
    ],
)
def test_a203_the_marks_are_no_part_of_the_value(text):
    """Taken with them, the password was not known again where it stood without."""
    assert "Zima2026" not in masked(text)


@pytest.mark.parametrize(
    "text",
    [
        "**Uwaga:** 12 osób",
        "**Termin:** 12.03.2024",
        "**Dział:** Kadry",
        "**Hasło** należy zmienić",
        "def f(*args, **kwargs): return 2**3",
        "2 ** 3: 4 ** 5",
        "`x`: `y`",
        "**Hasło:** `minimum 8 znaków`",
        "Serwer odrzuca połączenie: **host key mismatch**.",
    ],
)
def test_a203_marks_around_anything_else_change_nothing(text):
    assert masked(text) == text


def test_a203_a_key_and_a_value_in_backticks_are_still_read_as_quoted():
    assert masked("{`password`: `Zima2026!`}") == "{`password`: `<SEKRET_1>`}"


def test_a203_a_sentence_in_bold_is_read_by_the_model_as_written():
    text = "Serwer odrzuca: **host key mismatch**. Data urodzenia: **12 maja 1985**"
    view = detection_view(text)
    assert view is not None
    assert view.text == text.replace("**12 maja 1985**", "  12 maja 1985  ")


def test_a203_every_character_keeps_its_place():
    text = "**Hasło:** `Zima2026!`"
    view = detection_view(text)
    assert view is not None
    assert len(view.text) == len(text)
    assert list(view.starts) == list(range(len(text)))
    assert list(view.ends) == list(range(1, len(text) + 1))


@pytest.mark.parametrize("piece", ["**a", "**a:**", "*", "_", "`", ": `a", "**a b: ", "to *"])
def test_a203_marks_are_read_in_linear_time(piece):
    started = time.perf_counter()
    detection_view((piece * 100_000)[:100_000])
    assert time.perf_counter() - started < 2


# --- A204: Marek, a brand in lowercase, with a surname nothing else tells ---


@pytest.mark.parametrize(
    "text", ["Klient: Marek Żółw", "Marek Kozioł podpisał umowę.", "Dzwonił Mikołaj Żółw."]
)
def test_a204_marek_with_a_capital_takes_the_name_after_him(text):
    assert not any(name in masked(text) for name in ("Marek", "Mikołaj", "Żółw", "Kozioł"))


@pytest.mark.parametrize(
    "text", ["nowych marek Kozioł", "MAREK ODZIEŻOWYCH", "Lista marek: Toyota", "Marek nie ma"]
)
def test_a204_brands_stay(text):
    assert masked(text) == text


# --- A205: birth dates written otherwise ---


@pytest.mark.parametrize(
    "text",
    [
        "urodzeni w dniach 12 i 14 maja 1985 r.",
        "urodzeni w dniach 12.03.1985 i 14.05.1985",
        "Dzieci urodzone 12. i 14. maja 1985",
        "urodzony 12. maja 1985",
        "urodzeni: Anna \u2013 12.03.1985, Jan \u2013 14.05.1985",
        "urodzeni 12.03.1985 a także 14.05.1985",
        "urodzeni 12.03.1985 / 14.05.1985",
        "urodzeni 12.03.1985 & 14.05.1985",
        "urodzeni 12.03.1985\ni 14.05.1985",
        "Data urodzenia:\na) 12.03.1985\nb) 14.05.1985",
        "12.03.1985 r. \u2013 urodził się Jan",
        "12.03.1985 r. na świat przyszła Anna",
    ],
)
def test_a205_a_birth_date_written_otherwise_is_masked(text):
    assert "1985" not in masked(text)


@pytest.mark.parametrize(
    "text",
    [
        "ur. 12.03.1985 / 14.05.2024",
        "ur. 12.03.1985\ni 14.05.2024 zatrudniony",
        "urodzeni 12.03.1985 / 14.05.2024 podpisali umowę",
        "Data umowy:\na) 12.03.2024\nb) 14.05.2024",
        "Punkt 12. i 14. maja 2024 bez zmian",
        "14.05.2024 na świat przyszło 15 dzieci",
        "Umowa z 14.05.2024 r. \u2013 urodził się pomysł",
    ],
)
def test_a205_another_date_stays(text):
    assert "2024" in masked(text)


# --- A206: other ways of an INSERT, and a tag with attributes written with entities ---


@pytest.mark.parametrize(
    "text",
    [
        "INSERT INTO k (id, nazwisko) VALUE (1, 'Żółw')",
        "INSERT k (id, nazwisko) VALUES (1, 'Żółw')",
        "INSERT INTO k (id, nazwisko) VALUES\n-- wiersz 1\n(1, 'Żółw')",
        "INSERT INTO k (id, nazwisko) VALUES (1, 'Lis'),\n-- drugi\n(2, 'Żółw')",
        "INSERT INTO k (id, nazwisko) VALUES (1, /* rodowe */ 'Żółw')",
        "WHERE lower(k.nazwisko) = lower('Żółw')",
        '&lt;pole nazwa="nazwisko"&gt;Żółw&lt;/pole&gt;',
        '&lt;pole nazwa="nazwisko" wartosc="Żółw"/&gt;',
    ],
)
def test_a206_a_column_or_a_tag_names_its_value(text):
    assert "Żółw" not in masked(text)


@pytest.mark.parametrize(
    "text",
    [
        "INSERT INTO towary (nazwa) VALUE ('Krzesło')",
        "SELECT value FROM k WHERE typ = lower('Nowy')",
        '&lt;pole nazwa="dzial"&gt;Kadry&lt;/pole&gt;',
        "a &lt;b i c&gt; d",
    ],
)
def test_a206_a_value_of_nobody_s_stays(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    "piece", ["/* ", "--\n", "/**/", "INSERT k (a) VALUE (", "&lt;a b", "= lower("]
)
def test_a206_queries_and_tags_are_read_in_linear_time(piece):
    masked("warm up")
    started = time.perf_counter()
    masked("INSERT INTO k (nazwisko) VALUES " + piece * (20_000 // len(piece)))
    assert time.perf_counter() - started < 5


# --- A207: more sentences that give a password ---


@pytest.mark.parametrize(
    "before",
    [
        "Hasło tymczasowe do konta \u2013 ",
        "Hasło tymczasowe do konta brzmi:\n",
        "Hasło do konta o numerze 12 to ",
        "Hasło do konta zresetowaliśmy na ",
        "Hasło do konta zmieniłam na ",
    ],
)
def test_a207_a_password_a_sentence_gives_is_masked(before):
    assert masked(f"{before}Zima2026!") == f"{before}<SEKRET_1>"


def test_a207_a_pin_a_sentence_gives_is_masked():
    assert masked("PIN tymczasowy do karty brzmi: 4321").endswith(": <SEKRET_1>")


@pytest.mark.parametrize(
    "text",
    [
        "Hasło dostępu \u2013 patrz punkt 12",
        "Hasło wygasa za 14 dni: 2026-05-31",
        "Hasło zmieniliśmy na stronie głównej",
        "Hasło użytkownika:\n1. zawiera cyfrę",
        "PIN jest wymagany",
        "PIN jednorazowy wyślemy SMS-em",
    ],
)
def test_a207_a_sentence_about_a_password_stays(text):
    assert masked(text) == text


# --- A208: a town in a list of fields, and "miejsce ur." ---


@pytest.mark.parametrize(
    "text",
    [
        "- Ulica Lipowa 5\n- Miasto Radom",
        "1. Miasto Radom\n2. Kod pocztowy 26-600",
        "Miejsce ur.: Radom",
        "Miejsce ur. Radom",
    ],
)
def test_a208_a_town_of_a_form_is_masked(text):
    assert "Radom" not in masked(text)


@pytest.mark.parametrize(
    "text",
    ["Partnerzy:\n- Gmina Karlino\n- Miasto Radom\n- Powiat Lipski", "- Miasto Kobiet"],
)
def test_a208_an_office_or_a_title_in_a_list_stays(text):
    assert masked(text) == text


# --- A209, A210: bent tokens, and a phone with dots in the last check ---

HELD = {"<OSOBA_1>": "Jan Wichrowski", "<TELEFON_1>": "+48 601 234 567"}


@pytest.mark.parametrize(
    "token", ["<OSOBA:1>", "<OSOBA _1>", "<OSOBA nr: 1>", "<OSOBA \u21161>", "<OSOBA=1>"]
)
def test_a209_a_token_with_another_sign_before_its_number_is_reported(token):
    assert ANONYMIZER.sweep(f"Pan {token} prosi.", HELD).unknown_tokens == [token]


@pytest.mark.parametrize("held", ["+48 601 234 567", "601 234 567", "601234567"])
def test_a210_the_check_finds_a_known_phone_with_dots(held):
    mapping = {"<TELEFON_1>": held}
    assert leaked_tokens("Notatka: 601.234.567 dzwoni.", mapping) == ["<TELEFON_1>"]
    assert leaked_tokens("Notatka: 601.234.568 dzwoni.", mapping) == []
    text = "wersja 601.234.567"
    again = ANONYMIZER.anonymize_sync(text, mapping)
    assert leaked_tokens(again.anonymized, again.mapping) == []


# --- A211: the operator's key as JSON in JSON and as a page of HTML write it ---

KEY = "sk-op/erator+atrapa=0123456789"


@pytest.mark.parametrize(
    "written",
    [
        KEY.replace("/", "\\/"),
        KEY.replace("/", "\\\\\\/"),
        KEY.replace("/", "&#47;").replace("+", "&#43;").replace("=", "&#x3D;"),
        KEY.replace("/", "&#x2f;"),
    ],
)
def test_a211_the_key_is_found_however_it_is_written(written):
    from polanon.gateway.app import Gateway, GatewayConfig

    transport = httpx.MockTransport(lambda _: httpx.Response(500))
    config = GatewayConfig(upstream="https://dostawca.example/v1", upstream_key=KEY)
    gateway = Gateway(ANONYMIZER, config, transport=transport)
    body = json.dumps({"detail": f"zły {written}!"}, ensure_ascii=False).encode()
    assert json.loads(gateway._without_key(body)) == {"detail": "zły ***!"}


# --- A212: JSON in the text blocks a tool returns ---


@pytest.mark.parametrize("before", ["", "\ufeff"])
@pytest.mark.parametrize("role", ["tool", "tool_result"])
def test_a212_json_in_a_text_block_of_a_tool_stays_json(role, before):
    """As a text, the token of a number went in without its quotes."""
    blocks = [{"type": "text", "text": before + '{"nip": 5260000005, "kto": "Jan Kowalski"}'}]
    if role == "tool":
        message = {"role": "tool", "content": blocks}
    else:
        result = {"type": "tool_result", "tool_use_id": "1", "content": blocks}
        message = {"role": "user", "content": [result]}
    content = MaskedTurn(ANONYMIZER).mask_messages([message])[0]["content"]
    held = content if role == "tool" else content[0]["content"]
    assert json.loads(held[0]["text"]) == {"nip": "<NIP_1>", "kto": "<OSOBA_1>"}


def test_a212_a_text_the_user_wrote_is_read_as_text():
    message = {"role": "user", "content": [{"type": "text", "text": '{"nip": 5260000005}'}]}
    out = MaskedTurn(ANONYMIZER).mask_messages([message])[0]["content"]
    assert out[0]["text"] == '{"nip": <NIP_1>}'


@pytest.mark.parametrize("kind", ["function_call_output", "custom_tool_call_output"])
def test_a212_json_in_the_parts_of_an_output_of_the_responses_api_stays_json(kind):
    from polanon.gateway.payloads import _item

    part = {"type": "input_text", "text": '{"nip": 5260000005}'}
    item = {"type": kind, "call_id": "c", "output": [part]}
    out = _item(MaskedTurn(ANONYMIZER), item, "refuse")
    assert json.loads(out["output"][0]["text"]) == {"nip": "<NIP_1>"}
