"""The anonymizer the gateway's command builds from its options.

The gateway's process builds one, and so does each of its masking processes with ``--workers``:
this module is never run as ``__main__``, so a process started to mask finds
:func:`worker_anonymizer` here by its name.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Iterable, Mapping
from pathlib import Path

from polanon import (
    WELL_KNOWN_NAMES,
    Allowlist,
    Anonymizer,
    Pseudonyms,
    _masked_by_default,
    _remember_rules,
    default_guards,
    ner_available,
)
from polanon._remembered import TextsKept
from polanon.allowlist import NAME_TYPES, PROTECTED_SOURCES
from polanon.guards.base import Guard
from polanon.guards.ner import CACHE_TEXTS
from polanon.policy import Mode


def anonymizer(args: argparse.Namespace, env: Mapping[str, str]) -> tuple[Anonymizer, str]:
    """The anonymizer every call is masked with, and a few words on how it detects.

    Raises:
        ValueError: for a POLANON_KEY that is not 64 hexadecimal characters; the key itself is never
            part of the message. Also when spaCy or its model is not installed and --rules-only
            does not say to do without: a gateway that masks fewer names and no places is not left
            to one line of its banner. And for --fastpdn-dir without --arbiter, which reads it.
    """
    with_ner = not args.rules_only
    if with_ner and not ner_available(args.spacy_model):
        raise ValueError(
            f"spaCy or its model {args.spacy_model} is not installed, and without it places and "
            'many names go out unmasked: pip install "polanon[gateway,ner]", then python -m spacy '
            f"download {args.spacy_model}; or start with --rules-only to mask with the rules alone"
        )
    detection = f"rules and {args.spacy_model}" if with_ner else "rules alone"
    mode: Mode = "paranoid" if args.paranoid else "normal"
    if args.paranoid:
        detection += (
            " in paranoid mode" if with_ner else " (--paranoid needs the spaCy model: no change)"
        )
    pseudonyms = None
    if env.get("POLANON_KEY"):
        try:
            pseudonyms = Pseudonyms(bytes.fromhex(env["POLANON_KEY"]))
        except ValueError:
            raise ValueError(
                "POLANON_KEY must be at least 64 hexadecimal characters, such as the output of "
                'python -c "import secrets; print(secrets.token_hex(32))"'
            ) from None
        detection += ", stable tokens"
    operator = [*args.allow, *names_in(args.allow_file)]
    well_known = () if args.no_well_known_names else WELL_KNOWN_NAMES
    allowlist = OperatorNames(well_known, operator) if operator or well_known else None
    if operator:
        detection += f", {len(operator)} of the operator's names left readable"
    if getattr(args, "arbiter", False):
        guards = _arbiter_guards(args)
        detection = detection.replace(
            f"rules and {args.spacy_model}",
            f"rules, {args.spacy_model} and FastPDN, the arbiter deciding",
        )
    else:
        if args.fastpdn_dir is not None:
            raise ValueError("--fastpdn-dir says where --arbiter reads FastPDN: add --arbiter")
        guards = default_guards(
            with_ner=with_ner,
            spacy_model=args.spacy_model,
            mode=mode,
            cache_texts=_remembered(args),
        )
        if not with_ner:
            _remember_rules(guards, TextsKept(_remembered(args)))
    if args.forget_texts:
        detection += ", every text read anew"
    anonymizer = Anonymizer(
        guards,
        # The default less what --skip names, never every type: DATE, off by default, stays off.
        enabled=_masked_by_default(guards) - set(args.skip),
        allowlist=allowlist,
        pseudonyms=pseudonyms,
        institutions=args.institutions,
    )
    return anonymizer, detection


def _remembered(args: argparse.Namespace) -> int:
    """How many texts the guard of the language model remembers what it found in."""
    return 0 if args.forget_texts else CACHE_TEXTS


def _arbiter_guards(args: argparse.Namespace) -> list[Guard]:
    """The guards with the arbiter, or the reason it cannot run, as a setting the gateway refuses.

    Asked for by name, the arbiter is never left out quietly: a gateway that masks less than it
    was started to mask is the one failure an operator does not see.

    Raises:
        ValueError: with --rules-only or --paranoid, and when spaCy, its model, onnxruntime,
            tokenizers or the export of FastPDN is missing, with the commands that fix it.
    """
    if args.rules_only:
        raise ValueError("--arbiter reads with the spaCy model: leave out --rules-only")
    if args.paranoid:
        raise ValueError("--arbiter decides in the normal mode: leave out --paranoid")
    try:
        return default_guards(
            with_ner=True,
            spacy_model=args.spacy_model,
            arbiter=True,
            fastpdn_dir=args.fastpdn_dir,
            cache_texts=_remembered(args),
        )
    except ModuleNotFoundError as exc:
        # The library's advice ends with a call of its own; here an option does the same.
        advice = str(exc).split("; or call default_guards")[0]
        raise ValueError(f"{advice}; or leave out --arbiter") from None


def worker_anonymizer(args: argparse.Namespace) -> Anonymizer:
    """The anonymizer of one masking process, built as the gateway built its own.

    It runs in that process, from the gateway's options, ``--institutions`` and ``--skip`` among
    them, and reads ``POLANON_KEY`` from the environment the process inherits from the gateway:
    the key is never among the arguments, which are pickled to reach it.
    """
    return anonymizer(args, os.environ)[0]


def names_in(path: str | None) -> list[str]:
    """The names of a file, one per line, without blank lines and comments.

    Raises:
        ValueError: when the file cannot be read; the message names the file, not its content.
    """
    if path is None:
        return []
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"cannot read the names in {path}: {type(exc).__name__}") from None
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


class OperatorNames(Allowlist):
    """The well-known names, and the operator's own, which stay readable even as a person.

    The list of well-known names never releases a person the name guard found, since a brand on
    it must not uncover somebody of the same name. The operator's names are named on purpose, the
    assistant's own or the one of the person it speaks for, and are left readable whatever found
    them; what somebody asked to mask, a denylist entry, stays masked.
    """

    def __init__(self, well_known: Iterable[str], operator: Iterable[str]) -> None:
        operator = list(operator)
        super().__init__([*well_known, *operator])
        self._operator = Allowlist(operator)

    def exempts(self, entity_type: str, fragment: str, source: str = "") -> bool:
        """Leave an operator's name readable, and anything else as the well-known list does."""
        if (
            entity_type in NAME_TYPES
            and source not in PROTECTED_SOURCES
            and self._operator.allows(fragment)
        ):
            return True
        return super().exempts(entity_type, fragment, source)
