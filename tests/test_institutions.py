"""Courts, prosecutors' offices and public authorities stay readable; people next to them do not.

Every name, number and case here is invented.
"""

import re

import pytest

from polanon import (
    Anonymizer,
    CompanyGuard,
    DenylistGuard,
    MockJudge,
    PersonNameGuard,
    RegexGuard,
    default_guards,
)
from polanon._view import detection_view
from polanon.guards.base import Guard
from polanon.index import _with_hits
from polanon.institutions import (
    INSTITUTION_MODES,
    check_institutions,
    find_institutions,
    institutions_in,
    towns_of_places,
    without_institutions,
)
from polanon.policy import ENTITY_TYPES
from polanon.types import Span

ALL = set(ENTITY_TYPES)


class WordGuard(Guard):
    """Flags fixed phrases the way the language model flags names, every time they appear."""

    name = "spacy_ner"

    def __init__(self, entity_type: str, *phrases: str) -> None:
        self.entity_type = entity_type
        self.phrases = phrases

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        if self.entity_type not in enabled:
            return []
        spans = []
        for phrase in self.phrases:
            start = text.find(phrase)
            while start != -1:
                spans.append(Span(start, start + len(phrase), self.entity_type, 0.85, self.name))
                start = text.find(phrase, start + 1)
        return spans


def names(text: str) -> list[tuple[str, list[str]]]:
    """Each institution of `text`, as written, with its towns."""
    return [
        (text[found.start : found.end], [text[start:end] for start, end in found.towns])
        for found in find_institutions(text)
    ]


# ---------- reading the names ----------


@pytest.mark.parametrize(
    "marked",
    [
        "[Sąd Rejonowy w {Rzeszowie}] oddalił powództwo.",
        "Pozew do [Sądu Okręgowego w {Krakowie}].",
        "Apelację rozpoznał [Sąd Apelacyjny w {Lublinie}].",
        "Skarga kasacyjna do [Sądu Najwyższego].",
        "Wyrok [Naczelnego Sądu Administracyjnego].",
        "skarga do [Wojewódzkiego Sądu Administracyjnego w {Gliwicach}]",
        "Przed [Trybunałem Konstytucyjnym] toczy się",
        "[Prokuratura Rejonowa w {Lublinie}] wszczęła",
        "Zawiadomienie do [Prokuratury Okręgowej w {Gdańsku}]",
        "Decyzja [Urzędu Skarbowego w {Opolu}]",
        "Pismo do [Urzędu Miasta {Torunia}].",
        "[Urząd Gminy {Kłodawa}] ogłasza przetarg",
        "w [Urzędzie Gminy w {Kłodawie}]",
        "[Starostwo Powiatowe w {Mielcu}] wydało",
        "w [Starostwie Powiatowym w {Nowym Targu}]",
        "[Komornik Sądowy przy Sądzie Rejonowym w {Kielcach}] prowadzi",
        "Wniosek do [Komornika przy Sądzie Rejonowym w {Kielcach}]",
        "Sprawę prowadzi [I Wydział Cywilny].",
        "przekazano [II Wydziałowi Karnemu]",
        "w [Wydziale Ksiąg Wieczystych]",
        "[IV Wydział Pracy i Ubezpieczeń Społecznych Sądu Okręgowego w {Płocku}]",
        "[Sąd Rejonowy w {Rzeszowie}, I Wydział Cywilny].",
        "przez [Sąd Rejonowy dla {Krakowa-Śródmieścia} w {Krakowie}, XI Wydział Gospodarczy "
        "Krajowego Rejestru Sądowego], pod numerem",
        "[Sąd Rejonowy {Gdańsk-Północ} w {Gdańsku}]",
        "[Drugi Urząd Skarbowy {Warszawa-Śródmieście}]",
        "[Pierwszy Mazowiecki Urząd Skarbowy w {Warszawie}]",
        "w [Sądzie Okręgowym w {Gorzowie Wlkp.}] złożono",
        "[Urząd m.st. {Warszawy}]",
        "we Wrocławiu i [Sądzie Rejonowym we {Wrocławiu}]",
        "[Izba Cywilna Sądu Najwyższego]",
        "[Samorządowe Kolegium Odwoławcze w {Krakowie}]",
        "[Komenda Powiatowa Policji w {Zgierzu}]",
        "[Zakład Ubezpieczeń Społecznych I Oddział w {Łodzi}]",
        "[Urząd do Spraw Cudzoziemców]",
        "[Urzędu ds. Cudzoziemców]",
        "[Sąd Rejonowy dla {m. st. Warszawy} w {Warszawie}]",
        "[Starostwo Powiatowe w {Nowym Dworze Mazowieckim}]",
        "[Sąd Rejonowy] w dniu 12 maja",
        "pismo do [Urzędu Miasta]\nTorunia",
        # A code is no town, and capitals are a town only in a name written in capitals.
        "Pismo do [Urzędu Miasta] GK.6730.123.2024.AB",
        "[Sąd Rejonowy] w OR.0012.3.2024",
        "[Urząd Gminy] ŁOMIANKI ogłasza",
        "wyrokiem [WSA w {Gliwicach}]",
        "zgodnie z wyrokiem [SA w {Krakowie}]",
        "[SĄD REJONOWY W {RZESZOWIE}]",
        "do [sądu rejonowego w {Rzeszowie}]",
        "[Sad Rejonowy w {Rzeszowie}]",
        "[URZAD SKARBOWY W {OPOLU}]",
    ],
)
def test_a_name_is_read_whole_with_its_town(marked):
    """[...] marks a name, {...} its towns. Any letter case, with Polish letters or without."""
    text = re.sub(r"[][{}]", "", marked)
    expected = [
        (re.sub(r"[{}]", "", name), re.findall(r"\{([^}]*)\}", name))
        for name in re.findall(r"\[([^\]]*)\]", marked)
    ]
    assert names(text) == expected


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Komornik Sądowy przy Sądzie Rejonowym w Kielcach Anna Kowalska", "w Kielcach"),
        ("decyzję Urzędu Skarbowego w Opolu Janowi Kowalskiemu doręczono", "w Opolu"),
        ("Sędzia Sądu Rejonowego w Bochni Kowalska Anna", "w Bochni"),
        ("Sąd Rejonowy w Rzeszowie, sędzia Jan Nowak", "w Rzeszowie"),
    ],
)
def test_a_person_after_the_town_ends_the_name(text, name):
    (found,) = find_institutions(text)
    assert text[found.start : found.end].endswith(name)


