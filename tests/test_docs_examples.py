"""Every example of the documentation runs, and prints what it shows.

Each fenced block of the READMEs, llms.txt and docs/ is a test of its own, so a new example is
tested once it is written, and one that stops working is named with its line. Python runs in a
namespace of its own, holding only what the page says the reader brings. Commands run in this
process, in a folder of invented files; those that would install, download or start a container are
checked as far as they can be without a network. Every script in examples/ runs as a user runs it,
with a stand-in for the provider under the real SDKs.
"""

import ast
import asyncio
import contextlib
import importlib.metadata
import importlib.util
import io
import json
import os
import re
import runpy
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import polanon
from polanon import TOKEN_PATTERN, tokens_in
from polanon import __main__ as cli
from tests.docs_files import pdf_with_text

ROOT = Path(__file__).resolve().parent.parent
PAGES = (
    "README.md",
    "README.pl.md",
    "llms.txt",
    "docs/EXTENSION_API.md",
    "docs/haystack-integration.md",
)
SCRIPTS = sorted(path.name for path in (ROOT / "examples").glob("*.py"))
TEXT = "Jan Kowalski, PESEL 50810112354, tel. 600 100 200, ul. Lipowa 5, 30-001 Kraków."
TOKEN = re.compile(TOKEN_PATTERN)
#: Languages whose blocks show data or output. The blocks they belong to are compared with them
#: here, in test_documentation.py and in test_gateway_extension.py.
SHOWN = {"text", "json", "markdown"}


def blocks_of(page):
    """The fenced blocks of a page: the line each starts on, its language and its text."""
    text = (ROOT / page).read_text(encoding="utf-8")
    found = re.finditer(r"^(`{3,})(\w*)\n(.*?)^\1$", text, re.MULTILINE | re.DOTALL)
    for match in found:
        line = text[: match.start()].count("\n") + 1
        if match[2] == "markdown":  # a page inside a page, with blocks of its own
            for inner in re.finditer(r"^```(\w+)\n(.*?)^```$", match[3], re.MULTILINE | re.DOTALL):
                yield line + match[3][: inner.start()].count("\n") + 1, inner[1], inner[2]
        yield line, match[2], match[3]


BLOCKS = [(page, *block) for page in PAGES for block in blocks_of(page)]


def examples(*languages):
    return [
        pytest.param(page, code, id=f"{page}:{line}")
        for page, line, language, code in BLOCKS
        if language in languages
    ]


def test_every_block_is_in_a_language_these_tests_know():
    known = {"python", "bash", "console", "powershell", "js", "", *SHOWN}
    assert {language for _, _, language, _ in BLOCKS} <= known
    # The one block without a language is the drawing of how an extension works.
    assert [page for page, _, language, _ in BLOCKS if not language] == ["docs/EXTENSION_API.md"]


# --- what stands in for the outside world ---


def answer_of(tokens):
    return "Gotowe: " + ", ".join(tokens) + "."


class Provider:
    """Plays OpenAI and Anthropic under their SDKs, and refuses every other address."""

    def __init__(self):
        self.bodies = []

    def handle(self, httpx2, request):
        body = json.loads(request.content)
        self.bodies.append(json.dumps(body, ensure_ascii=False))
        path = request.url.path
        if path.endswith("/embeddings"):
            texts = body["input"] if isinstance(body["input"], list) else [body["input"]]
            data = [
                {"object": "embedding", "index": index, "embedding": [1.0, float(len(text))]}
                for index, text in enumerate(texts)
            ]
            usage = {"prompt_tokens": 1, "total_tokens": 1}
            return httpx2.Response(
                200, json={"object": "list", "data": data, "model": "m", "usage": usage}
            )
        said = answer_of(sorted(tokens_in(json.dumps(body["messages"][-1], ensure_ascii=False))))
        pieces = [said[at : at + 3] for at in range(0, len(said), 3)]
        assert body["stream"], "every script and page streams its answer"
        if path.endswith("/messages"):
            events = claude_events(pieces)
        elif path.endswith("/chat/completions"):
            events = chat_events(pieces)
        else:
            raise AssertionError(f"no stand-in for {path}")
        headers = {"content-type": "text/event-stream"}
        return httpx2.Response(200, headers=headers, content=events.encode())


