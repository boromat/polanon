r"""Nowe warianty wejścia dla napraw z R53, wymyślone w R54.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja9_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed naprawami.
Każda próba kończy się słowem `ok`, `JAWNE`, `NADMIAR` albo `BŁĄD`. Oczekiwania zapisano przed
pierwszym uruchomieniem; numery są zmyślone, a „QQ” to przedrostek, którego NINO nie używa.
Same reguły, bez modelu.
"""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import httpx

sys.path.append(str(Path(__file__).parents[1]))  # za `PYTHONPATH`, który wskazuje badany kod

import weryfikacja2_audytu as w2
from weryfikacja6_audytu import tekst, zostaje

from polanon import MaskedTurn, leaked_tokens
from polanon.docs import extract_text, mask_file

ANONYMIZER = w2.ANONYMIZER
PROBY: list[w2.Proba] = []
NR = "88120034"


# --- teksty, z których dana ma zniknąć -----------------------------------------------------------

UKRYJ: Iterable[tuple[str, ...]] = (
    # A228: pliki i formaty
    ("A228", '"customer_id","total"\n"88120034","15"', NR),
    ("A228", "order\tcustomer_id\ttotal\n1\t88120034\t15", NR),
    ("A228", "| Customer ID | Total |\n|---|---|\n| 88120034 | 15 |", NR),
    ("A228", "lp;contract_number;kwota\n1;NL/4417/26;15\n2;NL/4418/26;20", "4417", "4418"),
    ("A228", "<customer_id>88120034</customer_id>", NR),
    ("A228", '<order customer_id="88120034" total="15"/>', NR),
    ("A228", "<table><tr><th>customer_id</th><th>x</th></tr><tr><td>88120034</td><td>1</td></tr></table>", NR),
    ("A228", "order:\n  customer_id: 88120034\n  total: 15", NR),
    ("A228", "customerId: 88120034", NR),
    ("A228", "CUSTOMER_ID=88120034", NR),
    ("A228", "export CUSTOMER_ID=88120034", NR),
    ("A228", "customer-id: 88120034", NR),
    ("A228", "X-Customer-Id: 88120034", NR),
    # A228: kod
    ("A228", "{'customer_id': 88120034}", NR),
    ("A228", "{customerId: 88120034, total: 15}", NR),
    ("A228", r'{"body": "{\"customer_id\": 88120034}"}', NR),
    ("A228", '{"customer_ids": [88120034, 88120035]}', NR, "88120035"),
    ("A228", '{"customer": {"id": 88120034}}', NR),
    ("A228", "order.customer_id = 88120034", NR),
    ("A228", "if customer_id == 88120034:", NR),
    ("A228", "INFO customer_id=88120034 status=ok", NR),
    # A228: SQL
    ("A228", "select * from o where customer_id = 88120034 and x = 1", NR),
    ("A228", "select * from o where customer_id = 88120034 order by id", NR),
    ("A228", "SELECT * FROM o WHERE c.customer_id = 88120034;", NR),
    ("A228", "SELECT * FROM o WHERE customer_id=88120034\nAND x = 1", NR),
    ("A228", "UPDATE o SET total = 1 WHERE customer_id = 88120034 RETURNING id", NR),
    ("A228", "INSERT INTO o (customer_id, total) VALUES (88120034, 15)", NR),
    ("A228", "DELETE FROM o WHERE contract_number = 'NL/4417/26'", "4417"),
    ("A228", "SELECT * FROM o WHERE customer_id <> 88120034", NR),
    # A228: inne pisownie tych samych nazw
    ("A228", '{"customerID": 88120034}', NR),
    ("A228", '{"CustomerNo": "88120034"}', NR),
    ("A228", '{"numerKlienta": "88120034"}', NR),
    ("A228", '{"idKlienta": 88120034}', NR),
    ("A228", '{"employeeId": 88120034}', NR),
    ("A228", '{"student_number": 88120034}', NR),
    ("A228", '{"vertragsnummer": "NL-4417-26"}', "4417"),
    ("A228", '{"billing_customer_id": 88120034}', NR),
    # A229: numer słownie
    ("A229", "Two Station Road, Leeds", "Station Road"),
    ("A229", "Fifteen Elm Avenue, Flat 3", "Elm Avenue"),
    ("A229", "Twenty One Oak Street, Boston, MA 02108", "Oak Street"),
    ("A229", "ONE MARKET PLAZA, SUITE 300", "MARKET PLAZA"),
    ("A229", "One Hundred Main Street, Springfield, IL 62701", "Main Street"),
    ("A229", "Deliver to Seven Harbour View Road, Apt 12", "Harbour View"),
    # A229: dom z nazwą
    ("A229", "Ivy Lodge, Church Lane, Bath, BA1 1AA", "Ivy Lodge", "Church Lane"),
    ("A229", "Please write to Orchard House, School Lane.", "Orchard House", "School Lane"),
    ("A229", "Address: The Old Vicarage, Church Road, Ely, CB7 4AA", "Vicarage", "Church Road"),
    ("A229", "The Old Rectory, High Street, Ely", "Rectory"),
    # A229: adres bez numeru w innym kraju
    ("A229", "Rose Cottage, Main Street, Dingle, Co. Kerry", "Rose Cottage", "Main Street"),
    ("A229", "Gutshof Lindenau, Dorfstraße, 17291 Prenzlau", "Dorfstraße"),
    ("A229", "Résidence Les Lilas, rue des Acacias, 69003 Lyon", "Acacias"),
    ("A229", "Adres: Leśniczówka Dębina, 14-200 Iława", "Dębina"),
    # A230 i A352: numer brytyjski
    ("A230", "My NINO is QQ654321C and I was born in Leeds", "QQ654321C"),
    ("A230", "The employee's NINO, QQ654321C, was checked", "QQ654321C"),
    ("A230", "NINO (QQ654321C)", "QQ654321C"),
    ("A230", "NINO: QQ-65-43-21-C", "65-43-21"),
    ("A230", "NINO \u2013 QQ654321C", "QQ654321C"),
    ("A230", '{"nino": "QQ654321C"}', "QQ654321C"),
    ("A230", "name;nino\nx;QQ654321C", "QQ654321C"),
    ("A230", "nino=QQ654321C", "QQ654321C"),
    ("A352", "Nino no. QQ654321C", "QQ654321C"),
    ("A352", "NINO number is QQ 65 43 21 C", "65 43 21"),
    ("A352", "National Insurance number: QQ 65 43 21 C", "65 43 21"),
    ("A352", "National Insurance No QQ654321C", "QQ654321C"),
    ("A352", "NI number: QQ654321C", "QQ654321C"),
    ("A352", "NINO NUMBER QQ654321C", "QQ654321C"),
    ("A352", '{"nino_number": "QQ654321C"}', "QQ654321C"),
    # A230: osoba nadal ukryta
    ("A230", "Zadzwoń do Nino Wichrowskiego", "Nino", "Wichrowskiego"),
    ("A230", "Her NINO KOWALSKI file", "KOWALSKI"),
    # A353: adres pod angielskim kluczem
    ("A353", '{"shipping_address": "Lipowa 5"}', "Lipowa 5"),
    ("A353", '{"billingAddress": "Lipowa 5"}', "Lipowa 5"),
    ("A353", '{"streetAddress": "Lipowa 5"}', "Lipowa 5"),
    ("A353", '{"address_line1": "Lipowa 5"}', "Lipowa 5"),
    ("A353", '{"address1": "Lipowa 5"}', "Lipowa 5"),
    ("A353", "id,address\n1,Lipowa 5", "Lipowa 5"),
    ("A353", "<address>Lipowa 5</address>", "Lipowa 5"),
    ("A353", 'address: "Lipowa 5"', "Lipowa 5"),
    ("A353", "UPDATE k SET address = 'Lipowa 5' WHERE id = 7", "Lipowa 5"),
)  # fmt: skip
PROBY.extend(
    (numer, text.replace("\n", "\\n")[:64], tekst(text, *jawne)) for numer, text, *jawne in UKRYJ
)


