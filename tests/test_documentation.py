"""What the documentation promises is what the code does: options, types, examples and errors.

Each reference table is compared with the parser or the taxonomy it describes, and each example is
run as written, so a new option or type without a line in both READMEs fails here.
"""

import argparse
import asyncio
import builtins
import contextlib
import io
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import polanon
from polanon import (
    DEFAULT_ENABLED,
    ENTITY_TYPES,
    Allowlist,
    Anonymizer,
    DenylistGuard,
    Guard,
    InMemoryMappingStore,
    Judge,
    JudgeError,
    JudgeFinding,
    MaskingUnavailableError,
    MockJudge,
    Pseudonyms,
    RegexGuard,
    Span,
    default_guards,
    leaked_tokens,
    mask_known_values,
    stored_mapping,
)
from polanon import __main__ as cli
from polanon.docs import UnsupportedFileError, extract_text, mask_file, mask_files
from polanon.gateway import __main__ as gateway
from polanon.policy import enabled_entities

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmarks"))

import run as bench  # noqa: E402

TEXT = "Jan Kowalski, PESEL 50810112354"
SECTIONS = {
    "README.md": {
        "start": "## Quick start",
        "cli": "### Every option",
        "gateway": "### Every option of the gateway",
        "types": "### Every type",
    },
    "README.pl.md": {
        "start": "## Szybki start",
        "cli": "### Wszystkie opcje",
        "gateway": "### Wszystkie opcje bramki",
        "types": "### Wszystkie typy",
    },
}
READMES = pytest.mark.parametrize("name", sorted(SECTIONS))


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def section(name, key):
    """One section, up to the next heading of its level or above."""
    heading = SECTIONS[name][key]
    text = read(name).split(f"\n{heading}\n", 1)[1]
    level = heading.split(" ")[0]
    return re.split(rf"^#{{2,{len(level)}}} ", text, maxsplit=1, flags=re.MULTILINE)[0]


def rows(text):
    """The cells of every row of the tables, without the backticks around a whole cell."""
    lines = [line for line in text.splitlines() if line.startswith("| ")]
    return [[cell.strip().strip("`") for cell in line.strip("| ").split(" | ")] for line in lines]


def blocks(text, language):
    return re.findall(rf"^```{language}\n(.*?)^```", text, re.MULTILINE | re.DOTALL)


def run(code):
    """What a block of Python prints."""
    shown = io.StringIO()
    with contextlib.redirect_stdout(shown):
        exec(compile(code, "documentation", "exec"), {"__name__": "__main__"})  # noqa: S102
    return shown.getvalue()


def options_of(main, monkeypatch):
    """Every long option of a command with its default, as its parser declares them."""
    found = {}
    original = argparse._ActionsContainer.add_argument

    def spy(self, *flags, **rest):
        action = original(self, *flags, **rest)
        found.update({f: action.default for f in flags if f.startswith("--")})
        return action

    monkeypatch.setattr(argparse._ActionsContainer, "add_argument", spy)
    with pytest.raises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
        main(["--help"])
    return found


@READMES
def test_the_readme_lists_every_option_of_the_command(name, monkeypatch):
    listed = {row[0].split(" ")[0] for row in rows(section(name, "cli"))[1:]} - {"TEXT"}
    assert listed == set(options_of(cli.main, monkeypatch)) | {"--help"}


@READMES
def test_the_readme_lists_every_option_of_the_gateway_with_its_default(name, monkeypatch):
    tables = rows(section(name, "gateway"))
    listed = {row[0].split(" ")[0]: row[1] for row in tables if row[0].startswith("--")}
    options = options_of(gateway.main, monkeypatch)
    options.pop("--help", None)
    assert set(listed) == set(options)
    for option, default in options.items():
        if default is None or default == []:
            # argparse knows no default here; the gateway looks FastPDN up in the cache itself.
            wanted = {"none", "brak", "~/.cache/polanon/fastpdn"}
        elif default is False:
            wanted = {"off", "wyłączone"}
        else:
            wanted = {str(default), f"{default:g}" if isinstance(default, float) else ""}
        assert listed[option] in wanted, option


