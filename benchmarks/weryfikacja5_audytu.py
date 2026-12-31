r"""Nowe warianty wejścia dla ulepszeń z R29, R30, R31 i R33, wymyślone w R34.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja5_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed zmianami.
Każda próba kończy się słowem `ok`, `JAWNE`, `NADMIAR` albo `BŁĄD`. Oczekiwania zapisano przed
pierwszym uruchomieniem; same reguły, bez modelu, poza próbami A168.
"""

# ruff: noqa: D102, D103, E501, RUF001, S311

from __future__ import annotations

import copy
import pickle
import random
import re
import sys
import threading
import time
import warnings
from collections.abc import Callable
from pathlib import Path
from types import MappingProxyType
from typing import Any

sys.path.append(str(Path(__file__).parents[1]))  # za `PYTHONPATH`, który wskazuje badany kod

import weryfikacja2_audytu as w2

import polanon
from polanon import (
    Anonymizer,
    InMemoryMappingStore,
    Pseudonyms,
    default_guards,
    leaked_tokens,
)

ANONYMIZER = w2.ANONYMIZER
PROBY: list[w2.Proba] = []


def tekst(text: str, *jawne: str) -> Callable[[], str]:
    return lambda: w2.ocena(ANONYMIZER.anonymize_sync(text).anonymized, *jawne)


def zostaje(text: str) -> Callable[[], str]:
    def sprawdz() -> str:
        out = ANONYMIZER.anonymize_sync(text).anonymized
        return "ok" if out == text else f"NADMIAR {out!r}"

    return sprawdz


# --- R30: co ma zniknąć --------------------------------------------------------------------------

