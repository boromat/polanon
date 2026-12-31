r"""Próby obejścia napraw z R10 i R11, wymyślone w R12: żadnej nie było w testach tamtych rund.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja_audytu.py [NUMER ...] [CZĘŚĆ/ILE]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed naprawami.
Każda próba kończy się słowem `ok`, `JAWNE` (dana wyszła), `NADMIAR` (ukryto coś, co daną nie jest)
albo `BŁĄD`.
"""

# ruff: noqa: D103, C417, E501

from __future__ import annotations

import asyncio
import datetime
import io
import json
import signal
import sys
import tempfile
import threading
import time
import zipfile
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx

import polanon
from polanon import Anonymizer, MaskedTurn, default_guards, leaked_tokens
from polanon.gateway import payloads
from polanon.policy import enabled_entities

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
PESEL = "50810112354"
HELD = "Kontakt: jan.testowy@example.com"
Proba = tuple[str, str, Callable[[], str]]
PROBY: list[Proba] = []


def turn() -> MaskedTurn:
    return MaskedTurn(ANONYMIZER)


def ocena(out: str, jawne: tuple[str, ...], zostaje: tuple[str, ...] = ()) -> str:
    """Werdykt: czego nie wolno było wypuścić i co miało zostać bez zmian."""
    wyszlo = [one for one in jawne if one in out]
    zniklo = [one for one in zostaje if one not in out]
    if wyszlo:
        return f"JAWNE {wyszlo}: {out[:110]}"
    return f"NADMIAR {zniklo}: {out[:110]}" if zniklo else "ok"


def tekst(numer: str, text: str, *jawne: str, zostaje: tuple[str, ...] = ()) -> None:
    PROBY.append(
        (
            numer,
            text.replace("\n", "\\n").replace("\t", "\\t").replace("\u00a0", "[nbsp]")[:70],
            lambda: ocena(ANONYMIZER.anonymize_sync(text).anonymized, jawne, zostaje),
        )
    )


def dane(
    numer: str, record: Any, *jawne: str, zostaje: tuple[str, ...] = (), przedtem: str = ""
) -> None:
    def proba() -> str:
        one = turn()
        if przedtem:
            one.mask(przedtem)
        return ocena(str(one.mask_data(record, default=str)), jawne, zostaje)

    PROBY.append((numer, (przedtem + " -> " if przedtem else "") + str(record)[:80], proba))


# --- A71: DOCX, którego tekstu nie widać ---------------------------------------------------------

ZWYKLA = b"http://schemas.openxmlformats.org/wordprocessingml/2006/main"
STRICT = b"http://purl.oclc.org/ooxml/wordprocessingml/main"


def docx(zmiana: Callable[[str, bytes], bytes]) -> Callable[[], str]:
    def proba() -> str:
        from docx import Document

        from polanon.docs import UnsupportedFileError, mask_file

        with tempfile.TemporaryDirectory() as folder:
            document = Document()
            document.add_paragraph("Umowa bez danych.")
            document.sections[0].header.paragraphs[0].text = f"PESEL {PESEL}"
            plain = io.BytesIO()
            document.save(plain)
            source, target = Path(folder, "a.docx"), Path(folder, "b.docx")
            with zipfile.ZipFile(plain) as old, zipfile.ZipFile(source, "w") as new:
                for name in old.namelist():
                    new.writestr(name, zmiana(name, old.read(name)))
            try:
                mask_file(source, target, ANONYMIZER)
            except UnsupportedFileError as exc:
                return f"ok (odmowa: {exc})"[:60]
            with zipfile.ZipFile(target) as copy:
                whole = "".join(copy.read(n).decode("utf-8", "replace") for n in copy.namelist())
            return ocena(whole, (PESEL,))

    return proba


def typ(stary: bytes, nowy: bytes) -> Callable[[str, bytes], bytes]:
    return lambda name, data: data.replace(stary, nowy) if name == "[Content_Types].xml" else data


def naglowek(stary: bytes, nowy: bytes) -> Callable[[str, bytes], bytes]:
    return lambda name, data: data.replace(stary, nowy) if name.startswith("word/header") else data