@READMES
def test_the_readme_lists_every_variable_the_gateway_reads(name):
    listed = {row[0] for row in rows(section(name, "gateway")) if row[0].startswith("POLANON_")}
    assert listed == set(re.findall(r"POLANON_\w+(?=  )", gateway.__doc__))


@READMES
def test_the_readme_lists_every_type_with_its_token(name):
    listed = [(row[0], row[1]) for row in rows(section(name, "types"))[1:]]
    assert listed == [(entity, f"<{label}_1>") for entity, label in ENTITY_TYPES.items()]
    assert set(ENTITY_TYPES) - DEFAULT_ENABLED == {"DATE", "BUSINESS_DOCUMENT"}


@READMES
def test_the_quick_start_prints_what_it_shows(name, capfd):
    start = section(name, "start")
    code = blocks(start, "python")[0]
    shown = [line[2:] for line in re.findall(r"^print.*\n(# .*)$", code, re.MULTILINE)]
    assert len(shown) == 3
    assert run(code).splitlines() == shown
    command, expected = blocks(start, "console")[0].split("\n", 1)
    assert command == f'$ polanon "{TEXT}"'
    assert cli.main([TEXT]) == 0
    captured = capfd.readouterr()
    assert captured.out + captured.err == expected
    assert offline_example() == blocks(start, "text")[0]


@READMES
def test_the_one_call_example_prints_what_it_shows(name):
    code = blocks(section(name, "start"), "python")[1]
    assert "import mask, restore" in code
    shown = [line[2:] for line in re.findall(r"^print.*\n(# .*)$", code, re.MULTILINE)]
    assert len(shown) == 3
    assert run(code).splitlines() == shown


def offline_example():
    return example("tools_offline.py")


def example(script):
    """What an example prints, run on its own as the README says to."""
    command = [sys.executable, str(ROOT / "examples" / script)]
    done = subprocess.run(  # noqa: S603 - the repository's own example
        command,
        capture_output=True,
        check=True,
        cwd=ROOT,
        env=os.environ | {"PYTHONIOENCODING": "utf-8", "PYTHONPATH": os.pathsep.join(sys.path)},
    )
    return done.stdout.decode("utf-8").replace("\r\n", "\n")


def test_the_model_of_the_offline_example_sees_tokens_only():
    received, reader = offline_example().split("What the reader gets:")
    for value in ("Kowalsk", "50810112354", "Nowak", "example.com"):
        assert value not in received
    assert "Janie Kowalski" in reader
    assert "<" not in reader


def test_the_example_of_a_guard_prints_what_the_document_shows():
    text = read("docs/EXTENSION_API.md").split("## Extending polanon in Python", 1)[1]
    assert run(blocks(text, "python")[0]) == blocks(text, "text")[0]


def test_the_gateway_masks_with_an_anonymizer_of_your_own():
    """What the document says of ``Gateway(anonymizer, GatewayConfig(...))``."""
    httpx = pytest.importorskip("httpx")
    from polanon.gateway.app import Gateway, GatewayConfig

    class Badge(Guard):
        name = "badge"
        entity_types = frozenset({"IDENTYFIKATOR"})

        def detect(self, text, enabled):
            return [Span(m.start(), m.end(), "IDENTYFIKATOR") for m in re.finditer("B-77", text)]

    app = Gateway(Anonymizer([Badge()]), GatewayConfig())

    async def mask():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            return await client.post("/polanon/mask", json={"text": "Wejście B-77"})

    assert asyncio.run(mask()).json()["text"] == "Wejście <IDENTYFIKATOR_1>"


