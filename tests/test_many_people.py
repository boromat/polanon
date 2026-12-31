"""A30: a text with thousands of people is masked in time that grows with it, not with its square.

What each word of a text costs is counted in calls, since a time would make the tests flaky.
"""

import random

import pytest

from polanon import Anonymizer, _known_parts, default_guards, pipeline
from polanon._known_parts import _gives_logins, _made_of, logins_of, surnames_of
from polanon.guards.names_pl import fold

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def _people(count):
    return [f"Jan Wich{chr(97 + n % 26)}o{chr(97 + n // 26)}owski" for n in range(count)]


@pytest.mark.parametrize("named", ["before the surnames", "after them", "in the mapping"])
def test_a30_a_surname_alone_does_not_try_every_person(monkeypatch, named):
    calls = []
    real = pipeline.surname_cases
    monkeypatch.setattr(pipeline, "surname_cases", lambda value: calls.append(1) or real(value))
    per_person = []
    for count in (20, 200):
        people = _people(count)
        surnames = [f"Zapłacił {person.split()[1]}." for person in people]
        mapping = {}
        if named == "in the mapping":
            mapping = {f"<OSOBA_{n}>": person for n, person in enumerate(people, 1)}
            lines = surnames
        else:
            lines = people + surnames if named == "before the surnames" else surnames + people
        calls.clear()
        result = ANONYMIZER.anonymize_sync("\n".join(lines), mapping)
        assert result.anonymized.count(":nazwisko>") == count
        assert Anonymizer.restore(result.anonymized, result.mapping) == "\n".join(lines)
        per_person.append(len(calls) / count)
    assert per_person[1] <= per_person[0] + 1, per_person


def test_a30_a_word_does_not_try_every_surname(monkeypatch):
    calls = []
    real = _known_parts._made_of
    monkeypatch.setattr(_known_parts, "_made_of", lambda *a: calls.append(1) or real(*a))
    people = {person.split()[1]: f"<OSOBA_{n}>" for n, person in enumerate(_people(500), 1)}
    text = " ".join(["umowa", "j.wichaoaowski", "wichboaowski85"] * 50)
    assert logins_of(text, surnames_of(people))[:2] == [
        ("j.wichaoaowski", "<OSOBA_1>"),
        ("wichboaowski85", "<OSOBA_2>"),
    ]
    assert len(calls) == 100


def test_a30_a_login_is_told_as_trying_every_surname_tells_it():
    """The surnames are looked up now; trying each one is what the lookup must match."""
    los = random.Random(30)  # noqa: S311
    surnames = ["Nowak", "Kowalski", "Malinowski", "Wróblewska", "Owski", "Lis", "Awska"]
    before = ["", "", "j", "ab", "abc", "j.", "ab_", "-", "jan.", "anna_", "x-y.", "85"]
    after = ["", "", "85", ".j", "_ab", "-abc", "ie", "_j12", "."]
    found = 0
    for _ in range(4000):
        login = "".join(
            [los.choice(before), los.choice(surnames).lower(), los.choice(after)]
            + [los.choice(surnames).lower()] * (los.random() < 0.1)
        )
        words = [match[0] for match in _known_parts._LOGIN.finditer(login)]
        expected = [
            (word, surname)
            for word in words
            for surname in [
                name
                for name in surnames
                if _gives_logins(name) and _made_of(fold(word), fold(name.lower()))
            ][:1]
        ]
        assert logins_of(login, surnames_of({name: name for name in surnames})) == expected, login
        found += len(expected)
    assert found > 400


def test_a30_two_people_with_one_surname_share_it_with_nobody():
    text = "Jan Kowalski, Anna Nowak i Adam Nowak. Nowak zadzwonił, Kowalskiemu odpisano."
    masked = ANONYMIZER.anonymize_sync(text).anonymized
    assert masked.endswith("<OSOBA_4> zadzwonił, <OSOBA_1:nazwisko:celownik> odpisano.")