# --- teksty, które mają zostać -------------------------------------------------------------------

ZOSTAW = (
    ("A228", '{"customer_type": 88120034}'),
    ("A228", '{"customer_id_hash": "a81f3c"}'),
    ("A228", "customer_id BIGINT NOT NULL"),
    ("A228", "customer_id: str"),
    ("A228", "customer_id;total\n17;88120034"),
    ("A228", '{"contract_id": 7, "claim_count": 88120034}'),
    ("A228", "limit = 10000 ORDER BY customer_id"),
    ("A229", "One Direction, Suite 300"),
    ("A229", "Two Way Street, as they say"),
    ("A229", "House of Cards, Season Two"),
    ("A229", "Steak House, Main Course"),
    ("A229", "Four Seasons, Room 512"),
    ("A230", "NINO number is required"),
    ("A230", "Podaj numer NINO."),
    ("A353", '{"ip_address": "eth0"}'),
    ("A353", '{"address": "0x7ffe4417"}'),
    ("A353", '{"address": "localhost:8080"}'),
    ("A353", '{"web_address": "example.com"}'),
)
PROBY.extend(
    (numer, "zostaje: " + text.replace("\n", "\\n")[:55], zostaje(text)) for numer, text in ZOSTAW
)


# --- drogi inne niż zwykły tekst -----------------------------------------------------------------