@pytest.mark.parametrize(
    "text",
    [
        "Sądex Sp. z o.o. i Urządzenia Kowalski s.c.",
        "Kancelaria Sądowa Nowak prowadzi sprawę.",
        "Spotkałem Komornika wczoraj, a Komornik Jan był miły.",
        "Zakład Usług Remontowych i Kasa Zapomogowa",
        "Orlen SA w Płocku oraz Budex SA",
        "SO, SR i SA bez miasta",
        "W sadzie rosną jabłonie.",
        "Jan Kowalski zapłaci 1200 zł do 12 marca.",
    ],
)
def test_words_that_merely_look_like_a_name_are_no_institution(text):
    assert names(text) == []


def test_a_bare_head_names_an_institution_but_takes_no_town():
    """ "w urzędzie w Rzeszowie" names a place to go to, not an office whose town is its name."""
    assert names("pracuje w urzędzie w Rzeszowie") == [("urzędzie", [])]
    assert names("Sąd oddalił powództwo.") == [("Sąd", [])]


def test_a_line_break_ends_a_name():
    text = "SĄD REJONOWY W RZESZOWIE\nI WYDZIAŁ CYWILNY\nul. Piłsudskiego 28"
    assert names(text) == [
        ("SĄD REJONOWY W RZESZOWIE", ["RZESZOWIE"]),
        ("I WYDZIAŁ CYWILNY", []),
    ]


def test_a_name_written_with_escapes_is_read_as_the_guards_read_it():
    text = '{"organ": "S\\u0105d Rejonowy w Rzeszowie"}'
    (found,) = institutions_in(text, detection_view(text))
    assert text[found.start : found.end] == "S\\u0105d Rejonowy w Rzeszowie"
    assert [text[start:end] for start, end in found.towns] == ["Rzeszowie"]


def test_the_modes_are_checked():
    for mode in INSTITUTION_MODES:
        check_institutions(mode)
    with pytest.raises(ValueError, match="readable_with_town"):
        check_institutions("readable_with_towns")
    with pytest.raises(ValueError, match="institutions must be one of"):
        Anonymizer([RegexGuard()], institutions="keep")  # type: ignore[arg-type]


# ---------- what is removed, and what stays ----------

COURT = "Sąd Rejonowy w Rzeszowie"


def spans_of(text: str, *found: tuple[str, str, str]) -> list[Span]:
    return [
        Span(text.index(value), text.index(value) + len(value), kind, 0.85, source)
        for value, kind, source in found
    ]


def test_an_organisation_inside_a_name_leaves_its_town_as_a_place():
    spans = spans_of(COURT, (COURT, "ORG", "spacy_ner"))
    kept = without_institutions(spans, COURT, None, "readable", ALL)
    assert [(COURT[s.start : s.end], s.entity_type) for s in kept] == [("Rzeszowie", "LOCATION")]
    assert without_institutions(spans, COURT, None, "readable_with_town", ALL) == []
    assert without_institutions(spans, COURT, None, "masked", ALL) is spans


def test_a_town_stays_an_organisation_where_places_are_not_masked():
    spans = spans_of(COURT, (COURT, "ORG", "spacy_ner"))
    (kept,) = without_institutions(spans, COURT, None, "readable", {"ORG"})
    assert (COURT[kept.start : kept.end], kept.entity_type) == ("Rzeszowie", "ORG")