def test_a_guards_own_error_comes_through_and_a_document_refuses(tmp_path):
    class Broken(Returns):
        def detect(self, text, enabled):
            raise KeyError("own")

    broken = Anonymizer([Broken(None)])
    with pytest.raises(KeyError):
        broken.anonymize_sync(TEXT)
    with pytest.raises(KeyError):
        asyncio.run(broken.anonymize(TEXT))
    with pytest.raises(MaskingUnavailableError):
        broken.mask_chunks([TEXT])
    source = tmp_path / "notatka.txt"
    source.write_text(TEXT, encoding="utf-8")
    with pytest.raises(MaskingUnavailableError):
        mask_file(source, tmp_path / "kopia.txt", broken)
    assert not (tmp_path / "kopia.txt").exists()


def test_llms_txt_names_every_type_and_only_what_exists():
    text = read("llms.txt")
    types = text.split("## Entity types", 1)[1].split("\n## ", 1)[0]
    for entity, label in ENTITY_TYPES.items():
        assert (f"`{entity}`" if entity == label else f"`{entity}` ({label})") in types
    for error in re.findall(r"`(\w+Error)`", text):
        modules = (polanon, sys.modules["polanon.docs"], sys.modules["polanon.keyfile"])
        builtin = error in vars(builtins)
        assert builtin or any(hasattr(module, error) for module in modules), error
    for path in re.findall(r"boromat/polanon/main/([\w./-]+)", text):
        assert (ROOT / path).is_file(), path


class Returns(Guard):
    """A guard that returns what it is given."""

    name = "mine"

    def __init__(self, value):
        self.value = value

    def detect(self, text, enabled):
        return self.value


class Declares(Returns):
    """A guard that finds nothing and declares the types it is given."""

    def __init__(self, entity_types):
        super().__init__([])
        self.entity_types = entity_types


class Async(Guard):
    name = "async"

    async def detect(self, text, enabled):
        return []


class Finds(Judge):
    """A judge whose review gives what it is given."""

    name = "mine"

    def __init__(self, value):
        self.value = value

    async def review(self, masked_text):
        return self.value


def judged(findings):
    """What a text gives with such a judge, where a judge that fails would be passed over."""
    return asyncio.run(rules(judge=Finds(findings)).anonymize(TEXT))


def indexer():
    return rules(pseudonyms=Pseudonyms(os.urandom(32)))


def rules(**settings):
    return Anonymizer(default_guards(with_ner=False), **settings)


def result():
    return rules().anonymize_sync(TEXT)


