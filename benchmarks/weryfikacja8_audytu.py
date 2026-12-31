r"""Nowe warianty wejścia dla ulepszeń z R47-R51, wymyślone w R52.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja8_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed zmianami.
Każda próba kończy się słowem `ok`, `JAWNE`, `NADMIAR` albo `BŁĄD`. Oczekiwania zapisano przed
pierwszym uruchomieniem; numery są zmyślone. Same reguły, bez modelu.
"""

# ruff: noqa: E501, RUF001

from __future__ import annotations

import datetime as dt
import hashlib
import sys
import tempfile
from collections.abc import Callable, Iterable
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path.append(str(Path(__file__).parents[1]))  # za `PYTHONPATH`, który wskazuje badany kod

import weryfikacja2_audytu as w2
from weryfikacja6_audytu import tekst, zostaje

import polanon
import polanon.index
from polanon import (
    Anonymizer,
    MaskingUnavailableError,
    default_guards,
    leaked_tokens,
    sweep,
)

ANONYMIZER = w2.ANONYMIZER
PROBY: list[w2.Proba] = []
REGULY = default_guards(with_ner=False)
JAN = {"<OSOBA_1>": "Jan Wichrowski"}
KLUCZ = hashlib.sha256(b"klucz zmyslony").digest()


# --- teksty, z których dana ma zniknąć -----------------------------------------------------------

UKRYJ: Iterable[tuple[str, ...]] = (
    # A322: litery spoza polskiego alfabetu, które (?i) czyta jak „s” i „i”
    ("A322", "paſſword: Zima2026!", "Zima2026"),
    ("A322", "HASŁO: Zima2026!", "Zima2026"),
    ("A322", "apı_key = q8Zr4LmX2vTn7Kp1", "q8Zr4LmX2vTn7Kp1"),
    # A218: telefon po etykiecie
    ("A218", "tel. kom. 601 234 567, faks 22 601 23 45", "234 567", "601 23 45"),
    # A323: zdrowie i świadczenia
    ("A323", "Numer e-recepty 0217 0000 0000 5528 6601 23", "5528", "6601"),
    ("A323", "Skierowanie na badania nr 7741/POZ/2026", "7741"),
    ("A323", "Nr karty EKUZ: 80616000000087654321", "87654321"),
    ("A323", "Orzeczenie o niepełnosprawności nr PZON.8213.77.2026", "8213"),
    ("A323", "Pobieram rentę, numer świadczenia ENS/25/031187", "031187"),
    ("A323", "Nr zasiłku: 7741-22/26", "7741"),
    ("A323", "KDR nr 14650100998877", "998877"),
    # A323: szkoły i zawody
    ("A323", "Dyplom ukończenia studiów nr 88213/WZ/2019", "88213"),
    ("A323", "uprawnienia budowlane nr MAP/0213/POOK/14", "0213"),
    ("A323", "Świadectwo dojrzałości nr 7741/2011", "7741"),
    ("A323", "wpisana na listę radców prawnych pod nr KR-3391", "3391"),
    ("A323", "Numer uprawnień budowlanych: 214/99/WŁ", "214/99"),
    ("A323", "licencja zawodowa pośrednika nr 20417", "20417"),
    ("A323", "PWZ: 5544331", "5544331"),
    ("A323", "Prawo wykonywania zawodu nr 5544331", "5544331"),
    # A323: karty, odznaki, liczniki, telefony
    ("A323", "Karta biblioteczna nr 0098213", "0098213"),
    ("A323", "numer mojej karty lojalnościowej to 2901 7741 0032", "7741"),
    ("A323", "Legitymacja studencka nr 334512", "334512"),
    ("A323", "Nr legitymacji szkolnej: 1187/2025", "1187"),
    ("A323", "Odznaka nr 774120", "774120"),
    ("A323", "licznik gazu nr 00982134", "00982134"),
    ("A323", "Numer PPE 590322400099887766", "590322400099887766"),
    ("A323", "punkt poboru energii: 590322400099887766", "590322400099887766"),
    ("A323", "IMEI 1: 356938035643809", "356938035643809"),
    ("A323", "Numer IMEI telefonu to 35-693803-564380-9", "564380"),
    ("A323", "Numer seryjny licznika: 98213374", "98213374"),
    # A323: umowy i rejestry
    ("A323", "Umowa: KR/7741/2026", "7741"),
    ("A323", "umowa zlecenia 7741/2026 z dnia 3 maja", "7741"),
    ("A323", "Aneks: 3/7741/2026", "7741"),
    ("A323", "Polisa OC serii KLM 6601923", "6601923"),
    ("A323", "REGON 000 012 348", "012 348"),
    ("A323", "Księga wieczysta KR1P 00077412 3", "00077412"),
    ("A323", "numer w rejestrze przedsiębiorców 0000077412", "0000077412"),
    ("A323", "Prawo jazdy nr 77412 26 1188", "77412", "1188"),
    # A324: inne kraje
    ("A324", "NHS number: 943 476 5919", "943 476", "5919"),
    ("A324", "My NHS no is 9434765919", "9434765919"),
    ("A324", "DNI: 00000014Z", "00000014"),
    ("A324", "con DNI 00.000.014-Z", "00.000.014"),
    ("A324", "NIE X0000014K", "0000014"),
    ("A324", "Codice fiscale: ZZZXXX80A01H501Q", "ZZZXXX80A01"),
    ("A324", "Personnummer: 000229-0014", "000229"),
    ("A324", "CPR-nr. 000229-0014", "000229"),
    ("A324", "rodné číslo: 005229/0014", "005229"),
    ("A324", "AHV-Nr. 756.0000.0014.07", "0000.0014"),
    ("A324", "Social Insurance Number: 000 214 118", "214 118"),
    ("A324", "PPS No: 0000014T", "0000014"),
    ("A324", "BSN: 000000140", "000000140"),
    ("A324", "Steuer-ID: 00 214 118 903", "214 118"),
    ("A324", "NIR : 2 85 05 78 006 084 36", "78 006"),
    ("A324", "Tax ID: 00-2141187", "2141187"),
    ("A324", "SSN: 000-21-4118", "21-4118"),
    ("A324", "NIF 000000140", "000000140"),
    ("A324", "Rijksregisternummer 85.07.30-033.61", "033.61"),
    ("A324", "personal number 000229-0014", "000229"),
    # A325: adresy i klucze
    ("A325", "I live at 14 Harrowgate Lane, Leeds", "Harrowgate", "Leeds"),
    ("A325", "She moved to 8 Pembroke Street in Dublin", "Pembroke", "Dublin"),
    ("A325", "Er wohnt in der Lindenstraße 8, Husum", "Lindenstraße 8", "Husum"),
    ("A325", "Wohnort: Husum, Straße: Deichweg 4", "Husum", "Deichweg"),
    ("A325", '{"strasse": "Deichweg 4", "plz": "25813", "ort": "Husum"}', "Deichweg", "25813", "Husum"),
    ("A325", '{"nr_klienta": "7741-B", "nr_umowy": "KR/77/26"}', "7741-B", "KR/77/26"),
    ("A325", '{"numerKlienta": "7741-B", "numerPolisy": "X77126"}', "7741-B", "X77126"),
    ("A325", "zip;city\n25813;Husum", "25813", "Husum"),
    ("A325", "nr_pacjenta;miasto\n774120;Karlino", "774120", "Karlino"),
    ("A325", "Postfach 11 20, 25813 Husum", "25813", "Husum"),
)  # fmt: skip
for numer, text, *jawne in UKRYJ:
    PROBY.append((numer, ascii(text)[1:64], tekst(text, *jawne)))

