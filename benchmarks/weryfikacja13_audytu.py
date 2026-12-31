r"""Nowe warianty wejścia dla ulepszeń z R64-R69 (A430-A459), wymyślone w R70.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja13_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed ulepszeniami.
Każda próba kończy się słowem `ok`, `JAWNE`, `NADMIAR` albo `BŁĄD`. Oczekiwania zapisano przed
pierwszym uruchomieniem, ale po przeczytaniu reguł, więc to nie jest ślepa próba; tę daje
`slepa_audytu.py --zbior slepa_r70`. Same reguły.
"""

# ruff: noqa: E501, RUF001

from __future__ import annotations

import contextlib
import io
import os
from collections.abc import Callable
from typing import Any

import weryfikacja2_audytu as w2
from weryfikacja10_audytu import _arkusz, _bramka, _haystack, _tura, _word, tekst, zostaje

from polanon import InMemoryMappingStore

UKRYJ = (
    # A435: numery osób i dokumenty innych krajów
    ("A435", "Pracownik z Rumunii, CNP: 1870412998877, umowa od maja", "1870412998877"),
    ("A435", "Kierowca (Chorwacja) OIB 44719925501", "44719925501"),
    ("A435", "EGN 8704129988 - Bułgaria", "8704129988"),
    ("A435", "Α.Φ.Μ. / ΑΦΜ 099417556", "099417556"),
    ("A435", "РНОКПП: 3148817729", "3148817729"),
    ("A435", "Henkilötunnus 120487-971K", "120487-971K"),
    ("A435", "TAJ-szám: 119 447 882", "119 447 882"),
    ("A435", "NUSS 28/44175561/09", "28/44175561/09"),
    ("A435", "Rijksregisternummer 87.04.12-977.41", "87.04.12-977.41"),
    ("A435", "Numéro fiscal : 30 17 441 755 612", "30 17 441 755 612"),
    ("A435", "wiza krajowa nr PLD 0441755", "0441755"),
    ("A435", "Zezwolenie na pobyt czasowy i pracę nr WSC-4417/2025", "WSC-4417/2025"),
    ("A435", "Residence permit no. RP4417556", "RP4417556"),
    ("A435", "Aufenthaltstitel Nr. Y44175561", "Y44175561"),
    ("A435", "Паспорт серія КВ 441755", "441755"),
    ("A435", "Certificate subject: SERIALNUMBER=PNOPL-87241299771", "87241299771"),
    ("A435", "organizationIdentifier=VATPL-5250007738", "5250007738"),
    ("A435", "Dowód rejestracyjny DR/BLZ 7719002 zatrzymany", "7719002"),
    ("A435", "Karta pojazdu seria ABD nr 4417222", "4417222"),
    ("A435", "V5C ref. no. 44175561234", "44175561234"),
    # A435: rejestry firm
    ("A435", "RCS Clairval B 417 556 789", "417 556 789"),
    ("A435", "Kiefernholz Bau e.U., FN 417556 k, HG Krautfeld", "417556"),
    ("A435", "REA MF - 4417556", "4417556"),
    ("A435", "Cégjegyzékszám: 01-09-441755", "01-09-441755"),
    ("A435", "J40/4417/2019, CUI RO4417556, SC Teiul SRL", "J40/4417/2019", "4417556"),
    ("A435", "Company no. SC441755", "SC441755"),
    # A435: urodzenie i osoba przed datą
    ("A435", "Ximena Aldearroyo, nacida el 7 de mayo de 1990 en Villaflor", "Ximena Aldearroyo", "7 de mayo de 1990"),
    ("A435", "Data di nascita: 14/03/1982", "14/03/1982"),
    ("A435", "Datum narození 12.7.1983", "12.7.1983"),
    ("A435", "Geboortedatum: 02-11-1995", "02-11-1995"),
    ("A435", "Data nașterii: 03.02.1991", "03.02.1991"),
    ("A435", "Født 14.03.1982 i Lindby", "14.03.1982"),
    ("A435", "Nombre y apellidos: Ximena Aldearroyo", "Ximena Aldearroyo"),
    ("A435", "Amministratore unico: Ubaldo Montefiorino", "Ubaldo Montefiorino"),
    ("A435", "Geschäftsführer: Dietmar Krautwurst, Heike Lindenbaum", "Krautwurst", "Lindenbaum"),
    # A435: adresy skrócone
    ("A435", "Proszę wysłać na: 9 ter, bd. des Acacias, 75998 Montfleur", "des Acacias", "75998", "Montfleur"),
    ("A435", "C/ Almendro 27, 4º A, 28998 Villaflor", "Almendro 27", "28998", "Villaflor"),
    ("A435", "C.so Aurora 14/B, 10199 Montefiore (TO)", "Aurora 14/B", "10199", "Montefiore"),
    ("A435", "nám. Lípy 7, 602 99 Květnov", "Lípy 7", "602 99", "Květnov"),
    ("A435", "Rosenvej 41, 3. th., 2198 Lindby", "Rosenvej 41", "2198", "Lindby"),
    ("A435", "Bergstr. 9\nD-04199 Krautfeld", "Bergstr. 9", "04199", "Krautfeld"),
    ("A435", "Apartado de Correos 417, 28998 Villaflor", "417", "28998", "Villaflor"),
    ("A435", "вул. Вишнева 8, кв. 14, 79998 Липівка", "Вишнева 8", "79998", "Липівка"),
    ("A435", "skrytka pocztowa nr 144, 22-199 Karlinek", "144", "22-199", "Karlinek"),
    # A435: firmy
    ("A435", "MEBLODREW\nul. Sosnowa 8, 05-998 Zalesinek\nNIP: 525-000-77-38", "MEBLODREW"),
    ("A435", "Piekarnia Rumiany Bochen | ul. Młynarska 3 | 11-998 Jeziorek | NIP 5250007738", "Piekarnia Rumiany Bochen"),
    ("A435", "Lp.;Dostawca;NIP;Kwota\n1;Stolarnia Wiórek;5250007738;1200", "Stolarnia Wiórek"),
    ("A435", 'Firma Handlowo-Usługowa "PUCHACZ" Iwo Święch', "PUCHACZ"),
    ("A435", "Gabinet Stomatologiczny Biały Ząbek", "Biały Ząbek"),
    ("A435", "Ragione sociale: Fornaio Montefiorino", "Fornaio Montefiorino"),
    # A435: tablice
    ("A435", "Ola: podaj rejestrację ciągnika\nMarek: WGM 5J27K", "WGM 5J27K"),
    ("A435", "Matrícula del remolque: R-4417-BCD", "R-4417-BCD"),
    # A434
    ("A434", "kontakt@puchacz.net.pl\nREGON 123456785", "123456785"),
    # A431 i A432: pierwsze spojrzenie nie może niczego zgubić
    ("A431", "numer karty 4111-1111-1111-1111", "4111-1111-1111-1111"),
    ("A431", "karta 4111\u00a01111\u00a01111\u00a01111", "4111", "1111\u00a01111"),
    ("A431", "pl61 1090 1014 0000 0712 1981 2874", "1981 2874"),
    ("A431", "PL61\u00a01090\u00a01014\u00a00000\u00a00712\u00a01981\u00a02874", "0712"),
    ("A431", "STEUERNUMMER 21/815/08150", "21/815/08150"),
    ("A431", "Vın: WVWZZZ1JZXW000001", "WVWZZZ1JZXW000001"),
    ("A431", "KSIĘGĄ WIECZYSTĄ NR WA1M/00417556/9", "00417556"),
    ("A431", "Tel. +48\u00a0601\u00a0234\u00a0567", "601"),
    ("A431", "Şort code 20-44-17, ſort code 20-44-18", "20-44-18"),
)  # fmt: skip

