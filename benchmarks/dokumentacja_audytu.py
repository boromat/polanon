"""Audit tool (docs/audyt/08-jakosc.md): is what the documentation shows what polanon does?

Runs, offline, with stand-ins for the model, the index and the provider:

    python benchmarks/dokumentacja_audytu.py python    the Python examples of both READMEs
    python benchmarks/dokumentacja_audytu.py cli       their command-line examples
    python benchmarks/dokumentacja_audytu.py api       docs/EXTENSION_API.md as run
    python benchmarks/dokumentacja_audytu.py nazwy     options, links and names
    python benchmarks/dokumentacja_audytu.py bledy     what mistakes are answered with

A line starting with "!!" is a difference. All data is invented; nothing leaves the machine.
"""

import argparse
import asyncio
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
READMES = ("README.md", "README.pl.md")
TEXT = "Jan Kowalski, PESEL 50810112354, tel. 600 100 200, ul. Lipowa 5, 30-001 Kraków."


def blocks(name: str, language: str) -> list[tuple[int, str]]:
    """The fenced blocks of one language, each with the line it starts on."""
    text = (ROOT / name).read_text(encoding="utf-8")
    pattern = re.compile(rf"^```{language}\n(.*?)^```", re.MULTILINE | re.DOTALL)
    return [(text[: m.start()].count("\n") + 2, m.group(1)) for m in pattern.finditer(text)]


class Stream:
    """Stands in for the provider's stream: answers with the tokens it was sent."""

    def __init__(self, **call: object) -> None:
        """Take the call as the SDK does."""
        self.text_stream = ["Odpowiedź: ", str(call["messages"][-1]["content"])[:60]]  # type: ignore[index]

    def __enter__(self) -> "Stream":
        """Open nothing."""
        return self

    def __exit__(self, *_: object) -> None:
        """Close nothing."""
        return None

    def get_final_message(self) -> SimpleNamespace:
        """The message once the stream has ended."""
        return SimpleNamespace(content=[{"type": "text", "text": "ok"}], stop_reason="end_turn")


def examples() -> None:
    """Run every example in the order of the document, in one namespace, as a reader would."""
    import anthropic
    from docx import Document
    from haystack.components.embedders import MockDocumentEmbedder
    from haystack.document_stores.in_memory import InMemoryDocumentStore
    from openpyxl import Workbook

    import polanon.judge.remote as remote

    anthropic.Anthropic = lambda: SimpleNamespace(messages=SimpleNamespace(stream=Stream))  # type: ignore[assignment,misc]

    async def review(self: object, text: str) -> list[object]:
        return []

    remote.RemoteJudge.review = review  # type: ignore[assignment,method-assign]
    os.environ["POLANON_KEY"] = os.urandom(32).hex()
    for name in (*READMES, "llms.txt", "docs/haystack-integration.md"):
        folder = Path(tempfile.mkdtemp())
        os.chdir(folder)
        for file in ("umowa.docx", "aneks.docx"):
            document = Document()
            document.add_paragraph(TEXT)
            document.save(file)
        book = Workbook()
        book.active.append(["PESEL", "50810112354"])
        book.save("klienci.xlsx")
        index = SimpleNamespace(add=lambda text, vector: None, search=lambda vector: [])
        space: dict[str, object] = {
            "stream": ["Dzień dobry <OSO", "BA_1>, PESEL <PESEL", "_1> zweryfikowany."],
            "question": TEXT,
            "password": "zmyślone hasło",
            "index": index,
            "embed": lambda text: text,
            "document_embedder": MockDocumentEmbedder(),
            "document_store": InMemoryDocumentStore(),
        }
        for line, code in blocks(name, "python"):
            # There is no PDF writer here, so a DOCX with the same text stands in for the PDFs.
            code = code.replace("umowa.pdf", "umowa.docx").replace("aneks.pdf", "aneks.docx")
            code = code.replace("OpenAIDocumentEmbedder", "MockDocumentEmbedder")
            shown = io.StringIO()
            try:
                with contextlib.redirect_stdout(shown):
                    exec(compile(code, f"{name}:{line}", "exec"), space)  # noqa: S102
                    result = space.get("result")
                status = "ok"
            except Exception as error:
                status = f"!! {type(error).__name__}: {str(error)[:150]}"
                result = traceback.extract_tb(error.__traceback__)[-1].line
            print(f"{name}:{line} {status}", "" if status == "ok" else result)
            for comment in re.findall(r"^# (.*<\w+_1>.*|.*50810112354.*)$", code, re.MULTILINE):
                found = comment in shown.getvalue()
                if not found and comment.startswith('"'):
                    last = next(part for part in code.splitlines() if "anonymize_sync" in part)
                    value = eval(last, space)  # noqa: S307 - the README's own code
                    found = value == comment.strip('"')
                    shown.write(str(value))
                print("   ", "ok" if found else "!!", comment, "" if found else shown.getvalue())
            for call, comment in re.findall(r"^(\w+.*\.anonymized)  # (\".*\")$", code, re.M):
                value = eval(call, space)  # noqa: S307 - the README's own code
                print("   ", "ok" if value == comment.strip('"') else "!!", comment, value)
        shutil.rmtree(folder)


