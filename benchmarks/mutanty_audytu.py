"""Audit tool (docs/audyt/08-jakosc.md): do the tests notice when a decision in polanon is broken?

Coverage says a line ran; this breaks one condition at a time in a copy of the repository and runs
every test that covers the broken line. A mutant that all of them pass survives: nothing in those
tests guards that condition. The library itself is never touched.

    pytest --cov=polanon --cov-context=test ...      (writes the coverage data read here)
    python benchmarks/mutanty_audytu.py COVERAGE_DATA --work /tmp/mutanty --seconds 480

The mutations: a comparison turned to its opposite or its boundary moved, "and" for "or", "not"
dropped, and a number in a condition raised by one. Only code inside functions is mutated, so the
patterns and lists built on import are out of its reach. The agent's benchmark, minutes long, is
left out of the runs unless --slow is given. A survivor may be equivalent to the original: read it.

The same seed and --count break the same conditions every time. After writing tests, measure the
coverage again and run only what survived, against the tests there are now:

    python benchmarks/mutanty_audytu.py COVERAGE_DATA --again /tmp/mutanty/wyniki.json --work ...
"""

import argparse
import ast
import contextlib
import json
import random
import re
import resource
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import coverage

ROOT = Path(__file__).resolve().parent.parent
SLOW = "tests/test_agent_benchmark.py"
#: Test files that load the spaCy model, most of them on import: run only for a mutant the others
#: pass, and at most --models at once, for the memory: 0.7 GB each.
MODEL = re.compile(r"_model_available|spacy\.load|importorskip\(.(spacy|pl_core)|ner_available\(\)")
SWAPS: dict[type, type] = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
}


def sites(tree: ast.Module) -> list[tuple[int, int, str]]:
    """Every place to mutate: the node's index in ast.walk, its line and what is done to it."""
    inside: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            inside.update(id(child) for part in node.body for child in ast.walk(part))
    found = []
    for index, node in enumerate(ast.walk(tree)):
        if id(node) not in inside:
            continue
        if isinstance(node, ast.Compare):
            found.append((index, node.lineno, "compare"))
            if any(
                isinstance(side, ast.Constant) and type(side.value) is int
                for side in node.comparators
            ):
                found.append((index, node.lineno, "number"))
        elif isinstance(node, ast.BoolOp):
            found.append((index, node.lineno, "boolean"))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            found.append((index, node.lineno, "not"))
    return found


def mutate(source: str, index: int, kind: str) -> tuple[str, str]:
    """The module with one node changed, and the change in words."""
    tree = ast.parse(source)
    node = list(ast.walk(tree))[index]
    before = ast.unparse(node)
    if kind == "compare" and isinstance(node, ast.Compare):
        node.ops[0] = SWAPS[type(node.ops[0])]()
    elif kind == "number" and isinstance(node, ast.Compare):
        for side in node.comparators:
            if isinstance(side, ast.Constant) and type(side.value) is int:
                side.value += 1
                break
    elif kind == "boolean" and isinstance(node, ast.BoolOp):
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif kind == "not" and isinstance(node, ast.UnaryOp):
        node.op, node.operand = ast.Not(), ast.UnaryOp(ast.Not(), node.operand)
    return ast.unparse(tree), f"{before}  ->  {ast.unparse(node)}"


def _limit() -> None:
    """Keep a mutant that loops and collects from taking the machine's memory: 5 GB of addresses."""
    resource.setrlimit(resource.RLIMIT_AS, (5 << 30, 5 << 30))