@pytest.mark.parametrize(
    ("value", "kind", "source"),
    [
        ("Rejonowy", "PERSON", "spacy_ner"),  # a person is never released
        ("Rzeszowie", "PERSON", "names_pl"),
        ("Rejonowy", "CASE_NUMBER", "regex_pl"),  # nor an identifier
        ("Sąd Rejonowy", "ORG", "denylist"),  # nor what somebody asked to mask
        ("Rzeszowie", "LOCATION", "mapping_store"),  # nor what an index holds a token for
        ("Rzeszowie", "CASE_REFERENCE", "regex_pl"),
        ("Rejonowy", "KSEF", "regex_pl"),
        ("Rzeszowie", "COORDINATES", "regex_pl"),
    ],
)
def test_what_must_stay_masked_stays_whatever_name_it_is_in(value, kind, source):
    spans = spans_of(COURT, (value, kind, source))
    assert without_institutions(spans, COURT, None, "readable_with_town", ALL) == spans


def test_a_detection_that_runs_past_the_name_stays_whole():
    text = "Urząd Skarbowy Consulting Sp. z o.o."
    spans = spans_of(text, (text, "ORG", "company_pl"), ("Urząd Skarbowy Consulting", "ORG", "x"))
    assert without_institutions(spans, text, None, "readable_with_town", ALL) == spans


# ---------- the pipeline ----------

RULES = [RegexGuard(), CompanyGuard(), PersonNameGuard()]


def anonymizer(*model: Guard, mode: str = "readable", judge=None) -> Anonymizer:
    return Anonymizer([*RULES, *model], judge=judge, institutions=mode)  # type: ignore[arg-type]


LETTER = "Sąd Rejonowy w Rzeszowie, I Wydział Cywilny."
MODEL = WordGuard("ORG", "Sąd Rejonowy w Rzeszowie", "I Wydział Cywilny")


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("readable", "Sąd Rejonowy w <MIEJSCE_1>, I Wydział Cywilny."),
        ("readable_with_town", LETTER),
        ("masked", "<FIRMA_1>, <FIRMA_2>."),
    ],
)
def test_a_court_and_its_department_go_out_as_the_mode_asks(mode, expected):
    assert anonymizer(MODEL, mode=mode).anonymize_sync(LETTER).anonymized == expected


def test_the_names_are_readable_by_default():
    assert Anonymizer([MODEL]).anonymize_sync(LETTER).anonymized == (
        "Sąd Rejonowy w <MIEJSCE_1>, I Wydział Cywilny."
    )


# The language model reads a quotation mark as a letter of the name next to it: of the first
# sentence it finds "„Sąd Rejonowy" and "I Wydział Cywilny”", of the second the department alone.
QUOTED_LETTER = "Pismo kieruję do sądu „Sąd Rejonowy, I Wydział Cywilny”."
QUOTED_MODEL = WordGuard("ORG", "„Sąd Rejonowy", "I Wydział Cywilny”")


@pytest.mark.parametrize(
    ("text", "found"),
    [
        (QUOTED_LETTER, ["„Sąd Rejonowy", "I Wydział Cywilny”"]),
        (
            "Sąd za to zostaje sądem. „Sąd Rejonowy, I Wydział Cywilny” idzie do modelu czytelnie",
            ["I Wydział Cywilny”"],
        ),
        ("Pismo kieruję do sądu „Sąd Rejonowy, I Wydział Cywilny”.", ["„Sąd Rejonowy, I Wydział"]),
        ("Pismo kieruję do sądu »Sąd Rejonowy, I Wydział Cywilny«.", ["»Sąd Rejonowy", "Cywilny«"]),
        (
            "Pismo kieruję do sądu ‚Sąd Rejonowy, I Wydział Cywilny’.",  # noqa: RUF001
            ["‚Sąd Rejonowy", "I Wydział Cywilny’"],  # noqa: RUF001
        ),
        ("Pismo kieruję do sądu “Sąd Rejonowy, I Wydział Cywilny”.", ["“Sąd Rejonowy", "Cywilny”"]),
        ("Pismo kieruję do sądu „Sąd Rejonowy, I Wydział Cywilny“.", ["„Sąd Rejonowy", "Cywilny“"]),
        ("Pismo kieruję do sądu «Sąd Rejonowy, I Wydział Cywilny».", ["«Sąd Rejonowy", "Cywilny»"]),
        ("Skarga do „Sądu Najwyższego”.", ["„Sądu Najwyższego”"]),
        ("Wniosek do »Trybunału Konstytucyjnego«.", ["»Trybunału Konstytucyjnego«"]),
        ("Pismo z „ Urzędu do Spraw Cudzoziemców ”.", ["„ Urzędu do Spraw Cudzoziemców ”"]),
    ],
)
def test_a_name_in_quotation_marks_is_as_readable_as_one_without(text, found):
    """The marks are no part of the name, however the model read them: nothing is masked."""
    result = anonymizer(WordGuard("ORG", *found)).anonymize_sync(text)
    assert result.anonymized == text
    assert result.mapping == {}