ZOSTAW = (
    ("A435", "Przepis CNP w tokarce, program 1870412"),
    ("A435", "OIB to numer podatkowy w Chorwacji"),
    ("A435", "wizyta nr 3 i wiza na 90 dni"),
    ("A435", "Rada nadzorcza, FN 9 mm, wkręt 41755"),
    ("A435", "RCS i MMS wysyłamy w paczkach po 100 000"),
    ("A435", "Company: 250 employees, SC 12 connector"),
    ("A435", "Strona 12, 2026 Kwartał IV"),
    ("A435", "W hali 4, 10000 Sztuk palet"),
    ("A435", "Normy: DIN 4109, EN 60204, ISO 12100"),
    ("A435", "Rynek 2026 rośnie o 12% rocznie"),
    ("A435", "Director: vacant; Vorstand: siehe Anlage"),
    ("A435", "Nazwa firmy: brak"),
    ("A435", "Lp;Towar;kod\n1;Deska;41755\n2;Belka;41756"),
    ("A435", "podaj kody części\nTKI 4K82J, moduł"),
    ("A435", "V.1 i v.2 planu, etap 3, 15000 Sztuk"),
    ("A432", "a;b;c\n12;45;678901\n13;46;678902"),
    ("A434", "Zobacz www.example.pl NOWOŚCI 2026"),
)

PROBY = [
    (numer, text.replace("\n", "\\n")[:64], tekst(text, *jawne)) for numer, text, *jawne in UKRYJ
]
PROBY.extend(
    (numer, "zostaje: " + text.replace("\n", "\\n")[:55], zostaje(text)) for numer, text in ZOSTAW
)


