r"""Nowe warianty wejścia dla każdego znaleziska domkniętego w R24-R27 i R35, wymyślone w R28.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja4_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed naprawami.
Każda próba kończy się słowem `ok`, `JAWNE`, `NADMIAR` albo `BŁĄD`. A203-A211 to znaleziska tej rundy.
"""

# ruff: noqa: D103, E501, RUF001, S311

from __future__ import annotations

import asyncio
import gzip
import html
import json
import random
import sys
import tempfile
import urllib.parse
import warnings
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).parents[1]))  # za `PYTHONPATH`, który wskazuje badany kod

import httpx
import weryfikacja2_audytu as w2

from polanon import MaskedTurn, MaskingUnavailableError, leaked_tokens
from polanon.docs import mask_file

ANONYMIZER = w2.ANONYMIZER
MAPA = {
    "<OSOBA_1>": "Jan Wichrowski", "<TELEFON_1>": "+48 601 234 567", "<NIP_1>": "PL5260000005",
    "<IBAN_1>": "PL61 1090 1014 0000 0712 1981 2874", "<PESEL_1>": "02270803624",
    "<DATA_URODZENIA_1>": "12.03.1985", "<KOD_POCZTOWY_1>": "26-600", "<KRS_1>": "0000123456",
}  # fmt: skip
#: Klucz ze znakami, które JSON, adres i HTML zapisują inaczej.
KLUCZ = "sk-op/erator+atrapa=0123456789"
PROBY: list[w2.Proba] = []


def proba(numer: str, nazwa: str) -> Callable[[Callable[[], str]], Callable[[], str]]:
    def dodaj(funkcja: Callable[[], str]) -> Callable[[], str]:
        PROBY.append((numer, nazwa, funkcja))
        return funkcja

    return dodaj


def tak(warunek: Any, opis: Any = "") -> str:
    return "ok" if warunek else f"BŁĄD {opis}"


def tekst(text: str, *jawne: str) -> Callable[[], str]:
    return lambda: w2.ocena(ANONYMIZER.anonymize_sync(text).anonymized, *jawne)


def zostaje(text: str) -> Callable[[], str]:
    def sprawdz() -> str:
        out = ANONYMIZER.anonymize_sync(text).anonymized
        return "ok" if out == text else f"NADMIAR {out!r}"

    return sprawdz


# --- tekst ---------------------------------------------------------------------------------------

