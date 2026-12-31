"""R69: behaviour of the rules, the command line and the gateway no test held.

The gaps come from the coverage report and from benchmarks/mutanty_audytu.py, with the seeds
docs/audyt/69 names.
"""

import sys

import pytest

import polanon.__main__ as cli
from polanon import Anonymizer, default_guards
from polanon.allowlist import _case_forms
from polanon.guards._fields import full_names
from polanon.guards._first_look import lowered
from polanon.guards._shortened_addresses import shortened_addresses
from polanon.guards._streets_without_a_number import streets_without_a_number
from polanon.guards.company_pl import _in_columns
from polanon.guards.names_pl import a_surname_nominatives
from polanon.guards.recognizers_pl import _registered_end
from polanon.guards.secrets import _passwords_of_words
from polanon.output_sweep import _Conversation, _date

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
PESEL = "50810112354"


def _masked(text):
    return ANONYMIZER.anonymize_sync(text, {}).anonymized


# --- the rules ---


def test_no_letter_changes_the_length_of_a_text_read_in_lowercase():
    """Rules look for words in lowercase and cut the text where they stood."""
    every = "".join(map(chr, range(sys.maxunicode + 1)))
    assert len(lowered(every)) == len(every)
    assert lowered("\u0130I\u0131\u017f") == "iiis"


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Biuro: ul. Lipowa, 26-600 Radom", {"ul. Lipowa"}),
        ("Lindenstraße, 10115 Berlin", {"Lindenstraße", "10115", "Berlin"}),
        ("Rue de la Paix, 75002 Paris", {"Rue de la Paix", "75002", "Paris"}),
    ],
)
def test_a_letter_that_is_two_in_lowercase_moves_no_street(text, found):
    """ "İ" is two characters for :meth:`str.lower`, and would move the places of what follows."""
    for before in ("", "İİİ, "):
        whole = before + text
        assert {whole[a:b] for _, a, b in streets_without_a_number(whole)} == found


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"lat": 50.0413, "lng": 21.9990}', '{"lat": <GPS_1>, "lng": <GPS_2>}'),
        ('{"lng": 121.9990, "lat": 50.0413}', '{"lng": <GPS_1>, "lat": <GPS_2>}'),
        ('{"lat": 50.0413, "lat": 21.9990}', None),
        ('{"lng": 50.0413, "lng": 21.9990}', None),
        ('{"lat": 121.9990, "lng": 50.0413}', None),
        ("50°02'59\"N 21°59'59\"E", "<GPS_1>"),
        ("50°02'60\"N 21°59'56\"E", None),
        ("50°60.478'N 21°59.940'E", None),
    ],
)
def test_two_numbers_are_a_point_only_as_one_latitude_and_one_longitude(text, expected):
    assert _masked(text) == (expected or text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("działka 1/2 ha", None),
        ("działka 9/10 ha", None),
        ("działka 2/2 ha", "działka <DZIALKA_1> ha"),
        ("działka 12/3 ha", "działka <DZIALKA_1> ha"),
        ("działka 1/2/3 ha", "działka <DZIALKA_1> ha"),
    ],
)
def test_a_part_of_a_hectare_is_no_parcel_and_a_number_with_two_slashes_is(text, expected):
    assert _masked(text) == (expected or text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("N I P 526 000 12 46", "N I P <NIP_1>"),
        ("N I P 526 000 12", None),
        ("K R S 0000123456", "K R S <KRS_1>"),
        ("K R S 00001234", None),
        ("Wpis w rejestrze przedsiębiorców, numer 0000123456.", True),
        ("Pod numerem 0000123456 nic nie ma.", None),
    ],
)
def test_a_register_s_number_needs_its_length_and_the_register_named(text, expected):
    if expected is True:
        expected = text.replace("0000123456", "<KRS_1>")
    assert _masked(text) == (expected or text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Springfield IL 62704", "Springfield <KOD_POCZTOWY_1>"),
        ("IL 62704", None),
        ("the IL 62704", None),
    ],
)
def test_a_state_and_its_code_need_the_town_before_them(text, expected):
    assert _masked(text) == (expected or text)


def test_the_word_that_ends_a_street_is_no_start_of_the_town_after_it():
    masked = ANONYMIZER.anonymize_sync("12 Kingfisher Road Bristol BS1 4DJ", {})
    assert masked.anonymized == "<ADRES_1> <MIEJSCE_1> <KOD_POCZTOWY_1>"
    assert masked.mapping["<MIEJSCE_1>"] == "Bristol"


def test_the_blank_html_writes_as_an_entity_is_no_part_of_a_surname():
    masked = ANONYMIZER.anonymize_sync("<b>Nazwisko:</b> Żółwikowski&nbsp;</p>", {})
    assert masked.anonymized == "<b>Nazwisko:</b> <OSOBA_1>&nbsp;</p>"
    assert masked.mapping == {"<OSOBA_1>": "Żółwikowski"}


def test_a_word_in_small_letters_is_no_surname_in_another_case():
    assert "Duda" in a_surname_nominatives("Dudzie")
    assert a_surname_nominatives("dudzie") == []


