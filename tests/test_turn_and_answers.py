"""What a turn sends, what its last check sees and what comes back: R19 of the audit.

Every group is one finding of docs/audyt/ZNALEZISKA.md. All data is made up; the PESEL belongs to
nobody, being born in 2199, and nothing here reaches the network.
"""

import asyncio
import codecs
import datetime
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from polanon import (
    Anonymizer,
    InMemoryMappingStore,
    MaskingUnavailableError,
    Pseudonyms,
    StreamRestorer,
    _matching,
    default_guards,
    leaked_tokens,
    mask_known_values,
    output_sweep,
)

RULES = Anonymizer(default_guards(with_ner=False))
PESEL = "99451501235"
COMPANY = 'Zakład "Wichura" Sp. z o.o.'
MAPPING = {
    "<OSOBA_1>": "Jan Wichrowski",
    "<OSOBA_2>": "Anna Nowak",
    "<PESEL_1>": PESEL,
    "<FIRMA_1>": COMPANY,
    "<TELEFON_1>": "+48 601 234 567",
    "<IBAN_1>": "PL61109010140000071219812874",
    "<DATA_URODZENIA_1>": "12.03.1985",
}


def turn(mapping=MAPPING, **options):
    return RULES.turn(mapping=mapping, **options)


# ---------- A29: a surname's form masked in one place is masked in every other ----------

FORMS = [
    ("Paweł Wróbel", "Wróbla", "Temat: Oferta Wróbla"),
    ("Paweł Wróbel", "Wróbla", "Załącznik nr 2 - Oświadczenie Wróbla"),
    ("Adam Kozieł", "Kozła", "Temat: Oferta Kozła"),
    ("Anna Duda", "Dudzie", "Temat: Oferta Dudzie"),
]


@pytest.mark.parametrize(("person", "form", "later"), FORMS)
def test_a29_a_form_masked_once_is_masked_in_the_whole_text(person, form, later):
    text = f"Umowę zawiera {person}. Proszę przekazać {form} aneks.\n{later}"
    result = RULES.anonymize_sync(text)
    assert form not in result.anonymized
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    assert form not in turn({}).mask(text)
    masked = RULES.mask_chunks(text.split("\n"))
    assert form not in " ".join(masked.texts)


def test_a29_a_form_beside_a_masked_name_is_masked():
    assert turn({}).mask("Pawłowi Wróblowi Wróbla").count("OSOBA") == 2


def test_a29_a_surname_s_form_in_lowercase_or_in_a_place_s_name_still_stays():
    text = "Umowę zawiera Adam Sowa. Widziałem sowę w Sowich Górach."
    assert turn({}).mask(text) == "Umowę zawiera <OSOBA_1>. Widziałem sowę w Sowich Górach."


# ---------- A62: the last check sees what the masking hides ----------


@pytest.mark.parametrize("surname", ["Wichrowski", "Kowalski", "Zieliński", "Wróbel"])
def test_a62_a_known_person_s_surname_alone_is_found_by_the_last_check(surname):
    known = {"<OSOBA_1>": f"Jan {surname}"}
    text = f"Dzwonił pan {surname}."
    masked = turn(known).mask(text)
    assert mask_known_values(text, known) == masked == "Dzwonił pan <OSOBA_1:nazwisko>."
    assert leaked_tokens({"messages": [{"content": text}]}, known) == ["<OSOBA_1>"]
    assert leaked_tokens(masked, known) == []


def test_a62_the_check_knows_the_cases_the_logins_and_the_handles_of_known_values():
    known = {"<OSOBA_1>": "Paweł Wróblewski", "<LINK_1>": "github.com/pwrobl77"}
    text = "Aneks dla Wróblewskiego, konto pwroblewski, profil pwrobl77."
    assert mask_known_values(text, known) == (
        "Aneks dla <OSOBA_1:nazwisko:dopełniacz>, konto <OSOBA_1>, profil <LINK_1>."
    )
    assert leaked_tokens(text, known) == ["<LINK_1>", "<OSOBA_1>"]
    assert mask_known_values("Aneks dla Wróbla.", {"<OSOBA_1>": "Paweł Wróbel"}) == (
        "Aneks dla <OSOBA_1:nazwisko:dopełniacz>."
    )


def test_a62_a_stable_token_takes_no_case_in_text_masked_again():
    known = {"<OSOBA_123456789012>": "Jan Wichrowski"}
    assert mask_known_values("Pan Wichrowski.", known) == "Pan <OSOBA_123456789012>."