for numer, text, *jawne in (
    ('A155', 'Szczepan | Żółw', 'Żółw'),
    ('A155', '\t1\tSzczepan\tŻółw\t+48 601 234 567', 'Żółw'),
    ('A155', '| **Szczepan** | **Żółw** |', 'Żółw'),
    ('A155', '| Szczepan | Żółw-Wichura |', 'Wichura'),
    ('A155', "'Szczepan';'Żółw';600", 'Żółw'),
    ('A155', '| dr Szczepan | Żółw |', 'Żółw'),
    ('A155', '- Szczepan;Żółw', 'Żółw'),
    ('A155', '| 7 | Żółw | Szczepan | Kadry |', 'Żółw'),
    ('A155', 'Szczepan;Żółw;szczepan@poczta.example', 'Żółw'),
    ('A155', '| Szczepan | ŻÓŁW |', 'ŻÓŁW'),
    ('A155', '| Szczepan  |  Żółw  | 12.03.2024 |', 'Żółw'),
    ('A156', 'W dniu 12-03-1985 r. urodził się Jan Nowak', '1985'),
    ('A156', '1985-03-12 urodziła się Anna', '1985'),
    ('A156', '12.03.1985 r. – urodził się Jan', '1985'),
    ('A156', 'Dnia 12 marca 1985 r. w Szpitalu Miejskim urodził się Jan', '1985'),
    ('A156', '12.03.1985 r. urodziłem się w Radomiu', '1985'),
    ('A156', '12.03.1985 r. na świat przyszła Anna', '1985'),
    ('A156', '12.03.1985 – dzień urodzin Jana', '1985'),
    ('A156', '12/03/1985 urodził się mój syn', '1985'),
    ('A156', 'To 12.03.1985 r. urodził się mój syn', '1985'),
    ('A156', '12.03.1985 r. urodzony został Jan', '1985'),
    ('A156', '12.03.1985 r. urodziła się nam córka', '1985'),
    ('A156', 'On 12 March 1985 Jan Nowak was born', '1985'),
    ('A156', '12.03.1985 – data urodzenia klienta', '1985'),
    ('A156', '12.03.1985 (ur.)', '1985'),
    ('A182', 'urodzeni 12.03.1985 r., 14.05.1987 r. i 1.02.1990 r.', '1985', '1987', '1990'),
    ('A182', 'ur. 12.03.1985 oraz 14.05.1987 r.', '1985', '1987'),
    ('A182', 'urodzeni: Anna – 12.03.1985, Jan – 14.05.1987', '1985', '1987'),
    ('A182', 'Data urodzenia:\n• 12.03.1985\n• 14.05.1987', '1985', '1987'),
    ('A182', 'Data urodzenia:\n12.03.1985\n14.05.1987', '1985', '1987'),
    ('A182', 'urodzeni 12.03.1985 a także 14.05.1987', '1985', '1987'),
    ('A182', 'urodzeni 12.03.1985 / 14.05.1987', '1985', '1987'),
    ('A182', 'urodzeni 12.03.1985 & 14.05.1987', '1985', '1987'),
    ('A182', 'Daty urodzenia dzieci: 12.03.1985, 14.05.1987', '1985', '1987'),
    ('A182', 'Data urodzenia:\na) 12.03.1985\nb) 14.05.1987', '1985', '1987'),
    ('A182', 'Daty urodzenia (dzieci): 12.03.1985; 14.05.1987', '1985', '1987'),
    ('A182', 'Bliźnięta urodzone 12.03.1985 r. oraz 13.03.1985 r. w Radomiu', '12.03', '13.03'),
    ('A182', 'DATY URODZENIA:\n1) 12.03.1985\n2) 14.05.1987\n3) 1.02.1990', '1985', '1987', '1990'),
    ('A182', 'urodzeni 12.03.1985\ni 14.05.1987', '1985', '1987'),
    ('A184', 'Podpisała Anna Cicha. Umowę wysłano Cichej.', 'Cichej'),
    ('A184', 'ANEKS DLA MARKA ORŁA', 'ORŁA'),
    ('A184', 'PEŁNOMOCNICTWO DLA MARKA WĘŻA', 'WĘŻA'),
    ('A184', 'Klient: Adam Gołąb. Rodzina Gołębiów czeka.', 'Gołębiów'),
    ('A184', 'Klient: Jan Zając. Byłem u Zająców.', 'Zająców'),
    ('A184', 'Klient: Anna Nowicka. List do Nowickich.', 'Nowickich'),
    ('A184', 'Klient: Anna Sowa. Kolacja u Sowów.', 'Sowów'),
    ('A184', 'Klient: Jan Dąb. Umowa z Dębami.', 'Dębami'),
    ('A184', 'Klient: Anna Gorzka. Pismo dla Gorzkiej.', 'Gorzkiej'),
    ('A184', 'Podpisała Anna Sucha. Rozmawiałem z Suchą.', 'Suchą'),
    ('A184', 'OŚWIADCZENIE MARKA ŻÓŁWIA', 'ŻÓŁWIA'),
    ('A184', 'Klient: Szczepan Wąż. Państwo Wężowie dzwonili.', 'Wężowie'),
    ('A184', 'Klient: Marek Lis. Zadzwoń do Lisów.', 'Lisów'),
    ('A157', '<ns2:Nazwisko xsi:type="xsd:string">Żółw</ns2:Nazwisko>', 'Żółw'),
    ('A157', '<osoba nazwisko="Żółw" imie="Szczepan"/>', 'Żółw'),
    ('A157', '<nazwiskoRodowe>Żółw</nazwiskoRodowe>', 'Żółw'),
    ('A157', '<nazwisko_panienskie>Żółw</nazwisko_panienskie>', 'Żółw'),
    ('A157', '<lastName>Żółw</lastName >', 'Żółw'),
    ('A157', '<pesel>2270803624</pesel>', '2270803624'),
    ('A157', '<nazwisko>Żółw<br/></nazwisko>', 'Żółw'),
    ('A157', '<nazwisko>Żółw<!-- x --></nazwisko>', 'Żółw'),
    ('A157', '<osoba><imie>Szczepan</imie><nazwisko>Żółw</nazwisko></osoba>', 'Żółw'),
    ('A157', '&lt;pole nazwa="nazwisko"&gt;Żółw&lt;/pole&gt;', 'Żółw'),
    ('A157', '\\\\u003cnazwisko\\\\u003eŻółw\\\\u003c/nazwisko\\\\u003e', 'Żółw'),
    ('A157', '<miasto>Karlino</miasto>', 'Karlino'),
    ('A157', '<nr-dowodu>ABC412345</nr-dowodu>', '412345'),
    ('A157', '<nazwisko>Żółw Wichura</nazwisko>', 'Żółw', 'Wichura'),
    ('A157', '<nazwisko\n>Żółw</nazwisko\n>', 'Żółw'),
    ('A183', '<field name="nazwisko"><![CDATA[Żółw]]></field>', 'Żółw'),
    ('A183', '<entry key="nazwisko">Żółw</entry>', 'Żółw'),
    ('A183', '<entry><key>nazwisko</key><value>Żółw</value></entry>', 'Żółw'),
    ('A183', "<param name='nazwisko' value='Żółw'>", 'Żółw'),
    ('A183', '<td data-label="Nazwisko">Żółw</td>', 'Żółw'),
    ('A183', '<span class="label">Nazwisko:</span> <span class="value">Żółw</span>', 'Żółw'),
    ('A183', '<li><strong>Nazwisko:</strong> Żółw</li>', 'Żółw'),
    ('A183', '<p>Nazwisko:<br>Żółw</p>', 'Żółw'),
    ('A183', '<tr><th scope="row">Nazwisko</th><td><a href="/k/7">Żółw</a></td></tr>', 'Żółw'),
    ('A183', '<tr><td>Nazwisko</td><td>:</td><td>Żółw</td></tr>', 'Żółw'),
    ('A183', '<tr><td>Nazwisko *</td><td>Żółw</td></tr>', 'Żółw'),
    ('A183', '<div>Nazwisko</div><div>Żółw</div>', 'Żółw'),
    ('A183', '<textarea name="nazwisko">Żółw</textarea>', 'Żółw'),
    ('A183', '<thead><tr><th>Imię</th><th>Nazwisko</th></tr></thead><tbody><tr><td>Szczepan</td><td>Żółw</td></tr></tbody>', 'Żółw'),
    ('A183', "UPDATE k SET nazwisko='Żółw' WHERE id=3", 'Żółw'),
    ('A183', "UPDATE k SET dzial='Kadry', nazwisko = N'Żółw' WHERE id=3", 'Żółw'),
    ('A183', "UPDATE k SET haslo = 'zielony kot'", 'zielony'),
    ('A183', 'INSERT INTO k (nazwisko) VALUES ("Żółw")', 'Żółw'),
    ('A183', 'INSERT INTO "k" ("id", "nazwisko") VALUES (1, E\'Żółw\')', 'Żółw'),
    ('A183', "REPLACE INTO k (id, nazwisko) VALUES (1, 'Żółw')", 'Żółw'),
    ('A183', "INSERT INTO k (nazwisko) SELECT 'Żółw'", 'Żółw'),
    ('A183', "INSERT INTO k (id, nazwisko) VALUE (1, 'Żółw')", 'Żółw'),
    ('A183', "INSERT k (id, nazwisko) VALUES (1, 'Żółw')", 'Żółw'),
    ('A183', "INSERT INTO [dbo].[k] ([id], [nazwisko]) VALUES (1, N'Żółw')", 'Żółw'),
    ('A183', "INSERT INTO k (id, nazwisko) VALUES\n-- wiersz 1\n(1, 'Żółw')", 'Żółw'),
    ('A183', "INSERT INTO k (id, nazwisko) VALUES (1 /* id */, 'Żółw')", 'Żółw'),
    ('A183', "INSERT INTO k (id, nazwisko) VALUES (1, 'Szczygieł'),\n-- drugi\n(2, 'Żółw')", 'Żółw'),
    ('A183', "WHERE nazwisko ILIKE 'Żółw%'", 'Żółw'),
    ('A183', "WHERE lower(k.nazwisko) = lower('Żółw')", 'Żółw'),
    ('A183', "WHERE nazwisko = ANY(ARRAY['Żółw'])", 'Żółw'),
    ('A183', "WHERE 'Żółw' = nazwisko", 'Żółw'),
    ('A183', 'WHERE "nazwisko"=\'Żółw\'', 'Żółw'),
    ('A183', 'WHERE pesel = 2270803624', '2270803624'),
    ('A183', 'WHERE pesel IN (2270803624, 210112016)', '2270803624', '210112016'),
    ('A183', 'INSERT INTO k (id, pesel) VALUES (1, 2270803624)', '2270803624'),
    ('A183', 'COPY k (id, nazwisko) FROM stdin;\n1\tŻółw\n\\\\.', 'Żółw'),
    ('A185', 'Hasło do Twojego konta w serwisie to: Zima2026!', 'Zima2026'),
    ('A185', 'Hasło tymczasowe do konta – Zima2026!', 'Zima2026'),
    ('A185', 'Twoje nowe hasło do konta brzmi „Zima2026!”', 'Zima2026'),
    ('A185', 'Hasło do konta jest następujące: Zima2026!', 'Zima2026'),
    ('A185', 'Hasło (jednorazowe) brzmi: Zima2026!', 'Zima2026'),
    ('A185', 'Hasło dla pani Anny z działu kadr to Zima2026!', 'Zima2026'),
    ('A185', 'Hasłem do sieci Wi-Fi jest Zima2026!', 'Zima2026'),
    ('A185', 'HASŁO TYMCZASOWE DO KONTA BRZMI: ZIMA2026!', 'ZIMA2026'),
    ('A185', 'Hasło do konta zresetowaliśmy na Zima2026!', 'Zima2026'),
    ('A185', 'Kod dostępu do panelu klienta to: 48Kx92z', '48Kx92z'),
    ('A185', 'Hasło do konta:\nZima2026!', 'Zima2026'),
    ('A185', 'Hasło tymczasowe do konta brzmi:\nZima2026!', 'Zima2026'),
    ('A185', 'Hasło do konta o numerze 12 to Zima2026!', 'Zima2026'),
    ('A185', 'PIN do karty to 4321', '4321'),
    ('A185', 'PIN tymczasowy do karty brzmi: 4321', '4321'),
    ('A185', 'Hasła do konta: Zima2026!', 'Zima2026'),
    ('A185', 'Login: szczepan, hasło do panelu: Zima2026!', 'Zima2026'),
    ('A185', 'The temporary password for your account is Zima2026!', 'Zima2026'),
    ('A185', 'Pani hasło do konta zostało ustawione na: Zima2026!', 'Zima2026'),
    ('A196', '<strong>Hasło</strong>: Zima2026!</li>', 'Zima2026'),
    ('A196', '<td>Hasło: Zima2026!</td>', 'Zima2026'),
    ('A196', 'Hasło: Zima2026!&lt;/p&gt;', 'Zima2026'),
    ('A196', '<b>Hasło:&nbsp;</b>Zima2026!', 'Zima2026'),
    ('A196', '<b>Hasło: </b><code>Zima2026!</code>', 'Zima2026'),
    ('A196', '<b>Hasło tymczasowe:</b> Zima2026!', 'Zima2026'),
    ('A196', '<p><b>Password:</b> Zima2026!</p>', 'Zima2026'),
    ('A196', '<b>PIN:</b> 4321', '4321'),
    ('A196', '**Hasło:** Zima2026!', 'Zima2026'),
    ('A165', 'PESEL-u 2270803624', '2270803624'),
    ('A165', 'PESEL (klienta): 2270803624', '2270803624'),
    ('A165', 'PESEL = 2270803624', '2270803624'),
    ('A165', 'PESEL nr 2270803624', '2270803624'),
    ('A165', 'PESEL: 2270803624.0', '2270803624'),
    ('A165', 'Pesele: 2270803624, 210112016', '2270803624', '210112016'),
    ('A165', 'numerPesel: 2270803624', '2270803624'),
    ('A165', "{'pesel': '210112016'}", '210112016'),
    ('A165', '<b>PESEL:</b> 210112016', '210112016'),
    ('A165', '<td>PESEL</td><td>210112016</td>', '210112016'),
    ('A165', 'PESEL klienta to 210112016', '210112016'),
    ('A165', 'PESEL,Kwota\n210112016,100', '210112016'),
    ('A165', 'PESEL "210112016"', '210112016'),
    ('A165', '**PESEL:** 210112016', '210112016'),
    ('A165', 'PESEL: 2.270803624E+09', '270803624'),
    ('A165', 'pesel => 210112016', '210112016'),
    ('A158', '- Miasto Radom', 'Radom'),
    ('A158', 'Miasto\tRadom', 'Radom'),
    ('A158', 'Miejscowość Radom\nUlica Lipowa 5', 'Radom'),
    ('A158', '1. Miasto Radom', 'Radom'),
    ('A158', 'Miasto – Radom', 'Radom'),
    ('A158', 'Miasto Kraków\nKod pocztowy 30-001', 'Kraków'),
    ('A158', 'Miasto zamieszkania Radom', 'Radom'),
    ('A158', 'Miejsce ur. Radom', 'Radom'),
    ('A158', 'Kod 26-600 | Miasto Radom ', 'Radom'),
    ('A158', 'Ulica Lipowa 5\nMiasto  Radom  \nTelefon 601 234 567', 'Radom'),
    ('A158', 'Miejsce zamieszkania Radom', 'Radom'),
    ('A158', '* Miasto Radom', 'Radom'),
    ('A158', 'Miasto Gdynia, ulica Lipowa 5', 'Gdynia'),
    ('A193', 'urodzeni 12 maja oraz 14 czerwca 1985 r.', '1985', '12', '14'),
    ('A193', 'Dzieci urodzone 12. i 14. maja 1985', '1985', '12'),
    ('A193', 'urodzeni w dniach 12 i 14 maja 1985 r.', '1985', '12'),
    ('A193', 'Daty urodzenia: 12 i 14 maja 1985, 3 lipca 1987', '1985', '12', '1987'),
    ('A193', 'urodzeni 12 i 14 maja 1985 oraz 3 i 5 lipca 1987', '1985', '1987', '12'),
    ('A193', '<dataUrodzenia>12 i 14 maja 1985</dataUrodzenia>', '1985'),
    ('A195', 'Klient: Adam Sokół. Poinformowaliśmy Sokołów o zmianie.', 'Sokołów'),
    ('A195', 'Klient: Adam Wąż. Powiadomiono Wężów o terminie.', 'Wężów'),
    ('A195', 'Klient: Jan Zając. Nie zastano Zająców.', 'Zająców'),
    ('A195', 'Klient: Adam Sokół. Przeprosiłem Sokołów za opóźnienie.', 'Sokołów'),
    ("A203", "**Hasło:** Zima2026!", "Zima2026"),
    ("A203", "- **PIN**: `4321`", "4321"),
    ("A203", "**Data urodzenia:** 12.03.1985", "1985"),
    ("A203", "**Nazwisko:** Żółw", "Żółw"),
    ("A203", "**Miasto:** Radom", "Radom"),
    ("A203", "**Hasło: Zima2026!** Potem Zima2026! dalej", "Zima2026"),
    ("A203", "Hasło to `Zima2026!`, potem Zima2026! dalej", "Zima2026"),
    ("A208", "- Ulica Lipowa 5\n- Miasto Radom", "Radom"),
    ("A208", "Miejsce ur.: Radom", "Radom"),
    ("A204", "Klient: Marek Żółw", "Żółw"),
    ("A204", "Mikołaj Kozioł podpisał umowę.", "Kozioł"),
    ("A213", "Klient: Maja Żółw", "Żółw"),
):  # fmt: skip
    PROBY.append((numer, ascii(text)[1:64], tekst(text, *jawne)))