@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("12.03.1985", (12, 3, "1985")),
        ("1985-03-12", (12, 3, "1985")),
        ("12 marca 1985", (12, 3, "1985")),
        ("12 dni 1985", None),
        ("1985", None),
        ("10.12.03.1985", None),
    ],
)
def test_a_date_in_an_answer_is_a_day_a_month_and_a_year(written, read):
    assert _date(written) == read


# --- the command line ---


@pytest.fixture
def contract(tmp_path):
    path = tmp_path / "umowa.txt"
    path.write_text(f"PESEL {PESEL}", encoding="utf-8")
    return path


def test_no_copy_is_written_when_the_model_asked_for_is_missing(contract, monkeypatch, capsys):
    monkeypatch.setattr("importlib.util.find_spec", lambda name: None)
    copy = contract.with_name("kopia.txt")
    assert cli.main(["--ner", "--file", str(contract), "--out", str(copy)]) == cli.MISSING_MODEL
    assert not copy.exists()
    assert PESEL not in capsys.readouterr().err


def test_a_password_that_cannot_be_asked_for_stops_before_a_copy(contract, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_key_password_for", lambda args: (2, ""))
    copy = contract.with_name("kopia.txt")
    key = str(contract.with_name("umowa.key"))
    assert cli.main(["--file", str(contract), "--out", str(copy), "--save-key", key]) == 2
    assert not copy.exists()


def test_a_mapping_that_cannot_be_written_fails_the_masking_of_a_file(contract, capsys):
    copy = contract.with_name("kopia.txt")
    nowhere = str(contract.parent / "brak" / "mapa.json")
    assert cli.main(["--file", str(contract), "--out", str(copy), "--mapping", nowhere]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "mapa.json" in captured.err
    assert PESEL not in captured.err


# --- conditions a mutant broke with no test the wiser ---


def _found(finder, text):
    return [text[span[-2] : span[-1]] for span in finder(text)]


def test_only_a_field_for_somebody_gives_a_full_name():
    """A field for a surname has a rule of its own, and a town is no name of a person."""
    assert _found(full_names, '{"osoba": "Bożydar Żółwik"}') == ["Bożydar Żółwik"]
    assert _found(full_names, '{"nazwisko": "Bożydar Żółwik"}') == []
    assert _found(full_names, '{"miasto": "Nowa Sól"}') == []


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Twoje hasło: „Razem dla rzeki”", ["Razem dla rzeki"]),
        ("Hasło do konta: „Razem dla rzeki”", ["Razem dla rzeki"]),
        ("Hasło: „Razem dla rzeki”", []),
        ("Hasło naszej kampanii brzmi: „Razem dla rzeki”", []),
    ],
)
def test_words_in_quotes_are_a_password_when_it_is_somebody_s_or_opens_something(text, found):
    assert _found(_passwords_of_words, text) == found


def test_a_number_in_an_answer_is_known_under_another_type_and_a_name_is_not_a_number():
    known = _Conversation({"<NIP_1>": "526-000-12-46"})
    assert known.holds("5260001246", "PHONE")
    assert not known.holds("5260001247", "PHONE")
    assert not known.holds("5260001246", "ORG")


def test_the_first_of_two_streets_far_apart_is_found_at_the_start_of_a_text():
    text = "ul. Lipowa, 26-600 Radom. " + "Dalej nic nie ma. " * 22 + "ul. Długa bn."
    assert _found(streets_without_a_number, text) == ["ul. Lipowa", "ul. Długa bn."]


def test_a_town_of_three_letters_is_one_and_of_two_is_not_enough():
    assert "Ulm" in _found(shortened_addresses, "Hauptstr. 12\n89073 Ulm")
    assert _found(shortened_addresses, "Hauptstr. 12\n89073 Au") == []


def test_an_account_number_ends_where_its_country_s_do():
    account = "PL61 1090 1014 0000 0712 1981 2875"
    assert _registered_end(account) == len(account)
    assert _registered_end(f"{account} 12") == len(account)
    assert _registered_end(f"{account}12") is None
    assert _registered_end(account[:-1]) is None
    assert _registered_end("XX" + account[2:]) is None


def test_a_name_of_three_letters_in_o_allows_no_other_word():
    """ "Django" allows "Djangu"; what is left of "Ato" is too short to tell its cases by."""
    assert "djangu" in _case_forms("django")
    assert _case_forms("ato").isdisjoint({"ata", "atu", "atem", "atowi"})


def test_a_row_shorter_than_its_table_does_not_stop_the_firms_above_it():
    firms = "| Sprzedawca | Nabywca |\n|---|---|\n| Żółwikpol | Kwadracik |\n"
    text = firms + "| Razem |\n| NIP 526-000-12-46 | NIP 526-000-12-46 |\n"
    assert [text[s.start : s.end] for s in _in_columns(text)] == ["Żółwikpol", "Kwadracik"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Umowa z SMITH BROTHERS LIMITED z maja.", "Umowa z <FIRMA_1> z maja."),
        ("Umowa z TIME LIMITED z maja.", None),
        ("Umowa z TIME AND LIMITED z maja.", None),
    ],
)
def test_two_words_in_capitals_before_limited_are_a_company_and_one_is_an_offer(text, expected):
    assert _masked(text) == (expected or text)