def _run(copy: Path, tests: list[str]) -> str:
    """What the tests say of the mutant in this copy."""
    (copy / "ids.txt").write_text("\n".join(tests), encoding="utf-8")
    command = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "@ids.txt"]
    environment = {"PYTHONPATH": str(copy), "PYTHONDONTWRITEBYTECODE": "1"}
    environment |= {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin"}
    try:
        run = subprocess.run(  # noqa: S603 - our own command
            command,
            cwd=copy,
            env=environment,
            capture_output=True,
            timeout=120,
            check=False,
            preexec_fn=_limit,
        )
    except subprocess.TimeoutExpired:
        return "timeout"
    return {0: "survived", 1: "killed"}.get(run.returncode, f"code{run.returncode}")


def main() -> None:
    """Mutate for the time given, one mutant of each file in turn, and print the survivors."""
    parser = argparse.ArgumentParser()
    parser.add_argument("data")
    parser.add_argument("--work", default="/tmp/mutanty")  # noqa: S108 - the auditor's own machine
    parser.add_argument("--seconds", type=int, default=480)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--seed", type=int, default=8)
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--slow", action="store_true")
    parser.add_argument("--models", type=int, default=2, help="runs with spaCy's model at once")
    parser.add_argument("--count", type=int, help="stop after so many mutants")
    parser.add_argument("--again", help="wyniki.json of a run: only the mutants not killed in it")
    options = parser.parse_args()

    data = coverage.CoverageData(options.data)
    data.read()
    rng = random.Random(options.seed)  # noqa: S311 - a sample, not a secret
    # A line changed since that run matches nothing here, and is reported below.
    wanted = None
    if options.again:
        earlier = json.loads(Path(options.again).read_text(encoding="utf-8"))
        wanted = {
            (row["file"], row["line"], row["kind"], row["change"])
            for row in earlier
            if row["outcome"] != "killed"
        }
    queues = []
    for measured in sorted(data.measured_files()):
        path = Path(measured)
        name = path.relative_to(ROOT).as_posix()
        if "_weights" in name or (options.only and not any(o in name for o in options.only)):
            continue
        if wanted is not None and not any(name == one[0] for one in wanted):
            continue
        contexts = data.contexts_by_lineno(measured)
        source = path.read_text(encoding="utf-8")
        queue = []
        for index, line, kind in sites(ast.parse(source)):
            if wanted is not None:
                key = (name, line, kind)
                if not any(key == one[:3] for one in wanted):
                    continue
                if (*key, mutate(source, index, kind)[1]) not in wanted:
                    continue
            # One copy of a test's name for all the lines it runs: the lists took gigabytes.
            tests = {sys.intern(c.split("|")[0].split("[")[0]) for c in contexts.get(line, []) if c}
            if not options.slow:
                tests = {test for test in tests if not test.startswith(SLOW)}
            if tests:
                queue.append((name, index, line, kind, sorted(tests)))
        rng.shuffle(queue)
        queues.append(queue)
    longest = max(map(len, queues), default=0)
    order = [q[i] for i in range(longest) for q in queues if i < len(q)][: options.count]
    if wanted is not None:
        print(f"{len(order)} of the {len(wanted)} mutants not killed before are found again")
    results: list[dict[str, object]] = []
    saved = Path(options.work, "wyniki.json")
    model = threading.Semaphore(options.models)
    heavy = {
        f"tests/{path.name}"
        for path in (ROOT / "tests").glob("test_*.py")
        if MODEL.search(path.read_text(encoding="utf-8"))
    }
    lock, end = threading.Lock(), time.monotonic() + options.seconds

    def work(number: int) -> None:
        copy = Path(options.work) / str(number)
        shutil.rmtree(copy, ignore_errors=True)
        skip = shutil.ignore_patterns(".git", ".venv*", "__pycache__", ".*_cache", ".coverage")
        shutil.copytree(ROOT, copy, ignore=skip)
        while time.monotonic() < end:
            with lock:
                if not order:
                    return
                name, index, line, kind, tests = order.pop(0)
            source = (ROOT / name).read_text(encoding="utf-8")
            changed, words = mutate(source, index, kind)
            (copy / name).write_text(changed, encoding="utf-8")
            outcome = "survived"
            for part in (
                [t for t in tests if t.split("::")[0] not in heavy],
                [t for t in tests if t.split("::")[0] in heavy],
            ):
                if not part or outcome != "survived":
                    continue
                with model if part[0].split("::")[0] in heavy else contextlib.nullcontext():
                    outcome = _run(copy, part)
            (copy / name).write_text(source, encoding="utf-8")
            row = {"file": name, "line": line, "kind": kind, "change": words, "outcome": outcome}
            with lock:
                results.append(row | {"tests": len(tests)})
                # After each, so a run cut short by the machine or by its time loses none.
                saved.write_text(json.dumps(results, ensure_ascii=False, indent=1))
                if outcome != "killed":
                    print(f"{outcome}\t{name}:{line}\t{len(tests)}\t{words[:230]}", flush=True)

    workers = [threading.Thread(target=work, args=(n,)) for n in range(options.jobs)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    for name in sorted({str(row["file"]) for row in results}):
        rows = [row for row in results if row["file"] == name]
        print(f"{name}\t{sum(r['outcome'] == 'survived' for r in rows)} of {len(rows)} survived")
    survived = sum(row["outcome"] == "survived" for row in results)
    print(f"{survived} of {len(results)} mutants survived")


if __name__ == "__main__":
    main()
