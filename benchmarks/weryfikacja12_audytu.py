r"""Nowe warianty wejścia dla napraw z R88 (A417, A418), wymyślone w R89.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja12_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed naprawami.
Każda próba kończy się słowem `ok`, `JAWNE`, `NADMIAR` albo `BŁĄD`. Oczekiwania zapisano przed
pierwszym uruchomieniem, ale po przeczytaniu kodu napraw, więc to nie jest ślepa próba. Zapisów
opisanych w R88 jako świadomie jawne (`klient 88140`, samo `name`, A426) tu nie ma. Same reguły.
"""

# ruff: noqa: E501, S608

from __future__ import annotations

import weryfikacja2_audytu as w2
from weryfikacja10_audytu import _arkusz, _bramka, _haystack, _tura, _word, tekst, zostaje

OS = "Bożydar Krzemionkowicz"
OS2 = "Ludomiła Wątłuszek"

UKRYJ = (
    # A417: w zdaniu
    ("A417", "Dzwonił klient 77310-452 w sprawie faktury.", "77310-452"),
    ("A417", "KLIENT 77310-452 ZGŁASZA AWARIĘ", "77310-452"),
    ("A417", "Rozmowa z klientem 77310-452.", "77310-452"),
    ("A417", "Proszę oddzwonić do klientki 77310-452!", "77310-452"),
    ("A417", "abonentowi 77310452 wysłano SMS", "77310452"),
    ("A417", "pacjentka KR-771034, oddział 3", "771034"),
    ("A417", "Pacjenta KR/771034 przyjęto rano", "771034"),
    ("A417", "klient\u00a077310-452 pyta", "77310-452"),
    ("A417", "klient 77310\u2013452 pyta", "77310", "452"),
    ("A417", "Mój nr klienta 5 118 204 36", "5 118", "204 36"),
    ("A417", "numer abonenta: 5 118 204 36.", "5 118", "204 36"),
    ("A417", "Numer umowy: 5 118 204 36", "5 118", "204 36"),
    ("A417", "polisa OCP/0091822/A wygasa", "0091822"),
    ("A417", "Polisę na życie i zdrowie ZZ/0091822/B opłacono", "0091822"),
    ("A417", "polisą majątkową MJ-0091822", "0091822"),
    ("A417", "umowy zlecenia (ZL/2023/0771)", "ZL/2023/0771"),
    ("A417", "umową najmu lokalu (nr NAJ/2023/0771)", "NAJ/2023/0771"),
    ("A417", "nr szkody (wasz: 0091-AC-771204)", "0091-AC-771204"),
    ("A417", "Numer klienta (mój: 7710-4412)", "7710-4412"),
    ("A417", "nr polisy (pana: 7710-4412-09)", "7710-4412-09"),
    ("A417", "pacjent o numerze kartoteki KR-77103", "KR-77103"),
    ("A417", "o numerze karty pacjenta KR-77103", "KR-77103"),
    # A417: pola i kolumny
    ("A417", '{"klient": "KR/771034"}', "771034"),
    ("A417", '{"abonent": 77103452}', "77103452"),
    ("A417", '{"polisa": 77103452}', "77103452"),
    ("A417", '{"kundin": {"id": "KD-771034"}}', "771034"),
    ("A417", '{"patienten": [{"id": 77103452}]}', "77103452"),
    ("A417", "klient: 77310-452\nstatus: nowy", "77310-452"),
    ("A417", "<klient>77310-452</klient>", "77310-452"),
    ("A417", "klient;kwota\n77310-452;15\n77310-453;20", "77310-452", "77310-453"),
    ("A417", "Lp.\tUmowa\tKwota\n1\tNAJ/2023/0771\t15", "NAJ/2023/0771"),
    ("A417", "| Numer karty | Wynik |\n|---|---|\n| 771034 | 2,1 |", "771034"),
    ("A417", "nr karty bibliotecznej;tytuł\n771034;Lalka", "771034"),
    ("A417", "INSERT INTO w (klient, kwota) VALUES ('77310-452', 15)", "77310-452"),
    # A418
    ("A418", f"Osoba;Kwota\r\n{OS};15\r\n{OS2};20", OS, OS2),
    ("A418", f'"osoba","kwota"\n"{OS}","15"', OS),
    ("A418", f"OSOBA\tKWOTA\n{OS}\t15", OS),
    ("A418", f"osoba: {OS}\nkwota: 15", OS),
    ("A418", f"- pracownik: {OS2}", OS2),
    ("A418", f"<pracownik>{OS}</pracownik>", OS),
    ("A418", f"<table><tr><th>Pracownik</th><th>Etat</th></tr><tr><td>{OS}</td><td>1</td></tr></table>", OS),
    ("A418", f"INSERT INTO g (pracownik, etat) VALUES ('{OS}', 1)", OS),
    ("A418", f'{{"osobaKontaktowa": "{OS}"}}', OS),
    ("A418", f'{{"osoba_upoważniona": "{OS2}"}}', OS2),
    ("A418", f'{{"uczennica": "{OS2}"}}', OS2),
    ("A418", f'{{"mitarbeiter": "{OS}"}}', OS),
    ("A418", f'{{"subscriber": "{OS}"}}', OS),
    ("A418", '{"klient": "Bożydar Jan Krzemionkowicz"}', "Krzemionkowicz"),
    ("A418", '{"osoba": "KRZEMIONKOWICZ BOŻYDAR"}', "KRZEMIONKOWICZ"),
    ("A418", '{"pracownik": "Krzemionkowicz-Wątły Ludomiła"}', "Krzemionkowicz"),
    ("A418", '{"klient": "inż. Bożydar Krzemionkowicz"}', "Krzemionkowicz"),
    ("A418", '{"klient": "Krzemionkowicz, Bożydar"}', "Krzemionkowicz"),
    ("A418", f'{{"employees": [{{"name": "{OS}"}}, {{"name": "{OS2}"}}]}}', OS, OS2),
    ("A418", f'{{"pacjent": {{"adres": {{"x": 1}}, "name": "{OS}"}}}}', OS),
    ("A418", f"Pracownik;Uwagi\n{OS};obecny\n\nPodpisano: {OS}", OS),
)  # fmt: skip

