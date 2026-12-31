"""What the seventh check of the audit found beside the fixes of A197, A198 and A288: A293-A296.

Each finding has cases that fail on the code before it, and texts of the same shape that must stay
readable. Invented data only. The numbers are those of ``docs/audyt/ZNALEZISKA.md``.
"""

import time

import pytest

from polanon import Anonymizer, default_guards

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def masked(text):
    result = ANONYMIZER.anonymize_sync(text)
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    return result.anonymized


# --- A293: the rows of a COPY, as pg_dump writes them ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "COPY public.k (id, nazwisko, haslo) FROM stdin;\n"
            "1\tŻółw\tzielony kot\n2\tMak\t\\N\n\\.\n",
            "COPY public.k (id, nazwisko, haslo) FROM stdin;\n"
            "1\t<OSOBA_1>\t<SEKRET_1>\n2\t<OSOBA_2>\t\\N\n\\.\n",
        ),
        (
            'copy k ("miasto", krs) from stdin with (format text);\r\nKarlino\t123456\r\n\\.\r\n',
            'copy k ("miasto", krs) from stdin with (format text);\r\n'
            "<MIEJSCE_1>\t<KRS_1>\r\n\\.\r\n",
        ),
        ("COPY k (nazwisko) FROM stdin;\nŻółw\n\\.\nKadry", None),
        ("COPY k (id, nazwisko) FROM stdin;\n1\tŻółw", None),
    ],
)
def test_a293_the_rows_of_a_copy_have_its_columns(text, expected):
    assert masked(text) == (expected or text.replace("Żółw", "<OSOBA_1>"))


@pytest.mark.parametrize(
    "text",
    [
        "COPY t (id, nazwa) FROM stdin;\n1\tKrzesło\n\\.",
        "COPY k (id, nazwisko) FROM stdin;\n\\.\nCOPY t (id, nazwa) FROM stdin;\n1\tKrzesło\n\\.",
        "COPY k (id, nazwisko) FROM stdin;\n1\t\\N\n2\t\n\\.",
        "COPY k (id, nazwisko) FROM '/dane/k.csv';\n1\tKrzesło",
        "copy pliku (nazwisko) from stdin",
    ],
)
def test_a293_a_copy_without_a_person_stays(text):
    assert masked(text) == text


# --- A294: forms of A197 the fixes of it did not read ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "<imie>Szczepan<nazwisko>Żółw<miasto>Karlino",
            "<imie><OSOBA_1><nazwisko><OSOBA_2><miasto><MIEJSCE_1>",
        ),
        ('"<nazwisko>Żółw"', '"<nazwisko><OSOBA_1>"'),
        ("(<nazwisko>Żółw)", "(<nazwisko><OSOBA_1>)"),
        ("„<nazwisko>Żółw”", "„<nazwisko><OSOBA_1>”"),
        ('<var id="nazwisko">Żółw</var>', '<var id="nazwisko"><OSOBA_1></var>'),
        ('<bdo id="nazwisko">Żółw</bdo>', '<bdo id="nazwisko"><OSOBA_1></bdo>'),
        ('<font id="nazwisko">Żółw</font>', '<font id="nazwisko"><OSOBA_1></font>'),
        ('<address id="miasto">Karlino</address>', '<address id="miasto"><MIEJSCE_1></address>'),
        (
            "CREATE TABLE k (id INT /* nr, kolejny */, nazwisko TEXT); "
            "INSERT INTO k VALUES (1, 'Żółw')",
            "CREATE TABLE k (id INT /* nr, kolejny */, nazwisko TEXT); "
            "INSERT INTO k VALUES (1, '<OSOBA_1>')",
        ),
        ("SELECT ('Żółw') AS nazwisko", "SELECT ('<OSOBA_1>') AS nazwisko"),
        (
            "SELECT CAST(N'Żółw' AS VARCHAR(20)) AS nazwisko, cast(123456 as int) as krs",
            "SELECT CAST(N'<OSOBA_1>' AS VARCHAR(20)) AS nazwisko, cast(<KRS_1> as int) as krs",
        ),
        (
            "SELECT 'Żółw' AS 'nazwisko', 'Kadry' AS 'dzial'",
            "SELECT '<OSOBA_1>' AS 'nazwisko', 'Kadry' AS 'dzial'",
        ),
    ],
)
def test_a294_more_forms_of_markup_and_sql_name_their_value(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Map<Miasto>Lista<Nazwisko>Kolejka",
        "wywołaj(<nazwisko>)",
        '<address id="stopka">Kontakt</address>',
        "SELECT CAST('Żółw' AS VARCHAR(20)) AS zwierze",
        "SELECT ('Nowy') AS 'status'",
    ],
)
def test_a294_the_same_forms_without_a_person_stay(text):
    assert masked(text) == text


