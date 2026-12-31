"""Variants of the fixes of R41-R45 that nobody had tried before round R46: A308-A315.

Each was in the clear, masked for nothing or refused before that round. Invented data only. The
numbers are those of ``docs/audyt/ZNALEZISKA.md``.
"""

import os
import time

import pytest

from polanon import Anonymizer, default_guards, leaked_tokens
from polanon._private_file import write_private

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def masked(text):
    result = ANONYMIZER.anonymize_sync(text)
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    return result.anonymized


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "<div data-page='{&quot;nazwisko&quot;:&quot;Żółw&quot;,&quot;haslo&quot;:"
            "&quot;Zima2026!&quot;}'>",
            "<div data-page='{&quot;nazwisko&quot;:&quot;<OSOBA_1>&quot;,&quot;haslo&quot;:"
            "&quot;<SEKRET_1>&quot;}'>",
        ),
        ("{&#34;nazwisko&#34;: &#34;Żółw&#34;}", "{&#34;nazwisko&#34;: &#34;<OSOBA_1>&#34;}"),
        (
            "{&#x22;haslo&#x22;: &#x22;Zima2026!&#x22;}",
            "{&#x22;haslo&#x22;: &#x22;<SEKRET_1>&#x22;}",
        ),
        ("nazwisko=&quot;Żółw&quot;", "nazwisko=&quot;<OSOBA_1>&quot;"),
        (
            "INSERT INTO k (nazwisko) VALUES (&#39;Żółw&#39;)",
            "INSERT INTO k (nazwisko) VALUES (&#39;<OSOBA_1>&#39;)",
        ),
        ("nazwisko = &apos;Żółw&apos;", "nazwisko = &apos;<OSOBA_1>&apos;"),
        ("Nazwisko&#58; Żółw", "Nazwisko&#58; <OSOBA_1>"),
        ("Nazwisko&colon; Żółw", "Nazwisko&colon; <OSOBA_1>"),
        ("ur. 12&#x2F;03&#x2F;1985", "ur. <DATA_URODZENIA_1>"),
        ("ur. 12&sol;03&sol;1985", "ur. <DATA_URODZENIA_1>"),
        ("ul. Lipowa 5&#x2F;7, 26-600 Radom", "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        ("Tel. &#40;22&#41; 601 23 45", "Tel. <TELEFON_1>"),
        ("Tel. &lpar;22&rpar; 601 23 45", "Tel. <TELEFON_1>"),
        (
            "?q=%7B%22nazwisko%22%3A%22%C5%BB%C3%B3%C5%82w%22%7D",
            "?q=%7B%22nazwisko%22%3A%22<OSOBA_1>%22%7D",
        ),
    ],
)
def test_a308_the_signs_around_a_value_are_read_when_written_as_codes(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "{&quot;status&quot;:&quot;Nowy&quot;,&quot;kolor&quot;:&quot;Zielony&quot;}",
        "Powiedział: &quot;Dzień dobry&quot; i wyszedł.",
        "x&#40;a&#41; &#47; 2, it&#39;s",
        "a &lt; b &amp;&amp; c &gt; d",
        "%7B%22status%22%3A%22Nowy%22%7D",
        "LIKE '%27%'",
    ],
)
def test_a308_codes_around_ordinary_words_change_nothing(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    "code",
    [
        "numsp",
        "puncsp",
        "hairsp",
        "emsp13",
        "emsp14",
        "NonBreakingSpace",
        "ZeroWidthSpace",
        "NoBreak",
        "zwnj",
        "zwj",
        "dash",
    ],
)
def test_a308_more_names_of_spaces_and_joiners_hide_no_number(code):
    assert masked(f"Tel. 601&{code};234&{code};567") == "Tel. <TELEFON_1>"


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("COPY k (id, nazwisko) FROM stdin WITH (FORMAT csv);\n1,Żółw\n2,Kos\n\\.\n", "1,<"),
        (
            "COPY k (id, nazwisko) FROM stdin CSV HEADER;\nid,nazwisko\n1,Żółw\n\\.",
            "id,nazwisko\n1,<",
        ),
        ('COPY k (id, nazwisko) FROM stdin CSV;\n"1, a","Żółw"\n\\.', '"1, a","<'),
        ("COPY k (id, nazwisko) FROM stdin (DELIMITER ';');\n1;Żółw\n\\.", "1;<"),
        ("COPY k (id, nazwisko) FROM stdin DELIMITER AS '|';\n1|Żółw\n\\.", "1|<"),
        ("\\copy k (id, nazwisko) from stdin\n1\tŻółw\n\\.", "1\t<"),
        ('COPY k ("id", "nazwisko") FROM stdin;\n1\tŻółw\n\\.', "1\t<"),
    ],
)
def test_a309_the_rows_of_a_copy_are_read_however_they_are_cut(text, shown):
    found = masked(text)
    assert "Żółw" not in found
    assert "Kos" not in found
    assert shown in found


