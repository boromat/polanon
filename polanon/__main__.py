"""Command line for the anonymizer.

Text comes from the arguments, a file or standard input. The masked text goes to stdout and the
token mapping to stderr, or to a file with --mapping, so a pipeline can keep the two apart:

    polanon "Jan Kowalski, PESEL 50810112354"
    polanon --file umowa.txt --ner --mapping mapping.json > masked.txt
    polanon --restore --mapping mapping.json --file answer.txt

Text given as an argument is for trying it out: other users of the machine see arguments in the list
of processes, and the shell keeps them in its history. Real data goes in with --file or a pipe.

With --restore it puts the originals back into masked text, such as a model's answer. With --json
it writes one JSON object to stdout instead: the text, and the mapping unless --mapping takes it.

The mapping is what makes the masking reversible, so treat it the way you would treat the original
document. --save-key keeps it in a file encrypted under a password instead, and --report writes
what was replaced, for the records; the report holds the originals. --key reads such a file: to
restore with it, or to mask a later document of the same case with the same tokens. Masking with
it needs --save-key, which saves the grown mapping, to the same file too, or --mapping: the
mapping of a key file is never printed:

    polanon --file umowa.txt --save-key sprawa.key --report umowa.csv > masked.txt
    polanon --file aneks.txt --key sprawa.key --save-key sprawa.key > aneks-masked.txt
    polanon --restore --key sprawa.key --file answer.txt

The names of courts, prosecutors' offices and public authorities stay readable but for their town;
--institutions readable_with_town leaves the town readable too, and --institutions masked masks
them as any organisation. --skip leaves a type unmasked, named as a type or as its tokens' label:

    polanon --ner --institutions masked --skip GPS --file pismo.txt

A PDF, DOCX or XLSX file, and a scan with OCR, is read as text too, with the docs extra. With --out
a masked copy of the file is written in its own format instead, and with several --file the copies
go to the directory --out names, masked with one mapping, which --mapping, --save-key and --report
take for all of them:

    polanon --file umowa.docx --out umowa-zamaskowana.docx --mapping mapping.json
    polanon --file umowa.docx --file aneks.pdf --out zamaskowane --save-key sprawa.key

With --neutral-names the copies are called dokument-1.docx, dokument-2.txt and so on, and the names
the originals had go to the file it names, never to the terminal. With --restore, --out writes the
file itself with the originals back in it, also one a model has edited, and --neutral-names gives
it its name back:

    polanon --file umowa.docx --out kopie --save-key sprawa.key --neutral-names nazwy.key
    polanon --restore --file dokument-1.docx --out gotowe --key sprawa.key --neutral-names nazwy.key

With --blackout the copy is for somebody who must never have the values: a PDF made of pictures of
the pages, the values painted black, with no text in it and no mapping to undo it. What was covered
goes to stderr, as counts. It takes a PDF, or a picture with OCR, and the blackout extra:

    polanon --file umowa.pdf --out umowa-zaczerniona.pdf --blackout
"""

import argparse
import codecs
import getpass
import json
import os
import sys
import warnings
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import TextIO

from polanon import Anonymizer, __version__, _masked_by_default, default_guards
from polanon._options import parsed
from polanon._private_file import write_private
from polanon.docs import (
    BLACKOUT_SUFFIXES,
    MASKABLE_SUFFIXES,
    OCR_UNAVAILABLE,
    RESTORABLE_SUFFIXES,
    UNSUPPORTED,
    WIDENED_BECAUSE,
    BlackoutResult,
    UnsupportedFileError,
    blackout_file,
    extract_text,
    mask_file,
    masked_name,
    original_name,
)
from polanon.docs.extract import IMAGE_SUFFIXES
from polanon.docs.mask import _mask_case
from polanon.docs.names import NEUTRAL_NAME
from polanon.docs.restore import _restore_file
from polanon.institutions import INSTITUTION_MODES
from polanon.keyfile import (
    MAGIC,
    KeyFileError,
    _require_cryptography,
    load_mapping,
    password_weakness,
    save_mapping,
)
from polanon.policy import entity_type_named
from polanon.report import ReplacementReport, replacement_report
from polanon.types import MaskingUnavailableError

DESCRIPTION = (
    "Mask personal data in text before it goes to an LLM; the mapping goes to stderr. With "
    "--restore, put the originals back into masked text."
)

#: Exit status when something asked for is not installed: the language model for --ner, the
#: cryptography package for --save-key, the docs extra for a PDF, DOCX or XLSX file, the blackout
#: extra for --blackout, OCR for a scan.
MISSING_MODEL = 3

#: Exit status when --restore wrote the file --out names, and tokens are left in it: ones the model
#: made up or wrote so that they are no token. stderr lists them.
TOKENS_LEFT = 4

#: The spaCy model --ner loads unless --spacy-model names another.
_SPACY_MODEL = "pl_core_news_md"

#: The environment variable --save-key takes the password from; without it, the password is asked
#: for at the terminal. Never an argument: other users of the machine can read those.
PASSWORD_VARIABLE = "POLANON_KEY_PASSWORD"  # noqa: S105 - a variable's name, not a password

