"""R76: the two new examples, the names the documents give to arguments, and misspelt names."""

import argparse
import ast
import contextlib
import importlib
import importlib.util
import inspect
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import polanon
from polanon import Anonymizer, default_guards
from polanon import __main__ as cli
from polanon.docs import mask_file
from polanon.gateway import __main__ as gateway
from polanon.policy import ENTITY_TYPES, enabled_entities, entity_type_named

ROOT = Path(__file__).resolve().parent.parent
READMES = ("README.md", "README.pl.md")


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def example(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "examples" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def python_blocks(text):
    return re.findall(r"^```python\n(.*?)^```", text, re.MULTILINE | re.DOTALL)


# --- examples/own_guard_offline.py and examples/json_offline.py ---


def test_the_own_guard_example_prints_what_the_document_shows(capsys):
    example("own_guard_offline").main()
    shown = capsys.readouterr().out
    assert f"```text\n{shown}```" in read("docs/EXTENSION_API.md")
    received = shown.split("What the reader gets:")[0]
    for value in ("Kowalsk", "Nowak", "204417", "310052"):
        assert value not in received


def test_the_guard_of_the_example_reads_the_check_digit_and_the_switch():
    own = example("own_guard_offline")
    guard = own.InventoryGuard()
    good, wrong = "INW-204417-8", "INW-204417-9"
    (span,) = guard.detect(f"{wrong}, {good}", {own.TYPE})
    assert f"{wrong}, {good}"[span.start : span.end] == good
    assert guard.detect(good, {"PESEL"}) == []


def test_the_json_example_sends_no_value_and_gives_json_back(capsys):
    example("json_offline").main()
    received, answer = capsys.readouterr().out.split("The answer, restored")
    for value in ("Kowalsk", "Nowak", "Zorza", "50810112354", "example.com"):
        assert value not in received
    assert '"kwota": 1230.5' in received
    assert 'firma: Spółdzielnia "Zorza"\n' in answer


@pytest.mark.parametrize("page", READMES)
def test_a480_a_json_file_and_its_records_restore_as_the_readme_says(page, tmp_path):
    """The mapping of a JSON file keeps its spelling: right for the copy, wrong for a sentence."""
    table = read(page)
    assert "`\\u017baneta`" in table
    assert "`anonymizer.turn().mask_data(json.loads(text))`" in table
    anonymizer = Anonymizer(default_guards(with_ner=False))
    text = json.dumps([{"osoba": "Żaneta Kowalska"}])
    source, copy = tmp_path / "a.json", tmp_path / "b.json"
    source.write_text(text, encoding="utf-8")
    mapping = mask_file(source, copy, anonymizer).mapping
    assert Anonymizer.restore(copy.read_text(encoding="utf-8"), mapping) == text
    assert Anonymizer.restore("Pani <OSOBA_1>", mapping) == "Pani \\u017baneta Kowalska"
    turn = anonymizer.turn()
    turn.mask_data(json.loads(text))
    assert turn.restore("Pani <OSOBA_1>") == "Pani Żaneta Kowalska"


@pytest.mark.parametrize("page", READMES)
def test_the_first_aid_turns_on_the_numbers_of_invoices(page):
    assert 'enabled=DEFAULT_ENABLED \\| {"BUSINESS_DOCUMENT"}' in read(page)
    guards = default_guards(with_ner=False)
    text = "Faktura nr FV/2026/03/118"
    assert Anonymizer(guards).anonymize_sync(text).anonymized == text
    every = Anonymizer(guards, enabled=Anonymizer(guards).enabled | {"BUSINESS_DOCUMENT"})
    assert "118" not in every.anonymize_sync(text).anonymized


def test_a_strict_type_checker_accepts_the_examples_and_the_chat_of_the_readme(tmp_path):
    """A447: the reader's own mypy had three errors in the chat turn, copied as it is written."""
    if importlib.util.find_spec("mypy") is None:
        pytest.skip("the type checker runs in the jobs that have it")
    # What the README says is the reader's own.
    own = "from typing import Any\nSYSTEM = ''\nTOOLS: list[Any] = []\n"
    own += "def run_tool(name: str, arguments: Any) -> Any: ...\n"
    paths = sorted(str(path) for path in (ROOT / "examples").glob("*_offline.py"))
    for page in READMES:
        (chat,) = [block for block in python_blocks(read(page)) if "run_tool(" in block]
        paths.append(str(tmp_path / f"chat_{len(paths)}.py"))
        Path(paths[-1]).write_text(own + chat, encoding="utf-8")
    command = [sys.executable, "-m", "mypy", "--strict", "--cache-dir", str(tmp_path / "c")]
    done = subprocess.run(  # noqa: S603 - the type checker, on the repository's own files
        [*command, *paths], capture_output=True, text=True, cwd=ROOT, check=False
    )
    assert done.returncode == 0, done.stdout + done.stderr


# --- the documents and the signatures ---

#: Arguments in the documents that belong to another library, or to an example's own data.
NOT_OURS = {
    *("max_tokens", "system", "tools", "ensure_ascii"),  # the Anthropic SDK and json
    *("allowed_modules", "content", "required_variables", "split_by", "template"),  # Haystack
    "krs",  # a query string
}


def parameters():
    """The name of every argument a public function, class or method takes."""
    found = set()
    # These two need httpx and Haystack, so they are read and not imported.
    package = Path(polanon.__file__).parent
    for path in (package / "judge" / "remote.py", package / "integrations" / "haystack.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and re.match("__init__$|[a-z]", node.name):
                found |= {one.arg for one in [*node.args.args, *node.args.kwonlyargs]}
    for name in ("", ".docs", ".keyfile", ".policy", ".report", ".gateway.app"):
        module = importlib.import_module(f"polanon{name}")
        for public in (getattr(module, one) for one in dir(module) if not one.startswith("_")):
            if not getattr(public, "__module__", "").startswith("polanon"):
                continue
            members = inspect.getmembers(public, inspect.isfunction)
            for one in [public, *(method for _, method in members)]:
                with contextlib.suppress(TypeError, ValueError):
                    found |= set(inspect.signature(one).parameters)
    return found


@pytest.mark.parametrize("page", [*READMES, "llms.txt", "docs/EXTENSION_API.md"])
def test_every_argument_a_document_names_is_one_the_library_takes(page):
    text = read(page)
    code = re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", "", text, flags=re.DOTALL))
    code += python_blocks(text)
    named = {name for one in code for name in re.findall(r"(?<![\w.<-])([a-z_]+)=(?!=)", one)}
    assert len(named) >= 15
    assert named - NOT_OURS - parameters() == set()


def test_both_readmes_have_the_same_sections_blocks_and_rows():
    def shape(page):
        """The level of each heading, with how many blocks and table rows stand under it."""
        shapes, fenced = [], False
        for line in read(page).splitlines():
            if line.startswith("```"):
                fenced = not fenced
                if fenced:
                    shapes[-1][1] += 1
            elif not fenced and re.match("#+ ", line):
                shapes.append([line.split(" ")[0], 0, 0])
            elif not fenced and line.startswith("|"):
                shapes[-1][2] += 1
        return shapes

    english, polish = map(shape, READMES)
    assert len(english) >= 30
    assert english == polish


def parser_of(main, monkeypatch):
    """The options of a command, each with the choices it takes, or None."""
    found = {}
    original = argparse._ActionsContainer.add_argument

    def spy(self, *flags, **rest):
        action = original(self, *flags, **rest)
        found.update({flag: action.choices for flag in flags if flag.startswith("--")})
        return action

    with monkeypatch.context() as spied:
        spied.setattr(argparse._ActionsContainer, "add_argument", spy)
        with pytest.raises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
            main(["--help"])
    return found


@pytest.mark.parametrize("page", READMES)
@pytest.mark.parametrize("main", [cli.main, gateway.main])
def test_the_readme_gives_every_choice_an_option_takes(page, main, monkeypatch):
    lines = read(page).splitlines()
    chosen = {flag: them for flag, them in parser_of(main, monkeypatch).items() if them}
    assert "--institutions" in chosen
    for option, choices in chosen.items():
        rows = [line for line in lines if line.startswith(f"| `{option} ")]
        assert any(all(f"`{one}`" in row for one in choices) for row in rows), option


# --- "did you mean" ---


@pytest.mark.parametrize("main", [cli.main, gateway.main])
def test_a_misspelt_option_gets_the_one_meant(main, monkeypatch, capsys):
    options = [option for option in parser_of(main, monkeypatch) if option != "--help"]
    capsys.readouterr()
    assert len(options) >= 15
    for option in options:
        for slip in (f"{option}q", option[:3] + option[4:]):
            if any(known.startswith(slip) for known in options):
                continue  # argparse takes the start of an option for the option
            with pytest.raises(SystemExit) as stopped:
                main([slip])
            told = capsys.readouterr().err.splitlines()[-1]
            assert stopped.value.code == 2
            assert told.endswith(f"unrecognized arguments: {slip}; did you mean {option}?")


def test_an_option_like_no_other_gets_no_guess(capsys):
    for arguments, end in (
        (["--zzz"], "unrecognized arguments: --zzz"),
        (["--save_key=a.key", "x"], "--save_key=a.key; did you mean --save-key?"),
        (["--maping", "--maping"], "--maping --maping; did you mean --mapping?"),
    ):
        with pytest.raises(SystemExit):
            cli.main(arguments)
        assert capsys.readouterr().err.splitlines()[-1].endswith(end)


@pytest.mark.parametrize(
    ("slip", "meant"), [("EMIAL", "EMAIL"), ("telefony", "TELEFON"), ("PERSONS", "PERSON")]
)
def test_a_misspelt_type_gets_the_one_meant(slip, meant, capsys):
    asked = f". Did you mean {meant}? The types, with their tokens' labels, are PERSON (OSOBA), "
    with pytest.raises(ValueError, match="is no entity type") as named:
        entity_type_named(slip)
    assert str(named.value).startswith(f"{slip!r} is no entity type{asked}")
    with pytest.raises(ValueError, match="nothing would be masked") as listed:
        enabled_entities(slip)
    assert asked in str(listed.value)
    for main in (cli.main, gateway.main):
        with pytest.raises(SystemExit):
            main(["--skip", slip])
        assert asked in capsys.readouterr().err


def test_a_type_like_no_other_gets_the_list_alone():
    with pytest.raises(ValueError, match="'QQQ' is no entity type; the types, with") as caught:
        entity_type_named("QQQ")
    assert all(entity in str(caught.value) for entity in ENTITY_TYPES)


def test_python_names_the_public_name_meant():
    """The package loads its names lazily, which must not cost the reader Python's own advice."""
    environment = os.environ | {"PYTHONPATH": os.pathsep.join(sys.path)}
    for code, meant in (
        ("import polanon; polanon.Anonimizer", "Anonymizer"),
        ("from polanon import MaskTurn", "MaskedTurn"),
    ):
        done = subprocess.run(  # noqa: S603 - the line above
            [sys.executable, "-c", code], capture_output=True, text=True, env=environment
        )
        # Python 3.11 has the advice for an attribute, not for an import.
        if sys.version_info >= (3, 12) or "import polanon;" in code:
            assert f"Did you mean: '{meant}'?" in done.stderr