# --- A295: more entities inside a value ---


@pytest.mark.parametrize(
    "between",
    ["&#32;", "&#8239;", "&#x202F;", "&thinsp;", "&ensp;", "&shy;", "&#173;", "&ndash;", "&#8211;"],
)
def test_a295_an_entity_between_the_groups_of_a_number_hides_nothing(between):
    assert masked(f"Tel. {between.join(['601', '234', '567'])}") == "Tel. <TELEFON_1>"


@pytest.mark.parametrize(
    "address",
    [
        "jan.testowy&commat;example.com",
        "jan&period;testowy&#x40;example&period;com",
        "jan&lowbar;testowy@example.com",
        "jan&plus;testowy@example.com",
    ],
)
def test_a295_a_sign_of_an_address_written_by_name_hides_nothing(address):
    assert masked(address) == "<EMAIL_1>"


def test_a295_a_zero_width_space_between_two_words_parts_them():
    assert masked("Klient: Szczepan&#8203;Kowalski") == "Klient: <OSOBA_1>"


@pytest.mark.parametrize(
    "text",
    ["lata 2019&ndash;2026, str. 5&#8211;7", "wpół&shy;czesny&thinsp;%", "a &plus; b &commat; c"],
)
def test_a295_the_same_entities_in_plain_text_stay(text):
    assert masked(text) == text


# --- A296: the end of a password's sentence, and words that are none ---


@pytest.mark.parametrize("after", [" - zmień je", " \u2013 zmień je", " \u2014 zmień je"])
def test_a296_a_dash_ends_what_a_sentence_says_of_a_password(after):
    text = "Hasło do drukarki brzmi: zimowysen"
    assert masked(text + after) == f"Hasło do drukarki brzmi: <SEKRET_1>{after}"


@pytest.mark.parametrize(
    "text",
    [
        "Hasło do konta brzmi: brak",
        "Hasło do konta klienta: formularz",
        "Hasło administratora: instrukcja - krok 1",
        "Hasło do konta klienta: wzory - lista",
    ],
)
def test_a296_a_word_that_is_no_password_stays(text):
    assert masked(text) == text


# --- A297: a password of several words in quotes ---


@pytest.mark.parametrize(
    "before",
    [
        "Hasło: ",
        "Hasło brzmi: ",
        "Hasło do konta brzmi: ",
        "Twoje hasło: ",
        "Hasło tymczasowe do konta to ",
        "Hasłem do konta jest ",
        "Password for your account is: ",
    ],
)
@pytest.mark.parametrize("quotes", ["„”", "„“", "“”", "«»", "»«", '""', "''"])
@pytest.mark.parametrize("password", ["zimowy sen", "Zima 2026 lato!"])
def test_a297_a_password_in_quotes_is_masked_whole(before, quotes, password):
    text = f"{before}{quotes[0]}{password}{quotes[1]}."
    assert masked(text) == f"{before}{quotes[0]}<SEKRET_1>{quotes[1]}."


@pytest.mark.parametrize(
    "text",
    [
        "Hasło naszej kampanii brzmi: „Razem dla rzeki”",
        "Hasłem naszego roku jest „Czysta rzeka”",
        "Hasło tymczasowe do konta to „nowe hasło”",
        "Pole „Hasło” i „Login użytkownika”",
    ],
)
def test_a297_a_slogan_or_a_remark_in_quotes_stays(text):
    assert masked(text) == text