#: Files read as documents rather than as text, with the docs extra or OCR.
_DOCUMENTS = frozenset({".pdf", ".docx", ".xlsx", ".xlsm"}) | IMAGE_SUFFIXES

#: Why a file could not be masked, where the command says it otherwise than the error's hint.
_FILE_PROBLEMS = {
    UNSUPPORTED: "polanon masks "
    + ", ".join(sorted(MASKABLE_SUFFIXES))
    + " files; save it as one of them",
}

# Longer byte order marks first: the UTF-32 LE mark starts with the UTF-16 LE one.
_BYTE_ORDER_MARKS = (
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)


class UndecodableInputError(ValueError):
    """The input bytes are not text in an encoding polanon can tell apart for certain."""


class _NoPasswordError(Exception):
    """No password could be had for --key or --save-key; the message says why."""


def main(argv: Sequence[str] | None = None) -> int:
    """Anonymize text from the command line, a file or standard input, or restore masked text.

    Returns:
        0 on success, 2 when there was no text, it could not be read or decoded, or it was the name
        of a file given without --file, the mapping, the key file or the report could not be
        written, the mapping could not be read, the key file of --key could not be read or opened,
        there was no password for --key or --save-key, or a file could not be masked or blacked
        out, 3 when --ner is given without spaCy, --key or --save-key without the cryptography
        package, or a file needs the docs or the blackout extra or OCR that is not installed, 4
        when --restore wrote a file with --out and tokens are left in it.
    """
    parser = argparse.ArgumentParser(prog="polanon", description=DESCRIPTION)
    parser.add_argument("--version", action="version", version=f"polanon {__version__}")
    parser.add_argument(
        "text",
        nargs="*",
        help="text to mask; omit to read standard input. Other users of the machine see arguments "
        "in the list of processes, and the shell keeps them in its history: give real data with "
        "--file or on standard input",
    )
    parser.add_argument(
        "--file",
        metavar="PATH",
        action="append",
        help="read the text from this file: UTF-8, UTF-16 or cp1250, told apart by its bytes; a "
        "PDF, DOCX or XLSX file needs the docs extra, a scan OCR as well. Give it again for "
        "several files, with --out",
    )
    parser.add_argument(
        "--out",
        metavar="PATH",
        help="write a masked copy of the --file there, in its own format (a PDF or a scan as "
        ".txt or .docx), and print where; with several --file, the directory for their copies, "
        "all masked with one mapping. With --restore, the --file with the originals back in it, "
        "in its own format; no file may be there yet",
    )
    parser.add_argument(
        "--neutral-names",
        metavar="PATH",
        help="write the copies to the directory --out names as dokument-1.docx, dokument-2.txt "
        "and so on, and the name each original had to this file, which is as sensitive as the "
        "mapping: encrypted under the password of --save-key or --key where there is one, JSON "
        "otherwise. A table that is there already is gone on with. With --restore, read it from "
        "there and give each restored file its original's name",
    )
    parser.add_argument(
        "--blackout",
        action="store_true",
        help="make the --out copy of a PDF or a picture one that cannot be undone: a PDF of "
        "pictures of its pages, every value found painted black, with no text in it and no mapping "
        "kept; what was covered goes to stderr, as counts. A value that was not found stays "
        'visible: read the copy before you show it. Needs pip install "polanon[blackout]"',
    )
    parser.add_argument(
        "--mapping",
        metavar="PATH",
        help="write the mapping to this file as UTF-8 JSON instead of to stderr; with --restore, "
        "read it from there",
    )
    parser.add_argument(
        "--restore",
        action="store_true",
        help="put the originals back into masked text, such as a model's answer, with the mapping "
        "from --mapping or --key",
    )
    parser.add_argument(
        "--save-key",
        metavar="PATH",
        help="write the mapping to this file instead of to stderr, encrypted under a password from "
        f"the {PASSWORD_VARIABLE} environment variable or asked for at the terminal; needs "
        'pip install "polanon[keyfile]"',
    )
    parser.add_argument(
        "--key",
        metavar="PATH",
        help="read the mapping from a key file --save-key wrote, with the password from "
        f"{PASSWORD_VARIABLE} or asked for once at the terminal: --restore puts the originals "
        "back with it, and masking starts from it, so a later document of the same case keeps "
        "its tokens. Masking then needs --save-key, which saves the grown mapping under that "
        "password, to this file too, or --mapping: the mapping of a key file is never printed",
    )
    parser.add_argument(
        "--report",
        metavar="PATH",
        help="also write what was replaced to this file: each token, its type, the original and "
        "how many times the masked text holds it; CSV, or JSON for a name ending in .json. It "
        "holds the originals: keep it as safe as the mapping",
    )
    parser.add_argument(
        "--report-without-originals",
        action="store_true",
        help="leave the originals out of the --report: tokens, types and counts alone",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="write one JSON object to stdout: the text, and the mapping unless --mapping or "
        "--save-key takes it",
    )
    parser.add_argument(
        "--ner", action="store_true", help="also load the spaCy model for names and places"
    )
    parser.add_argument(
        "--spacy-model",
        default=None,
        metavar="NAME",
        help=f"spaCy model to load with --ner (default: {_SPACY_MODEL})",
    )
    parser.add_argument(
        "--paranoid",
        action="store_true",
        help="with --ner, mask every name the model finds, also in English prose and code",
    )
    parser.add_argument(
        "--institutions",
        choices=INSTITUTION_MODES,
        default="readable",
        help="what the names of courts, prosecutors' offices and public authorities become: "
        "readable but for their town, which stays masked as a place (the default), readable "
        "with their town too, or masked as any organisation",
    )
    parser.add_argument(
        "--skip",
        action="append",
        default=[],
        type=_entity_type,
        metavar="TYPE",
        help="leave a type of value unmasked, named as a type or as its tokens' label in any case, "
        "such as COORDINATES or GPS; may be given many times, and every other type is masked",
    )
    args = parsed(parser, argv)
    files: list[str] = args.file or []
    if files and args.text:
        parser.error("--file cannot be combined with text arguments")
    if args.text and args.out is None and all(map(os.path.isfile, args.text)):
        # Its name would be masked in its place, and look like an answer.
        parser.error(
            f"{args.text[0]} is a file, given as the text itself: name it with --file "
            f"{args.text[0]}. To {'restore' if args.restore else 'mask'} those very words, pass "
            "them on standard input"
        )
    if args.paranoid and not args.ner:
        parser.error("--paranoid needs --ner: it sets what the spaCy model may leave out")
    if args.spacy_model is not None and not args.ner:
        # Whoever names a model expects it to be read with, and the rules alone mask less.
        parser.error("--spacy-model needs --ner, which loads the model: add --ner")
    # Before what --restore, --key and --neutral-names need: it takes none of them.
    if args.blackout:
        problem = _no_blackout(args, files)
        if problem is not None:
            parser.error(problem)
    if args.restore and args.mapping is None and args.key is None:
        parser.error(
            "--restore needs --mapping or --key: the file the masking wrote the mapping to"
        )
    if args.restore and args.mapping is not None and args.key is not None:
        parser.error("--restore reads the mapping from --mapping or from --key, not from both")
    if args.restore and (args.ner or args.skip or args.institutions != "readable"):
        parser.error(
            "--restore finds nothing, so it takes no --ner, --paranoid, --institutions or --skip"
        )
    if args.restore and args.save_key is not None:
        parser.error(
            "--save-key writes a mapping when masking; --restore reads one from --mapping or --key"
        )
    if args.key is not None and not args.restore and args.save_key is None and args.mapping is None:
        # A case kept encrypted must not reach the terminal or a log for want of one option.
        parser.error(
            "--key needs --save-key or --mapping when masking: the file to keep the grown mapping "
            "in, since the mapping of a key file is never printed"
        )
    if args.report_without_originals and args.report is None:
        parser.error("--report-without-originals needs --report")
    if args.out is not None and not files:
        parser.error("--out writes masked copies of files: name them with --file")
    if len(files) > 1 and args.out is None:
        parser.error("several --file need --out: the directory to write their masked copies to")
    if args.neutral_names is not None:
        if args.out is None:
            parser.error("--neutral-names names the files --out writes: add --out, a directory")
        if Path(args.out).suffix.lower() in MASKABLE_SUFFIXES and not os.path.isdir(args.out):
            parser.error("--neutral-names names the files itself: --out is their directory")
    clash = _clash(args, files)
    if clash is not None:
        parser.error(clash)

    _write_utf8(sys.stdout)
    _write_utf8(sys.stderr)
    if args.blackout:
        return _blackout(files[0], args)
    if args.out is not None:
        return _restore_files(files, args) if args.restore else _mask_files(files, args)
    source = files[0] if files else None
    try:
        text = _read_input(source, args.text)
    except OSError as exc:
        print(f"polanon: cannot read {source}: {_reason(exc)}", file=sys.stderr)
        return 2
    except UndecodableInputError as exc:
        print(f"polanon: {exc}; save the text as UTF-8 and try again", file=sys.stderr)
        return 2
    except ModuleNotFoundError as exc:
        print(f"polanon: {exc}", file=sys.stderr)
        return MISSING_MODEL
    except UnsupportedFileError as exc:
        return _file_problem(exc, "read")
    if not text.strip():
        advice = (
            "pass text as arguments, with --file or on standard input"
            if source is None
            else f"{source} holds no text"
        )
        print(f"nothing to {'restore' if args.restore else 'mask'}: {advice}", file=sys.stderr)
        return 2
    if args.restore:
        return _restore(text, args)
    status, password = _key_password_for(args)
    if status:
        return status
    case = _case_mapping(args, password)
    if case is None:
        return 2
    anonymizer = _anonymizer(args)
    if anonymizer is None:
        return MISSING_MODEL

    result = anonymizer.anonymize_sync(text, case)
    # The files first: masked text that cannot be restored is of no use to anyone.
    if not _kept(args, result.mapping, replacement_report(result), password):
        return 2
    if args.mapping is None and args.save_key is None:
        if args.json:
            print(_object({"text": result.anonymized, "mapping": result.mapping}))
            return 0
        # Flushed, so in one terminal the masked text comes before the unbuffered mapping.
        print(result.anonymized, flush=True)
        print(json.dumps(result.mapping, ensure_ascii=False, indent=2), file=sys.stderr)
        return 0
    print(_object({"text": result.anonymized}) if args.json else result.anonymized)
    return 0


