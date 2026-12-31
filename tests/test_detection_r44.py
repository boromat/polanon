"""What round R44 of the audit changed in the guards: A19, A20, A24-A27, A200, A202 and A216.

Each finding has the texts that were read wrong before it and, beside them, real values of the same
shape that must stay masked. Invented data only. The numbers are those of
``docs/audyt/ZNALEZISKA.md``.
"""

import hashlib
import time
import uuid

import pytest

from polanon import Anonymizer, default_guards
from polanon._view import as_read, spells_out

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def masked(text):
    result = ANONYMIZER.anonymize_sync(text)
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    return result.anonymized


# --- A25: a range, a chapter, a mask of a subnet, a system and a size are no personal data ---


@pytest.mark.parametrize(
    "text",
    [
        "Zakres 10-200 sztuk.",
        "Zapraszamy 50-100 osób.",
        "Rabat 10-200% i 20-300 zł, plik 50-100 MB",
        "Windows 11 10-200 sztuk",
        "zgodnie z rozdziałem 1.2.3.4 umowy",
        "patrz pkt 2.1.3.4 oraz § 1.2.3.4",
        "w wersji 1.2.3.4 poprawiono",
        "maska 255.255.255.0, localhost 127.0.0.1",
        "maska 255.255.240.0, nasłuch 0.0.0.0:80",
        "Aleja Gwiazd 5 gwiazdek",
        "Aleja Gwiazd 15 gwiazdek",
        "Mac Os X 10 działa.",
        "wymiary 12.345, 23.456",
        "Rozmiar (mm): 12.345, 23.456",
        "otwór 12.345, 23.456 mm",
    ],
)
def test_a25_a_number_of_another_kind_stays(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "hidden"),
    [
        ("Kod 10-200 Karlino", ["10-200", "Karlino"]),
        ("30-001 os. Kolorowe 5", ["30-001", "Kolorowe 5"]),
        ("30-001 m. Kraków", ["30-001"]),
        ("Długa 5, 00-238 Warszawa", ["Długa 5", "00-238", "Warszawa"]),
        ("serwer 10.0.0.7, brama 192.168.1.1", ["10.0.0.7", "192.168.1.1"]),
        ("logowanie z 255.255.255.7", ["255.255.255.7"]),
        ("punkt dostępowy 10.1.2.3", ["10.1.2.3"]),
        ("Aleja Gwiazd 5", ["Gwiazd 5"]),
        ("Aleja Gwiazd 15, gwiazdek brak", ["Gwiazd 15"]),
        ("os. Kolorowe 10", ["Kolorowe 10"]),
        ("dom: 50.0413, 21.9990", ["50.0413", "21.9990"]),
        ("50.0413, 21.9990 m. Karlino", ["50.0413", "21.9990"]),
    ],
)
def test_a25_a_real_address_is_still_masked(text, hidden):
    found = masked(text)
    assert not [value for value in hidden if value in found]


# --- A26: a product's code is no passport and its bar code no card ---


@pytest.mark.parametrize(
    "text",
    [
        "część SKU AB1234567",
        "nr kat. AB1234567, kod produktu: CD7654321",
        "EAN 5901234123457",
        "EAN: 4006381333931",  # a card's checksum would pass for one code in ten
        "towar 5901234123457 na stanie",
    ],
)
def test_a26_a_code_of_a_product_stays(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "hidden"),
    [
        ("Jan Kowalski, AB1234567, ważny do 2030 r.", "AB1234567"),
        ("SKU 77, paszport AB1234567", "AB1234567"),
        ("karta 4111111111111111", "4111111111111111"),
        ("zapłacono 4222222222222", "4222222222222"),  # a Visa of thirteen digits
        ("numer karty: 5901234123457", "5901234123457"),  # its label names it
    ],
)
def test_a26_a_passport_and_a_card_are_still_masked(text, hidden):
    assert hidden not in masked(text)


# --- A24: the digits inside a hash are no NIP, phone, PESEL or card ---


def test_a24_a_hash_and_a_uuid_are_left_whole():
    made = [
        *(hashlib.new(name, str(n).encode()).hexdigest() for n in range(300) for name in HASHES),
        *(str(uuid.uuid5(uuid.NAMESPACE_DNS, str(n))) for n in range(300)),
        *("abcdef0123456789abcdef", "ABCDEF0123456789ABCDEF"),
    ]
    text = "\n".join(f"commit {value}" for value in made)
    assert masked(text) == text


HASHES = ("md5", "sha1", "sha256")


@pytest.mark.parametrize(
    ("text", "hidden"),
    [
        ("nip0000123458", "0000123458"),
        ("tel601234567", "601234567"),
        ("a601234567b", "601234567"),  # shorter than any hash
        ("tel. 601234567 commit abcdef0123456789abcdef", "601234567"),
        ("IBAN DE89370400440532013000", "370400440532"),
        ("konto DE89370400440532013001", "370400440"),  # mistyped, after its label
        ("PESEL 99451501235 w abcdef0123456789abcdef", "99451501235"),
        ("hasło: abcdef0123456789abcdef", "abcdef0123456789abcdef"),
    ],
)
def test_a24_a_number_and_a_secret_outside_a_hash_are_masked(text, hidden):
    assert hidden not in masked(text)