# --- variants of A197, A198 and A288 that were read all along ---


@pytest.mark.parametrize(
    ("text", "hidden"),
    [
        ("<ns2:nazwisko>Żółw", ["Żółw"]),
        ('&lt;span id="nazwisko"&gt;Żółw&lt;/span&gt;', ["Żółw"]),
        ("<nazwisko>&#0379;&#XF3;&#x142;w</nazwisko>", ["w<"]),
        (r'{"text":"\u003cb\u003eNazwisko:\u003c/b\u003e Żółw"}', ["Żółw"]),
        (
            "INSERT INTO k (miasto, haslo, nazwisko) VALUES ('Karlino', 'zielony kot', 'Żółw')",
            ["Karlino", "zielony", "Żółw"],
        ),
        ("INSERT INTO k VALUES (1, 'Żółw');\nCREATE TABLE k (id INT, nazwisko TEXT);", ["Żółw"]),
        ("WITH k AS (SELECT 'Żółw' AS nazwisko) SELECT * FROM k", ["Żółw"]),
        ("<tr><td>Szczepan<td>Żółw", ["Szczepan", "Żółw"]),
        ("Hasło do konta brzmi: „zimowy sen”.", ["zimowy", "sen"]),
        ("Hasło brzmi następująco: zima#lato", ["zima"]),
    ],
)
def test_other_variants_of_the_fixed_findings_are_masked(text, hidden):
    out = ANONYMIZER.anonymize_sync(text).anonymized
    assert not [value for value in hidden if value in out]


# --- time ---


@pytest.mark.parametrize(
    "piece",
    [
        "COPY k (",
        "COPY k (id, nazwisko) FROM stdin;\n",
        "1\tŻółw\n",
        "<imie>Szczepan",
        "CREATE TABLE k (a /*",
        "CREATE TABLE k (a /* b */ ",
        "CAST(",
        "('a' AS ",
        "&shy;",
        "Hasło do konta brzmi: kotek - ",
        "Hasło do konta: „",
        "Hasło do konta to „a b c ",
    ],
)
def test_the_added_forms_are_read_in_linear_time(piece):
    masked("warm up")
    started = time.perf_counter()
    head = "SELECT 1; INSERT INTO k VALUES (1);\nCOPY k (id, nazwisko) FROM stdin;\n"
    masked(head + piece * (20_000 // len(piece)))
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize(
    ("before", "repeated"),
    [
        ("hasłem to", " "),
        ("hasło do konta brzmi następująco", " "),
        ("hasłem(Ż) 9 zmienili na", " "),
        ("Hasło do konta to", "\t"),
        ("ur. w Żabce", " "),
        ("data urodzenia", "\n"),
        ("birthdate(])'='A-b", " "),
        ("zawarta w Żabce", "\n"),
        ("", "rachunŻ9"),
    ],
)
def test_a298_a_run_of_spaces_after_a_label_is_read_in_linear_time(before, repeated):
    """12 KB of spaces took from 3 s up to minutes: one such message stopped the process."""
    masked("warm up")
    started = time.perf_counter()
    masked(before + repeated * (12_000 // len(repeated)))
    assert time.perf_counter() - started < 2


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hasło do konta brzmi  :   Zima2026!", "Hasło do konta brzmi  :   <SEKRET_1>"),
        ("Hasłem to \t Zima2026!", "Hasłem to \t <SEKRET_1>"),
        ("ur. w Żabce  ,  12.03.1985", "ur. w Żabce  ,  <DATA_URODZENIA_1>"),
        ("urodzona   -   12.03.1985", "urodzona   -   <DATA_URODZENIA_1>"),
        ("Data urodzenia\n:\n12.03.1985", "Data urodzenia\n:\n<DATA_URODZENIA_1>"),
    ],
)
def test_a298_a_value_after_a_few_spaces_is_still_read(text, expected):
    assert masked(text) == expected
