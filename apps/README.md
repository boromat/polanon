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