def test_a62_masked_text_raises_no_alarm():
    """A form is read beside a token as the masking read it beside the value."""
    text = "Umowa: Pawłowi Wróblowi Wróbla, Anna Duda. Zima z Adamem Zimą, Lis i Piotr Lis."
    result = RULES.anonymize_sync(text)
    assert leaked_tokens(result.anonymized, result.mapping) == []


# ---------- A65: the results of the tools of one request are masked together ----------


def test_a65_a_name_the_second_result_tells_is_masked_in_the_first():
    results = [{"notatka": "Wichrowski prosi o fakturę"}, {"klient": "Jan Wichrowski"}]
    blocks = [
        {"type": "tool_result", "tool_use_id": f"t{n}", "content": json.dumps(one)}
        for n, one in enumerate(results)
    ]
    masking = turn({})
    masked = masking.mask_messages([{"role": "user", "content": blocks}])
    assert "Wichrowski" not in json.dumps(masked)
    assert "Wichrowski" not in json.dumps(turn({}).mask_data(results))


@pytest.mark.parametrize("name", ["README.md", "README.pl.md"])
def test_a65_the_loop_of_the_readmes_masks_the_results_together(name):
    """Runs the example's own lines for the results, with two tools called at once."""
    readme = (Path(__file__).parent.parent / name).read_text(encoding="utf-8")
    code = re.search(r"\n( +)results = \[\]\n.*?(?=\n    except Masking)", readme, re.DOTALL)

    class Call:
        type, input = "tool_use", {}

        def __init__(self, name):
            self.name = self.id = name

    class Response:
        content = (Call("notatka"), Call("klient"))

    values = {"notatka": "Wichrowski prosi o fakturę", "klient": "Jan Wichrowski"}
    scope = {
        "json": json,
        "turn": turn({}),
        "response": Response,
        "run_tool": lambda tool, _: {tool: values[tool]},
        "exchange": [],
        "messages": [],
    }
    lines = [line.removeprefix(code[1]) for line in code[0].strip("\n").split("\n")]
    exec("\n".join(lines), scope)  # noqa: S102 - the README's own code
    sent = json.dumps(scope["exchange"] + scope["messages"])
    assert "OSOBA_1" in sent
    assert "Wichrowski" not in sent


# ---------- A35: a tool's JSON that is odd, and stays sendable ----------


def tool_result(content, masking=None):
    masked = (masking or turn({})).mask_messages([{"role": "tool", "content": content}])
    return masked[0]["content"]


def test_a35_half_an_emoji_in_a_tool_s_json_can_be_sent():
    masked = tool_result(r'{"t": "Jan Kowalski \ud83d"}')
    assert masked.encode() == rb'{"t": "<OSOBA_1> \ud83d"}'


@pytest.mark.parametrize("number", ["1e999", "0.10000000000000000555", "1.50", "-1E-7", "12"])
def test_a35_a_number_of_a_tool_s_json_is_written_as_it_was(number):
    assert (
        tool_result(f'{{"n": {number}, "k": [{number}]}}') == f'{{"n": {number}, "k": [{number}]}}'
    )


@pytest.mark.parametrize("depth", [990, 3000, 100_000])
def test_a35_json_nested_too_deeply_is_refused(depth):
    deep = "[" * depth + f'"{PESEL}"' + "]" * depth
    with pytest.raises(MaskingUnavailableError):
        tool_result(deep)
    with pytest.raises(MaskingUnavailableError):
        leaked_tokens({"content": deep}, MAPPING)
    value = PESEL
    for _ in range(3000):
        value = [value]
    with pytest.raises(MaskingUnavailableError):
        turn({}).mask_data(value)


def test_a35_the_detectors_get_no_half_of_a_character():
    class Strict(type(RULES.guards[0])):
        def detect(self, text, enabled):
            text.encode()
            return super().detect(text, enabled)

    strict = Anonymizer([Strict()])
    result = strict.anonymize_sync(f"ok \ud83d PESEL {PESEL}")
    assert result.anonymized == "ok \ud83d PESEL <PESEL_1>"


# ---------- A66: a value with a quotation mark restored into JSON ----------


def test_a66_a_text_that_is_json_stays_json_when_restored():
    written = '{ "firma": "<FIRMA_1>",\n  "kto": ["<OSOBA_1:nazwisko:celownik>", 1.50] }'
    restored = turn().restore(written)
    assert json.loads(restored) == {"firma": COMPANY, "kto": ["Wichrowskiemu", 1.5]}
    assert restored.startswith('{ "firma": ')
    assert "1.50] }" in restored