for numer, text, *jawne in (
    # A222: numery po etykiecie
    ("A222", "Umowa numer: 77/2024/ABC", "77/2024"),
    ("A222", "umowa nr: ZX-2024-118822", "118822"),
    ("A222", "Nr umowy – 4471229018", "4471229018"),
    ("A222", "**Nr umowy:** 4471229018", "4471229018"),
    ("A222", "| Nr umowy | 4471229018 |", "4471229018"),
    ("A222", "Nr umowy:\n4471229018", "4471229018"),
    ("A222", "Nr umowy;Nr klienta\n4471229018;88120034", "4471229018", "88120034"),
    ("A222", "umowa kredytowa nr 4471229018", "4471229018"),
    ("A222", "umowa zlecenia nr 118/2024/ZL", "118/2024"),
    ("A222", "umowa o świadczenie usług telekomunikacyjnych nr 4471229018", "4471229018"),
    ("A222", "umowy nr 4471229018 oraz 4471229019", "4471229018", "4471229019"),
    ("A222", "polisa mieszkaniowa seria AB numer 1200456", "1200456"),
    ("A222", "Polisa: 1200456789", "1200456789"),
    ("A222", "Numer polisy to 1200456789.", "1200456789"),
    ("A222", "Moja umowa ma numer 4471229018", "4471229018"),
    ("A222", "Nr klienta: 881 200 34", "881 200", "34"),
    ("A222", "Numer klienta - 88120034", "88120034"),
    ("A222", "nr. klienta 88120034", "88120034"),
    ("A222", "ID klienta 88120034", "88120034"),
    ("A222", "Klient (nr 88120034) prosi", "88120034"),
    ("A222", "Mój numer klienta to 88120034", "88120034"),
    ("A222", "NUMER KLIENTA: 88120034", "88120034"),
    ("A222", "kod klienta: 88120034", "88120034"),
    ("A222", "Numer abonenta: 88120034", "88120034"),
    ("A222", "nr ubezpieczenia 88120034", "88120034"),
    ("A222", "Numer szkody 2025/771/204", "771/204"),
    ("A222", "Customer number is 88120034", "88120034"),
    ("A222", "Account number: 88120034", "88120034"),
    ("A222", "Kundennr. 4471220", "4471220"),
    ("A222", "Kunden Nr: 4471220", "4471220"),
    ("A222", "dowód rejestracyjny: DR/BAK 1234567", "1234567"),
    ("A222", "dow. rej. BAK1234567", "1234567"),
    ("A222", "karta pobytu RT 7654321", "7654321"),
    ("A222", "Lekarz z nr PWZ: 7120045", "7120045"),
    ("A222", "nr prawa wyk. zawodu 7120045", "7120045"),
    ("A222", "Legitymacja emeryta nr 551734", "551734"),
    # A223 i A224: adresy zagraniczne
    ("A223", "Am Rosengarten 3a, 04109 Leipzig", "Rosengarten", "04109", "Leipzig"),
    ("A223", "Schillerstraße 12, D-80336 München", "Schiller", "80336", "München"),
    ("A223", "80336 München, Schillerstraße 12", "Schiller", "80336", "München"),
    ("A223", "Schillerstr. 12\r\n80336 München", "Schiller", "80336", "München"),
    ("A223", "HAUPTSTRASSE 12, 80336 MÜNCHEN", "HAUPT", "80336", "MÜNCHEN"),
    ("A223", "Hauptstr.12, 80336 München", "Haupt", "80336", "München"),
    ("A223", "221B Kestrel Row, Bath BA1 1AA", "Kestrel", "Bath", "BA1"),
    ("A223", "The Old Forge, 7 Mill Lane, Ashford, TN23 1AB", "Mill Lane", "Ashford", "TN23"),
    ("A223", "7 Mill Lane, Ashford, Kent, TN23 1AB", "Mill Lane", "Ashford", "TN23"),
    ("A223", "7 Mill Lane, Newcastle upon Tyne NE1 4ST", "Mill Lane", "Newcastle", "NE1"),
    ("A223", "PO Box 4417, Dayton, OH 45401", "4417", "Dayton", "45401"),
    ("A223", "1234 Maple Street\nSpringfield, IL 62704", "Maple", "Springfield", "62704"),
    ("A223", "1234 Maple Street, Springfield IL, 62704", "Maple", "Springfield", "62704"),
    ("A223", "Mariahilfer Straße 5, 1060 Wien", "Mariahilfer", "1060", "Wien"),
    ("A224", "Kölner Straße 14/16, 60311 Frankfurt", "14", "16", "60311"),
    ("A224", "Steuer-ID 12345678901", "12345678901"),
    ("A224", "Steueridentifikationsnummer: 12 345 678 901", "345", "901"),
    ("A224", "1234 Maple St #12, Dayton, OH 45401", "#12", "Maple"),
    # A225 i A226
    ("A225", "SSN 987 65 4321", "987", "4321"),
    ("A225", "SSN (last updated): 987-65-4321", "4321"),
    ("A225", "NI number: QQ 12 34 56 C", "12 34 56"),
    ("A225", "Social Security: 987-65-4321", "4321"),
    ("A226", "wpisana do KRS pod nr 0000712345", "0000712345"),
    ("A226", "nr KRS 0000-712-345", "712"),
    ("A226", "rejestr przedsiębiorców KRS, numer 0000712345", "0000712345"),
    ("A226", "REGON: 999 990 011", "990"),
    ("A226", "VIN WVWZZZ-1KZBW-104217", "104217"),
    ("A226", "numer VIN pojazdu: WVWZZZ1KZBW104217", "104217"),
    ("A226", "sygn. PR 2 Ds. 145.2024", "145.2024"),
    ("A226", "prawo jazdy: 04417/19/2602", "04417"),
    # A227
    ("A227", "Kwiaciarnia Stokrotka\nNIP: 0000123458", "Stokrotka"),
    ("A227", "Nabywca: Kwiaciarnia Stokrotka NIP: 0000123458", "Stokrotka"),
    ("A227", "Nabywca: Kwiaciarnia Stokrotka, ul. Lipowa 5, 26-600 Radom, NIP: 0000123458", "Stokrotka"),
    ("A227", "Kwiaciarnia „Stokrotka”, NIP 000-012-34-58", "Stokrotka"),
    ("A227", "z siedzibą w Nowym Targu", "Targu"),
    ("A227", "mająca siedzibę w Kielcach", "Kielcach"),
    ("A227", "z siedzibą przy ul. Lipowej 5 w Kielcach", "Lipowej", "Kielcach"),
    ("A227", "umowa zawarta w dniu 3.03.2025 r. w Kielcach między", "Kielcach"),
):  # fmt: skip
    PROBY.append((numer, " ".join(text.split())[:60], tekst(text, *jawne)))

