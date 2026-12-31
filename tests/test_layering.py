"""`polanon` is a standalone library.

Two promises are made about it in the README and enforced here, because both are the kind that
decay quietly: it never reaches into a web framework or the hub built on it, and importing it
pulls in nothing but the standard library. spaCy and httpx are optional extras, which only stays
true while every import of them happens inside a function.

Each promise is kept twice: the source is read, which names the line and sees what is imported only
when a function runs, and `import polanon` is run where nothing but the standard library can be
imported, which sees whatever the reading missed.
"""

import ast
import functools
import importlib.util
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import NamedTuple

import pytest

#: The package as Python imports it: the source tree in the main job, the installed wheel in the job
#: that moves the source aside. Reading the source path there found no files, and two of these
#: tests passed without checking anything.
LIBRARY = Path(importlib.util.find_spec("polanon").origin).parent
SOURCES = {
    path.relative_to(LIBRARY).as_posix(): path.read_text(encoding="utf-8")
    for path in sorted(LIBRARY.rglob("*.py"))
}


def test_the_library_is_where_these_tests_look():
    assert "__init__.py" in SOURCES
    assert len(SOURCES) > 20


#: Packages the library must never import, at any depth: the hub itself and the frameworks it uses.
FORBIDDEN = {"polgate", "fastapi", "sqlmodel", "sqlalchemy", "starlette", "jinja2"}

#: Modules allowed to import a third-party package at module level, and what they may import.
#: The judges that talk to a server and the gateway that forwards calls need an HTTP client, and
#: the Haystack components need Haystack; nothing else does, and `polanon/__init__` never imports
#: them, so `import polanon` stays dependency-free.
ALLOWED_EXTERNAL = {
    ("judge/ollama.py", "httpx"),
    ("judge/remote.py", "httpx"),
    ("integrations/haystack.py", "haystack"),
    ("gateway/app.py", "httpx"),
    # Imported when `polanon-gateway` starts its server, and nowhere else.
    ("gateway/_server.py", "uvicorn"),
}

#: Packages no extra names: numpy comes with spaCy and with onnxruntime, and the two that export
#: FastPDN are for that one run, which says what to install.
UNDECLARED = {
    ("guards/_span_features.py", "numpy"),
    ("guards/_fastpdn.py", "numpy"),
    ("fastpdn.py", "torch"),
    ("fastpdn.py", "transformers"),
}