def claude_events(pieces):
    message = {
        "id": "msg",
        "type": "message",
        "role": "assistant",
        "model": "m",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
    events = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        *[
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": piece},
            }
            for piece in pieces
        ],
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": "end_turn"},
            "usage": {"output_tokens": 1},
        },
        {"type": "message_stop"},
    ]
    return "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events)


def chat_events(pieces):
    chunk = {"id": "c", "object": "chat.completion.chunk", "created": 0, "model": "m"}
    ends = [None] * len(pieces) + ["stop"]
    chunks = [
        {**chunk, "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": end}]}
        for piece, end in zip([*pieces, ""], ends, strict=True)
    ]
    return "".join(f"data: {json.dumps(one)}\n\n" for one in chunks) + "data: [DONE]\n\n"


@pytest.fixture
def provider(monkeypatch):
    """The SDKs' own transport answers from here, so nothing they do can reach a network."""
    httpx2 = pytest.importorskip("httpx2")
    stand_in = Provider()
    monkeypatch.setattr(
        httpx2.HTTPTransport,
        "handle_request",
        lambda self, request: (request.read(), stand_in.handle(httpx2, request))[1],
    )
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    return stand_in


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """The files the examples name, with invented data, in the current directory."""
    monkeypatch.chdir(tmp_path)
    for name in ("umowa.txt", "pismo.txt", "aneks.txt"):
        Path(name).write_text(TEXT, encoding="utf-8")
    Path("answer.txt").write_text("Dla <OSOBA_1:dopełniacz>.", encoding="utf-8")
    for name in ("umowa.pdf", "aneks.pdf"):
        pdf_with_text(Path(name), "Jan Kowalski, PESEL 50810112354")
    if importlib.util.find_spec("docx"):
        from docx import Document

        document = Document()
        document.add_paragraph(TEXT)
        document.save("umowa.docx")
        document.save("umowa Anna Nowak.docx")  # a name neutral names hide
        answer = Document()
        answer.add_paragraph("Dla <OSOBA_1:dopełniacz>.")
        for name in ("answer.docx", "odpowiedz.docx"):
            answer.save(name)
    if importlib.util.find_spec("openpyxl"):
        from openpyxl import Workbook

        book = Workbook()
        book.active.append(["PESEL", "50810112354"])
        book.save("klienci.xlsx")
        book.active.append(["<OSOBA_1>"])
        book.save("odpowiedz.xlsx")
    monkeypatch.setenv("POLANON_KEY", os.urandom(32).hex())
    monkeypatch.setenv("POLANON_KEY_PASSWORD", "zmyślone hasło do testu")
    return tmp_path


def needs_the_model():
    if not polanon.ner_available():
        pytest.skip("the spaCy model is not installed")


def needs_documents():
    for module in ("docx", "openpyxl", "pypdf"):
        pytest.importorskip(module)


# --- Python ---


def first_example(page):
    """What the first Python example of a page leaves behind, which the later ones go on from."""
    code = next(
        code for where, _, language, code in BLOCKS if (where, language) == (page, "python")
    )
    space = {"__name__": "__main__"}
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(code, page, "exec"), space)  # noqa: S102 - the page's own code
    return space


class Index:
    """The reader's own search index: it finds the passages that share a token."""

    def __init__(self):
        self.texts = []

    def add(self, text, vector):
        self.texts.append(text)

    def search(self, vector):
        return [text for text in self.texts if tokens_in(text) & tokens_in(vector)]