@pytest.mark.parametrize(
    ("text", "found", "expected"),
    [
        (
            "Pozew wnoszę do „Sądu Rejonowego w Rzeszowie, I Wydział Cywilny”.",
            ["„Sądu Rejonowego w Rzeszowie", "I Wydział Cywilny”"],
            "Pozew wnoszę do „Sądu Rejonowego w <MIEJSCE_1>, I Wydział Cywilny”.",
        ),
        (
            "Pismo trafiło do »Prokuratury Rejonowej w Rzeszowie«.",
            ["»Prokuratury Rejonowej w Rzeszowie«"],
            "Pismo trafiło do »Prokuratury Rejonowej w <MIEJSCE_1>«.",
        ),
        (
            "Wniosek złożono w ‚Urzędzie Skarbowym w Rzeszowie’.",  # noqa: RUF001
            ["‚Urzędzie Skarbowym w Rzeszowie’"],  # noqa: RUF001
            "Wniosek złożono w ‚Urzędzie Skarbowym w <MIEJSCE_1>’.",  # noqa: RUF001
        ),
        (
            "Wyrok wydał „Sąd Apelacyjny w Rzeszowie”.",
            ["Rzeszowie”"],  # the town alone, as a place
            "Wyrok wydał „Sąd Apelacyjny w <MIEJSCE_1>”.",
        ),
    ],
)
def test_the_town_of_a_name_in_quotation_marks_is_masked_as_a_place(text, found, expected):
    """The town is a value in a readable name too; the mark next to it stays in the text."""
    result = anonymizer(WordGuard("ORG", *found)).anonymize_sync(text)
    assert result.anonymized == expected
    assert result.mapping == {"<MIEJSCE_1>": "Rzeszowie"}
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    with_town = anonymizer(WordGuard("ORG", *found), mode="readable_with_town")
    assert with_town.anonymize_sync(text).anonymized == text


def test_with_names_masked_a_court_in_quotation_marks_is_masked_as_one_without():
    """The mode masks the names as it did; the marks stay in the text, outside the tokens."""
    result = anonymizer(QUOTED_MODEL, mode="masked").anonymize_sync(QUOTED_LETTER)
    assert result.anonymized == "Pismo kieruję do sądu „<FIRMA_1>, <FIRMA_2>”."
    assert result.mapping == {"<FIRMA_1>": "Sąd Rejonowy", "<FIRMA_2>": "I Wydział Cywilny"}
    bare = anonymizer(MODEL, mode="masked").anonymize_sync(LETTER)
    quoted = anonymizer(
        WordGuard("ORG", "„Sąd Rejonowy w Rzeszowie", "I Wydział Cywilny”"), mode="masked"
    ).anonymize_sync(f"„{LETTER[:-1]}”.")
    assert quoted.anonymized == f"„{bare.anonymized[:-1]}”."
    assert quoted.mapping == bare.mapping


@pytest.mark.parametrize("mode", ["readable", "readable_with_town", "masked"])
def test_a_company_in_quotation_marks_stays_masked_without_them(mode):
    text = "Umowę podpisała „Kowalski i Wspólnicy sp. z o.o.” z siedzibą w Rzeszowie."
    model = WordGuard("ORG", "„Kowalski i Wspólnicy sp. z o.o.”")
    result = anonymizer(model, mode=mode).anonymize_sync(text)
    assert result.anonymized == "Umowę podpisała „<FIRMA_1>” z siedzibą w <MIEJSCE_1>."
    assert result.mapping == {
        "<FIRMA_1>": "Kowalski i Wspólnicy sp. z o.o.",
        "<MIEJSCE_1>": "Rzeszowie",
    }


def test_a_company_named_like_an_office_stays_masked_in_quotation_marks():
    """Without its marks the name still runs past the office's, so it is no office's name."""
    text = "Fakturę wystawiła „Urząd Skarbowy Consulting”."
    model = WordGuard("ORG", "„Urząd Skarbowy Consulting”")
    result = anonymizer(model, mode="readable_with_town").anonymize_sync(text)
    assert result.anonymized == "Fakturę wystawiła „<FIRMA_1>”."
    assert result.mapping == {"<FIRMA_1>": "Urząd Skarbowy Consulting"}


@pytest.mark.parametrize("mode", ["readable", "readable_with_town"])
def test_people_and_identifiers_next_to_a_court_stay_masked(mode):
    text = (
        "Sędzia Jan Nowak z Sądu Rejonowego w Rzeszowie, sygn. akt I C 1234/25, "
        "komornik Anna Kowalska przy Sądzie Rejonowym w Kielcach, sygn. akt Km 55/24, "
        "dłużnik PESEL 50810112354."
    )
    model = WordGuard("ORG", "Sądu Rejonowego w Rzeszowie", "Sądzie Rejonowym w Kielcach")
    result = anonymizer(model, mode=mode).anonymize_sync(text)
    town = "Rzeszowie" if mode == "readable_with_town" else "<MIEJSCE_1>"
    other = "Kielcach" if mode == "readable_with_town" else "<MIEJSCE_2>"
    assert result.anonymized == (
        f"Sędzia <OSOBA_1> z Sądu Rejonowego w {town}, sygn. akt <SYGNATURA_1>, "
        f"komornik <OSOBA_2> przy Sądzie Rejonowym w {other}, sygn. akt <SYGNATURA_2>, "
        "dłużnik PESEL <PESEL_1>."
    )