def test_a66_an_argument_that_is_json_itself_stays_json_at_any_depth():
    inner = json.dumps({"a": json.dumps({"firma": "<FIRMA_1>"})})
    [body] = turn().restore_data({"body": inner}).values()
    assert json.loads(json.loads(body)["a"]) == {"firma": COMPANY}


RECORD = {"klient": "Łukasz Wiśniewski", "firma": COMPANY}


@pytest.mark.parametrize("ascii_only", [True, False])
@pytest.mark.parametrize("role", ["user", "tool"])
def test_a_value_masked_out_of_json_is_not_escaped_twice_in_a_json_answer(ascii_only, role):
    """Masked out of a text, a value is held as the JSON wrote it: ``\\u0141ukasz``, ``\\"``.

    Escaped once more on its way into an answer that is JSON, it came back with the backslashes
    in it. 0.5.2 put it back as it was held, which was right here and broke the JSON for a value
    from a tool's result.
    """
    masked = RULES.turn()
    message = {"role": role, "content": json.dumps(RECORD, ensure_ascii=ascii_only)}
    if role == "tool":
        message["tool_call_id"] = "call_1"
    [sent] = masked.mask_messages([message])
    assert json.loads(sent["content"]) == {"klient": "<OSOBA_1>", "firma": "<FIRMA_1>"}
    answer = '{"osoba": "<OSOBA_1>", "firma": "<FIRMA_1>"}'
    expected = {"osoba": RECORD["klient"], "firma": COMPANY}
    assert json.loads(masked.restore(answer)) == expected
    assert json.loads(masked.restore(f"Proszę:\n```json\n{answer}\n```\n").split("```")[1][4:]) == (
        expected
    )
    [arguments] = masked.restore_data({"arguments": answer}).values()
    assert json.loads(arguments) == expected
    assert json.loads(masked.restore(sent["content"])) == RECORD


@pytest.mark.parametrize(
    ("held", "read"),
    [
        ("Jan Kowalski", "Jan Kowalski"),
        (r"\u0141ukasz Wi\u015bniewski", "Łukasz Wiśniewski"),
        (r"Zak\u0142ad \"Wichura\"", 'Zakład "Wichura"'),
        (r"Tajne\/Haslo", "Tajne/Haslo"),
        (r"C:\Users\jan", r"C:\Users\jan"),
        ('Zakład "Wichura"', 'Zakład "Wichura"'),
        ("dwie\nlinie \\", "dwie\nlinie \\"),
    ],
)
def test_a_value_is_read_as_json_only_when_it_is_the_content_of_a_json_string(held, read):
    from polanon._json import as_read

    assert as_read(held) == read


def test_a66_other_text_is_restored_as_before():
    assert turn().restore("[<FIRMA_1>] {<OSOBA_1>}") == f"[{COMPANY}] {{Jan Wichrowski}}"
    assert turn().restore("[" * 100_000 + "<OSOBA_1>").endswith("Jan Wichrowski")


def test_a66_a_turn_s_stream_of_json_escapes_the_values():
    written = '{"firma": "<FIRMA_1>"}'
    for size in range(1, len(written) + 1):
        restorer = turn().stream_restorer(escape=lambda value: json.dumps(value)[1:-1])
        pieces = [written[at : at + size] for at in range(0, len(written), size)]
        answer = "".join(map(restorer.feed, pieces)) + restorer.flush()
        assert json.loads(answer) == {"firma": COMPANY}
    plain = Anonymizer.stream_restorer(MAPPING, escape=str.upper)
    assert plain.feed("<OSOBA_1>") == "JAN WICHROWSKI"


# ---------- A64: the conversation's own data is no news to the sweep ----------

KNOWN_OTHERWISE = [
    "Panie Janie,", "Pani Anno,", "Pan Jan prosi", "J. Wichrowski", "Wichrowski Jan",
    "tel. 601 234 567", "tel. 601-234-567", "tel. 0048 601 234 567",
    "konto 61 1090 1014 0000 0712 1981 2874", "data urodzenia: 12 marca 1985",
    "data urodzenia: 1985-03-12", "ur. 12 III 1985", "date of birth: March 12, 1985",
]  # fmt: skip
NEWS = [
    ("Panie Marku,", "Marku"),
    ("Jan Nowak", "Jan Nowak"),
    ("K. Wichrowski", "K. Wichrowski"),
    ("Jan Wichrowski-Zaręba", "Jan Wichrowski-Zaręba"),
    ("tel. 601 234 568", "601 234 568"),
    ("tel. +49 601 234 567", "+49 601 234 567"),
    ("data urodzenia: 13 marca 1985", "13 marca 1985"),
    ("data urodzenia: 03.12.1985", "03.12.1985"),
    ("data urodzenia: 12.03.1986", "12.03.1986"),
]