# --- teksty, które mają zostać -------------------------------------------------------------------

for numer, text in (
    ("A218", "Tel Awiw 601 234, 567 osób"),
    ("A323", "Recepta na sukces: 7 kroków, 22 pomysły"),
    ("A323", "Skierowanie do 3 poradni w 2026 roku"),
    ("A323", "Dyplom za 1 miejsce w biegu na 1500 m"),
    ("A323", "Karta pamięci 128 GB, karta graficzna RTX 4070"),
    ("A323", "Karta klienta: rabat 15% do 31.12.2026"),
    ("A323", "Licznik odwiedzin: 1204551"),
    ("A323", "Licznik pobrań wskazuje 1204551"),
    ("A323", "Umowa: 3 strony, 12 paragrafów"),
    ("A323", "Umowa o pracę 2026 - co się zmienia"),
    ("A323", "Polisa: od 1200 do 1800 zł"),
    ("A323", "Identyfikator pracownika to pole tekstowe"),
    ("A323", "Rejestr zmian: 2026-05-01 wersja 1.4"),
    ("A323", "Świadectwo energetyczne nr 1 w rankingu"),
    ("A323", "Emerytury wzrosną o 1204 zł, renty o 903 zł"),
    ("A323", "Odznaka turystyczna: 120 punktów"),
    ("A324", "Nie 12345678, lecz 12345679 odsłon"),
    ("A324", "NIE WOLNO 1234567 razy"),
    ("A324", "Personnel number of units: 120345"),
    ("A324", "The NHS spent 943 476 pounds"),
    ("A324", "BSN Medical, art. 12045"),
    ("A324", "Sin 45 = 0.707"),
    ("A324", "SIN 123: rejestr sterownika"),
    ("A324", "CIF 2010, 1000 ton"),
    ("A325", "Drive in Reverse, Park in Neutral"),
    ("A325", "Wall Street, Main Street and the Fed"),
    ("A325", "5 Steps to Park Place, Boardwalk"),
    ("A325", "archive.zip; plik 12345"),
    ("A325", "Ort: Besprechungsraum 3"),
    ("A325", "Auf dem Weg 3, Kapitel"),
    ("A325", '{"zip": "backup.zip", "ort": "online"}'),
    ("A325", '{"nr_umowy": null, "nr_klienta": ""}'),
):  # fmt: skip
    PROBY.append((numer, "zostaje: " + ascii(text)[1:55], zostaje(text)))


