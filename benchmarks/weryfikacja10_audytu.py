r"""Nowe warianty wejścia dla napraw z R71 i R72 (A255, A260, A377, A360, A236), wymyślone w R73.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja10_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed naprawami.
Każda próba kończy się słowem `ok`, `JAWNE`, `NADMIAR` albo `BŁĄD`. Oczekiwania zapisano przed
pierwszym uruchomieniem, ale po przeczytaniu kodu napraw, więc to nie jest ślepa próba. Zapisów
znanych jako otwarte (A378-A383) tu nie ma. Same reguły, bez modelu.
"""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
import logging
import sys
import tempfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import httpx

sys.path.append(str(Path(__file__).parents[1]))  # za `PYTHONPATH`, który wskazuje badany kod

import weryfikacja2_audytu as w2
from weryfikacja6_audytu import tekst, zostaje

from polanon import MaskedTurn
from polanon.docs import extract_text, mask_file
from polanon.policy import enabled_entities

ANONYMIZER = w2.ANONYMIZER
PROBY: list[w2.Proba] = []
NR = "88120034"
UM = "4471229018"
OSOBA = ("Zyta", "Żółw", "Karlino")

UKRYJ: Iterable[tuple[str, ...]] = (
    # A255: umowa i polisa w zdaniu
    ("A255", f"Moja polisa ma nr {UM}.", UM),
    ("A255", "Umowa otrzymała numer NL/4417/26", "4417"),
    ("A255", f"Umowa została wpisana pod nr {UM}", UM),
    ("A255", f"MOJA UMOWA MA NUMER {UM}", UM),
    ("A255", f"umowa o świadczenie usług medycznych nr {UM}", UM),
    ("A255", f"umowa o dostęp do internetu nr {UM}", UM),
    ("A255", f"umowa kredytu konsolidacyjnego nr {UM}", UM),
    ("A255", f"umowa o prowadzenie rachunku bankowego nr {UM}", UM),
    ("A255", f"Umowa sprzedaży energii elektrycznej z dnia 3 maja 2026 r. nr {UM}", UM),
    ("A255", f"Nr ubezpieczenia: {UM}", UM),
    ("A255", f"Our policy has the number {UM}", UM),
    # A255: klient w nawiasie, po przecinku, po kodzie
    ("A255", f"Pacjent Ewald Żółw (numer: {NR})", NR),
    ("A255", f"Klient [nr: {NR}]", NR),
    ("A255", f"klientowi (nr {NR}) odpisano", NR),
    ("A255", f"Klienci (nr {NR} i 88120035)", NR, "88120035"),
    ("A255", f"Klientka (nr klienta {NR})", NR),
    ("A255", f"Kod abonenta {NR}", NR),
    ("A255", f"KOD KLIENTA: {NR}", NR),
    ("A255", f"Kod klienta - {NR}", NR),
    ("A255", f"kod klienta to {NR}", NR),
    ("A255", f"Kod\u00a0klienta: {NR}", NR),
    ("A255", f"Patient (ID {NR}) was seen", NR),
    ("A255", f"Student (no. {NR}) passed", NR),
    ("A255", f"customer reference number: {NR}", NR),
    # A255: grupy i listy
    ("A255", "Nr klienta 88 120 034", "88 120", "034"),
    ("A255", "Nr klienta: 12345\u00a0678", "12345", "678"),
    ("A255", "Nr klienta 12345 678\nDziękuję", "12345", "678"),
    ("A255", "Numer umowy: 44 71 22 90 18", "44 71", "90 18"),
    ("A255", "umowy nr 44712, 44713 oraz 44714", "44712", "44713", "44714"),
    ("A255", "umowy nr NL/4417/26 i NL/4418/26", "4417", "4418"),
    ("A255", "umów nr 44712 i nr 44713", "44712", "44713"),
    # A255: klucze
    ("A255", f'{{"kodKlienta": "{NR}"}}', NR),
    ("A255", f'{{"symbol_klienta": "{NR}"}}', NR),
    ("A255", f'{{"customer_code": "{NR}"}}', NR),
    ("A255", f'{{"numer_ubezpieczenia": "{UM}"}}', UM),
    # A260: puste komórki na końcu
    ("A260", "imie;nazwisko;miasto\r\nZyta;Żółw;Karlino;\r\n", *OSOBA),
    ("A260", "\ufeffimie;nazwisko;miasto\nZyta;Żółw;Karlino;", *OSOBA),
    ("A260", '"imie";"nazwisko";"miasto"\n"Zyta";"Żółw";"Karlino";', *OSOBA),
    ("A260", "imie;nazwisko;miasto\nZyta;Żółw;Karlino; ; ", *OSOBA),
    ("A260", "| imie | nazwisko | miasto |\n|---|---|---|\n| Zyta | Żółw | Karlino | |", *OSOBA),
    ("A260", "nazwisko;miasto\nŻółw;Karlino;", "Żółw", "Karlino"),
    ("A260", "Nazwisko;Miasto;;;\nŻółw;Karlino", "Żółw", "Karlino"),
    ("A260", "first_name,last_name,city\nZyta,Żółw,Karlino,", *OSOBA),
    ("A260", "nazwisko;miasto\nŻółw, mgr inż.;Karlino", "Żółw", "Karlino"),
    ("A260", 'nazwisko,miasto\n"Żółw, jun.",Karlino', "Żółw", "Karlino"),
    ("A260", "<table><tr><th>nazwisko</th><th>miasto</th></tr><tr><td>Żółw</td><td>Karlino</td><td></td></tr></table>", "Żółw", "Karlino"),
    # A377: wiersz krótszy albo dłuższy
    ("A377", "imie;nazwisko;miasto;kwota\nZyta;Żółw;Karlino", *OSOBA),
    ("A377", "imie;nazwisko;miasto\nZyta;Żółw;Karlino;pilne;dziś", *OSOBA),
    ("A377", "imie,nazwisko,miasto\nAda,Lis,Radom\nEwald,Lis,Radom,x,y\nZyta,Żółw,Karlino", *OSOBA),
    ("A377", "imie\tnazwisko\tmiasto\tuwagi\nZyta\tŻółw\tKarlino", *OSOBA),
    ("A377", "| nazwisko | miasto | uwagi |\n|---|---|---|\n| Żółw | Karlino |", "Żółw", "Karlino"),
    # A360: kto i gdzie
    ("A360", f'{{"Klient": {{"Id": {NR}}}}}', NR),
    ("A360", f'{{"primaryCustomer": {{"id": {NR}}}}}', NR),
    ("A360", f'{{"old_customer": {{"id": "{NR}"}}}}', NR),
    ("A360", '{"customer": {"id": 88120}}', "88120"),
    ("A360", '{"customer": {"id": "KL-88120"}}', "88120"),
    ("A360", f'{{"patients": [[{{"id": {NR}}}]]}}', NR),
    ("A360", f'{{"customer": {{"orders": [{{"id": 7}}], "address": {{"x": [1]}}, "id": {NR}}}}}', NR),
    ("A360", f'{{"id": 1, "customer": {{"id": {NR}}}}}\n{{"id": 2, "customer": {{"id": 88120035}}}}', NR, "88120035"),
    ("A360", f'```json\n{{"customer":{{"id":{NR}}}}}\n```', NR),
    ("A360", f"order(customer: {{\n  id: {NR},\n}})", NR),
    ("A360", f"{{:customer=>{{:id=>{NR}}}}}", NR),
    ("A360", f'{{"students": [{{"group": {{"id": 7}}, "id": "{NR}"}}]}}', NR),
    ("A360", f'log: got {{"customer":{{"note":"ma [2] psy","id":{NR}}}}} in 12 ms', NR),
)  # fmt: skip
PROBY.extend(
    (numer, text.replace("\n", "\\n")[:64], tekst(text, *jawne)) for numer, text, *jawne in UKRYJ
)

