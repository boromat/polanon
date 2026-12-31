"""Who signs a letter, who a parcel is for and who a report is about, by the words beside the name.

A name no list knows is found by the words around it: the closing formula of a letter in any
language, "/-/" and "i. A.", the job title on the line below, "Dodací adresa:" with a street after
the name, or a word for somebody, "Kierujący", "Il sottoscritto". Two capitalised words at least,
none of them one that offices and firms are called by.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import cache

from polanon.guards._claims_and_papers import _SOMEBODYS_LINE
from polanon.guards._first_look import near, spots

#: One finding: entity type, start and end.
Found = tuple[str, int, int]

_UPPER = "A-ZÀ-ÖØ-ÞĀĂĄĆČĎĐĒĘĚĢĪĶĻŁŃŅŇŐŒŖŘŚȘŠŤȚŪŮŰŲŹŻŽ"
_LOWER = r"[^\W\d_A-ZÀ-ÖØ-Þ]"
#: Capitalised words that a signature has and nobody is called by.
_NO_NAME = (
    r"(?i:zesp[óo][łl]\w*|dzia[łl]\w{0,2}|biur\w{1,2}|zarz[ąa]d\w{0,2}|firm\w{1,2}|sekretariat\w{0,2}"
    r"|redakcj\w|obs[łl]ug\w|klient\w{0,3}|administrac\w{1,2}|kadr\w{0,2}|ksi[ęe]gowo[śs]\w{1,2}|serwis\w{0,2}"
    r"|sklep\w{0,2}|dyrekcj\w|ekip\w|team|serdeczn\w{1,2}|centrum|urz[ąa]d\w{0,2}|rad[ay]|wsp[óo]lnot\w"
    r"|s[ąa]d\w{0,2}|izb\w|oddzia[łl]\w{0,2}|magazyn\w{0,2}|recepcj\w|szko[łl]\w|prezes\w{0,2}"
    r"|dyrektor\w{0,2}|kierowni\w{1,3}|specjalist\w|g[łl][óo]wn\w{1,2}|asystent\w{0,2}|handlow\w{1,2}"
    r"|sprzeda[żz]\w{0,2}|zakup\w{0,2}|marketing\w{0,2}|logistyk\w|naczelni\w{1,2}|w[łl]a[śs]ciciel\w{0,3}"
    r"|pa[ńn]stw\w{1,2}|pan\w{0,2}|szanown\w{1,2}|prosz\w|dzi[ęe]kuj\w|informacj\w|za[łl][ąa]cznik\w{0,2}"
    r"|telefon\w{0,2}|adres\w{0,2}|e-?mail|temat|dotyczy|data|podpis\w{0,2}|numer\w{0,2}|spraw\w|umow\w"
    r"|faktur\w|ofert\w|zam[óo]wieni\w|the|and|your|our|customer|support|sales|service|services"
    r"|office|manager|director|department|please|note|dear|kind|best|regards|group|company|ltd|gmbh"
    r"|inc|limited|sent|phone|attachment|ihr|ihre|abteilung|vertrieb|einkauf|kundenservice|kundendienst"
    r"|gesch[äa]ftsf[üu]hrung|personalabteilung|leiter\w{0,2}|der|die|das|service|l['\u2019][ée]quipe"
    r"|[ée]quipe|direction|servizio|clienti|ufficio|equipo|atenci[óo]n|departamento|cliente|het|afdeling"
    r"|klantenservice|z[áa]kaznick\w|odd[ěe]len\w|polsk\w{1,2}|poland|sp|spó[łl]k\w|fundacj\w"
    r"|stowarzyszeni\w|hurtowni\w|gmin\w|miast\w|policj\w|komend\w|komisariat\w{0,2}|prokuratur\w"
    r"|ministerstw\w|kancelari\w|agencj\w|nowe?\w{0,2}|brak|nieznan\w|krajow\w{1,3}|rejonow\w{1,2}"
    r"|okr[ęe]gow\w{1,2}|rejestrow\w{1,2}|s[ąa]dow\w{1,2}|mened[żz]er\w{0,2}|international|europe\w{0,2}"
    r"|warehouse|account\w{0,3}|project|product\w{0,3}|ext|extension|tel|fax|imi[ęe]|nazwisko|klub\w{0,3}|zdr[óo]j|autobus\w{0,2}|miejsk\w{1,3}|zak[łl]ad\w{0,2}|human|resources|head|chief|officer|mrs?|ms|dr"
    r"|inspektor\w{0,2}|administrator\w{0,2}|tw[óo]j|twoj[ae]|wasz\w{0,2}|nasz\w{0,2}|bank\w{0,3}"
    r"|system\w{0,2}|danych|ochron\w|techniczn\w{1,2}|infolini\w|formularz\w{0,2})(?![\w'\u2019])"
)
_PART = rf"[{_UPPER}]{_LOWER}+"
_WORD = (
    rf"(?!{_NO_NAME})(?:Ma?c|Fitz|De|Di|Le|La|[OD]['\u2019]|d['\u2019])?"
    rf"{_PART}(?:-{_PART})*(?![\w'\u2019])"
)
_CAPS = rf"(?!{_NO_NAME})[{_UPPER}]{{2,}}(?:-[{_UPPER}]{{2,}})*(?![\w'\u2019])"
_PARTICLE = (
    r"(?:(?:van|von|de|del|della|di|da|du|dos|das|des|ten|ter|zu|le|la|el|al|af|av)[ ]"
    r"(?:der[ ]|den[ ]|la[ ]|las[ ]|los[ ])?)?"
)
_INITIAL = rf"(?:[{_UPPER}]\.[ ]?)"
_TITLE = (
    r"(?:(?i:mgr|mag|in[żz]|dr|hab|prof|lek|med|dent|wet|adw|mec|r\.[ ]?pr|dipl\.-(?:ing|kfm)"
    r"|ing|bc|mudr"
    r"|judr|ir|drs|arch|dott|dott\.ssa|avv|geom|rag|st|m[łl]|asp|sier[żz]|kpr|post|podkom|nadkom|kom)"
    r"\.?[ ]|(?:Mr|Mrs|Ms|Herrn?|Frau|Pan|Pani|M|Mme|Sig|Sig\.ra|Sr|Sra|D|Dña|Dhr|Mevr"
    r"|Mw)\.?[ ]){0,4}"
)
#: Two words at least, or initials and a surname, in any Latin alphabet.
_NAME = (
    rf"{_TITLE}(?P<value>(?:{_INITIAL}){{1,4}}{_PARTICLE}{_WORD}(?:[ ]{_WORD})?"
    rf"|{_WORD}(?:[ ]{_INITIAL})?(?:[ ]{_PARTICLE}{_WORD}){{1,3}}|"
    rf"{_CAPS}(?:[ ]{_CAPS}){{1,2}})"
)
_ENDS = r"(?=[ \t]*(?:\Z|[\n\r,.;:|(/)\u2013-]))"

# ---------- under a letter ----------

_FORMULA = (
    r"(?i:z\s+(?:powa[żz]aniem|wyrazami\s+szacunku|pozdrowieniami|serdeczno[śs]ciami)"
    r"|(?:serdecznie\s+|gor[ąa]co\s+)?pozdrawiam(?:\s+serdecznie)?|(?:[łl][ąa]cz[ęe]\s+)?pozdrowienia"
    r"|mit\s+(?:freundlichen|besten|herzlichen)\s+gr(?:ü|ue)(?:ß|ss)en|mfg|hochachtungsvoll"
    r"|(?:viele|beste|freundliche|liebe|herzliche)\s+gr(?:ü|ue)(?:ß|ss)e"
    r"|(?:met\s+)?(?:vriendelijke|hartelijke)\s+groet(?:en)?|groet(?:en|jes)?"
    r"|(?:bien\s+)?cordialement|bien\s+[àa]\s+vous|salutations(?:\s+distingu[ée]es)?|sentiments\s+distingu[ée]s"
    r"|(?:cordiali|distinti)\s+saluti|atentamente|(?:un\s+)?(?:cordial\s+)?saludos?(?:\s+cordial(?:es)?)?"
    r"|atenciosamente|(?:com\s+os\s+melhores\s+)?cumprimentos"
    r"|s\s+(?:pozdravem|pozdravom|[úu]ctou)|med\s+(?:venlig|vennlig)\s+hilsen|hilsen|mvh"
    r"|(?:med\s+)?v[äa]nlig(?:a)?\s+h[äa]lsning(?:ar)?|h[äa]lsningar|yst[äa]v[äa]llisin\s+terveisin"
    r"|(?:kind|best|warm)\s+regards|regards|yours\s+(?:sincerely|faithfully|truly)|sincerely|cheers"
    r"|best\s+wishes|many\s+thanks|thanks|dzi[ęe]kuj[ęe]|merci|grazie|gracias|d[ěe]kuji)"
)
_FORMULA_WORDS = (
    *(
        "poważaniem",
        "powazaniem",
        "szacunku",
        "pozdr",
        "serdeczno",
        "freundliche",
        "besten",
        "beste",
    ),
    *("herzliche", "viele", "liebe", "mfg", "hochacht", "groet", "cordia", "bien", "salut"),
    *("sentiments", "atenta", "saludo", "atencio", "cumprimentos", "úctou", "uctou", "hilsen"),
    *("mvh", "hälsning", "halsning", "hälsningar", "terveisin", "regards", "yours", "sincerely"),
    *("cheers", "wishes", "thanks", "dziękuj", "dziekuj", "dzięku", "dzieku", "merci", "grazie"),
    *("gracias", "děkuji", "dekuji"),
)


@cache
def _under_a_letter() -> re.Pattern[str]:
    # A formula with no sign after it is on the line of the name in a chat: "Grüßen Hedwig Vogel".
    return re.compile(
        rf"(?<!\w){_FORMULA}[ \t]*[,.!]?(?:[ \t]*(?:\r?\n[ \t]*){{1,3}}|[ \t]+)"
        rf"(?:(?:i\.[ ]?[AV]\.|ppa\.|/-/|\(-\)|-+)[ ]*)?{_NAME}{_ENDS}"
    )


#: "/-/ Zenobiusz Kartacz", "i. A. Hedwig Vogelsang", "gez. Vogelsang", "podpisano: ...".
_SIGNED = re.compile(
    r"(?<![\w/])(?:/-/|\(-\)|(?:i\.[ ]?[AV]\.|ppa\.|gez\.|(?i:podpisa(?:no|[łl]a?)"
    r"|podpis|w\s+zast[ęe]pstwie)"
    rf"(?:[ ]elektronicznie)?(?:[ ]przez)?[ ]?:?))[ ]+{_NAME}{_ENDS}"
)
_SIGNED_WORDS = (
    *("/-/", "(-)", "i.a.", "i. a.", "i.v.", "i. v.", "ppa.", "gez.", "podpis", "zastęp", "zastep"),
)

_JOB = (
    r"(?i:(?:p\.o\.[ ]|z-ca[ ]|zast[ęe]pca[ ]|wice|m[łl]\.[ ]|st(?:arsz[ya]|\.)[ ]"
    r"|g[łl][óo]wn[ya][ ]|deputy[ ]"
    r"|senior[ ]|junior[ ])?(?:kierowni(?:k|czka)|dyrektor(?:ka)?|prezes(?:ka)?"
    r"|w[łl]a[śs]ciciel(?:ka)?"
    r"|specjalist(?:a|ka)|koordynator(?:ka)?|asystent(?:ka)?|ksi[ęe]gow[ya]|mened[żz]er(?:ka)?|handlowiec"
    r"|przedstawiciel(?:ka)?|doradc(?:a|zyni)|referent(?:ka)?|inspektor(?:ka)?|sekretarz|sekretarka"
    r"|cz[łl]onek[ ]zarz[ąa]du|cz[łl]onkini[ ]zarz[ąa]du|prokurent(?:ka)?|likwidator(?:ka)?"
    r"|radca[ ]prawny"
    r"|adwokat(?:ka)?|notariusz(?:ka)?|spedytor(?:ka)?|dyspozytor(?:ka)?|kadrow[ya]|rekruter(?:ka)?"
    r"|magazynier(?:ka)?|naczelni(?:k|czka)|in[żz]ynier|architekt(?:ka)?|manager|director"
    r"|head[ ]of|ceo"
    r"|cfo|coo|cto|hr[ ]|sales|account|office|logistics|procurement|project|owner|founder|managing"
    r"|(?:abteilungs|vertriebs|team|personal|bereichs)?leiter(?:in)?|gesch[äa]ftsf[üu]hrer(?:in)?|einkauf"
    r"|sachbearbeiter(?:in)?|disponent(?:in)?|g[ée]rante?|directeur|directrice|responsable|assistante?"
    r"|direttore|direttrice|responsabile|titolare|gerente|director[a]?|jednatel(?:ka)?|konatel"
    r"|[řr]editel(?:ka)?|vedouc[íi]|bestuurder|hoofd|directeur|inkoper|planner))(?!\w)"
)


@cache
def _above_a_job() -> re.Pattern[str]:
    """Match a name on a line of its own, the job below it, and the firm below the job."""
    return re.compile(
        rf"(?m)^[ \t]*{_NAME}[ \t]*(?:\r?\n|[,|][ \t]*){_JOB}[^\n\d:;]{{0,60}}(?:\r?\n[ \t]*"
        r"(?P<firm>(?![^\n]*(?:\d|:|@|www))"
        rf"(?!{_NO_NAME})[{_UPPER}][^\W\d_]*(?:[ ](?:[{_UPPER}][^\W\d_]*|i|&|pod|w"
        rf"|z)){{1,5}})[ \t]*"
        r"(?=\r?\n[ \t]*(?i:tel|ul\.|al\.|mob|kom|e-?mail|nip|www|fax|phone|\+?\d|m:|t:)))?"
        r"(?=[ \t]*(?:\r?\n|\Z|,|\|))"
    )


_JOB_WORDS = (
    *("kierowni", "dyrektor", "prezes", "ściciel", "sciciel", "specjalist", "koordynator"),
    *(
        "asystent",
        "księgowa",
        "księgowy",
        "ksiegowa",
        "ksiegowy",
        "menedżer",
        "menedzer",
        "handlowiec",
    ),
    *("przedstawiciel", "doradc", "referent", "inspektor", "sekretar", "zarządu", "zarzadu"),
    *("prokurent", "likwidator", "radca", "adwokat", "notariusz", "spedytor", "dyspozytor"),
    *("kadrow", "rekruter", "magazynier", "naczelni", "żynier", "zynier", "architekt", "manager"),
    *("director", "head", "ceo", "cfo", "coo", "cto", "hr", "sales", "account", "office"),
    *("logistics", "procurement", "project", "owner", "founder", "managing", "leiter", "führer"),
    *(
        "fuhrer",
        "einkauf",
        "sachbearb",
        "disponent",
        "gérant",
        "gerant",
        "gerent",
        "directeur",
        "directrice",
    ),
    *("responsab", "assistant", "direttor", "direttric", "titolare", "jednatel", "konatel"),
    *("ředitel", "reditel", "vedouc", "bestuurder", "hoofd", "inkoper", "planner"),
)

# ---------- who a parcel is for ----------

_FOR_WHOM = (
    r"(?i:adres(?:at|em|ata)?(?:[ ](?:dostawy|wysy[łl]ki|odbiorcy|korespondencyjny))?|wysy[łl]k\w"
    r"|dostaw\w(?:[ ]do)?|odbiorc\w|przesy[łl]k\w|(?:dla|do)[ ]klienta[^\n:]{0,20}"
    r"|deliver(?:y)?[ ](?:to|address)|ship(?:ping)?[ ](?:to|address)|enviar[ ]a|entregar[ ]a"
    r"|direcci[óo]n[^\n:]{0,20}"
    r"|livrer?[ ][àa]|(?:adresse|livraison)[^\n:]{0,20}|bezorgadres|afleveradres|leverings?"
    r"(?:adresse|ans[^\n:]{0,8})"
    r"|leverans(?:adress)?|leveringsadresse|lieferadresse|lieferung[ ]an|empf[äa]nger"
    r"|dodac[íi][ ]adres[ay]"
    r"|spedire[ ]a|indirizzo[^\n:]{0,20}|destinatari[oa]|destinataire)"
)


@cache
def _for_whom() -> re.Pattern[str]:
    return re.compile(
        rf"(?<!\w)(?:{_FOR_WHOM}[ ]?:[ ]*(?:\r?\n[ ]*)?|(?i:chez|c/o)[ ]|(?i:send|mail"
        rf"|post)[^\n.:]{{0,40}}[ ]to[ ])"
        rf"{_NAME}(?=,?[ ]?\n?[^\n]{{0,60}}\d)(?=,|[ ]*\r?\n)"
    )


_FOR_WHOM_WORDS = (
    *("adres", "wysył", "wysyl", "dostaw", "odbiorc", "przesył", "przesyl", "klienta", "deliver"),
    *("ship", "enviar", "entregar", "direcc", "livr", "lever", "liefer", "empfänger", "empfanger"),
    *("spedire", "indirizzo", "destinat", "chez", "c/o", "send", "mail", "post"),
)

# ---------- a word for somebody ----------

_SOMEBODY = (
    r"(?:(?i:notariusz(?:a|em|owi|ka|k[ąię])?|likwidator(?:a|em|owi|ka)?|syndyk(?:a|iem|owi)?"
    r"|kieruj[ąa]c(?:y|a|ego|ej|ym|[ąa])|kierowc(?:a|y|ą|ę|[ąa])|po[łl]o[żz]n(?:a|ej|[ąa])|piel[ęe]gniark(?:a|i|[ąa])"
    r"|redaktor(?:ka|k[ąi]|a|em)?|[śs]wiad(?:ek|ka|kiem)|pozwan(?:y|a|ego|ej|ym|[ąa])|pow[óo]d(?:ka|ki|k[ąa])?|powoda"
    r"|wnioskodawc(?:a|y|[ąa])|wnioskodawczyni|poszkodowan(?:y|a|ego|ej|ym|[ąa])|lokator(?:ka|a|em)?"
    r"|najemc(?:a|y|[ąa])|najemczyni|stawi[łl](?:a|i|y)?[ ]si[ęe](?:[ ]?:)?(?:[ ]1[.)])?"
    r"|prezes(?:a|em|owi)?[ ]zarz[ąa]du|odebra[łl]a?|vy[řr]izuje|attn\.?|referente"
    r"|otrzyma[łl]a?|z[ ]udzia[łl]em|na[ ]nazwisko"
    r"|pe[łl]nomocnik(?:a|iem)?|obywatel(?:ka|a|em|k[ąi])?|pacjent(?:a|ka|ki|em|k[ąa])?|klient(?:a|ka|ki|em|k[ąa])?"
    r"|pracowni(?:k|ka|kiem|ca|cy|c[ąa])|w[łl]a[śs]ciciel(?:a|em|ka|ki|k[ąa])?|ucze[ńn]|uczennic(?:a|y|[ąa])"
    r"|inhaber(?:in)?|fahrer(?:in)?|antragsteller(?:in)?|mieter(?:in)?|zeug(?:e|in)"
    r"|il[ ]sottoscritto"
    r"|la[ ]sottoscritta|je[ ]soussign[ée]e?|soy|ich[ ]bin|je[ ]suis|sono|[žz]adatel(?:ka)?"
    r"|[řr]idi[čc]"
    r"|reported[ ]by|submitted[ ]by|driver|tenant|passenger(?:[ ]\d{1,2})?|applicant|claimant"
    r"|witness|owner"
    r"|holder|(?:kontakt|contact|contacter|contatto|contacto)|conducteur|chauffeur|conducente|conductor"
    r"|bestuurder|f[öo]rare|sj[åa]f[øo]r)"
    r"|(?:[Ll]ek|[Aa]sp|[Ss]ier[żz]|[Ss]t|[Mm][łl]|[Aa]dw|[Mm]ec|[Rr]\.[ ]?pr|[Pp]odkom"
    r"|[Nn]adkom)\.)"
)


@cache
def _somebody() -> re.Pattern[str]:
    # Three words at most: four are a list of jobs, "Pielęgniarka Brukarz Dekarz Trener".
    name = _NAME.replace("{1,3}|", "{1,2}|")
    return re.compile(
        rf"(?<!\w)(?P<who>{_SOMEBODY})(?:[ ]?:)?[ ]{name}(?![\w'\u2019]|[ ][{_UPPER}])"
    )


#: A word for somebody in a case their name does not share with what they are of: the nominative,
#: and for a man the instrumental and the dative, "jest obywatelem Unii Europejskiej". After the
#: genitive, "klienta Jana Kowalskiego", the name has the endings of "Banku Spółdzielczego".
_NAMED = re.compile(
    r"(?i)notariusz(?:ka|em|owi)?|likwidator(?:ka|em|owi)?|syndyk(?:iem|owi)?|kieruj[ąa]c[ya]"
    r"|kierowca|po[łl]o[żz]na|piel[ęe]gniarka|redaktor(?:ka|em)?|[śs]wiad(?:ek|kiem)|pozwan[ya]"
    r"|pow[óo]d(?:ka)?|wnioskodawc(?:a|zyni)|poszkodowan[ya]|lokator(?:ka|em)?|najemc(?:a|zyni)"
    r"|prezes(?:em)?[ ]zarz[ąa]du|pe[łl]nomocnik(?:iem)?|obywatel(?:ka|em)?|pacjent(?:ka|em)?"
    r"|klient(?:ka|em)?|pracowni(?:k|kiem|ca)|w[łl]a[śs]ciciel(?:ka|em)?|ucze[ńn]|uczennica"
)
#: The endings of what they are of, where a name in the nominative has none: "Stanów
#: Zjednoczonych", "Banku Spółdzielczego", "Unii Europejskiej". "Andrzej" and "Maciej" are names.
_OF_WHAT = re.compile(
    r"(?i)\w{2,}(?:ów|ych|ich|ego|(?<!rz)(?<!ci)(?<![żz])(?<!gi)(?<!si)(?<!fi)ej)"
)
_OF_WHAT_FIRST = re.compile(r"(?i)\w{2,}(?:u|ii|ji)")


def _is_of_something(who: str, value: str) -> bool:
    """Whether a word for somebody is followed by what they are of, and not by who they are.

    "obywatel Unii Europejskiej", "pracownik Lasów Państwowych" and "klient Banku Spółdzielczego"
    were masked as people. After the word in the nominative a name stands in the nominative too,
    and these do not. After a first name the lists know it is somebody's: "pełnomocnik Jana
    Kowalskiego".
    """
    if _NAMED.fullmatch(who) is None:
        return False
    from polanon.guards.names_pl import NAME_FORMS, fold  # it imports this module

    words = value.split(" ")
    if fold(words[0]) in NAME_FORMS:
        return False
    return _OF_WHAT_FIRST.fullmatch(words[0]) is not None or any(
        _OF_WHAT.fullmatch(word) is not None for word in words
    )


_SOMEBODY_WORDS = (
    *("notariusz", "likwidator", "syndyk", "kierują", "kieruja", "kierowc", "położn", "polozn"),
    *("położn", "połozn", "polożn", "pielęg", "pieleg", "redaktor", "świad", "swiad", "pozwan"),
    *("powód", "powod", "wniosk", "poszkod", "lokator", "najemc", "stawił", "stawil", "otrzyma"),
    *("udział", "udzial", "nazwisko", "pełnomoc", "pelnomoc", "obywatel", "pacjent", "klient"),
    *("pracowni", "ściciel", "sciciel", "ucze", "inhaber", "fahrer", "antragst", "mieter", "zeug"),
    *("sottoscritt", "soussign", "soy", "ich", "suis", "sono", "žadatel", "zadatel", "řidič"),
    *("ridic", "řidic", "ridič", "reported", "submitted", "driver", "tenant", "passenger"),
    *("applicant", "claimant", "witness", "owner", "holder", "kontakt", "contact", "contatto"),
    *("conduc", "chauffeur", "bestuurder", "förare", "forare", "sjåf", "sjaf", "lek.", "asp."),
    *("prezes", "odebra", "vyřiz", "vyriz", "attn", "referent"),
    *("sierż.", "sierz.", "st.", "mł.", "ml.", "adw.", "mec.", "pr.", "podkom.", "nadkom."),
)


# ---------- on a line of a form ----------


@cache
def _on_a_line() -> re.Pattern[str]:
    # A job or another label may follow: "Osoba: Sędzimir Ogórkowicz Tel. 600 100 200".
    name = _NAME.replace("{1,3}|", "{1,2}|")
    return re.compile(
        rf"(?<!\w)(?i:{_SOMEBODYS_LINE})[ \t]?\*{{0,2}}:\*{{0,2}}[ \t]{{0,20}}{name}"
        rf"(?![\w'\u2019]|[ ](?!{_NO_NAME}|(?:PESEL|NIP|REGON)(?!\w))[{_UPPER}])"
    )


_ON_A_LINE_WORDS = (
    *("klient", "pacjent", "abonent", "student", "pracowni", "uczeń", "uczen", "uczennica"),
    *("osoba", "person", "customer", "patient", "subscriber", "employee", "kunde", "kundin"),
    "mitarbeiter",
)


def names_on_a_line(text: str) -> Iterator[tuple[int, int]]:
    """Yield what may be a name on a line of a form without quotes, "Osoba kontaktowa: ...".

    A firm or a remark stands there as often, so whether the words are those of a name is for the
    name guard to tell, as it does for the same fields in JSON.
    """
    for match in near(_ON_A_LINE_WORDS, _on_a_line(), text, 12):
        yield match.span("value")


#: Whom a letter greets by a first name: "Bonjour Clothilde,". "Dear All," greets nobody by it.
_GREETED = re.compile(
    r"(?m)^[ \t]*(?:Dear|Hi|Hello|Bonjour|Salut|Ch[èe]re?|Beste|Hallo|Hoi|Liebe[r]?|Ciao"
    r"|Buongiorno|Car[ao]|Hola"
    r"|Estimad[oa]|Querid[oa]|Cze[śs][ćc]|Hej|Hei|K[äa]ra|K[äa]re|Kj[æa]re|Ahoj|Drah[ýáa]"
    r"|Mil[ýáa]|Szanown[ay])[ ]"
    r"(?!(?i:all|team|sir|madam|sirs|everyone|everybody|customers?|clients?|colleagues?|friends?|both|there|folks"
    r"|support|recruiter|hiring|kollegen?|kolleginnen|kunden?|kundin|alle|allen|freunde|zusammen|leute|tous|toutes"
    r"|monsieur|madame|messieurs|coll[èe]gues?|client\w*|amis?|collega\w*|klant\w*|mensen|allemaal|iedereen|tutti|tutte"
    r"|cliente|todos|todas|equipo|amigos?|wszystkim|wszyscy|pa[ńn]stwo|pani|pan|zesp[óo][łl]|ekipo|kole\w+|alla"
    r"|world|python|claude|chatgpt|gpt|siri|alexa|kitty|assistant|bot|admin\w*|manager|mr|mrs|ms|dr|miss|herr|frau"
    r"|users?|members?|applicants?|students?|readers?|partners?|candidates?|guests?|tenants?|developers?"
    r"|investors?|subscribers?|visitors?|parents?|guys|diary|welt|monde|mundo|mondo|wereld"
    r"|panie|panowie|klien\w+|u[żz]ytkowni\w+|kochan\w+|czytelni\w+|subskryben\w+|kandyda\w+|pracowni\w+"
    r"|mieszka[ńn]c\w+|rodzic\w+|uczni\w+|studen\w+|s[ąa]siedz\w+|s[ąa]siad\w+|go[śs]ci\w*|przyjaci\w+"
    r"|kontrahen\w+|partner\w+|wsp[óo]lni\w+|cz[łl]onk\w+|akcjonariusz\w+|autor\w+|mecenas\w*|profesor\w*"
    r"|doktor\w*|prezes\w*|dyrektor\w*|[śs]wiecie)(?!\w))"
    rf"(?!{_NO_NAME})(?P<value>{_PART}(?:-{_PART})?)[ ]?[,:!][ \t]*$"
)


def signatures(text: str) -> Iterator[Found]:
    """Yield the people, and the firm below one's job, that the words beside them name."""
    for needed, pattern, before in (
        (_FORMULA_WORDS, _under_a_letter(), 40),
        (_FOR_WHOM_WORDS, _for_whom(), 25),
        (_SOMEBODY_WORDS, _somebody(), 18),
        (_SIGNED_WORDS, _SIGNED, 15),
    ):
        for match in near(needed, pattern, text, before):
            if pattern is _somebody() and _is_of_something(match["who"], match["value"]):
                continue
            yield "PERSON", *match.span("value")
    for match in _GREETED.finditer(text):
        yield "PERSON", *match.span("value")
    for match in _above_jobs(text):
        yield "PERSON", *match.span("value")
        if match["firm"]:
            yield "ORG", *match.span("firm")


def _above_jobs(text: str) -> Iterator[re.Match[str]]:
    """Yield who stands above a job: a match starts its own line, or the one before the job's."""
    places = spots(_JOB_WORDS, text)
    if places is None:
        yield from _above_a_job().finditer(text)
        return
    end = tried = -1
    for place in places:
        line = text.rfind("\n", 0, place) + 1
        above = text.rfind("\n", 0, max(0, line - 1)) + 1
        for start in (above, line):
            if start <= tried or start < end:
                continue
            tried = start
            if text[start : start + 40].lstrip()[:1].isalpha():
                match = _above_a_job().match(text, start)
                if match is not None:
                    yield match
                    end = match.end()