# --- tura: te same klucze w wyniku narzędzia -------------------------------------------------------

for klucz, wartosc in (
    ("nr_klienta", "7741-B"),
    ("numerUmowy", "KR/77/26"),
    ("plz", "25813"),
    ("ort", "Husum"),
    ("strasse", "Deichweg 4"),
    ("zipCode", "25813"),
    ("ssn", "000-21-4118"),
    ("nr_pacjenta", 774120),
):

    def _tura(klucz: str = klucz, wartosc: Any = wartosc) -> str:
        wynik = ANONYMIZER.turn().mask_data([{klucz: wartosc, "status": "aktywny"}])
        return w2.ocena(repr(wynik), str(wartosc))

    PROBY.append(("A325", f"tura: {klucz}={wartosc!r}", _tura))


# --- wywołania, które mają odmówić ----------------------------------------------------------------


class _Zwykly:
    name = "kod"
    entity_types = "KOD"

    def detect(self, text: str, enabled: set[str]) -> list[Any]:
        return []


def _odmawia(co: Callable[[], Any], *slowa: str) -> Callable[[], str]:
    """Wywołanie ma dać TypeError albo ValueError, którego treść ma `slowa` i żadnej wartości."""

    def sprawdz() -> str:
        try:
            wynik = co()
        except (TypeError, ValueError, MaskingUnavailableError) as error:
            tresc = str(error)
            brak = [slowo for slowo in slowa if slowo not in tresc]
            if "Wichrowski" in tresc:
                return f"JAWNE wartość w komunikacie: {tresc}"
            return f"BŁĄD komunikat bez {brak}: {tresc}" if brak else "ok"
        except Exception as error:
            return f"BŁĄD {type(error).__name__}: {error}"
        return f"BŁĄD przyjęte: {str(wynik)[:60]!r}"

    return sprawdz


def _sedzia(nazwa: str, **pola: Any) -> Callable[[], Any]:
    def zbuduj() -> Any:
        from polanon import judge

        return getattr(judge, nazwa)(**pola)

    return zbuduj


def _bramka(**pola: Any) -> Callable[[], Any]:
    def zbuduj() -> Any:
        from polanon.gateway.app import GatewayConfig

        return GatewayConfig(**pola)

    return zbuduj


def _pseudonim(typ: str) -> Callable[[], Any]:
    return lambda: polanon.Pseudonyms(KLUCZ).token("Jan Wichrowski", typ)


def _dziala(co: Callable[[], bool]) -> Callable[[], str]:
    return lambda: "ok" if co() else "BŁĄD inny wynik"


class _Wiadomosc(SimpleNamespace):
    """Klasa wiadomości z biblioteki klienta."""