#: The packages the extras for users name; `dev` is what a contributor has and a user does not.
DECLARED = {
    re.match(r"[\w.-]+", requirement)[0].lower()
    for extra, requirements in tomllib.loads(
        (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]["optional-dependencies"].items()
    if extra != "dev"
    for requirement in requirements
}

#: Where a package is installed under another name than it is imported by.
INSTALLED_AS = {"docx": "python-docx", "PIL": "pillow", "haystack": "haystack-ai"}

#: An import whose name is worked out when it runs, so nobody can say here what it brings.
UNREADABLE = "<a name worked out at run time>"

#: The functions that import a module by its name.
BY_NAME = {"import_module", "__import__"}


class Imported(NamedTuple):
    """One module an import names, and whether importing the file that holds it runs it."""

    module: str
    line: int
    on_import: bool


def _module(file: str) -> str:
    """`guards/ner.py` -> `polanon.guards.ner`, `guards/__init__.py` -> `polanon.guards`."""
    return ".".join(["polanon", *file.removesuffix(".py").split("/")]).removesuffix(".__init__")


FILES = {_module(file): file for file in SOURCES}


@functools.cache
def _imports(file: str, source: str) -> tuple[Imported, ...]:
    """Every import in a file: absolute, relative, and by a call of `import_module`.

    A class body, a decorator and the default of a parameter run on import, so they count as run.
    The body of a function does not, and that is exactly how the heavy optional pieces are loaded;
    nor does a block under `if TYPE_CHECKING`.
    """
    found: list[Imported] = []
    callers: set[ast.AST] = set()
    here = _module(file).split(".")
    package = here if file.endswith("__init__.py") else here[:-1]

    def absolute(name: str, level: int) -> str:
        parts = package[: len(package) - level + 1] if level else []
        return ".".join([*parts, *([name] if name else [])])

    def add(name: str, node: ast.AST, on_import: bool) -> None:
        found.append(Imported(name, node.lineno, on_import))

    def visit(node: ast.AST, on_import: bool) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                add(alias.name, node, on_import)
        elif isinstance(node, ast.ImportFrom):
            base = absolute(node.module or "", node.level)
            add(base, node, on_import)
            # `from polanon import gateway` imports the module polanon.gateway as well.
            for alias in node.names:
                if f"{base}.{alias.name}" in FILES:
                    add(f"{base}.{alias.name}", node, on_import)
                if alias.name in BY_NAME and alias.asname:
                    add(UNREADABLE, node, on_import)
        elif isinstance(node, ast.Call):
            called = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if called in BY_NAME:
                callers.add(node.func)
                name = node.args[0] if node.args else None
                if isinstance(name, ast.Constant) and isinstance(name.value, str):
                    bare = name.value.lstrip(".")
                    add(absolute(bare, len(name.value) - len(bare)), node, on_import)
                else:
                    add(UNREADABLE, node, on_import)
            elif isinstance(node.func, ast.Name) and called in {"exec", "eval"}:
                add(UNREADABLE, node, on_import)
        elif (
            isinstance(node, ast.Name | ast.Attribute)
            and node not in callers
            and getattr(node, "attr", getattr(node, "id", "")) in BY_NAME
        ):
            # `load = importlib.import_module`: the calls of `load` would not be seen.
            add(UNREADABLE, node, on_import)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            body = node.body if isinstance(node.body, list) else [node.body]
            for child in ast.iter_child_nodes(node):
                visit(child, on_import and child not in body)
        elif isinstance(node, ast.If) and "TYPE_CHECKING" in {
            getattr(node.test, "id", ""),
            getattr(node.test, "attr", ""),
        }:
            for child in node.body:
                visit(child, False)
            for child in node.orelse:
                visit(child, on_import)
        else:
            for child in ast.iter_child_nodes(node):
                visit(child, on_import)

    visit(ast.parse(source), True)
    return tuple(found)


def _external(module: str) -> bool:
    root = module.split(".")[0]
    return root != "polanon" and root not in sys.stdlib_module_names


def _is_or_holds(module: str, packages: tuple[str, ...]) -> bool:
    return any(module == p or module.startswith(f"{p}.") for p in packages)


def hub_or_framework(sources: dict[str, str]) -> list[str]:
    """Imports of the hub or a framework, also those inside functions."""
    return [
        f"{file}:{i.line} imports {i.module}"
        for file, source in sources.items()
        for i in _imports(file, source)
        if i.module.split(".")[0] in FORBIDDEN or i.module == UNREADABLE
    ]


def packages_on_import(sources: dict[str, str]) -> list[str]:
    """Third-party packages a file imports when it is imported, but for the ones it is allowed."""
    return [
        f"{file}:{i.line} imports {i.module} at module level"
        for file, source in sources.items()
        for i in _imports(file, source)
        if i.on_import
        and _external(i.module)
        and (file, i.module.split(".")[0]) not in ALLOWED_EXTERNAL
    ]


def reached_from(start: str, sources: dict[str, str]) -> dict[str, str]:
    """Every module that importing `start` imports, through however many others: module -> how."""
    how = {start: start}
    queue = [start]
    while queue:
        module = queue.pop()
        file = FILES.get(module)
        named = [i.module for i in _imports(file, sources[file]) if i.on_import] if file else []
        # Importing polanon.judge.remote imports polanon and polanon.judge first.
        parents = [module.rsplit(".", n)[0] for n in range(1, module.count(".") + 1)]
        for target in [*named, *parents]:
            if target not in how:
                how[target] = f"{how[module]} -> {target}"
                queue.append(target)
    return how


def packages_reached(sources: dict[str, str]) -> list[str]:
    """How `import polanon`, or the `polanon` command, comes to a third-party package."""
    return [
        way
        for start in ("polanon", "polanon.__main__")
        for module, way in reached_from(start, sources).items()
        if _external(module)
    ]


def integrations_in_the_core(sources: dict[str, str]) -> list[str]:
    """An integration needs its framework and the gateway its server: the core has neither."""
    return [
        f"{file}:{i.line} imports {i.module}"
        for file, source in sources.items()
        if not file.startswith(("integrations/", "gateway/"))
        for i in _imports(file, source)
        if _is_or_holds(i.module, ("polanon.integrations", "polanon.gateway"))
    ]


def packages_no_extra_brings(sources: dict[str, str]) -> list[str]:
    """Third-party packages, also those inside functions, that no `pip install polanon[...]` gets.

    The jobs that install every extra have them by way of another package, so there they work.
    """
    return [
        f"{file}:{i.line} imports {i.module}, which no extra declares"
        for file, source in sources.items()
        for i in _imports(file, source)
        for root in [i.module.split(".")[0]]
        if i.module != UNREADABLE
        and _external(root)
        and INSTALLED_AS.get(root, root).lower() not in DECLARED
        and (file, root) not in UNDECLARED
    ]


CHECKS = (
    hub_or_framework,
    packages_on_import,
    packages_reached,
    packages_no_extra_brings,
    integrations_in_the_core,
)


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.__name__)
def test_the_library_keeps_to_its_layer(check):
    offenders = check(SOURCES)
    assert not offenders, "\n".join(offenders)