# --- R30: co ma zostać ---------------------------------------------------------------------------

for text in (
    "Umowa nr 5 z 2024 roku obejmuje 12000 sztuk",
    "Zgodnie z umową nr. konta podamy później",
    "umowa ramowa 2024/2025 na sezon",
    "Umowy na 24 miesiące, 12500 zł rocznie",
    "polisa nr 1 na rynku, 100000 klientów",
    "Numer klienta znajdziesz na fakturze z 12.2024",
    "Klient zamówił 12345 sztuk",
    "ID produktu 88120034, kod towaru 5901234123457",
    "Customer satisfaction rose to 88120 points",
    "Client version 12.0.45, client id is optional",
    "Employee count: 12500",
    "Student discount 15000 users",
    "Claim 12 of the patent, claim no. 7",
    "Policy no longer applies after 20250 hours",
    "The contract is worth 125000 USD",
    "Case study 12345: how we grew",
    "In case number 5 fails, retry 30000 ms",
    "case 10115: return x",
    "Python 3.12, CA 90210 rows",
    "Error E12 1AB in module",
    "Chapter 5, OK 54321 done",
    "Am Ende 12, 10115 Zeilen",
    "Im Schnitt 12, 10115 Aufrufe",
    "Tabelle 5, 10115 Einträge",
    "Punkt 3, 04109 Datensätze",
    "zip 12345 plików w archiwum",
    "Spakuj zip 50000 plików",
    "PLZ ist Pflicht",
    "Prawo jazdy ma 5 mln osób, a 04417 to kod",
    "Passport control handled 912345678 people",
    "rsd 12/24 to nazwa pliku",
    "DS 12/24 model samochodu",
    "Wejście do KRS trwa 7 dni, zadzwoń",
    "Siedziba: Polska",
    "z siedzibą w Internecie",
    "zawarta w cenie usługa",
    "Pakiet zawarty w Abonamencie Plus",
    "Zapłata Gotówką, NIP niepotrzebny",
    "BDO to rejestr, a bdo 12345 to nic",
    "The passport office opens at 10",
):  # fmt: skip
    PROBY.append(("R30-kontra", text[:60], zostaje(text)))


# Etykieta i zwykłe słowo tuż przed NIP-em: słowo nie jest firmą.
def nie_firma(text: str, slowo: str) -> Callable[[], str]:
    def sprawdz() -> str:
        out = ANONYMIZER.anonymize_sync(text).anonymized
        return "ok" if slowo in out else f"NADMIAR {out!r}"

    return sprawdz


for text, slowo in (
    ("Numer Identyfikacji, NIP 0000123458", "Identyfikacji"),
    ("Urząd Skarbowy, NIP 0000123458", "Urząd Skarbowy"),
    ("Dziękuję, NIP 0000123458", "Dziękuję"),
    ("Dzień dobry, NIP 0000123458", "Dzień dobry"),
    ("Tak, NIP 0000123458", "Tak"),
    ("Klient podał NIP 0000123458", "podał"),
    ("Poprawny NIP 0000123458", "Poprawny"),
    ("Cześć, NIP 0000123458", "Cześć"),
    ("Witam, NIP 0000123458", "Witam"),
    ("Proforma, NIP 0000123458", "Proforma"),
    ("Paragon, NIP 0000123458", "Paragon"),
    ("Zamówienie, NIP 0000123458", "Zamówienie"),
):
    PROBY.append(("A227-kontra", text, nie_firma(text, slowo)))