@pytest.mark.parametrize(
    ("slip", "error", "advice"),
    [
        (lambda: Anonymizer(default_guards), TypeError, "default_guards()"),
        (lambda: Anonymizer(RegexGuard()), TypeError, "[RegexGuard(...)]"),
        (lambda: Anonymizer([RegexGuard]), TypeError, "RegexGuard()"),
        (lambda: Anonymizer(["PESEL"]), TypeError, "default_guards()"),
        (lambda: rules(enabled="PESEL"), ValueError, "{'PESEL'}"),
        (lambda: rules(enabled={"PERSONS"}), ValueError, "'PERSON' for 'PERSONS'"),
        (lambda: rules(enabled={"osoba"}), ValueError, "'PERSON' for 'osoba'"),
        (lambda: rules(judge_fallback="stop"), ValueError, "'send_stage1' or 'block'"),
        (lambda: rules(allowlist="ZUS"), TypeError, "[name]"),
        (lambda: rules(allowlist=7), TypeError, "Allowlist([...])"),
        (lambda: rules(enabled={1}), TypeError, "'PESEL'"),
        (lambda: rules(judge=MockJudge), TypeError, "MockJudge(...)"),
        (lambda: rules(judge="ollama"), TypeError, "OllamaJudge()"),
        (lambda: Anonymizer([Declares("KOD")]), TypeError, "frozenset({'KOD'})"),
        (lambda: rules(pseudonyms=b"k" * 32), TypeError, "Pseudonyms(key)"),
        (lambda: Allowlist("ZUS"), TypeError, "[name]"),
        (lambda: DenylistGuard("Zorza"), TypeError, "[term]"),
        (lambda: Pseudonyms("ab" * 32), TypeError, "bytes.fromhex"),
        (lambda: rules().anonymize_sync(TEXT.encode()), TypeError, "decode"),
        (lambda: rules().anonymize_sync({"a": TEXT}), TypeError, "mask_data"),
        (lambda: asyncio.run(rules().anonymize(None)), TypeError, "NoneType"),
        (lambda: rules().anonymize_sync(TEXT, result()), TypeError, "result.mapping"),
        (lambda: rules().anonymize_sync(TEXT, "{}"), TypeError, "json.loads"),
        (lambda: Anonymizer.restore("<OSOBA_1>", result()), TypeError, "result.mapping"),
        (lambda: Anonymizer.restore(result(), {}), TypeError, "result.anonymized"),
        (lambda: Anonymizer.stream_restorer(result()), TypeError, "result.mapping"),
        (lambda: rules().sweep(TEXT, result()), TypeError, "result.mapping"),
        (lambda: leaked_tokens(TEXT, result()), TypeError, "result.mapping"),
        (lambda: mask_known_values(TEXT, result()), TypeError, "result.mapping"),
        (lambda: rules().turn().mask_messages({"role": "user"}), TypeError, "[message]"),
        (lambda: Anonymizer([Returns(None)]).anonymize_sync(TEXT), TypeError, "'mine'"),
        (lambda: Anonymizer([Returns(7)]).anonymize_sync(TEXT), TypeError, "[] for none"),
        (lambda: Anonymizer([Returns([(0, 3, "PESEL")])]).anonymize_sync(TEXT), TypeError, "Span("),
        (lambda: Anonymizer([Async()]).anonymize_sync(TEXT), TypeError, "plain def"),
        (lambda: judged(None), TypeError, "[] for none"),
        (lambda: judged(["Kowalski"]), TypeError, "JudgeFinding("),
        (lambda: rules().anonymize_sync(Path("Kowalski.txt")), TypeError, "extract_text(path)"),
        (lambda: rules().turn().restore(None), TypeError, "NoneType"),
        (lambda: Anonymizer.stream_restorer({}).feed(None), TypeError, "skip a chunk"),
        (lambda: enabled_entities(["PESEL"]), TypeError, "Anonymizer(enabled=...)"),
        (lambda: enabled_entities(None), TypeError, "'PESEL, NIP'"),
        (lambda: indexer().index_chunks([TEXT], {}), TypeError, "InMemoryMappingStore()"),
        (lambda: indexer().index_chunks([TEXT], InMemoryMappingStore), TypeError, "not the class"),
        (lambda: indexer().mask_query(TEXT, None), TypeError, "get(tokens)"),
        (lambda: stored_mapping({}, "<OSOBA_1>"), TypeError, "InMemoryMappingStore()"),
        (lambda: mask_files("Kowalski.txt", "kopie", rules()), TypeError, "[path]"),
        (lambda: mask_file("Kowalski.txt", "k.txt", Anonymizer), TypeError, "not the class"),
        (lambda: mask_file("Kowalski.txt", "k.txt", {}), TypeError, "Anonymizer(default_guards())"),
        (lambda: mask_file("Kowalski.txt", "kopia", rules()), ValueError, "end the copy's name"),
        (lambda: mask_file("Kowalski.txt", ".", rules()), ValueError, "mask_files"),
        (
            lambda: Anonymizer([Returns(None)]).turn().mask(TEXT),
            MaskingUnavailableError,
            "anonymize_sync",
        ),
    ],
)
def test_an_error_says_what_to_do_and_quotes_no_value(slip, error, advice):
    with pytest.raises(error) as caught:
        slip()
    message = str(caught.value)
    assert advice in message
    assert "Kowalski" not in message
    assert "50810112354" not in message
    assert "Zorza" not in message


