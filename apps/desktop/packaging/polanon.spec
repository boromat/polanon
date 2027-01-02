# The one-folder build of PolAnon Desktop, for the system it runs on. build.py calls it:
#
#     python apps/desktop/packaging/build.py
#
# With POLANON_CONSOLE=1 the Windows program is built with a console, to see what a broken one says.
# ruff: noqa
import os
import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

HERE = Path(SPECPATH)
DESKTOP = HERE.parent
APPS = DESKTOP.parent
MODEL = "pl_core_news_md"
VERSION = metadata.version("polanon-desktop")


def distributions(*roots):
    """Every package the app needs on this system, by following what each one requires."""
    found = {}
    waiting = [Requirement(root) for root in roots]
    seen = set()
    while waiting:
        wanted = waiting.pop()
        key = (wanted.name.lower().replace("_", "-"), frozenset(wanted.extras))
        if key in seen:
            continue
        seen.add(key)
        try:
            package = metadata.distribution(wanted.name)
        except metadata.PackageNotFoundError:
            continue
        found[key[0]] = package
        for line in package.requires or ():
            needed = Requirement(line)
            if needed.marker is None or any(
                needed.marker.evaluate({"extra": extra}) for extra in (*wanted.extras, "")
            ):
                waiting.append(needed)
    return found


def licences(target):
    """Write the licence of everything in the folder: ours, the engine's, Python's and the rest."""
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    shutil.copy2(APPS / "LICENSE", target / "PolAnon-Desktop.txt")
    shutil.copy2(APPS.parent / "LICENSE", target / "polanon.txt")
    for python in (Path(sys.base_prefix) / "LICENSE.txt", Path(os.__file__).parent / "LICENSE.txt"):
        if python.is_file():
            shutil.copy2(python, target / "Python.txt")
            break
    else:
        raise SystemExit("Python's licence is not where it is looked for")
    lines = []
    for name, package in sorted(PACKAGES.items()):
        about = package.metadata
        licence = about.get("License-Expression") or (about.get("License") or "").split("\n")[0]
        if not licence:
            kinds = [c for c in about.get_all("Classifier") or () if c.startswith("License ::")]
            licence = "; ".join(kind.rsplit(" :: ", 1)[1] for kind in kinds) or "see its page"
        lines.append(f"{name} {package.version}: {licence}")
        if name in ("polanon", "polanon-desktop"):
            continue
        for file in package.files or ():
            if ".dist-info" in str(file) and any(
                word in file.name.upper() for word in ("LICENSE", "LICENCE", "COPYING", "NOTICE")
            ):
                source = Path(package.locate_file(file))
                if source.is_file():
                    folder = target / name
                    folder.mkdir(exist_ok=True)
                    shutil.copy2(source, folder / file.name)
    (target / "PACKAGES.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def version_resource():
    """What Windows shows under Properties, Details."""
    from PyInstaller.utils.win32 import versioninfo as v

    # Windows takes numbers alone: 1.0.0 of 1.0.0rc1.
    numbers = (*map(int, re.match(r"(\d+)\.(\d+)\.(\d+)", VERSION).groups()), 0)
    fields = {
        "CompanyName": "BoroMat",
        "FileDescription": "PolAnon",
        "FileVersion": VERSION,
        "LegalCopyright": "BoroMat, GPL-3.0",
        "OriginalFilename": "PolAnon.exe",
        "ProductName": "PolAnon",
        "ProductVersion": VERSION,
    }
    table = v.StringTable("040904B0", [v.StringStruct(*field) for field in fields.items()])
    return v.VSVersionInfo(
        ffi=v.FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            v.StringFileInfo([table]),
            v.VarFileInfo([v.VarStruct("Translation", [0x409, 1200])]),
        ],
    )


KEYRING = {
    "win32": ["keyring.backends.Windows", "win32ctypes.pywin32.win32cred"],
    "darwin": ["keyring.backends.macOS", "keyring.backends.macOS.api"],
    "linux": ["keyring.backends.SecretService", "keyring.backends.kwallet", "secretstorage"],
}
PACKAGES = distributions("polanon-desktop[window]", MODEL)
licences(Path(workpath) / "licenses")

datas = [
    (str(DESKTOP / "polanon_desktop" / "static"), "polanon_desktop/static"),
    (str(Path(workpath) / "licenses"), "licenses"),
]
datas += [(str(file), "polanon_desktop/ui") for file in (APPS / "ui").glob("*.js")]
datas += [(str(file), "polanon_desktop/ui") for file in (APPS / "ui").glob("*.css")]
# spaCy finds the model, and the parts of a pipeline, by the metadata of the installed packages.
datas += collect_data_files(MODEL)
datas += collect_data_files("certifi")
for package in (MODEL, "spacy", "spacy-legacy", "spacy-loggers", "thinc", "polanon", "keyring"):
    datas += copy_metadata(package)

analysis = Analysis(
    [str(HERE / "launch.py")],
    pathex=[],
    datas=datas,
    hiddenimports=[
        MODEL,
        *collect_submodules("polanon"),
        # uvicorn finds its loop and its protocol by name.
        "uvicorn.loops.asyncio",
        "uvicorn.protocols.http.h11_impl",
        *collect_submodules("spacy_legacy"),
        *collect_submodules("spacy_loggers"),
        # Found by name when the program runs: where each system keeps its secrets.
        *KEYRING[sys.platform],
    ],
    runtime_hooks=[str(HERE / "runtime_hook.py")],
    # What the libraries would use if it were there. None of it is needed, and a build made in an
    # environment that has them would otherwise carry them.
    excludes=[
        "IPython", "cefpython3", "cupy", "gi", "jax", "matplotlib", "mxnet", "mypy", "onnxruntime",
        "pandas", "pip", "PyQt5", "PyQt6", "PySide2", "PySide6", "pytest", "qtpy", "scipy",
        "setuptools", "tensorflow", "tkinter", "torch", "transformers",
    ],
)

#: Left out: sources in C and Cython, tests, and the files that name the folder a package was built in
#: or installed from, as the lists of parts ("sboms") in wheels made with Rust do. thinc reads its .cu files when it starts, so they stay.
SOURCES = (".pyx", ".pxd", ".pyi", ".c", ".cpp", ".hh", ".h", ".jar", ".py")
INSTALLED = ("RECORD", "INSTALLER", "REQUESTED", "DELVEWHEEL", "direct_url.json")


def wanted(entry):
    path = Path(entry[0])
    return not (
        path.suffix in SOURCES or path.name in INSTALLED or {"tests", "__pycache__", "sboms"} & {*path.parts}
    )


analysis.datas = [entry for entry in analysis.datas if wanted(entry)]

exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="PolAnon",
    console=os.environ.get("POLANON_CONSOLE") == "1",
    icon=str(HERE / ("icon.icns" if sys.platform == "darwin" else "icon.ico")),
    version=version_resource() if sys.platform == "win32" else None,
    upx=False,
)
folder = COLLECT(exe, analysis.binaries, analysis.datas, name="PolAnon", upx=False)

if sys.platform == "darwin":
    app = BUNDLE(
        folder,
        name="PolAnon.app",
        icon=str(HERE / "icon.icns"),
        bundle_identifier="pl.boromat.polanon.desktop",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "PolAnon",
            "CFBundleDevelopmentRegion": "pl",
            "CFBundleLocalizations": ["pl", "en"],
            # numpy's wheels are built for it.
            "LSMinimumSystemVersion": "14.0",
            "NSHighResolutionCapable": True,
            # The page comes from the program's own server on 127.0.0.1, over plain HTTP.
            "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        },
    )