@pytest.mark.parametrize(
    "line",
    [
        "import httpx",
        "from polanon.gateway import app",
        "try:\n    import httpx\nexcept ImportError:\n    httpx = None",
        "def _f():\n    import fastapi",
        # The five that passed before.
        "from polanon.judge.remote import RemoteJudge",
        "from .gateway import app",
        'import importlib\nimportlib.import_module("httpx")',
        'def _f(client=__import__("httpx")):\n    return client',
        "from polanon import gateway",
        # And their relatives.
        "from . import gateway",
        "from .judge import remote",
        'def _f():\n    import importlib\n    importlib.import_module(".gateway", "polanon")',
        "def _f(name):\n    return __import__(name)",
        "class _C:\n    import httpx",
        "if True:\n    from .judge import ollama as _judge",
        # A package that only another package's dependencies bring, and imports under another name.
        "def _f():\n    import pandas",
        "def _f():\n    import numpy",
        'from importlib import import_module as _load\n_load("httpx")',
        'import importlib\n_load = importlib.import_module\n_load("httpx")',
        'def _f():\n    exec("import httpx")',
    ],
)
def test_a115_an_import_that_breaks_a_layer_is_seen(line):
    changed = {**SOURCES, "pipeline.py": f"{SOURCES['pipeline.py']}\n{line}\n"}
    assert any(check(changed) for check in CHECKS)


@pytest.mark.parametrize(
    "line",
    [
        "def _f():\n    import httpx",
        "def _f():\n    from .judge.remote import RemoteJudge",
        "if TYPE_CHECKING:\n    import httpx",
        "from .judge import mock",
        "import json",
    ],
)
def test_a115_an_import_that_waits_for_its_function_is_allowed(line):
    changed = {**SOURCES, "pipeline.py": f"{SOURCES['pipeline.py']}\n{line}\n"}
    assert not [offender for check in CHECKS for offender in check(changed)]


#: Run in a Python of its own: this one has pytest and the extras loaded already.
ALONE = """
import importlib, json, sys

class OnlyTheStandardLibrary:
    refused = []

    def find_spec(self, name, path=None, target=None):
        root = name.split(".")[0]
        if root != "polanon" and root not in sys.stdlib_module_names:
            if root != "org":  # copy and pickle look for Jython, before Python 3.13
                self.refused.append(name)
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)

sys.path.insert(0, sys.argv[1])
sys.meta_path.insert(0, OnlyTheStandardLibrary())
import polanon
facade = sorted(name for name in sys.modules if name.split(".")[0] == "polanon")
masked = polanon.mask("Jan Kowalski, PESEL 50810112354", with_ner=False).anonymized
for name in sys.argv[2:]:
    importlib.import_module(name)
print(json.dumps([OnlyTheStandardLibrary.refused, facade, masked]))
"""


def test_importing_the_library_pulls_in_nothing_but_the_standard_library():
    """`pip install --no-deps polanon` has to be enough to import and mask a document.

    Every module is imported but those of an extra, and those that import one of them.
    """
    of_an_extra = {_module(file) for file, _ in ALLOWED_EXTERNAL}
    core = [
        module
        for module in FILES
        if not of_an_extra & set(reached_from(module, SOURCES))
        and not module.endswith("__main__")  # which run the program
    ]
    assert {"polanon.pipeline", "polanon.docs.mask", "polanon.guards.ner"} <= set(core)
    done = subprocess.run(  # noqa: S603 - this Python, on the lines above
        [sys.executable, "-c", ALONE, str(LIBRARY.parent), *core],
        capture_output=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    refused, facade, masked = json.loads(done.stdout)
    assert refused == []
    assert masked == "<OSOBA_1>, PESEL <PESEL_1>"
    # What the reading of the source says is imported is what Python imports.
    read = {m for m in reached_from("polanon", SOURCES) if m in FILES}
    assert set(facade) == read


def test_the_heavy_guard_is_loaded_only_when_it_is_asked_for():
    """default_guards(with_ner=False) must not touch spaCy, so a bare install still works."""
    lazy = {i.module: i.on_import for i in _imports("__init__.py", SOURCES["__init__.py"])}
    assert lazy["polanon.guards.ner"] is False
    assert "polanon.guards.ner" not in reached_from("polanon", SOURCES)
