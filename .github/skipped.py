"""Stop when a test was skipped for a reason nobody has allowed here.

    python -m pytest --junitxml=tests.xml
    python .github/skipped.py tests.xml                 (nothing may be missing)
    python .github/skipped.py tests.xml model mypy      (these two are known to be)

A skipped test is green, so an extra that no longer installs, a program that is not there or a file
of tests that finds no package looks like a run where all is well. The reasons are compared whole: a
new one stops CI until it is written below, or until the job installs what the test needs.
"""

import ast
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

#: What a job may leave out, by the name it gives to say so.
LEFT_OUT = {
    "model": {
        "pl_core_news_md is not installed",
        "the spaCy model is not installed",
        "could not import 'pl_core_news_md': No module named 'pl_core_news_md'",
    },
    "mypy": {"the type checker runs in the jobs that have it"},
    # The sdist does not hold them, so the tests that read them have nothing to read.
    "workflows": {"the workflows are not part of the sdist"},
}
#: On Windows alone: what the system does not have, and tesseract, which its machines lack. The jobs
#: on Linux install tesseract, so there the test of a real scan has to run.
WINDOWS = {
    "POSIX file modes",
    "POSIX files",
    "POSIX permissions",
    "bash there may be the one of WSL",
    "symbolic links need a privilege on Windows",
    "tesseract with its Polish data is not installed",
}


#: What no job has. FastPDN is not downloaded: its runtime reads a model made on the spot, and the
#: one test of what its real tokenizer returns runs where the model is exported.
NOWHERE = {"FastPDN is not exported here"}


def skipped(report: Path) -> list[tuple[str, str]]:
    """Return the test, or the whole file of tests, and the reason of everything skipped."""
    found = []
    for case in ET.parse(report).iter("testcase"):  # noqa: S314 - written by pytest a moment ago
        for skip in case.iter("skipped"):
            reason = skip.get("message", "")
            if reason == "collection skipped":
                # A whole file: its text is the path, the line and the reason, as a tuple.
                reason = ast.literal_eval(skip.text or "")[2].removeprefix("Skipped: ")
            found.append((f"{case.get('classname')}::{case.get('name')}".strip(":"), reason))
    return found


def problems(report: Path, left_out: list[str], system: str) -> list[str]:
    """Return every skipped test whose reason is not one of those allowed on this system."""
    allowed = NOWHERE | (WINDOWS if system == "win32" else set())
    for name in left_out:
        allowed |= LEFT_OUT[name]
    return [f"{test}: {reason}" for test, reason in skipped(report) if reason not in allowed]


def main() -> None:
    """Stop with the tests nobody allowed to be skipped, or count those that were allowed."""
    report, left_out = Path(sys.argv[1]), sys.argv[2:]
    if unknown := set(left_out) - set(LEFT_OUT):
        sys.exit(f"{sorted(unknown)} is none of {sorted(LEFT_OUT)}")
    if found := problems(report, left_out, sys.platform):
        sys.exit("skipped, and not allowed to be:\n" + "\n".join(found))
    print(f"{len(skipped(report))} tests or files skipped, each for a reason that is allowed")


if __name__ == "__main__":
    main()