for numer, text in (
    ("A156", "12.03.2024 na świat przyszło 15 dzieci"),
    ("A156", "Umowa z 12.03.2024 r. – urodził się pomysł"),
    ("A158", "Partnerzy:\n- Gmina Karlino\n- Miasto Radom\n- Powiat Lipski"),
    ("A182", "Data umowy:\na) 12.03.2024\nb) 14.05.2024"),
    ("A183", "&lt;pole nazwa=\"dzial\"&gt;Kadry&lt;/pole&gt;"),
    ("A183", "INSERT INTO towary (nazwa) VALUE ('Krzesło')"),
    ("A185", "Hasło wygasa za 14 dni: 2026-05-31"),
    ("A185", "Hasło zmieniliśmy na stronie głównej"),
    ("A193", "Punkt 12. i 14. maja 2024 bez zmian"),
    ("A203", "**Uwaga:** 12 osób"),
    ("A203", "def f(*args, **kwargs): return 2**3"),
    ("A204", "MAREK ODZIEŻOWYCH i nowych marek Kozioł"),
):  # fmt: skip
    PROBY.append((numer, "zostaje: " + ascii(text)[1:55], zostaje(text)))


@proba("A155", "miasto obok imienia zostaje")
def miasto() -> str:
    out = ANONYMIZER.anonymize_sync("| Szczepan | Skierniewice |").anonymized
    return "ok" if "Skierniewice" in out else f"NADMIAR {out!r}"


