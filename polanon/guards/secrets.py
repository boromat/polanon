r"""Technical secrets guard: API keys, tokens, passwords and private keys pasted into prompts.

Employees paste logs, config files and code snippets into chat. Those carry credentials that are not
personal data but must never reach a third-party provider either.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterator
from functools import lru_cache

from polanon.guards import _markup, _tables
from polanon.guards._first_look import Needed, distinct_words, lowered, may_hold
from polanon.guards.base import Guard, check_detect, not_found_yet
from polanon.types import Span

#: The header of a private key in any armor: PEM ("RSA", "EC", "ENCRYPTED", "OPENSSH", none) and
#: OpenPGP, whose header reads "PGP PRIVATE KEY BLOCK".
_PRIVATE_KEY = r"(?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"

#: Patterns whose whole match is the secret.
_WHOLE_MATCH: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bsk-or-[A-Za-z0-9_-]{20,}"),
    # OpenAI project, service-account and admin keys: a second prefix, then "-" and "_" inside.
    re.compile(r"\bsk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    re.compile(r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,}"),  # Stripe secret and restricted keys
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}"),  # GitHub fine-grained tokens
    re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}"),  # GitLab personal access tokens
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]+"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),  # AWS keys, the temporary ones too
    re.compile(r"\bnpm_[A-Za-z0-9]{36,}"),
    re.compile(r"\bhf_[A-Za-z0-9]{30,}"),  # Hugging Face
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    # A JWT starts where a base64url run starts: "\b" also let a match start after every "-" in a
    # long "eyJ-eyJ-..." run, and each start scanned to the end of the run, quadratically.
    re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    # A block never holds a second BEGIN, and stopping there keeps a paste of many headers without
    # an END from rescanning the rest of the text once per header.
    re.compile(
        rf"-----BEGIN {_PRIVATE_KEY}(?:(?!-----BEGIN ).)*?-----END {_PRIVATE_KEY}", re.DOTALL
    ),
    # A key pasted without its END line leaks its body all the same, so the BEGIN line is taken
    # together with every following line that is base64, an armor header or blank.
    re.compile(
        rf"-----BEGIN {_PRIVATE_KEY}"
        r"(?:\r?\n(?:[A-Za-z][A-Za-z-]*: [^\r\n]*|[A-Za-z0-9+/=]+[ \t]*|[ \t]*)(?=\r?\n|\Z))*"
    ),
)

#: Credentials written into a URL: ``postgres://user:password@host``. The host is often a bare
#: service name or an address, which no e-mail rule recognises.
_URL_CREDENTIALS = re.compile(r"(?i)\b[a-z][a-z0-9+.-]{0,30}://[^\s:/@]*:(?P<value>[^\s@/]+)@")

#: The token in an ``Authorization: Bearer ...`` header or a ``Bearer ...`` line from a log.
_BEARER = re.compile(r"(?i)\bBearer\s+(?P<value>[A-Za-z0-9._~+/-]{12,}=*)")

#: The base64 ``user:password`` pair of an ``Authorization: Basic ...`` header.
_BASIC_AUTH = re.compile(r"(?i)\bAuthorization\s*:\s*Basic\s+(?P<value>[A-Za-z0-9+/]{8,}=*)")

#: The key of an Azure connection string, "AccountKey=...;EndpointSuffix=...".
_ACCOUNT_KEY = re.compile(
    r"(?i)\b(?:Account|SharedAccess)Key\s*=\s*(?P<value>[A-Za-z0-9+/]{20,}={0,2})"
)
#: The password of ``curl -u user:password``; a variable, ``"$USER:$PASS"``, is none.
_CURL_USER = re.compile(
    r"\bcurl\b[^\n|]{0,300}?[ \t](?:-u|--user)[ \t=]*[\"']?[^\s:\"'$]{1,100}:(?P<value>[^\s\"'$]+)"
)

#: The words that name a password-like value. They may name what it opens, "hasło do Wi-Fi:".
_CREDENTIAL_LABELS = r"password|passwd|has[łl]o|has[łl]a|pin|kod\s+dost[ęe]pu"

#: A tag that closes an element or breaks a line, which ends a bare value: in "<b>Hasło:</b>
#: Zima2026!" it was taken for the password, which went out in clear.
_TAG = r"(?:</[A-Za-z][\w:.-]{{0,60}}[ \t]{{0,9}}>|<br[ \t]{{0,9}}/?>)"

#: The value after a label. A quoted value is taken whole, spaces included, because passphrases
#: are what password policies now ask for. A bare one ends at whitespace or at one of the `stop`
#: characters, and leaves out one ".", ",", ";", ")" or "]" that closes the sentence: "hasło:
#: Zima2026." masked with its full stop gave a value no later bare "Zima2026" matched, so the
#: repeat went out in clear.
_VALUE = (
    r"(?:\"(?P<dq>[^\"\n]{{1,200}})\"|'(?P<sq>[^'\n]{{1,200}})'"
    r"|[„“”«»](?P<pq>[^\"„“”«»\n]{{1,200}})[\"“”«»]"
    rf"|[\"']?(?P<bare>(?:(?!{_TAG})[^\s\"'{{stop}}]){{{{{{shortest}},}}}}?)[.,;)\]]?"
    rf"(?:(?={_TAG})|(?![^\s\"'{{stop}}])))"
)

#: Assignments such as `password: hunter2` or `DB_PASSWORD="abc"`. The value is a named group.
#: The left boundary is a lookbehind rather than ``\b`` so a prefixed name still matches: in
#: ``DB_PASSWORD`` the character before the keyword is an underscore, which ``\b`` treats as part of
#: the same word and would therefore skip. For the same reason "key" and "pass" count as labels
#: only as the last part of a compound name, ``SECRET_KEY``, ``APP_KEY``, ``DB_PASS``, the way
#: settings and .env files name them; alone they are ordinary words. After an explicit ":" or "="
#: a bare value runs to whitespace, so a password with "," or ";" in it is not cut short.
_ASSIGNMENT = re.compile(
    r"(?i)(?<![A-Za-z0-9])"
    rf"(?:(?:{_CREDENTIAL_LABELS})(?:\s+(?:do|dla|od)\s+[\w-]{{1,20}})?"
    r"|pwd|secret|token|api[_-]?key|access[_-]?key|client[_-]?secret"
    r"|(?<=[_-])key|(?<=[_-])pass"
    r"|klucz|login|u[żz]ytkownik)"
    r"(?:\s+to)?\s*[:=]\s*" + _VALUE.format(stop="", shortest=4)
)

#: Which password it is: "hasło tymczasowe Zima2026!".
_WHICH = r"(?:tymczasow|jednorazow|startow|pocz[ąa]tkow|domy[śs]ln|now)(?:e|ym)"

#: Polish and English phrasings that introduce a credential without a colon or an equals sign:
#: "hasło Zima2026", "hasło to Zima2026", "password Zima2026". The word alone is not enough —
#: see :func:`_looks_like_a_secret`.
_LABELLED = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?:has[łl]o|has[łl]em|password|pin|kod\s+dost[ęe]pu)"
    rf"(?:[ \t]+{_WHICH})?(?:\s+to)?\s+" + _VALUE.format(stop=",;:", shortest=6)
)

#: A credential named by one or two words of the same line before its colon: "Hasło
#: administratora:", "hasło użytkownika admin:", "Hasło do panelu klienta:". Those words could
#: also be a sentence that reaches a colon later, so the value must look like a password, and not
#: like the date or time such a sentence ends in, "Hasło ważne do: 2026-05-31"; the line break
#: and the word count keep the label from running into prose.
_NAMED_ASSIGNMENT = re.compile(
    rf"(?i)(?<![A-Za-z0-9])(?:{_CREDENTIAL_LABELS})(?:[ \t]+(?:do|dla|od))?"
    r"(?:[ \t]+[^\W\d_][\w-]{0,19}){1,2}[ \t]*:[ \t]*" + _VALUE.format(stop="", shortest=4)
)

#: The password in a sentence that names what it opens, "Hasło do poczty to Zima2026!", or that
#: says what it is, "hasło brzmi Zima2026!", and after "pass:", which is also "Pass: 12 tests". The
#: value must look like a password: "hasło do poczty to podstawa" is advice.
_SAID = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?:(?:has[łl](?:o|em)|password|kod\s+dost[ęe]pu)"
    r"(?:[ \t]+(?:do|dla|od|na)(?:[ \t]+[^\W\d_][\w-]{0,19}){1,3}?)?"
    r"[ \t]+(?:to|brzmi|jest|is)(?:[ \t]+nast[ęe]puj[ąa]c[oey])?+(?:[ \t]*+:)?+"
    r"|pass[ \t]*[:=])[ \t]*+" + _VALUE.format(stop=",;", shortest=6)
)
#: A word between "hasło" and what gives it; one that joins two things starts another subject,
#: "hasło i numer zamówienia: ZAM/2026/15".
_WORD_BETWEEN = (
    r"(?:[ \t]+(?!(?:i|oraz|lub|albo|a|and|or|nie|not)\b)"
    r"(?:[^\W\d_][\w-]{0,19}|\d{1,12}(?![\w-])))"
)
_IN_BRACKETS = r"[ \t]*\([^()\n]{1,40}\)"
#: The same with more words between, "Hasło tymczasowe do konta brzmi: Zima2026!", with which one in
#: brackets, "Hasło (tymczasowe): Zima2026!", or with what it was changed to.
_SAID_AT_LENGTH = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?:has[łl](?:o|em|a)|password|kod\s+dost[ęe]pu)"
    rf"(?:{_IN_BRACKETS}{_WORD_BETWEEN}{{0,6}}?|{_WORD_BETWEEN}{{1,6}}?(?:{_IN_BRACKETS})?)"
    r"(?:[ \t]*:|[ \t]+[-\u2014](?=[ \t])"
    r"|[ \t]+(?:to|brzmi|jest|is)(?:[ \t]+nast[ęe]puj[ąa]c[oey])?(?:[ \t]*+:)?+"
    r"|[ \t]+(?:(?:zmienion|ustawion|zresetowan)[eoy][ \t]+na|(?:changed|set|reset)[ \t]+to"
    r"|(?:zmieni|ustawi|zresetowa)(?:li[śs]my|[łl][ea]m|[łl]a?|li)[ \t]+na)"
    r"(?:[ \t]*+:)?+)(?:(?<=:)[ \t]*+\r?\n)?+[ \t]*+" + _VALUE.format(stop=",;", shortest=6)
)
#: A digit, or a symbol inside: "odwagi!" ends a sentence and "e-mail" is a word.
_MADE_UP = re.compile(r"\d|[!#$%^&*+=?_](?=.)")
#: What else such a sentence ends in: how long a password is, "90-dniowe", where to change it or
#: whom to ask.
_NOT_SAID = re.compile(
    r"\d{1,4}-[^\W\d_]+|(?i:https?://|www\.)\S*|[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,8}"
)
#: A password that is one word without a digit or a symbol, "Hasło tymczasowe do konta brzmi:
#: zimowysen". It looks like any word, so the sentence has to give it as the last thing it says and
#: name what the password opens or what kind it is: "Hasło kampanii brzmi: Odwagi!" is a slogan.
_ONE_WORD_SAID = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?P<label>has[łl](?:o|em)|password|passphrase)"
    rf"(?P<between>(?:{_IN_BRACKETS})?{_WORD_BETWEEN}{{0,6}}?(?:{_IN_BRACKETS})?)"
    r"(?:(?P<said>[ \t]+brzmi(?:[ \t]+nast[ęe]puj[ąa]co)?(?:[ \t]*+:)?+)"
    r"|(?P<colon>(?:[ \t]+(?:to|jest|is))?[ \t]*:)|(?P<is>[ \t]+jest))"
    r"(?:(?<=:)[ \t]*+\r?\n)?+[ \t]*+[\"'„“”]?(?P<value>[^\W\d_]{4,40})[\"'“”]?"
    r"(?=[.,;!)]{0,2}[ \t]*(?:[\r\n<\"}]|\Z)|[.,;][ \t]|(?(said)[ \t]+[-\u2013\u2014][ \t]|(?!)))"
)
#: The same in quotes, where it may be several words: "Hasło tymczasowe do konta to „zimowy sen”".
_WORDS_SAID = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?P<label>has[łl](?:o|em)|password|passphrase)"
    rf"(?P<between>(?:{_IN_BRACKETS})?{_WORD_BETWEEN}{{0,6}}?(?:{_IN_BRACKETS})?)"
    r"(?:(?P<said>[ \t]+(?:to|jest|is|brzmi)(?:[ \t]+nast[ęe]puj[ąa]c[oey])?(?:[ \t]*+:)?+)"
    r"|(?P<colon>[ \t]*:))(?:(?<=:)[ \t]*+\r?\n)?+[ \t]*+[\"'„“«»]"
    r"(?P<value>[^\W\d_]{2,30}(?:[ -][^\W\d_]{1,30}){1,9})[\"'“”«»]"
)
#: What a password opens and what kind it is, in the words between it and its value.
_OF_AN_ACCOUNT = re.compile(
    r"(?i)(?<!\w)(?:kont(?:o|a|em)|panel[ua]?|poczt[ayę]|skrzynk[iaę]|system[ua]?|serwer[ua]?|sieci|wi-?fi"
    r"|router[a]?|komputera|laptopa|tabletu|telefonu|drukarki|kamery|sejfu|alarmu"
    r"|skanera|domofonu|modemu|rejestratora|chmury|konsoli"
    r"|aplikacji|portalu|serwisu|platformy|sklepu|bazy|vpn"
    r"|crm|erp|ftp|ssh|bios|intranetu|banku|dysku|pliku|archiwum|logowania|u[żz]ytkowni(?:ka|czki)"
    r"|administratora|admina|klient(?:a|ki)|pracownika|go[śs]cia|dost[ęe]pu"
    r"|(?:tymczasow|jednorazow|startow|domy[śs]ln|pocz[ąa]tkow)(?:e|ym)"
    r"|accounts?|e?-?mail|mailbox|server|network|admin|user|login|database|laptop|portal"
    r"|temporary)(?!\w)"
)
#: The same in front of the password: "Twoje hasło brzmi: ...", "Your temporary password is: ...".
_OF_SOMEONE = re.compile(
    r"(?i)(?<!\w)(?:twoj[ea]|pa[ńn]stwa|your|tymczasowe|temporary|jednorazowe|one-time|startowe"
    r"|domy[śs]lne|default|pocz[ąa]tkowe|initial)[ \t]+(?:(?:nowe|new)[ \t]+)?\Z"
)
#: Where a label before a mere colon has to start: "Zmień hasło do konta: instrukcja" is a heading.
_LABEL_STARTS = re.compile(r"(?i)(?:\A|[\n.!?;:,>(\"'„-])[ \t]*(?:(?:nowe|new|the)[ \t]+)?\Z")
#: Words that say something of a password in the place of one: its state, "wygasłe", "wymagane",
#: "invalid"; what to do, "podaj", "zmienić"; or whose value it is, "nazwisko".
_SAYS_OF_A_PASSWORD = re.compile(
    r"(?i)[^\W\d_]*(?:[nłtw]e|[sżcg]ze|[bmpr]e|[kg]ie|[ąe]ce|[aeiyąę]ć|jcie)"
    r"|(?:un|in)[a-z]*(?:ed|id|ct)|[a-z]+(?:ed|ing)"
    r"|has[łl][aoe]m?|passwords?|nazwisk[oa]|numer|pesel|telefon|e?mail|adres|login|username|imi[ęe]"
    r"|brak|formularz|kontakt|link|za[łl][ąa]cznik|opcjonaln[ey]"
    r"|zmie[ńn]|wpisz|podaj|ustaw|patrz|zobacz|sprawd[źz]|zapytaj|wy[śs]lij|zapomnia[łl][ea]m"
    r"|instrukcja|poradnik|pomoc|minimum|maksimum|maximum|ci[ąa]g|[^\W\d_]*o[śs][ćc]|unknown|hidden"
    r"|secret|string|number|random|optional|default|missing|empty|expires?|strong|please|contact"
    r"|identycznie|podobnie|inaczej|dobrze|dziwnie|znajomo"
    r"|nast[ęe]puj[ąa]co|poni[żz]ej|powy[żz]ej|sekret|tajemnic[aą]"
)
#: The six digits of a BLIK payment, "kod BLIK: 123456". "BLIK 123456 zł" is an amount.
_BLIK = re.compile(
    r"(?i)(?<!\w)(?:kod(?:u|em)?[ \t]{1,9}(?:p[łl]atno[śs]ci[ \t]{1,9})?BLIK(?:-?(?:a|u|iem))?"
    r"(?:[ \t]{1,9}to)?[ \t]{0,9}[:=-]?"
    r"|BLIK[ \t]{0,9}:(?![ \t]{0,9}\d{3}[ -]?\d{3}[ \t]{0,9}(?:[.,]\d|z[łl]|PLN)))"
    r"[ \t]{0,9}(?P<value>\d{3}[ -]?\d{3})(?!\d)"
)

#: A PIN is four to eight digits, shorter than any other labelled secret, so it gets its own rule:
#: "PIN 4321", "PIN do karty: 4321", "kod PIN to 4321".
_PIN = re.compile(
    r"(?i)(?<![A-Za-z0-9])PIN(?:-?(?:u|em|y))?(?:\s+(?:do\s+[\w-]+|karty|kod|code|to"
    r"|brzmi|jest|is|(?:tymczasow|jednorazow|startow|pocz[ąa]tkow|now)y))*"
    r"\s*(?:[:=]\s*)?(?P<value>\d{4,8})(?!\d)"
)


#: A bare value after a label that is code or a rule about passwords rather than one: a type or an
#: empty value, ``token: string``, ``password: None``, and a read of the environment,
#: ``password = os.environ["DB_PASSWORD"]``. Taken for a password, "None" was masked in the rest of
#: the conversation as well. In quotes any of them may be the password, and stays one.
_STAND_IN = re.compile(
    r"(?:None|null|undefined|string|number|boolean|SecretStr|true|false)"
    r"(?:\|(?:None|null|undefined|string|number|boolean))*"
    r"|(?i:warto[śs][ćc]|value|required|optional|wymagan[ea])"
    r"|(?:os\.environ(?:\.get)?|(?:os\.|System\.)?getenv)[\[(]\w*[\])]?"
    r"|process\.env(?:\.\w+|\[)"
    r"|(?:Optional|Union)\[[\w|]*\]?"
)
#: "Hasło: minimum 8 znaków": the length a password must have.
_LENGTH_RULE = re.compile(
    r"(?i)(?:minimum|maksimum|maximum|przynajmniej|min\.|maks\.|max\.)[ \t]+\d{1,3}(?!\w)"
)
#: What a read of the environment falls back on is a password in the code after all:
#: ``os.getenv("DB_PASSWORD", "Zima2026!")``, ``process.env.DB_PASS || "Zima2026!"``.
_ENVIRONMENT_DEFAULT = re.compile(
    r"(?:(?:os\.environ\.get|(?:os\.|System\.)?getenv)\([ \t]*[\"']\w{1,60}[\"'][ \t]*,[ \t]*"
    r"|(?:os\.environ(?:\.get)?[\[(]|(?:os\.|System\.)?getenv\(|process\.env(?:\.|\[))"
    r"[\"']?\w{1,60}[\"']?[\])]?[ \t]*(?:\bor\b|\|\||\?\?|\?:)[ \t]*)"
    r"(?:\"(?P<dq>[^\"\n]{4,200})\"|'(?P<sq>[^'\n]{4,200})')"
)


def _is_a_stand_in(text: str, match: re.Match[str]) -> bool:
    """Return whether a labelled bare value stands where a credential would, and is none."""
    if match["bare"] is None:
        return False
    return (
        _STAND_IN.fullmatch(match["bare"]) is not None
        or _LENGTH_RULE.match(text, match.start("bare")) is not None
    )


def _looks_like_a_secret(value: str) -> bool:
    """Return whether a word following "hasło" is plausibly the password rather than the sentence.

    Without a colon there is nothing to say where the credential starts, so "hasło zostało
    zmienione" would mask the next ordinary Polish word. A password carries a digit or a symbol
    almost without exception; a word in a sentence does not.
    """
    return any(character.isdigit() or not character.isalnum() for character in value)


#: A date or a time of day, written with dashes, dots, slashes or colons.
_DATE_OR_TIME = re.compile(r"\d{1,4}(?:[-./:]\d{1,4}){1,2}")


def _looks_like_a_named_secret(value: str) -> bool:
    """Return whether the value after "Hasło administratora:" is the password, not a date."""
    return _looks_like_a_secret(value) and _DATE_OR_TIME.fullmatch(value) is None


def _looks_like_a_said_secret(value: str) -> bool:
    """Whether a word a sentence gives as the password has letters and a digit or a symbol."""
    return _looks_like_a_named_secret(value) and any(map(str.isalpha, value))


def _looks_like_a_secret_said_at_length(value: str) -> bool:
    """The same with more words before it, after which an address or a word is likelier."""
    return (
        _MADE_UP.search(value) is not None
        and _looks_like_a_said_secret(value)
        and _NOT_SAID.fullmatch(value) is None
    )


def _looks_like_a_labelled_secret(value: str) -> bool:
    """Whether what follows "hasło" is one, not a remark in brackets, "hasło (tymczasowe)"."""
    return _looks_like_a_secret(value) and re.match(r"\([^\W\d_]+\Z", value) is None


def _looks_like_a_cell_secret(value: str) -> bool:
    """Whether a cell under "Hasło" is a password: "hasło" also heads the entries of a glossary."""
    return len(value) >= 4 and not re.search(r"\s", value) and _looks_like_a_named_secret(value)


#: A quoted key and its value, as JSON, a Python dictionary or a PHP array writes them:
#: ``"password": "Zima2026!"``. The value may lack its closing quote in a log cut short, and only
#: a number may stand without quotes, so ``null``, ``true`` and a variable's name are no value.
#: Which keys name a credential is for :func:`credential_kind` to say.
_KEYED = re.compile(
    r"[\"'`„“”](?P<key>[@$#]?[^\W\d][\w .:/-]{1,60})[\"'`“”]\s{0,200}(?::|=>?)\s{0,200}"
    r"(?:\{\s{0,200}[\"'](?:value|warto[śs][ćc]|current|new|old)[\"']\s{0,200}:\s{0,200})?"
    r"(?:\"(?P<dq>[^\"\n]+(?:\"(?![\s,;:)\]}]|$)[^\"\n]+){0,5})\""
    r"|'(?P<sq>[^'\n]+(?:'(?![\s,;:)\]}]|$)[^'\n]+){0,5})'"
    r"|[„“”](?P<tq>[^„“”\n]+)[“”]|`(?P<bq>[^`\n]+)`"
    r"|[\"'](?P<cut>[^\s\"']+)|\[(?P<items>[^\[\]{}]{1,1000})"
    r"|(?P<bare>\d{4,20})(?![\w.]))"
)
#: One value of a list under such a key.
_ITEM = re.compile(r"\"(?P<dq>[^\"\n]+)\"|'(?P<sq>[^'\n]+)'")

#: Words of a key that name a password.
_PASSWORD_WORDS = frozenset(
    {
        "password", "passwords", "passwd", "passphrase", "passcode", "pwd",
        "haslo", "hasla", "haslem",
    }
)  # fmt: skip
#: The same at the end of a key whose words run together, "userpassword".
_PASSWORD_ENDING = re.compile(r"(?:passwords?|passwd|passphrase|haslo)$")
#: The end of a key, its words written together, that names an API key or a secret.
_KEY_NAMES = re.compile(
    r"(?:api|access|secret|private|encryption|signing|master|auth|account|license|ssh)keys?v?$"
    r"|secrets?$|klucz(?:api|dostepu)$|token$"
)
#: Words before "token" in a key that make it a place in a list or a mark in a model's vocabulary.
_OTHER_TOKENS = frozenset(
    {"next", "page", "continuation", "sync", "pad", "eos", "bos", "unk", "sep", "cls", "mask"}
)
#: Last words of a key that make it say something about a value rather than hold it:
#: "password_changed_at", "token_type", "phone_verified_at".
_ABOUT_A_VALUE = frozenset({
    "algorithm", "at", "change", "changed", "count", "date", "disabled", "enabled", "error",
    "expired",
    "expires", "expiry", "field", "file", "help", "hint", "id", "label", "length", "link", "max",
    "message", "min", "name", "path", "placeholder", "policy", "required", "rules", "state",
    "status", "strength", "time", "type", "updated", "uri", "url",
})  # fmt: skip

#: What stands where a credential would: a type, an empty value's name, a value already starred
#: out, a template's variable or a token.
_NO_CREDENTIAL = re.compile(
    r"(?i)string|str|null|none|nil|true|false|undefined|required|optional|password|has[łl]o"
    r"|[*•·.x-]+|\$\{[^{}]*\}|\{\{[^{}]*\}\}|<[^<>]*>"
)


#: Every cell of a table is read as a possible name of a field, so the letters nearly all of them
#: are written with are changed at once, and only the others one by one.
_POLISH_LETTERS = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
_CAMEL_CASE = re.compile(r"(?<=[a-z])(?=[A-Z])")
_KEY_WORD = re.compile(r"[^\W\d_]+")


def key_words(key: str) -> list[str]:
    """The words of a field's name, in lowercase and without the marks of Polish letters.

    ``"dbPassword"``, ``"DB_PASSWORD"`` and ``"db-password"`` are all "db", "password", and
    ``"HASŁO"`` is one word, "haslo".
    """
    plain = key.translate(_POLISH_LETTERS)
    if not plain.isascii():
        plain = unicodedata.normalize("NFKD", plain)
        plain = "".join(char for char in plain if not unicodedata.combining(char))
    if not plain.islower():
        plain = _CAMEL_CASE.sub(" ", plain).lower()
    return _KEY_WORD.findall(plain)


def says_about_a_value(words: list[str]) -> bool:
    """Whether a key of these words describes a value, "password_changed_at", and holds none."""
    return bool(words) and words[-1] in _ABOUT_A_VALUE


def credential_kind(key: str) -> str | None:
    """What a field named `key` holds: a ``"password"``, a ``"pin"``, an ``"api_key"`` or None.

    A key with a word after "password" that does not say what it holds, ``"password_admin"``, is
    ``"password_other"``: a date under it is taken for a date. Each kind is itself a key of its
    kind, so a value alone can be read as one under it.
    """
    words = key_words(key)
    if len(words) > 1 and words[-1] in ("value", "wartosc"):
        words = words[:-1]
    if says_about_a_value(words):
        return None
    name = "".join(words)
    if name.endswith("koddostepu") or _PASSWORD_ENDING.search(name) or words[-1:] == ["pwd"]:
        return "password"
    if not _PASSWORD_WORDS.isdisjoint(words) or "koddostepu" in name:
        own = words[-1] in _PASSWORD_WORDS and (len(words) == 1 or words[-1] != "hasla")
        return "password" if own else "password_other"  # "data_zmiany_hasla" is a date
    if "pin" in words:
        return "pin"
    if words[-1:] == ["pass"]:
        return "api_key"  # "db_pass", but also "first_pass": "done", so only a random value
    if _KEY_NAMES.search(name) and _OTHER_TOKENS.isdisjoint(words):
        return "api_key"
    return None


def _is_the_credential(kind: str | None, value: str) -> bool:
    """Whether the value under a key of this kind is the credential, not a stand-in for one.

    Under "password" any value may be one, an ordinary word too; a key or a token is random, so
    it has a digit, a symbol or a capital inside and no space.
    """
    if kind is None or _NO_CREDENTIAL.fullmatch(value):
        return False
    if kind != "password" and _DATE_OR_TIME.fullmatch(value):
        return False
    if kind == "pin":
        return value.isdigit() and 4 <= len(value) <= 12
    if kind in ("password", "password_other"):
        return len(value) >= 4
    return len(value) >= 8 and not re.search(r"\s", value) and _looks_like_a_token(value)


def _looks_like_a_token(value: str) -> bool:
    """Return whether the word after "Bearer" is a token rather than English prose.

    "bearer responsibilities" is long enough to pass for a token; a word has no digit, no symbol
    and no capital letter inside it, while a random token almost always has one of them.
    """
    return _looks_like_a_secret(value) or any(character.isupper() for character in value[1:])


#: Rules that mask a captured value rather than the whole match: the pattern, the score of a hit,
#: and an optional check that the value is a credential rather than the sentence around it.
#: A credential in a URL or an auth header is certain from its structure. An explicitly labelled
#: assignment ("hasło: ...") is more certain than a statistical name guess, so it outranks the NER
#: guard (0.85) when the two overlap. A password introduced by a word rather than by punctuation
#: is still labelled, but the value is only a guess at where it ends, so it scores below that.
_VALUE_RULES: tuple[tuple[re.Pattern[str], float, Callable[[str], bool] | None], ...] = (
    (_URL_CREDENTIALS, 1.0, None),
    (_BEARER, 1.0, _looks_like_a_token),
    (_BASIC_AUTH, 1.0, None),
    (_ACCOUNT_KEY, 1.0, None),
    (_CURL_USER, 1.0, None),
    (_BLIK, 0.9, None),
    (_ASSIGNMENT, 0.9, None),
    (_NAMED_ASSIGNMENT, 0.9, _looks_like_a_named_secret),
    (_PIN, 0.9, None),
    (_LABELLED, 0.88, _looks_like_a_labelled_secret),
    (_SAID, 0.88, _looks_like_a_said_secret),
    (_SAID_AT_LENGTH, 0.88, _looks_like_a_secret_said_at_length),
)

_PASSWORDS = ("hasł", "hasl", "password", "dostęp", "dostep")
#: What a text must hold for a rule to find anything in it, in lowercase. Most hold no credential,
#: and a rule that starts at the edge of a word is tried at every word to learn that.
_LOOKED_FOR_FIRST: dict[re.Pattern[str], Needed] = {
    **{
        pattern: words
        for start, words in (
            (r"\bsk-", ("sk-",)),
            (r"\b[rs]k_", ("k_live_", "k_test_")),
            (r"\bgh[pousr]_", ("ghp_", "gho_", "ghu_", "ghs_", "ghr_")),
            (r"\bgithub_pat_", ("github_pat_",)),
            (r"\bglpat-", ("glpat-",)),
            (r"\bxox", ("xox",)),
            (r"\b(?:AKIA|ASIA)", ("akia", "asia")),
            (r"\bnpm_", ("npm_",)),
            (r"\bhf_", ("hf_",)),
            (r"\bAIza", ("aiza",)),
            (r"(?<![A-Za-z0-9_-])eyJ", ("eyj",)),
        )
        for pattern in _WHOLE_MATCH
        if pattern.pattern.startswith(start)
    },
    _URL_CREDENTIALS: ("://",),
    _BEARER: ("bearer",),
    _BASIC_AUTH: ("authorization",),
    _ACCOUNT_KEY: ("accountkey", "sharedaccesskey"),
    _CURL_USER: ("curl",),
    _BLIK: ("blik",),
    _ASSIGNMENT: (
        *_PASSWORDS,
        *("pass", "pin", "pwd", "secret", "token", "key", "klucz", "login"),
        *("użytkownik", "uzytkownik"),
    ),
    _NAMED_ASSIGNMENT: (*_PASSWORDS, "passwd", "pin"),
    _PIN: ("pin",),
    _LABELLED: (*_PASSWORDS, "pin"),
    _SAID: (*_PASSWORDS, "pass"),
    _SAID_AT_LENGTH: _PASSWORDS,
}

#: The rules above whose value may be a type or a read of the environment instead.
_MAY_BE_CODE = (_ASSIGNMENT, _NAMED_ASSIGNMENT, _SAID_AT_LENGTH)


def _value_span(match: re.Match[str]) -> tuple[int, int]:
    """Return the extent of whichever value group took part in the match."""
    for name in ("value", "dq", "sq", "pq", "tq", "bq", "cut", "bare"):
        if name in match.re.groupindex and match.group(name) is not None:
            return match.span(name)
    return match.span()


def _keyed_credentials(text: str) -> Iterator[tuple[int, int]]:
    """The extent of every credential under a quoted key, those of a list one by one."""
    for match in _KEYED.finditer(text):
        kind = credential_kind(match["key"])
        if kind is None or (match["bare"] is not None and kind == "api_key"):
            continue  # a number under "token" counts tokens or is one of a vocabulary
        found = [match]
        if match["items"] is not None:
            found = list(_ITEM.finditer(text, *match.span("items")))
        for one in found:
            start, end = _value_span(one)
            if _is_the_credential(kind, text[start:end]):
                yield start, end


#: A phrase in quotes that names a button or a message: "Nie pamiętam hasła".
_ABOUT_A_PASSWORD = re.compile(r"(?i)has[łl]|password|zmie[ńn]|wpisz|podaj")


def _passwords_of_words(text: str) -> Iterator[tuple[int, int]]:
    """The extent of every password without a digit that a sentence gives: "... brzmi: kotek"."""
    for match in _ONE_WORD_SAID.finditer(text):
        before = text[max(0, match.start() - 40) : match.start()]
        between = match["between"]
        someones = _OF_SOMEONE.search(before) is not None
        if _OF_AN_ACCOUNT.search(between) is None and (between.strip() or not someones):
            continue
        if match["is"] and not match["label"].lower().endswith("em"):
            continue  # "hasłem do konta jest kotek" gives one, "hasło do konta jest tajne" does not
        if match["colon"] and not someones and _LABEL_STARTS.search(before) is None:
            continue
        value = match["value"]
        if len(value) < 6 and not match["said"]:
            continue  # "Hasło administratora: brak"
        if _SAYS_OF_A_PASSWORD.fullmatch(value) or _NO_CREDENTIAL.fullmatch(value):
            continue
        if "\n" in text[match.end("between") : match.start("value")] and not value.islower():
            continue  # a heading on the next line
        yield match.span("value")
    for match in _WORDS_SAID.finditer(text):
        before = text[max(0, match.start() - 40) : match.start()]
        between = match["between"]
        someones = _OF_SOMEONE.search(before) is not None
        if _OF_AN_ACCOUNT.search(between) is None and (between.strip() or not someones):
            continue  # "Hasło naszej kampanii brzmi: „Razem dla rzeki”" is a slogan
        if match["colon"] and not someones and _LABEL_STARTS.search(before) is None:
            continue
        if _ABOUT_A_PASSWORD.search(match["value"]) is None:
            yield match.span("value")


def _credentials_in_cells(text: str) -> Iterator[tuple[int, int]]:
    """The extent of every password in a table: "Hasło;Zima2026!", "| Hasło | Zima2026! |"."""
    heads = lru_cache(maxsize=None)(_heads_a_credential_table)  # for this text alone
    for name, start, end in _tables.in_cells(text, heads):
        value = text[start:end]
        kind = credential_kind(name)
        if _is_the_credential(kind, value) and (kind == "pin" or _looks_like_a_cell_secret(value)):
            yield start, end


def _credentials_in_markup_and_sql(text: str) -> Iterator[tuple[int, int]]:
    """The extent of every credential an element or a column names: "<haslo>Zima2026!</haslo>"."""
    in_sql = ((named, False) for named in _tables.in_sql(text))
    for (name, start, end), loose in (
        *in_sql,
        *_markup.named(text, _heads_a_credential_table),
    ):
        value = text[start:end]
        kind = credential_kind(name) if len(name) <= 60 else None
        if not _is_the_credential(kind, value) or _PLACEHOLDER.fullmatch(value):
            continue
        if kind == "api_key" and value.isdigit():
            continue  # as under a quoted key, it counts tokens
        if not loose or kind == "pin" or _looks_like_a_cell_secret(value):
            yield start, end


#: What a program puts a value in the place of: "{haslo}", "%(haslo)s", ":haslo".
_PLACEHOLDER = re.compile(r"\{[^{}]*\}|%\(\w+\)s|:[a-z_]+")
#: A piece of every heading and name :func:`credential_kind` takes for a credential, in lowercase.
_CREDENTIAL_NAMES: Needed = (
    "hasł", "hasl", "pass", "pwd", "pin", "token", "secret", "key", "klucz", "dostęp", "dostep",
)  # fmt: skip


def _heads_a_credential_table(cell: str) -> bool:
    """Whether a cell names a credential. Other headings need no name here, only no digit."""
    return len(cell) <= 60 and credential_kind(cell) is not None


class SecretsGuard(Guard):
    """Detects credentials and private keys. Entity type is always ``SECRET``."""

    name = "secrets"

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Return spans covering credential-like substrings."""
        check_detect(text, enabled)
        if "SECRET" not in enabled:
            return []
        # A key block taken up to its last base64 line ends in a newline; the span stops before
        # it so the token does not swallow the paragraph break.
        lowercase, words = lowered(text), distinct_words(text)
        spans = [
            Span(m.start(), m.start() + len(m.group().rstrip()), "SECRET", 1.0, self.name)
            for pattern in _WHOLE_MATCH
            if may_hold(_LOOKED_FOR_FIRST.get(pattern), text, lowercase, words)
            for m in pattern.finditer(text)
        ]
        for pattern, score, plausible in _VALUE_RULES:
            if not may_hold(_LOOKED_FOR_FIRST.get(pattern), text, lowercase, words):
                continue
            for m in pattern.finditer(text):
                if pattern in _MAY_BE_CODE and _is_a_stand_in(text, m):
                    fallback = _ENVIRONMENT_DEFAULT.match(text, m.start("bare"))
                    if fallback and not _NO_CREDENTIAL.fullmatch(fallback["dq"] or fallback["sq"]):
                        spans.append(Span(*_value_span(fallback), "SECRET", score, self.name))
                    continue
                start, end = _value_span(m)
                if plausible is None or plausible(text[start:end]):
                    spans.append(Span(start, end, "SECRET", score, self.name))
        spans.extend(
            Span(start, end, "SECRET", 0.9, self.name) for start, end in _keyed_credentials(text)
        )
        if not may_hold(_CREDENTIAL_NAMES, text, lowercase):
            return spans
        spans.extend(
            Span(start, end, "SECRET", 0.88, self.name) for start, end in _passwords_of_words(text)
        )
        in_cells = [
            Span(start, end, "SECRET", 0.9, self.name)
            for found_in in (_credentials_in_cells, _credentials_in_markup_and_sql)
            for start, end in found_in(text)
        ]
        return spans + not_found_yet(in_cells, spans)
