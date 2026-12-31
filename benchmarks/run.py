"""Measure the stage-1 guards against the annotated sample documents.

The point of a masking tool is not how many spans it finds but whether the sensitive substrings end
up covered, so that is what is measured here:

``masked``
    every character of the annotated entity ended up inside a mask.
``partial``
    part of it was masked and part was left in the clear. For a masking tool this is a failure, not
    a half-success, and it is counted separately because it is the failure mode worth staring at.
``missed``
    nothing of it was masked.
``type``
    of the entities that were masked, how many carried the expected entity type. A wrong label still
    protects the person, so it is reported apart from coverage.
``extra``
    masked spans that overlap no annotation. Some of these are genuinely wrong; others are
    conservative masking the annotation did not ask for. Reported as a count, not as an error.

The corpus is thirteen short synthetic documents (190 annotated occurrences), ten Polish and three
foreign invoices, which makes this a regression check with a readable output, not a research
benchmark. Nobody should quote these numbers as a general accuracy claim for any language.

``--set identifiers`` scores the documents of ``samples/identifiers`` instead: contract, customer
and document numbers, case numbers, company registers and foreign addresses. ``blind`` is the part
of them written before the rules and never used to adjust them, ``plain`` the text that reads like
them and holds nothing to mask, where every span is an extra one. ``documents``,
``documents_blind``, written by an author who did not see the rules, and ``documents_plain`` are the
same for papers of identity, addresses abroad and the paperwork of companies. ``numbers``,
``numbers_other``, by another author, and ``numbers_plain`` hold the numbers of patients,
professions, cards, meters and contracts, and what other countries number people and companies by.
``papers``, ``papers_blind``, by another author, and ``papers_plain`` hold claims, plates, licences,
student cards, land registers and streets without a number, beside versions and invoices.
``paperwork``, ``paperwork_blind``, by another author, and ``paperwork_plain`` hold what a firm that
hires and delivers abroad has: personal numbers and permits of other countries, papers of a car,
shortened foreign addresses, letterheads, stamps, footers and the parties of an invoice in a table.
``labels`` holds numbers after a label in a sentence and tables with rows longer or shorter than
their headings, and ``labels_plain`` what only reads like them.
``keys`` holds customers and contracts under the names of their fields, and ``keys_plain`` what a
program numbers. ``objects`` holds the ``id`` of a customer inside the customer's own object, and
``objects_plain`` the ids of orders, users, tasks and whatever else an object holds.
``bare`` holds the numbers of customers, policies, contracts and claims written without "nr", and
``bare_plain`` versions, amounts, dates and keys that read like them. ``forms`` holds numbers on a
line of a form, "klient: 77310-452", and ``forms_plain`` what else stands there; ``form_names``
holds people on such a line, "Osoba kontaktowa: ...", and ``form_names_plain`` roles and remarks.
``people`` holds names no list knows under a field that says they are somebody's, ``osoba`` or
``klient``, and ``people_plain`` the firms, programs, files and remarks such a field, or ``name``,
holds as well.
``letters``, ``letters_blind``, by another author, and ``letters_plain`` hold letters, chats and
reports: papers named inside a sentence, plates in lowercase, addresses as people say them, foreign
headings, references of letters and who signs. ``trade`` and ``trade_blind`` hold the numbers of
invoices, orders and delivery notes, scored with ``BUSINESS_DOCUMENT``, off by default, turned on.
They are kept apart so that the numbers published for the first thirteen documents, Presidio's too,
stay comparable.

Usage:
    python benchmarks/run.py              # guards that need no model
    python benchmarks/run.py --ner        # also load the Polish spaCy model
    python benchmarks/run.py --ner --markdown   # table ready to paste into the README
    python benchmarks/run.py --ner --paranoid   # the spaCy guard in mode="paranoid"
    python benchmarks/run.py --ner --institutions masked   # courts and offices masked too
    python benchmarks/run.py --set identifiers   # or blind, plain, documents, ...
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from polanon import (
    CompanyGuard,
    DenylistGuard,
    Guard,
    InternationalGuard,
    PersonNameGuard,
    RegexGuard,
    SecretsGuard,
    merge_spans,
)
from polanon._detection import detect
from polanon.institutions import INSTITUTION_MODES, Institutions, without_institutions
from polanon.policy import ENTITY_TYPES, Mode

SAMPLES = Path(__file__).parent / "samples"
GOLD = Path(__file__).parent / "gold"

#: The sets of documents: a folder of ``samples`` and which of its names belong to the set.
SETS: dict[str, tuple[str, Callable[[str], bool]]] = {
    "core": ("", lambda name: True),
    "identifiers": (
        "identifiers",
        lambda name: not name.startswith("blind_") and name not in _PLAIN,
    ),
    "blind": ("identifiers", lambda name: name.startswith("blind_") and name not in _PLAIN),
    "plain": ("identifiers", lambda name: name in _PLAIN),
    "documents": (
        "documents",
        lambda name: not name.startswith("slepy_") and name not in _PLAIN,
    ),
    "documents_blind": (
        "documents",
        lambda name: name.startswith("slepy_") and name not in _PLAIN,
    ),
    "documents_plain": ("documents", lambda name: name in _PLAIN),
    "numbers": ("numbers", lambda name: not name.startswith("obcy_") and name not in _PLAIN),
    "numbers_other": ("numbers", lambda name: name.startswith("obcy_") and name not in _PLAIN),
    "numbers_plain": ("numbers", lambda name: name in _PLAIN),
    "papers": ("papers", lambda name: not name.startswith("slepy_") and name not in _PLAIN),
    "papers_blind": ("papers", lambda name: name.startswith("slepy_") and name not in _PLAIN),
    "papers_plain": ("papers", lambda name: name in _PLAIN),
    "paperwork": (
        "paperwork",
        lambda name: not name.startswith("slepy_") and name not in _PLAIN,
    ),
    "paperwork_blind": (
        "paperwork",
        lambda name: name.startswith("slepy_") and name not in _PLAIN,
    ),
    "paperwork_plain": ("paperwork", lambda name: name in _PLAIN),
    "labels": ("labels", lambda name: name not in _PLAIN),
    "labels_plain": ("labels", lambda name: name in _PLAIN),
    "keys": ("keys", lambda name: name not in _PLAIN),
    "keys_plain": ("keys", lambda name: name in _PLAIN),
    "objects": ("objects", lambda name: name not in _PLAIN),
    "objects_plain": ("objects", lambda name: name in _PLAIN),
    "bare": ("bare", lambda name: name not in _PLAIN),
    "bare_plain": ("bare", lambda name: name in _PLAIN),
    "forms": ("forms", lambda name: name not in _PLAIN),
    "forms_plain": ("forms", lambda name: name in _PLAIN),
    "form_names": ("form_names", lambda name: name not in _PLAIN),
    "form_names_plain": ("form_names", lambda name: name in _PLAIN),
    "people": ("people", lambda name: name not in _PLAIN),
    "people_plain": ("people", lambda name: name in _PLAIN),
    "letters": ("letters", lambda name: not name.startswith("slepy_") and name not in _PLAIN),
    "letters_blind": ("letters", lambda name: name.startswith("slepy_") and name not in _PLAIN),
    "letters_plain": ("letters", lambda name: name in _PLAIN),
    "trade": ("trade", lambda name: not name.startswith("slepy_")),
    "trade_blind": ("trade", lambda name: name.startswith("slepy_")),
}
#: Types off by default that a set is about, and that are asked for there.
ALSO_ASKED_FOR = {
    "trade": {"BUSINESS_DOCUMENT"},
    "trade_blind": {"BUSINESS_DOCUMENT"},
}
#: Documents that hold nothing to mask.
_PLAIN = frozenset(
    {
        "zwykly_tekst.txt",
        "formularz_nic.txt",
        "nazwiska_nic.txt",
        "plain_text.txt",
        "blind_plain.txt",
        "zwykle.txt",
        "slepy_zwykly.txt",
        "niczyje.txt",
        "obcy_nic.txt",
        "klucze_techniczne.txt",
        "obiekty_techniczne.txt",
        "slepy_pisma_nic.txt",
        "pisma_niczyje.txt",
        "bez_nr_nic.txt",
        "osoby_nic.txt",
        "firmowe_niczyje.txt",
        "slepy_firmowe_nic.txt",
        "listy_niczyje.txt",
        "slepy_listy_nic.txt",
    }
)

#: How the configuration line names each value of ``--institutions``.
INSTITUTIONS_SAID = {
    "readable": "readable",
    "readable_with_town": "readable with their towns",
    "masked": "masked",
}

#: The entity types the library masks by default. DATE is deliberately outside it: a date rarely
#: identifies anyone on its own and masking it makes the answers worse, so the annotations do not
#: mark dates either and the guards are not asked to find them here. The numbers of invoices and
#: orders are off by default as well, and scored in the sets ``trade`` alone.
EVALUATED = set(ENTITY_TYPES) - {"DATE", "BUSINESS_DOCUMENT"}


@dataclass(frozen=True)
class GoldEntity:
    """One annotated occurrence, in the coordinates of its own document."""

    start: int
    end: int
    value: str
    entity_type: str


@dataclass
class Score:
    """Counts for one entity type, or for a whole run."""

    gold: int = 0
    masked: int = 0
    partial: int = 0
    missed: int = 0
    right_type: int = 0

    @property
    def coverage(self) -> float:
        """Share of annotated entities that were masked completely."""
        return self.masked / self.gold if self.gold else 0.0


def load_gold(name: str) -> tuple[str, list[GoldEntity]]:
    """Return a sample's text and its annotations, expanded to every occurrence.

    Raises:
        ValueError: when an annotated value is absent from the document or two annotations overlap.
    """
    text = (SAMPLES / name).read_text(encoding="utf-8")
    payload = json.loads((GOLD / f"{name.removesuffix('.txt')}.json").read_text(encoding="utf-8"))
    entities: list[GoldEntity] = []
    for entry in payload["entities"]:
        value, entity_type = entry["value"], entry["type"]
        if entity_type not in ENTITY_TYPES:
            raise ValueError(f"{name}: unknown entity type {entity_type!r}")
        found = _occurrences(text, value)
        if not found:
            raise ValueError(f"{name}: annotated value {value!r} is not in the document")
        entities.extend(GoldEntity(s, e, value, entity_type) for s, e in found)
    entities.sort(key=lambda entity: entity.start)
    for previous, following in pairwise(entities):
        if previous.end > following.start:
            raise ValueError(f"{name}: annotations overlap: {previous.value!r} {following.value!r}")
    return text, entities


def _occurrences(text: str, value: str) -> list[tuple[int, int]]:
    found: list[tuple[int, int]] = []
    start = text.find(value)
    while start != -1:
        found.append((start, start + len(value)))
        start = text.find(value, start + len(value))
    return found


def evaluate(
    text: str,
    gold: list[GoldEntity],
    guards: list[Guard],
    enabled: set[str],
    *,
    union: bool = False,
    institutions: Institutions = "readable",
) -> tuple[dict[str, Score], int]:
    """Score one document and return per-type scores plus the number of extra spans.

    Coverage is what polanon's pipeline masks: the detections merged as it merges them, once the
    names of courts and offices are made readable as `institutions` asks. With `union`, it is
    every character any detection covers, which is at least what another tool's own conflict
    resolution would mask, so a comparison never scores it below its best; pass "masked" for
    another tool, which has no such step. The guards run as the pipeline runs them, so one that
    reviews its spans once it knows what the others found, as the NER guard's ML filter does,
    does so here too.
    """
    detected = detect(text, None, enabled, guards)
    detected = without_institutions(detected, text, None, institutions, enabled)
    spans = merge_spans(detected, text)
    covering = detected if union else spans
    masked_chars = {index for span in covering for index in range(span.start, span.end)}
    type_at = {index: span.entity_type for span in spans for index in range(span.start, span.end)}

    scores: dict[str, Score] = {}
    for entity in gold:
        score = scores.setdefault(entity.entity_type, Score())
        score.gold += 1
        covered = sum(1 for index in range(entity.start, entity.end) if index in masked_chars)
        if covered == entity.end - entity.start:
            score.masked += 1
            if type_at.get(entity.start) == entity.entity_type:
                score.right_type += 1
        elif covered:
            score.partial += 1
        else:
            score.missed += 1

    gold_chars = {index for entity in gold for index in range(entity.start, entity.end)}
    extra = sum(
        1 for span in spans if not any(i in gold_chars for i in range(span.start, span.end))
    )
    return scores, extra


def run(
    guards: list[Guard],
    *,
    union: bool = False,
    institutions: Institutions = "readable",
    documents_of: str = "core",
) -> tuple[dict[str, Score], int, int]:
    """Evaluate every sample of a set and return merged scores, extra spans and how many there are.

    `documents_of` names one of :data:`SETS`.
    """
    folder, belongs = SETS[documents_of]
    enabled = EVALUATED | ALSO_ASKED_FOR.get(documents_of, set())
    totals: dict[str, Score] = {}
    extra = 0
    documents = sorted(
        path.relative_to(SAMPLES).as_posix()
        for path in (SAMPLES / folder).glob("*.txt")
        if belongs(path.name)
    )
    for name in documents:
        text, gold = load_gold(name)
        scores, document_extra = evaluate(
            text, gold, guards, enabled, union=union, institutions=institutions
        )
        extra += document_extra
        for entity_type, score in scores.items():
            merged = totals.setdefault(entity_type, Score())
            merged.gold += score.gold
            merged.masked += score.masked
            merged.partial += score.partial
            merged.missed += score.missed
            merged.right_type += score.right_type
    return totals, extra, len(documents)


def guards_for(
    with_ner: bool,
    spacy_model: str,
    mode: Mode = "normal",
    ml_filter: bool = True,
    arbiter: bool = False,
) -> list[Guard]:
    """Build the guard stack for one configuration."""
    guards: list[Guard] = [
        RegexGuard(),
        SecretsGuard(),
        CompanyGuard(),
        PersonNameGuard(),
        InternationalGuard(),
        DenylistGuard([]),
    ]
    if with_ner and arbiter:
        from polanon.guards.arbiter import ArbiterGuard

        guards.append(ArbiterGuard())
    elif with_ner:
        from polanon.guards.ner import NerGuard

        guards.append(NerGuard(spacy_model=spacy_model, mode=mode, ml_filter=ml_filter))
    return guards


def report(totals: dict[str, Score], extra: int, documents: int, markdown: bool) -> None:
    """Print the score table."""
    overall = Counter(
        {
            "gold": sum(s.gold for s in totals.values()),
            "masked": sum(s.masked for s in totals.values()),
            "partial": sum(s.partial for s in totals.values()),
            "missed": sum(s.missed for s in totals.values()),
            "right_type": sum(s.right_type for s in totals.values()),
        }
    )
    if markdown:
        print("| Entity | Annotated | Masked | Partial | Missed | Right type |")
        print("|---|---:|---:|---:|---:|---:|")
    else:
        print(f"{'entity':<14}{'gold':>6}{'masked':>8}{'partial':>9}{'missed':>8}{'type':>7}")

    for entity_type in sorted(totals, key=lambda key: (-totals[key].gold, key)):
        score = totals[entity_type]
        if markdown:
            print(
                f"| `{entity_type}` | {score.gold} | {score.masked} | "
                f"{score.partial} | {score.missed} | {score.right_type} |"
            )
        else:
            print(
                f"{entity_type:<14}{score.gold:>6}{score.masked:>8}"
                f"{score.partial:>9}{score.missed:>8}{score.right_type:>7}"
            )

    coverage = overall["masked"] / overall["gold"] if overall["gold"] else 0.0
    line = (
        f"{documents} documents, {overall['gold']} annotated occurrences: "
        f"{overall['masked']} masked ({coverage:.0%}), {overall['partial']} partial, "
        f"{overall['missed']} missed, {overall['right_type']} with the expected type. "
        f"Extra spans: {extra}."
    )
    print(f"\n{line}")


def main() -> int:
    """Parse the arguments and print the report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ner", action="store_true", help="also load the spaCy model")
    parser.add_argument("--spacy-model", default="pl_core_news_md")
    parser.add_argument("--markdown", action="store_true", help="print a markdown table")
    parser.add_argument(
        "--paranoid", action="store_true", help='the spaCy guard in mode="paranoid"'
    )
    parser.add_argument(
        "--no-ml-filter", action="store_true", help="the spaCy guard with its ML filter off"
    )
    parser.add_argument(
        "--arbiter", action="store_true", help="md and FastPDN, the arbiter deciding (with --ner)"
    )
    parser.add_argument(
        "--institutions",
        choices=INSTITUTION_MODES,
        default="readable",
        help="what the names of courts and offices become, as in Anonymizer(institutions=...)",
    )
    parser.add_argument("--set", choices=SETS, default="core", help="which documents to score")
    args = parser.parse_args()

    mode: Mode = "paranoid" if args.paranoid else "normal"
    totals, extra, documents = run(
        guards_for(args.ner, args.spacy_model, mode, not args.no_ml_filter, args.arbiter),
        institutions=args.institutions,
        documents_of=args.set,
    )
    model = f" + spaCy NER, {mode}" if args.ner else ""
    if args.ner and args.arbiter:
        model = " + md and FastPDN, the arbiter deciding"
    institutions = INSTITUTIONS_SAID[args.institutions]
    print(f"configuration: guards without a model{model}, courts and offices {institutions}\n")
    report(totals, extra, documents, args.markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