# --- tokeny, kontrola i tura: R26 i R27 ----------------------------------------------------------

for zapis in (
    "<OSOBA:1>", "<OSOBA _1>", "<OSOBA nr: 1>", "<OSOBA №1>", "<OSOBA=1>", "<OSOBA-1>", "<OSOBIE_1>",
    "<OSOBOM_1>", "<KOD POCZTOWY nr 1>", "<TELEFONU_1>", "</OSOBA_1>", "<DATY URODZENIA 1>",
):  # fmt: skip

    @proba("A186", f"token zapisany jako {zapis}")
    def przekrecony(zapis: str = zapis) -> str:
        tura, a = MaskedTurn(ANONYMIZER, mapping=MAPA), f"Pan {zapis} prosi."
        wrocil = any(wartosc in tura.restore(a) for wartosc in MAPA.values())
        return tak(wrocil or tura.unknown_tokens(a), "cisza")


for zapis in (
    "601.234.567", "601 23 45 67", "601/234/567", "pl61109010140000071219812874", "PL 526-000-00-05",
    "jan_wichrowski", "JAN.WICHROWSKI@X.EXAMPLE", "wichrowski.jan@x.example", "22708-03624", "KRS 123456",
):  # fmt: skip

    @proba("A187", f"kontrola a maskowanie: {zapis}")
    def zgodnosc(zapis: str = zapis) -> str:
        s = f"Notatka: {zapis} jest."
        wynik = ANONYMIZER.anonymize_sync(s, MAPA)
        if leaked_tokens(wynik.anonymized, wynik.mapping):
            return "BŁĄD kontrola odrzuca zamaskowany tekst"
        return tak(leaked_tokens(s, MAPA), "kontrola nie zgłasza")