# --- R29 -----------------------------------------------------------------------------------------


def _ner() -> Any:
    guards = default_guards()
    return guards[-1]


def wyjatek_w_strefie() -> str:
    ner = _ner()
    try:
        with ner.words_forgotten_after():
            raise KeyError("x")
    except KeyError:
        pass
    a = Anonymizer([ner])
    a.anonymize_sync("Pani Wichurzyńska mieszka w Pcimiowicach.")
    slowa = ner._nlp.vocab.strings
    zostaly = [s for s in ("Wichurzyńska", "Pcimiowicach") if s in slowa]
    return "ok" if not zostaly and ner._inside == 0 else f"JAWNE {zostaly} {ner._inside}"


def watki_z_wyjatkami() -> str:
    """400 wejść z 8 wątków, co trzecie z wyjątkiem: strefa się zamyka i nikt nie czeka wiecznie."""
    ner = _ner()
    ner._get_pipeline()
    bledy: list[str] = []

    def praca(nr: int) -> None:
        for i in range(50):
            try:
                with ner.words_forgotten_after() as nlp:
                    nlp.make_doc(f"Słowowątku{nr}x{i} pisze")
                    if i % 3 == 0:
                        raise ValueError
            except ValueError:
                pass
            except Exception as exc:
                bledy.append(repr(exc))

    watki = [threading.Thread(target=praca, args=(n,), daemon=True) for n in range(8)]
    for w in watki:
        w.start()
    for w in watki:
        w.join(30)
    if any(w.is_alive() for w in watki):
        return "BŁĄD wątek czeka na strefę"
    zostaly = sum(
        f"Słowowątku{n}x{i}" in ner._nlp.vocab.strings for n in range(8) for i in range(50)
    )
    return "ok" if not zostaly and not bledy and ner._inside == 0 else f"BŁĄD {zostaly} {bledy[:2]}"


def kopia_straznika(sposob: Callable[[Any], Any]) -> Callable[[], str]:
    def sprawdz() -> str:
        ner = _ner()
        drugi = Anonymizer([sposob(ner)])
        out = drugi.anonymize_sync("Jan Kowalski mieszka w Krakowie.").anonymized
        return w2.ocena(out, "Kowalski", "Krakowie")

    return sprawdz


def kopia_w_trakcie() -> str:
    """Kopia zrobiona, gdy inny wątek czyta, ma działać i sama zapominać słowa."""
    ner = _ner()
    with ner.words_forgotten_after():
        try:
            drugi = copy.copy(ner)
        except TypeError as exc:
            return f"BŁĄD {exc}"
    wynik: list[str] = []
    praca = threading.Thread(
        target=lambda: wynik.append(
            Anonymizer([drugi]).anonymize_sync("Pani Wichurzyńska z Pcimiowic.").anonymized
        ),
        daemon=True,
    )
    praca.start()
    praca.join(30)
    if not wynik:
        return "BŁĄD kopia nie odpowiada"
    return "ok" if "Wichurzyńska" not in drugi._nlp.vocab.strings else "JAWNE w słowniku kopii"


PROBY += [
    ("A168", "wyjątek w strefie pamięci", wyjatek_w_strefie),
    ("A168", "8 wątków, wyjątki w środku", watki_z_wyjatkami),
    ("A168", "kopia strażnika (copy)", kopia_straznika(copy.copy)),
    ("A168", "kopia strażnika (deepcopy)", kopia_straznika(copy.deepcopy)),
    ("A168", "strażnik przez pickle", kopia_straznika(lambda g: pickle.loads(pickle.dumps(g)))),  # noqa: S301
    ("A168", "kopia zrobiona w trakcie czytania", kopia_w_trakcie),
]