ZOSTAW = (
    ("A255", "Klient (nr tel. w aktach) prosi"),
    ("A255", "Client (id: 12045) timed out"),
    ("A255", "Klientka, numer 12 w kolejce"),
    # Stała tu działka; `DZIALKA` jest osobnym typem i ma ją ukryć, więc oczekiwanie było błędne.
    ("A255", "Umowa dotyczy garażu nr 12045"),
    ("A255", "umowa o remont drogi nr 12045"),
    ("A255", "umowa o ochronę obiektu nr 12045"),
    ("A255", "umowa o dostęp do budynku nr 12045"),
    ("A255", "umowa o przewóz autobusem linii nr 12045"),
    ("A255", "Umowa ma 12045 słów"),
    ("A255", "Kod pacjenta: brak"),
    ("A255", "Symbol: 12045, kod: 12046"),
    ("A255", "The policy has 12045 words"),
    ("A255", "Klient ma numerek 12045"),
    ("A260", "towar;cena\nŚruba, mała;12;"),
    ("A260", "miasto;uwagi\nbrak;brak;"),
    ("A260", "nazwisko;miasto\nwymagane;wymagane;"),
    ("A377", "imię, nazwisko, miasto\nProsimy, podaj, wszystko, szybko"),
    ("A377", "towar;ilosc;uwagi\nFiltr;12\nUszczelka;3;pilne;dziś"),
    ("A360", f'{{"customer": {{"id": {NR}.5}}}}'),
    ("A360", f'{{"customer": {{"identity": {NR}}}}}'),
    ("A360", f'{{"customer": {{"id_type": {NR}}}}}'),
    ("A360", f'{{"customer_service": {{"id": {NR}}}}}'),
    ("A360", f'{{"customerOrder": {{"id": {NR}}}}}'),
    ("A360", f'{{"customers": {{"total": {NR}}}}}'),
    ("A360", f'{{"employee": {{"department": {{"id": {NR}}}}}}}'),
    ("A360", f'{{"customer": null, "order": {{"id": {NR}}}}}'),
    ("A360", f'{{"customer": [], "id": {NR}}}'),
    ("A360", f'{{"customer": "x", "id": {NR}}}'),
    ("A360", f'{{"student_group": {{"id": {NR}}}}}'),
)
PROBY.extend(
    (numer, "zostaje: " + text.replace("\n", "\\n")[:55], zostaje(text)) for numer, text in ZOSTAW
)


