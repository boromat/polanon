"""The numbers of invoices, orders, delivery notes and offers: ``BUSINESS_DOCUMENT``.

They name nobody, and a model asked about an invoice needs its number, so the type is off by
default. Who has to hide them too, because a customer's system finds the buyer by one, turns it on
with ``DEFAULT_ENABLED | {"BUSINESS_DOCUMENT"}``. Being asked for, a rule here may take more than
one on by default could: a label with any number that is no date, or the letters such numbers start
with.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from polanon.guards._everyday_numbers import OF_TRADE
from polanon.guards._labelled_numbers import _NOT_COUNTED, Found
from polanon.guards._personal_numbers import Rule, _rule, read

_NR = (
    r"(?:\s*(?:(?:o\s+)?(?:nr|numer(?:ze|em|u|y)?|number|nummer|no|num|n[°ºo]|n[úu]mero|num[ée]ro"
    r"|numero|[čc]|[čc][íi]slo|ref|id)\b\.?|n[°º.]|[čc]\.|№|#))?"
)
_POLISH = (
    r"(?:(?:e-?)?faktur(?:a|y|ę|e|ą|ze)?|(?:duplikat|korekt[aęyą]|not[aęyą]|proform[aęyą]"
    r"|rachun(?:ek|ku|kiem|ki)|paragon(?:u|em|y)?|zam[óo]wieni(?:e|a|u|em)|zleceni(?:e|a|u|em)"
    r"|ofert(?:a|y|ę|e|ą|cie)|list(?:u|em)?\s+przewozow\w{1,3}"
    r"|(?:dow[óo]d|dowodu|dokument(?:u|em)?)\s+(?:dostawy|wydania|przyj[ęe]cia)))"
)
_POLISH_KIND = (
    r"(?:[ \t]+(?:vat|ue|pro|pro-?form[aęy]|zaliczkow\w{1,3}|ko[ńn]cow\w{1,3}|koryguj[ąa]c\w{1,3}"
    r"|koszt\w{1,5}|zakup\w{0,3}|sprzeda[żz]\w{0,3}|zbiorcz\w{1,3}|mar[żz]a|ksi[ęe]gow\w{1,3}"
    r"|obci[ąa][żz]eniow\w{1,3}|uznaniow\w{1,3}|odsetkow\w{1,3}|fiskaln\w{1,3}|handlow\w{1,3}"
    r"|zakupowe?\w{0,2}|transportow\w{1,3}|spedycyjn\w{1,3}|serwisow\w{1,3}|internetow\w{1,3}"
    r"|cenow\w{1,3}|do|faktur\w{1,2}|klienta|cmr)){0,3}"
)
_FOREIGN = (
    r"(?:(?:purchase|sales|work)[ ]orders?|orders?|(?:proforma[ ]|pro-forma[ ])?invoices?"
    r"|(?:credit|debit|delivery|dispatch)[ ]notes?|packing[ ]slip|quot(?:e|ation)|estimate"
    r"|(?:schluss|abschlags|teil|storno)?rechnung(?:en|s(?=-?n))?|gutschrift|bestell(?:ung|(?=-?n))"
    r"|auftrags?(?:best[äa]tigung)?|liefersch(?:ein|eine)|angebots?"
    r"|(?:facture|avoir|devis|(?:bon[ ]de[ ])?commande|bon[ ]de[ ]livraison)(?:[ ]pro[ ]?forma)?"
    r"|fattura|nota[ ]di[ ]credito|ordine|preventivo|ddt|(?:factura|pedido|albar[áa]n|presupuesto)"
    r"(?:[ ]proforma)?|factuur|creditnota|bestelling|pakbon|offerte|fakt[úu]r[aouy]"
    r"|objedn[áa]vk[aouy]"
    r"|dodac[íi][ ]list|nab[íi]dk[aouy]|f[öo]ljesedel|ordernummer|tilbud)"
)
_LETTERS = r"(?-i:FVS?|FA|WZ|PZ|CMR|PO|SO|ZAM|INV)"
#: Three signs at least with a digit, whatever joins them, that are no date and no amount.
_IN_A_ROW = r"[ \t]*[|;][ \t]*(?=[^\s|;]{0,20}\d[^\s|;]{0,20}[ \t]*(?:[|;]|$))"
_VALUE = (
    r"(?P<value>(?:[A-Z]{1,5}[ ](?=\d))?(?=[^\s]{0,20}\d)[A-Za-z0-9]{1,20}"
    r"(?:(?:[/._-]|[ ]/[ ])[A-Za-z0-9]{1,16}){0,7})(?![\w/]|[._-]\w|,\d)" + _NOT_COUNTED
)
#: A date, a year or an amount after the label.
_DATE = re.compile(
    r"\d{1,2}[./-]\d{1,2}[./-](?:19|20)\d\d|(?:19|20)\d\d-\d\d-\d\d|(?:19|20)\d\d|\d+\.\d\d"
)


def _is_a_number(value: str) -> bool:
    return (
        _DATE.fullmatch(value) is None
        and sum(map(str.isdigit, value)) >= 2
        and sum(map(str.isalnum, value)) >= 3
    )


RULES: tuple[Rule, ...] = (
    _rule(
        "BUSINESS_DOCUMENT",
        "faktur duplikat korekt not proform rachun paragon zamówieni zamowieni zleceni ofert list"
        " dow dokument",
        rf"(?<![^\W_])(?i:{_POLISH}{_POLISH_KIND}(?:{_IN_A_ROW}|{_NR}[ \t]*(?::[ \t]*|#)?"
        rf"(?<=[\s:#.])))" + _VALUE,
        _is_a_number,
    ),
    _rule(
        "BUSINESS_DOCUMENT",
        "order invoice note slip quot estimate rechnung gutschrift bestell auftrag liefer angebot"
        " facture avoir devis commande livraison fattura credito ordine preventivo ddt factura"
        " pedido albar presupuesto factuur creditnota pakbon offerte faktúr faktur objedn dodac"
        " nabídk nabidk följesedel foljesedel tilbud",
        rf"(?<![^\W_])(?i:{_FOREIGN}(?:-?n(?:umme)?r\b\.?|{_NR})[ \t]*(?::[ \t]*|#)?(?<=[\s:#.]))"
        + _VALUE,
        _is_a_number,
    ),
    _rule(
        "BUSINESS_DOCUMENT",
        "fv fa wz pz cmr po so zam inv",
        rf"(?<![^\W_])(?i:{_LETTERS}(?:[ ](?:nr|no|numer)\b\.?|[ ]?[:#])[ ]{{0,2}})" + _VALUE,
        _is_a_number,
    ),
    # By the letters it starts with, wherever it stands: "FV/2026/03/0417", "ZAM-2026-0417".
    _rule(
        "BUSINESS_DOCUMENT",
        "fv fa fs fz fk kor pf pro zam zlec zo zs wz pz of inv po so cn dn re rg ab ls ddt bl bc",
        rf"(?<![\w/-])(?P<value>{OF_TRADE}(?:[/-][A-Z0-9]{{1,12}}){{1,6}}|{OF_TRADE} ?\d{{1,8}}"
        r"(?:[/-][A-Z0-9]{1,10}){1,5})(?![\w/-])",
        _is_a_number,
        r"[/-][a-z0-9]",
    ),
)


def trade_papers(text: str, enabled: set[str]) -> Iterator[Found]:
    """Yield the numbers of invoices, orders and other papers of trade, when they are asked for."""
    return read(text, enabled, RULES, near_its_words=True)