def _ze_znanymi(text: str, *jawne: str, osob: int = 1600) -> Callable[[], str]:
    """A430: wartość z długiego mapowania ma zniknąć z tekstu i być w `leaked_tokens`."""

    def sprawdz() -> str:
        from polanon import Anonymizer, default_guards, leaked_tokens

        mapping = {f"<OSOBA_{n}>": f"Wymysław Zmyślak{_slowo(n)}" for n in range(1, osob)}
        mapping |= {
            "<OSOBA_9001>": "Żaneta Ćwiękała-Łoś",
            "<TELEFON_1>": "601 234 567",
            "<HASLO_1>": "Zi#9",
            "<EMAIL_1>": "z.los@example.com",
            "<OSOBA_9002>": "Li Ós",
        }
        out = Anonymizer(default_guards(with_ner=False)).anonymize_sync(text, mapping).anonymized
        if not leaked_tokens(text, mapping):
            return "JAWNE: leaked_tokens nic nie widzi"
        return w2.ocena(out, *jawne)

    return sprawdz


def _slowo(n: int) -> str:
    return "".join(chr(ord("a") + (n // 26**k) % 26) for k in range(3))


def _odmowa(program: str, *opcje: str) -> Callable[[], str]:
    """A443, A444: opcja, która nic by nie zrobiła, albo zły limit kończy się kodem 2 i nazwą opcji."""

    def sprawdz() -> str:
        if program == "polanon":
            from polanon.__main__ import main
        else:
            from polanon.gateway.__main__ import main
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                kod = main(list(opcje))
        except SystemExit as stop:
            kod = stop.code
        if kod != 2 or opcje[0] not in err.getvalue():
            return f"BŁĄD: kod {kod}, {err.getvalue()[-80:]!r}"
        return "ok"

    return sprawdz


class Sklad(InMemoryMappingStore):
    """Skład mapowań, który da się zapisać razem z potokiem."""

    def to_dict(self) -> dict[str, Any]:
        """Zapis bez ustawień."""
        return {"type": f"{__name__}.Sklad", "init_parameters": {}}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Sklad:
        """Pusty skład."""
        return cls()


def _haystack_ustawienia() -> str:
    """A414: `enabled` i `allowlist` działają także po zapisie i wczytaniu maskownika."""
    from haystack import Document, Pipeline

    from polanon.integrations.haystack import PolanonDocumentMasker

    text = "Iwo Święch, Hurtownia Puchacz sp. z o.o., tel. 601 234 567"
    os.environ["POLANON_KEY"] = bytes(range(32)).hex()
    masker = PolanonDocumentMasker(
        Sklad(),
        with_ner=False,
        enabled=["PHONE", "ORG"],
        allowlist=["Hurtownia Puchacz sp. z o.o."],
    )
    pipeline = Pipeline()
    pipeline.add_component("mask", masker)
    allowed = ["polanon.integrations.haystack", __name__]
    loaded = Pipeline.loads(pipeline.dumps(), allowed_modules=allowed).get_component("mask")
    for one in (masker, loaded):
        out = one.run([Document(content=text)])["documents"][0].content
        if "601 234 567" in out:
            return "JAWNE: " + out
        if "Iwo Święch, Hurtownia Puchacz" not in out:
            return "NADMIAR: " + out
    return "ok"


def _ustepy() -> str:
    """A456: odpowiedź o całym dokumencie wraca, a raport liczy tokeny ze wszystkich ustępów."""
    from polanon import Anonymizer, default_guards
    from polanon.report import replacement_report

    chunks = Anonymizer(default_guards(with_ner=False)).mask_chunks(
        ["PESEL 44051401359, tel. 601 234 567", "Oddzwonić: 601 234 567, a.b@example.com"]
    )
    if chunks.restore(" | ".join(chunks.texts)) != (
        "PESEL 44051401359, tel. 601 234 567 | Oddzwonić: 601 234 567, a.b@example.com"
    ):
        return "BŁĄD: restore"
    razem = sum(item.occurrences or 0 for item in replacement_report(chunks))
    return "ok" if razem == 4 else f"BŁĄD: raport liczy {razem}, a tokeny są 4"


def _pamiec() -> str:
    """A454, A455: 0 dociera do detektora modelu, a `None` jest odrzucane przy budowie."""
    from polanon.guards.ner import NerGuard

    if NerGuard(cache_texts=0).cache_texts != 0:
        return "BŁĄD: 0 nie dociera"
    try:
        NerGuard(cache_texts=None)  # type: ignore[arg-type]
    except TypeError as error:
        return "ok" if "cache_texts" in str(error) else f"BŁĄD: {error}"
    return "BŁĄD: None przyjęte"


def _formula(przed: str, po: str) -> Callable[[], str]:
    """A459: nazwa arkusza innego pliku w kopii ma apostrof przed numerem pliku."""

    def sprawdz() -> str:
        import tempfile
        from pathlib import Path

        import openpyxl

        from polanon import Anonymizer, default_guards
        from polanon.docs import mask_file

        with tempfile.TemporaryDirectory() as folder:
            source, copy = Path(folder, "a.xlsx"), Path(folder, "b.xlsx")
            book = openpyxl.Workbook()
            book.active["A1"], book.active["B1"] = "Iwo Święch", przed
            book.save(source)
            mask_file(source, copy, Anonymizer(default_guards(with_ner=False)))
            out = str(openpyxl.load_workbook(copy).active["B1"].value)
        return "ok" if out == po else f"BŁĄD: {out}"

    return sprawdz


PROBY.extend(
    (
        ("A430", "1600 osób: wersaliki", _ze_znanymi("DZWONIŁA ŻANETA ĆWIĘKAŁA-ŁOŚ", "ŻANETA", "ŁOŚ")),
        ("A430", "1600 osób: rozbite przez koniec wiersza", _ze_znanymi("Żaneta\r\nĆwiękała-Łoś", "Żaneta", "Łoś")),
        ("A430", "1600 osób: telefon z kropkami", _ze_znanymi("nr 601.234.567", "601.234.567")),
        ("A430", "1600 osób: telefon sklejony", _ze_znanymi("x601234567x", "601234567")),
        ("A430", "1600 osób: miękkie łączniki", _ze_znanymi("Ć\u00adwiękała-\u00adŁoś przyszła", "kała")),
        ("A430", "1600 osób: krótkie hasło na końcu", _ze_znanymi("ustaw Zi#9", "Zi#9")),
        ("A430", "1600 osób: krótkie nazwisko", _ze_znanymi("Li Ós", "Li Ós")),
        ("A430", "1600 osób: e-mail wersalikami", _ze_znanymi("Z.LOS@EXAMPLE.COM", "Z.LOS")),
        ("A430", "1600 osób: znaki o pełnej szerokości", _ze_znanymi("tel ６０１ ２３４ ５６７", "６０１")),
        ("A430", "3 osoby i długi tekst", _ze_znanymi("Opis bez danych. " * 80 + "Żaneta Ćwiękała-Łoś", "Łoś", osob=3)),
        ("A435", "tura: numer pod etykietą", _tura({"opis": "CNP 1870412998877"}, "1870412998877")),
        ("A435", "bramka: adres", _bramka("Rosenvej 41, 3. th., 2198 Lindby", "Rosenvej 41", "Lindby")),
        ("A435", "XLSX: kolumna Kontrahent", _arkusz([["Kontrahent", "NIP"], ["Stolarnia Wiórek", "5250007738"]], "Stolarnia Wiórek")),
        ("A435", "XLSX: kod obok miasta", _arkusz([["miasto", "kod"], ["Lindby", "41037"]], "41037", "Lindby")),
        ("A435", "DOCX: akapit i tabela", _word("OIB 44719925501", [["Dostawca", "NIP"], ["Stolarnia Wiórek", "5250007738"]], "44719925501", "Stolarnia Wiórek")),
        ("A435", "Haystack: treść i meta", _haystack({"uwagi": "CNP 1870412998877"}, "1870412998877")),
        ("A443", "polanon --spacy-model bez --ner", _odmowa("polanon", "--spacy-model", "pl_core_news_md", "tekst")),
        ("A443", "to samo z domyślną nazwą i plikiem", _odmowa("polanon", "--spacy-model", "pl_core_news_md", "--file", "x")),
        ("A443", "bramka: --fastpdn-dir bez --arbiter", _odmowa("bramka", "--fastpdn-dir", "/tmp/nie-ma", "--rules-only")),  # noqa: S108
        ("A444", "bramka: --max-calls -1", _odmowa("bramka", "--max-calls", "-1")),
        ("A444", "bramka: --timeout nan", _odmowa("bramka", "--timeout", "nan")),
        ("A414", "Haystack: enabled i allowlist, także po zapisie", _haystack_ustawienia),
        ("A454", "cache_texts: 0 i None", _pamiec),
        ("A456", "MaskedChunks: restore i raport", _ustepy),
        ("A459", "zakres arkuszy innego pliku", _formula("=SUM([1]Święch:Zima!B2)", "=SUM('[1]<OSOBA_2>:Zima'!B2)")),
        ("A459", "jeden arkusz innego pliku", _formula("=[1]Święch!B2", "='[1]<OSOBA_2>'!B2")),
    )
)  # fmt: skip


if __name__ == "__main__":
    w2.PROBY[:] = PROBY
    raise SystemExit(w2.main())
