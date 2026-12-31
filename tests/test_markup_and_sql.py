"""Values named by markup or by SQL: A157, A183 and A196 of the audit.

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


# --- A157: an element or an attribute names the value ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("<nazwisko>Bździągwa</nazwisko>", "<nazwisko><OSOBA_1></nazwisko>"),
        ("<k:nazwisko>Żółw</k:nazwisko>", "<k:nazwisko><OSOBA_1></k:nazwisko>"),
        ("<NAZWISKO>ŻÓŁW</NAZWISKO>", "<NAZWISKO><OSOBA_1></NAZWISKO>"),
        ("<nazwisko>\n  Żółw\n</nazwisko>", "<nazwisko>\n  <OSOBA_1>\n</nazwisko>"),
        (
            '<nazwisko typ="rodowe"><b>Żółw</b></nazwisko>',
            '<nazwisko typ="rodowe"><b><OSOBA_1></b></nazwisko>',
        ),
        ("<nazwisko><![CDATA[Żółw]]></nazwisko>", "<nazwisko><![CDATA[<OSOBA_1>]]></nazwisko>"),
        ("<nazwisko>&nbsp;Żółw&#160;</nazwisko>", "<nazwisko>&nbsp;<OSOBA_1>&#160;</nazwisko>"),
        ("&lt;nazwisko&gt;Żółw&lt;/nazwisko&gt;", "&lt;nazwisko&gt;<OSOBA_1>&lt;/nazwisko&gt;"),
        ("<krs>0000123456</krs>", "<krs><KRS_1></krs>"),
        ("<pesel>99451501236</pesel>", "<pesel><PESEL_1></pesel>"),
        ("<customerCity>Skawina</customerCity>", "<customerCity><MIEJSCE_1></customerCity>"),
        ("<urodzona><data>1985-03-12</data></urodzona>", None),
        ("<dataUrodzenia>1985-03-12</dataUrodzenia>", None),
        ("<haslo>zielony kot</haslo>", "<haslo><SEKRET_1></haslo>"),
        ("<pin>4321</pin>", "<pin><SEKRET_1></pin>"),
        ('<nazwisko value="Żółw"/>', '<nazwisko value="<OSOBA_1>"/>'),
    ],
)
def test_a157_an_element_names_its_value(text, expected):
    if expected is None:
        assert "1985" not in masked(text)
    else:
        assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        '<string name="surname">Nazwisko</string>',
        '<string name="password">Wpisz nowe hasło</string>',
        '<xs:element name="nazwisko" type="xs:string"/>',
        '<xs:element name="nazwisko"><xs:documentation>Rodowe</xs:documentation></xs:element>',
        "<nazwisko/><dzial>Kadry</dzial>",
        "<o><nazwisko/>Kadry</o>",
        '<o><input name="nazwisko">Kadry</o>',
        "&lt;o&gt;&lt;nazwisko/&gt;Kadry&lt;/o&gt;",
        "<b>Hasło:</b> Wpisz je poniżej",
        "<nazwisko></nazwisko><dzial>Kadry</dzial>",
        "<nazwisko><!-- pole --></nazwisko>",
        "List<Nazwisko> Lista = new ArrayList<>();",
        "Map<String, Nazwisko> Mapa",
        "if a<b and nazwisko>c: Pass",
        "<token>Zaloguj</token>",
        '<property name="password" value="${db.password}"/>',
        "<key>CFBundleName</key><string>Aplikacja</string>",
        "<html><head><title>Nazwisko</title></head><body><h1>Kontakt</h1></body></html>",
        '<a href="/haslo">Zmień hasło</a> <a name="miasto">Aktualności</a>',
    ],
)
def test_a157_markup_without_a_value_stays(text):
    assert masked(text) == text


# --- A183: a cell, an attribute, a label or a column of SQL names the value ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("<td>KRS</td><td>0000123456</td>", "<td>KRS</td><td><KRS_1></td>"),
        ("<td>Hasło</td><td>Zima2026!</td>", "<td>Hasło</td><td><SEKRET_1></td>"),
        (
            "<table><tr><th>Nazwisko</th><td>Żółw</td></tr><tr><th>Dział</th><td>Kadry</td></tr>"
            "</table>",
            "<table><tr><th>Nazwisko</th><td><OSOBA_1></td></tr><tr><th>Dział</th><td>Kadry</td>"
            "</tr></table>",
        ),
        (
            "<table><tr><th>Dział</th><th>Nazwisko</th></tr><tr><td>Kadry</td><td>Żółw</td></tr>"
            "<tr><td></td><td>Bździągwa</td></tr></table>",
            "<table><tr><th>Dział</th><th>Nazwisko</th></tr><tr><td>Kadry</td><td><OSOBA_1></td>"
            "</tr><tr><td></td><td><OSOBA_2></td></tr></table>",
        ),
        (
            "<tr><td>Nazwisko<td>Żółw<tr><td>Dział<td>Kadry",
            "<tr><td>Nazwisko<td><OSOBA_1><tr><td>Dział<td>Kadry",
        ),
        (
            "<td><b>Nazwisko:</b></td><td><i>Żółw</i></td>",
            "<td><b>Nazwisko:</b></td><td><i><OSOBA_1></i></td>",
        ),
        ("<dt>Nazwisko</dt><dd>Żółw</dd>", "<dt>Nazwisko</dt><dd><OSOBA_1></dd>"),
        ("<b>Nazwisko:</b> Żółw", "<b>Nazwisko:</b> <OSOBA_1>"),
        ("<b>Nazwisko</b>: Żółw", "<b>Nazwisko</b>: <OSOBA_1>"),
        ("<b>Nazwisko</b>:<i>Żółw</i>", "<b>Nazwisko</b>:<i><OSOBA_1></i>"),
        ('<pole nazwa="nazwisko">Żółw</pole>', '<pole nazwa="nazwisko"><OSOBA_1></pole>'),
        (r"<pole nazwa=\"nazwisko\">Żółw</pole>", r"<pole nazwa=\"nazwisko\"><OSOBA_1></pole>"),
        (
            '<data name="surname"><value>Żółw</value></data>',
            '<data name="surname"><value><OSOBA_1></value></data>',
        ),
        ('<input value="Żółw" name="nazwisko">', '<input value="<OSOBA_1>" name="nazwisko">'),
        (
            '<label>Nazwisko</label><input value="Żółw">',
            '<label>Nazwisko</label><input value="<OSOBA_1>">',
        ),
        ('<add key="password" value="kotek"/>', '<add key="password" value="<SEKRET_1>"/>'),
        (
            "<klucz>nazwisko</klucz><wartosc>Żółw</wartosc>",
            "<klucz>nazwisko</klucz><wartosc><OSOBA_1></wartosc>",
        ),
    ],
)
def test_a183_markup_beside_a_value_names_it(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "INSERT INTO k (dzial, nazwisko) VALUES ('Kadry', 'Żółw');",
            "INSERT INTO k (dzial, nazwisko) VALUES ('Kadry', '<OSOBA_1>');",
        ),
        (
            "insert into `k`(`id`,`nazwisko`) values (1,'Żółw'),\n(2,'Bździągwa')",
            "insert into `k`(`id`,`nazwisko`) values (1,'<OSOBA_1>'),\n(2,'<OSOBA_2>')",
        ),
        (
            "INSERT INTO k (id, od, nazwisko) VALUES (1, TO_DATE('2020-01-01', 'YYYY'), N'Żółw')",
            "INSERT INTO k (id, od, nazwisko) VALUES (1, TO_DATE('2020-01-01', 'YYYY'), "
            "N'<OSOBA_1>')",
        ),
        (
            "INSERT INTO k (krs, haslo) VALUES (123456, 'zielony kot')",
            "INSERT INTO k (krs, haslo) VALUES (<KRS_1>, '<SEKRET_1>')",
        ),
        (
            "INSERT INTO k (uwagi, nazwisko) VALUES ('a, (b', 'O''Hara'::text)",
            "INSERT INTO k (uwagi, nazwisko) VALUES ('a, (b', '<OSOBA_1>'::text)",
        ),
        ("WHERE k.nazwisko LIKE '%Żółw%'", "WHERE k.nazwisko LIKE '%<OSOBA_1>%'"),
        ("WHERE UPPER(nazwisko) LIKE 'ŻÓŁW'", "WHERE UPPER(nazwisko) LIKE '<OSOBA_1>'"),
        ("WHERE nazwisko <> 'Żółw'", "WHERE nazwisko <> '<OSOBA_1>'"),
        (
            "WHERE nazwisko NOT IN ('Żółw', 'Bździągwa')",
            "WHERE nazwisko NOT IN ('<OSOBA_1>', '<OSOBA_2>')",
        ),
    ],
)
def test_a183_a_column_of_sql_names_its_value(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "SELECT imie, nazwisko FROM klienci WHERE id = 3",
        "SELECT * FROM k WHERE nazwisko IS NULL OR nazwisko = ?",
        "INSERT INTO k (imie, nazwisko, haslo) VALUES (?, ?, ?)",
        "INSERT INTO k (imie, nazwisko, haslo) VALUES (%s, %s, %(haslo)s)",
        "INSERT INTO k (nazwisko, haslo) VALUES ('{nazwisko}', '{haslo}')",
        "INSERT INTO k (miasto_id, nazwisko) VALUES (12345, NULL)",
        "INSERT INTO towary (nazwa, cena) VALUES ('Krzesło', 120), ('Stół', 450)",
        "INSERT INTO zuzycie (token) VALUES ('12345678')",
        "WHERE status IN ('Nowy', 'Zamknięty') AND opis LIKE '%Pilne%'",
        "<table><tr><th>Nazwisko</th><th>Stanowisko</th></tr></table>",
        "<td>Hasło</td><td>Opis</td>",
        "<label>Hasło</label><span>Minimum 8 znaków</span>",
        '<label>Nazwisko</label><input type="text" name="nazwisko"><p>Kontakt</p>',
        "<label>Nazwisko</label><button>Wyślij</button>",
        '<label>Miasto</label><select name="miasto"><option value="1">Radom</option></select>',
        '<input name="miasto" type="submit" value="Dalej">',
        "<b>Nazwisko:</b> <i>pole wymagane</i>",
        "<b>Uwaga:</b> Regulamin",
    ],
)
def test_a183_a_page_or_a_query_without_a_value_stays(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    "cell", ["Nazwisko: Żółw", "<b>Nazwisko:</b> Żółw", "<b>Nazwisko</b>: Żółw"]
)
def test_a183_a_label_with_its_value_in_one_cell_names_nothing_in_the_next(cell):
    hidden = masked(f"<td>{cell}</td><td>Kadry</td>")
    assert "Żółw" not in hidden
    assert "<td>Kadry</td>" in hidden


# --- A196: a tag beside a password was taken for it, or for a part of it ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("<b>Hasło:</b> Zima2026!", "<b>Hasło:</b> <SEKRET_1>"),
        ("<b>Hasło:</b>kotek</p>", "<b>Hasło:</b><SEKRET_1></p>"),
        (
            "<p>Hasło: Zima2026!</p><p>Wpisz Zima2026! i zapisz</p>",
            "<p>Hasło: <SEKRET_1></p><p>Wpisz <SEKRET_1> i zapisz</p>",
        ),
        ("Hasło: Zima2026!<br>Login niżej", "Hasło: <SEKRET_1><br>Login niżej"),
        ("Hasło: Zi<ma>2026!", "Hasło: <SEKRET_1>"),
    ],
)
def test_a196_a_tag_is_no_part_of_a_password(text, expected):
    assert masked(text) == expected


# --- time ---


@pytest.mark.parametrize(
    "piece",
    [
        "<a ",
        '<a b="',
        "<nazwisko>",
        "</b>",
        "<td>Nazwisko</td>",
        "<!--",
        "&nbsp;",
        "INSERT INTO k (haslo) VALUES (",
        "('a',",
        "nazwisko IN ('",
        "hasło a ",
        "hasło (",
    ],
)
def test_markup_and_sql_are_read_in_linear_time(piece):
    masked("warm up")
    started = time.perf_counter()
    masked("INSERT INTO k (nazwisko, haslo) VALUES (" + piece * (20_000 // len(piece)))
    assert time.perf_counter() - started < 5
