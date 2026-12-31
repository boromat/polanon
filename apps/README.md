# PolAnon apps

Programs for people who do not write code, built on the PolAnon engine.

| Directory | What it is |
|---|---|
| `ui/` | The interface the apps share: static files, no build step. It talks to an engine through one seam, described at the top of `tool.js` |
| `desktop/` | PolAnon Desktop: a window on your own computer that masks text and files before an AI sees them, and puts the real data back into its answer |

It is pseudonymisation, not anonymisation: whoever has the table of labels can bring the data back.

## Apart from the engine

The engine is the Python package in `polanon/`. The apps use it through its public API, as any program
would. Nothing from `apps/` goes into the packages on PyPI, `tests/test_packages.py` checks that, and
the engine never imports anything from here. The apps have their own version numbers, tests and
workflow, `.github/workflows/apps.yml`.

## Installing PolAnon Desktop

Installers are made for tags named `desktop-v1.0.0` and stand on the
[releases page](https://github.com/boromat/polanon/releases) beside those of the engine. None has been
released yet. They hold Python, the engine and the spaCy model, so nothing else has to be installed;
only scans and photos need [Tesseract](https://tesseract-ocr.github.io/).

| System | File | Where it goes | How to remove it |
|---|---|---|---|
| Windows 10 and 11 | `…-windows-x64-setup.exe` | `%LOCALAPPDATA%\Programs\PolAnon`, for your account alone and without an administrator, with an entry in the Start menu and, if you tick it, a shortcut on the desktop | Settings > Apps > Installed apps > PolAnon > Uninstall. It takes away all it installed |
| Windows, no installation | `…-windows-x64-portable.zip` | where you unpack it; start `PolAnon.exe` | delete the folder |
| macOS 14 or newer | `…-macos-arm64.dmg` (Apple processor), `…-macos-x86_64.dmg` (Intel) | where you drag it, usually Applications | drag PolAnon to the Trash |
| Linux, 64-bit | `…-linux-x86_64.AppImage` | it stays the one file you downloaded | delete the file |

**The files are not signed, so the system warns you the first time.** Get past it only for a file from the
releases page whose SHA-256 is the one in `SHA256SUMS.txt`.

- Windows: **More info**, then **Run anyway**. Smart App Control, or a company's administrator, may block
  an unsigned program altogether.
- macOS: try to open it once, then **System Settings > Privacy & Security > Open Anyway**.
- Linux: `chmod +x PolAnon-Desktop-*.AppImage`.

The first start may take half a minute, while the system's antivirus reads the new files. Later ones take
a few seconds.

The installer and the program send nothing anywhere and look for no updates. The program keeps no settings
and leaves nothing behind but what the section on your data below says.

On Windows the window needs Microsoft's WebView2, which is part of Windows 11 and of an updated Windows 10.
On Linux the page opens in the default browser, and a terminal opens beside it: Ctrl+C there, or closing
it, ends the program and deletes the files of the case.

What signing would take is in [`desktop/packaging/SIGNING.md`](desktop/packaging/SIGNING.md).

### Building the installers

On the system the installer is for, with Python 3.13, from the root of the repository, in an environment
of its own:

```bash
python -m venv .venv-installers && source .venv-installers/bin/activate   # Windows: .venv-installers\Scripts\activate
pip install ".[ner,docs,ocr]"
pip install "./apps/desktop[window]" -r apps/desktop/packaging/requirements.txt   # on Linux without [window]
python apps/desktop/packaging/build.py --package
python apps/desktop/packaging/smoke.py apps/desktop/dist/PolAnon-Desktop-*
```

The app is installed and not linked (no `-e`), so repeat the two `pip install` lines after a change of the
code. Windows also needs Inno Setup 6, `winget install JRSoftware.InnoSetup`; macOS and Linux need nothing
more, and on Linux `build.py` downloads the tool that makes the AppImage and checks its SHA-256. Without
`--package` it makes and checks only the program's folder. PowerShell does not expand the `*` in the last
line: name the files there.

`smoke.py` unpacks, mounts or installs each file, starts the program with `--self-test`, opens its page,
and looks for tests, caches and the build machine's paths among the files. On Windows it installs and
uninstalls PolAnon for real, and refuses to where it is installed already. `POLANON_CONSOLE=1` makes a
Windows build with a console, to see what a broken one says.

`.github/workflows/desktop-build.yml` does the same for every pull request that touches `apps/`. A release
is a tag on `main` that names the version in `desktop/polanon_desktop/__init__.py`, such as
`desktop-v1.0.0`; `desktop-release.yml` then makes a pre-release on GitHub with every file and its SHA-256.
Started by hand it builds the files and releases nothing.

## Running PolAnon Desktop from the source

From the root of the repository, with Python 3.11 or newer:

```bash
python -m venv .venv && source .venv/bin/activate      # on Windows: .venv\Scripts\activate
pip install -e ".[ner,docs,ocr]"
pip install -e "apps/desktop[window]"
python -m spacy download pl_core_news_md
python -m polanon_desktop
```

| Option | |
|---|---|
| `--browser` | open the default browser instead of a window; the app also does that without pywebview |
| `--no-window` | only serve the page, and print its address |
| `--lang pl`, `--lang en` | the language; by default Polish, or English on a system in another language |
| `--self-test` | mask an invented text and DOCX file without a window, and exit with 0 or 1 |

Without the spaCy model the app masks with the rules alone and says so. With
[Tesseract](https://tesseract-ocr.github.io/) and its Polish data installed it reads scans and photos.

## What it does with your data

- It connects to no other computer: no updates, no statistics. The page shows a count, measured both in
  the browser and in the program, where it is of what goes through Python's own sockets. The window is the system's own web view, WebView2 on Windows; what
  that component of the system does by itself is outside the program, and outside the count.
- The table of labels is in memory alone. A label shown once stands for the same value until the case
  ends, so an answer to a text you copied earlier comes back right. "Clear everything" ends the case:
  the text, the files and the labels are gone, and an old answer cannot be restored any more.
- A name known from the text or from any file is masked in all of them, and in the names of the files.
  A copy you downloaded before that is marked as changed. The names of files are read with the rules
  alone, so look at the name before you send a file.
- The files you add lie in a temporary directory, which is deleted when the program ends, also in the
  middle of masking. A program that is killed, or a computer that loses power, cannot do that: the
  files stay on the disk, as you added them, until PolAnon is started again. The next start deletes
  them. The directory is called `polanon-desktop-run-` and something, among the system's temporary
  files.
- The page is served on `127.0.0.1` only, under an address with a secret made for that run. The default
  browser gets an address that works once and for a minute; `--no-window` prints the one with the
  secret, so do not pass that on.
- One page works at a time. Open a second one, and the first stops and its files are deleted.

A text may have 200 000 characters and a file a million, about 400 pages: with the language model the
engine reads some 25 000 characters a second, so that is up to about ten seconds and a minute.

## Tests

```bash
pip install -e "apps/desktop[dev]"
python -m playwright install chromium
python -m pytest apps/desktop/tests
```

`test_ui.py` drives the page in a browser, and the others need none. All data in them is invented.

## Licence

`apps/` is licensed under the [GNU General Public License, version 3](LICENSE); the engine is MIT. The
name and logo PolAnon are not covered by the code licences. A contribution to `apps/` needs the
agreement `CONTRIBUTING.md` describes.