@pytest.mark.parametrize("answer", KNOWN_OTHERWISE)
def test_a64_a_known_value_written_otherwise_is_not_reported(answer):
    assert turn().sweep(answer).is_clean


@pytest.mark.parametrize(("answer", "new"), NEWS)
def test_a64_a_value_the_conversation_does_not_hold_is_still_reported(answer, new):
    spans = turn().sweep(answer).new_spans
    assert new in " ".join(answer[span.start : span.end] for span in spans)


# ---------- A60, A70: a token nothing restores is reported, without a value ----------

BENT = [
    "<osoba_1>", "<Osoba_1>", "<OSOBA 1>", "<OSOBA-1>", "<OSOBA_1 >", "< OSOBA_1>", r"<OSOBA\_1>",
    "&lt;OSOBA_1&gt;", "%3COSOBA_1%3E", "OSOBA_1", "[OSOBA_1]", "</OSOBA_1>", "<OSOBA_1/>",
    "<DATA URODZENIA 1>", r"DATA\_URODZENIA\_1",
]  # fmt: skip


@pytest.mark.parametrize("written", BENT)
def test_a60_a_token_the_model_bent_is_reported_and_not_restored(written):
    answer = f"Pan {written} prosi."
    assert turn().restore(answer) == answer
    assert turn().unknown_tokens(answer) == [written]
    assert turn().sweep(answer).unknown_tokens == [written]


@pytest.mark.parametrize(
    "written",
    ["<OSO\u200bBA_1>", r"\u003cOSOBA_1\u003e", "<OSOBA_1: celownik>", "<OSOBA_1", "<OSOBA_1 x>"],
)
def test_a60_a_token_broken_or_escaped_is_reported_without_the_words_beside_it(written):
    [reported] = turn().unknown_tokens(f"Pan {written}")
    assert reported in ("<OSOBA_1>", "<OSOBA_1")


def test_a60_ordinary_text_and_what_the_turn_wrote_itself_are_no_tokens():
    text = "Osoba 1 i osoba_1, <h1>, <b>NIP 1</b>, <tabela_1>, [1], x_OSOBA_1, OSOBA_7 <OSOBA_1>"
    assert turn().unknown_tokens(text) == []
    plain = turn(plain_input=True)
    assert plain.unknown_tokens("[OSOBA_1]") == []
    assert plain.sweep("[OSOBA_1]").is_clean
    assert turn({"<OSOBA_1>": "<OSOBA_1>"}).unknown_tokens("OSOBA_1") == []


def test_a60_a_long_run_is_read_in_linear_time():
    start = time.perf_counter()
    for run in ("<A ", "A_", "<A-", "OSOBA_", "&lt;a ", "\\_"):
        turn().unknown_tokens(run * 30_000)
    assert time.perf_counter() - start < 6


def test_a70_an_identifier_in_a_made_up_token_stays_out_of_the_report():
    answer = f"Numer <PESEL_{PESEL}> i <OSOBA_7>"
    assert turn().unknown_tokens(answer) == ["<OSOBA_7>", "<PESEL_…>"]
    assert PESEL not in repr(turn().sweep(answer))
    stable = turn({"<OSOBA_123456789012>": "Jan Wichrowski"})
    assert stable.unknown_tokens("<OSOBA_210987654321>") == ["<OSOBA_210987654321>"]


def test_a04_what_the_sweep_worked_out_is_forgotten_with_the_call_s_values():
    turn().sweep("Panie Janie")
    assert output_sweep._forms.cache_info().currsize > 0
    _matching.forget()
    assert output_sweep._forms.cache_info().currsize == 0


# ---------- A33: threads share a turn ----------


def test_a33_threads_that_share_a_turn_give_two_people_two_tokens():
    names = ["Adam", "Piotr", "Marek", "Tomasz", "Jakub", "Paweł"]
    people = [f"{first} {s}alski" for first in names for s in ("Now", "Gór", "Bog", "Kub")]
    for _ in range(3):
        shared = turn({})
        with ThreadPoolExecutor(8) as pool:
            masked = list(pool.map(shared.mask, people))
        assert [shared.restore(text) for text in masked] == people


