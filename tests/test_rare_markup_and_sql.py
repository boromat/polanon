"""Values in markup and SQL written in a rarer way: A197 of the audit, case by case.

Each case has texts that fail on the code before it, and texts of the same shape that must stay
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


# --- A197 (a): an element that never closes ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("<nazwisko>Żółw", "<nazwisko><OSOBA_1>"),
        ("<nazwisko>Żółw\nWniosek przyjęto.", "<nazwisko><OSOBA_1>\nWniosek przyjęto."),
        ("wpis: <nazwisko>Żółw  \r\n", "wpis: <nazwisko><OSOBA_1>  \r\n"),
        ("<dzial>Kadry\n<nazwisko>Żółw\n", "<dzial>Kadry\n<nazwisko><OSOBA_1>\n"),
        ("<krs>123456\n<miasto>Karlino", "<krs><KRS_1>\n<miasto><MIEJSCE_1>"),
        ("&lt;nazwisko&gt;Żółw", "&lt;nazwisko&gt;<OSOBA_1>"),
        ('<pole nazwa="nazwisko">Żółw', '<pole nazwa="nazwisko"><OSOBA_1>'),
        ("<haslo>zielonykot", "<haslo><SEKRET_1>"),
        ("<nazwisko><b>Żółw</b>", "<nazwisko><b><OSOBA_1></b>"),
        ("<nazwisko>Żółw;", "<nazwisko><OSOBA_1>;"),
    ],
)
def test_a197a_an_element_that_never_closes_names_its_line(text, expected):
    assert masked(text) == expected


def test_a197a_every_line_of_a_long_log_is_read():
    text = "<nazwisko>Żółw\n" + "<nazwisko>Bździągwa\n" * 100
    hidden = masked(text)
    assert "Żółw" not in hidden
    assert "Bździągwa" not in hidden


def test_a197a_a_tag_with_too_many_others_in_it_is_passed_over():
    text = "<nazwisko>" + "<b>" * 100 + "Kadry"
    assert masked(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "<div>Żółw",
        "<nazwisko>\nWniosek przyjęto.",
        "Szanowny Panie <nazwisko> Dziękujemy",
        "List<Nazwisko>Lista",
        "scp plik <user>:<password>@localhost",
        "mysql -p <password> baza",
        "<haslo>Wpisz nowe hasło",
        "<nazwisko>Pole wymagane",
        "<nazwisko>Nazwisko",
        '<a name="miasto">Aktualności',
    ],
)
def test_a197a_a_tag_that_names_no_value_stays(text):
    assert masked(text) == text


# --- A197 (b): only the id names the value ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('<span id="nazwisko">Żółw</span>', '<span id="nazwisko"><OSOBA_1></span>'),
        ('<div id="lblNazwisko"><b>Żółw</b></div>', '<div id="lblNazwisko"><b><OSOBA_1></b></div>'),
        ('<td id="krs">0000123456</td>', '<td id="krs"><KRS_1></td>'),
        ('<span id="haslo">Zima2026!</span>', '<span id="haslo"><SEKRET_1></span>'),
        ('<input id="nazwisko" value="Żółw">', '<input id="nazwisko" value="<OSOBA_1>">'),
        (
            '<input name="f1" id="nazwisko" value="Żółw">',
            '<input name="f1" id="nazwisko" value="<OSOBA_1>">',
        ),
    ],
)
def test_a197b_an_id_names_the_one_text_of_its_element(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        '<div id="section1">Żółw</div>',
        '<section id="miasto">Aktualności</section>',
        '<h2 id="miasto">Aktualności</h2>',
        '<div id="miasto"><p>Aktualności</p><p>Wydarzenia</p></div>',
        '<span id="nazwisko-label">Rodowe</span>',
        '<span id="nazwisko">Nazwisko</span>',
        '<label id="miasto">Aktualności</label>',
        '<input type="submit" id="miasto" value="Dalej">',
        '<span id="haslo">Zapomniałem hasła</span>',
        '<a id="miasto">Aktualności</a>',
    ],
)
def test_a197b_an_id_of_a_part_of_the_page_names_nothing(text):
    assert masked(text) == text


# --- A197 (c): letters written as entities ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("<nazwisko>&#379;ółw</nazwisko>", "<nazwisko><OSOBA_1></nazwisko>"),
        ("<nazwisko>&#x17B;&oacute;&lstrok;w</nazwisko>", "<nazwisko><OSOBA_1></nazwisko>"),
        ("<nazwisko>&Zacute;repak</nazwisko>", "<nazwisko><OSOBA_1></nazwisko>"),
        ("Klient: Anna Wi&#347;niewska", "Klient: <OSOBA_1>"),
        ("Has&#322;o: zimowysen", "Has&#322;o: <SEKRET_1>"),
        (
            "<nazwisko>&#379;ółw</nazwisko>, czyli Żółw",
            "<nazwisko><OSOBA_1></nazwisko>, czyli <OSOBA_1>",
        ),
    ],
)
def test_a197c_a_letter_written_as_an_entity_is_read_as_the_letter(text, expected):
    result = ANONYMIZER.anonymize_sync(text)
    assert result.anonymized == expected


@pytest.mark.parametrize(
    "text",
    [
        "AT&amp;T i R&#38;D, 5 &lt; 6 &copy; 2026",
        "&#60;nazwisko&#62; to nazwa pola",
        "Kawiarnia &#8222;Pod Lip&#261;&#8221; i caf&eacute;",
        "x &#0; &#1114112; &#xD800; &Zfoo; &#379",
        "/szukaj?a=1&dot;b=2",
    ],
)
def test_a197c_an_entity_in_plain_text_stays(text):
    assert masked(text) == text


# --- A288: a space, a digit or a sign of an address written as an entity ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Tel. 601&nbsp;234&nbsp;567", "Tel. <TELEFON_1>"),
        ("Tel. 601&#160;234&#xA0;567", "Tel. <TELEFON_1>"),
        ("jan.testowy&#64;example&#46;com", "<EMAIL_1>"),
        ("PESEL &#53;0810112354", "PESEL <PESEL_1>"),
        ("Klient: Szczepan&nbsp;Kowalski", "Klient: <OSOBA_1>"),
        ("<b>Hasło:</b>&nbsp;Zima2026!", "<b>Hasło:</b>&nbsp;<SEKRET_1>"),
    ],
)
def test_a288_a_value_with_entities_in_it_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    ["Cena:&nbsp;5&nbsp;zł&nbsp;&#64;&nbsp;szt.", "<td>&nbsp;</td><td>&#160;</td>", "&nbsp;"],
)
def test_a288_entities_without_a_value_stay(text):
    assert masked(text) == text


# --- A197 (d): tags inside a string of JSON ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"text":"<b>Hasło:</b> Zima2026!"}', '{"text":"<b>Hasło:</b> <SEKRET_1>"}'),
        ('{"text": "<b>Nazwisko:</b> Żółw"}', '{"text": "<b>Nazwisko:</b> <OSOBA_1>"}'),
        (
            r'[{"html":"<span class=\"x\">Hasło</span>: Zima2026!", "id": 5}]',
            r'[{"html":"<span class=\"x\">Hasło</span>: <SEKRET_1>", "id": 5}]',
        ),
        ("{'text': '<b>Nazwisko:</b> Żółw'}", "{'text': '<b>Nazwisko:</b> <OSOBA_1>'}"),
        ('{"text":"<nazwisko>Żółw"}', '{"text":"<nazwisko><OSOBA_1>"}'),
        ('{"nazwisko":"<b>Żółw</b>"}', '{"nazwisko":"<b><OSOBA_1></b>"}'),
        (
            '{"a":"Klient <i>nowy</i>","b":"Nazwisko: <b>Żółw</b>"}',
            '{"a":"Klient <i>nowy</i>","b":"Nazwisko: <b><OSOBA_1></b>"}',
        ),
    ],
)
def test_a197d_a_tag_in_a_string_of_json_names_the_text_up_to_its_end(text, expected):
    assert masked(text) == expected


def test_a197d_a_quote_inside_a_label_opens_no_string():
    text = '<b>Nazwisko "rodowe":</b> Żółw'
    assert masked(text) == '<b>Nazwisko "rodowe":</b> <OSOBA_1>'


@pytest.mark.parametrize(
    "text",
    [
        '{"text":"<b>Uwaga:</b> Regulamin"}',
        '{"text":"<b>Nazwisko:</b>","dzial":"Kadry"}',
        '{"text":"<b>Nazwisko</b>","dzial":"<i>Kadry</i>"}',
        '{"text":"<b>Hasło:</b> Wpisz je poniżej"}',
        '{"etykieta":"<b>Żółw</b>"}',
    ],
)
def test_a197d_a_string_of_json_without_a_value_stays(text):
    assert masked(text) == text


# --- A197 (e): an INSERT that names no columns ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "CREATE TABLE k (id INT PRIMARY KEY, nazwisko VARCHAR(50), haslo TEXT);\n"
            "INSERT INTO k VALUES (1, 'Żółw', 'zielony kot');",
            "CREATE TABLE k (id INT PRIMARY KEY, nazwisko VARCHAR(50), haslo TEXT);\n"
            "INSERT INTO k VALUES (1, '<OSOBA_1>', '<SEKRET_1>');",
        ),
        (
            "CREATE TABLE IF NOT EXISTS `baza`.`k` (\n  `id` int NOT NULL, -- numer, kolejny\n"
            "  `kwota` decimal(10,2) DEFAULT '0,00',\n  `nazwisko` varchar(50) COMMENT 'np. (a',\n"
            "  PRIMARY KEY (`id`),\n  KEY `ix` (`nazwisko`)\n) ENGINE=InnoDB;\n"
            "INSERT INTO `k` VALUES (1,5.00,'Żółw'),(2,7.50,'Bździągwa');",
            "CREATE TABLE IF NOT EXISTS `baza`.`k` (\n  `id` int NOT NULL, -- numer, kolejny\n"
            "  `kwota` decimal(10,2) DEFAULT '0,00',\n  `nazwisko` varchar(50) COMMENT 'np. (a',\n"
            "  PRIMARY KEY (`id`),\n  KEY `ix` (`nazwisko`)\n) ENGINE=InnoDB;\n"
            "INSERT INTO `k` VALUES (1,5.00,'<OSOBA_1>'),(2,7.50,'<OSOBA_2>');",
        ),
        (
            "create table dbo.[K] (key varchar(9), krs int)\ninsert dbo.K values ('a', 123456)",
            "create table dbo.[K] (key varchar(9), krs int)\ninsert dbo.K values ('a', <KRS_1>)",
        ),
        (
            "INSERT INTO k VALUES (1, 'Szczepan', 'Żółw', 'Kadry');",
            "INSERT INTO k VALUES (1, '<OSOBA_1>', '<OSOBA_2>', 'Kadry');",
        ),
        (
            "CREATE TABLE k (nazwisko TEXT);\nINSERT INTO k VALUES ('Szczepan', 'Żółw');",
            "CREATE TABLE k (nazwisko TEXT);\nINSERT INTO k VALUES ('<OSOBA_1>', '<OSOBA_2>');",
        ),
    ],
)
def test_a197e_an_insert_without_columns_takes_them_from_the_create(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "CREATE TABLE t (id INT, nazwa TEXT);\nINSERT INTO t VALUES (1, 'Krzesło');",
        "CREATE TABLE k (id INT, nazwisko TEXT);\nINSERT INTO t VALUES (1, 'Krzesło');",
        "CREATE TABLE k (nazwisko TEXT, dzial TEXT);\nINSERT INTO k VALUES (?, 'Kadry');",
        "INSERT INTO t VALUES (1, 'Krzesło', 'Nowe');",
        "INSERT INTO t VALUES (1, 'Kadry', 'Karlino'), (2, 'Płace', 'Radom');",
        "INSERT INTO k (dzial, stanowisko) VALUES ('Kadry', 'Kierownik');",
        "Wpisz into k values (nazwisko, 'Kadry')",
    ],
)
def test_a197e_an_insert_that_names_no_person_stays(text):
    assert masked(text) == text


def test_a197e_a_town_beside_a_first_name_stays():
    assert masked("INSERT INTO k VALUES ('Szczepan', 'Karlino');").endswith("', 'Karlino');")


# --- A197 (f): an alias names the value ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("SELECT 'Żółw' AS nazwisko", "SELECT '<OSOBA_1>' AS nazwisko"),
        (
            "select 1 as id, N'O''Hara' as [nazwisko], 123456 as krs from dual",
            "select 1 as id, N'<OSOBA_1>' as [nazwisko], <KRS_1> as krs from dual",
        ),
        (
            "SELECT 'zielony kot'::text AS \"haslo\"",
            "SELECT '<SEKRET_1>'::text AS \"haslo\"",
        ),
        (
            "SELECT 'Kadry' AS dzial,\n       'Karlino' AS miasto",
            "SELECT 'Kadry' AS dzial,\n       '<MIEJSCE_1>' AS miasto",
        ),
    ],
)
def test_a197f_an_alias_names_its_value(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "SELECT 'Nowy' AS status, 'Żółw' AS zwierze",
        "SELECT CAST('Żółw' AS VARCHAR(20))",
        "SELECT 'Nazwisko' AS nazwisko, 'brak' AS miasto",
        "SELECT k.nazwisko AS nazwisko, 12345 AS miasto_id FROM k",
        "SELECT ':haslo' AS haslo, '' AS nazwisko",
    ],
)
def test_a197f_an_alias_that_names_no_value_stays(text):
    assert masked(text) == text


# --- A197 (g): cells of HTML with a first name and a surname, without a heading ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "<tr><td>Szczepan</td><td>Żółw</td></tr>",
            "<tr><td><OSOBA_1></td><td><OSOBA_2></td></tr>",
        ),
        (
            "<table><tr><td>1</td><td> <b>Anna</b> </td><td>\n  Mak\n</td><td>Kadry</td>"
            "</tr></table>",
            "<table><tr><td>1</td><td> <b><OSOBA_1></b> </td><td>\n  <OSOBA_2>\n</td><td>Kadry</td>"
            "</tr></table>",
        ),
        (
            "<tr><td>Żółw</td><td>Szczepan</td></tr>",
            "<tr><td><OSOBA_1></td><td><OSOBA_2></td></tr>",
        ),
        (
            "&lt;td&gt;Szczepan&lt;/td&gt;&lt;td&gt;Żółw&lt;/td&gt;",
            "&lt;td&gt;<OSOBA_1>&lt;/td&gt;&lt;td&gt;<OSOBA_2>&lt;/td&gt;",
        ),
    ],
)
def test_a197g_a_surname_in_the_cell_beside_a_first_name_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("<tr><td>Szczepan</td><td>Karlino</td></tr>", "<td>Karlino</td>"),
        ("<tr><td>Anna</td><td>Kadry</td></tr>", "<td>Kadry</td>"),
        (
            "<table><tr><th>Imię</th><th>Projekt</th></tr><tr><td>Anna</td><td>Żółw</td></tr></table>",
            "<td>Żółw</td>",
        ),
        ("<tr><td>Krzesło</td><td>Żółw</td></tr>", "<tr><td>Krzesło</td><td>Żółw</td></tr>"),
        ("<p>Szczepan</p><p>Regulamin</p>", "<p>Regulamin</p>"),
    ],
)
def test_a197g_another_word_beside_a_first_name_stays(text, kept):
    assert kept in masked(text)


# --- time ---


@pytest.mark.parametrize(
    "piece",
    [
        "<nazwisko>Żółw\n",
        "<nazwisko>",
        '<span id="nazwisko">',
        "&#379;",
        "&nbsp;",
        "&#",
        '{"text":"<b>',
        '<b>"',
        "INSERT INTO k VALUES (",
        "INSERT INTO k VALUES ('Anna', 'Mak'); ",
        "CREATE TABLE k (",
        "CREATE TABLE k (nazwisko TEXT, ",
        "CREATE TABLE k (a '",
        "k (((",
        "('Anna', 'Mak'), ",
        "'a' AS ",
        "''",
        "1 2 ",
        "<td>Anna</td>",
        "hasło do konta ",
        "hasło do konta brzmi ",
        "Twoje hasło ",
    ],
)
def test_rare_markup_and_sql_are_read_in_linear_time(piece):
    masked("warm up")
    started = time.perf_counter()
    masked("SELECT 'Anna' AS nazwisko; INSERT INTO k VALUES " + piece * (20_000 // len(piece)))
    assert time.perf_counter() - started < 5