def _tura(dane: Any, *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        turn = MaskedTurn(ANONYMIZER)
        wyslane = turn.mask_data(dane)
        wynik = w2.ocena(json.dumps(wyslane, ensure_ascii=False), *jawne)
        if wynik != "ok":
            return wynik
        # Liczba wraca jako tekst, tak jak pod „pesel”; poza tym dane mają być te same.
        wrocilo = json.dumps(turn.restore_data(wyslane), ensure_ascii=False).replace('"', "")
        return (
            "ok"
            if wrocilo == json.dumps(dane, ensure_ascii=False).replace('"', "")
            else f"BŁĄD {wrocilo}"
        )

    return sprawdz


def _bramka(content: str, *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        doszlo: list[str] = []

        def provider(request: httpx.Request) -> httpx.Response:
            doszlo.append(request.content.decode())
            return httpx.Response(
                200, json={"choices": [{"message": {"role": "assistant", "content": "ok"}}]}
            )

        body = {"model": "m", "messages": [{"role": "user", "content": content}]}
        asyncio.run(w2.wywolaj(w2.bramka(provider), "POST", "/v1/chat/completions", body=body))
        return w2.ocena("".join(doszlo), *jawne) if doszlo else "BŁĄD nic nie doszło"

    return sprawdz


def _arkusz() -> str:
    import openpyxl

    with tempfile.TemporaryDirectory() as katalog:
        plik, kopia = Path(katalog) / "a.xlsx", Path(katalog) / "b.xlsx"
        skoroszyt = openpyxl.Workbook()
        for wiersz in (
            ["customer_id", "contract_number", "address"],
            [88120034, "NL/4417/26", "Lipowa 5"],
        ):
            skoroszyt.active.append(wiersz)
        skoroszyt.save(plik)
        mask_file(plik, kopia, ANONYMIZER)
        return w2.ocena(extract_text(kopia), NR, "4417", "Lipowa 5")


def _tabela_docx() -> str:
    import docx

    with tempfile.TemporaryDirectory() as katalog:
        plik, kopia = Path(katalog) / "a.docx", Path(katalog) / "b.docx"
        dokument = docx.Document()
        tabela = dokument.add_table(rows=2, cols=2)
        for y, wiersz in enumerate((("customer_id", "address"), (NR, "Lipowa 5"))):
            for x, komorka in enumerate(wiersz):
                tabela.cell(y, x).text = komorka
        dokument.save(plik)
        mask_file(plik, kopia, ANONYMIZER)
        return w2.ocena(extract_text(kopia), NR, "Lipowa 5")


def _haystack() -> str:
    from haystack import Document

    from polanon import InMemoryMappingStore
    from polanon.integrations import haystack as modul

    masker = modul.PolanonDocumentMasker(InMemoryMappingStore(), key=w2._klucz())
    meta = {"customer_id": NR, "contract_number": "NL/4417/26", "address": "Lipowa 5"}
    docs = masker.run(documents=[Document(content="Notatka.", meta=meta)])["documents"]
    return w2.ocena(repr(docs[0].meta), NR, "4417", "Lipowa 5")


def _powtorzony_w_turze() -> str:
    turn = MaskedTurn(ANONYMIZER)
    pierwszy = turn.mask("Umowa nr 12/2024.")
    drugi = turn.mask("Raport 12/2024.")
    if "12/2024" in str(pierwszy) + str(drugi):
        return f"JAWNE {drugi!r}"
    return "ok" if turn.restore(drugi) == "Raport 12/2024." else "BŁĄD odtworzenie"


def _powtorzony_przed_etykieta() -> str:
    wynik = ANONYMIZER.anonymize_sync("Raport 12/2024. Umowa nr 12/2024. Sala 12, rok 2024.")
    if "12/2024" in wynik.anonymized or leaked_tokens(wynik.anonymized, wynik.mapping):
        return f"JAWNE {wynik.anonymized!r}"
    return (
        "ok" if wynik.anonymized.endswith("Sala 12, rok 2024.") else f"NADMIAR {wynik.anonymized!r}"
    )


def _czas_tabeli(naglowek: str, wiersz: str) -> Callable[[], str]:
    """Cztery razy dłuższa tabela ma trwać ok. cztery razy dłużej; próg 8 zostawia miejsce na szum."""

    def czas(ile: int) -> float:
        text = naglowek + "".join(wiersz.format(i=i) for i in range(ile))
        najlepszy = 1e9
        for _ in range(3):
            start = time.process_time()
            ANONYMIZER.anonymize_sync(text)
            najlepszy = min(najlepszy, time.process_time() - start)
        return najlepszy

    def sprawdz() -> str:
        razy = czas(2000) / czas(500)
        return "ok" if razy < 8 else f"BŁĄD {razy:.1f} razy dłużej"

    return sprawdz


PROBY.extend(
    (
        (
            "A228",
            "tura: lista rekordów",
            _tura([{"customer_id": 88120034}, {"customer_id": 88120035}], NR, "88120035"),
        ),
        (
            "A228",
            "tura: lista liczb pod customer_ids",
            _tura({"customer_ids": [88120034, 88120035]}, NR, "88120035"),
        ),
        ("A228", "tura: {customer: {id: ...}}", _tura({"customer": {"id": 88120034}}, NR)),
        (
            "A228",
            "tura: contract_number z literami",
            _tura({"contract_number": "NL/4417/26"}, "4417"),
        ),
        ("A228", "tura: JSON w tekście", _tura({"arguments": '{"customer_id": 88120034}'}, NR)),
        ("A353", "tura: sam address", _tura({"address": "Lipowa 5"}, "Lipowa 5")),
        ("A353", "tura: shipping_address", _tura({"shipping_address": "Lipowa 5"}, "Lipowa 5")),
        ("A230", "tura: nino", _tura({"nino": "QQ654321C"}, "QQ654321C")),
        ("A228", "bramka: JSON w wiadomości", _bramka('{"customer_id": 88120034}', NR)),
        ("A352", "bramka: NINO number", _bramka("NINO number: QQ 65 43 21 C", "65 43 21")),
        (
            "A229",
            "bramka: One Market Plaza",
            _bramka("One Market Plaza, Suite 300", "Market Plaza"),
        ),
        ("A228", "XLSX: trzy kolumny", _arkusz),
        ("A353", "DOCX: tabela", _tabela_docx),
        ("A228", "Haystack: meta", _haystack),
        ("A231", "tura: raport po umowie", _powtorzony_w_turze),
        ("A231", "numer przed swoją etykietą", _powtorzony_przed_etykieta),
        (
            "A159",
            "czas: CSV z cudzysłowami",
            _czas_tabeli('"a","customer_id"\n', '"{i}","8812{i:04d}"\n'),
        ),
        (
            "A159",
            "czas: Markdown",
            _czas_tabeli("| a | address |\n|---|---|\n", "| {i} | Lipowa {i} |\n"),
        ),
        ("A159", "czas: tabulatory", _czas_tabeli("a\tnino\n", "{i}\tQQ{i:06d}C\n")),
    )
)


if __name__ == "__main__":
    w2.PROBY[:] = PROBY
    sys.exit(w2.main())