def _key_password_for(args: argparse.Namespace) -> tuple[int, str]:
    """Check that --key and --save-key can work and get their password, before anything is masked.

    One password serves both: the one that opens the key file --key reads, asked for once, which
    --save-key saves the grown mapping under; --save-key alone asks for a new one twice.

    Returns:
        0 and the password, "" without either; or the exit status and "" once it has said why
        the key file cannot work.
    """
    if args.save_key is None and args.key is None:
        return 0, ""
    # Before the password is asked for, and before anything is masked.
    try:
        _require_cryptography()
    except ModuleNotFoundError as exc:
        print(f"polanon: {exc}", file=sys.stderr)
        return MISSING_MODEL, ""
    try:
        password = _key_password(twice=args.key is None)
    except _NoPasswordError as exc:
        print(f"polanon: {exc}", file=sys.stderr)
        return 2, ""
    weakness = password_weakness(password) if args.save_key is not None else None
    if weakness is not None:
        print(f"polanon: warning: {weakness}", file=sys.stderr)
    return 0, password


def _case_mapping(args: argparse.Namespace, password: str) -> dict[str, str] | None:
    """The mapping masking starts from: the one in the key file of --key, or none.

    Returns:
        The mapping, empty without --key; None once it has said why the key file did not open.
    """
    return {} if args.key is None else _opened_key(args.key, password)


