# Contributing

Bug reports, missed values, new detectors and new languages are all welcome.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,ner,judge]"
python -m spacy download pl_core_news_md
pre-commit install
```

**This install skips the tests of DOCX, XLSX and PDF files, of the gateway's server, of Haystack, of
the arbiter's packages and of the examples:** `pytest` passes and only lists them as skipped (`-rs`
says why). Install what you touch:

| You touch | Add |
|---|---|
| `polanon/docs/` | `pip install -e ".[docs,ocr]"` |
| `polanon/gateway/` | `pip install -e ".[gateway]"` |
| `polanon/integrations/haystack.py`, the Haystack examples | `pip install -e ".[haystack]"` |
| `polanon/guards/arbiter.py`, `polanon/guards/_fastpdn.py` | `pip install -e ".[arbiter]"` |
| `examples/` | `pip install -e ".[docs]" anthropic openai` |

Or everything at once, as CI tests the wheel:

```bash
pip install -e ".[dev,ner,judge,arbiter,haystack,gateway,keyfile,docs,ocr]" anthropic openai
```

Two tests need a program pip does not install, and are skipped without it: a real scan needs
tesseract with its Polish data (`apt install tesseract-ocr tesseract-ocr-pol`), and the JavaScript
examples need Node.js. `tests/test_documentation.py` compares the table with what the tests skip.

## Quality bar

- `ruff check .`, `ruff format --check .`, `mypy polanon` and `pytest --cov` pass locally. CI runs
  them and the `pre-commit` hooks, then runs the whole suite against the built wheel with every
  extra, on Linux and Windows with Python 3.11, 3.12 and 3.13, and against the unpacked sdist. On
  the same systems and Pythons it installs the wheel and the sdist with no extra and masks a
  sentence. It runs every Monday too, with the newest release of each dependency.
- One job runs the suite with the oldest release of every package an extra allows, on Python 3.11.
  The versions are the lower bounds in `pyproject.toml`, so a new dependency needs one that works:
  `python .github/oldest.py` prints them.
- CI stops at a skipped test unless `.github/skipped.py` lists its reason. A test that cannot run
  on Windows, or needs a program CI does not install, gets its reason written there.
- `pre-commit run --all-files` passes too. After `pre-commit install` every commit runs it on the
  files you changed: whitespace and ends of files, YAML and TOML, large files, private keys, names
  that differ in case alone, conflict markers, actionlint for the workflows, ruff, ruff-format, and
  mypy on the whole package. The first run downloads the
  tools, Go for actionlint among them where it is not installed.
- ruff and mypy are pinned in the `dev` extra to the releases in `.pre-commit-config.yaml`;
  `pre-commit autoupdate` changes one, you change the other.
- The core imports nothing but the standard library at module level; spaCy, httpx and cryptography
  are loaded inside the functions that need them. `tests/test_layering.py` enforces it: it follows
  relative and indirect imports and those by name, and runs `import polanon` with nothing else to
  import. A package imported inside a function has to be named by an extra.
- Type hints on every signature, Google-style docstrings on the public API.
- Tests for every behaviour change, and no network in them: the judges are tested with
  `httpx.MockTransport`. Coverage stays at 90% or above.
- A change to detection is measured, not asserted: run `python benchmarks/run.py --ner` and
  `python benchmarks/run_agent.py --ner` before and after, and add a case worth keeping to
  `benchmarks/samples/` and `benchmarks/gold/`, or to the agent's calls in
  `benchmarks/agent_corpus.py`. `tests/test_benchmark.py` holds the current numbers as floors,
  `tests/test_agent_benchmark.py` what leaks and what is masked for nothing as bounds.
- Conventional Commits in the imperative mood, one logical change each:
  `feat(guards): recognise Czech VAT numbers`, `fix(pipeline): ...`, `docs: ...`, `test: ...`.
- Synthetic data only. No real person's name, identifier, document or log belongs in an issue, a
  test or a commit.
- `README.md` is English and `README.pl.md` is its Polish translation: a change to one is made to
  the other in the same commit. A Polish translation can be rough; the maintainer will polish it.

## The apps

`apps/` holds PolAnon Desktop and the interface the apps share; `apps/README.md` says how to run and
test them. `apps/` is licensed under GPL-3.0, the engine in `polanon/` under MIT. A contribution to
`apps/` needs your written agreement, in the pull request, that the author may also release it under
other terms: "I agree that BoroMat may also release this contribution under other terms." Without it
the change is not merged. The engine never imports anything from `apps/`, and neither of its packages
holds a file from there.

## Changes written with AI tools

Welcome, on the same terms as any other change. Say in the pull request that an AI tool wrote or
helped write it, and which one, so the review knows where to look. You answer for the change as if
you had typed it yourself: you have read every line, run the quality bar above, and can answer
questions about it. A pull request that nobody answers for after a review is closed.

## A value that was not masked

Open a *Something was not masked* issue with invented text of the same shape: a made-up name, a
PESEL with a valid checksum (50810112354), a fictional company. The shortest text that still shows
the miss is the most useful. A way to get a value that already has a token past the masking is a
security report instead: see `SECURITY.md`.

## A new detector

Subclass `Guard`, return `Span`s in original-text coordinates and respect the `enabled` set; the
README's *Adding a detector* section has a complete example. Score 1.0 for what a checksum, a label
or an official format vouches for and 0.85 for a statistical guess, and add the type to
`polanon/policy.py` if it should be built in.

## Version numbers

Until 1.0 the second number goes up only when something that worked stops working the same way: a
public name or signature that changes or goes away, a Python version that is dropped, or a new
scheme of stable pseudonyms, which gives an index built before other tokens than the questions
after it. New features and fixes go out under the third number, also when a fix changes what is
masked, since that is what it is for. Each release says in `CHANGELOG.md` which of these it is.
1.0.0 comes once the public API has settled.

A public name that gets a better one stays as an alias that raises `DeprecationWarning` and names the
new one, at least until the second number goes up. `tests/test_api_stability.py` lists the aliases.

## A release

Merge to `main`, then tag the merged commit. `release.yml` stops at a tag that is not on `main` or
does not match the version and `CHANGELOG.md`, or while entries are left under `[Unreleased]`, runs
all of CI on it, and only then publishes the wheel and the sdist that CI tested. A red job publishes nothing: PyPI never lets a version be
replaced. To try the packages before the merge:

```bash
pip install build && python -m build
python .github/contents.py dist
python -m venv .venv-bare
.venv-bare/bin/pip install dist/polanon-*.whl
.venv-bare/bin/python .github/smoke.py
```

`contents.py` compares both packages with what git tracks: a new file outside the folders in
`MANIFEST.in`, or one in `polanon/` that is not Python, is named there.

The tools that build the packages are pinned in `.github/build-requirements.txt`; its
first lines say how to write it again.