@pytest.mark.parametrize(
    "text",
    [
        "Fakturę wystawiła Urząd Skarbowy Consulting Sp. z o.o.",
        "Fakturę wystawiła Sądex Sp. z o.o.",
        "Fakturę wystawiła Prokuratura Sp. z o.o.",
    ],
)
def test_a_company_named_like_an_office_stays_masked_whole(text):
    model = WordGuard("ORG", "Urząd Skarbowy", "Prokuratura")
    result = anonymizer(model, mode="readable_with_town").anonymize_sync(text)
    assert result.anonymized == "Fakturę wystawiła <FIRMA_1>"


@pytest.mark.parametrize("mode", ["readable", "readable_with_town"])
def test_a_case_reference_a_ksef_number_and_coordinates_next_to_an_office_stay_masked(mode):
    """An identifier is never released, even where the model's span runs into it."""
    text = (
        "Decyzja Urzędu Skarbowego w Opolu, znak sprawy GK.6730.123.2024.AB, faktura KSeF "
        "5260000005-20250626-0A1B2C3D4E5F-F9, działka GPS 50.0413, 21.9990. "
        "Pismo do Urzędu Miasta GK.6730.123.2024.AB."
    )
    model = WordGuard("ORG", "Urzędu Skarbowego w Opolu", "Urzędu Miasta GK")
    town = "Opolu" if mode == "readable_with_town" else "<MIEJSCE_1>"
    assert anonymizer(model, mode=mode).anonymize_sync(text).anonymized == (
        f"Decyzja Urzędu Skarbowego w {town}, znak sprawy <ZNAK_SPRAWY_1>, faktura KSeF "
        "<KSEF_1>, działka GPS <GPS_1>. Pismo do <FIRMA_1> <ZNAK_SPRAWY_1>."
    )


def test_a_town_masked_elsewhere_is_masked_in_a_court_too():
    """Where a party lives is a value: the court's name may not give it away."""
    text = "Jan Kowalski, zam. w Rzeszowie, pozywa do Sądu Rejonowego w Rzeszowie."
    model = WordGuard("LOCATION", "Rzeszowie")
    result = anonymizer(model, mode="readable_with_town").anonymize_sync(text)
    assert result.anonymized == (
        "<OSOBA_1>, zam. w <MIEJSCE_1>, pozywa do Sądu Rejonowego w <MIEJSCE_1>."
    )


APPEAL = (
    "Pan Teodor Jasiński, ul. Brzozowa 7/2, 84-230 Rumia, odwołuje się od decyzji Urzędu "
    "Miasta Rumi z 12 lutego 2026 r."
)
OFFICE = WordGuard("ORG", "Urzędu Miasta Rumi")


@pytest.mark.parametrize(
    ("mode", "model"),
    [
        ("readable", [OFFICE]),
        ("readable", []),
        ("readable_with_town", [OFFICE]),
        ("readable_with_town", []),  # no guard finds the town, the rules alone
    ],
)
def test_a_town_masked_where_somebody_lives_is_masked_in_an_office_in_another_case(mode, model):
    """The address writes "Rumia", the office's name "Rumi": the name may not give the town away."""
    result = anonymizer(*model, mode=mode).anonymize_sync(APPEAL)
    assert result.anonymized == (
        "Pan <OSOBA_1>, <ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>, odwołuje się od decyzji Urzędu "
        "Miasta <MIEJSCE_2> z 12 lutego 2026 r."
    )
    assert result.mapping["<MIEJSCE_2>"] == "Rumi"  # a token of its own restores the genitive
    assert Anonymizer.restore(result.anonymized, result.mapping) == APPEAL


def test_with_names_masked_the_office_is_masked_whole_as_before():
    result = anonymizer(OFFICE, mode="masked").anonymize_sync(APPEAL)
    assert result.anonymized.endswith("odwołuje się od decyzji <FIRMA_1> z 12 lutego 2026 r.")