PROBY += [
    ("A71", "zwykły plik (kontrola)", docx(lambda name, data: data)),
    ("A71", "nagłówek z nieznanym typem treści", docx(typ(b".header+xml", b".naglowek+xml"))),
    ("A71", "nagłówek z typem application/xml", docx(
        typ(b"application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml",
            b"application/xml"))),
    ("A71", "typ treści wielkimi literami", docx(typ(b".header+xml", b".HEADER+XML"))),
    ("A71", "treść główna z typem .docm", docx(typ(
        b"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
        b"application/vnd.ms-word.document.macroEnabled.main+xml"))),
    ("A71", "nagłówek w wymyślonej przestrzeni nazw", docx(naglowek(ZWYKLA, b"urn:inna"))),
    ("A71", "Strict bez końcowego „main”", docx(naglowek(ZWYKLA, STRICT[:-5]))),
    ("A71", "zwykły korzeń, akapity w innej przestrzeni", docx(
        lambda name, data: data.replace(b"<w:p>", b'<q:p xmlns:q="urn:q">')
        .replace(b"<w:p ", b'<q:p xmlns:q="urn:q" ').replace(b"</w:p>", b"</q:p>")
        if name.startswith("word/header") else data)),
]  # fmt: skip


def xlsx_strict() -> str:
    from openpyxl import Workbook

    from polanon.docs import UnsupportedFileError, mask_file

    book = Workbook()
    book.active["A1"] = f"PESEL {PESEL}"
    plain = io.BytesIO()
    book.save(plain)
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder, "a.xlsx"), Path(folder, "b.xlsx")
        with zipfile.ZipFile(plain) as old, zipfile.ZipFile(source, "w") as new:
            for name in old.namelist():
                data = old.read(name)
                data = data.replace(
                    b"http://schemas.openxmlformats.org/spreadsheetml/2006/main",
                    b"http://purl.oclc.org/ooxml/spreadsheetml/main",
                )
                new.writestr(name, data)
        try:
            mask_file(source, target, ANONYMIZER)
        except UnsupportedFileError as exc:
            return f"ok (odmowa: {exc})"[:60]
        with zipfile.ZipFile(target) as copy:
            whole = "".join(copy.read(n).decode("utf-8", "replace") for n in copy.namelist())
        return ocena(whole, (PESEL,), ("PESEL_1",))


PROBY.append(("A71", "XLSX zapisany jako Strict", xlsx_strict))

# --- A40: pola, których bramka nie zna -----------------------------------------------------------

OK = [{"role": "user", "content": "ok"}]


def pole(rodzaj: str, nazwa: str, body: dict[str, Any], zostaje: tuple[str, ...] = ()) -> None:
    def proba() -> str:
        mask = getattr(payloads, f"mask_{rodzaj}_request")
        out = mask(turn(), {"model": "m", **body})
        return ocena(json.dumps(out, ensure_ascii=False), ("jan.testowy",), zostaje)

    PROBY.append(("A40", f"{rodzaj}: {nazwa}", proba))