def brought(page, code, monkeypatch, request, folder):
    """What a block needs and does not make itself: the page says the reader brings it."""
    space = {"__name__": "__main__"}
    if "from polanon import" not in code:
        space = first_example(page) if page.startswith("README") else space
    if "from polanon.docs" in code:
        needs_documents()
    if "blackout_file" in code:
        pytest.importorskip("pypdfium2")
    if "polanon.keyfile" in code:
        pytest.importorskip("cryptography")
        space["password"] = "zmyślone hasło do testu"
    if "index.add(" in code:
        space |= {"index": Index(), "embed": lambda text: text}
    if "haystack" in code:
        pytest.importorskip("haystack")
    if "import anthropic" in code or "OpenAI" in code:
        pytest.importorskip("anthropic" if "import anthropic" in code else "openai")
        request.getfixturevalue("provider")
        space |= {"SYSTEM": "Pomagasz biuru.", "TOOLS": [], "run_tool": lambda name, given: {}}
    if "RemoteJudge" in code:
        httpx = pytest.importorskip("httpx")
        said = {"choices": [{"message": {"content": '{"findings": []}'}}]}

        async def judged(self, request):
            return httpx.Response(200, json=said, request=request)

        monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", judged)
    if re.search(r"default_guards\((?!.*with_ner=False)", code):
        needs_the_model()
    if "arbiter=True" in code:
        for module in ("onnxruntime", "tokenizers"):
            pytest.importorskip(module)
        # FastPDN is 500 MB. Building the guards only looks for its files.
        for name in ("model.onnx", "tokenizer.json", "config.json"):
            (folder / name).write_bytes(b"")
        monkeypatch.setattr("polanon.guards._fastpdn.DEFAULT_DIRECTORY", folder)
    return space


def run_and_compare(code, name, space, capsys):
    """Run a block statement by statement; return what it printed and how many values it showed.

    A value is shown in a comment after an expression, on its line or the next:
    ``second.anonymized  # "Ten sam PESEL <PESEL_1>"``. One cut short with "..." is not compared.
    """
    capsys.readouterr()
    lines = code.splitlines()
    compared = 0
    for statement in ast.parse(code).body:
        if not isinstance(statement, ast.Expr):
            exec(compile(ast.Module([statement], []), name, "exec"), space)  # noqa: S102
            continue
        value = eval(compile(ast.Expression(statement.value), name, "eval"), space)  # noqa: S307
        after = lines[statement.end_lineno - 1][statement.end_col_offset :].strip()
        after = after or next(iter(lines[statement.end_lineno :]), "")
        shown = re.fullmatch(r'# (".*")', after)
        if isinstance(value, str) and shown and "..." not in shown[1]:
            assert value == ast.literal_eval(shown[1])
            compared += 1
    return capsys.readouterr().out, compared


def printed_in(code):
    """The output a block shows: the comment right under each ``print``."""
    return re.findall(r"^print\(.*\n# (.*)$", code, re.MULTILINE)


def output_after(page, code):
    """The ``text`` block that follows a Python one, where the page shows its output so."""
    at = next(i for i, block in enumerate(BLOCKS) if (block[0], block[3]) == (page, code))
    following = BLOCKS[at + 1] if at + 1 < len(BLOCKS) else (None,) * 4
    return following[3] if following[0] == page and following[2] == "text" else None


@pytest.mark.parametrize(("page", "code"), examples("python"))
def test_a_python_example_runs_and_prints_what_it_shows(
    page, code, folder, monkeypatch, request, capsys
):
    space = brought(page, code, monkeypatch, request, folder)
    out, _ = run_and_compare(code, page, space, capsys)
    if "def chat(" in code:
        space["chat"]([{"role": "user", "content": "Kiedy zapłacił Jan Kowalski?"}], [])
        out = capsys.readouterr().out
        assert out == "Gotowe: Jan Kowalski.\n"
    if printed_in(code):
        assert out.splitlines() == printed_in(code)
    if output_after(page, code):
        assert out == output_after(page, code)
    if "anthropic" in code:
        sent = "".join(request.getfixturevalue("provider").bodies)
        assert sent
        assert "Kowalsk" not in sent
        assert "Jan" in out


def test_the_store_of_the_extension_document_keeps_the_first_value_of_a_token(capsys):
    """The part of the contract its own example does not reach: a token held already."""
    page = "docs/EXTENSION_API.md"
    (code,) = [code for where, *_, code in BLOCKS if where == page and "SqliteStore" in code]
    space = {"__name__": "__main__"}
    exec(compile(code, page, "exec"), space)  # noqa: S102 - the page's own code
    store = space["SqliteStore"](":memory:")
    first, second = (polanon.StoredValue(name, name) for name in ("Jan Kot", "Ewa Kot"))
    assert store.add({"<OSOBA_1>": first}) == {}
    assert store.add({"<OSOBA_1>": second, "<OSOBA_2>": second}) == {"<OSOBA_1>": first}
    assert store.get(["<OSOBA_1>", "<OSOBA_2>", "<OSOBA_3>"]) == {
        "<OSOBA_1>": first,
        "<OSOBA_2>": second,
    }