# ---------- A39: a long word of many hyphens ----------


@pytest.mark.parametrize("run", ["Aa-", "Aa'"])
def test_a39_a_word_of_many_parts_is_read_in_linear_time(run):
    def seconds(length):
        text = (run * length)[:length]
        return min(_timed(lambda: RULES.anonymize_sync(text)) for _ in range(2))

    assert seconds(16_000) < 0.05 + 3 * seconds(8_000)


def _timed(call):
    start = time.perf_counter()
    call()
    return time.perf_counter() - start


def test_a39_a_street_of_several_parts_is_still_an_address():
    text = "Konstancin-Jeziorna-Długa 5, 00-238 Warszawa"
    assert "Długa" not in turn({}).mask(text)


# ---------- A68: messages left with nothing, and a default's own objects ----------

IMAGE = {"type": "image", "source": {"type": "base64", "data": ""}}


def test_a68_a_message_whose_every_block_is_left_out_is_left_out():
    call = {"id": "c1", "type": "function", "function": {"name": "f", "arguments": "{}"}}
    messages = [
        {"role": "user", "content": [IMAGE]},
        {"role": "assistant", "content": [IMAGE], "tool_calls": [call]},
        {"role": "tool", "tool_call_id": "c1", "content": [IMAGE]},
        {"role": "user", "content": []},
        {"role": "user", "content": "Co dalej?"},
    ]
    masked = turn({}, unknown_blocks="drop").mask_messages(messages)
    assert [message["content"] for message in masked] == [None, "", [], "Co dalej?"]
    assert masked[0]["tool_calls"] == [call]


def test_a68_what_default_returns_goes_through_it_again():
    born = datetime.date(1985, 3, 12)

    def default(value):
        return {"data_urodzenia": born} if isinstance(value, Path) else str(value)

    masked = turn({}).mask_data({"a": Path("x")}, default=default)
    assert masked == {"a": {"data_urodzenia": "<DATA_URODZENIA_1>"}}
    with pytest.raises(TypeError, match="returned the date"):
        turn({}).mask_data(born, default=lambda value: value)


# ---------- A67, A69, A34: every split of a stream restores as the whole ----------

ANSWERS = [
    "Pan <OSOBA_1:dopełniaczliczbypojedynczej>, PESEL <PESEL_1>.",
    "x <OSOBA_1:nazwisko:genitivusdługi> \U0001f600<FIRMA_1>ł",
    f"<OSOBA_1:{'a' * 63}>|<OSOBA_1:{'a' * 64}>|<OSOBA_1:nazwisko:{'a' * 60}>",
    "<<OSOBA_1>><OSOBA_1><osoba_1> a < b <OSOBA_1 <PESEL_1>",
]


@pytest.mark.parametrize("answer", ANSWERS)
def test_a69_every_split_restores_as_the_whole_text(answer):
    whole = Anonymizer.restore(answer, MAPPING)
    splits = [[answer[:at], answer[at:]] for at in range(len(answer) + 1)]
    splits += [
        [answer[at : at + size] for at in range(0, len(answer), size)] for size in (1, 2, 3, 7)
    ]
    decoder = codecs.getincrementaldecoder("utf-8")()
    splits.append([decoder.decode(bytes([byte])) for byte in answer.encode()])
    for pieces in splits:
        restorer = StreamRestorer(MAPPING)
        assert "".join(map(restorer.feed, pieces)) + restorer.flush() == whole, pieces


def test_a69_a_long_word_after_the_colon_is_restored_in_both():
    assert Anonymizer.restore(ANSWERS[0], MAPPING).startswith("Pan Jan Wichrowski,")


def test_a67_an_answer_carried_on_by_another_call_keeps_its_restorer():
    restorer = turn().stream_restorer()
    assert restorer.feed("Pan <OSO") + restorer.feed("BA_1>.") + restorer.flush() == (
        "Pan Jan Wichrowski."
    )


def test_a34_a_restorer_taken_early_holds_back_the_longer_tokens_of_later():
    mapping: dict[str, str] = {}
    restorer = StreamRestorer(mapping)
    token = "<NUMER_UMOWY_KREDYTOWEJ_HIPOTECZNEJ_1>"
    mapping[token] = "ZX-77"
    assert "".join(map(restorer.feed, f"umowa {token}.")) + restorer.flush() == "umowa ZX-77."