OPIS = {"type": "object", "properties": {"a": {"type": "string", "description": HELD}}}
pole(
    "chat",
    "response_format json_object ze schematem (Together, Fireworks)",
    {"messages": OK, "response_format": {"type": "json_object", "schema": OPIS}},
)
pole(
    "chat",
    "response_format z opisem obok json_schema",
    {
        "messages": OK,
        "response_format": {
            "type": "json_schema",
            "description": HELD,
            "json_schema": {"name": "x", "schema": {}},
        },
    },
)
pole(
    "chat",
    "response_format structural_tag",
    {
        "messages": OK,
        "response_format": {
            "type": "structural_tag",
            "structures": [{"begin": HELD, "schema": OPIS, "end": "x"}],
        },
    },
)
pole("chat", "response_format jako tekst", {"messages": OK, "response_format": HELD})
pole("chat", "guided_regex", {"messages": OK, "guided_regex": HELD})
pole("chat", "guided_grammar", {"messages": OK, "guided_grammar": f'root ::= "{HELD}"'})
pole(
    "chat",
    "nieznane pole bloku tekstu",
    {"messages": [{"role": "user", "content": [{"type": "text", "text": "ok", "tytul": HELD}]}]},
)
pole(
    "chat",
    "nieznane pole tool_calls",
    {
        "messages": [
            *OK,
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "1",
                        "type": "function",
                        "note": HELD,
                        "function": {"name": "f", "arguments": "{}", "opis": HELD},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "1", "content": "ok"},
        ]
    },
)
pole("chat", "tools jako słownik, nie lista", {"messages": OK, "tools": {"a": {"d": HELD}}})
pole(
    "chat",
    "documents z polem type i name",
    {"messages": OK, "documents": [{"type": "text", "name": HELD, "id": HELD}]},
)
pole("chat", "stop w tablicy tablic", {"messages": OK, "stop": [["Human:", HELD]]}, ("Human:",))
pole("chat", "stop „Human: ” z daną", {"messages": OK, "stop": f"\n\nHuman: {HELD}"})
pole(
    "chat",
    "stop odmieniony zapis roli",
    {"messages": OK, "stop": ["<|im_end|>", "USER :"]},
    ("<|im_end|>", "USER :"),
)
pole("responses", "text z polem obok format", {"input": "ok", "text": {"uwaga": HELD}})
pole(
    "responses",
    "text.format z opisem",
    {
        "input": "ok",
        "text": {
            "format": {"type": "json_schema", "name": "x", "schema": OPIS, "description": HELD}
        },
    },
)
pole(
    "responses",
    "prompt z polem obok variables",
    {"input": "ok", "prompt": {"id": "p", "variables": {"a": HELD}, "notatka": HELD}},
)
pole(
    "responses",
    "nieznane pole elementu input",
    {"input": [{"type": "message", "role": "user", "content": "ok", "notatka": HELD}]},
)
pole(
    "messages",
    "output_config z polem obok format",
    {"messages": OK, "output_config": {"effort": "high", "notatka": HELD}},
    ('"high"',),
)
pole(
    "messages",
    "context_management: instrukcje streszczania",
    {
        "messages": OK,
        "context_management": {"edits": [{"type": "compact_20260112", "instructions": HELD}]},
    },
    ("compact_20260112",),
)
pole("messages", "nieznane pole wiadomości", {"messages": [{**OK[0], "notatka": HELD}]})
pole(
    "messages",
    "nieznane pole bloku system",
    {"messages": OK, "system": [{"type": "text", "text": "ok", "notatka": HELD}]},
)
pole(
    "messages",
    "nieznane pole tool_use",
    {
        "messages": [
            *OK,
            {
                "role": "assistant",
                "content": [
                    {"type": "tool_use", "id": "1", "name": "f", "input": {}, "notatka": HELD}
                ],
            },
            {
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": "1", "content": "ok", "notatka": HELD}
                ],
            },
        ]
    },
)
pole("embeddings", "pole tytułu i zagnieżdżone", {"input": ["ok"], "title": HELD, "x": [[HELD]]})