def test_the_comparison_sees_every_output_the_readmes_show(capsys):
    """The comments are compared, not skipped: a comment that says otherwise fails."""
    for page in ("README.md", "README.pl.md"):
        shown = sum(len(printed_in(code)) for where, *_, code in BLOCKS if where == page)
        assert shown == 9, page
    wrong = '"a".upper()  # "B"\n'
    with pytest.raises(AssertionError):
        run_and_compare(wrong, "wrong", {}, capsys)
    assert run_and_compare('"a".upper()\n# "A"\n', "right", {}, capsys) == ("", 1)


# --- commands ---


def commands(code):
    """The commands of a shell block, as words, without comments and prompts."""
    for line in code.replace("\\\n", " ").splitlines():
        if line.startswith("$ "):
            yield shlex.split(line[2:], comments=True)
            return  # the rest of a console block is what the command prints
        words = shlex.split(line, comments=True)
        if words:
            yield words


def polanon_command(words, monkeypatch, capfd):
    """Run ``cat FILE | polanon ... > FILE 2> FILE`` as a shell does."""
    if words[0] == "cat":
        assert words[2] == "|"
        piped = Path(words[1]).read_bytes()
        monkeypatch.setattr("sys.stdin", SimpleNamespace(buffer=io.BytesIO(piped)))
        words = words[3:]
    assert words[0] == "polanon"
    arguments, sinks = words[1:], {}
    for sign in (">", "2>"):
        if sign in arguments:
            at = arguments.index(sign)
            sinks[sign] = arguments[at + 1]
            arguments = arguments[:at] + arguments[at + 2 :]
    if "--ner" in arguments:
        needs_the_model()
    if {"--key", "--save-key"} & set(arguments):
        pytest.importorskip("cryptography")
    if any(word.endswith((".docx", ".xlsx", ".pdf")) for word in arguments):
        needs_documents()
    if "--blackout" in arguments:
        pytest.importorskip("pypdfium2")
    capfd.readouterr()
    try:
        status = cli.main(arguments)
    except SystemExit as stopped:  # --version ends so
        status = stopped.code
    out, err = capfd.readouterr()
    assert status == 0, err
    if ">" in sinks:
        Path(sinks[">"]).write_text(out, encoding="utf-8")
    if "2>" in sinks:
        Path(sinks["2>"]).write_text(err, encoding="utf-8")
    return out, err


def kept_mappings(code):
    """The mapping a block that only restores goes on from, as an earlier command kept it."""
    if "--restore --file odpowiedz." not in code:
        return
    pytest.importorskip("cryptography")
    from polanon.keyfile import save_mapping

    mapping = {"<OSOBA_1>": "Jan Kowalski"}
    Path("mapping.json").write_text(json.dumps(mapping), encoding="utf-8")
    save_mapping(mapping, "sprawa.key", "zmyślone hasło do testu")


def gateway_command(words, monkeypatch, capsys):
    """Start the gateway as the command does, up to the point where it would listen."""
    pytest.importorskip("uvicorn")
    needs_the_model()
    from polanon.gateway import __main__ as gateway

    served = []
    monkeypatch.setattr(gateway, "_uvicorn", lambda app, host, port: served.append((host, port)))
    environ = {
        "POLANON_UPSTREAM_KEY": "sk-test",
        "POLANON_GATEWAY_KEY": "test",
        "POLANON_EXTENSION_TOKEN": "test-token",
    }
    status = gateway.main(words, environ=environ)
    assert not status, capsys.readouterr().err
    assert len(served) == 1


def check_pip(words):
    """``pip install "polanon[x,y]"`` names extras the package has; nothing is installed."""
    extras = set(importlib.metadata.metadata("polanon").get_all("Provides-Extra"))
    for word in words:
        named = re.fullmatch(r"polanon(?:\[([\w,]+)\])?", word)
        if named and named[1]:
            assert set(named[1].split(",")) <= extras