def _dokladnie(text: str, oczekiwane: str) -> Callable[[], str]:
    """Numer znika cały, a to, co stoi obok, zostaje co do znaku."""

    def sprawdz() -> str:
        out = ANONYMIZER.anonymize_sync(text).anonymized
        if out == oczekiwane:
            return "ok"
        return f"{'JAWNE' if '<NR_' not in out else 'NADMIAR'} {out!r}"

    return sprawdz


for reszta in (
    " 200 GB",
    " 10 czerwca",
    " 2026 r.",
    " 3 osoby",
    " 14 dni",
    " 500 złotych",
    " 500 PLN",
    " 100 MB",
    " 250 ml",
    " 300 kWh",
):
    PROBY.append(
        (
            "A255",
            f"obok numeru:{reszta}",
            _dokladnie(f"Nr klienta 88120{reszta}", f"Nr klienta <NR_KLIENTA_1>{reszta}"),
        )
    )
PROBY.extend(
    (
        (
            "A255",
            "umowy nr 44712 i 2025/2026",
            _dokladnie("umowy nr 44712 i 2025/2026", "umowy nr <NR_UMOWY_1> i 2025/2026"),
        ),
        (
            "A360",
            "klient i jego zamówienie",
            _dokladnie(
                f'{{"customer": {{"id": {NR}, "orders": [{{"id": 71120034}}]}}}}',
                '{"customer": {"id": <NR_KLIENTA_1>, "orders": [{"id": 71120034}]}}',
            ),
        ),
    )
)


# --- drogi inne niż zwykły tekst -----------------------------------------------------------------