@proba("A188", "24 zdrobnienia i wołacze znanej osoby")
def zdrobnienia() -> str:
    alarm = [
        (kto, jak)
        for kto, jak in (
            ("Jan", "Jasiu"), ("Anna", "Aniu"), ("Małgorzata", "Gosiu"), ("Aleksandra", "Olu"),
            ("Zofia", "Zosiu"), ("Magdalena", "Magdo"), ("Wojciech", "Wojtku"), ("Krzysztof", "Krzysiu"),
            ("Stanisław", "Staszku"), ("Barbara", "Basiu"), ("Tadeusz", "Tadziu"), ("Grzegorz", "Grzesiu"),
            ("Maria", "Marysiu"), ("Joanna", "Asiu"), ("Ewa", "Ewuniu"), ("Andrzej", "Andrzejku"),
            ("Józef", "Józku"), ("Elżbieta", "Elu"), ("Jakub", "Kubo"), ("Paweł", "Pawełku"),
            ("Zbigniew", "Zbyszku"), ("Jerzy", "Jurku"), ("Kazimierz", "Kaziu"), ("Bartłomiej", "Bartku"),
        )
        if not ANONYMIZER.sweep(f"{jak}, proszę o kontakt", {"<OSOBA_1>": f"{kto} Nowak"}).is_clean
    ]  # fmt: skip
    return tak(not alarm, alarm)


