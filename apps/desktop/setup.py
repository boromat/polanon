"""Copies the interface the apps share, apps/ui, and the licence into the wheel when it is built.

In a checkout, and in an editable install of one, the app reads it from apps/ui itself.
"""

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

HERE = Path(__file__).resolve().parent


class BuildWithInterface(build_py):
    """The ordinary build, and polanon_desktop/ui beside the modules."""

    def run(self) -> None:
        """Copy the interface after the package itself."""
        super().run()
        if self.editable_mode:
            return
        source = HERE.parent / "ui"
        if not (source / "tool.js").is_file():
            raise SystemExit("apps/ui is not beside apps/desktop: build the wheel in a checkout")
        target = Path(self.build_lib) / "polanon_desktop" / "ui"
        target.mkdir(parents=True, exist_ok=True)
        for file in (*source.glob("*.js"), *source.glob("*.css")):
            shutil.copy2(file, target / file.name)
        shutil.copy2(HERE.parent / "LICENSE", target.parent / "LICENSE")


setup(cmdclass={"build_py": BuildWithInterface})