ZOSTAW = (
    ("A417", "klient 2019-2023 i klient 1000-2000 zł"),
    ("A417", "Klient 5 118 zł nadpłaty"),
    ("A417", "klient 4000000 PLN obrotu"),
    ("A417", "pacjent 120/80 mmHg"),
    ("A417", "klient 14:30, pacjent 15:45"),
    ("A417", "Klient HTTP-20451 zgłasza błąd"),
    ("A417", "polisa AC/OC/NNW od 1 stycznia"),
    ("A417", "polisa EN/60364-4 nie istnieje"),
    ("A417", "umowa (2023/2024) i umowa (RODO/2016/679)"),
    ("A417", "umowę (zał. 12045) podpisano"),
    ("A417", "Numer klienta (nasz system: SAP)"),
    ("A417", "Klienci 7 041 883 osób"),
    ("A417", '{"klient": 2026}'),
    ("A417", '{"klient": "v2.14.88120"}'),
    ("A417", '{"polisa": "OC/AC"}'),
    ("A417", '{"umowa": true, "klient": null}'),
    ("A417", '{"klient_api": "88140-519"}'),
    ("A417", '{"klient_http": 88120034}'),
    ("A417", '{"produkt": {"id": 88120034}}'),
    ("A417", '{"umowa": "podpisana 2026-12-03"}'),
    ("A418", "osoba;kwota\nRazem;35\nBrak danych;0"),
    ("A418", "Pracownik;Etat\nNowy Pracownik;1"),
    ("A418", '{"osoba": "osoba kontaktowa"}'),
    ("A418", '{"osoba": "Osoba Trzecia"}'),
    ("A418", '{"klient": "Klient Biznesowy"}'),
    ("A418", '{"klient": "Mozilla Thunderbird"}'),
    ("A418", '{"klient": "Dział Kadr"}'),
    ("A418", '{"pracownik": "Kierownik Budowy"}'),
    ("A418", '{"pracownik": "Główny Księgowy"}'),
    ("A418", '{"pracownik": "wszyscy pracownicy"}'),
    ("A418", '{"student": "Studia Dzienne"}'),
    ("A418", '{"person": "First Person"}'),
    ("A418", '{"employee": "Sales Manager"}'),
    ("A418", '{"customer": "New Customer"}'),
    ("A418", '{"tool": {"name": "Eksport Danych"}}'),
    ("A418", '{"customer": {"product": {"name": "Rower Górski"}}}'),
    ("A418", '{"osobowosc": "Typ Introwertyczny"}'),
)