def command_line() -> None:
    """Run the README's `polanon` lines in a folder with invented files."""
    environment = os.environ | {"PYTHONPATH": str(ROOT), "POLANON_KEY_PASSWORD": "zmyślone hasło"}
    environment["PATH"] = f"{Path(sys.executable).parent}:{environment['PATH']}"
    for name in READMES:
        folder = Path(tempfile.mkdtemp())
        from docx import Document

        for file in ("umowa.docx", "aneks.docx"):
            document = Document()
            document.add_paragraph(TEXT)
            document.save(folder / file)
        for file in ("umowa.txt", "pismo.txt", "aneks.txt"):
            (folder / file).write_text(TEXT, encoding="utf-8")
        (folder / "answer.txt").write_text("Dla <OSOBA_1:dopełniacz>.", encoding="utf-8")
        for line, code in blocks(name, "bash"):
            joined = code.replace("\\\n", " ").replace("aneks.pdf", "aneks.docx")
            joined = joined.replace("--file klienci.xlsx", "")
            for command in joined.splitlines():
                if not re.match(r"(cat \S+ \| )?(POLANON_\w+=\S+ )?polanon ", command):
                    continue
                run = subprocess.run(  # noqa: S603 - the README's own commands
                    ["/bin/bash", "-c", command], cwd=folder, env=environment,
                    capture_output=True, text=True, check=False,
                )  # fmt: skip
                mark = "ok" if run.returncode == 0 else "!!"
                print(f"{name}:{line} {mark} {command.strip()}")
                tail = (run.stdout + run.stderr).strip().replace("\n", " | ")
                print("      ", tail[:170])
        shutil.rmtree(folder)