# ---------- A154: passages shorter than forty characters ----------


@pytest.mark.parametrize("length", range(16, 40, 3))
def test_a154_no_piece_of_a_number_cut_between_short_passages_is_left(length):
    text = f"Klient podał numer PESEL {PESEL} i prosi o kontakt telefoniczny jeszcze dziś. " * 2
    stable = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(bytes(range(32))))
    chunks = [text[at : at + length] for at in range(0, len(text), length)]
    masked = stable.index_chunks(chunks, InMemoryMappingStore())
    left = re.sub(r"<[^>]*>", " ", " ".join(masked.texts))
    assert re.findall(r"\d{4,}", left) == []


def test_calls_of_one_conversation_go_one_after_another():
    """What the docstring of :class:`Anonymizer` asks for, A33: each with the mapping before it."""

    async def talk():
        mapping: dict[str, str] = {}
        for text in ("Dzwoniła Anna Nowak.", "Pisał Piotr Zieliński."):
            mapping = (await RULES.anonymize(text, mapping)).mapping
        return mapping

    assert list(asyncio.run(talk()).values()) == ["Anna Nowak", "Piotr Zieliński"]


# ---------- A35, A68, A160: the same through the gateway ----------


async def through_the_gateway(content, path="/v1/chat/completions", **config):
    """Send one request through the gateway; return its answer and what the provider got."""
    httpx = pytest.importorskip("httpx")
    from polanon.gateway.app import Gateway, GatewayConfig

    got = []

    def provider(request):
        got.append(request)
        message = {"role": "assistant", "content": "ok \ud83d"}
        body = json.dumps({"choices": [{"index": 0, "message": message}]})
        return httpx.Response(200, content=body, headers={"content-type": "application/json"})

    gateway = Gateway(
        RULES,
        GatewayConfig(upstream="https://provider.test/v1", **config),
        transport=httpx.MockTransport(provider),
    )
    transport = httpx.ASGITransport(app=gateway)
    async with httpx.AsyncClient(transport=transport, base_url="http://gw") as client:
        headers = {"content-type": "application/json"}
        return await client.post(path, content=content, headers=headers), got


def asked(*messages, **fields):
    return json.dumps({"model": "m", "max_tokens": 9, "messages": list(messages), **fields})


async def test_a35_the_gateway_sends_and_returns_half_an_emoji_as_its_escape():
    response, [sent] = await through_the_gateway(
        asked({"role": "user", "content": "Jan Kowalski ok \ud83d"})
    )
    assert response.status_code == 200
    assert sent.headers["content-type"] == "application/json"
    assert json.loads(sent.content)["messages"][-1]["content"] == "<OSOBA_1> ok \ud83d"
    assert response.json()["choices"][0]["message"]["content"] == "ok \ud83d"


@pytest.mark.parametrize(
    "content",
    [
        '{"messages": [{"role": "user", "content": "x"}], "temperature": 1e999}',
        asked({"role": "tool", "tool_call_id": "c", "content": "[" * 5000 + "]" * 5000}),
    ],
)
async def test_a35_the_gateway_refuses_what_it_cannot_write_or_read(content):
    response, sent = await through_the_gateway(content)
    assert response.status_code in (400, 503)
    assert response.json()["error"]["code"] in ("invalid_json", "masking_failed")
    assert sent == []


@pytest.mark.parametrize("path", ["/v1/chat/completions", "/v1/messages"])
async def test_a68_the_gateway_leaves_out_a_message_with_nothing_left(path):
    image, question = {"role": "user", "content": [IMAGE]}, {"role": "user", "content": "Co to?"}
    response, [sent] = await through_the_gateway(asked(image, question), path, unsupported="drop")
    assert response.status_code == 200
    messages = json.loads(sent.content)["messages"]
    assert [one["content"] for one in messages if one["role"] == "user"] == ["Co to?"]
    response, sent = await through_the_gateway(asked(image), path, unsupported="drop")
    assert response.status_code == 400
    assert sent == []


async def test_a160_another_field_of_a_block_is_masked_with_the_note_about_tokens_too():
    block = {"type": "text", "text": "Hej", "title": "Jan Kowalski"}
    response, [sent] = await through_the_gateway(asked({"role": "user", "content": [block]}))
    assert response.status_code == 200
    assert json.loads(sent.content)["messages"][-1]["content"][0]["title"] == "<OSOBA_1>"
