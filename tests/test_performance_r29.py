"""What the performance round R29 won, kept by counts of work where time would make a test flaky."""

from __future__ import annotations

import random
import re
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from polanon import (
    Anonymizer,
    InMemoryMappingStore,
    Pseudonyms,
    _matching,
    default_guards,
    index,
    leaked_tokens,
    ner_available,
)
from polanon.guards import _fields, _first_look, _tables, international, ner
from polanon.guards.ner import NerGuard
from polanon.guards.secrets import key_words
from polanon.pipeline import tokens_of_whole_values_in

PESEL = "50810112354"  # a date in the 19th century: nobody's
needs_model = pytest.mark.skipif(not ner_available(), reason="the spaCy model is not installed")


# ---------- A123: the last check, once it finds something ----------


def test_a123_the_text_is_searched_once_however_many_values_are_known(monkeypatch):
    searches = []
    find = _matching._find
    monkeypatch.setattr(_matching, "_find", lambda *args: searches.append(1) or find(*args))
    people = {
        f"<OSOBA_{i}>": f"Jan Wichr{chr(97 + i % 26)}{chr(97 + i // 26)}ski" for i in range(200)
    }
    counts = []
    for known in (dict(list(people.items())[:10]), people):
        searches.clear()
        assert leaked_tokens(f"Umowa. {people['<OSOBA_3>']} czeka.", known) == ["<OSOBA_3>"]
        counts.append(len(searches))
    assert counts[0] == counts[1] <= 3


def test_a123_all_values_at_once_give_what_each_gives_alone():
    los = random.Random(123)  # noqa: S311
    values = ["Jan Kowalski", "Kowalski", "Lis", "Zima2026!", "<ADMIN_2024>", "601 234 567", "4321"]
    values += ["+48 601 234 567", "Budex Sp. z o.o.", "Budex", PESEL, "ZIMA2026!"]
    types = ["OSOBA", "OSOBA", "OSOBA", "SEKRET", "SEKRET", "TELEFON", "SEKRET"]
    types += ["TELEFON", "FIRMA", "FIRMA", "PESEL", "SEKRET"]
    held = {f"<{kind}_{i}>": v for i, (kind, v) in enumerate(zip(types, values, strict=True))}
    held["<TWOJE_IMIE>"] = "<TWOJE_IMIE>"
    found_any = 0
    for _ in range(400):
        pieces = los.choices([*values, *held, "<OSOBA_1:Kowalski>", "dnia 12.03.2024", "x"], k=6)
        text = los.choice(" ,\n").join(los.choice([p, p.lower(), f"{p}owi"]) for p in pieces)
        alone = {
            token
            for token, value in held.items()
            if tokens_of_whole_values_in(text, {"<TWOJE_IMIE>": "<TWOJE_IMIE>", token: value})
        }
        assert tokens_of_whole_values_in(text, held) == alone
        found_any += bool(alone)
    assert found_any > 300


# ---------- A159: reading tables ----------


def test_a159_the_words_of_a_key_are_what_unicode_makes_of_them():
    def by_the_book(key):
        plain = unicodedata.normalize("NFKD", key.replace("ł", "l").replace("Ł", "L"))
        plain = "".join(char for char in plain if not unicodedata.combining(char))
        spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", plain)
        return [word for word in re.split(r"[\W\d_]+", spaced.lower()) if word]

    los = random.Random(159)  # noqa: S311
    letters = "aAbZłŁąĄéßẞİ\u0131\u017fﬁцЦ0_- .9²Ⅷ'\u0327"
    for _ in range(20_000):
        key = "".join(los.choices(letters, k=los.randint(0, 9)))
        assert key_words(key) == by_the_book(key), key
    assert key_words("HASŁO dbPassword") == ["haslo", "db", "password"]


def test_a159_a_cell_written_in_many_rows_is_read_once(monkeypatch):
    read = Counter()
    names = _fields.names_a_field
    monkeypatch.setattr(_fields, "names_a_field", lambda cell: read.update([cell]) or names(cell))
    text = "miasto;dział;kwota\n" + "Radom;Sprzedaż;x\n" * 500
    assert sum(1 for _ in _fields.fields(text)) == 500
    assert max(read.values()) <= 2


def test_a159_cells_are_cut_alike_with_and_without_quotes_in_the_line():
    line = " Jan ;'Lis';; Radom\t; "
    plain = _tables._cells(line, 0, ";")
    # A quote in the last cell sends the whole line through the pattern.
    quoted = _tables._cells(line + '"', 0, ";")
    assert plain[:-1] == quoted[:-1]
    assert [line[start:end] for start, end in plain] == ["Jan", "Lis", "", "Radom", ""]
    assert len(_tables._cells('"a;b";c', 0, ";")) == 2


# ---------- A124: the rules of foreign companies ----------