# --- A200: "Miasto Karlino" alone is a field, "Miasto Kobiet" a title ---


@pytest.mark.parametrize(
    "town",
    ["Karlino", "Nowy Sącz", "Zielona Góra", "STALOWA WOLA", "Nowe Miasto nad Pilicą", "Wołów"],
)
def test_a200_a_town_of_the_register_alone_on_its_line_is_masked(town):
    assert masked(f"Miasto {town}") == "Miasto <MIEJSCE_1>"
    assert masked(f"Dane\n\nMiejscowość {town}\n") == "Dane\n\nMiejscowość <MIEJSCE_1>\n"


@pytest.mark.parametrize(
    "text",
    [
        *("Miasto Kobiet", "Miasto Aniołów", "Miasto Nowe", "Miasto Dobra", "Miasto Nowy Świat"),
        *("Miasto Karlino ogłosiło przetarg", "Zamawiający: Miasto Karlino"),
        *("Partnerzy:\n- Miasto Nowy Sącz\n- Powiat Lipski", "Miasto Karlino\nNIP 0000123458"),
    ],
)
def test_a200_a_title_and_an_office_stay(text):
    assert "MIEJSCE" not in masked(text)


# --- A202: two birth dates that share a month or a year ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("urodzeni 12 V i 14 V 1985", "urodzeni <DATA_URODZENIA_1>"),
        ("urodzeni 12.V i 14.VI.1985", "urodzeni <DATA_URODZENIA_1>"),
        ("urodzeni między 12 a 14 maja 1985", "urodzeni między <DATA_URODZENIA_1>"),
        ("urodzeni od 12 do 14 maja 1985", "urodzeni od <DATA_URODZENIA_1>"),
        ("urodzeni 12 i 14 maja 85", "urodzeni <DATA_URODZENIA_1>"),
        ("ur. 12 maja '85", "ur. <DATA_URODZENIA_1>"),
    ],
)
def test_a202_days_that_share_their_year_are_masked_whole(text, expected):
    assert masked(text) == expected


def test_a202_each_date_is_masked_where_it_is_said_again():
    found = masked("Urodzeni 12.V i 14 V 1985. Ten z 12 V 1985 jest starszy od tego z 14 V 1985.")
    assert "1985" not in found


@pytest.mark.parametrize(
    "text",
    [
        *("urodziny 12 maja 18:00", "urodziny 12 maja 40 osób", "urodziny od 12 do 14 osób"),
        *("urodziny 12 maja 50% taniej", "urodziny 12 maja 35,50 zł"),
        *("umowa między 12 a 14 maja 1985", "Sala 12 i 14 maja 85", "rozdział 12 V i 14 V 1985"),
    ],
)
def test_a202_an_hour_a_count_and_a_date_of_no_birth_stay(text):
    assert "URODZENIA" not in masked(text)


# --- A216: a birth date in front of the words that name it ---


@pytest.mark.parametrize(
    "text",
    [
        "12.03.1985 r. urodzony został Jan",
        "12.03.1985 została urodzona Anna",
        "On 12.03.1985 Jan Nowak was born",
        "12.03.1985 (ur.)",
        "12.03.1985, she was born in Radom",
    ],
)
def test_a216_a_date_before_a_birth_is_masked(text):
    assert "<DATA_URODZENIA_1>" in masked(text)


@pytest.mark.parametrize(
    "text",
    [
        *("On 12.03.2024 Polanon was born", "On 12.03.2024 Project Phoenix was born"),
        *("12.03.2024 (umowa)", "On 12.03.2024 it was reborn", "12.03.2024 zatrudniony został Jan"),
        "On 12.03.2024 we met Jan Nowak, who was born in Radom",
    ],
)
def test_a216_a_day_of_something_else_is_no_birth_date(text):
    assert "URODZENIA" not in masked(text)


# --- A27: words of a wedding, a letter, an employer and a law are nobody's names ---


@pytest.mark.parametrize(
    "text",
    [
        "Pan Młody i Pani Młoda wchodzą pierwsi.",
        "obrączka Pana Młodego, bukiet Pani Młodej",
        "Pana Paczka czeka w punkcie.",
        "Pana Rezerwacja została potwierdzona",
        "Zakład Pracy wydaje świadectwo.",
        "Zakład Pracy Chronionej zatrudnia 30 osób",
        "Umowa Spółki z o.o. wymaga formy aktu.",
        "Zarząd Spółki Akcyjnej podejmuje uchwały",
    ],
)
def test_a27_ordinary_words_with_a_capital_stay(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "hidden"),
    [
        ("Klient Jan Młody", "Młody"),
        ("dr Młody przyjmuje", "Młody"),
        ("Pani Paczka dzwoniła", "Paczka"),
        ("Pana Żółwia proszę o kontakt", "Żółwia"),
        ("Zakład Pracy Chronionej Kowalczyk", "Kowalczyk"),
        ("Zakład Stolarski Kowalczyk", "Kowalczyk"),
        ("Umowa z Budex Sp. z o.o.", "Budex"),
        ("Umowa Budex Spółki z o.o. wygasła", "Budex"),
        ("Zarząd Spółka z o.o.", "Zarząd"),
    ],
)
def test_a27_a_person_and_a_firm_are_still_masked(text, hidden):
    assert hidden not in masked(text)