@proba("A192", "za długa liczba w liście i z default")
def dlugie() -> str:
    for wartosc, default in (([[10**5000]], None), ({"x": object()}, lambda _: 10**5000)):
        try:
            MaskedTurn(ANONYMIZER).mask_data(wartosc, default=default)
        except MaskingUnavailableError:
            continue
        except ValueError as e:
            return f"BŁĄD {type(e).__name__}"
        return "BŁĄD bez odmowy"
    return "ok"


@proba("A212", "JSON w bloku tekstowym wyniku narzędzia, z BOM i bez")
def bom() -> str:
    for tresc in (
        '[{"nip": 5260000005}]',
        '\ufeff[{"nip": 5260000005}]',
        '\ufeff\ufeff{"nip": 5260000005}',
    ):
        blok = {
            "type": "tool_result",
            "tool_use_id": "1",
            "content": [{"type": "text", "text": tresc}],
        }
        out = MaskedTurn(ANONYMIZER).mask_messages([{"role": "user", "content": [blok]}])
        text = out[0]["content"][0]["content"][0]["text"]
        try:
            json.loads(text)
        except ValueError:
            return f"BŁĄD niepoprawny JSON {text!a}"
        if "5260000005" in text:
            return f"JAWNE {text!a}"
    return "ok"


