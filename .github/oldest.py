"""Print the oldest release of every package the extras allow, as constraints for pip.

    python .github/oldest.py > oldest.txt
    pip install ".[dev,docs]" --constraint oldest.txt

A plain install takes the newest releases, so a lower bound that is wrong shows on the machine of
the first user who already has an old one. The bounds are read from pyproject.toml: there is no
second list to keep.
"""

import re
import tomllib
from pathlib import Path


def oldest(project: dict) -> dict[str, str]:
    """Return package -> the lower bound its extras declare; `dev` is for contributors alone."""
    found: dict[str, str] = {}
    for extra, requirements in project["optional-dependencies"].items():
        for requirement in requirements if extra != "dev" else []:
            bound = re.fullmatch(r"([\w.-]+)>=([\d.]+)(,<[\d.]+)?", requirement)
            if bound is None:
                raise SystemExit(f"{extra}: {requirement!r} has no lower bound this can read")
            name, version = bound[1], bound[2]
            if found.setdefault(name, version) != version:
                raise SystemExit(f"{name}: {found[name]} in one extra and {version} in another")
    return found


if __name__ == "__main__":
    pyproject = Path(__file__).parents[1] / "pyproject.toml"
    declared = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]
    for package, lowest in sorted(oldest(declared).items()):
        print(f"{package}=={lowest}")