# --- A19: a letter of another alphabet that is drawn as a Latin one ---

ACCOUNT = "57999999990000000012345678"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"przelew na \u0420L{ACCOUNT}", "przelew na <IBAN_1>"),
        (f"przelew na \u03a1L{ACCOUNT}", "przelew na <IBAN_1>"),
        ("na \u0412\u041568539007547034", "na <IBAN_1>"),  # both letters, before the digits
        ("Umowę podpisał J\u0430n Kowalski.", "Umowę podpisał <OSOBA_1>."),
        ("Pisał Jan K\u043ew\u0430lski", "Pisał <OSOBA_1>"),
        ("j\u0430n@firma.example", "<EMAIL_1>"),
    ],
)
def test_a19_a_value_with_a_letter_that_looks_latin_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "\u0421\u0422\u041e 12",
        "\u043e\u043d\u0430 \u0438 \u043c\u0438\u0440",
        "5 k\u03a9, 3 \u03bcm, IT-\u0448\u043d\u0438\u043a",
    ],
)
def test_a19_words_of_another_alphabet_are_read_as_written(text):
    assert as_read(text) == text
    assert masked(text) == text


# --- A20: a character written as a byte ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("jan.kowalski%40firma.example", "<EMAIL_1>"),
        ("?q=jan%2Ekowalski%40firma.example&x=1", "?q=<EMAIL_1>&x=1"),
        ("Pawe%C5%82%20Wi%C5%9Bniewski", "<OSOBA_1>"),
        ("tel=%2B48601234567", "tel=<TELEFON_1>"),
        ("Pawe\\xb3 Wi\\xb6niewski", "<OSOBA_1>"),  # ISO 8859-2
        ("Pawe\\xb3 Wi\\x9cniewski", "<OSOBA_1>"),  # Windows-1250
        ("b'Pawe\\xc5\\x82 Wi\\xc5\\x9bniewski'", "b'<OSOBA_1>'"),
        ("Pawe&#322; Wi&#347;niewski", "<OSOBA_1>"),
    ],
)
def test_a20_a_value_written_in_bytes_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "rabat 15%20 dni",
        "LIKE '%ab%'",
        "100%C5",
        "%d.%m.%Y",
        "[\\x00-\\x1f]",
        "C:\\xampp",
        "%FF%FE",
    ],
)
def test_a20_what_only_looks_like_a_byte_stays(text):
    assert masked(text) == text


@pytest.mark.parametrize("code", ["%40", "\\x40", "&#64;", "\\u0040"])
def test_a20_a_password_comes_back_as_it_was_written(code):
    """Each spelling is a password of its own: under one token the second came back as the first."""
    for first, second in ((f"Zima{code}2026", "Zima@2026"), ("Zima@2026", f"Zima{code}2026")):
        found = masked(f"hasło: {first}, hasło: {second}")  # restored exactly, see masked()
        assert "Zima" not in found


def test_a20_long_runs_of_codes_are_read_in_linear_time():
    started = time.perf_counter()
    for piece in ("%C5", "%c5%82", "\\xb3", "\u0430", "\u0410a", "%", "\\x", "12 V i ", "a1"):
        as_read(piece * 40_000)
        masked(piece * 2_000)
    assert time.perf_counter() - started < 20


def test_a20_a_long_run_of_backslashes_is_searched_once():
    """Tried at each of them, 64 KB took four seconds; read once, a few milliseconds."""
    started = time.perf_counter()
    as_read("\\" * 64_000 + "!")
    spells_out("\\" * 64_000 + "!")
    assert time.perf_counter() - started < 1


def test_a20_a_link_never_writes_a_digit_as_a_byte():
    assert as_read("100%30 i 5%41") == "100%30 i 5%41"


def test_a20_a_lone_byte_of_another_language_is_its_latin_1_letter():
    assert as_read("Zo\\xeb, 5\\xa7") == "Zo\u00eb, 5\\xa7"


def test_a24_the_first_hash_of_a_text_is_left_whole_too():
    assert masked("commit abcdef0123456789abcdef") == "commit abcdef0123456789abcdef"


@pytest.mark.parametrize(
    ("text", "coded"),
    [("Zima%402026", True), ("a\\nb", True), ("&oacute;", True), ("Zima@2026", False)],
)
def test_a302_a_value_written_with_codes_is_told_from_a_plain_one(text, coded):
    assert spells_out(text) is coded
