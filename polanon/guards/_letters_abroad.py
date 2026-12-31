"""What a letter or a form in another language says about somebody, and a post box or a village.

"née le 16/03/1986", "Fecha de nacimiento: 7 de mayo de 1990", "datum narození 12. 7. 1983": the
birth date is what tells a person from their namesakes, and a Polish firm is sent it in the language
of the employee. Beside them stand the forms of a Polish address that have no "ul.": "skr. poczt.
58", "Rynek 16, I piętro" over its postcode, "zam. Dąbrówka Stara 96-321".
"""

from __future__ import annotations

from collections.abc import Iterator

from polanon.guards._labelled_numbers import _NR, Found
from polanon.guards._personal_numbers import Rule, _after, _rule, read

_YEAR = r"(?:19|20)\d\d"
#: "16/03/1986", "02-11-1995", "12. 7. 1983", "1990-05-07", "14 marzo 1982", "7 de mayo de 1990",
#: "4 June 1993", "1er avril 1984". The label before it is what makes it a birth date.
_DATE = (
    rf"(?P<value>\d{{1,2}}[./-] ?\d{{1,2}}[./-] ?{_YEAR}|{_YEAR}[./-] ?\d{{1,2}}[./-] ?\d{{1,2}}"
    rf"|\d{{1,2}}(?:er|º|°|\.)? (?:de )?[^\W\d_]{{3,12}}\.? (?:de )?{_YEAR})(?![\d/])"
)
_BORN = (
    r"(?:(?:date|lieu)\s+de\s+naissance|nat[oa]\s+(?:a\s+[^\W\d_]{2,20}\s+)?il"
    r"|data\s+di\s+nascita|fecha\s+de\s+nacimiento|nacid[oa]\s+el|data\s+de\s+nascimento"
    r"|nascid[oa]\s+(?:a|em)|geboortedatum|geboren\s+op|datum\s+narozen[íi]|narozen[aáýy]?(?:\s+dne)?"
    r"|d[áa]tum\s+narodenia|f[øo]dselsdato|f[öo]delsedatum|f[øöo]dt|syntym[äa]aika|sz[üu]let[ée]si\s+(?:d[áa]tum"
    r"|id[őo])|data\s+na[șsş]terii|gimimo\s+data|dzimšanas\s+datums|дата\s+народження|дата\s+рождения"
    r"|geburtsdatum|geboren\s+am|geb\.(?:\s+am)?|nar\.|syntynyt|sz[üu]l\.)"
)
_UPPER = "A-ZŁŚŻŹĆÓ"
_CAP = rf"[{_UPPER}][a-ząćęłńóśźż]{{2,20}}(?:-[{_UPPER}][a-ząćęłńóśźż]{{2,20}})?"
_POLISH_CODE = r"\d{2}-\d{3}(?![\w-])"

RULES: tuple[Rule, ...] = (
    _rule(  # apart, as "ne" is in every text
        "BIRTH_DATE",
        "ne né",
        _after(r"n[ée]e?(?:\(e\))?\s+le\s{0,3}[:=]?\s{0,8}", _DATE),
        shape=r"n[ée]e?(?:\(e\))?\s+le",
    ),
    _rule(
        "BIRTH_DATE",
        "naissance nato nata nascita nacimiento nacid nascimento nascid geboorte"
        " geboren geburts geb. nar. syntynyt szül. szul."
        " narozen naroden dselsdat delsedat født fodt"
        " fött föd fod syntym szület szulet naşterii"
        " născut nașterii nasterii gimimo dzimšanas народження рождения",
        _after(rf"{_BORN}\s{{0,3}}[:=]?\s{{0,8}}", _DATE),
        shape=r"(?:19|20)\d\d",
    ),
    _rule(
        "PL_ID",
        "dowod dowód",
        # A slip of the pen is somebody's paper as well: "legitymuje się dowodem CDK5482173".
        _after(
            r"legitymuj\w{1,3}\s+si[ęe]\s+dowodem(?:\s+osobistym)?"
            rf"(?:\s+(?:seri[aięy]|i|o|{_NR})){{0,4}}\s?:?\s{{0,3}}",
            r"(?P<value>[A-Z]{3} ?\d{6,7})(?!\w)",
        ),
    ),
    # --- Polish addresses without "ul." ---
    _rule(
        "ADDRESS",
        "skr. skrytk",
        r"(?<!\w)(?P<value>(?i:skr\.|skrytk[aięą])\s?(?i:poczt(?:\.|ow[aąe]j?))\s?(?i:nr\.?\s?)?"
        r"\d{1,5})(?![\w-])",
    ),
    _rule(
        "ADDRESS",
        "rynek",
        r"(?<![\w-])(?P<value>(?:Rynek|RYNEK)\s\d{1,3}[A-Za-z]?(?:/\d{1,3})?)"
        rf"(?=(?:,\s[^\n,]{{1,20}})?\s?(?:,\s?|\n\s?){_POLISH_CODE})",
    ),
    _rule(
        "LOCATION",
        "zam",
        r"(?<!\w)(?i:zam(?:\.|ieszka[łl]\w{1,2}))\s(?:w\s)?"
        rf"(?P<value>{_CAP}(?:\s{_CAP})?),?\s(?={_POLISH_CODE})",
    ),
    _rule(
        "LOCATION",
        "miejscowo",
        rf"(?i:miejscowo[śs]ci)\s(?P<value>{_CAP}(?:\s{_CAP})?)(?=\s?(?:[,.;)\n]|\Z))",
    ),
)


def letters_abroad(text: str, enabled: set[str]) -> Iterator[Found]:
    """Yield the birth dates and the addresses the rules of this module find."""
    return read(text, enabled, RULES, near_its_words=True)
