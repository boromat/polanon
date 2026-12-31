r"""Nowe warianty wejścia dla każdego znaleziska domkniętego w R41-R45, wymyślone w R46.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja7_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed naprawami.
Każda próba kończy się słowem `ok`, `JAWNE`, `NADMIAR` albo `BŁĄD`. Oczekiwania zapisano przed
pierwszym uruchomieniem. Same reguły, bez modelu, poza próbami `A27-ner`.
"""

# ruff: noqa: D103, E501

from __future__ import annotations

import contextlib
import errno
import json
import logging
import os
import sys
import tempfile
import time
from collections.abc import Callable, Iterable
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).parents[1]))  # za `PYTHONPATH`, który wskazuje badany kod

import weryfikacja2_audytu as w2
from weryfikacja6_audytu import tekst, zostaje

from polanon import Anonymizer, default_guards, leaked_tokens, mask_known_values

ANONYMIZER = w2.ANONYMIZER
PROBY: list[w2.Proba] = []
PESEL = "50810112354"
JAN = {"<OSOBA_1>": "Jan Wichrowski"}
KRS = {"<KRS_1>": "0000123456"}
TELEFON = {"<TELEFON_1>": "+48 601 234 567"}
KROTKI = 2270803624  # PESEL 02270803624 bez zera


def proba(numer: str, nazwa: str) -> Callable[[Callable[[], str]], Callable[[], str]]:
    def dodaj(funkcja: Callable[[], str]) -> Callable[[], str]:
        PROBY.append((numer, nazwa, funkcja))
        return funkcja

    return dodaj


# --- teksty, z których dana ma zniknąć -----------------------------------------------------------

