"""What `pip install polanon` alone gives, tried in the environment that runs this file.

Run it with the Python of a new environment that holds the wheel, or the sdist, and nothing else:

    python -m venv .venv-bare
    .venv-bare/bin/pip install dist/polanon-*.whl
    .venv-bare/bin/python .github/smoke.py

The jobs that run the test suite install every extra, so there a core that needs one still works.
"""

import shutil
import subprocess
import sys
import sysconfig
from importlib.metadata import distributions, version
from pathlib import Path

import polanon
from polanon import Anonymizer, default_guards

TEXT = "Umowę podpisał Jan Kowalski, PESEL 50810112354, e-mail jan.kowalski@example.com."
MASKED = "Umowę podpisał <OSOBA_1>, PESEL <PESEL_1>, e-mail <EMAIL_1>."


def main() -> None:
    """Stop with a message at the first thing that is not as the README promises."""
    package = Path(polanon.__file__).resolve()
    if Path(sysconfig.get_path("purelib")).resolve() not in package.parents:
        sys.exit(f"polanon comes from {package}, not from this environment")
    installed = {d.metadata["Name"].lower() for d in distributions()}
    others = installed - {"polanon", "pip", "setuptools"}
    if others:
        sys.exit(f"the environment is to hold polanon alone, and holds {sorted(others)}")
    if version("polanon") != polanon.__version__:
        sys.exit(f"the package says {version('polanon')}, the code {polanon.__version__}")

    result = Anonymizer(default_guards(with_ner=False)).anonymize_sync(TEXT)
    if result.anonymized != MASKED:
        sys.exit(f"masked otherwise than expected: {result.anonymized!a}")
    if polanon.restore(result.anonymized, result.mapping) != TEXT:
        sys.exit("the masked text does not restore to what it was")

    # The command, as the installer wrote it for this system: polanon.exe on Windows.
    command = shutil.which("polanon", path=sysconfig.get_path("scripts"))
    if command is None:
        sys.exit("the installer wrote no polanon command")
    done = subprocess.run([command, TEXT], capture_output=True, check=False)  # noqa: S603
    if done.returncode or done.stdout.decode("utf-8").strip() != MASKED:
        sys.exit(f"the polanon command ended with {done.returncode}: {done.stdout + done.stderr!a}")

    python = ".".join(map(str, sys.version_info[:3]))
    print(f"polanon {polanon.__version__} works alone on {sys.platform}, Python {python}")


if __name__ == "__main__":
    main()