@pytest.mark.parametrize(
    ("address", "court", "masked"),
    [
        ("84-200 Wejherowo", "Sądu Rejonowego w Wejherowie", "Sądu Rejonowego w <MIEJSCE_2>"),
        ("15-950 Białystok", "Sądu Okręgowego w Białymstoku", "Sądu Okręgowego w <MIEJSCE_2>"),
        ("33-300 Nowy Sącz", "Sądu Okręgowego w Nowym Sączu", "Sądu Okręgowego w <MIEJSCE_2>"),
        (
            "90-001 Łódź",
            "Sądu Rejonowego dla Łodzi-Śródmieścia w Łodzi",
            "Sądu Rejonowego dla <MIEJSCE_2> w <MIEJSCE_3>",
        ),
        (
            "83-300 Kartuzy",
            "Komornika Sądowego przy Sądzie Rejonowym w Kartuzach",
            "Komornika Sądowego przy Sądzie Rejonowym w <MIEJSCE_2>",
        ),
    ],
)
def test_a_court_names_the_town_of_an_address_in_the_locative(address, court, masked):
    text = f"Jan Kowalski, ul. Lipowa 4, {address}, wnosi pozew do {court}."
    result = anonymizer(mode="readable_with_town").anonymize_sync(text)
    assert result.anonymized == (
        f"<OSOBA_1>, <ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>, wnosi pozew do {masked}."
    )


@pytest.mark.parametrize(
    ("address", "court"),
    [
        ("84-230 Rumia", "Sądu Rejonowego w Wejherowie"),  # another town
        ("76-200 Słupsk", "Sądu Rejonowego w Słupcy"),  # alike in spelling, another stem
        ("20-001 Lublin", "Sądu Rejonowego w Lublińcu"),
        ("56-120 Brzeg Dolny", "Sądu Rejonowego w Brzegu"),  # a town of more words
    ],
)
def test_the_town_of_another_place_stays_readable(address, court):
    text = f"Jan Kowalski, ul. Lipowa 4, {address}, wnosi pozew do {court}."
    result = anonymizer(mode="readable_with_town").anonymize_sync(text)
    assert result.anonymized == (
        f"<OSOBA_1>, <ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>, wnosi pozew do {court}."
    )


def test_a_town_masked_earlier_in_the_conversation_is_masked_in_another_case():
    text = "Decyzja Urzędu Miasta Rumi jest ostateczna."
    result = anonymizer(mode="readable_with_town").anonymize_sync(text, {"<MIEJSCE_1>": "Rumia"})
    assert result.anonymized == "Decyzja Urzędu Miasta <MIEJSCE_2> jest ostateczna."
    assert Anonymizer.restore(result.anonymized, result.mapping) == text


def test_a_town_named_before_the_address_is_masked_once_the_address_is_read():
    turn = anonymizer(mode="readable_with_town").turn()
    masked = turn.mask_messages(
        [
            {"role": "user", "content": "Klient dostał decyzję Urzędu Miasta Rumi."},
            {"role": "user", "content": "Adres klienta: ul. Brzozowa 7/2, 84-230 Rumia."},
        ]
    )
    assert [message["content"] for message in masked] == [
        "Klient dostał decyzję Urzędu Miasta <MIEJSCE_2>.",
        "Adres klienta: <ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>.",
    ]


def test_the_towns_read_for_a_call_are_forgotten_with_its_values():
    """Where somebody lives is a value: `forget`, which the gateway calls after each call, drops
    the words of towns read for it too."""
    from polanon import _matching, _places

    _matching.forget()
    anonymizer(mode="readable_with_town").anonymize_sync(APPEAL)
    assert _places._readings.cache_info().currsize > 0
    _matching.forget()
    assert _places._readings.cache_info().currsize == 0


def test_towns_of_places_reads_no_name_when_names_are_masked_and_skips_what_is_taken():
    text = "Urząd Miasta Rumi i Sąd Rejonowy w Rumi"
    first = text.index("Rumi")
    second = text.rindex("Rumi")
    found = towns_of_places(text, detection_view(text), "readable_with_town", ["Rumia"], [])
    assert found == [(first, first + 4), (second, second + 4)]
    taken = [(second, second + 4)]
    assert towns_of_places(text, None, "readable", ["Rumia"], taken) == [(first, first + 4)]
    assert towns_of_places(text, None, "masked", ["Rumia"], []) == []
    assert towns_of_places(text, None, "readable", [], []) == []


def test_a_court_masked_earlier_in_the_conversation_stays_masked():
    mapping = {"<FIRMA_1>": "Sąd Rejonowy w Rzeszowie"}
    result = anonymizer(MODEL).anonymize_sync(LETTER, mapping)
    assert result.anonymized == "<FIRMA_1>, I Wydział Cywilny."


def test_a_court_on_the_denylist_stays_masked():
    guards = [DenylistGuard(["Sąd Rejonowy w Rzeszowie"]), MODEL]
    result = Anonymizer(guards, institutions="readable_with_town").anonymize_sync(LETTER)
    assert result.anonymized == "<FIRMA_1>, I Wydział Cywilny."


async def test_the_judge_cannot_mask_a_name_left_readable():
    judge = MockJudge({"I Wydział Cywilny": "ORG", "jedyny sędzia wydziału": "OTHER"})
    text = "I Wydział Cywilny, jedyny sędzia wydziału."
    result = await anonymizer(mode="readable", judge=judge).anonymize(text)
    assert result.anonymized == "I Wydział Cywilny, <INNE_1>."
    assert result.judge_hits == 1