ODMOWY: tuple[tuple[str, str, Callable[[], str]], ...] = (
    ("A330", "entity_types napisem", _odmawia(lambda: Anonymizer([_Zwykly()]), "KOD")),
    ("A331", "klasa sędziego", _odmawia(lambda: Anonymizer(REGULY, judge=_sedzia_klasa()), "judge")),
    ("A338", "with_ner='no'", _odmawia(lambda: default_guards(with_ner="no"), "with_ner")),
    ("A338", "with_ner=[]", _odmawia(lambda: default_guards(with_ner=[]), "with_ner")),
    ("A338", "mask(with_ner=None)", _odmawia(lambda: polanon.mask("Jan Wichrowski", with_ner=None), "with_ner")),
    ("A339", "obiekt w liście w słowniku", _odmawia(lambda: leaked_tokens({"m": [_Wiadomosc(content="Jan Wichrowski")]}, JAN), "default")),
    ("A339", "Decimal pod kluczem", _odmawia(lambda: leaked_tokens({"k": Decimal("1.5")}, JAN), "default")),
    ("A339", "zbiór dat", _odmawia(lambda: leaked_tokens([dt.date(1985, 3, 12)], JAN), "default")),
    ("A339", "klucz spoza JSON-a", _odmawia(lambda: leaked_tokens({_Klucz("Jan Wichrowski"): 1}, JAN))),
    ("A339", "bajty są czytane", _dziala(lambda: leaked_tokens({"b": b"Jan Wichrowski"}, JAN) == ["<OSOBA_1>"])),
    ("A339", "default zwraca inny obiekt nie do czytania", _odmawia(lambda: leaked_tokens([_Wiadomosc(a=1)], JAN, default=lambda o: _Wiadomosc(b=1)))),
    ("A340", "enabled={'pesel'}", _odmawia(lambda: sweep("PESEL 50810112354", {}, REGULY, enabled={"pesel"}), "PESEL")),
    ("A340", "enabled='PESEL'", _odmawia(lambda: sweep("PESEL 50810112354", {}, REGULY, enabled="PESEL"))),
    ("A340", "institutions=None", _odmawia(lambda: sweep("ZUS", {}, REGULY, enabled={"PESEL"}, institutions=None), "institutions")),
    ("A341", "token pod 'osoba'", _odmawia(_pseudonim("osoba"), "PERSON")),
    ("A341", "token pod 'Person'", _odmawia(_pseudonim("Person"), "PERSON")),
    ("A342", "anonymize_sync(bytes)", _odmawia(lambda: ANONYMIZER.anonymize_sync(b"Jan Wichrowski"), "str")),
    ("A342", "restore(None)", _odmawia(lambda: Anonymizer.restore(None, JAN))),
    ("A342", "mask_text(None) w turze", _odmawia(lambda: ANONYMIZER.turn().mask(None))),
    ("A343", "unsupported='raise'", _odmawia(_bramka(upstream="http://127.0.0.1:1", unsupported="raise"), "refuse")),
    ("A343", "max_body='10'", _odmawia(_bramka(upstream="http://127.0.0.1:1", max_body="10"), "max_body")),
    ("A343", "timeout=nan", _odmawia(_bramka(upstream="http://127.0.0.1:1", request_timeout=float("nan")), "request_timeout")),
    ("A344", "OllamaJudge(model=None)", _odmawia(_sedzia("OllamaJudge", model=None), "model")),
    ("A344", "OllamaJudge(model='')", _odmawia(_sedzia("OllamaJudge", model=""), "model")),
    ("A345", "mask_chunks(dict)", _odmawia(lambda: polanon.index.mask_chunks(ANONYMIZER, {"a": "Jan Wichrowski"}), "values")),
)  # fmt: skip


def _sedzia_klasa() -> Any:
    from polanon.judge import OllamaJudge

    return OllamaJudge


class _Klucz:
    def __init__(self, tekst: str) -> None:
        self.tekst = tekst

    def __str__(self) -> str:
        return self.tekst


PROBY.extend(ODMOWY)


# --- wywołania, które mają działać jak w 0.5.2 -----------------------------------------------------


def _max_chars() -> bool:
    from polanon.docs import extract_text

    with tempfile.TemporaryDirectory() as katalog:
        plik = Path(katalog) / "a.txt"
        plik.write_text("Ala ma kota", encoding="utf-8")
        return (
            extract_text(plik, max_chars=3).startswith("Ala")
            and extract_text(plik) == "Ala ma kota"
        )


PROBY.extend(
    (
        ("A338", "with_ner=0 nadal znaczy nie", _dziala(lambda: len(default_guards(with_ner=0)) == len(REGULY))),
        ("A339", "zwykły JSON bez default", _dziala(lambda: leaked_tokens({"a": [1, 2.5, None, True, "Jan Wichrowski"]}, JAN) == ["<OSOBA_1>"])),
        ("A339", "krotka i zagnieżdżenie", _dziala(lambda: leaked_tokens(({"a": ("x", "Jan Wichrowski")},), JAN) == ["<OSOBA_1>"])),
        ("A339", "data przez default=str", _dziala(lambda: leaked_tokens([dt.date(1985, 3, 12)], {"<DATA_UR_1>": "1985-03-12"}, default=str) == ["<DATA_UR_1>"])),
        ("A339", "puste mapowanie i data", _dziala(lambda: leaked_tokens([dt.date(1985, 3, 12)], {}) == [])),
        ("A340", "sweep bez strażników", _dziala(lambda: not sweep("dzień dobry", {}, [], enabled=set()).new_spans)),
        ("A341", "typ własny tokenu", _dziala(lambda: "KOD_LOJ" in polanon.Pseudonyms(KLUCZ).token("X-1", "KOD_LOJ"))),
        ("A345", "mask_chunks(krotka)", _dziala(lambda: "Wichrowski" not in repr(polanon.index.mask_chunks(ANONYMIZER, ("Pan Jan Wichrowski",)).texts))),
        ("A345", "extract_text(max_chars=3)", _dziala(_max_chars)),
    )
)  # fmt: skip


if __name__ == "__main__":
    w2.PROBY[:] = PROBY
    sys.exit(w2.main())