@proba("A192", "tablica po BOM i dwa BOM w treści narzędzia")
def bom_w_tresci() -> str:
    for tresc in ('\ufeff[{"nip": 5260000005}]', '\ufeff\ufeff{"nip": 5260000005}'):
        out = MaskedTurn(ANONYMIZER).mask_messages([{"role": "tool", "content": tresc}])
        json.loads(out[0]["content"])
        if "5260000005" in out[0]["content"]:
            return f"JAWNE {out!a}"
    return "ok"


@proba("A162", "1500 losowych tekstów, mapa w losowej kolejności")
def drugi_raz() -> str:
    los = random.Random(28)
    osoby = [
        "Anna Nowak", "ANNY NOWAK", "ANNĄ NOWAK", "Nowak", "Janem Kowalskim", "KOWALSKI JAN", "Kowalskiego",
        "Janowi Nowakowi", "Nowaka", "Adam Kozioł", "KOZŁA", "Kozłowi", "Anna Biała", "Białej",
        "ANNY BIAŁEJ", "Anna Biała-Nowak",
    ]  # fmt: skip
    inne = 0
    for _ in range(1500):
        t = ". ".join(los.choices(osoby, k=los.randint(2, 6))) + "."
        raz = ANONYMIZER.anonymize_sync(t)
        mapa = list(raz.mapping.items())
        los.shuffle(mapa)
        inne += ANONYMIZER.anonymize_sync(t, dict(mapa)).anonymized != raz.anonymized
    return tak(not inne, f"{inne} z 1500")


# --- plik klucza, bramka, formuły: R27 -----------------------------------------------------------


def ostrzega(haslo: str) -> bool:
    from polanon.keyfile import save_mapping

    with tempfile.TemporaryDirectory() as folder, warnings.catch_warnings(record=True) as lista:
        warnings.simplefilter("always")
        save_mapping({"<OSOBA_1>": "x"}, Path(folder, "k"), haslo)
    return bool(lista)


for haslo in (
    "qwerty123456", "1q2w3e4r5t6y", "!QAZ2wsx#EDC", "Polska2026!!", "abc123abc123", "Passw0rd!Passw0rd!",
    "p@$$w0rd1234", "MojeHaslo123", "ytrewq654321", "Warszawa2026",
):  # fmt: skip
    PROBY.append(
        ("A191", f"słabe hasło {haslo}", lambda h=haslo: tak(ostrzega(h), "bez ostrzeżenia"))
    )
PROBY.append(("A191", "mocne hasło bez ostrzeżenia", lambda: tak(not ostrzega("mGp4!vRz8qLt"))))

SSE = {"content-type": "text/event-stream"}
ADRES = urllib.parse.quote(KLUCZ, safe="")
UNICODE = "".join(f"\\u{ord(znak):04x}" for znak in KLUCZ)


def klucz(
    odpowiedz: Callable[[], httpx.Response], *zapisy: str, **zadanie: Any
) -> Callable[[], str]:
    def sprawdz() -> str:
        body = {"model": "m", "messages": [{"role": "user", "content": "x"}], **zadanie}
        bramka = w2.bramka(lambda _: odpowiedz(), upstream_key=KLUCZ)
        _, naglowki, tresc = asyncio.run(
            w2.wywolaj(bramka, "POST", "/v1/chat/completions", body=body)
        )
        return w2.ocena(str(naglowki) + tresc.decode("utf-8", "replace"), KLUCZ, *zapisy)

    return sprawdz