UKRYJ: Iterable[tuple[str, ...]] = (
    # A197: znaczniki, JSON, SQL
    ("A197", "<nazwisko\n>Żółw", "Żółw"),
    ("A197", "<dane:Nazwisko xml:lang='pl'>Żółw", "Żółw"),
    ("A197", '<em id="lastName">Żółw</em>', "Żółw"),
    ("A197", '<mark id="klient_nazwisko">Żółw</mark>', "Żółw"),
    ("A197", "<nazwisko>&#x17b;&#243;&#322;w", "ółw", "#322;w"),
    ("A197", '{"tresc":"<i>Miasto:</i> Karlino, <i>Nazwisko:</i> Żółw"}', "Karlino", "Żółw"),
    ("A197", "CREATE TABLE IF NOT EXISTS k (id INT, nazwisko VARCHAR(50) NOT NULL, PRIMARY KEY (id)); INSERT INTO k VALUES (1, 'Żółw'), (2, 'Kos')", "Żółw", "Kos"),
    ("A197", "SELECT 7 AS id, 'Żółw' AS \"nazwisko\", 'Karlino' AS [miasto]", "Żółw", "Karlino"),
    ("A197", "<tr>\n  <td align=left>Szczepan</td>\n  <td align=left><b>Żółw</b></td>\n</tr>", "Żółw"),
    # A198: hasło z jednego słowa
    ("A198", "Hasło do poczty służbowej brzmi: zimowysen.", "zimowysen"),
    ("A198", "Nowe hasło do konta brzmi: Zimowysen", "Zimowysen"),
    ("A198", "Hasło do routera brzmi: zimowysen.\nPozdrawiam", "zimowysen"),
    ("A198", "Hasło startowe do systemu brzmi: „zimowysen”.", "zimowysen"),
    # A288, A295: encje w wartości
    ("A288", "PESEL 508&#49;0112354", PESEL, "0112354"),
    ("A288", "NIP&nbsp;000&#45;012&#45;34&#45;58", "012"),
    ("A288", "Konto: 57&nbsp;9999&nbsp;9999&nbsp;0000&nbsp;0000&nbsp;1234&nbsp;5678", "5678"),
    ("A288", "&#106;an.testowy@example.com", "testowy"),
    ("A295", "Tel. 601&#x2009;234&#x2009;567", "567"),
    ("A295", "Tel. 601&emsp;234&emsp;567", "567"),
    ("A295", "Tel. 601&numsp;234&numsp;567", "567"),
    ("A295", "Tel. 601&#8209;234&#8209;567", "567"),
    ("A295", "Tel. 601&hyphen;234&hyphen;567", "567"),
    ("A295", "Tel. 601&NonBreakingSpace;234&NonBreakingSpace;567", "567"),
    ("A295", "Tel. 601&ZeroWidthSpace;234&ZeroWidthSpace;567", "567"),
    ("A295", "Tel. 601&zwnj;234&zwnj;567", "567"),
    ("A295", "jan&#46;testowy&#64;example&#46;com", "testowy"),
    ("A295", "Tel. &lpar;22&rpar; 601 23 45", "601 23"),
    # A289
    ("A289", "Hasło brzmi tak: Zima2026!", "Zima2026"),
    ("A289", "Hasło jest następujące - Zima2026!", "Zima2026"),
    # A293: COPY
    ("A293", "copy public.k (id, nazwisko, miasto) from STDIN;\n1\tŻółw\tKarlino\n2\t\\N\tRadom\n\\.\n", "Żółw", "Karlino", "Radom"),
    ("A293", 'COPY "public"."k" ("id", "nazwisko") FROM stdin;\r\n1\tŻółw\r\n\\.\r\n', "Żółw"),
    ("A293", "COPY k (id, nazwisko) FROM stdin WITH (FORMAT csv);\n1,Żółw\n2,Kos\n\\.\n", "Żółw", "Kos"),
    ("A293", "\\copy k (id, nazwisko) from stdin\n1\tŻółw\n\\.\n", "Żółw"),
    ("A293", "COPY k (haslo, nazwisko) FROM stdin;\nzimowy sen\tŻółw\n\\.", "zimowy sen", "Żółw"),
    # A294: rzadsze odmiany znaczników i SQL
    ("A294", "[<nazwisko>Żółw]", "Żółw"),
    ("A294", "«<nazwisko>Żółw»", "Żółw"),
    ("A294", "<miasto>Karlino<imie>Szczepan<nazwisko>Żółw", "Karlino", "Szczepan", "Żółw"),
    ("A294", '<cite id="nazwisko">Żółw</cite>', "Żółw"),
    ("A294", "CREATE TABLE k (id INT, -- klucz, główny\n nazwisko TEXT); INSERT INTO k VALUES (1, 'Żółw')", "Żółw"),
    ("A294", "SELECT CONVERT('Żółw', CHAR) AS nazwisko", "Żółw"),
    ("A294", "SELECT CAST('Karlino' AS VARCHAR(30)) AS miasto", "Karlino"),
    # A296, A297: hasło przed myślnikiem i w cudzysłowie
    ("A296", "Hasło do konta brzmi: zimowysen \u2013 zmień je", "zimowysen"),
    ("A296", "Hasło do konta brzmi: zimowysen \u2014 proszę zmienić", "zimowysen"),
    ("A296", "Hasło do skanera brzmi: zimowysen", "zimowysen"),
    ("A297", "Hasło: «zimowy sen»", "zimowy", "sen»"),
    ("A297", "Hasło: \u201czimowy sen\u201d", "zimowy", "sen\u201d"),
    ("A297", "Hasło: \u201dzimowy sen\u201d", "zimowy", "sen\u201d"),
    ("A297", "Hasło do sejfu: \u201ezimowy sen nad morzem\u201d", "zimowy", "morzem"),
    ("A297", '{"haslo": "zimowy sen"}', "zimowy", 'sen"'),
    ("A297", "Password: \u201ewinter dream\u201d", "winter", "dream"),
    # A213: imię będące słowem
    ("A213", "Klient: Maja Żółw-Lis", "Maja", "Żółw", "Lis"),
    ("A213", "Z poważaniem\nRóża Kos", "Kos"),
    ("A213", "Pani Jagoda Wilk", "Wilk"),
    ("A213", "Klient: Kos, Róża", "Kos"),
    ("A213", '{"klient": "Maja Żółw"}', "Żółw"),
    ("A213", "Maja\u00a0Żółw", "Żółw"),
    ("A213", "Klient: Maja M. Żółw", "Żółw"),
    ("A213", "**Maja Żółw**", "Żółw"),
    ("A213", "Zadzwoniła Maja Żółw.", "Maja", "Żółw"),
    # A25, A26, A24: co ma dalej znikać
    ("A25", "Zakupy, 10-200 Karlino", "10-200", "Karlino"),
    ("A25", "adres serwera to 10.0.0.7", "10.0.0.7"),
    ("A25", "ul. Lipowa 5, 50-100 Wrocław", "Lipowa", "50-100"),
    ("A25", "Adres: 30-001 Godziszów 7", "30-001"),
    ("A26", "Paszport: AB1234567, EAN 5901234123457", "AB1234567"),
    ("A26", "karta 4111 1111 1111 1111, SKU AB1234567", "1111"),
    ("A24", "commit 0a1b2c3d4e5f60718293 PESEL 99451501235", "99451501235"),
    ("A24", "0a1b2c3d4e5f60718293_601234567", "601234567"),
    ("A24", "id=0a1b2c3d-0000-4000-8000-0a1b2c3d4e5f;tel=601234567", "601234567"),
    # A20: znaki zapisane kodem
    ("A20", "mailto:jan.testowy%40example.com?subject=Umowa", "testowy"),
    ("A20", "?email=jan%2etestowy%40example%2ecom", "testowy"),
    ("A20", "?email=jan.testowy%2540example.com", "testowy"),
    ("A20", "b'jan.testowy\\x40example.com'", "testowy"),
    ("A20", "?tel=%2B48%20601%20234%20567", "234", "567"),
    ("A20", "?tel=601%2D234%2D567", "234", "567"),
    ("A20", "?tel=601+234+567", "567"),
    ("A20", "/klient/Szczepan%20%C5%BB%C3%B3%C5%82w", "Szczepan", "%82w"),
    ("A20", "?pesel=508%2010%2011%202354", "2354"),
    ("A20", "?q=Szczepan%20Wichrowski&miasto=Karlino", "Wichrowski", "Karlino"),
    ("A20", "jan.testowy=40example.com", "testowy"),
    # A19: litery podobne do łacińskich
    ("A19", "przelew na \u0420L 57 9999 9999 0000 0000 1234 5678", "1234 5678"),
    ("A19", "\u0420\u0415SEL: 50810112354", PESEL),
    ("A19", "dowód \u0410\u0412C412345", "412345"),
    ("A19", "Klient: Szczepan \u0422testowski", "testowski"),
    ("A19", "Klient: J\u0430n W\u0456chr\u043ewski", "chr\u043ewski"),
    ("A19", "Klient: J\u03bfanna Wichr\u03bfwska", "wska"),
    ("A19", "Klient: \uff2a\uff41\uff4e \uff37\uff49\uff43\uff48\uff52\uff4f\uff57\uff53\uff4b\uff49", "\uff57\uff53\uff4b\uff49"),
    ("A19", "h\u0430sło: Zima2026!", "Zima2026"),
    # A200: miasto samo w wierszu
    ("A200", "Miasto Łódź", "Łódź"),
    ("A200", "Miasto Bielsko-Biała", "Bielsko"),
    ("A200", "Miasto Kędzierzyn-Koźle", "Koźle"),
    ("A200", "Miasto  Karlino", "Karlino"),
    ("A200", "Miasto\tKarlino", "Karlino"),
    ("A200", "Imię Szczepan\r\nMiasto Karlino\r\n", "Karlino"),
    ("A200", "- Miasto Karlino", "Karlino"),
    ("A200", "Miejscowość Wąchock", "Wąchock"),
    # A202, A216: daty urodzenia
    ("A202", "urodzeni 12, 14 i 16 maja 1985", "12", "1985"),
    ("A202", "ur. 12 III '85", "12 III"),
    ("A202", "urodzone 1 i 3 września 1985 r.", "1985"),
    ("A202", "bliźnięta urodzone 31 XII 1984 i 1 I 1985", "1984", "1985"),
    ("A202", "ur. 12 maja \u201985 w Radomiu", "12 maja", "\u201985"),
    ("A202", "Data urodzenia: 12 maja 85", "12 maja 85"),
    ("A216", "12 marca 1985 r. urodziła się Anna", "12 marca 1985"),
    ("A216", "1985-03-12 urodzona została Anna", "1985-03-12"),
    ("A216", "On March 12, 1985 she was born", "1985"),
    ("A216", "12.03.1985 przyszedł na świat Jan", "12.03.1985"),
    ("A216", "Jan Nowak, 12.03.1985 (data urodzenia)", "12.03.1985"),
    ("A216", "On 12 March 1985 Anna Nowak-Lis was born", "1985"),
    # A215: nazwisko w SQL, HTML i ozdobionych komórkach
    ("A215", "UPDATE k SET nazwisko = 'Żółw' WHERE id = 3", "Żółw"),
    ("A215", "WHERE nazwisko IN ('Kos', 'Żółw')", "Kos", "Żółw"),
    ("A215", "INSERT INTO k SET id = 7, nazwisko = 'Żółw'", "Żółw"),
    ("A215", "INSERT INTO k (id, nazwisko)\nSELECT 7, 'Żółw'\nWHERE NOT EXISTS (SELECT 1 FROM k)", "Żółw"),
    ("A215", "INSERT INTO k (id, nazwisko) (SELECT 7, 'Żółw')", "Żółw"),
    ("A215", "WHERE nazwisko = SOME(ARRAY['Żółw'])", "Żółw"),
    ("A215", "WHERE k.nazwisko LIKE 'Żółw%'", "Żółw"),
    ("A215", "WHERE lower(nazwisko) = 'żółw'", "żółw"),
    ("A215", "<div>Nazwisko:</div>\n<div>Żółw</div>", "Żółw"),
    ("A215", '<div class="l">Nazwisko</div><div class="r">Żółw</div>', "Żółw"),
    ("A215", "<dl><dt>Nazwisko</dt><dd>Żółw</dd></dl>", "Żółw"),
    ("A215", "<div>Miasto</div><div>Karlino</div>", "Karlino"),
    ("A215", "<label>Nazwisko</label><div>Żółw</div>", "Żółw"),
    ("A215", "| ***Szczepan*** | ***Żółw*** |", "Żółw"),
    ("A215", "| ~~Szczepan~~ | ~~Żółw~~ |", "Żółw"),
    ("A215", "| <b>Szczepan</b> | <b>Żółw</b> |", "Żółw"),
    ("A215", "| Pani Anna | Żółw |", "Żółw"),
    ("A215", "10. Szczepan;Żółw", "Żółw"),
)  # fmt: skip
for numer, text, *jawne in UKRYJ:
    PROBY.append((numer, ascii(text)[1:64], tekst(text, *jawne)))