async def test_the_judge_cannot_mask_a_name_it_quotes_with_its_marks():
    judge = MockJudge({"„I Wydział Cywilny”": "ORG", "„Sąd Rejonowy": "ORG"})
    result = await anonymizer(mode="readable", judge=judge).anonymize(QUOTED_LETTER)
    assert result.anonymized == QUOTED_LETTER
    assert result.judge_hits == 0


async def test_the_judge_still_masks_a_name_when_asked_to():
    judge = MockJudge({"I Wydział Cywilny": "ORG"})
    result = await anonymizer(mode="masked", judge=judge).anonymize("I Wydział Cywilny.")
    assert result.anonymized == "<FIRMA_1>."


async def test_the_judge_keeps_a_court_s_town_masked_by_default():
    judge = MockJudge({"Sąd Rejonowy w Rzeszowie": "ORG"})
    result = await anonymizer(mode="readable", judge=judge).anonymize(COURT + ".")
    assert result.anonymized == "Sąd Rejonowy w <MIEJSCE_1>."


def test_the_sweep_does_not_report_a_court_the_answer_names():
    answer = "Pozew należy złożyć w Sądzie Rejonowym w Krakowie, I Wydział Cywilny."
    model = WordGuard("ORG", "Sądzie Rejonowym w Krakowie", "I Wydział Cywilny")
    assert anonymizer(model, mode="readable_with_town").sweep(answer, {}).is_clean
    report = anonymizer(model, mode="readable").sweep(answer, {})
    assert [answer[s.start : s.end] for s in report.new_spans] == ["Krakowie"]
    assert len(anonymizer(model, mode="masked").sweep(answer, {}).new_spans) == 2


def test_the_sweep_does_not_report_a_court_the_answer_names_in_quotation_marks():
    answer = "Pozew należy złożyć w „Sądzie Rejonowym w Krakowie, I Wydział Cywilny”."
    model = WordGuard("ORG", "„Sądzie Rejonowym w Krakowie", "I Wydział Cywilny”")
    assert anonymizer(model, mode="readable_with_town").sweep(answer, {}).is_clean
    report = anonymizer(model, mode="readable").sweep(answer, {})
    assert [answer[s.start : s.end] for s in report.new_spans] == ["Krakowie"]
    masked = anonymizer(model, mode="masked").sweep(answer, {})
    assert [answer[s.start : s.end] for s in masked.new_spans] == [
        "Sądzie Rejonowym w Krakowie",
        "I Wydział Cywilny",
    ]


def test_a_turn_and_an_index_keep_the_mode():
    """Both build an anonymizer of their own, with one more guard; the mode goes with it."""
    masking = anonymizer(MODEL, mode="masked")
    turn = masking.turn(known=["Klub Orlik"])
    assert turn.mask(LETTER) == "<FIRMA_1>, <FIRMA_2>."
    hits = {LETTER: [Span(0, 3, "ORG", 1.0, "mapping_store")]}
    assert _with_hits(masking, hits).institutions == "masked"
    assert _with_hits(anonymizer(MODEL), hits).institutions == "readable"


# ---------- with the Polish model ----------


def _model_available() -> bool:
    try:
        import spacy

        spacy.load("pl_core_news_md")
    except (ImportError, OSError):
        return False
    return True


needs_model = pytest.mark.skipif(not _model_available(), reason="pl_core_news_md is not installed")


@pytest.fixture(scope="module")
def polish():
    return default_guards()