def przeciekaja_te_same() -> str:
    """Każda wartość, która stoi w tekście w całości, jest zgłoszona; inne tokeny jej nie zasłaniają."""
    los = random.Random(34)
    imiona = ["Jan", "Anna", "Ewa", "Piotr"]
    nazwiska = ["Nowak", "Kowalska", "Lis", "Wichura", "Żuk"]
    for _ in range(400):
        mapa = {f"<OSOBA_{i}>": f"{los.choice(imiona)} {los.choice(nazwiska)}" for i in range(1, 6)}
        mapa |= {
            "<PESEL_1>": "50810112354",
            "<TELEFON_1>": "601 234 567",
            "<FIRMA_1>": "Wichura S.A.",
        }
        text = " ; ".join(los.choices([*mapa.values(), *mapa, "oraz", "x"], k=8))
        brak = {t for t, v in mapa.items() if v in text} - set(leaked_tokens(text, mapa))
        if brak:
            return f"JAWNE {text!r}: brak {brak}"
    return "ok"


PROBY.append(("A123", "400 losowych tekstów, wartości w całości", przeciekaja_te_same))


def ustepy(wartosci: list[str], co: int, uklad: str, zakladka: int = 0) -> Callable[[], str]:
    def sprawdz() -> str:
        los = random.Random(co)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # klucz testowy celowo nie jest losowy
            a = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(bytes(range(32))))
        text = " ".join(
            f"Wpis {i} dotyczy numeru {w} i czeka na dalszą decyzję zespołu."
            for i, w in enumerate(wartosci)
        )
        czesci = [text[i : i + co] for i in range(0, len(text), co - zakladka)]
        kolejnosc = list(range(len(czesci)))
        if uklad == "odwrotnie":
            kolejnosc.reverse()
        elif uklad == "potasowane":
            los.shuffle(kolejnosc)
        elif uklad == "co drugi":
            kolejnosc = kolejnosc[::2] + kolejnosc[1::2]
        podane = [czesci[i] for i in kolejnosc]
        wynik = a.index_chunks(podane, InMemoryMappingStore()).texts
        if len(wynik) != len(podane):
            return "BŁĄD inna liczba ustępów"
        for przed, po in zip(podane, wynik, strict=True):
            slowa = [s for s in re.findall(r"[a-ząćęłńóśźż]{5,}", przed)[1:-1] if s not in po]
            if slowa:
                return f"BŁĄD ustępy zamienione miejscami: {slowa[:2]}"
        kawalki = re.findall(r"\d{4,}", re.sub(r"<[^>]*>", " ", " ".join(wynik)))
        return "ok" if not kawalki else f"JAWNE {len(kawalki)} kawałków: {kawalki[:4]}"

    return sprawdz


PESELE = ["50810112354", "99711104174", "02830511864"] * 8
IBANY = ["PL61109010140000071219812874"] * 14
for uklad in ("po kolei", "odwrotnie", "potasowane", "co drugi"):
    for co in (61, 83, 127):
        PROBY.append(("A154", f"PESEL co {co} znaków, {uklad}", ustepy(PESELE, co, uklad)))
    PROBY.append(("A154", f"IBAN co 83 znaki, {uklad}", ustepy(IBANY, 83, uklad)))
    PROBY.append(("A154", f"PESEL co 127 z zakładką 20, {uklad}", ustepy(PESELE, 127, uklad, 20)))


def komorka(wiersz: str, *jawne: str) -> Callable[[], str]:
    return tekst("imie;nazwisko;pesel;miasto\n" + wiersz, *jawne)


