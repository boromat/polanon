r"""Nowe warianty wejścia dla napraw z R41 (A197, A198, A288, A289), wymyślone w R42.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja6_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed naprawami.
Każda próba kończy się słowem `ok`, `JAWNE`, `NADMIAR` albo `BŁĄD`. Oczekiwania zapisano przed
pierwszym uruchomieniem; same reguły, bez modelu. `A290` i `A291` to zapisy uznane w R41 za
tolerowane: tam `JAWNE` znaczy, że opis nadal jest prawdziwy.
"""

# ruff: noqa: D103, E501

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

sys.path.append(str(Path(__file__).parents[1]))  # za `PYTHONPATH`, który wskazuje badany kod

import weryfikacja2_audytu as w2

from polanon import Anonymizer

ANONYMIZER = w2.ANONYMIZER
PROBY: list[w2.Proba] = []


def tekst(text: str, *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        result = ANONYMIZER.anonymize_sync(text)
        if "&" not in text and Anonymizer.restore(result.anonymized, result.mapping) != text:
            return f"BŁĄD odtworzenie {result.anonymized!r}"
        return w2.ocena(result.anonymized, *jawne)

    return sprawdz


def zostaje(text: str) -> Callable[[], str]:
    def sprawdz() -> str:
        out = ANONYMIZER.anonymize_sync(text).anonymized
        return "ok" if out == text else f"NADMIAR {out!r}"

    return sprawdz


# --- co ma zniknąć -------------------------------------------------------------------------------

for numer, text, *jawne in (
    # (a) element bez zamknięcia
    ("A197a", "<Nazwisko>Żółw", "Żółw"),
    ("A197a", "<NAZWISKO>ŻÓŁW", "ŻÓŁW"),
    ("A197a", "<ns2:nazwisko>Żółw", "Żółw"),
    ("A197a", "<nazwisko >Żółw", "Żółw"),
    ("A197a", '<nazwisko lang="pl">Żółw', "Żółw"),
    ("A197a", "<lastName>Żółw\n<city>Karlino", "Żółw", "Karlino"),
    ("A197a", "<imie>Szczepan<nazwisko>Żółw<miasto>Karlino", "Szczepan", "Żółw", "Karlino"),
    ("A197a", "<osoba><nazwisko>Żółw</osoba>", "Żółw"),
    ("A197a", "- <nazwisko>Żółw", "Żółw"),
    ("A197a", "2026-05-01 INFO <nazwisko>Żółw", "Żółw"),
    ("A197a", "<nazwisko>Żółw<br>", "Żółw"),
    ("A197a", "<nazwisko>Żółw</nazwiska>", "Żółw"),
    ("A197a", "<nazwisko>Żółw-Bździągwa", "Żółw", "Bździągwa"),
    ("A197a", "\u201e<nazwisko>Żółw\u201d", "Żółw"),
    ("A197a", "(<nazwisko>Żółw)", "Żółw"),
    # (b) nazwa w `id`
    ("A197b", '<p id="nazwisko">Żółw</p>', "Żółw"),
    ('A197b', "<span id='nazwisko'>Żółw</span>", "Żółw"),
    ("A197b", '<strong id="user-surname">Żółw</strong>', "Żółw"),
    ("A197b", '<SPAN ID="nazwisko">Żółw</SPAN>', "Żółw"),
    ("A197b", '<li id="nazwisko">Żółw</li>', "Żółw"),
    ("A197b", '<textarea id="nazwisko">Żółw</textarea>', "Żółw"),
    ("A197b", '<span id="ctl00_txtNazwisko">Żółw</span>', "Żółw"),
    ("A197b", '<span class="v" id="nazwisko" title="x">Żółw</span>', "Żółw"),
    ("A197b", '<td class="c" id="miasto">Karlino</td>', "Karlino"),
    ("A197b", '<output id="pesel">50810112354</output>', "50810112354"),
    ("A197b", '<span id="nazwisko">\n  Żółw\n</span>', "Żółw"),
    ("A197b", '&lt;span id="nazwisko"&gt;Żółw&lt;/span&gt;', "Żółw"),
    ("A197b", '<var id="nazwisko">Żółw</var>', "Żółw"),
    ("A197b", '<bdo id="nazwisko">Żółw</bdo>', "Żółw"),
    ("A197b", '<font id="nazwisko">Żółw</font>', "Żółw"),
    ("A197b", '<address id="miasto">Karlino</address>', "Karlino"),
    ("A197b", '<span id="nazwisko">Żółw', "Żółw"),
    # (c) litery jako encje
    ("A197c", "<nazwisko>&#0379;ółw</nazwisko>", "ółw"),
    ("A197c", "<nazwisko>&#x017b;&#xF3;&#x142;w</nazwisko>", "#x142;w"),
    ("A197c", "<nazwisko>&#X17B;ółw</nazwisko>", "ółw"),
    ("A197c", "<nazwisko>&Zdot;&oacute;&lstrok;w</nazwisko>", "lstrok;w"),
    ("A197c", '{"nazwisko": "&#379;ółw"}', "ółw"),
    ("A197c", "Klient: Micha&#322; D&#261;browski", "browski"),
    ("A197c", "Klient: Micha&lstrok; D&aogon;browski", "browski"),
    ("A197c", "nazwisko;miasto\n&#379;ółw;&#346;wiecie", "ółw", "wiecie"),
    ("A197c", "Klient: Micha&#322 D&#261browski", "browski"),
    ("A197c", "Klient: Zo&euml; Kowalska", "Kowalska"),
    # (d) znacznik w napisie JSON
    ("A197d", '{"html":"<p>Nazwisko: <b>Żółw</b></p>"}', "Żółw"),
    ("A197d", '["<b>Nazwisko:</b> Żółw"]', "Żółw"),
    ("A197d", '{"text":"<b>Has\\u0142o:</b> Zima2026!"}', "Zima2026"),
    ("A197d", '{"text":"<b>Nazwisko:<\\/b> Żółw"}', "Żółw"),
    ("A197d", '{"text":"\\u003cb\\u003eNazwisko:\\u003c/b\\u003e Żółw"}', "Żółw"),
    ("A197d", '{"a":{"b":"<td>Nazwisko</td><td>Żółw</td>"}}', "Żółw"),
    ("A197d", '{"text":"<b>Nazwisko:</b>\\nŻółw"}', "Żółw"),
    ("A197d", '{"text":"<b>Hasło:</b> Zima\\"2026!"}', "Zima", "2026"),
    ("A197d", '{\n  "text" : "<strong>Miasto:</strong> Karlino"\n}', "Karlino"),
    # (e) INSERT
    ("A197e", "INSERT INTO k (nazwisko, id, imie) VALUES ('Żółw', 1, 'Szczepan')", "Żółw", "Szczepan"),
    ("A197e", "INSERT INTO k (miasto, haslo, nazwisko) VALUES ('Karlino', 'zielony kot', 'Żółw')", "Karlino", "zielony", "Żółw"),
    ("A197e", "CREATE TABLE k (nazwisko TEXT, id INT);\nINSERT INTO k VALUES ('Żółw', 1);", "Żółw"),
    ("A197e", "INSERT INTO k VALUES (1, 'Żółw');\nCREATE TABLE k (id INT, nazwisko TEXT);", "Żółw"),
    ("A197e", "CREATE TEMPORARY TABLE k (id INT, nazwisko TEXT); INSERT INTO k SELECT 1, 'Żółw'", "Żółw"),
    ("A197e", "CREATE TABLE k (id INT, nazwisko TEXT); REPLACE INTO k VALUES (1, 'Żółw')", "Żółw"),
    ("A197e", "CREATE TABLE k (id INT, nazwisko TEXT); INSERT IGNORE INTO k VALUES (1, 'Żółw')", "Żółw"),
    ("A197e", 'CREATE TABLE "k" ("id" INT, "nazwisko" TEXT); INSERT INTO public."k" VALUES (1, \'Żółw\')', "Żółw"),
    ("A197e", "CREATE TABLE k (id INT, nazwisko TEXT); INSERT INTO k VALUES (1, 'Żółw') ON CONFLICT DO NOTHING", "Żółw"),
    ("A197e", "CREATE TABLE k (id INT, nazwisko TEXT); INSERT INTO k VALUES (DEFAULT, E'Żółw')", "Żółw"),
    ("A197e", "CREATE TABLE k (id INT, nazwisko TEXT); INSERT INTO k VALUES (nextval('s'), 'Żółw')", "Żółw"),
    ("A197e", "CREATE TABLE k (id INT /* nr, kolejny */, nazwisko TEXT); INSERT INTO k VALUES (1, 'Żółw')", "Żółw"),
    ("A197e", "COPY k (id, nazwisko) FROM stdin;\n1\tŻółw\n\\.", "Żółw"),
    ("A197e", "INSERT INTO k VALUES ('Szczepan', 'O''Hara')", "Hara"),
    # (f) alias
    ("A197f", "SELECT 'Żółw' as Nazwisko", "Żółw"),
    ("A197f", "SELECT\n 'Żółw'\n AS nazwisko\nFROM dual", "Żółw"),
    ("A197f", "SELECT DISTINCT 'Żółw' AS last_name", "Żółw"),
    ("A197f", "WITH k AS (SELECT 'Żółw' AS nazwisko) SELECT * FROM k", "Żółw"),
    ("A197f", "SELECT 'Szczepan' AS imie UNION SELECT 'Żółw' AS nazwisko", "Szczepan"),
    ("A197f", "SELECT CAST('Żółw' AS TEXT) AS nazwisko", "Żółw"),
    ("A197f", "SELECT ('Żółw') AS nazwisko", "Żółw"),
    ("A197f", "SELECT 'Żółw' AS 'nazwisko'", "Żółw"),
    ("A197f", "SELECT 'Karlino' AS miasto, 'zielony kot' AS haslo", "Karlino", "zielony"),
    # (g) komórki HTML
    ("A197g", '<tr><td class="a">Szczepan</td><td class="b">Żółw</td></tr>', "Żółw"),
    ("A197g", "<TR><TD>Szczepan</TD><TD>Żółw</TD></TR>", "Żółw"),
    ("A197g", "<tr><td>Szczepan<td>Żółw", "Żółw"),
    ("A197g", "<td>1</td><td>Szczepan</td><td>Żółw</td><td>50810112354</td>", "Żółw"),
    ("A197g", "<tr><td>Szczepan</td><td>&#379;ółw</td></tr>", "ółw"),
    ("A197g", '{"html":"<td>Szczepan</td><td>Żółw</td>"}', "Żółw"),
    ("A197g", "<tr><td>Szczepan</td>\n<td>Żółw</td></tr>\n<tr><td>Anna</td>\n<td>Mak</td></tr>", "Żółw", "Mak"),
    ("A197g", "<tr><td>Szczepan&nbsp;</td><td>&nbsp;Żółw</td></tr>", "Żółw"),
    ("A197g", "<tr><td><a href='/k/1'>Szczepan</a></td><td><a href='/k/1'>Żółw</a></td></tr>", "Żółw"),
    ("A197g", "<tr><td>Szczepan</td><td>ŻÓŁW</td></tr>", "ŻÓŁW"),
    # A198: hasło z jednego słowa
    ("A198", "HASŁO DO KONTA BRZMI: ZIMOWYSEN", "ZIMOWYSEN"),
    ("A198", "Hasło do Wi-Fi brzmi: zimowysen", "zimowysen"),
    ("A198", "Hasło do konta brzmi: \u201ezimowysen\u201d.", "zimowysen"),
    ("A198", "Hasło do konta brzmi: \u201ezimowy sen\u201d.", "zimowy sen"),
    ("A198", "Hasło do konta brzmi: 'zimowy sen'", "zimowy sen"),
    ("A198", "Hasło do konta brzmi: zimowy sen", "zimowy sen"),
    ("A198", "Hasło do konta brzmi: **zimowysen**", "zimowysen"),
    ("A198", "Hasło do konta brzmi: `zimowysen`", "zimowysen"),
    ("A198", "Hasło do konta brzmi: zimowysen!", "zimowysen"),
    ("A198", "Haslo do konta brzmi: zimowysen", "zimowysen"),
    ("A198", "Hasło do konta brzmi: zimowysen i proszę je zmienić", "zimowysen"),
    ("A198", "Hasło do konta brzmi: zimowysen - zmień je", "zimowysen"),
    ("A198", "Hasło do konta brzmi: zimowysen?", "zimowysen"),
    ("A198", "Hasło do konta brzmi: zimowy_sen", "zimowy_sen"),
    ("A198", "Hasło do konta brzmi: zimowy-sen", "zimowy-sen"),
    ("A198", "Hasło do drukarki brzmi: zimowysen", "zimowysen"),
    ("A198", "Hasło do Netfliksa brzmi: zimowysen", "zimowysen"),
    ("A198", "Hasła do konta: zimowysen", "zimowysen"),
    ("A198", "The password for your account is: winterdream", "winterdream"),
    ("A198", '{"text": "Hasło do konta brzmi: zimowysen"}', "zimowysen"),
    ("A198", "<p>Hasło do konta brzmi: zimowysen</p>", "zimowysen"),
    ("A198", "Has&#322;o do konta brzmi: zimowysen", "zimowysen"),
    # A288: encja w środku wartości
    ("A288", "Tel. 601&#32;234&#32;567", "567"),
    ("A288", "Tel. 601&#8239;234&#8239;567", "567"),
    ("A288", "Tel. 601&thinsp;234&thinsp;567", "567"),
    ("A288", "Tel. 601&#45;234&#45;567", "567"),
    ("A288", "Tel. &#43;48 601 234 567", "567"),
    ("A288", "Tel. &plus;48 601 234 567", "567"),
    ("A288", "jan.testowy&commat;example.com", "testowy"),
    ("A288", "jan&period;testowy&#x40;example&period;com", "testowy"),
    ("A288", "jan.testowy&#64example.com", "testowy"),
    ("A288", "PL61&nbsp;1090&nbsp;1014&nbsp;0000&nbsp;0712&nbsp;1981&nbsp;2874", "2874"),
    ("A288", "PESEL:&nbsp;50810112354", "50810112354"),
    ("A288", "ul.&nbsp;Lipowa&nbsp;5, 26-600&nbsp;Radom", "Lipowa", "Radom"),
    ("A288", "Tel. 601&shy;234&shy;567", "567"),
    ("A288", "Tel. 601&ndash;234&ndash;567", "567"),
    # A289: słowo przed hasłem; sprawdza, czy samo hasło znika
    ("A289", "Hasło brzmi następująco: zima#lato", "zima"),
    ("A289", "Hasło jest następujące: Zima2026!", "Zima2026"),
    ("A289", "Hasło brzmi następująco:\nZima2026!", "Zima2026"),
    # tolerowane w R41: tu JAWNE potwierdza opis
    ("A290", '<span class="nazwisko">Żółw</span>', "Żółw"),
    ("A290", "<span id=nazwisko>Żółw</span>", "Żółw"),
    ("A290", '<h2 id="nazwisko">Żółw</h2>', "Żółw"),
    ("A290", "<nazwisko> Żółw", "Żółw"),
    ("A290", "<nazwisko>&amp;#379;ółw</nazwisko>", "ółw"),
    ("A290", "Klient: Anna Wi&#347niewska", "niewska"),
    ("A290", "SELECT UPPER('Żółw') AS nazwisko", "Żółw"),
    ("A290", "SELECT 'Żółw' nazwisko", "Żółw"),
    ("A290", "INSERT INTO k VALUES (1, 'Żółw')", "Żółw"),
    ("A291", "Hasło do portalu to zimowysen", "zimowysen"),
    ("A291", "Password for the portal is winterdream", "winterdream"),
    ("A291", "Hasło do portalu brzmi: zimowysen oraz login anna", "zimowysen"),
    ("A291", "Hasło do portalu brzmi: zimowy sen", "zimowy sen"),
):  # fmt: skip
    PROBY.append((numer, ascii(text)[1:64], tekst(text, *jawne)))

# --- co ma zostać --------------------------------------------------------------------------------

for numer, text in (
    ("A197a", "Wstaw tu <nazwisko> i <imie>."),
    ("A197a", "Map<Miasto>Lista<Nazwisko>Kolejka"),
    ("A197a", "Użycie: program <plik> <miasto>"),
    ("A197a", "<miasto>, dnia <data>"),
    ("A197a", "<p>Regulamin sklepu"),
    ("A197a", "<nazwisko></nazwisko>Regulamin"),
    ("A197b", '<div id="nazwisko"><label>Nazwisko</label><input></div>'),
    ("A197b", '<span id="miasto-opis">Wybierz z listy</span>'),
    ("A197b", '<div id="haslo">Zmień hasło</div>'),
    ("A197b", '<nav id="miasto">Aktualności</nav>'),
    ("A197c", "Zażółć g&#281;śl&#261; ja&#378;ń"),
    ("A197c", "a&#61;1&#38;b&#61;2"),
    ("A197d", '{"text":"<b>Nazwisko:</b> "}'),
    ("A197d", '{"text":"<b>Status:</b> Nowy","kolor":"Zielony"}'),
    ("A197e", "CREATE TABLE k (id INT, nazwisko TEXT, status TEXT); INSERT INTO k VALUES (1, NULL, 'Nowy')"),
    ("A197e", "INSERT INTO kolory VALUES (1, 'Zielony', 'Czerwony')"),
    ("A197f", "SELECT 'Zielony' AS kolor, 5 AS liczba"),
    ("A197f", "SELECT COUNT(*) AS nazwisko_liczba"),
    ("A197g", "<tr><td>Kolor</td><td>Zielony</td></tr>"),
    ("A197g", "<tr><td>Krzesło</td><td>Radom</td></tr>"),
    ("A198", "Hasło do konta brzmi: brak"),
    ("A198", "Hasło do konta: patrz załącznik"),
    ("A198", "Hasło do krzyżówki brzmi: ratownik"),
    ("A198", "Hasło roku w naszym sklepie: oszczędność"),
    ("A198", "Hasło do konta: SMS"),
    ("A198", "Hasło do systemu: jednorazowe"),
    ("A198", "Hasło użytkownika: opcjonalne"),
    ("A198", "Hasło do konta klienta: formularz"),
    ("A198", "Hasło do poczty: kontakt"),
    ("A198", "Password for the account: invalid"),
    ("A198", "Password for admin: none"),
    ("A288", "Rozmiar&nbsp;5&nbsp;x&nbsp;7&nbsp;cm"),
    ("A288", "Strona 1&#47;20, 15&#37; rabatu"),
    ("A289", "Hasło brzmi następująco:"),
):  # fmt: skip
    PROBY.append((numer, "zostaje: " + ascii(text)[1:55], zostaje(text)))


if __name__ == "__main__":
    w2.PROBY[:] = PROBY
    sys.exit(w2.main())