def contract() -> None:
    """Send the contract's requests to a gateway, provoke its errors, and run its JS client."""
    import httpx
    import uvicorn

    from polanon import Anonymizer, default_guards
    from polanon.gateway.app import Gateway, GatewayConfig

    anonymizer = Anonymizer(default_guards(with_ner=False))
    origin = "chrome-extension://" + "a" * 32
    config = GatewayConfig(upstream=None, extension_token="zeton", cors_origins=(origin,))  # noqa: S106
    app = Gateway(anonymizer, config)
    server = uvicorn.Server(uvicorn.Config(app, port=18788, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        asyncio.run(asyncio.sleep(0.05))
    base = "http://127.0.0.1:18788"
    key = {"authorization": "Bearer zeton"}
    found = [json.loads(code) for _, code in blocks("docs/EXTENSION_API.md", "json")]
    for path, asked, expected in (
        ("mask", found[0], found[1]),
        ("mask", found[2], found[3]),
        ("restore", found[4], found[5]),
    ):
        answer = httpx.post(f"{base}/polanon/{path}", json=asked, headers=key).json()
        for name, value in expected.items():
            same = answer[name] == value
            if name == "instructions":
                same = answer[name].startswith(value.rstrip("…"))
            print("ok" if same else "!!", path, name, "" if same else (answer[name], value))
    for code, sent in {
        "invalid_json": {"content": "x", "headers": key},
        "invalid_request": {"json": {"text": "a", "inne": 1}, "headers": key},
        "invalid_token": {"json": {"text": "a"}},
        "origin_not_allowed": {
            "json": {"text": "a"},
            "headers": key | {"origin": "https://x.test"},
        },
        "too_large": {"content": b"x" * (10 * 1024 * 1024 + 1), "headers": key},
    }.items():
        answer = httpx.post(f"{base}/polanon/mask", timeout=30, **sent)  # type: ignore[arg-type]
        body = answer.json()["error"]
        print(
            "ok" if body["code"] == code else "!!", answer.status_code, body["code"], body["type"]
        )
    answer = httpx.get(f"{base}/polanon/mask", headers=key)
    print("GET", answer.status_code, answer.json()["error"]["code"])
    code = blocks("docs/EXTENSION_API.md", "js")[0][1]
    code = code.replace("http://127.0.0.1:8787", base).replace('TOKEN = "…"', 'TOKEN = "zeton"')
    before = """const box = {}; const threadId = "t";
const typed = "Jan Kowalski, PESEL 50810112354";
const chrome = {storage: {local: {get: async k => ({[k]: box[k]}),
  set: async o => { Object.assign(box, o); }}}};
let answerText = "Dla <OSOBA_1:dopełniacz>.";\n"""
    script = before + code + "\nconsole.log(outgoing.split('\\n').pop(), '|', shown.text);"
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder, "klient.mjs")
        file.write_text(script, encoding="utf-8")
        node = shutil.which("node")
        run = subprocess.run([node or "node", file], capture_output=True, text=True, check=False)  # noqa: S603
        print("ok" if run.returncode == 0 else "!!", "klient JS:", run.stdout, run.stderr[:300])


def slug(title: str) -> str:
    """The anchor GitHub gives a heading."""
    plain = re.sub(r"[`*]|\]\([^)]*\)|\[", "", title).strip().lower()
    return re.sub(r"[^\w\- ]", "", plain).replace(" ", "-")


def names() -> None:
    """Options, anchors, files and dotted names the documents mention, looked up."""
    import polanon
    from polanon import __main__ as cli
    from polanon.gateway import __main__ as gateway

    options: set[str] = set()
    original = argparse.ArgumentParser.add_argument

    def spy(self: object, *flags: str, **rest: object) -> object:
        options.update(flag for flag in flags if flag.startswith("--"))
        return original(self, *flags, **rest)  # type: ignore[arg-type]

    argparse.ArgumentParser.add_argument = argparse._ActionsContainer.add_argument = spy  # type: ignore[assignment,method-assign]
    for module in (cli, gateway):
        with contextlib.suppress(SystemExit), contextlib.redirect_stdout(io.StringIO()):
            sys.argv = ["polanon", "--help"]
            (getattr(module, "main", None) or module.run)()
    documents = [*READMES, "llms.txt", "SECURITY.md", "CONTRIBUTING.md", "benchmarks/README.md"]
    documents += [f"docs/{n}.md" for n in ("EXTENSION_API", "THREAT_MODEL", "haystack-integration")]
    documents += ["deploy/open-webui/README.md"]
    texts = {name: (ROOT / name).read_text(encoding="utf-8") for name in documents}
    anchors = {
        name: {slug(t) for t in re.findall(r"^#+ (.*)$", text, re.MULTILINE)}
        for name, text in texts.items()
    }
    public = set(dir(polanon))
    print(f"{len(options)} opcji, {len(documents)} dokumentów")
    for name, text in texts.items():
        for number, line in enumerate(text.splitlines(), 1):
            for target in re.findall(r"\]\(([^)\s]+)\)", line):
                own = "https://github.com/boromat/polanon/blob/main/"
                raw = "https://raw.githubusercontent.com/boromat/polanon/main/"
                local = target.removeprefix(own).removeprefix(raw)
                if local.startswith("http"):
                    continue
                file, _, anchor = local.partition("#")
                path = (ROOT / file) if target != local else (ROOT / name).parent / file
                if file and not path.exists():
                    print(f"!! {name}:{number} nie ma pliku {local}")
                where = path.resolve().relative_to(ROOT).as_posix() if file else name
                if anchor and where in anchors and anchor not in anchors[where]:
                    print(f"!! {name}:{number} nie ma nagłówka {local}")
            for flag in re.findall(r"`(--[a-z][a-z-]+)", line):
                if flag not in options:
                    print(f"?  {name}:{number} opcja {flag} nie jest z polanon")
            for word in re.findall(r"from polanon import ([\w, ]+)", line):
                for part in word.replace(" ", "").split(","):
                    if part and part not in public:
                        print(f"!! {name}:{number} polanon nie ma {part}")
    exported = set(polanon.__all__)
    for name in READMES:
        absent = sorted(n for n in exported if not re.search(rf"\b{n}\b", texts[name]))
        print(f"{name}: z __all__ ({len(exported)}) nie wspomina: {', '.join(absent)}")
        absent = sorted(o for o in options if o not in texts[name] and o != "--help")
        print(f"{name}: opcje niewymienione: {', '.join(absent)}")


def mistakes() -> None:
    """Print the error, the notes and the file name of each mistake, to compare two versions."""
    from polanon import Anonymizer, Guard
    from polanon import __main__ as cli
    from polanon.docs import mask_files

    class Broken(Guard):
        """Fails with an error that quotes what it was reading."""

        name = "umowy"

        def detect(self, text: str, enabled: set[str]) -> list[object]:  # type: ignore[override]
            """Fail on the one text that names somebody."""
            if "Wichrowski" in text:
                raise KeyError(text)
            return []

    broken = Anonymizer([Broken()])
    message = {"role": "user", "content": "Umowę podpisał Wichrowski."}
    greeting = {"role": "user", "content": "Dzień dobry"}
    image = {"role": "user", "content": [{"type": "image", "source": {}}]}
    with tempfile.TemporaryDirectory() as folder:
        os.chdir(folder)
        Path("b").mkdir()
        for name, text in {
            "Wichrowski-1.txt": "Dzień dobry",
            "Wichrowski-2.txt": "Umowę podpisał Wichrowski.",
            "Wichrowski.rtf": "x",
            "b/Wichrowski-1.txt": "x",
        }.items():
            Path(name).write_text(text, encoding="utf-8")
        one, two = "Wichrowski-1.txt", "Wichrowski-2.txt"
        cases = {
            "detektor z błędem, tura": lambda: broken.turn().mask_messages([greeting, message]),
            "obraz w trzeciej wiadomości": lambda: broken.turn().mask_messages(
                [greeting, greeting, image]
            ),
            "detektor z błędem, pliki": lambda: mask_files([one, two], "out", broken),
            "nieobsługiwany plik": lambda: mask_files([one, "Wichrowski.rtf"], "out", broken),
            "dwa pliki o jednej nazwie": lambda: mask_files([one, f"b/{one}"], "out", broken),
            "kopia na oryginale": lambda: mask_files([one, two], ".", broken),
        }
        for title, mistake in cases.items():
            try:
                mistake()
            except Exception as error:
                print(f"## {title}\n{type(error).__name__}: {error}")
                for note in getattr(error, "__notes__", ()):
                    print(f"  notatka: {note[:90]}")
                print(f"  filename: {getattr(error, 'filename', 'brak atrybutu')}")
        cli._anonymizer = lambda args: broken
        print("## polanon --file ... --file ... --out", flush=True)
        with contextlib.redirect_stderr(sys.stdout):
            cli.main(["--file", one, "--file", two, "--out", "out"])
        os.chdir(ROOT)


PARTS = {
    "python": examples,
    "cli": command_line,
    "api": contract,
    "nazwy": names,
    "bledy": mistakes,
}

if __name__ == "__main__":
    PARTS[sys.argv[1]]()