def _tura(dane: Any, *jawne: str, zostaje: str = "") -> Callable[[], str]:
    def sprawdz() -> str:
        turn = MaskedTurn(ANONYMIZER)
        wyslane = turn.mask_data(dane)
        out = json.dumps(wyslane, ensure_ascii=False)
        wynik = w2.ocena(out, *jawne)
        if wynik != "ok":
            return wynik
        if zostaje not in out:
            return f"NADMIAR {out}"
        # Liczba wraca jako tekst, tak jak pod „pesel”; poza tym dane mają być te same.
        wrocilo = json.dumps(turn.restore_data(wyslane), ensure_ascii=False).replace('"', "")
        bylo = json.dumps(dane, ensure_ascii=False).replace('"', "")
        return "ok" if wrocilo == bylo else f"BŁĄD {wrocilo}"

    return sprawdz


def _bramka(content: str, *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        doszlo: list[str] = []

        def provider(request: httpx.Request) -> httpx.Response:
            doszlo.append(json.dumps(json.loads(request.content), ensure_ascii=False))
            return httpx.Response(
                200, json={"choices": [{"message": {"role": "assistant", "content": "ok"}}]}
            )

        body = {"model": "m", "messages": [{"role": "user", "content": content}]}
        asyncio.run(w2.wywolaj(w2.bramka(provider), "POST", "/v1/chat/completions", body=body))
        return w2.ocena("".join(doszlo), *jawne) if doszlo else "BŁĄD nic nie doszło"

    return sprawdz


def _arkusz(wiersze: list[list[Any]], *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        import openpyxl

        with tempfile.TemporaryDirectory() as katalog:
            plik, kopia = Path(katalog) / "a.xlsx", Path(katalog) / "b.xlsx"
            skoroszyt = openpyxl.Workbook()
            for wiersz in wiersze:
                skoroszyt.active.append(wiersz)
            skoroszyt.save(plik)
            mask_file(plik, kopia, ANONYMIZER)
            return w2.ocena(extract_text(kopia), *jawne)

    return sprawdz


def _word(akapit: str, wiersze: list[list[str]], *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        import docx

        with tempfile.TemporaryDirectory() as katalog:
            plik, kopia = Path(katalog) / "a.docx", Path(katalog) / "b.docx"
            dokument = docx.Document()
            dokument.add_paragraph(akapit)
            tabela = dokument.add_table(rows=len(wiersze), cols=max(map(len, wiersze)))
            for y, wiersz in enumerate(wiersze):
                for x, komorka in enumerate(wiersz):
                    tabela.cell(y, x).text = komorka
            dokument.save(plik)
            mask_file(plik, kopia, ANONYMIZER)
            return w2.ocena(extract_text(kopia), *jawne)

    return sprawdz


def _haystack(meta: dict[str, Any], *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        from haystack import Document

        from polanon import InMemoryMappingStore
        from polanon.integrations import haystack as modul

        masker = modul.PolanonDocumentMasker(InMemoryMappingStore(), key=w2._klucz())
        docs = masker.run(documents=[Document(content="Notatka.", meta=meta)])["documents"]
        return w2.ocena(repr(docs[0].meta), *jawne)

    return sprawdz


def _lista(zapis: str, typy: set[str], ostrzezen: int, *slowa: str) -> Callable[[], str]:
    """Ile ostrzeżeń, co podpowiadają i czy żadne nie cytuje wpisu."""

    def sprawdz() -> str:
        wpisy: list[str] = []

        class Zbieraj(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                wpisy.append(record.getMessage())

        log, zbieraj = logging.getLogger("polanon.policy"), Zbieraj()
        log.addHandler(zbieraj)
        log.propagate, bylo = False, log.propagate
        try:
            wynik = enabled_entities(zapis)
        finally:
            log.removeHandler(zbieraj)
            log.propagate = bylo
        razem = "\n".join(wpisy)
        if wynik != typy:
            return f"BŁĄD {sorted(wynik)}"
        if len(wpisy) != ostrzezen or any(slowo not in razem for slowo in slowa):
            return f"BŁĄD ostrzeżenia: {wpisy}"
        return "JAWNE wpis w logu" if "żółw" in razem.casefold() else "ok"

    return sprawdz


KOLUMNY = ["imie", "nazwisko", "miasto"]
PROBY.extend(
    (
        ("A255", "tura: zdanie w wyniku narzędzia", _tura({"opis": f"Klient (nr {NR})"}, NR)),
        ("A255", "tura: symbol_klienta jako liczba", _tura({"symbol_klienta": 88120034}, NR)),
        ("A255", "tura: nr_ubezpieczenia", _tura({"nr_ubezpieczenia": UM}, UM)),
        ("A255", "bramka: umowa w zdaniu", _bramka(f"Moja umowa ma numer {UM}", UM)),
        (
            "A255",
            "DOCX: akapit i nagłówek „Kod klienta”",
            _word(f"Klient (nr {NR})", [["Kod klienta", "Kwota"], ["88120035", "15"]], NR, "88120035"),
        ),
        ("A260", "tura: CSV w tekście", _tura("imie;nazwisko;miasto\nZyta;Żółw;Karlino;", *OSOBA)),
        ("A260", "bramka: CSV", _bramka("imie;nazwisko;miasto\nZyta;Żółw;Karlino;", *OSOBA)),
        ("A260", "XLSX: pusta kolumna na końcu", _arkusz([[*KOLUMNY, ""], [*OSOBA, " "]], *OSOBA)),
        ("A377", "XLSX: komórka bez nagłówka", _arkusz([KOLUMNY, [*OSOBA, "pilne"]], *OSOBA)),
        ("A377", "DOCX: komórka bez nagłówka", _word("Lista", [KOLUMNY, [*OSOBA, "pilne"]], *OSOBA)),
        (
            "A360",
            "tura: klient z zamówieniem",
            _tura(
                {"customer": {"id": 88120034, "orders": [{"id": 71120034}]}}, NR, zostaje="71120034"
            ),
        ),
        ("A360", "tura: lista w liście", _tura({"klienci": [[{"id": 88120034}]]}, NR)),
        ("A360", "tura: JSON w tekście", _tura({"arguments": f'{{"customer": {{"id": {NR}}}}}'}, NR)),
        ("A360", "tura: zwykłe id", _tura({"order": {"id": 88120034}}, zostaje=NR)),
        ("A360", "bramka: JSON w wiadomości", _bramka(f'{{"customer": {{"id": {NR}}}}}', NR)),
        ("A360", "XLSX: JSON w komórce", _arkusz([["dane"], [f'{{"customer": {{"id": {NR}}}}}']], NR)),
        ("A360", "Haystack: meta", _haystack({"customer": {"id": NR}}, NR)),
        ("A360", "Haystack: lista w meta", _haystack({"klienci": [{"id": 88120034}]}, NR)),
        ("A236", "dwie literówki", _lista("PESLE; IBNA, email", {"EMAIL"}, 2, "PESEL", "IBAN", "1 of 3", "2 of 3")),
        ("A236", "etykieta z literówką", _lista("osba, PESEL", {"PESEL"}, 1, "OSOBA")),
        ("A236", "ta sama literówka dwa razy", _lista("emial,PESEL,emial", {"PESEL"}, 2, "EMAIL")),
        ("A236", "bez przecinka", _lista("PESEL IBAN, PHONE", {"PHONE"}, 1, "1 of 2")),
        ("A236", "nazwisko w polu ustawień", _lista("PESEL, Ewald Żółw", {"PESEL"}, 1, "2 of 2")),
        ("A236", "koniec wiersza we wpisie", _lista("PESEL, Żółw\nERROR x", {"PESEL"}, 1)),
        ("A236", "same dobre nazwy", _lista("pesel, OSOBA; gps,,", {"PESEL", "PERSON", "COORDINATES"}, 0)),
    )
)  # fmt: skip


if __name__ == "__main__":
    w2.PROBY[:] = PROBY
    raise SystemExit(w2.main())