def _opened_key(path: str, password: str) -> dict[str, str] | None:
    """The mapping of the key file at `path`, or None once it has said why it did not open.

    The message names the file and never a value: a wrong password, a file that is no key file,
    one cut short or changed after it was saved, or one a newer polanon wrote.
    """
    try:
        return load_mapping(path, password)
    except OSError as exc:
        print(f"polanon: cannot read {path}: {_reason(exc)}", file=sys.stderr)
    except KeyFileError as exc:
        print(f"polanon: {exc}", file=sys.stderr)
    return None


def _anonymizer(args: argparse.Namespace) -> Anonymizer | None:
    """The anonymizer the options ask for, or None once it has said what to install."""
    try:
        guards = default_guards(
            with_ner=args.ner,
            spacy_model=_SPACY_MODEL if args.spacy_model is None else args.spacy_model,
            mode="paranoid" if args.paranoid else "normal",
        )
    except ModuleNotFoundError as exc:
        # The library's advice ends with a call of its own; here an option does the same.
        advice = str(exc).split("; or call default_guards")[0]
        print(
            f"polanon: {advice}; or leave out --ner to mask with the rules alone", file=sys.stderr
        )
        return None
    return Anonymizer(
        guards,
        enabled=_masked_by_default(guards) - set(args.skip),
        institutions=args.institutions,
    )


def _entity_type(name: str) -> str:
    """The entity type --skip names, or the reason it names none, as argparse reports it."""
    try:
        return entity_type_named(name)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _kept(
    args: argparse.Namespace, mapping: Mapping[str, str], report: ReplacementReport, password: str
) -> bool:
    """Write the key file, the mapping and the report the options ask for; False after a failure."""
    if args.save_key is not None and not _written(
        args.save_key, lambda path: _save_key(mapping, path, password)
    ):
        return False
    if args.mapping is not None and not _written(
        args.mapping, lambda path: _write_mapping(path, mapping)
    ):
        return False
    return _reported(args, report)


def _reported(args: argparse.Namespace, report: ReplacementReport) -> bool:
    """Write the report --report asks for; False after a failure."""
    return args.report is None or _written(
        args.report, lambda path: report.save(path, originals=not args.report_without_originals)
    )