@pytest.mark.parametrize(("page", "code"), examples("bash", "console"))
def test_a_command_runs_and_prints_what_it_shows(page, code, folder, monkeypatch, capfd):
    kept_mappings(code)
    for words in commands(code):
        if words[0] in ("polanon", "cat"):
            out, err = polanon_command(words, monkeypatch, capfd)
            if code.startswith("$ "):
                assert out + err == code.split("\n", 1)[1]
        elif words[0] == "polanon-gateway":
            gateway_command(words[1:], monkeypatch, capfd)
        elif words[:2] == ["docker", "run"]:
            image = next(at for at, word in enumerate(words) if word.startswith("ghcr.io/"))
            assert words[image].endswith(":" + ".".join(polanon.__version__.split(".")[:2]))
            gateway_command([*words[image + 1 :], "--host", "0.0.0.0"], monkeypatch, capfd)  # noqa: S104
        elif words[:2] == ["pip", "install"]:
            check_pip(words[2:])
        elif words[:3] == ["python", "-m", "spacy"]:
            assert words[3:] == ["download", "pl_core_news_md"]
        elif words[:2] == ["python", "-m"]:
            assert importlib.util.find_spec(words[2])  # the export downloads FastPDN
        elif words[0] == "python":
            assert Path(words[1]).name in SCRIPTS  # run below
        elif words[0] == "export":
            for inner in re.findall(r"python -c '([^']+)'", words[1]):
                exec(inner, {})  # noqa: S102 - the page's own code
                assert len(capfd.readouterr().out.strip()) >= 32
        else:
            assert words[0] == "llama-server", f"say here how to test {words[0]}"


@pytest.mark.parametrize(("page", "code"), examples("powershell"))
def test_the_python_of_a_powershell_line_runs(page, code, capsys):
    (inner,) = re.findall(r'python -c "([^"]+)"', code)
    exec(inner, {})  # noqa: S102 - the page's own code
    assert len(capsys.readouterr().out.strip()) >= 32


# --- JavaScript ---

#: What a browser gives an extension, and a fetch that asks the gateway below, one call a line.
BROWSER = """
import { createInterface } from "node:readline";
const lines = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
globalThis.fetch = async (url, request) => {
  console.log(JSON.stringify({ url, ...request }));
  const answer = JSON.parse((await lines.next()).value);
  return { ok: answer.status === 200, json: async () => answer.body };
};
const typed = "Jan Kowalski, PESEL 50810112354, prosi o fakturę.";
const answer = "Dzień dobry <OSOBA_1:wołacz>, gotowe.";
const answerText = answer, threadId = "t", thread = {}, box = {};
const chrome = { storage: { local: {
  get: async (key) => ({ [key]: box[key] }), set: async (more) => Object.assign(box, more),
} } };
"""