PROBY = [
    (numer, text.replace("\n", "\\n")[:64], tekst(text, *jawne)) for numer, text, *jawne in UKRYJ
]
PROBY.extend(
    (numer, "zostaje: " + text.replace("\n", "\\n")[:55], zostaje(text)) for numer, text in ZOSTAW
)
PROBY.extend(
    (
        ("A417", "tura: numer z kreską pod klient", _tura({"klient": "77310-452"}, "77310-452")),
        ("A417", "tura: liczba pod abonent", _tura({"abonent": 77103452}, "77103452")),
        ("A417", "tura: id w liście kunden", _tura({"kunden": [{"id": 77103452}]}, "77103452")),
        ("A417", "tura: numer w zdaniu", _tura({"opis": "klient 77310-452 pyta"}, "77310-452")),
        ("A417", "tura: krótka liczba zostaje", _tura({"klient": 412}, zostaje="412")),
        ("A417", "bramka: zdanie", _bramka("Polisa na życie ZZ/0091822/B", "0091822")),
        ("A417", "XLSX: kolumna Nr karty", _arkusz([["Badanie", "Nr karty"], ["TSH", "771034"]], "771034")),
        ("A417", "XLSX: liczba w kolumnie Klient", _arkusz([["Klient", "Kwota"], [77103452, 15]], "77103452")),
        ("A417", "DOCX: kolumna Polisa", _word("klient 77310-452", [["Polisa", "Kwota"], ["ZZ/0091822/B", "15"]], "0091822", "77310-452")),
        ("A417", "Haystack: meta", _haystack({"klient": "77310-452"}, "77310-452")),
        ("A418", "tura: osoba", _tura({"osoba": OS, "kwota": 15}, OS)),
        ("A418", "tura: lista osób", _tura({"pracownik": [OS, OS2]}, OS, OS2)),
        ("A418", "tura: name klienta", _tura({"klient": {"name": OS, "plan": {"name": "Rower Górski"}}}, OS, zostaje="Rower Górski")),
        ("A418", "tura: CSV w tekście", _tura({"wynik": f"osoba;kwota\n{OS};15"}, OS)),
        ("A418", "bramka: CSV", _bramka(f"osoba;kwota\n{OS};15", OS)),
        ("A418", "bramka: JSON", _bramka(f'{{"customer": {{"name": "{OS}"}}}}', OS)),
        ("A418", "XLSX: kolumna Pracownik", _arkusz([["Pracownik", "Etat"], [OS, 1], [OS2, 1]], OS, OS2)),
        ("A418", "DOCX: kolumna Osoba", _word("Lista", [["Osoba", "Kwota"], [OS, "15"]], OS)),
        ("A418", "Haystack: meta", _haystack({"osoba": OS}, OS)),
    )
)  # fmt: skip


if __name__ == "__main__":
    w2.PROBY[:] = PROBY
    raise SystemExit(w2.main())