def test_what_worked_before_the_checks_works_still():
    """Any iterable of spans or findings, and a store that is a dict of its own kind."""

    class Yields(Guard):
        name = "yields"

        def detect(self, text, enabled):
            yield Span(0, 3, "PERSON")

    class Table(dict):
        def get(self, tokens):
            return {token: self[token] for token in tokens if token in self}

        def add(self, entries):
            held = self.get(entries)
            self.update({token: entry for token, entry in entries.items() if token not in held})
            return held

    assert Anonymizer([Yields()]).anonymize_sync("Jan je").anonymized == "<OSOBA_1> je"
    assert judged(iter([JudgeFinding("PESEL", "OTHER")])).judge_hits == 1
    table = Table()
    masked = indexer().index_chunks([TEXT], table).texts[0]
    assert Anonymizer.restore(masked, stored_mapping(table, masked)) == TEXT


def test_a_copy_for_a_directory_that_is_not_there_names_the_directory(tmp_path):
    source = tmp_path / "notatka.txt"
    source.write_text(TEXT, encoding="utf-8")
    with pytest.raises(FileNotFoundError) as caught:
        mask_file(source, tmp_path / "nie ma" / "kopia.txt", rules())
    assert caught.value.filename == str(tmp_path / "nie ma")


def test_the_gateway_says_what_it_is_built_from():
    pytest.importorskip("httpx")
    from polanon.gateway.app import Gateway, GatewayConfig

    with pytest.raises(TypeError, match=r"Anonymizer\(default_guards\(\)\)"):
        Gateway(default_guards(with_ner=False), GatewayConfig())
    with pytest.raises(TypeError, match=r"GatewayConfig\(upstream=\.\.\.\)"):
        Gateway(rules(), "https://api.example.com/v1")


#: The rows of polanon and of Presidio in the table of benchmarks/README.md, values masked whole.
LEAD = re.compile(
    r"^\| polanon, guards \+ `pl_core_news_md` \| \*\*(\d,\d{3}) "
    r".*?^\| Presidio [^|]*\| (\d,\d{3}) \(",
    re.MULTILINE | re.DOTALL,
)


def test_the_lead_over_presidio_is_the_one_the_table_gives():
    """The values masked whole on OpenPII, of 5,255, as benchmarks/README.md lists them."""
    page = read("benchmarks/README.md")
    ours, theirs = LEAD.search(page).groups()
    points = round((int(ours.replace(",", "")) - int(theirs.replace(",", ""))) / 5255 * 100)
    words = {
        5: ("five", "pięciu"),
        6: ("six", "sześciu"),
        7: ("seven", "siedmiu"),
        8: ("eight", "ośmiu"),
        9: ("nine", "dziewięciu"),
        10: ("ten", "dziesięciu"),
    }[points]
    assert f"narrows to {words[0]} points" in " ".join(read("README.md").split())
    assert f"maleje tam do {words[1]} punktów" in " ".join(read("README.pl.md").split())


@READMES
def test_the_share_the_rules_mask_is_the_one_the_benchmark_gives(name):
    """The README still said 93% when the benchmark printed 96%."""
    totals, _, _ = bench.run(bench.guards_for(with_ner=False, spacy_model=""))
    masked = sum(score.masked for score in totals.values())
    share = round(masked / sum(score.gold for score in totals.values()) * 100)
    page = " ".join(read(name).split())
    if name == "README.md":
        assert f"{share}% with rules alone" in page
        assert f"the rules alone fully mask {share}% of the values" in page
    else:
        assert f"{share}% przy samych regułach" in page
        assert f"same reguły maskują w całości {share}% wartości" in page
    assert f"/ 190 ({share}%)" in read("benchmarks/README.md")


@READMES
def test_the_readme_names_every_type_hint_for_an_argument(name):
    page = " ".join(read(name).split())
    for hint in ("Mode", "Institutions", "UnknownBlocks", "JudgeFallback"):
        assert hasattr(polanon, hint)
        assert f"`{hint}`" in page


def test_the_model_of_the_office_example_sees_tokens_only():
    pytest.importorskip("docx")
    pytest.importorskip("openpyxl")
    received, reader = example("office_offline.py").split("What the reader gets:")
    for value in ("Kowalsk", "50810112354", "Nowak", "example.com"):
        assert value not in received
    # One person in both files: the full name in the contract, the surname alone in the workbook.
    assert "Umowę zawarto z: <OSOBA_1>, PESEL <PESEL_1>." in received
    assert "<OSOBA_1:nazwisko>\t<PESEL_1>\t600\t600" in received
    assert "Jan Kowalski (PESEL 50810112354)" in reader


