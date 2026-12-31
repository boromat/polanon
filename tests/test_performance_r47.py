"""What the performance round R47 won: first looks that lose nothing, and tables read once.

As in ``test_performance_r29.py``, work is counted and memory measured, never seconds: those are for
``benchmarks/progi_wydajnosci.py``.
"""

from __future__ import annotations

import random
import re
import sys
import tracemalloc
from pathlib import Path

import pytest

from polanon import Anonymizer, InMemoryMappingStore, Pseudonyms, default_guards
from polanon.guards import (
    _first_look,
    _labelled_numbers,
    _tables,
    company_pl,
    international,
    recognizers_pl,
    secrets,
)
from polanon.policy import ENTITY_TYPES

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmarks"))

import wydajnosc_audytu as wydajnosc  # noqa: E402

PESEL = "50810112354"  # a date in the 19th century: nobody's
ALL = set(ENTITY_TYPES)

# ---------- A124: a first look never stops a text its rule finds something in ----------

#: What a proof knows nothing of, and the edge of a word.
_ANYTHING, _EDGE = "\0", "\1"
_KEPT = 24


class _Proof:
    """Whether every match of a pattern holds one of the words, read from the parsed pattern.

    It walks the pattern with the ends of all texts that may have matched so far. An end that holds
    a word is done with; if none is left at the end of the pattern, every match holds one.
    """

    def __init__(self, words):
        self.words = words

    def holds(self, text, *, whole=False):
        for word in self.words:
            if isinstance(word, str):
                if word in text:
                    return True
            elif any(whole or m.end() < len(text) for m in word.finditer(text)):
                return True  # with what follows it known, as "dob(?!\w)" asks
        return False

    def add(self, ends, pieces):
        texts = {(end + piece)[-_KEPT:] for end in ends for piece in pieces}
        left = {text for text in texts if not self.holds(text)}
        return left if len(left) < 4000 else {_ANYTHING}

    def walk(self, tree, ends):
        for op, arg in tree:
            ends = self.step(str(op), arg, ends)
        return ends

    def step(self, op, arg, ends):
        if op == "LITERAL":
            return self.add(ends, {_first_look.lowered(chr(arg))})
        if op == "IN":
            return self.add(ends, _characters(arg))
        if op in ("ANY", "NOT_LITERAL", "GROUPREF", "GROUPREF_EXISTS"):
            return self.add(ends, {_ANYTHING})
        if op == "SUBPATTERN":
            return self.walk(arg[3], ends)
        if op == "ATOMIC_GROUP":
            return self.walk(arg, ends)
        if op == "BRANCH":
            return set().union(*(self.walk(branch, ends) for branch in arg[1]))
        if op in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            least, most, inside = arg
            for _ in range(min(int(least), _KEPT)):
                ends = self.walk(inside, ends)
            seen = set(ends)
            for _ in range(min(int(most) - int(least), 3)):
                ends = self.walk(inside, ends)
                seen |= ends
            if int(most) - int(least) <= 3 or _is_a_known_character(inside):
                return seen  # no word has a run of spaces in it, so a longer one adds nothing
            return self.add(seen, {"", _ANYTHING})
        if op == "ASSERT_NOT" and arg[0] == 1 and "CATEGORY_WORD" in str(arg[1]):
            return self.add(ends, {"", _EDGE}) if len(arg[1]) != 1 else self.add(ends, {_EDGE})
        assert op in ("AT", "ASSERT", "ASSERT_NOT"), op
        return ends


def _is_a_known_character(tree):
    return len(tree) == 1 and str(tree[0][0]) == "IN" and _ANYTHING not in _characters(tree[0][1])


def _characters(options):
    """What one character of a class may be: each of a few letters, or anything."""
    found = set()
    for op, arg in options:
        if str(op) == "LITERAL":
            # A tab does for a space: no word has either in a run or tells them apart.
            found.add(_first_look.lowered(chr(arg)).replace("\t", " "))
        elif str(op) == "CATEGORY" and str(arg) == "CATEGORY_SPACE":
            found.add(" ")
        else:
            return {_ANYTHING}
    return found


def _proved(pattern, words):
    left = _Proof(words).walk(re._parser.parse(pattern.pattern, pattern.flags), {""})
    return all(_Proof(words).holds(text, whole=True) for text in left)


