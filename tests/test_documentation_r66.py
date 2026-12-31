"""R66: the example with the network shut, options that did nothing, and the READMEs' first aid."""

import importlib.util
import json
import os
import re
import runpy
import socket
import sys
from pathlib import Path

import pytest

from polanon import (
    DEFAULT_ENABLED,
    WELL_KNOWN_NAMES,
    Anonymizer,
    MockJudge,
    NerModelUnavailableError,
    default_guards,
)
from polanon import __main__ as cli
from polanon.gateway import __main__ as gateway

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "examples" / "mask_file_offline.py"
TEXT = "Jan Kowalski, PESEL 50810112354, prosi o raty.\n"


@pytest.fixture
def example():
    spec = importlib.util.spec_from_file_location("mask_file_offline", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def start(monkeypatch, *arguments):
    monkeypatch.setattr(sys, "argv", [SCRIPT.name, *map(str, arguments)])
    runpy.run_path(str(SCRIPT), run_name="__main__")


# --- examples/mask_file_offline.py ---


def test_the_example_masks_a_file_of_the_readers_and_prints_no_value(tmp_path, monkeypatch, capsys):
    source, copy = tmp_path / "pismo.txt", tmp_path / "masked.txt"
    source.write_text(TEXT, encoding="utf-8")
    start(monkeypatch, source, copy)
    said = capsys.readouterr().out
    assert copy.read_text(encoding="utf-8") == "<OSOBA_1>, PESEL <PESEL_1>, prosi o raty.\n"
    assert "PERSON: 1\nPESEL: 1\n" in said
    assert "Kowalski" not in said
    assert "50810112354" not in said
    kept = tmp_path / "masked.txt.mapping.json"
    if os.name == "posix":
        assert kept.stat().st_mode & 0o777 == 0o600
    # The command it prints restores the copy.
    assert f"polanon --restore --mapping {kept} --file" in said
    assert cli.main(["--restore", "--mapping", str(kept), "--file", str(copy)]) == 0
    assert capsys.readouterr().out.strip() == TEXT.strip()


def test_the_example_writes_over_nothing(tmp_path, monkeypatch):
    source, copy = tmp_path / "pismo.txt", tmp_path / "masked.txt"
    source.write_text(TEXT, encoding="utf-8")
    copy.write_text("mine", encoding="utf-8")
    with pytest.raises(SystemExit, match="is there already"):
        start(monkeypatch, source, copy)
    assert copy.read_text(encoding="utf-8") == "mine"
    assert not (tmp_path / "masked.txt.mapping.json").exists()


def test_the_example_deletes_a_copy_that_leaks(tmp_path, monkeypatch, example):
    source, copy = tmp_path / "pismo.txt", tmp_path / "masked.txt"
    source.write_text(TEXT, encoding="utf-8")
    monkeypatch.setattr(example, "extract_text", lambda path, max_chars: TEXT)
    with pytest.raises(SystemExit) as refused:
        example.mask_and_check(source, copy)
    assert "<PESEL_1>" in str(refused.value)
    assert "50810112354" not in str(refused.value)
    assert list(tmp_path.iterdir()) == [source]


def test_the_example_shuts_the_network_and_opens_it_again(example):
    before = socket.socket.connect, socket.getaddrinfo
    with example.no_network():
        for attempt in (
            lambda: socket.create_connection(("127.0.0.1", 9)),
            lambda: socket.socket().connect(("127.0.0.1", 9)),
            lambda: socket.socket(type=socket.SOCK_DGRAM).sendto(b"x", ("127.0.0.1", 9)),
        ):
            with pytest.raises(ConnectionRefusedError, match="works without the network"):
                attempt()
    assert (socket.socket.connect, socket.getaddrinfo) == before


# --- options that did nothing, and limits that are none ---


def test_a_model_named_without_ner_is_refused(capsys):
    """It masked with the rules alone and ended with 0, though a model was named."""
    with pytest.raises(SystemExit) as refused:
        cli.main(["--spacy-model", "pl_core_news_lg", TEXT])
    assert refused.value.code == 2
    said = capsys.readouterr()
    assert "--spacy-model needs --ner" in said.err
    assert said.out == ""


@pytest.mark.parametrize(
    ("options", "model"), [([], "pl_core_news_md"), (["--spacy-model", "pl_brak"], "pl_brak")]
)
def test_ner_loads_the_model_named_or_the_default(options, model, monkeypatch):
    asked = []

    def guards(**settings):
        asked.append(settings["spacy_model"])
        return default_guards(with_ner=False)

    monkeypatch.setattr(cli, "default_guards", guards)
    assert cli.main(["--ner", *options, TEXT]) == 0
    assert asked == [model]


def test_the_directory_of_fastpdn_without_the_arbiter_is_refused(tmp_path, capsys):
    pytest.importorskip("httpx")
    served = []
    argv = ["--rules-only", "--fastpdn-dir", str(tmp_path)]
    status = gateway.main(argv, environ={}, serve=lambda *call: served.append(call))
    assert (status, served) == (gateway.BAD_SETTING, [])
    assert "add --arbiter" in capsys.readouterr().err


@pytest.mark.parametrize(
    "option", ["--max-body-mb", "--max-calls", "--request-timeout", "--timeout"]
)
@pytest.mark.parametrize("value", ["0", "-1", "nan", "dużo"])
def test_a_limit_that_is_none_is_told_by_its_option(option, value, capsys):
    with pytest.raises(SystemExit) as refused:
        gateway.main(["--rules-only", f"{option}={value}"], environ={}, serve=lambda *call: None)
    assert refused.value.code == gateway.BAD_SETTING
    assert re.search(
        rf"argument {option}: '{value}' is no (limit|time): give", capsys.readouterr().err
    )


@pytest.mark.parametrize("field", ["max_calls", "max_body", "request_timeout"])
def test_a_limit_of_the_configuration_is_told_by_its_name(field):
    pytest.importorskip("httpx")
    from polanon.gateway.app import GatewayConfig

    with pytest.raises(ValueError, match=rf"^{field} is more than zero.*, not 0$"):
        GatewayConfig(**{field: 0})


@pytest.mark.parametrize("main", [cli.main, gateway.main])
@pytest.mark.parametrize("page", ["README.md", "README.pl.md"])
def test_the_readme_writes_an_options_value_as_the_help_does(page, main, capsys):
    """`--timeout SECONDS` in the table, where the help said `--timeout TIMEOUT`."""
    with pytest.raises(SystemExit):
        main(["--help"])
    lines = re.findall(
        r"^  (?:-\w, )?(--[\w-]+)(?: ([A-Z]+))?(?=\s|$)", capsys.readouterr().out, re.M
    )
    named = {option: value for option, value in lines if value}
    assert len(named) >= 8
    table = (ROOT / page).read_text(encoding="utf-8")
    for option, value in named.items():
        assert f"| `{option} {value}` |" in table, option


# --- the table of what a new user meets first ---


@pytest.mark.parametrize(
    ("page", "heading"),
    [
        ("README.md", "### When it does not do what you expect"),
        ("README.pl.md", "### Gdy działa inaczej, niż oczekujesz"),
    ],
)
def test_the_first_aid_of_the_readme_works(page, heading, monkeypatch):
    table = (ROOT / page).read_text(encoding="utf-8").split(heading, 1)[1].split("\n## ", 1)[0]
    rules = default_guards(with_ner=False)

    def masked(text, guards=rules, mapping=None, **settings):
        return Anonymizer(guards, **settings).anonymize_sync(text, mapping)

    assert 'denylist=["Zorza"]' in table
    assert masked("Projekt Zorza").anonymized == "Projekt Zorza"
    denied = default_guards(denylist=["Zorza"], with_ner=False)
    assert masked("Projekt Zorza", denied).anonymized == "Projekt <FIRMA_1>"

    assert "`NerModelUnavailableError`" in table
    assert "`with_ner=False`" in table
    with monkeypatch.context() as bare:
        bare.setattr("importlib.util.find_spec", lambda name: None)
        with pytest.raises(NerModelUnavailableError) as missing:
            default_guards()
    assert "pip install" in str(missing.value)
    assert "spacy download" in str(missing.value)

    assert "allowlist=WELL_KNOWN_NAMES" in table
    listed = default_guards(denylist=[], with_ner=False)
    assert Anonymizer(listed, allowlist=WELL_KNOWN_NAMES).allowlist.allows("Facebook")

    assert 'enabled=DEFAULT_ENABLED \\| {"DATE"}' in table
    dated = "Termin 12.03.2024, ur. 14.05.1985"
    assert masked(dated).anonymized == "Termin 12.03.2024, ur. <DATA_URODZENIA_1>"
    assert "2024" not in masked(dated, enabled=DEFAULT_ENABLED | {"DATE"}).anonymized

    assert "`<OSOBA_2>`" in table
    assert "`result.mapping`" in table
    first = masked("Pisze Jan Kowalski.")
    assert masked("Pisze Anna Nowak.").anonymized == first.anonymized  # two people, one token
    second = masked("Pisze Anna Nowak.", mapping=first.mapping)
    assert second.anonymized == "Pisze <OSOBA_2>."
    assert Anonymizer.restore("<OSOBA_2>", first.mapping) == "<OSOBA_2>"
    assert Anonymizer.restore("<OSOBA_2>", second.mapping) == "Anna Nowak"
    assert Anonymizer(rules).sweep("<OSOBA_2>", first.mapping).unknown_tokens

    assert "`await anonymizer.anonymize(text)`" in table
    with pytest.raises(RuntimeError, match="await"):
        masked("Pisze Jan Kowalski.", judge=MockJudge())
    for option in ("--ner", "--drop-unsupported", "--upstream"):
        assert f"`{option}`" in table


def test_the_mapping_the_example_keeps_is_plain_json(tmp_path, example):
    source = tmp_path / "pismo.txt"
    source.write_text(TEXT, encoding="utf-8")
    result, kept = example.mask_and_check(source, tmp_path / "masked.txt")
    assert json.loads(kept.read_text(encoding="utf-8")) == result.mapping