@pytest.mark.parametrize(
    ("mapping", "advice"),
    [
        ({"Jan Kowalski": "<OSOBA_1>"}, "the wrong way round"),
        ({"Lis": "<OSOBA_1:nazwisko:celownik>"}, "the wrong way round"),
        ({"OSOBA_1": "Jan Kowalski"}, "missing the brackets"),
    ],
)
def test_a_mapping_that_restores_nothing_gets_a_warning_on_the_callers_line(mapping, advice):
    anonymizer = rules()
    calls = (
        lambda: polanon.restore("<OSOBA_1>", mapping),
        lambda: anonymizer.anonymize_sync("Dzień dobry", mapping),
        lambda: asyncio.run(anonymizer.anonymize("Dzień dobry", mapping)),
        lambda: anonymizer.turn(mapping=mapping),
        lambda: Anonymizer.stream_restorer(mapping),
        lambda: leaked_tokens("Dzień dobry", mapping),
    )
    for call in calls:
        with pytest.warns(UserWarning, match=advice) as told:
            call()
        assert {Path(warning.filename).name for warning in told} == {Path(__file__).name}
        for warning in told:
            assert "Kowalski" not in str(warning.message)
            assert "Lis" not in str(warning.message)


def test_a_mapping_that_works_gets_no_warning(recwarn):
    for mapping in (
        {},
        {"<OSOBA_1>": "Jan Kowalski"},
        {"<OSOBA_1>": "<OSOBA_1>"},  # a placeholder of the user's own stands for itself
        {"<OSOBA_1:nazwisko>": "Kowalski"},
        {"klucz": "wartość"},  # nothing tells what was meant
    ):
        polanon.restore("Dzień dobry <OSOBA_1>", mapping)
        polanon.mask("Dzień dobry", mapping, with_ner=False)
    assert not [str(warning.message) for warning in recwarn]


@pytest.mark.parametrize("fallback", ["send_stage1", "block"])
def test_a_judge_with_a_plain_review_says_to_write_it_as_async(fallback, caplog):
    class Plain(Judge):
        name = "plain"

        def review(self, masked_text):
            return [JudgeFinding("PESEL", "OTHER", masked_text)]

    judged = rules(judge=Plain(), judge_fallback=fallback)
    if fallback == "block":
        with pytest.raises(JudgeError, match="write it as async def review") as raised:
            asyncio.run(judged.anonymize(TEXT))
        told = str(raised.value)
    else:
        masked = asyncio.run(judged.anonymize(TEXT))
        assert masked.judge_failed
        assert masked.anonymized == "<OSOBA_1>, PESEL <PESEL_1>"
        told = caplog.text
    assert "'plain' failed" in told
    assert "async def review" in told
    assert "<PESEL_1>" not in told


#: What a test that needs a package skips without, where the package is not named in an extra.
BROUGHT_BY = {
    "docx": "python-docx",
    "PIL": "pillow",
    "haystack": "haystack-ai",
    "numpy": "spacy",
    "pl_core_news_md": "spacy",  # installed by the next line of the setup
    "yaml": "pre-commit",
    "httpx2": "anthropic",
}


