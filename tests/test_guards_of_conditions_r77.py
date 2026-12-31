"""Round R77: conditions of the last check, the turn, the key file and R88 that no test held (A287).

benchmarks/mutanty_audytu.py breaks one condition at a time; each of these tests stops one that all
the others let through. The code was right: nothing in it changed.
"""

from __future__ import annotations

import json

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards
from polanon.keyfile import password_weakness

RULES_ONLY = Anonymizer(default_guards(with_ner=False))
#: Nine digits a rule masks as a phone, and which are letters of base64 and a name in code as well.
PHONE = "601234567"


def around(block):
    return MaskedTurn(RULES_ONLY).mask_around_files(block)


# --- turn.py: a file goes as it is, and a text beside it does not ---


@pytest.mark.parametrize(
    "block",
    [
        {"type": "image", "data": PHONE},
        {"type": "base64", "media_type": "text/plain", "data": PHONE},
        {"type": "text", "file_data": PHONE},
        {"type": "tool", "id": PHONE},
        {"type": "image", "url": f"https://pliki.example/{PHONE}.png"},
        {"type": "image", "url": f"data:image/png;base64,{PHONE}"},
    ],
)
def test_a_file_and_its_address_pass_as_they_are(block):
    assert around(block) == block


@pytest.mark.parametrize(
    ("block", "field"),
    [
        ({"type": "text", "data": PHONE}, "data"),
        ({"type": "document", "media_type": "text/plain", "data": PHONE}, "data"),
        ({"type": "document", "mime_type": "text/plain", "data": PHONE}, "data"),
        ({"type": "image", "title": PHONE}, "title"),
        ({"type": "tool", "id": f"tel. {PHONE}"}, "id"),
        ({"type": "file", "url": f"data:text/plain,tel. {PHONE}"}, "url"),
        ({"type": "image", "data": f"tel. {PHONE}!"}, "data"),
    ],
)
def test_a_text_where_a_file_may_stand_is_masked(block, field):
    out = around(block)
    assert PHONE not in out[field]
    assert "<TELEFON_1>" in out[field]
    assert out["type"] == block["type"]


def test_json_in_a_text_beside_a_file_stays_json_and_a_plain_text_is_read_under_its_key():
    out = around({"type": "wynik", "output": json.dumps({"telefon": int(PHONE)})})
    assert json.loads(out["output"]) == {"telefon": "<TELEFON_1>"}
    assert around({"type": "wynik", "nazwisko": "Żółwik"})["nazwisko"] == "<OSOBA_1>"


def test_a_regon_of_nine_digits_gets_no_zeros_of_a_longer_one():
    turn = MaskedTurn(RULES_ONLY)
    assert turn.mask_data({"regon": 990000016}) == {"regon": "<REGON_1>"}
    assert turn.mapping == {"<REGON_1>": "990000016"}


def test_a_password_with_a_quotation_mark_is_masked_whole_in_a_turn():
    """The value is read in the other marks, or its rule would end at the one inside."""
    turn = MaskedTurn(RULES_ONLY)
    value = 'zimowy" sen nad rzeką'
    assert turn.mask_data({"haslo": value}) == {"haslo": "<SEKRET_1>"}
    assert turn.mapping == {"<SEKRET_1>": value}


# --- keyfile.py: the limits of a weak password and of a short file ---


def test_the_limits_of_a_weak_password_are_where_the_documentation_puts_them():
    assert "repeats a few characters" in password_weakness("xkqv" * 4)
    assert password_weakness("xkqvw" * 3) is None
    assert "a short number" in password_weakness("830629617385062")
    assert password_weakness("8306296173850629") is None


def test_a_key_file_of_the_shortest_length_is_opened_and_not_called_cut_short(tmp_path):
    pytest.importorskip("cryptography", minversion="44")
    from polanon import keyfile

    data = keyfile._sealed(b"", "zażółć gęślą jaźń".encode())
    assert len(data) == keyfile._SHORTEST
    path = tmp_path / "umowa.key"
    path.write_bytes(data)
    with pytest.raises(keyfile.CorruptKeyFileError, match="holds no mapping"):
        keyfile.load_mapping(path, "zażółć gęślą jaźń")


# --- the rules of R88 ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # From one to the other is a range; the same number twice is not.
        ("klient 88140-88160 pisał", "klient 88140-88160 pisał"),
        ("klient 88140-88140 pisał", "klient <NR_KLIENTA_1> pisał"),
        # A number under a surname's field is none of a customer.
        ('{"nazwisko": "88140-519"}', '{"nazwisko": "88140-519"}'),
        ('{"klient": "88140-519"}', '{"klient": "<NR_KLIENTA_1>"}'),
        # Five to eleven digits are a card of a patient or a reader, twelve one of a bank.
        ('{"nr_karty": "4407"}', '{"nr_karty": "4407"}'),
        ('{"nr_karty": "44071"}', '{"nr_karty": "<NR_KLIENTA_1>"}'),
        ('{"nr_karty": "77103477103"}', '{"nr_karty": "<NR_KLIENTA_1>"}'),
        ('{"nr_karty": "771034771038"}', '{"nr_karty": "<KARTA_1>"}'),
    ],
)
def test_the_limits_of_a_number_without_its_label(text, expected):
    assert RULES_ONLY.anonymize_sync(text).anonymized == expected