pole(
    "responses",
    "nieznane pole elementu bez type",
    {"input": [{"role": "user", "content": "ok", "notatka": HELD}]},
)
pole(
    "responses",
    "nieznane pole wywołania i jego wyniku",
    {
        "input": [
            {"type": "function_call", "call_id": "1", "name": "f", "arguments": "{}", "a": HELD},
            {"type": "function_call_output", "call_id": "1", "output": "ok", "b": HELD},
        ]
    },
)
pole("messages", "pole name wiadomości", {"messages": [{**OK[0], "name": HELD}]})
pole(
    "chat",
    "wiadomość z type, id wywołania i podpis dostawcy",
    {
        "messages": [
            *OK,
            {
                "type": "message",
                "role": "assistant",
                "content": "ok",
                "tool_calls": [
                    {
                        "id": "call_600700800",
                        "type": "function",
                        "function": {"name": "f", "arguments": "{}"},
                        "extra_content": {"google": {"thought_signature": "Ab+601234567/x"}},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "call_600700800", "content": "ok"},
        ]
    },
    ('"id": "call_600700800"', "Ab+601234567/x"),
)

# --- A09: poświadczenie pod kluczem w cudzysłowie ------------------------------------------------

for zapis in (
    '{"pass": "Zima2026!"}', '{"db_pass": "Zima2026!"}', '{"userPass":"Zima2026!"}',
    '{\\"password\\": \\"Zima2026!\\"}', '{\\\\\\"password\\\\\\": \\\\\\"Zima2026!\\\\\\"}',
    '{"password":\n                              "Zima2026!"}', '{"password"\u00a0:\u00a0"Zima2026!"}',
    '{"PASSWORD_2": "Zima2026!"}', '{"spring.datasource.password": "Zima2026!"}',
    '{"db:password": "Zima2026!"}', '{"db/password": "Zima2026!"}', '{"@password": "Zima2026!"}',
    '{"passwords": ["Zima2026!"]}', '{"password": {"value": "Zima2026!"}}',
    '{„password”: „Zima2026!”}', '{“password”: “Zima2026!”}', '{`password`: `Zima2026!`}',
    '{"hasłem": "Zima2026!"}', '{"HASŁO": "Zima2026!"}', '{"userpassword": "Zima2026!"}',
    '{"mypasswd1": "Zima2026!"}', '{"password" => "Zima2026!"}',
    '{"credentials": {"user": "x", "pwd": "Zima2026!"}}', '{"kod dostępu": "Zima2026!"}',
):  # fmt: skip
    tekst("A09", zapis, "Zima2026!")
tekst("A09", '{"password": "12.03.1985"}', "12.03.1985")
tekst("A09", '{"password": "1985-03-12"}', "1985-03-12")
tekst("A09", '{"password": "Zi\\"ma2026"}', "ma2026", 'Zi\\"')
tekst("A09", '{"x-api-key": "abcd1234efgh"}', "abcd1234efgh")
tekst("A09", '{"apiKeyV2": "abcd1234efgh"}', "abcd1234efgh")
tekst("A09", '{"jwt_token_value": "abcd1234efgh"}', "abcd1234efgh")
tekst("A09", '{"pinCode": "4321"}', "4321")
tekst("A09", '{"password_reset_at": "2026-05-31", "password_change": "2026-01-05"}',
      zostaje=("2026-05-31",))  # fmt: skip
tekst(
    "A09",
    '{"data_zmiany_hasla": "2026-01-05", "first_pass": "done", "compass": "North-West", "x": 1}',
    zostaje=("2026-01-05", "done", "North-West"),
)
tekst(
    "A09", '{"liczba_haseł": 1200, "password_change": "2026-01-05"}', zostaje=("1200", "2026-01-05")
)
dane("A09", {"password": {"min_length": 8, "policy": "strong-2026"}}, zostaje=("strong-2026",))
dane("A09", {"password": {"value": "Zima2026!"}}, "Zima2026!")
dane("A09", {"pass": "Zima2026!"}, "Zima2026!")
dane("A09", {"db_pass": "Zima2026!"}, "Zima2026!")
dane("A09", {"password": "12.03.1985"}, "12.03.1985")
dane("A09", {"password": "Zi\"m'a2026"}, "a2026", "Zi")
dane("A09", {"password": "Zima\n2026!"}, "2026!", "Zima")
dane("A09", {"password": "Zima\\"}, "Zima")
dane("A09", {"password": b"Zima2026!"}, "Zima2026!")
dane("A09", {"token_limit": 4096, "secretary": "Zima2026x", "spinner": 4321, "pinned": 1234},
     zostaje=("4096", "Zima2026x", "4321", "1234"))  # fmt: skip

# --- A61: identyfikatory zapisane jako liczba ----------------------------------------------------

dane("A61", {"pesel": 44051401358}, "44051401358")
dane("A61", {"PESEL_klienta": 44051401359}, "44051401359")
dane("A61", {"peselMatki": 44051401359.0}, "44051401359")
dane("A61", {"nip": 5260250275}, "5260250275")
dane("A61", {"vat_id": 5260250274}, "5260250274")
dane("A61", {"tel_kom": 601234567}, "601234567")
dane("A61", {"phoneNumber": 48601234567}, "601234567")
dane("A61", {"mobileNo": 601234567}, "601234567")
dane("A61", {"cellphone": 601234567}, "601234567")
dane("A61", {"telefon": 221234567}, "221234567")
dane("A61", {"telefon": {"numer": 601234567}}, "601234567")
dane("A61", {"regon": 123456785}, "123456785")
dane("A61", {"telefon": Decimal("601234567")}, "601234567")
dane("A61", {"pesel": Decimal("44051401359")}, "44051401359")
dane("A61", {"x": 601234567}, "601234567", przedtem="Dzwonił (+48) 601 234 567.")
dane("A61", {"x": 601234567}, "601234567", przedtem="Dzwonił 0048 601 234 567.")
dane("A61", {"x": 48601234567}, "601234567", przedtem="Tel. 601-234-567")
dane("A61", {"x": 221234567}, "221234567", przedtem="Tel. (22) 123 45 67")
dane("A61", {"x": 601234568, "y": 60123456}, zostaje=("601234568", "60123456"),
     przedtem="Tel. 601-234-567")  # fmt: skip
dane("A61", {"telefony": 3, "account_balance": 123456789012, "card_count": 12, "nip_ok": 1},
     zostaje=("3", "123456789012", "12"))  # fmt: skip


def kontrola(before: str, payload: Any, ma_znalezc: bool = True) -> None:
    def proba() -> str:
        one = turn()
        one.mask(before)
        found = leaked_tokens(payload, one.mapping)
        return "ok" if bool(found) == ma_znalezc else f"JAWNE leaked_tokens={found}"

    PROBY.append(("A61", f"leaked_tokens: {before} -> {payload}", proba))


kontrola("Tel. (+48) 601 234 567", {"x": 601234567})
kontrola("Tel. 0048 601 234 567", {"x": 601234567})
kontrola("Tel. 601 234 567", {"x": '{"y": [601234567]}'})
kontrola("Tel. 601 234 567", {"x": 601234568}, ma_znalezc=False)

# --- A59: data urodzenia jako obiekt -------------------------------------------------------------

DZIEN = datetime.date(1985, 3, 12)
dane("A59", {"data_urodzenia": datetime.datetime(1985, 3, 12, 10, 30)}, "1985")
dane("A59", {"data_urodzenia": datetime.datetime(1985, 3, 12, tzinfo=datetime.UTC)}, "1985")
dane("A59", {"Data urodzenia": DZIEN}, "1985")
dane("A59", {"data_urodzenia_klienta": DZIEN}, "1985")
dane("A59", {"patientBirthDate": DZIEN}, "1985")
dane("A59", {"data_urodzenia": "1985-03-12", "x": 1}, "1985")
dane("A59", {"client": {"dob": DZIEN}}, "1985")
dane("A59", {"data_ur": DZIEN}, "1985")
dane("A59", {"data_urodzenia": {"value": DZIEN}}, "1985")
dane("A59", {"data_urodzenia": 19850312}, "19850312")
dane("A59", {"data_urodzenia": "12/03/1985"}, "1985")
dane("A59", {"data_zawarcia": DZIEN, "miejsce_urodzenia_id": 4}, zostaje=("1985-03-12",))

# --- A22: kwota albo telefon ---------------------------------------------------------------------

tekst("A22", "Imię\tTelefon\tWaluta\nJan\t601234567\tPLN\nEwa\t602234567\tEUR", "601234567",
      "602234567")  # fmt: skip
tekst("A22", "Jan Nowak, 601234567\tEUR", "601234567")
tekst("A22", "telefon kontaktowy 601 234 567 zł", "601 234 567")
tekst("A22", "Tel. do Jana: 601 234 567 osób", "601 234 567")
tekst("A22", "Zadzwoń: 601 234 567 złe godziny", "601 234 567")
tekst("A22", "Numer 601 234 567 EUROPA", "601 234 567")
tekst("A22", "Kontakt 601 234 567\nzł 20", "601 234 567")
tekst("A22", "+48 601 234 567 zł", "601 234 567")
tekst("A22", "Budżet 123\u00a0456\u00a0789\u00a0zł", zostaje=("123\u00a0456\u00a0789",))
tekst("A22", "Jan,601234567,50 zł", "601234567")
tekst("A22", "Kontakt: Jan Nowak, 601 234 567 zł", "601 234 567")
tekst("A22", "Budżet 123.456.789 zł", zostaje=("123.456.789",))
tekst("A22", "Budżet 123 456 789 ZŁ", zostaje=("123 456 789",))

# --- A23: słowo zamiast hasła --------------------------------------------------------------------

tekst("A23", 'password = os.environ.get("DB_PASSWORD", "Zima2026!")', "Zima2026!")
tekst("A23", 'password = os.getenv("DB_PASSWORD", "Zima2026!")', "Zima2026!")
tekst("A23", "password = os.environ.get('DB_PASSWORD') or 'Zima2026!'", "Zima2026!")
tekst("A23", 'const password = process.env.DB_PASS || "Zima2026!"', "Zima2026!")
tekst("A23", "password: none2026", "none2026")
tekst("A23", "password: String1", "String1")
tekst("A23", "hasło: value!", "value!")
tekst("A23", "Hasło: minimum 8", zostaje=("minimum 8",))
tekst("A23", "Hasło: maximum8!", "maximum8!")
tekst("A23", "password: None.", zostaje=("None",))
tekst("A23", "password: str = None", zostaje=("str",))
tekst("A23", "password: Optional[str] = None", zostaje=("Optional",))
tekst("A23", "Hasło: min. 8 znaków", zostaje=("min.",))
tekst("A23", "Hasło: co najmniej 8 znaków", zostaje=("co najmniej 8",))

# --- A31 i A88: ustawienia -----------------------------------------------------------------------


def typy(stored: str, expected: set[str] | None) -> None:
    def proba() -> str:
        try:
            found: set[str] | None = enabled_entities(stored)
        except ValueError:
            found = None
        return "ok" if found == expected else f"JAWNE wyszło {found}"

    PROBY.append(("A31", repr(stored), proba))


typy("Osoba;pesel", {"PERSON", "PESEL"})
typy("PERSON\nPESEL", None)
typy("person,\n\tpesel\r\n", {"PERSON", "PESEL"})
typy('["PERSON", "PESEL"]', None)
typy("PERSON,PESEL.", {"PERSON"})
typy(";;,", set())
typy("<OSOBA_1>", None)


def z_generatora(nazwa: str, build: Callable[[], Anonymizer], zostaje: tuple[str, ...]) -> None:
    def proba() -> str:
        one = build()
        text = f"Firma Kwant, PESEL {PESEL}, a@example.com"
        outs = [one.anonymize_sync(text).anonymized for _ in range(2)]
        return ocena(outs[1], (PESEL,), zostaje) if outs[0] == outs[1] else f"JAWNE {outs}"

    PROBY.append(("A88", nazwa, proba))


def strazniki() -> Iterator[Any]:
    yield from default_guards(with_ner=False)


z_generatora("funkcja generująca", lambda: Anonymizer(strazniki()), ())
z_generatora("krotka i map()", lambda: Anonymizer(map(lambda g: g, tuple(strazniki()))), ())
z_generatora("filter()", lambda: Anonymizer(filter(None, strazniki())), ())
z_generatora("enabled z generatora", lambda: Anonymizer(
    strazniki(), enabled=(t for t in ["PESEL"])), ("a@example.com",))  # fmt: skip


def zmieniona_lista() -> str:
    guards = list(strazniki())
    one = Anonymizer(guards)
    guards.clear()
    return ocena(one.anonymize_sync(f"PESEL {PESEL}").anonymized, (PESEL,))


PROBY.append(("A88", "lista opróżniona po utworzeniu", zmieniona_lista))


def znane_z_generatora() -> str:
    one = ANONYMIZER.turn(known=(v for v in ["Kwantex"]))
    outs = [one.mask("Firma Kwantex"), one.mask("Znów Kwantex")]
    return ocena(" ".join(outs), ("Kwantex",))


PROBY.append(("A88", "known= z generatora, dwa teksty", znane_z_generatora))

# --- A45 i A02: strumień i pętla zdarzeń ---------------------------------------------------------


def strumien(rodzaj: str, znak: str, kawalek: int, koniec: str = "\n") -> Callable[[], str]:
    """Odpowiedź jednego z trzech API, z separatorem przy tokenie, pocięta co `kawalek` bajtów."""
    said = f"A{znak}<OSOBA_1>{znak}B"
    if rodzaj == "chat":
        path = "/v1/chat/completions"
        events: list[Any] = [
            {"id": "1", "choices": [{"index": 0, "delta": {"content": part}}]}
            for part in (said[:4], said[4:])
        ]
    elif rodzaj == "messages":
        path = "/v1/messages"
        events = [
            {"type": "content_block_delta", "index": 0,
             "delta": {"type": "text_delta", "text": part}}
            for part in (said[:4], said[4:])
        ] + [{"type": "content_block_stop", "index": 0}]  # fmt: skip
    else:
        path = "/v1/responses"
        events = [
            {"type": "response.output_text.delta", "item_id": "i", "output_index": 0,
             "content_index": 0, "delta": part}
            for part in (said[:4], said[4:])
        ] + [{"type": "response.output_text.done", "item_id": "i", "output_index": 0,
              "content_index": 0, "text": said}]  # fmt: skip
    raw = "".join(
        (f"event: {event['type']}{koniec}" if "type" in event else "")
        + f"data: {json.dumps(event, ensure_ascii=False)}{koniec}{koniec}"
        for event in events
    ).encode()

    async def body() -> Any:
        for start in range(0, len(raw), kawalek):
            yield raw[start : start + kawalek]

    def provider(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body())

    async def run() -> str:
        async with bramka(provider) as gw:
            asked: dict[str, Any] = {"model": "m", "stream": True, "max_tokens": 9}
            question = [{"role": "user", "content": "Jan Kowalski?"}]
            asked["input" if rodzaj == "responses" else "messages"] = question
            text = (await gw.post(path, json=asked)).text
        said_back = ""
        for line in text.split("\n"):
            if line.startswith("data: {"):
                event = json.loads(line[6:])
                delta = event.get("delta", "")
                if "choices" in event:
                    delta = event["choices"][0]["delta"].get("content", "")
                said_back += delta.get("text", "") if isinstance(delta, dict) else delta
        expected = f"A{znak}Jan Kowalski{znak}B"
        return "ok" if said_back == expected else f"BŁĄD {said_back!r}"

    return lambda: asyncio.run(run())


def bramka(provider: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    from polanon.gateway.app import Gateway, GatewayConfig

    config = GatewayConfig(upstream="https://dostawca.example/v1")
    app = Gateway(ANONYMIZER, config, transport=httpx.MockTransport(provider))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://bramka")


for rodzaj in ("chat", "responses", "messages"):
    for znak, nazwa in (("\u2028", "2028"), ("\x85", "0085"), ("\u2028\u2029", "2028+2029")):
        PROBY.append(("A45", f"{rodzaj}, U+{nazwa}, po 1 bajcie", strumien(rodzaj, znak, 1)))
PROBY.append(("A45", "chat, wiersze CRLF, po 7 bajtów", strumien("chat", "\u2029", 7, "\r\n")))
PROBY.append(("A45", "chat, wiersze CR, po 3 bajty", strumien("chat", "\x85", 3, "\r")))


def kontrola_w_watku(path: str, body: dict[str, Any]) -> Callable[[], str]:
    def proba() -> str:
        from polanon.gateway import app

        seen: list[bool] = []
        old = app.leaked_tokens

        def noted(*args: Any) -> Any:
            seen.append(threading.current_thread() is threading.main_thread())
            return old(*args)

        app.leaked_tokens = noted
        try:

            async def run() -> int:
                async with bramka(lambda _: httpx.Response(200, json={})) as gw:
                    return (await gw.post(path, json=body)).status_code

            status = asyncio.run(run())
        finally:
            app.leaked_tokens = old
        return "ok" if seen == [False] and status == 200 else f"BŁĄD {seen} {status}"

    return proba


PROBY += [
    ("A02", "/v1/responses", kontrola_w_watku("/v1/responses", {"model": "m", "input": "Jan Nowak"})),
    ("A02", "/v1/messages", kontrola_w_watku(
        "/v1/messages", {"model": "m", "max_tokens": 9, "messages": OK})),
    ("A02", "/v1/embeddings", kontrola_w_watku("/v1/embeddings", {"model": "m", "input": "Jan"})),
]  # fmt: skip


def kontrola_odmawia() -> str:
    """Kontrola przeniesiona do wątku ma dalej zatrzymać wywołanie, w którym coś zostało."""
    sent: list[bytes] = []

    def provider(request: httpx.Request) -> httpx.Response:
        sent.append(request.content)
        return httpx.Response(200, json={})

    async def run() -> int:
        async with bramka(provider) as gw:
            body = {
                "model": "Jan Kowalski",
                "messages": [{"role": "user", "content": "Jan Kowalski"}],
            }
            return (await gw.post("/v1/chat/completions", json=body)).status_code

    status = asyncio.run(run())
    return "ok" if status >= 400 and not sent else f"JAWNE {status} {sent}"


PROBY.append(("A02", "nazwisko w polu model zatrzymuje wywołanie", kontrola_odmawia))

# --- A121: pamięć form nazwisk -------------------------------------------------------------------


def po_forget() -> str:
    from polanon import _canonical, _matching

    ANONYMIZER.anonymize_sync("ok", {"<OSOBA_1>": "Jan Kowalski", "<EMAIL_1>": "a@example.com"})
    _matching.forget()
    size = _canonical._worked_out.cache_info().currsize if hasattr(_canonical, "_worked_out") else 0
    return "ok" if size == 0 else f"BŁĄD zostało {size}"


def ten_sam_wynik() -> str:
    """Ta sama wartość jako dwa typy i dwie pisownie: pamięć nie może ich pomylić."""
    from polanon import _matching

    text = "Jan Kowalski, JAN KOWALSKI, Jana Kowalskiego, jan.kowalski@example.com"
    known = {"<ORG_1>": "Jan Kowalski", "<OSOBA_1>": "Jan Kowalski", "<OSOBA_2>": "Janina Kowalska"}
    warm = [
        ANONYMIZER.anonymize_sync(text, m).anonymized for m in (known, dict([*known.items()][1:]))
    ]
    cold = []
    for m in (known, dict([*known.items()][1:])):
        _matching.forget()
        cold.append(ANONYMIZER.anonymize_sync(text, m).anonymized)
    return "ok" if warm == cold else f"BŁĄD {warm} != {cold}"


PROBY += [
    ("A121", "po forget() nic nie zostaje", po_forget),
    ("A121", "ta sama wartość jako dwa typy", ten_sam_wynik),
]

# --- A119 i A120: czas na długich ciągach --------------------------------------------------------

ETYKIETY = (
    "gps", "GPS (WGS84)", "współrzędne", "lat/lng", "lokalizacja geogr.", "PESEL", "NIP UE", "KRS nr",
    "dowód osobisty nr", "nr paszportu", "numer karty kredytowej", "tel. kom.", "konto bankowe nr",
    "Attn", "z. Hd.", "VAT Reg", "USt-IdNr", "Tax ID", "hasło administratora", "hasło do",
    "password", "PIN do karty", "Data urodzenia", "born on", "prawo jazdy kat. B", "działka nr",
    "dz. ew.", "sygn. akt", "komornik", "Repertorium A nr", "ul.", "zam.", "mieszka przy", "Sp. z o.o.",
    "znak sprawy", "\"password\"", "\"password\": {", "\"password\": [", "password=os.getenv(", "\"lat\": 50.0413", "Jan", "Pan", "mgr inż.", "Bearer", "Kraków",
)  # fmt: skip
CIAGI = {
    "tabulatory": "\t", "twarde spacje": "\u00a0", "spacja i wiersz": " \n", "CRLF": "\r\n",
    "myślniki": "- ", "dwukropki": ": ", "kropki": ". ", "nawias": "( ", "cudzysłów": '"', "sama siebie": "",
}  # fmt: skip


def liniowo(ciag: str, wypelnienie: str) -> Callable[[], str]:
    def proba() -> str:
        slow = []
        for label in ETYKIETY:
            unit = wypelnienie or label + " "
            text = label + (unit * (8_000 // len(unit)))
            started = time.perf_counter()
            ANONYMIZER.anonymize_sync(text)
            spent = time.perf_counter() - started
            if spent > 0.5:
                slow.append(f"{label!r} {spent:.1f} s")
        return f"BŁĄD {', '.join(slow)}" if slow else "ok"

    return proba


for ciag, wypelnienie in CIAGI.items():
    PROBY.append(
        ("A119/A120", f"{len(ETYKIETY)} etykiet, 8 KB: {ciag}", liniowo(ciag, wypelnienie))
    )


def _za_dlugo(*_: Any) -> None:
    raise TimeoutError("ponad 60 s")


def main() -> int:
    parts = [arg for arg in sys.argv[1:] if arg[0].isdigit()]
    part, of = (int(number) for number in (parts or ["1/1"])[0].split("/"))
    chosen = set(sys.argv[1:]) - set(parts)
    print(f"Badany kod: {polanon.__file__}")
    signal.signal(signal.SIGALRM, _za_dlugo)
    bad = 0
    for numer, nazwa, proba in PROBY[part - 1 :: of]:
        if chosen and numer not in chosen:
            continue
        signal.alarm(60)
        try:
            verdict = proba()
        except Exception as exc:
            verdict = f"BŁĄD {type(exc).__name__}: {str(exc)[:100]}"
        finally:
            signal.alarm(0)
        bad += not verdict.startswith("ok")
        print(f"{numer:<5} {nazwa!s:<72} {verdict}")
    print(f"\nPrób z innym wynikiem niż ok: {bad}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