def test_a309_a_quoted_empty_value_and_other_columns_stay():
    for text in (
        'COPY k (id, nazwisko) FROM stdin CSV;\n1,""\n\\.',
        "COPY k (id, status) FROM stdin CSV;\n1,Nowy\n\\.",
        "COPY k (id, nazwisko) FROM stdin CSV;\n1,a,b\n\\.",
    ):
        assert masked(text) == text


@pytest.mark.parametrize(
    "text",
    [
        '<cite id="nazwisko">Żółw</cite>',
        "«<nazwisko>Żółw»",
        "INSERT INTO k (id, nazwisko) (SELECT 7, 'Żółw')",
        "| ~~Szczepan~~ | ~~Żółw~~ |",
    ],
)
def test_a310_more_places_of_a_surname_are_read(text):
    assert "Żółw" not in masked(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hasło: \u201dzimowy sen\u201d", "Hasło: \u201d<SEKRET_1>\u201d"),
        ("Hasło do skanera brzmi: zimowysen", "Hasło do skanera brzmi: <SEKRET_1>"),
        ("Hasło do domofonu brzmi: zimowysen", "Hasło do domofonu brzmi: <SEKRET_1>"),
    ],
)
def test_a311_a_password_in_closing_quotes_and_of_more_devices_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize("date", ["12 III '85", "12 III \u201985", "12.III.85", "12 III 85"])
def test_a312_a_roman_month_takes_a_short_year(date):
    assert masked(f"ur. {date} w Radomiu") == "ur. <DATA_URODZENIA_1> w Radomiu"


def test_a312_a_count_after_a_roman_month_is_no_year():
    assert masked("urodziny 12 III 40 osób") == "urodziny 12 III 40 osób"


def test_a312_a_known_krs_after_an_equals_sign_is_told():
    assert leaked_tokens("KRS=123456", {"<KRS_1>": "0000123456"}) == ["<KRS_1>"]


@pytest.mark.parametrize("length", [100, 250, 255])
def test_a313_a_file_with_the_longest_name_is_written_and_replaced(tmp_path, length):
    """A name of the new file beside it, made of its own and a few characters, was too long."""
    path = tmp_path / ("m" * (length - 5) + ".json")
    write_private(path, "mapa")
    write_private(path, "nowa mapa")
    assert path.read_text(encoding="utf-8") == "nowa mapa"
    assert os.listdir(tmp_path) == [path.name]


@pytest.mark.parametrize(
    "text",
    [
        *(f"<div>Miasto</div><div>{word}</div>" for word in ("Wybierz", "Szukaj", "Dalej")),
        *(f"<label>Miasto</label><p>{word}</p>" for word in ("Kontakt", "Rozwiń", "Dowolne")),
        *("Pana Zamówienie zostało wysłane", "Pana Zgłoszenie czeka"),
        *("pompa 20-300 kPa", "zakres 10-200 MHz"),
    ],
)
def test_a314_words_of_a_page_and_ranges_stay(text):
    assert masked(text) == text


def test_a314_a_town_beside_its_label_is_still_masked():
    assert masked("<div>Miasto</div><div>Karlino</div>") == (
        "<div>Miasto</div><div><MIEJSCE_1></div>"
    )


@pytest.mark.parametrize(
    "piece",
    [
        "&quot;",
        "&#39;",
        "&quot;:&quot;",
        "%22",
        "%7B%22",
        *(",", '"' + "," * 999),  # a quote that never closes holds every comma after it
        "COPY k (a, b) FROM stdin CSV;\n",
        "COPY k (nazwisko) FROM stdin;\n",
        '"",',
        "~~",
    ],
)
def test_a315_codes_and_rows_are_read_in_linear_time(piece):
    def seconds(size):
        text = "COPY k (a, nazwisko) FROM stdin CSV;\n" + piece * (size // len(piece))
        started = time.perf_counter()
        ANONYMIZER.anonymize_sync(text)
        return time.perf_counter() - started

    seconds(1_000)
    short, long = min(seconds(5_000) for _ in range(3)), seconds(40_000)
    assert long < 0.5 or long < 24 * short  # 8 times the text; a square would be 64