def _save_key(mapping: Mapping[str, str], path: str, password: str) -> None:
    """Write the key file; what is weak about its password was said before anything was masked."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        save_mapping(mapping, path, password)


def _mask_files(files: Sequence[str], args: argparse.Namespace) -> int:
    """Write masked copies of the files with one mapping, and print where each one went.

    One file goes to the path --out names, or into it when it is a directory; several go into
    the directory, which is made when it is missing. The password for --key and --save-key is
    asked for before anything is masked, and the mapping starts from the one of --key. The copies
    are written first, then the key file, the mapping and the report, which counts the tokens of
    every copy.
    """
    status, password = _key_password_for(args)
    if status:
        return status
    case = _case_mapping(args, password)
    if case is None:
        return 2
    anonymizer = _anonymizer(args)
    if anonymizer is None:
        return MISSING_MODEL
    originals = _names_table(args, password)
    if originals is None:
        return 2
    sources = [Path(name) for name in files]
    copies = _copies(files, args.out)
    try:
        if args.neutral_names is not None:
            known = len(originals)
            mapping, results = _mask_case(
                sources, Path(args.out), anonymizer, case, neutral_names=originals
            )
            copies = [Path(args.out) / name for name in list(originals)[known:]]
        elif _into_directory(files, args.out):
            mapping, results = _mask_case(sources, Path(args.out), anonymizer, case)
        else:
            result = mask_file(sources[0], copies[0], anonymizer, case)
            mapping, results = result.mapping, [result]
    except (
        ModuleNotFoundError,
        UnsupportedFileError,
        OSError,
        MaskingUnavailableError,
        ValueError,
    ) as exc:
        return _copy_problem(exc, files, args.out, "mask")
    # Every copy's tokens are counted: a token several copies hold, in all of them.
    report = replacement_report(mapping, "\n".join(result.anonymized for result in results))
    if args.neutral_names is not None and not _written(
        args.neutral_names,
        # Beside an encrypted mapping the names would give the people away.
        lambda path: (
            _save_key(originals, path, password) if password else _write_mapping(path, originals)
        ),
    ):
        for copy in copies:  # nobody could tell whose they are
            copy.unlink(missing_ok=True)
        return 2
    if not _kept(args, mapping, report, password):
        return 2
    names = [str(copy) for copy in copies]
    if args.mapping is None and args.save_key is None:
        if args.json:
            print(_object({"files": names, "mapping": mapping}))
            return 0
        print("\n".join(names), flush=True)
        print(json.dumps(mapping, ensure_ascii=False, indent=2), file=sys.stderr)
        return 0
    print(_object({"files": names}) if args.json else "\n".join(names))
    return 0


def _names_table(
    args: argparse.Namespace, password: str, *, ask: bool = False
) -> dict[str, str] | None:
    """The table of --neutral-names: a copy's name -> its original's; empty for a new one.

    Args:
        args: the options.
        password: the key file's, or "" where the command uses none.
        ask: whether to ask for the password of an encrypted table where there is none yet.

    Returns:
        The table, or None once it has said why it cannot be read. The message quotes no name.
    """
    path = args.neutral_names
    if path is None or not (args.restore or os.path.lexists(path)):
        return {}
    try:
        encrypted = Path(path).read_bytes().startswith(MAGIC)
        if not encrypted:
            table = _read_mapping(path)
    except OSError as exc:
        print(f"polanon: cannot read {path}: {_reason(exc)}", file=sys.stderr)
        return None
    except (ValueError, UndecodableInputError):
        table = {"": ""}  # refused below
    if encrypted:
        if not password and ask:
            try:
                _require_cryptography()
                password = _key_password(twice=False)
            except (ModuleNotFoundError, _NoPasswordError) as exc:
                print(f"polanon: {exc}", file=sys.stderr)
                return None
        if not password:
            print(
                f"polanon: {path} is encrypted: add the --key or the --save-key of its case",
                file=sys.stderr,
            )
            return None
        opened = _opened_key(path, password)
        if opened is None:
            return None
        table = opened
    if not all(map(NEUTRAL_NAME.fullmatch, table)):
        # Such as the mapping itself: read as one, it would be written over.
        print(
            f"polanon: {path} is not a table of names, as --neutral-names writes it",
            file=sys.stderr,
        )
        return None
    return table


def _copy_problem(exc: Exception, files: Sequence[str], out: str, doing: str) -> int:
    """Say why the copy of a file was not written, and return the exit status."""
    if isinstance(exc, UnsupportedFileError):
        return _file_problem(exc, doing)
    told = str(exc)
    if isinstance(exc, MaskingUnavailableError) and not isinstance(exc, ModuleNotFoundError):
        told = f"cannot {doing} {exc.filename}: {exc}" if exc.filename else told
    elif isinstance(exc, OSError):
        name = str(exc.filename or out)
        verb = "read" if name in {str(Path(file)) for file in files} else "write"
        told = f"cannot {verb} {name}: {_reason(exc)}"
    print(f"polanon: {told}", file=sys.stderr)
    return MISSING_MODEL if isinstance(exc, ModuleNotFoundError) else 2


def _no_blackout(args: argparse.Namespace, files: Sequence[str]) -> str | None:
    """Say why the other options leave --blackout nothing to do, or None where they do not."""
    if args.out is None or len(files) != 1:
        return "--blackout makes a copy of one file: name it with --file, and the copy with --out"
    for option in ("restore", "mapping", "key", "save_key", "report", "neutral_names"):
        if getattr(args, option):
            return (
                f"--blackout cannot be undone and keeps no originals, so it takes no "
                f"--{option.replace('_', '-')}"
            )
    return None


def _blackout(name: str, args: argparse.Namespace) -> int:
    """Write the blacked-out copy of a file, print where it is, and say what was covered."""
    anonymizer = _anonymizer(args)
    if anonymizer is None:
        return MISSING_MODEL
    try:
        result = blackout_file(name, args.out, anonymizer)
    except (
        ModuleNotFoundError,
        UnsupportedFileError,
        OSError,
        MaskingUnavailableError,
        ValueError,
    ) as exc:
        return _copy_problem(exc, [name], args.out, "black out")
    if args.json:
        fields = {
            "files": [args.out],
            "pages": result.pages,
            "entity_counts": result.entity_counts,
            "page_counts": result.page_counts,
            "widened": [vars(one) for one in result.widened],
            "ocr_pages": result.ocr_pages,
        }
        print(_object(fields))
        return 0
    print(args.out, flush=True)
    print("\n".join(_told(result)), file=sys.stderr)
    return 0


def _told(result: BlackoutResult) -> Iterator[str]:
    """What a blackout covered, in lines for a person."""
    for page, counts in result.page_counts.items():
        yield f"page {page}: " + ", ".join(f"{kind} {count}" for kind, count in counts.items())
    if not result.entity_counts:
        yield "no value was found"
    for one in result.widened:
        what = "covered whole" if one.whole_page else "also covered"
        yield f"page {one.page}: {what}: {WIDENED_BECAUSE[one.reason]}"
    if result.ocr_pages:
        yield f"read by OCR, which misreads: page {', '.join(map(str, result.ocr_pages))}"
    yield "a value that was not found is still visible: read the copy before you show it"


def _into_directory(files: Sequence[str], out: str) -> bool:
    """Whether --out names a directory for the copies, rather than the one copy itself."""
    return len(files) > 1 or Path(out).is_dir() or out.endswith(("/", "\\"))


def _copies(files: Sequence[str], out: str | None) -> list[Path]:
    """Where --out writes the masked copies of the files: nowhere without --out."""
    if out is None:
        return []
    if _into_directory(files, out):
        return [Path(out) / masked_name(Path(name)) for name in files]
    return [Path(out)]


def _clash(args: argparse.Namespace, files: Sequence[str]) -> str | None:
    """Say which file the command would write over one it reads or writes already, or None.

    A mapping written over the document it came from, or a report over the mapping, loses what
    the masking was for, so such a command is refused before anything is read. The key file
    --key reads is written over by --save-key alone, which saves the case's grown mapping there.
    """
    taken: dict[str, str] = {_same(name): f"--file {name}" for name in files}
    named = args.neutral_names
    if args.restore and named is not None:
        taken[_same(named)] = f"--neutral-names {named}"
    if args.restore and args.mapping is not None:
        taken[_same(args.mapping)] = f"--mapping {args.mapping}"
    if args.key is not None and not (
        args.save_key is not None and _same(args.save_key) == _same(args.key)
    ):
        taken.setdefault(_same(args.key), f"--key {args.key}")
    what = "the restored file" if args.restore else "the masked copy"
    copies = _copies(files, args.out)
    if named is not None:
        # Which numbers the copies get is told later, so every neutral name there is taken.
        places = [Path(path) for path in (named, args.mapping, args.save_key, args.report) if path]
        here = [path for path in places if _same(str(path.parent)) == _same(args.out)]
        copies = [path for path in here if NEUTRAL_NAME.fullmatch(path.name) and not args.restore]
    written = [(str(copy), f"{what} {copy}") for copy in copies]
    if named is not None and not args.restore:
        written.append((named, f"--neutral-names {named}"))
    if not args.restore and args.mapping is not None:
        written.append((args.mapping, f"--mapping {args.mapping}"))
    for option, path in (("--save-key", args.save_key), ("--report", args.report)):
        if path is not None:
            written.append((path, f"{option} {path}"))
    for path, what in written:
        key = _same(path)
        if key in taken:
            return f"{what} would be written over {taken[key]}: give it another path"
        taken[key] = what
    return None


def _same(path: str) -> str:
    """A path as the file system tells it apart: absolute, and in one case where case is ignored."""
    return os.path.normcase(os.path.abspath(path))


def _file_problem(exc: UnsupportedFileError, doing: str) -> int:
    """Say why a file could not be read or masked; OCR that is not installed is a missing piece."""
    which = exc.filename or "the file"
    problem = _FILE_PROBLEMS.get(exc.reason) or exc.hint or exc.reason
    if doing == "black out" and exc.reason == UNSUPPORTED:
        problem = f"polanon blacks out {', '.join(sorted(BLACKOUT_SUFFIXES))} files"
    print(f"polanon: cannot {doing} {which}: {problem}", file=sys.stderr)
    return MISSING_MODEL if exc.reason == OCR_UNAVAILABLE else 2


def _restore_files(files: Sequence[str], args: argparse.Namespace) -> int:
    """Write the files --out names with the originals back in them, and say what is left.

    All of them are written or none. Under --neutral-names a restored file has its original's name,
    which is never printed: only the directory it went to is.
    """
    status, mapping, password = _restoring_mapping(args)
    if status:
        return status
    table = _names_table(args, password, ask=True)
    if table is None:
        return 2
    targets = _copies(files, args.out)
    shown = [str(target) for target in targets]
    if args.neutral_names is not None:
        targets = [Path(args.out) / Path(name).name for name in files]
        shown = [str(target) for target in targets]
        for place, name in enumerate(files):
            if Path(name).name in table:
                targets[place] = Path(args.out) / original_name(name, table)
                shown[place] = args.out
            else:
                print(
                    f"polanon: {name} is not in {args.neutral_names}: it keeps its name",
                    file=sys.stderr,
                )
        if args.report is not None and _same(args.report) in {_same(str(path)) for path in targets}:
            print(
                f"polanon: --report would be written over a restored file in {args.out}: "
                "name another file",
                file=sys.stderr,
            )
            return 2
    done: list[Path] = []
    left: list[str] = []
    texts: list[str] = []
    count = 0
    for name, target, where in zip(files, targets, shown, strict=True):
        try:
            if args.neutral_names is not None or _into_directory(files, args.out):
                Path(args.out).mkdir(parents=True, exist_ok=True)
            result, text = _restore_file(name, target, mapping)
        except (ModuleNotFoundError, OSError, MaskingUnavailableError, ValueError) as exc:
            for written in done:
                written.unlink(missing_ok=True)
            return _restoring_problem(exc, name, target, where)
        done.append(target)
        texts.append(text)
        count += result.restored
        left += [token for token in result.unknown_tokens if token not in left]
        print(f"polanon: {name}: tokens restored: {result.restored}", file=sys.stderr)
        if result.unknown_tokens:
            print(
                f"polanon: {name}: tokens left, which the mapping does not hold as they are "
                f"written: {', '.join(result.unknown_tokens)}",
                file=sys.stderr,
            )
    if not _reported(args, replacement_report(mapping, "\n".join(texts))):
        return 2
    places = list(dict.fromkeys(shown))
    if args.json:
        print(_object({"files": places, "restored": count, "unknown_tokens": left}))
    else:
        print("\n".join(places))
    return TOKENS_LEFT if left else 0


def _restoring_problem(exc: Exception, name: str, target: Path, shown: str) -> int:
    """Say why a file could not be restored; the name of an original stays out of the message."""
    if isinstance(exc, ModuleNotFoundError):
        print(f"polanon: {exc}", file=sys.stderr)
        return MISSING_MODEL
    if isinstance(exc, UnsupportedFileError):
        if exc.reason != UNSUPPORTED:
            return _file_problem(exc, "restore")
        kinds = ", ".join(sorted(RESTORABLE_SUFFIXES))
        print(f"polanon: cannot restore {name}: polanon restores {kinds} files", file=sys.stderr)
    elif isinstance(exc, OSError):
        if exc.filename is not None and Path(exc.filename) == Path(name):
            doing = f"read {name}"
        else:
            doing = f"write {shown}" if shown == str(target) else f"write {name} into {shown}"
        print(f"polanon: cannot {doing}: {_reason(exc)}", file=sys.stderr)
    else:
        print(f"polanon: cannot restore {name}: {exc}", file=sys.stderr)
    return 2


def _restore(text: str, args: argparse.Namespace) -> int:
    """Put the originals back into masked text, with the mapping of --mapping or of --key."""
    status, mapping, _ = _restoring_mapping(args)
    if status:
        return status
    restored = Anonymizer.restore(text, mapping)
    # The tokens counted are those of the masked text, such as the model's answer.
    if args.report is not None and not _reported(args, replacement_report(mapping, text)):
        return 2
    print(_object({"text": restored}) if args.json else restored)
    return 0


def _restoring_mapping(args: argparse.Namespace) -> tuple[int, dict[str, str], str]:
    """The mapping --restore restores with: the key file's of --key, or the JSON of --mapping.

    Returns:
        0, the mapping and the password of --key, "" without it; or the exit status and an empty
        mapping once it has said why there is none.
    """
    if args.key is not None:
        status, password = _key_password_for(args)
        if status:
            return status, {}, ""
        mapping = _opened_key(args.key, password)
        return (2, {}, "") if mapping is None else (0, mapping, password)
    path = args.mapping
    try:
        return 0, _read_mapping(path), ""
    except OSError as exc:
        print(f"polanon: cannot read {path}: {_reason(exc)}", file=sys.stderr)
    except (ValueError, UndecodableInputError):
        # What the file holds stays out of the message: it may be the originals.
        print(
            f"polanon: {path} is not a mapping: a JSON object of tokens and the text each stands "
            "for, as --mapping writes it",
            file=sys.stderr,
        )
    return 2, {}, ""


def _key_password(*, twice: bool = True) -> str:
    """The key file's password: from the environment, or typed at the terminal.

    A new key file's password is typed twice, so a typo does not lock the mapping away; the
    password of a key file that exists is typed once, since the file tells a wrong one. It is
    never read from standard input, where it would show as it is typed and where the text to mask
    may have come from.

    Raises:
        _NoPasswordError: with no terminal to ask at, an empty password, or two that differ.
    """
    password = os.environ.get(PASSWORD_VARIABLE, "")
    if password:
        return password
    no_terminal = f"no terminal to ask for the key file's password: set {PASSWORD_VARIABLE}"
    if not _console_attached():
        raise _NoPasswordError(no_terminal)
    with warnings.catch_warnings():
        # Without a terminal getpass warns and reads standard input instead; the warning stops it.
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            password = getpass.getpass("Password for the key file: ")
            again = getpass.getpass("The same password again: ") if twice else password
        except (EOFError, getpass.GetPassWarning):
            raise _NoPasswordError(no_terminal) from None
    if not password:
        raise _NoPasswordError("the key file's password is empty")
    if password != again:
        raise _NoPasswordError("the two passwords differ; nothing was masked or written")
    return password


def _console_attached() -> bool:
    """Whether a person can be asked for a password at a terminal.

    On Windows getpass reads the console whatever standard input is, and with nobody at it, as in
    a scheduled task, a CI job or a script that captures the output, it waits for ever. A standard
    stream that is a console is the sign of somebody in front of it; isatty() is no such sign there,
    since it takes NUL for a terminal. Elsewhere getpass opens the terminal itself and warns when
    there is none.
    """
    attached = True
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        mode = ctypes.c_ulong()
        # STD_INPUT_HANDLE, STD_OUTPUT_HANDLE and STD_ERROR_HANDLE.
        attached = any(
            kernel32.GetConsoleMode(kernel32.GetStdHandle(handle), ctypes.byref(mode))
            for handle in (-10, -11, -12)
        )
    return attached


def _written(path: str, write: Callable[[str], None]) -> bool:
    """Write a file with `write`; when that fails, say so on stderr and return False."""
    try:
        write(path)
    except OSError as exc:
        print(f"polanon: cannot write {path}: {_reason(exc)}", file=sys.stderr)
        return False
    return True


def _read_mapping(path: str) -> dict[str, str]:
    """Read a mapping --mapping wrote: a JSON object of strings, whatever the file's encoding.

    Raises:
        ValueError: for a file that is not such an object.
    """
    mapping = json.loads(_decode(Path(path).read_bytes()))
    if not isinstance(mapping, dict) or not all(
        isinstance(token, str) and isinstance(value, str) for token, value in mapping.items()
    ):
        raise ValueError("not a mapping")
    return mapping


def _object(fields: Mapping[str, object]) -> str:
    """One JSON object on one line, Polish letters as they are."""
    return json.dumps(fields, ensure_ascii=False)


def _read_input(path: str | None, words: Sequence[str]) -> str:
    """Return the text to mask from the file, the arguments or standard input, in that order.

    A PDF, DOCX or XLSX file, or a picture, is read as a document, whole.
    """
    if path is not None:
        if Path(path).suffix.lower() in _DOCUMENTS:
            return extract_text(path, max_chars=None)
        return _decode(Path(path).read_bytes())
    if words:
        return " ".join(words)
    return _read_stdin()


def _read_stdin() -> str:
    """Read standard input from its bytes, whatever the console's code page.

    Windows decodes piped input with the ANSI code page, so "Wiśniewski" arrived garbled, no guard
    recognised it, and it went out unmasked.
    """
    if sys.stdin is None:  # started without a standard input handle, e.g. by a task runner
        return ""
    stream = getattr(sys.stdin, "buffer", None)
    if stream is None:
        return sys.stdin.read()
    return _decode(stream.read())


def _decode(raw: bytes) -> str:
    """Decode a file or a pipe, and refuse bytes whose encoding cannot be told for certain.

    A byte order mark decides first. Without one, bytes with many NULs are UTF-16, as Windows
    PowerShell 5.1 writes with ``>``. Otherwise each line is UTF-8 or else cp1250, so one line from
    older Polish software does not turn a whole UTF-8 document into mojibake. Guessing wrong would
    hide every name and number from the guards and send them out unmasked, so whatever is still in
    doubt is refused.

    Raises:
        UndecodableInputError: The bytes are not text in any of those encodings.
    """
    text = _decode_unicode(raw)
    if text is None:
        text = "".join(_decode_line(line) for line in raw.splitlines(keepends=True))
    if "\x00" in text:
        raise UndecodableInputError("the input holds NUL characters and does not look like text")
    return text


def _decode_unicode(raw: bytes) -> str | None:
    """Decode bytes that carry a byte order mark or look like UTF-16; None for anything else."""
    for mark, encoding in _BYTE_ORDER_MARKS:
        if raw.startswith(mark):
            return _strict(raw, encoding)
    nuls = raw.count(b"\x00")
    if not nuls or nuls * 4 < len(raw):
        return None
    # Latin text in UTF-16 has a NUL in every other byte: the odd ones in little-endian order.
    little = raw[1::2].count(b"\x00") >= raw[0::2].count(b"\x00")
    return _strict(raw, "utf-16-le" if little else "utf-16-be")


def _decode_line(line: bytes) -> str:
    for encoding in ("utf-8", "cp1250"):
        try:
            return line.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UndecodableInputError("the input is neither UTF-8 nor cp1250 text")


def _strict(raw: bytes, encoding: str) -> str:
    try:
        return raw.decode(encoding)
    except UnicodeDecodeError:
        raise UndecodableInputError(f"the input is not valid {encoding.upper()} text") from None


def _write_mapping(path: str, mapping: Mapping[str, str]) -> None:
    """Write the mapping as UTF-8 JSON, readable by its owner only where the OS allows."""
    write_private(path, json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")


def _reason(exc: OSError) -> str:
    return exc.strerror or type(exc).__name__


def _write_utf8(stream: TextIO | None) -> None:
    """Write UTF-8 even where the console would not, and leave line endings as they came.

    The mapping must stay valid JSON, and on Windows text mode turned the CRLF of a document into
    CR CR LF.
    """
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", newline="\n")


if __name__ == "__main__":
    sys.exit(main())