# --- teksty, które mają zostać -------------------------------------------------------------------

for numer, text in (
    ("A197", "Użyj <Nazwisko, Imię> jako klucza"),
    ("A197", "SELECT 'Nowy' AS status, 'Zielony' AS kolor"),
    ("A198", "Hasło do konta brzmi: niepoprawne"),
    ("A198", "Hasło wydarzenia brzmi: razem"),
    ("A288", "Cena:&nbsp;601&nbsp;zł, 15&#37; rabatu"),
    ("A295", "a&ndash;b, 10&ndash;20&thinsp;cm"),
    ("A293", "COPY k (id, status) FROM stdin;\n1\tNowy\n\\."),
    ("A296", "Hasło do konta brzmi: brak \u2013 ustaw je"),
    ("A213", "Od maja Żółw jest pod ochroną."),
    ("A213", "Róża Kwitnąca, Malina Letnia"),
    ("A25", "Zakres 10-200 szt."),
    ("A25", "od 50-100 pracowników"),
    ("A25", "pompa 20-300 kPa"),
    ("A25", "wersja oprogramowania 1.2.3.4"),
    ("A25", "v1.2.3.4"),
    ("A25", "wysokość x szerokość: 12.345 x 23.456 mm"),
    ("A26", "GTIN: 5901234123457"),
    ("A26", "EAN-13: 5901234123457"),
    ("A26", "Kod towaru AB1234567"),
    ("A26", "kod kreskowy 4006381333931"),
    ("A26", "SKU: ABC412345"),
    ("A24", "sha256:9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"),
    ("A24", "index 83db48f123456789..bf2ef9a987654321 100644"),
    ("A24", "ETag: \"5d41402abc4b2a76b9719d911017c592\""),
    ("A20", "rabat 50%20 sztuk"),
    ("A20", "printf('%20d', n)"),
    ("A20", "https://example.com/a%20b/c%2Fd"),
    ("A19", "\u041f\u0440\u0438\u0432\u0435\u0442, \u043c\u0438\u0440"),
    ("A19", "\u0394T = 5 K, \u03a9 = 3"),
    ("A200", "Miasto Karlino zaprasza"),
    ("A200", "Miasto Rozrywki"),
    ("A202", "urodziny 12 maja 90 zł"),
    ("A216", "12.03.2024 urodził się pomysł"),
    ("A216", "On 12.03.2024 the idea was born"),
    ("A27", "Pan Młody, Pani Młoda i Świadkowie"),
    ("A27", "Pana Zamówienie zostało wysłane"),
    ("A27", "Zakłady Pracy zatrudniają"),
    ("A27", "Statut Spółki z o.o. określa cel"),
    ("A215", "<div>Miasto</div><div>Wybierz</div>"),
    ("A215", "INSERT INTO k (status) SELECT 'Nowy'"),
):  # fmt: skip
    PROBY.append((numer, "zostaje: " + ascii(text)[1:55], zostaje(text)))


