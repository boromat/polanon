"""Names an organisation wants left alone: the platforms, tools and brands it talks about daily.

The Polish language model tags "Facebooka", "Canvie" and "Google Ads" as organisations and places,
so a marketing team asking how to plan a campaign sent "zrób post na <FIRMA_1>" and got an answer
about nothing. None of those names identifies anyone. An allowlist removes such detections before
tokens are assigned, and four limits keep it from becoming a way to unmask personal data:

* it only removes detections of names — people, organisations, places and the judge's context —
  never an identifier, an address, an e-mail or a secret, whatever text they cover;
* a detection is removed only when every word in it belongs to an allowed name, so a model span
  reading "Jan Kowalski z Facebooka" stays masked in full;
* a detection from the denylist, which includes any words a caller adds to mask in a single
  message, always stays;
* a person the Polish name guard found always stays. That guard needs evidence, a known first name
  or a form of address in front of the word, so "pani Ziaja" is a woman even where Ziaja is also an
  allowed brand.

Polish declines a brand like any other noun, so a name also matches its case forms: "Facebook"
covers "Facebooka" and "Facebookiem", "Canva" covers "Canvie", "YouTube" covers "YouTubie" and
"YouTube'a", "Linux" covers "Linuksie", "Django" covers "Djangu". Of a name of several words the
last one is declined: "Home Assistanta". Matching ignores letter case and Polish diacritics.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import cast

from polanon._view import as_read
from polanon.guards.names_pl import decline_feminine, decline_masculine, fold
from polanon.types import Span, check_items, check_text

#: Entity types an allowlist may remove. Identifiers are absent on purpose.
NAME_TYPES = frozenset({"PERSON", "ORG", "LOCATION", "OTHER"})

#: Guards whose detections are never removed: what somebody asked to mask stays masked, and so does
#: a value the mapping store of an index already holds a token for.
PROTECTED_SOURCES = frozenset({"denylist", "mapping_store"})

#: Guards whose people are never removed either, because they report a person only on evidence. A
#: brand a statistical model mistakes for a person is still released.
_PERSON_EVIDENCE_SOURCES = frozenset({"names_pl"})

#: Platforms and tools an office or marketing team in Poland names every day, the public
#: institutions and filing programs its staff name as often, and the models, tools and smart home
#: an AI agent names in every prompt, "HA" for Home Assistant among them, and the hardware it
#: compares and drives. Nothing here is also a first name ("Claude", "Miro"), but for "Płatnik",
#: the program ZUS contributions are filed with: a person of that name the name guard finds,
#: "pani Płatnik", stays masked whatever the list holds. A name that is an ordinary word too is
#: here once the Polish model masks it: "Word" went out as a person, and "MIT", the licence and
#: the university, as a company, with the "Mit" that opens a sentence after it. "Teams" and
#: "Make", which the model leaves alone, are not.
#:
#: The languages, frameworks, databases and tools a programmer writes about are here for the same
#: reason: declined, the Polish model reads them as names, "w Pythonie" and "w Ruście" as places,
#: "dzięki Pythonowi" as a person. Left out are those that name a person or a place in Poland in
#: one of their forms: "Kotlin" is a village near Jarocin, "Ruby", "Pascal", "Haskell" and "Julia"
#: are first names, "Kafka" and "Jenkins" surnames, "Perla", the genitive of "Perl", is a woman's
#: first name, and "Fedora" the genitive of a man's, Fedor.
WELL_KNOWN_NAMES: tuple[str, ...] = (
    "Facebook",
    "Instagram",
    "Messenger",
    "WhatsApp",
    "Threads",
    "Meta",
    "Meta Ads",
    "Meta Business Suite",
    "LinkedIn",
    "TikTok",
    "YouTube",
    "Twitter",
    "Pinterest",
    "Snapchat",
    "Reddit",
    "Telegram",
    "Discord",
    "Google",
    "Google Ads",
    "Google Analytics",
    "Google Tag Manager",
    "Google Search Console",
    "Search Console",
    "Google Business Profile",
    "Google Merchant Center",
    "Google Maps",
    "Google Meet",
    "Google Drive",
    "Google Docs",
    "Google Sheets",
    "Looker Studio",
    "Gmail",
    "Gemini",
    "Chrome",
    "Android",
    "Microsoft",
    "Microsoft Teams",
    "Microsoft Ads",
    "Outlook",
    "Word",
    "Excel",
    "PowerPoint",
    "OneDrive",
    "SharePoint",
    "Bing",
    "Copilot",
    "Windows",
    "Apple",
    "iPhone",
    "Amazon",
    "Allegro",
    "Ceneo",
    "OLX",
    "eBay",
    "AliExpress",
    "Temu",
    "Shopify",
    "WooCommerce",
    "WordPress",
    "PrestaShop",
    "Wix",
    "Squarespace",
    "Canva",
    "Figma",
    "Adobe",
    "Photoshop",
    "Lightroom",
    "Premiere Pro",
    "CapCut",
    "Slack",
    "Notion",
    "Asana",
    "Trello",
    "ClickUp",
    "Jira",
    "Confluence",
    "Monday.com",
    "Zoom",
    "Calendly",
    "Dropbox",
    "Zapier",
    "HubSpot",
    "Mailchimp",
    "GetResponse",
    "Brevo",
    "Salesforce",
    "Pipedrive",
    "Semrush",
    "Ahrefs",
    "Senuto",
    "Hotjar",
    "OpenAI",
    "ChatGPT",
    "Anthropic",
    "Perplexity",
    "Midjourney",
    "DALL-E",
    "Stable Diffusion",
    "DeepL",
    "OpenRouter",
    "DeepSeek",
    "Hugging Face",
    "Ollama",
    "LM Studio",
    "Claude Code",
    "Hermes Agent",
    "Nous Research",
    "Home Assistant",
    "HA",
    "GitHub",
    "GitLab",
    "Docker",
    "Linux",
    "Ubuntu",
    "MIT",
    "HACS",
    "Python",
    "Java",
    "JavaScript",
    "TypeScript",
    "Rust",
    "Golang",
    "Swift",
    "Scala",
    "Lua",
    "Bash",
    "PowerShell",
    "Matlab",
    "Elixir",
    "Erlang",
    "Fortran",
    "Cobol",
    "Assembler",
    "Markdown",
    "Django",
    "Flask",
    "React",
    "Angular",
    "Vue",
    "Vue.js",
    "Svelte",
    "Node.js",
    "Next.js",
    "Laravel",
    "Spring",
    "Spring Boot",
    "Bootstrap",
    "jQuery",
    "Tailwind",
    "Unity",
    "Pandas",
    "PyTorch",
    "TensorFlow",
    "Jupyter",
    "pytest",
    "Selenium",
    "Postgres",
    "PostgreSQL",
    "MySQL",
    "SQLite",
    "MongoDB",
    "Redis",
    "Elasticsearch",
    "Oracle",
    "Git",
    "Kubernetes",
    "Terraform",
    "Ansible",
    "Nginx",
    "Apache",
    "Grafana",
    "Prometheus",
    "Debian",
    "AWS",
    "Azure",
    "Heroku",
    "Vercel",
    "Netlify",
    "Firebase",
    "Supabase",
    "Cloudflare",
    "Vim",
    "Emacs",
    "PyCharm",
    "Eclipse",
    "Postman",
    "Visual Studio",
    "Visual Studio Code",
    "VS Code",
    "Raspberry Pi",
    "Dell",
    "Lenovo",
    "Samsung",
    "Roborock",
    "ZUS",
    "PUE ZUS",
    "eZUS",
    "Płatnik",
    "KRUS",
    "NFZ",
    "GUS",
    "KSeF",
    "ePUAP",
    "CEIDG",
    "PFRON",
)

#: Words that may join two allowed names inside one detection: "Facebooku i Instagramie".
_CONNECTORS = frozenset({"i", "oraz", "lub", "albo", "czy", "and", "or", "&", "+"})

#: Case endings written after an apostrophe or a hyphen: "Google'a", "ChatGPT-em".
_ATTACHED_ENDINGS = ("a", "u", "owi", "em", "iem", "ie", "e", "y", "i", "om", "ach", "ami")

#: A name shorter than this, counted in letters and digits, would allow far more than it names.
_MIN_NAME_LENGTH = 2

_VOWELS = frozenset("aeiouy")

_SEPARATORS = re.compile(r"[\s/]+")
_EDGE_PUNCTUATION = ".,;:!?()[]{}\"'„”«»"


def _words(text: str) -> list[str]:
    """Split a name or a detection into folded words, trimming punctuation at their edges.

    Both are read the way the guards read text, so "Face" + soft hyphen + "booku", copied from a
    web page, is still Facebook.
    """
    words: list[str] = []
    for raw in _SEPARATORS.split(as_read(text).replace("\u2019", "'")):
        word = fold(raw.strip(_EDGE_PUNCTUATION))
        if word:
            words.append(word)
    return words


def _masculine_forms(stem: str) -> set[str]:
    """Return the forms of a name declined as a masculine noun, a thing's among them.

    A name is declined as a man's first name is, which leaves out what only a thing has: the
    genitive in "-u", "JavaScriptu", and the locative of a stem in "-ct", "Reakcie" of "React".
    A name in "-t" is also written whole before the ending of its locative, "Reactcie".
    """
    forms = {fold(form) for form in decline_masculine(stem)}
    forms.add(stem + "u")
    if stem.endswith("t"):
        forms.add(stem + "cie")
    if stem.endswith("ct"):
        forms.add(stem[:-2] + "kcie")
    return forms


def _case_forms(word: str) -> set[str]:
    """Return a one-word name together with the forms Polish declension gives it.

    A name in "-x" is declined as written and as Polish spells its sound, "Linuxie" and
    "Linuksie". A name in "-o" after a consonant is declined on what stands before the "-o":
    "Djanga", "Djangu", "Trellem". It gives more forms than Polish has, as the declension of a
    town does, since a form nobody writes allows nothing.
    """
    forms = {word}
    forms.update(word + mark + ending for mark in "'-" for ending in _ATTACHED_ENDINGS)
    if not word[-1].isalpha() or len(word) < 3:
        return forms
    if word.endswith("a"):
        forms.update(fold(form) for form in decline_feminine(word))
        if word[-2] in "eou":
            forms.add(word[:-1] + "i")  # Lua → Lui
    elif word.endswith("e"):
        forms.update(_masculine_forms(word[:-1]))  # YouTube → YouTubie
    elif word.endswith("o"):
        if len(word) > 3 and word[-2] not in _VOWELS:
            forms.update(_masculine_forms(word[:-1]) - {word[:-1]})
    elif word[-1] not in "iuy":
        forms.update(_masculine_forms(word))
        if word.endswith("x"):
            forms.update(_masculine_forms(word[:-1] + "ks"))
    return forms


def allowlist_of(names: Allowlist | Iterable[str] | None) -> Allowlist | None:
    """Return an allowlist as it is, and one made of a list of names.

    Raises:
        TypeError: for a single string, and for anything that is no list.
    """
    if names is None or isinstance(names, Allowlist):
        return names
    given: object = names
    if hasattr(given, "drop_allowed") and not isinstance(given, type):
        return cast(Allowlist, given)  # an allowlist of the caller's own, matching its own way
    if isinstance(given, bytes) or not isinstance(given, Iterable):
        raise TypeError("allowlist takes a list of names, or an Allowlist([...]) of them")
    return Allowlist(names)


class Allowlist:
    """Public names that are never masked, matched word by word and in every case form."""

    def __init__(self, names: Iterable[str]) -> None:
        """Build the allowlist; blank lines and names under two characters are ignored.

        Raises:
            TypeError: for a single string, which would be read letter by letter and allow nothing,
                and for a name that is not a str.
        """
        if isinstance(names, str):
            raise TypeError("an Allowlist takes a list of names, not a single string: pass [name]")
        given: object = names
        if not isinstance(given, Iterable):
            raise TypeError(f"an Allowlist takes a list of names, not {type(given).__name__}")
        self._phrases: set[tuple[str, ...]] = set()
        for name in names:
            if not isinstance(name, str):
                raise TypeError(f"an Allowlist holds names that are str, not {type(name).__name__}")
            words = _words(name)
            if sum(character.isalnum() for word in words for character in word) < _MIN_NAME_LENGTH:
                continue
            # The last word of a longer name is the one Polish declines: "Home Assistanta".
            self._phrases.update((*words[:-1], form) for form in _case_forms(words[-1]))
        self._longest = max((len(phrase) for phrase in self._phrases), default=0)

    def __bool__(self) -> bool:
        """Return whether the allowlist names anything at all."""
        return bool(self._phrases)

    def allows(self, fragment: str) -> bool:
        """Return whether every word of `fragment` belongs to an allowed name.

        Connectors such as "i" or "and" may join two names, but a fragment has to contain at least
        one name to be allowed.
        """
        check_text(fragment)
        words = _words(fragment)
        if not words or not self._phrases:
            return False
        # reached[i] is None when the first i words cannot be explained, False when only
        # connectors explain them so far, and True once at least one allowed name did.
        reached: list[bool | None] = [False] + [None] * len(words)
        for index, word in enumerate(words):
            state = reached[index]
            if state is None:
                continue
            if word in _CONNECTORS:
                reached[index + 1] = state or bool(reached[index + 1])
            for length in range(1, min(self._longest, len(words) - index) + 1):
                if tuple(words[index : index + length]) in self._phrases:
                    reached[index + length] = True
        return reached[-1] is True

    def exempts(self, entity_type: str, fragment: str, source: str = "") -> bool:
        """Return whether a detection of `fragment` as `entity_type` should be left unmasked."""
        if not isinstance(entity_type, str) or not isinstance(source, str):
            raise TypeError(
                "exempts takes an entity type, a fragment and a guard's name, each a str, not "
                f"{type(entity_type).__name__} and {type(source).__name__}"
            )
        if entity_type not in NAME_TYPES or source in PROTECTED_SOURCES:
            return False
        if entity_type == "PERSON" and source in _PERSON_EVIDENCE_SOURCES:
            return False
        return self.allows(fragment)

    def drop_allowed(self, spans: list[Span], text: str) -> list[Span]:
        """Return the spans that remain once the detections of allowed names are removed."""
        if not self._phrases:
            return spans
        check_text(text)
        spans = check_items("spans", spans, one="Span", attribute="entity_type")
        return [
            span
            for span in spans
            if not self.exempts(span.entity_type, text[span.start : span.end], span.source)
        ]