LOOKS = {
    **recognizers_pl._LOOKED_FOR_FIRST,
    **secrets._LOOKED_FOR_FIRST,
    **international._NEEDED,
}
WORDS = [
    *((pattern, needed) for pattern, needed in LOOKS.items() if isinstance(needed, tuple)),
    *(
        (pattern, recognizers_pl._LOOSE_LABELS[kind])
        for kind, pattern, _ in recognizers_pl._LOOSELY_GROUPED
    ),
    (recognizers_pl._BIRTH_COLUMN, (*recognizers_pl._ANY_BIRTH, "dob")),
]
SHAPES = [
    *(
        (pattern, needed)
        for pattern, needed in LOOKS.items()
        # The fields of an extract are read in an extract alone: a condition, not a first look.
        if isinstance(needed, re.Pattern)
        and needed is not recognizers_pl._FIELD_OF_AN_EXTRACT
        # Opens with its look itself, which no example is made for: see test_performance_r64.py.
        and f"(?={needed.pattern})" not in pattern.pattern
    ),
    (company_pl._SUFFIX_RE, company_pl._SUFFIX_FORM),
]


def test_a124_the_proof_tells_a_word_that_is_missing():
    pattern = re.compile(r"(?i)(?:has[łl]o|pin)\s*:\s*(\w+)")
    assert _proved(pattern, ("hasł", "hasl", "pin"))
    assert not _proved(pattern, ("hasł", "pin"))
    assert not _proved(re.compile(r"(?:pin)?\d+"), ("pin",))
    assert not _proved(re.compile(r"dob"), (re.compile(r"dob(?!\w)x"),))


@pytest.mark.parametrize(("pattern", "words"), WORDS, ids=lambda value: str(value)[:40])
def test_a124_every_match_of_a_rule_holds_one_of_its_words(pattern, words):
    assert _proved(pattern, words)


@pytest.mark.parametrize(("pattern", "shape"), SHAPES, ids=lambda value: str(value)[:40])
def test_a124_every_match_of_a_rule_holds_its_shape(pattern, shape):
    flags = re.ASCII if pattern.flags & re.ASCII else re.UNICODE
    tree = re._parser.parse(pattern.pattern, pattern.flags & ~re.UNICODE | flags)
    los = random.Random(124)  # noqa: S311
    matched = 0
    for _ in range(4000):
        before = los.choice(["Radom, ", "Radom ", "Radom,", "\n"])
        text = f"{before}{wydajnosc._przyklad(tree, los, [])}{los.choice([' ', chr(10), ' Radom'])}"
        if pattern.search(text) is not None:
            matched += 1
            assert shape.search(text) is not None, text
        if matched == 150:
            break
    assert matched >= 5, "the examples have to match for this to say anything"


def test_a124_letters_only_ignorecase_takes_for_s_and_i_are_looked_for_too():
    guard = secrets.SecretsGuard()
    for text in ("Hasło: Zima2026!", "Ha\u017fło: Zima2026!", "HASŁO: Zima2026!"):
        assert [text[s.start : s.end] for s in guard.detect(text, ALL)] == ["Zima2026!"], text


def test_a124_most_rules_are_not_tried_on_a_text_without_data():
    text = wydajnosc.korpusy()["proza bez danych"]
    lowercase = _first_look.lowered(text)
    rules = [
        *(rule[1] for rule in recognizers_pl.PATTERNS if rule[0] != "DATE"),
        *secrets._WHOLE_MATCH,
        *(rule[0] for rule in secrets._VALUE_RULES),
        *(rule[1] for rule in international.RULES),
    ]
    tried = [p for p in rules if _first_look.may_hold(LOOKS.get(p), text, lowercase)]
    assert len(rules) == 128
    assert len(tried) <= 36  # 123 before R47, 64 before R64


# ---------- A220: one reading of the tables ----------


def test_a220_the_guards_read_the_rows_of_a_table_once(monkeypatch):
    read = []
    separator = _tables._separator
    monkeypatch.setattr(
        _tables, "_separator", lambda line, current: read.append(line) or separator(line, current)
    )
    rows = [f"Jan;Wichr{chr(97 + i)}ski;hasło{i};Radom" for i in range(20)]
    text = "imie;nazwisko;haslo;miasto\n" + "\n".join(rows)
    masker = Anonymizer(default_guards(with_ner=False))
    polanon_detects(masker, text)
    assert len(read) == 21  # 84 when each guard read them for itself


def polanon_detects(masker, text):
    from polanon._detection import detect

    return detect(text, None, ALL, list(masker.guards))


def test_a220_nothing_of_a_text_is_kept_after_it_is_read():
    text = "imie;nazwisko\nSzczepan;Żółw"
    first = _tables.tables(text)
    assert _tables.tables(text) is not first  # by itself a reader remembers nothing
    with _first_look.shared_reading(text):
        assert _tables.tables(text) is _tables.tables(text)
        assert _tables.tables(text + "\n") is not _tables.tables(text + "\n")
        with _first_look.shared_reading("inny"):
            assert _tables.tables(text) is not _tables.tables(text)
    assert _first_look._shared.get() is None
    with pytest.raises(ValueError, match="x"), _first_look.shared_reading(text):
        raise ValueError("x")
    assert _first_look._shared.get() is None