@pytest.mark.parametrize(("page", "code"), examples("js"))
def test_a_javascript_client_masks_and_restores_through_the_gateway(page, code, tmp_path):
    """The client runs in Node, and its requests go to a real gateway over pipes, not sockets."""
    httpx = pytest.importorskip("httpx")
    from polanon.gateway.app import Gateway, GatewayConfig

    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not on the PATH")
    token = "test-token"
    masker = polanon.Anonymizer(polanon.default_guards(with_ner=False))
    app = Gateway(masker, GatewayConfig(extension_token=token))

    async def answered(said):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport) as client:
            return await client.post(
                said["url"], content=said["body"].encode(), headers=said["headers"]
            )

    code = code.replace('TOKEN = "…"', f'TOKEN = "{token}"')
    if "const TOKEN" not in code:
        code = f'const TOKEN = "{token}";\n{code}'
    script = tmp_path / "client.mjs"
    ending = "\nconsole.log(JSON.stringify({ sent: masked.text, shown: shown.text }));"
    ending += "\nprocess.exit(0);"
    script.write_text(BROWSER + code + ending, encoding="utf-8")
    running = subprocess.Popen(  # noqa: S603 - the page's own code
        [node, str(script)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
    )
    with running:
        for line in running.stdout:
            said = json.loads(line)
            if "url" not in said:
                break
            reply = asyncio.run(answered(said))
            back = json.dumps({"status": reply.status_code, "body": reply.json()})
            running.stdin.write(back + "\n")
            running.stdin.flush()
        else:
            raise AssertionError(running.stderr.read())
    assert said == {
        "sent": "<OSOBA_1>, PESEL <PESEL_1>, prosi o fakturę.",
        "shown": "Dzień dobry Janie Kowalski, gotowe.",
    }


# --- the scripts of examples/ ---

#: What each script needs installed, and the last of what the reader is shown. The stand-in
#: writes each token alone, so a person asked about in another case comes back in the nominative.
OUTCOMES = {
    "anthropic_chat.py": ("anthropic", "Gotowe: jan.kowalski@example.com, Jan Kowalski, "),
    "documents_offline.py": (None, "to 1230,50 zł. Odpowiedź proszę wysłać na jan.kowalski@"),
    "haystack_openai.py": ("haystack", "Gotowe: "),
    "haystack_rag.py": ("haystack", "Pełnomocnikiem jest Anna Nowak."),
    "json_offline.py": (None, 'firma: Spółdzielnia "Zorza"'),
    "mask_file_offline.py": (None, "Szanowny Panie Janie Kowalski, zgadzamy się na raty."),
    "office_offline.py": ("docx", "Jan Kowalski (PESEL 50810112354) ma do zapłaty 2 raty"),
    "openai_chat.py": ("openai", "Gotowe: jan.kowalski@example.com, Jan Kowalski, "),
    "own_guard_offline.py": (None, "Sprzęt INW-204417-8 był naprawiany 2 razy."),
    "redact_offline.py": (
        None,
        "<OSOBA_1>, PESEL <PESEL_1>, tel. <TELEFON_1>, password=<SEKRET_1>",
    ),
    "refusal_offline.py": (None, "refused: masking the text failed with ConnectionError"),
    "rag_offline.py": (None, "Pełnomocnikiem Jan Kowalski jest Anna Nowak, tel. 600 100 200."),
    "streaming_offline.py": (None, "Szanowny Panie Janie Kowalski, umowa dla PESEL 50810112354"),
    "tools_offline.py": (None, "Szanowny Panie Janie Kowalski, faktura na 1230.5 zł"),
}


@pytest.mark.parametrize("script", SCRIPTS)
def test_an_example_script_runs(script, folder, monkeypatch, request, capsys):
    package, shown = OUTCOMES[script]
    if package:
        pytest.importorskip(package)
    if package and package != "docx":
        provider = request.getfixturevalue("provider")
    monkeypatch.setattr(sys, "path", [str(ROOT / "examples"), *sys.path])
    monkeypatch.setattr(sys, "argv", [script])
    runpy.run_path(str(ROOT / "examples" / script), run_name="__main__")
    assert shown in capsys.readouterr().out
    if package and script not in ("haystack_rag.py", "office_offline.py"):
        sent = "".join(provider.bodies)
        assert TOKEN.search(sent)
        for value in ("Kowalsk", "50810112354", "Nowak", "Kot Sp"):
            assert value not in sent


@pytest.mark.parametrize("page", ["README.md", "README.pl.md", "llms.txt"])
def test_a_page_names_every_example_script(page):
    text = (ROOT / page).read_text(encoding="utf-8")
    assert [script for script in SCRIPTS if script not in text] == []


# --- the public names ---


def test_llms_txt_lists_the_public_names_and_no_other():
    """``dir(polanon)`` is read in a new process: there no test has imported a submodule."""
    code = "import polanon; print(*(n for n in dir(polanon) if not n.startswith('_')))"
    environment = os.environ | {"PYTHONPATH": os.pathsep.join(sys.path)}
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, check=True, text=True, env=environment
    )
    public = set(done.stdout.split())
    section = (ROOT / "llms.txt").read_text(encoding="utf-8")
    section = section.split("\n## Public names\n", 1)[1].split("\n## ", 1)[0]
    names, modules = section.split("### Modules", 1)
    listed = set(re.findall(r"^- `(\w+)`: ", names, re.MULTILINE))
    submodules = set(re.findall(r"^- `polanon\.(\w+)`: ", modules, re.MULTILINE))
    assert listed == set(polanon.__all__)
    assert public - listed - submodules == set()
    assert listed - public == set()
    assert submodules == set(polanon._PUBLIC_MODULES)
    for name in submodules:
        assert importlib.util.find_spec(f"polanon.{name}")
    for module, name in re.findall(r"`(polanon\.[\w.]+)`: ((?:`\w+`(?:, )?)+)", modules):
        for one in re.findall(r"`(\w+)`", name):
            if module == "polanon.judge" and not importlib.util.find_spec("httpx"):
                continue
            assert hasattr(importlib.import_module(module), one), f"{module}.{one}"