PROBY += [
    (
        "A159",
        "średnik w cudzysłowie",
        komorka('"Szczepan";"Żółw; junior";50810112354;Karlino', "Żółw", "50810112354"),
    ),
    (
        "A159",
        "cudzysłów w komórce",
        komorka('Szczepan;Żółw "Junior";50810112354;Karlino', "Żółw", "50810112354"),
    ),
    (
        "A159",
        "podwojony cudzysłów",
        komorka('"Szcze""pan";"Żółw";"50810112354";Karlino', "Żółw", "50810112354"),
    ),
    (
        "A159",
        "pusta komórka i średnik na końcu",
        komorka(";Żółw;50810112354;;", "Żółw", "50810112354"),
    ),
    (
        "A159",
        "ten sam wiersz 200 razy",
        komorka("Szczepan;Żółw;50810112354;Karlino\n" * 200, "Żółw", "50810112354"),
    ),
    (
        "A124",
        "firma zagraniczna po tabulatorze",
        tekst("Dostawca:\tOakridge Tools\tLtd", "Oakridge"),
    ),
    (
        "A124",
        "firma zagraniczna w dwóch wierszach",
        tekst("Oakridge Tools\nLtd.\n12 High Street", "Oakridge"),
    ),
    (
        "A124",
        "firma z twardą spacją",
        tekst("Zapłacono Oakridge Tools\u00a0Ltd wczoraj", "Oakridge"),
    ),
]


# --- czas nowych wzorców -------------------------------------------------------------------------