# ---------- A221: the words a BPE tokenizer keeps ----------


def test_a221_the_tokenizer_of_fastpdn_is_told_to_keep_no_words(tmp_path, monkeypatch):
    tokenizers = pytest.importorskip("tokenizers")
    onnxruntime = pytest.importorskip("onnxruntime")
    from polanon.guards import _fastpdn

    model = tokenizers.models.BPE({"<unk>": 0, "<pad>": 1, "a": 2}, [], unk_token="<unk>")
    tokenizers.Tokenizer(model).save(str(tmp_path / _fastpdn.TOKENIZER_FILE))
    (tmp_path / _fastpdn.MODEL_FILE).write_bytes(b"")
    (tmp_path / _fastpdn.CONFIG_FILE).write_text(
        '{"labels": ["O"], "unknown_id": 0, "max_length": 512, "stride": 128, "pad_id": 1,'
        ' "pad_token": "<pad>"}'
    )
    monkeypatch.setattr(onnxruntime, "InferenceSession", lambda *args, **kwargs: None)
    sizes = []

    class Spy:
        def __init__(self, tokenizer):
            self._it = tokenizer
            self.model = type("Model", (), {"_resize_cache": staticmethod(sizes.append)})()

        def __getattr__(self, name):
            return getattr(self._it, name)

    load = tokenizers.Tokenizer.from_file

    class Loader:
        from_file = staticmethod(lambda path: Spy(load(path)))

    monkeypatch.setattr(tokenizers, "Tokenizer", Loader)
    _fastpdn.FastPDN(tmp_path)
    assert sizes == [0]
    # And the real one has it, from the release the module names on to the last before 1.0. From
    # 1.0 on a tokenizer is compiled before it reads, and the library has no such switch.
    if (0, 21) <= tuple(map(int, tokenizers.__version__.split(".")[:2])) < (1, 0):
        assert hasattr(model, "_resize_cache")


# ---------- A218: a labelled phone cut in passages that come out of order ----------


def _masked(chunks):
    masker = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(bytes(range(32))))
    return masker.index_chunks(chunks, InMemoryMappingStore()).texts


@pytest.mark.filterwarnings("ignore:the key of the pseudonyms")
@pytest.mark.parametrize("label", ["tel. ", "telefon: ", "nr telefonu ", "Tel. kom. "])
def test_a218_no_piece_of_a_labelled_phone_is_left(label):
    before = "Klient dzwonił wczoraj po południu w sprawie zaległej faktury i prosi o kontakt pod "
    after = " jeszcze dziś, bo jutro wyjeżdża na dwa tygodnie i nie będzie odbierał poczty."
    text = f"{before}{label}500 000 123{after}"
    for length in range(45, 75, 3):
        chunks = [text[at : at + length] for at in range(0, len(text), length)]
        for order in (chunks, chunks[::-1]):
            left = re.sub(r"<[^>]*>", " ", " ".join(_masked(order)))
            assert re.findall(r"\d{2,}", left) == [], (length, order)


@pytest.mark.filterwarnings("ignore:the key of the pseudonyms")
def test_a218_amounts_without_a_label_are_not_put_together():
    chunks = ["Zapłacono kwotę 1234", "56789 zł za transport", "Inny ustęp bez liczb"]
    assert _masked([f"{chunk:<20}"[:20] for chunk in chunks][::-1])[-1] == chunks[0]


# ---------- A125: the memory of a text, which regresses as quietly as its time ----------


@pytest.mark.parametrize(("name", "limit"), [("umowa", 2.1), ("500 PESEL", 2.4), ("email", 0.35)])
def test_a125_masking_takes_no_more_memory_than_it_did(name, limit):
    masker = Anonymizer(default_guards(with_ner=False))
    text = wydajnosc.korpusy()[name]
    masker.anonymize_sync("Rozgrzewka: Jan Kowalski, PESEL 50810112354.")
    tracemalloc.start()
    try:
        masker.anonymize_sync(text)
        peak = tracemalloc.get_traced_memory()[1] / 2**20
    finally:
        tracemalloc.stop()
    assert peak < limit  # measured in R47, and 15% more


def test_labelled_numbers_still_read_what_the_first_looks_leave():
    text = "Umowa najmu nr 2024/11/0042"
    assert list(_labelled_numbers.labelled_numbers(text, ALL))