# --- A27 ze spaCy --------------------------------------------------------------------------------

_MODEL: list[Anonymizer] = []


def z_modelem(text: str, *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        if not _MODEL:
            _MODEL.append(Anonymizer(default_guards()))
        out = _MODEL[0].anonymize_sync(text).anonymized
        if jawne:
            return w2.ocena(out, *jawne)
        return "ok" if out == text else f"NADMIAR {out!r}"

    return sprawdz


Z_MODELEM = (
    ("Prawo Ohma i zasada Archimedesa będą na sprawdzianie.",),
    ("Francja i Hiszpania podpisały umowę z Polską.",),
    ("Ustawa obowiązuje w Czechach oraz na Słowacji.",),
    ("Pani Młoda rzuca bukiet, a Pan Młody dziękuje gościom.",),
    ("Tomasz Czech mieszka w Radomiu.", "Czech", "Radomiu"),
    ("Pan Grzegorz Młody zapłacił w Niemczech.", "Młody"),
    ("Umowę podpisał Piotr Pitagoras z Lublina.", "Pitagoras", "Lublina"),
    ("Klientka Anna Polska przyjechała z Gdyni.", "Anna Polska", "Gdyni"),
)
for jeden in Z_MODELEM:
    PROBY.append(("A27-ner", ascii(jeden[0])[1:64], z_modelem(*jeden)))


# --- A302: pisownia hasła ------------------------------------------------------------------------


@proba("A302", "hasło zapisane kodem w drugiej turze")
def _() -> str:
    pierwszy = ANONYMIZER.anonymize_sync("hasło: Zima@2026")
    text = "hasło: Zima%402026"
    drugi = ANONYMIZER.anonymize_sync(text, pierwszy.mapping)
    wraca = Anonymizer.restore(drugi.anonymized, drugi.mapping)
    return w2.ocena(drugi.anonymized, "Zima") if wraca == text else f"BŁĄD odtworzenie {wraca!r}"


@proba("A302", "hasło zapisane kodem w napisie JSON obok zwykłego")
def _() -> str:
    text = '{"haslo": "Zima\\u00402026"}\nhasło: Zima@2026'
    wynik = ANONYMIZER.anonymize_sync(text)
    wraca = Anonymizer.restore(wynik.anonymized, wynik.mapping)
    return w2.ocena(wynik.anonymized, "Zima") if wraca == text else f"BŁĄD odtworzenie {wraca!r}"


for znane, wysylane in (
    ("Zima%402026", "Zima@2026"),
    ("Zima@2026", "Zima%402026"),
    ("Zima&#64;2026", "Zima@2026"),
):

    @proba("A302", f"znane {znane}, wychodzi {wysylane}: ostatnia kontrola")
    def _(znane: str = znane, wysylane: str = wysylane) -> str:
        zgloszone = leaked_tokens(f"wpisz {wysylane} w okno", {"<SEKRET_1>": znane})
        return "ok" if zgloszone else f"JAWNE niezgłoszone {wysylane!r}"


# --- A30: wiele osób -----------------------------------------------------------------------------


def _czas(text: str, mapping: dict[str, str] | None = None) -> float:
    start = time.process_time()
    ANONYMIZER.anonymize_sync(text, mapping)
    return time.process_time() - start


def _osoby(ile: int) -> list[str]:
    return [f"{chr(97 + n % 26)}o{chr(97 + n // 26 % 26)}e{chr(97 + n // 676)}" for n in range(ile)]


for nazwa, wiersz in (
    ("nazwiska dwuczłonowe", "Anna Wich{0}owska-Test{0}owska i Test{0}owska"),
    ("odmiana nazwiska", "Jan Wich{0}owski, dla Wich{0}owskiego i z Wich{0}owskim"),
    ("adresy e-mail", "jan.wich{0}owski@example.com, wich{0}owski"),
    ("firmy", "Wich{0} Sp. z o.o. i Wich{0}"),
):

    @proba("A30", f"czas przy 300 i 1200 wierszach: {nazwa}")
    def _(wiersz: str = wiersz) -> str:
        maly, duzy = ("\n".join(wiersz.format(o) for o in _osoby(n)) for n in (300, 1200))
        a, b = min(_czas(maly), _czas(maly)), _czas(duzy)
        return "ok" if b < 9 * a else f"BŁĄD wzrost {b / a:.1f} razy ({a:.2f} -> {b:.2f} s)"


# --- A298: długie ciągi odstępów -----------------------------------------------------------------

for etykieta in (
    "birthdate(])'='A-b",
    "hasłem to",
    "zawartego we Ż",
    "ur. w",
    "Miasto",
    "12.03.1985",
    "KRS nr",
    "SKU",
    "wymiary",
):
    for odstep, opis in (("\t", "tabulatory"), ("\u00a0", "nbsp"), (" \n", "spacje i wiersze")):

        @proba("A298", f"{etykieta!r} i 6 KB: {opis}")
        def _(etykieta: str = etykieta, odstep: str = odstep) -> str:
            _czas("a")
            t = _czas(etykieta + odstep * (6000 // len(odstep)) + "x")
            return "ok" if t < 0.5 else f"BŁĄD {t:.2f} s"


# --- A36: złe typy -------------------------------------------------------------------------------


def odmowa(wywolanie: Callable[[], Any]) -> Callable[[], str]:
    def sprawdz() -> str:
        try:
            wynik = wywolanie()
        except (TypeError, ValueError) as error:
            if type(error).__name__ == "TypeError" and "Wichrowski" not in str(error):
                return "ok"
            return f"BŁĄD {type(error).__name__}: {error}"
        except Exception as error:
            return f"BŁĄD {type(error).__name__}: {error}"
        return f"BŁĄD przyjęte: {str(wynik)[:60]!r}"

    return sprawdz


for nazwa, wywolanie in (
    ("restore: krotka jako mapping", lambda: ANONYMIZER.restore("<OSOBA_1>", ("<OSOBA_1>", "Wichrowski"))),
    ("mask_known_values: Decimal jako wartość", lambda: mask_known_values("a", {"<OSOBA_1>": Decimal(5)})),
    ("anonymize_sync: lista jako wartość", lambda: ANONYMIZER.anonymize_sync("a", {"<OSOBA_1>": ["Wichrowski"]})),
    ("turn: known z listą w środku", lambda: ANONYMIZER.turn(known=[["Wichrowski"]])),
    ("anonymize_sync: tekst None", lambda: ANONYMIZER.anonymize_sync(None)),
    ("anonymize_sync: tekst w bajtach", lambda: ANONYMIZER.anonymize_sync(b"Wichrowski")),
    ("restore: tekst None", lambda: ANONYMIZER.restore(None, {})),
):  # fmt: skip
    PROBY.append(("A36", nazwa, odmowa(wywolanie)))


# --- A63, A214: ostatnia kontrola ----------------------------------------------------------------


def zglasza(numer: str, payload: Any, mapping: dict[str, str], opis: str = "") -> None:
    def sprawdz() -> str:
        return "ok" if leaked_tokens(payload, mapping) else "JAWNE niezgłoszone"

    PROBY.append((numer, "kontrola: " + (opis or ascii(payload)[:52]), sprawdz))


zglasza("A63", '[{"a": {"osoba": "Jan Wichrowski", "osoba": null}}]', JAN)
zglasza("A63", '{"x": "{\\"osoba\\": \\"Jan Wichrowski\\", \\"osoba\\": 1}"}', JAN)
zglasza("A63", b"\xef\xbb\xbf" + json.dumps({"a": "Jan Wichrowski"}).encode(), JAN)
zglasza("A63", {"Jan Wichrowski": 1}, JAN)
zglasza("A63", '{"Jan Wichrowski": 1, "Jan Wichrowski": 2}', JAN)
zglasza("A63", {"name": "Jan Wichrowski"}, JAN)
zglasza("A63", {"name": "WICHROWSKI"}, JAN)
zglasza("A63", {"name": "Wichrowskiego"}, JAN)
zglasza("A63", {"a": {"b": ({"Jan Wichrowski"},)}}, JAN)
zglasza("A63", {"a": "Jan Wichrowski"}.values(), JAN, "dict.values()")
zglasza("A63", {"tel": Decimal(601234567)}, TELEFON, "Decimal")
zglasza("A214", "numer KRS 123456", KRS)
zglasza("A214", "KRS nr: 123456", KRS)
zglasza("A214", "KRS=123456", KRS)
zglasza("A214", "KRS 000 012 34 56", KRS)
zglasza("A214", "KRS 0000 123 456", KRS)
zglasza("A214", {"numerKRS": "123456"}, KRS)
zglasza("A214", {"krs": ["123456"]}, KRS)
zglasza("A214", "Wichrowski.Jan", JAN)
zglasza("A214", "WICHROWSKI_JAN", JAN)
zglasza("A214", "wichrowski.j", JAN)
zglasza("A214", "wichrowski-j85@firma.example", JAN)
zglasza("A214", "601-234/567", TELEFON)
zglasza("A214", "(601) 234-567", TELEFON)
zglasza("A214", "0048 601/234/567", TELEFON)
zglasza("A214", "601\u2013234\u2013567", TELEFON)
zglasza("A214", "601_234_567", TELEFON)


# --- A199: PESEL bez zera jako liczba ------------------------------------------------------------

for opis, dane in (
    ("w liście w słowniku", {"osoby": [{"id": 7, "nr": KROTKI}]}),
    ("Decimal", {"osoba": Decimal(KROTKI)}),
    ("krotka", (KROTKI,)),
    ("napis JSON", {"wynik": json.dumps({"osoba": KROTKI})}),
    ("napis JSON z .0", {"wynik": f'{{"osoba": {KROTKI}.0}}'}),
    ("klucz słownika", {KROTKI: "x"}),
):

    @proba("A199", opis)
    def _(dane: Any = dane) -> str:
        return w2.ocena(str(ANONYMIZER.turn().mask_data(dane)), str(KROTKI))


# --- A201, A217: formuły -------------------------------------------------------------------------


def formula(code: str, *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        from openpyxl import Workbook, load_workbook

        from polanon.docs import mask_file

        with tempfile.TemporaryDirectory() as katalog:
            book = Workbook()
            book.active["A1"] = code
            book.save(Path(katalog, "a.xlsx"))
            mask_file(Path(katalog, "a.xlsx"), Path(katalog, "b.xlsx"), ANONYMIZER)
            return w2.ocena(str(load_workbook(Path(katalog, "b.xlsx")).active["A1"].value), *jawne)

    return sprawdz


for numer, code, *jawne in (
    ("A201", '="ABC"&412345', "412345"),
    ("A201", '=CONCATENATE("ABC","412345")', "412345"),
    ("A201", '=TEXTJOIN("",TRUE,"Jan Kowal","ski")', "Kowal", "ski"),
    ("A201", '="Szczepan "&"Wichrow"&"skiego"', "Wichrow", "skiego"),
    ("A201", '="Jan K"&"owalski"', "owalski"),
    ("A201", '="PL"&"57999999990000000012345678"', "12345678"),
    ("A201", '="PL57"&"9999"&"9999"&"0000"&"0000"&"1234"&"5678"', "5678"),
    ("A201", '="50810"&"112354"', "112354"),
    ("A217", '=SUBSTITUTE("508.101.12354",".","")', "12354"),
    ("A217", '=SUBSTITUTE("50810112354 ", " ", "")', "12354"),
    ("A217", '=TRIM("  508101")&"12354"', "508101", "12354"),
    ("A217", '="Jan"&CHAR(32)&"Kowalski"', "Kowalski"),
    ("A217", '="jan.testowy"&CHAR(64)&"example.com"', "testowy"),
    ("A217", '=UPPER("szczepan wichrowski")', "wichrowski"),
    ("A217", '=LOWER("SZCZEPAN WICHROWSKI")', "WICHROWSKI"),
    ("A217", '=HYPERLINK("mailto:"&SUBSTITUTE("jan.testowy#example.com","#","@"),"x")', "testowy"),
    ("A217", '="508"&UNICHAR(45)&"101"&UNICHAR(45)&"12354"', "12354"),
):
    PROBY.append((numer, code[:64], formula(code, *jawne)))


# --- A05, A06, A07 -------------------------------------------------------------------------------


@proba("A05", "mask_file PDF-a, który nie jest PDF-em, zostawia poziom loggera")
def _() -> str:
    from polanon.docs import mask_file

    logger = logging.getLogger("pypdf")
    logger.setLevel(logging.INFO)
    with tempfile.TemporaryDirectory() as katalog:
        Path(katalog, "a.pdf").write_bytes(b"%PDF-1.4\nzepsuty")
        with contextlib.suppress(Exception):  # liczy się poziom loggera, nie rodzaj odmowy
            mask_file(Path(katalog, "a.pdf"), Path(katalog, "b.txt"), ANONYMIZER)
    return "ok" if logger.level == logging.INFO else f"BŁĄD poziom {logger.level}"


@proba("A06", "przerwany zapis przez dowiązanie symboliczne")
def _() -> str:
    from polanon import _private_file

    with tempfile.TemporaryDirectory() as katalog:
        cel, link = Path(katalog, "cel.json"), Path(katalog, "m.json")
        cel.write_text("poprzednie", encoding="utf-8")
        link.symlink_to(cel)

        def pelny(*_: Any) -> None:
            raise OSError(errno.ENOSPC, "pełny dysk")

        prawdziwy, os.fsync = os.fsync, pelny
        try:
            _private_file.write_private(link, "nowe")
        except OSError:
            pass
        finally:
            os.fsync = prawdziwy
        zostalo = cel.read_text(encoding="utf-8")
    return "ok" if zostalo == "poprzednie" else f"BŁĄD zostało {zostalo!r}"


for dlugosc in (100, 245, 255):

    @proba("A06", f"nazwa pliku z {dlugosc} znaków")
    def _(dlugosc: int = dlugosc) -> str:
        from polanon._private_file import write_private

        with tempfile.TemporaryDirectory() as katalog:
            plik = Path(katalog, "m" * (dlugosc - 5) + ".json")
            try:
                write_private(plik, "mapa")
                write_private(plik, "nowa mapa")
            except OSError as error:
                return f"BŁĄD {errno.errorcode.get(error.errno or 0)}"
            return "ok" if plik.read_text(encoding="utf-8") == "nowa mapa" else "BŁĄD treść"


@proba("A07", "każdy pakiet importowany w całej bibliotece jest w pyproject.toml")
def _() -> str:
    import ast
    import tomllib

    import polanon

    paczka = Path(polanon.__file__).parent
    projekt = tomllib.loads((paczka.parent / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    wymagane = [
        *projekt.get("dependencies", []),
        *(w for e in projekt["optional-dependencies"].values() for w in e),
    ]
    znane = {
        "".join(c if c.isalnum() or c in "-_." else " " for c in w)
        .split()[0]
        .lower()
        .replace("_", "-")
        for w in wymagane
    }
    # Dwa do jednorazowego eksportu FastPDN (komentarz przy `arbiter`), numpy instaluje onnxruntime.
    znane |= {"torch", "transformers", "numpy"}
    inne = {
        "docx": "python-docx",
        "PIL": "pillow",
        "haystack": "haystack-ai",
        "sklearn": "scikit-learn",
    }
    brak = set()
    for plik in paczka.rglob("*.py"):
        for wezel in ast.walk(ast.parse(plik.read_text(encoding="utf-8"))):
            nazwy = (
                [a.name for a in wezel.names]
                if isinstance(wezel, ast.Import)
                else [wezel.module or ""]
                if isinstance(wezel, ast.ImportFrom) and not wezel.level
                else []
            )
            for nazwa in (
                {n.partition(".")[0] for n in nazwy} - set(sys.stdlib_module_names) - {"polanon"}
            ):
                if inne.get(nazwa, nazwa).lower().replace("_", "-") not in znane:
                    brak.add(nazwa)
    return "ok" if not brak else f"BŁĄD bez deklaracji: {sorted(brak)}"


# --- A105: wspólne mapowanie plików --------------------------------------------------------------


@proba("A105", "DOCX, XLSX i CSV w jednym wywołaniu: jedna osoba, jeden token")
def _() -> str:
    from docx import Document
    from openpyxl import Workbook

    from polanon.docs import extract_text, mask_files

    with tempfile.TemporaryDirectory() as katalog:
        d = Path(katalog)
        dokument = Document()
        dokument.add_paragraph("Podpisał Jan Kowalski.")
        dokument.save(str(d / "a.docx"))
        book = Workbook()
        book.active.append(["Anna Nowak"])
        book.active.append(["Jan Kowalski"])
        book.save(d / "b.xlsx")
        (d / "c.csv").write_text("osoba\nEwa Lis\nJan Kowalski\n", encoding="utf-8")
        mapping = mask_files([d / "a.docx", d / "b.xlsx", d / "c.csv"], d / "razem", ANONYMIZER)
        kopie = [extract_text(d / "razem" / n) for n in ("a.docx", "b.xlsx", "c.csv")]
        token = next(t for t, v in mapping.items() if v == "Jan Kowalski")
        if not all(token in kopia for kopia in kopie):
            return f"BŁĄD różne tokeny {kopie}"
        return w2.ocena(" ".join(kopie), "Kowalski", "Nowak", "Lis")


if __name__ == "__main__":
    w2.PROBY[:] = PROBY
    sys.exit(w2.main())