def zdarzenie(text: str) -> Callable[[], str]:
    return klucz(
        lambda: httpx.Response(200, headers=SSE, content=f"{text}\n\n".encode()),
        ADRES, UNICODE, stream=True,
    )  # fmt: skip


W_JSONIE = KLUCZ.replace("/", "\\/")
ENCJE = KLUCZ.replace("/", "&#47;").replace("+", "&#43;").replace("=", "&#x3D;")
PROBY += [
    ("A189", "klucz jako nazwa pola", klucz(lambda: httpx.Response(200, json={KLUCZ: 1}))),
    ("A189", "odpowiedź spakowana gzipem", klucz(lambda: httpx.Response(200, content=gzip.compress(json.dumps({"d": KLUCZ}).encode()), headers={"content-encoding": "gzip", "content-type": "application/json"}))),
    ("A189", "komentarz w strumieniu", zdarzenie(f": {KLUCZ}")),
    ("A189", "pole id zdarzenia", zdarzenie(f"id: {KLUCZ}\ndata: {{}}")),
    ("A189", "adres w zdarzeniu", zdarzenie(f'data: {{"d": "{ADRES}"}}')),
    ("A189", "zapis \\u w zdarzeniu", zdarzenie(f'data: {{"d": "{UNICODE}"}}')),
    ("A189", "nagłówek x-request-id", klucz(lambda: httpx.Response(200, json={}, headers={"x-request-id": KLUCZ}))),
    ("A189", "JSON w JSON-ie z \\/", klucz(lambda: httpx.Response(200, json={"d": f'{{"k":"{W_JSONIE}"}}'}), "sk-op")),
    ("A189", "encje HTML w stronie błędu", klucz(lambda: httpx.Response(502, text=f"<p>{ENCJE}</p>"), "sk-op")),
]  # fmt: skip


def formula(kod: str, jawne: str, gdzie: str = "komórka") -> Callable[[], str]:
    def sprawdz() -> str:
        from openpyxl import Workbook
        from openpyxl.formatting.rule import FormulaRule
        from openpyxl.workbook.defined_name import DefinedName
        from openpyxl.worksheet.datavalidation import DataValidation

        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder, "a.xlsx"), Path(folder, "b.xlsx")
            book = Workbook()
            sheet = book.active
            if gdzie == "nazwa":
                book.defined_names["x"] = DefinedName("x", attr_text=kod[1:])
            elif gdzie == "formatowanie":
                sheet.conditional_formatting.add("A1:A5", FormulaRule(formula=[kod[1:]]))
            elif gdzie == "sprawdzanie":
                rule = DataValidation(type="custom", formula1=kod[1:])
                rule.add("A1")
                sheet.add_data_validation(rule)
            else:
                sheet["A1"], sheet["A2"] = "Data urodzenia", kod
            book.save(str(a))
            mask_file(a, b, ANONYMIZER)
            with zipfile.ZipFile(b) as archive:
                out = "".join(
                    archive.read(n).decode() for n in archive.namelist() if n.endswith(".xml")
                )
        return w2.ocena(html.unescape(out), jawne)

    return sprawdz


NUMER = '"508"&"101"&"12354"'
PROBY += [
    ("A190", "nazwa zdefiniowana", formula(f"={NUMER}", '"12354"', "nazwa")),
    ("A190", "formatowanie warunkowe", formula(f"=A1={NUMER}", '"12354"', "formatowanie")),
    ("A190", "sprawdzanie danych", formula(f"=A1={NUMER}", '"12354"', "sprawdzanie")),
    ("A190", "nawiasy", formula('="508"&("101"&"12354")', '"12354"')),
    ("A190", "wewnątrz IF", formula(f"=IF(A1={NUMER},1,0)", '"12354"')),
    ("A190", "e-mail w HYPERLINK", formula('=HYPERLINK("mailto:"&"jan.wichrowski"&"@poczta.example")', "wichrowski")),
    ("A190", "data pod nagłówkiem", formula('="12"&".03."&"1985"', "1985")),
    ("A190", "NIP z myślnikami", formula('="526"&"-000-"&"00-05"', "00-05")),
    ("A190", "SUBSTITUTE", formula('=SUBSTITUTE("508-101-12354","-","")', "12354")),
]  # fmt: skip


if __name__ == "__main__":
    w2.PROBY[:] = PROBY
    w2.LIMIT_S = 60
    sys.exit(w2.main())