def test_a124_the_company_rules_run_only_beside_a_legal_form(monkeypatch):
    rules = [rule for rule in international.RULES if rule[0] == "ORG"]
    assert set(international._NEEDED) >= {rule[1] for rule in rules}
    guard = international.InternationalGuard()
    for name in ("Acme Widgets Ltd", "ACME WIDGETS LTD.", "Muster GmbH & Co. KG", "Fjord ApS"):
        text = f"Invoice from\t{name}, paid."
        assert [text[s.start : s.end] for s in guard.detect(text, {"ORG"})], name
    text = "Strony Umowy podpisały Załącznik."
    lowercase = _first_look.lowered(text)
    needed = international._NEEDED.values()
    assert not any(_first_look.may_hold(look, text, lowercase) for look in needed)


# ---------- A122: memory of a long text ----------


def test_a122_the_model_reads_a_long_text_in_pieces_that_keep_memory_low():
    assert ner.CHUNK_CHARS <= 25_000  # 100,000 took 240 MB more and no less time


# ---------- A168: the words spaCy keeps ----------


class _Zoned:
    """A pipeline that finds nothing and tells when its memory zone opens and closes."""

    lang, meta = "pl", {"name": "other"}

    def __init__(self):
        self.log = []

    @contextmanager
    def memory_zone(self):
        self.log.append("opened")
        yield
        self.log.append("closed")

    def __call__(self, piece):
        self.log.append("read")
        return type("Document", (), {"ents": ()})()


def test_a168_the_zone_ends_with_the_last_block_in_it():
    guard = NerGuard(cache_texts=0)
    guard._nlp = nlp = _Zoned()
    with guard.words_forgotten_after():
        guard.detect("Tekst innego wątku.", {"PERSON"})  # as a thread that overlaps this one
        assert nlp.log == ["opened", "read"]
    assert nlp.log == ["opened", "read", "closed"]
    with pytest.raises(ValueError, match="x"), guard.words_forgotten_after():
        raise ValueError("x")
    assert nlp.log[-1] == "closed"
    assert guard._zone is None


def test_a168_a_zone_always_in_use_ends_all_the_same(monkeypatch):
    monkeypatch.setattr(ner, "_BLOCKS_IN_A_ZONE", 2)
    guard = NerGuard(cache_texts=0)
    guard._nlp = nlp = _Zoned()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda i: guard.detect(f"Tekst {i}.", {"PERSON"}), range(200)))
    assert nlp.log.count("read") == 200
    assert nlp.log.count("opened") == nlp.log.count("closed") >= 100


@needs_model
def test_a168_no_word_of_a_text_stays_in_the_vocabulary():
    masker = Anonymizer(default_guards())
    guard = next(g for g in masker.guards if isinstance(g, NerGuard))
    guard.cache_texts = 0
    masker.anonymize_sync("Rozgrzewka.")
    strings = guard._nlp.vocab.strings
    before = len(strings)
    texts = [f"Umowę podpisała Anna Zymuntowicz{i}ówna z Brzydkowa{i}." for i in range(40)]
    one_by_one = [masker.anonymize_sync(text).anonymized for text in texts]
    with ThreadPoolExecutor(4) as pool:
        together = [r.anonymized for r in pool.map(masker.anonymize_sync, texts)]
    assert together == one_by_one
    assert all("<OSOBA_1>" in text for text in one_by_one)
    assert "Zymuntowicz7ówna" not in strings
    assert "Brzydkowa7" not in strings
    assert len(strings) == before


# ---------- A154: passages in another order than they were cut ----------


def _left(chunks):
    masker = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(bytes(range(32))))
    masked = masker.index_chunks(chunks, InMemoryMappingStore())
    assert len(masked.texts) == len(chunks)
    return re.findall(r"\d{4,}", re.sub(r"<[^>]*>", " ", " ".join(masked.texts)))


@pytest.mark.filterwarnings("ignore:the key of the pseudonyms")
def test_a154_no_piece_of_a_number_is_left_whatever_order_the_passages_come_in():
    text = f"Notatka z biura. Klient podał numer PESEL {PESEL} i prosi o kontakt jeszcze dziś. " * 3
    for length in range(45, 75, 2):
        chunks = [text[at : at + length] for at in range(0, len(text), length)]
        shuffled = random.Random(length).sample(chunks, len(chunks))  # noqa: S311
        for order in (chunks, chunks[::-1], shuffled):
            assert _left(order) == [], (length, order)


def test_a154_passages_in_order_stay_in_it():
    masker = Anonymizer(default_guards(with_ner=False))
    los = random.Random(154)  # noqa: S311
    amounts = " ".join(str(los.randint(10**4, 10**8)) for _ in range(400))
    chunks = [amounts[at : at + 100] for at in range(0, len(amounts), 100)]
    assert index._order_cut_in(masker, chunks) is None
    prose = ["Pierwszy akapit umowy.", "Drugi, dłuższy akapit tej umowy.", "Trzeci 5081011"]
    assert index._order_cut_in(masker, prose) is None