@pytest.mark.slow
@needs_model
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Sąd Rejonowy w Rzeszowie, I Wydział Cywilny.",
            "Sąd Rejonowy w <MIEJSCE_1>, I Wydział Cywilny.",
        ),
        (
            "Sprawę prowadzi II Wydział Karny Sądu Rejonowego w Płocku.",
            "Sprawę prowadzi II Wydział Karny Sądu Rejonowego w <MIEJSCE_1>.",
        ),
        (
            "Naczelny Sąd Administracyjny uchylił wyrok Wojewódzkiego Sądu Administracyjnego w "
            "Gliwicach.",
            "Naczelny Sąd Administracyjny uchylił wyrok Wojewódzkiego Sądu Administracyjnego w "
            "<MIEJSCE_1>.",
        ),
        ("Trybunał Konstytucyjny orzekł.", "Trybunał Konstytucyjny orzekł."),
        (
            "Zawiadomienie złożono w Prokuraturze Okręgowej w Gdańsku.",
            "Zawiadomienie złożono w Prokuraturze Okręgowej w <MIEJSCE_1>.",
        ),
        ("Pismo do Urzędu Miasta Torunia.", "Pismo do Urzędu Miasta <MIEJSCE_1>."),
        (
            "Komornik Sądowy przy Sądzie Rejonowym w Kielcach prowadzi egzekucję.",
            "Komornik Sądowy przy Sądzie Rejonowym w <MIEJSCE_1> prowadzi egzekucję.",
        ),
        (
            "Sędzia Jan Nowak z Sądu Rejonowego w Rzeszowie, sygn. akt I C 123/24.",
            "Sędzia <OSOBA_1> z Sądu Rejonowego w <MIEJSCE_1>, sygn. akt <SYGNATURA_1>.",
        ),
        (
            "komornik Anna Kowalska przy Sądzie Rejonowym w Kielcach, sygn. Km 456/23",
            "komornik <OSOBA_1> przy Sądzie Rejonowym w <MIEJSCE_1>, sygn. <SYGNATURA_1>",
        ),
        (
            "Komornik Sądowy przy Sądzie Rejonowym w Kielcach prowadzi egzekucję w sprawie Km "
            "1532/23, a dłużnik pisze o sprawie km 1532/23.",
            "Komornik Sądowy przy Sądzie Rejonowym w <MIEJSCE_1> prowadzi egzekucję w sprawie "
            "<SYGNATURA_1>, a dłużnik pisze o sprawie <SYGNATURA_1>.",
        ),
        (
            "Urząd Skarbowy Consulting Sp. z o.o. wystawił fakturę.",
            "<FIRMA_1> wystawił fakturę.",
        ),
        (
            "Decyzja Urzędu Skarbowego w Opolu, znak sprawy GK.6730.123.2024.AB, faktura KSeF "
            "5260000005-20250626-0A1B2C3D4E5F-F9.",
            "Decyzja Urzędu Skarbowego w <MIEJSCE_1>, znak sprawy <ZNAK_SPRAWY_1>, faktura KSeF "
            "<KSEF_1>.",
        ),
        # In quotation marks, which the model reads as letters of the name next to them.
        (QUOTED_LETTER, QUOTED_LETTER),
        (
            "Sąd za to zostaje sądem. „Sąd Rejonowy, I Wydział Cywilny” idzie do modelu czytelnie",
            "Sąd za to zostaje sądem. „Sąd Rejonowy, I Wydział Cywilny” idzie do modelu czytelnie",
        ),
        (
            "Pozew wnoszę do „Sądu Rejonowego w Rzeszowie, I Wydział Cywilny”.",
            "Pozew wnoszę do „Sądu Rejonowego w <MIEJSCE_1>, I Wydział Cywilny”.",
        ),
        (
            "Pismo trafiło do »Prokuratury Rejonowej w Rzeszowie«.",
            "Pismo trafiło do »Prokuratury Rejonowej w <MIEJSCE_1>«.",
        ),
        (
            "Wniosek złożono w ‚Urzędzie Skarbowym w Rzeszowie’.",  # noqa: RUF001
            "Wniosek złożono w ‚Urzędzie Skarbowym w <MIEJSCE_1>’.",  # noqa: RUF001
        ),
        (
            "Wyrok wydał “Sąd Apelacyjny w Gdańsku”.",
            "Wyrok wydał “Sąd Apelacyjny w <MIEJSCE_1>”.",
        ),
        (
            "Umowę podpisała „Kowalski i Wspólnicy sp. z o.o.” z siedzibą w Rzeszowie.",
            "Umowę podpisała „<FIRMA_1>” z siedzibą w <MIEJSCE_1>.",
        ),
    ],
)
def test_the_polish_model_leaves_courts_and_offices_readable(polish, text, expected):
    assert Anonymizer(polish).anonymize_sync(text).anonymized == expected


@pytest.mark.slow
@needs_model
def test_the_polish_model_masks_a_court_in_quotation_marks_when_names_are_masked(polish):
    """As a court without the marks is masked, and the marks stay in the text."""
    result = Anonymizer(polish, institutions="masked").anonymize_sync(QUOTED_LETTER)
    assert result.anonymized == "Pismo kieruję do sądu „<FIRMA_1>, <FIRMA_2>”."
    assert result.mapping == {"<FIRMA_1>": "Sąd Rejonowy", "<FIRMA_2>": "I Wydział Cywilny"}
    bare = Anonymizer(polish, institutions="masked").anonymize_sync(
        "Pozew wnoszę do: Sąd Rejonowy, I Wydział Cywilny."
    )
    assert bare.anonymized == "Pozew wnoszę do: <FIRMA_1>, <FIRMA_2>."
    assert bare.mapping == result.mapping


@pytest.mark.slow
@needs_model
def test_the_polish_model_leaves_the_town_readable_when_asked(polish):
    text = "Pozew wnoszę do Sądu Okręgowego w Krakowie, wydział cywilny."
    assert Anonymizer(polish, institutions="readable_with_town").anonymize_sync(
        text
    ).anonymized == (text)


@pytest.mark.slow
@needs_model
def test_the_polish_model_keeps_the_town_of_an_address_masked_in_an_office(polish):
    """The model's "Rumi" in the office's name is left readable; the address masks it anyway."""
    result = Anonymizer(polish, institutions="readable_with_town").anonymize_sync(APPEAL)
    assert "Rumi" not in result.anonymized
    assert "odwołuje się od decyzji Urzędu Miasta <MIEJSCE_" in result.anonymized