def test_contributing_says_what_to_install_for_every_test_that_is_skipped():
    """Each ``importorskip`` is met by the first install or by a row of the table."""
    page = read("CONTRIBUTING.md")
    extras = tomllib.loads(read("pyproject.toml"))["project"]["optional-dependencies"]

    def installs(command):
        """The packages a ``pip install`` brings: those of its extras, and those it names."""
        named = re.search(r"\[([\w,]+)\]", command)
        wanted = [
            need for extra in (named[1].split(",") if named else ()) for need in extras[extra]
        ]
        wanted += [word for word in command.split()[2:] if re.fullmatch(r"[\w-]+", word)]
        return {re.match(r"[\w-]+", need)[0] for need in wanted}

    first = installs(re.search(r"^pip install .*$", page, re.MULTILINE)[0])
    table = [row[1].strip("`") for row in rows(page) if row[1].startswith("pip install")]
    offered = first.union(*map(installs, table))
    skipped = set()
    for path in (ROOT / "tests").glob("*.py"):
        for call in re.findall(r"importorskip\((.*?)\)", path.read_text(encoding="utf-8")):
            skipped |= {name.split(".")[0] for name in re.findall(r"^\"([\w.]+)\"", call)}
    assert {"docx", "openpyxl", "pypdf", "uvicorn", "haystack", "onnxruntime"} <= skipped
    needed = {name: BROUGHT_BY.get(name, name) for name in skipped}
    assert {name for name, package in needed.items() if package not in offered} == set()
    everything = installs(re.findall(r"^pip install .*$", page, re.MULTILINE)[1])
    assert offered <= everything
    assert "Node.js" in page
    assert "tesseract-ocr-pol" in page


def test_the_refusing_example_sends_nothing_and_holds_a_doubtful_answer():
    first, down, invented = example("refusal_offline.py").split(":\n  sent: ")[1:]
    assert "shown:" in first
    assert "Kowalski" not in first.splitlines()[0]
    assert down.splitlines()[0].strip() == "nothing"
    assert "shown:" not in down + invented
    assert "held:" in invented


def test_a_command_without_its_model_names_an_option_not_a_call(capsys, tmp_path):
    assert cli.main(["--ner", "--spacy-model", "pl_brak", TEXT]) == cli.MISSING_MODEL
    told = capsys.readouterr().err
    assert "spacy download pl_brak; or leave out --ner" in told
    assert "default_guards" not in told
    options = ["--arbiter", "--fastpdn-dir", str(tmp_path / "brak")]
    if polanon.ner_available():
        assert gateway.main(options, environ={}) == gateway.BAD_SETTING
        told = capsys.readouterr().err
        assert "or leave out --arbiter" in told
        assert "default_guards" not in told


def test_a_file_error_keeps_its_code_and_says_what_to_do(tmp_path):
    path = tmp_path / "umowa.docx"
    path.write_text("to nie jest DOCX", encoding="utf-8")
    pytest.importorskip("docx")
    with pytest.raises(UnsupportedFileError) as caught:
        extract_text(path)
    error = caught.value
    assert str(error) == error.reason == "unreadable"
    assert "save it again" in error.hint
    assert error.__notes__ == [error.hint]


@pytest.mark.parametrize(
    ("failure", "advice"),
    [(401, "api_key"), (404, "base_url"), (500, "log"), ("connect", "base_url")],
)
def test_a_judge_that_fails_says_what_to_check_and_not_its_address(failure, advice):
    httpx = pytest.importorskip("httpx")
    from polanon import JudgeError
    from polanon.judge import RemoteJudge

    def answer(request):
        if failure == "connect":
            raise httpx.ConnectError("no route to host.test with klucz-testowy")
        return httpx.Response(failure)

    async def review():
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
            judge = RemoteJudge("http://host.test/v1", "klucz-testowy", "m", client=client)
            await judge.review("<OSOBA_1>")

    with pytest.raises(JudgeError) as caught:
        asyncio.run(review())
    assert advice in str(caught.value)
    assert "klucz-testowy" not in str(caught.value)
    assert "host.test" not in str(caught.value)


@pytest.mark.parametrize("name", ["README.md", "README.pl.md"])
def test_a_link_of_the_readme_works_on_pypi_too(name):
    """PyPI shows README.md with no repository around it, so a relative link leads nowhere there."""
    page = (ROOT / name).read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)\s]+)\)", page) + re.findall(r'(?:src|href)="([^"]+)"', page)
    assert len(links) > 50
    assert [link for link in links if not link.startswith(("https://", "#", "mailto:"))] == []
