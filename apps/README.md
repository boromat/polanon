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

## Running PolAnon Desktop

There are no installers yet. From the root of the repository, with Python 3.11 or newer:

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
  the browser and in the program. The window is the system's own web view, WebView2 on Windows; what
  that component of the system does by itself is outside the program, and outside the count.
- The table of labels is in memory alone. The files you add lie in a temporary directory, which is
  deleted when the program ends. A program that is killed, or a computer that loses power, leaves that
  directory behind: it is called `polanon-desktop-` and something, among the system's temporary files.
- The page is served on `127.0.0.1` only, under an address with a secret made for that run. Anyone who
  has that address while the program runs can use it, so do not pass it on.
- One page works at a time. Open a second one, and the first stops and its files are deleted.

## Tests

```bash
pip install -e "apps/desktop[dev]"
python -m playwright install chromium
python -m pytest apps/desktop/tests
```

`test_session.py` and `test_server.py` need no browser; `test_ui.py` drives the page in one. All data in
them is invented.

## Licence

`apps/` is licensed under the [GNU General Public License, version 3](LICENSE); the engine is MIT. The
name and logo PolAnon are not covered by the code licences. A contribution to `apps/` needs the
agreement `CONTRIBUTING.md` describes.