def liniowo(kawalek: str, koniec: str) -> Callable[[], str]:
    """Czterokrotnie dłuższe wejście nie może trwać ponad ośmiokrotnie dłużej."""

    def mierz(ile: int) -> float:
        text = kawalek * (ile // len(kawalek)) + koniec
        razy = []
        for _ in range(3):
            start = time.perf_counter()
            for guard in ANONYMIZER.guards:
                guard.detect(text, set(ANONYMIZER.enabled))
            razy.append(time.perf_counter() - start)
        return min(razy)

    def sprawdz() -> str:
        krotki, dlugi = mierz(10_000), mierz(40_000)
        return (
            "ok" if dlugi < 8 * krotki or dlugi < 0.2 else f"BŁĄD {krotki:.2f} s -> {dlugi:.2f} s"
        )

    return sprawdz


KONIEC = " umowa klient legitymacja jazdy rejestracyjny pobytu vin siedziba zawarta 10115 AB1 2CD NIP 0000123458"
for kawalek in (
    "umowa o na i z ", "umowa    ", "nr umowy aaa bbb ccc ", "legitymacja aaa ", "dowód rejestracyjny seria nr ",
    "0000 712 ", "rejestru przedsiębiorców pod numerem ", "Am Am Am ", "St St St ", "Flat 1, 1 A ",
    "Ds. 1 ", "A1-", "Firma Firma ", "„Aa ", "zawarta aa w Aa Aa ", "Siedziba: Aa Aa ", "44 712 ", "Steuer-ID: 1 2 3 4 ",
    "Kundennr. ", "Aa am Aa/",
):  # fmt: skip
    PROBY.append(("R30-czas", repr(kawalek), liniowo(kawalek, KONIEC)))


# --- R31 i R33: wywołania ------------------------------------------------------------------------


def rowne(funkcja: Callable[[], Any], wynik: Any) -> Callable[[], str]:
    def sprawdz() -> str:
        jest = funkcja()
        return "ok" if jest == wynik else f"BŁĄD {jest!r}"

    return sprawdz


def wyjatek(
    funkcja: Callable[[], Any], typ: type[Exception], sekret: str = "\0"
) -> Callable[[], str]:
    def sprawdz() -> str:
        try:
            wynik = funkcja()
        except typ as exc:
            return f"JAWNE w wyjątku: {exc}" if sekret in str(exc) else "ok"
        except Exception as exc:
            return f"BŁĄD {type(exc).__name__}: {exc}"
        return f"BŁĄD bez wyjątku: {str(wynik)[:60]}"

    return sprawdz


ZDANIE = "Jan Kowalski, PESEL 50810112354"
REGULY = Anonymizer(default_guards(with_ner=False))


class Podklasa(Anonymizer):
    """Tak wyglądało nadpisanie metody w 0.5.2."""

    def anonymize_sync(self, text: str, mapping: dict[str, str] | None = None) -> Any:
        return super().anonymize_sync(text.upper(), mapping)


FIRMA = "zapłacono Oakridge Tools Ltd w piątek"


def z_lista(nazwy: Any) -> list[str]:
    a = Anonymizer(REGULY.guards, allowlist=nazwy)
    return [a.anonymize_sync(FIRMA).anonymized for _ in range(2)]


def dwie_rozmowy() -> str:
    polanon.mask("Klient: Anna Wichura", with_ner=False)
    drugi = polanon.mask("Klient: Ewa Nowak", with_ner=False)
    return "ok" if drugi.mapping == {"<OSOBA_1>": "Ewa Nowak"} else f"BŁĄD {drugi.mapping}"


def mapa_bez_zmian() -> str:
    mapa = {"<OSOBA_1>": "Ewa Nowak"}
    wynik = polanon.mask(ZDANIE, MappingProxyType(mapa), with_ner=False)
    dobrze = mapa == {"<OSOBA_1>": "Ewa Nowak"} and wynik.mapping["<OSOBA_2>"] == "Jan Kowalski"
    return "ok" if dobrze else f"BŁĄD {mapa} {wynik.mapping}"


PROBY += [
    ("A249", "mask i result.restore", rowne(lambda: (r := polanon.mask(ZDANIE, with_ner=False)).restore(r.anonymized), ZDANIE)),
    ("A249", "restore z nieznanym tokenem", rowne(lambda: polanon.restore("<OSOBA_7>", {"<OSOBA_1>": "x"}), "<OSOBA_7>")),
    ("A249", "dwie rozmowy nie mieszają się", dwie_rozmowy),
    ("A249", "pusty tekst", rowne(lambda: polanon.mask("", with_ner=False).anonymized, "")),
    ("A245", "MappingProxyType bez zmian po wywołaniu", mapa_bez_zmian),
    ("A247", "allowlist: krotka", rowne(lambda: z_lista(("Oakridge Tools Ltd",)), [FIRMA] * 2)),
    ("A247", "allowlist: generator, dwa teksty", rowne(lambda: z_lista(n for n in ["Oakridge Tools Ltd"]), [FIRMA] * 2)),
    ("A247", "allowlist: pusta lista", rowne(lambda: Anonymizer(REGULY.guards, allowlist=[]).anonymize_sync("Jan Kowalski").anonymized, "<OSOBA_1>")),
    ("A232", "podklasa z podpisem z 0.5.2", rowne(lambda: Podklasa(REGULY.guards).anonymize_sync("pesel 50810112354").anonymized, "PESEL <PESEL_1>")),
    ("A232", "restore(None)", wyjatek(lambda: polanon.restore(None, {}), TypeError)),
    ("A232", "mask(None)", wyjatek(lambda: polanon.mask(None, with_ner=False), TypeError)),
    ("A232", "bajty z danymi nie trafiają do wyjątku", wyjatek(lambda: REGULY.anonymize_sync(ZDANIE.encode()), TypeError, "Kowalski")),
    ("A232", "lista zamiast tekstu, bez cytatu", wyjatek(lambda: REGULY.anonymize_sync([ZDANIE]), TypeError, "Kowalski")),
    ("A233", "Allowlist z napisem nie cytuje nazwy", wyjatek(lambda: polanon.Allowlist("Wichura"), TypeError, "Wichura")),
]  # fmt: skip


if __name__ == "__main__":
    w2.PROBY[:] = PROBY
    w2.LIMIT_S = 60
    sys.exit(w2.main())
