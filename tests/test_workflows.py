"""What CI and the release promise, read from their files: nothing here runs a workflow.

A job that names its test files by hand, an extra no job installs or a release that does not wait
for the tests all look fine until something gets out. The sdist has no workflows, so there these
tests are skipped.
"""

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
if not WORKFLOWS.is_dir():
    pytest.skip("the workflows are not part of the sdist", allow_module_level=True)


def _read(name):
    workflow = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    # YAML 1.1 reads the key `on` as true.
    return workflow[True], workflow["jobs"]


CI_EVENTS, CI = _read("ci.yml")
RELEASE_EVENTS, RELEASE = _read("release.yml")
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
PROJECT = PYPROJECT["project"]
HOOKS = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))["repos"]
#: A list: both files have a job called docker.
JOBS = [*CI.items(), *RELEASE.items()]
SYSTEMS = {"ubuntu-latest", "windows-latest"}
PYTHONS = {
    c.rsplit(" ", 1)[1] for c in PROJECT["classifiers"] if re.search(r"Python :: 3\.\d+$", c)
}


def _commands(job):
    return "\n".join(step.get("run", "") for step in job["steps"])


def _actions(job):
    return [step["uses"].split("@")[0] for step in job["steps"] if "uses" in step]


def _script(name):
    """A script of .github/, imported from its file: the folder is no package."""
    spec = importlib.util.spec_from_file_location(name, ROOT / ".github" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _needs(job):
    needs = job.get("needs", [])
    return {needs} if isinstance(needs, str) else set(needs)


def test_the_wheel_is_tested_with_every_extra_python_and_system():
    job = CI["wheel"]
    extras = re.search(r"\$\{wheel\}\[([\w,]+)\]", _commands(job)).group(1).split(",")
    assert set(extras) == set(PROJECT["optional-dependencies"]) - {"dev"}
    assert set(job["strategy"]["matrix"]["python"]) == PYTHONS
    assert set(job["strategy"]["matrix"]["os"]) == SYSTEMS
    # PowerShell, the shell of Windows, goes on after a command that failed.
    assert job["defaults"]["run"]["shell"] == "bash"


def test_every_place_that_names_a_python_agrees_with_requires_python():
    """The matrix was compared with the classifiers alone, and pip reads neither."""
    oldest = re.fullmatch(r">=(3\.\d+)", PROJECT["requires-python"])[1]
    minors = sorted(int(python.split(".")[1]) for python in PYTHONS)
    assert f"3.{minors[0]}" == oldest
    assert minors == list(range(minors[0], minors[-1] + 1)), "a Python is left out in the middle"
    assert PYPROJECT["tool"]["mypy"]["python_version"] == oldest
    assert PYPROJECT["tool"]["ruff"]["target-version"] == f"py{oldest.replace('.', '')}"

    named = {
        str(step["with"]["python-version"])
        for _, job in JOBS
        for step in job.get("steps", [])
        if "python-version" in step.get("with", {})
    } - {"${{ matrix.python }}"}
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    images = re.findall(r"^FROM python:(3\.\d+)", dockerfile, re.MULTILINE)
    assert len(images) == 2
    assert named | set(images) <= PYTHONS


def test_no_job_can_be_red_and_let_the_release_through():
    """A called workflow is green when a job in it was skipped or told to ignore its errors."""
    for name, job in JOBS:
        assert not {"if", "continue-on-error"} & set(job), name
        for step in job.get("steps", []):
            assert not {"if", "continue-on-error"} & set(step), f"{name}: {step.get('name')}"
            script = re.sub(r"\$\{\{.*?\}\}", "x", step.get("run", ""))
            assert not re.search(r"\|\||\bset \+|;\s*(true|:|exit 0)\s*$", script, re.M), name
            # Named, bash runs with pipefail; unnamed, `pytest | tee` passes whatever pytest says.
            shell = job.get("defaults", {}).get("run", {}).get("shell")
            assert "| tee" not in script or shell == "bash", name
        # An `exclude` takes a system out of a matrix whose lists still name it.
        assert set(job.get("strategy", {}).get("matrix", {})) <= {"os", "python"}, name


def test_the_oldest_packages_are_the_ones_the_extras_declare():
    """CI had some of the lower bounds in lists of its own; pytesseract's never worked."""
    job = CI["oldest"]
    commands = _commands(job)
    extras = re.search(r'"\.\[([\w,]+)\]"', commands)[1].split(",")
    assert set(extras) == set(PROJECT["optional-dependencies"])
    assert "python .github/oldest.py | tee oldest.txt" in commands
    assert "--constraint oldest.txt" in commands
    pinned = [n for n, job in CI.items() if re.search(r"[\w\]]==\d", _commands(job))]
    assert pinned == [], "a bound written here as well is one that can differ"

    bounds = _script("oldest").oldest(PROJECT)
    declared = {
        re.match(r"[\w.-]+", requirement)[0]
        for extra, requirements in PROJECT["optional-dependencies"].items()
        if extra != "dev"
        for requirement in requirements
    }
    assert set(bounds) == declared


def test_the_oldest_release_is_the_lower_bound():
    extras = {"a": ["one>=1.2", "two-x>=3.0,<4"], "b": ["one>=1.2"], "dev": ["ruff==1"]}
    oldest = _script("oldest").oldest
    assert oldest({"optional-dependencies": extras}) == {"one": "1.2", "two-x": "3.0"}
    with pytest.raises(SystemExit, match=r"one: 1.2 in one extra and 1.3 in another"):
        oldest({"optional-dependencies": {**extras, "b": ["one>=1.3"]}})


@pytest.mark.parametrize("requirement", ["httpx", "httpx==0.27", "httpx<1"])
def test_a_requirement_without_a_lower_bound_is_not_passed_over(requirement):
    project = {"optional-dependencies": {"judge": [requirement], "dev": ["ruff==1"]}}
    with pytest.raises(SystemExit, match="no lower bound"):
        _script("oldest").oldest(project)


def test_a_scan_is_read_by_tesseract_itself_somewhere():
    """Every job skipped the one test that nothing stands in for."""
    for name in ("docs", "oldest", "wheel", "package"):
        assert "tesseract-ocr tesseract-ocr-pol" in _commands(CI[name])
    assert "assert ready()" in _commands(CI["docs"])


@pytest.mark.parametrize(
    ("job", "left_out"),
    [("wheel", "mypy"), ("package", "workflows"), ("oldest", "model"), ("arbiter", "model")],
)
def test_a449_a_job_names_what_its_tests_may_skip(job, left_out):
    """Nobody read the skips of the sdist, and any line with `tesseract` in it was let through."""
    commands = _commands(CI[job])
    # A package too old, or not there at all, is a skipped test, and a skipped test is green.
    assert re.findall(r"skipped\.py\"? tests\.xml ?(.*)", commands) == [left_out]
    runs = [line for line in commands.splitlines() if re.search(r"\bpytest .*tests\.xml", line)]
    assert len(runs) == 1
    assert commands.index("--junitxml=tests.xml") < commands.index("skipped.py")


#: pytest's own report: a test skipped by its mark, one inside, a whole file, and one that passed.
SKIPS = """
import pytest

@pytest.mark.skipif(True, reason={reason!r})
def test_marked(): pass

def test_inside(): pytest.skip({reason!r})

def test_passes(): pass
"""


@pytest.mark.parametrize(
    ("reason", "left_out", "system", "stops"),
    [
        ("tesseract with its Polish data is not installed", [], "linux", True),
        ("tesseract with its Polish data is not installed", [], "win32", False),
        ("could not import 'pytesseract': No module named 'pytesseract'", ["mypy"], "win32", True),
        ("could not import 'onnxruntime': No module named 'onnxruntime'", ["model"], "linux", True),
        ("pl_core_news_md is not installed", ["model"], "linux", False),
        ("pl_core_news_md is not installed", ["mypy"], "linux", True),
        ("POSIX file modes", [], "linux", True),
        ("Node.js is not on the PATH", ["model", "mypy", "workflows"], "win32", True),
    ],
)
def test_a449_a_skip_nobody_allowed_stops_the_job(tmp_path, reason, left_out, system, stops):
    (tmp_path / "test_some.py").write_text(SKIPS.format(reason=reason), encoding="utf-8")
    whole = f"import pytest\npytest.skip({reason!r}, allow_module_level=True)\n"
    (tmp_path / "test_whole.py").write_text(whole, encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=tests.xml"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
    )
    script = _script("skipped")
    assert len(script.skipped(tmp_path / "tests.xml")) == 3
    found = script.problems(tmp_path / "tests.xml", left_out, system)
    assert len(found) == (3 if stops else 0)
    assert all(line.endswith(reason) for line in found)


def test_a449_every_reason_windows_alone_has_is_known():
    """Nothing ran on Windows yet, so its reasons are read from the tests."""
    script = _script("skipped")
    marks = re.compile(
        r"skipif\(\s*(?:sys\.platform == \"win32\"|os\.name != \"posix\"),\s*reason=\"([^\"]+)\""
    )
    found = {
        reason
        for path in (ROOT / "tests").glob("*.py")
        for reason in marks.findall(path.read_text(encoding="utf-8"))
    }
    assert found == {reason for reason in script.WINDOWS if "tesseract" not in reason}


TRACKED = {"polanon/__init__.py", "polanon/py.typed", "README.pl.md", ".github/workflows/ci.yml"}


@pytest.mark.parametrize(
    ("wheel", "sdist", "requires", "says"),
    [
        (set(), set(), "", []),
        ({"-polanon/py.typed"}, set(), "", ["the wheel lacks polanon/py.typed"]),
        (set(), {"-README.pl.md"}, "", ["the sdist lacks README.pl.md"]),
        ({"tests/x.py"}, set(), "", ["the wheel holds tests/x.py, which git does not track"]),
        (set(), {"docs/.env"}, "", ["the sdist holds docs/.env, which git does not track"]),
        (set(), set(), "Requires-Dist: httpx>=1\n", ["the wheel requires httpx>=1 of everyone"]),
    ],
)
def test_a_package_that_differs_from_the_repository_is_not_passed_on(
    tmp_path, wheel, sdist, requires, says
):
    def held(names, changes):
        return names - {c[1:] for c in changes if c[0] == "-"} | {c for c in changes if c[0] != "-"}

    about = f"Name: polanon\nRequires-Dist: spacy>=3.7; extra == 'ner'\n{requires}\n"
    with zipfile.ZipFile(tmp_path / "polanon-1-py3-none-any.whl", "w") as archive:
        for name in held({n for n in TRACKED if n.startswith("polanon/")}, wheel):
            archive.writestr(name, "")
        archive.writestr("polanon-1.dist-info/METADATA", about)
    with tarfile.open(tmp_path / "polanon-1.tar.gz", "w:gz") as archive:
        shipped = {n for n in TRACKED if not n.startswith(".github/")} | {"PKG-INFO"}
        for name in held(shipped, sdist):
            archive.addfile(tarfile.TarInfo(f"polanon-1/{name}"))
    assert _script("contents").problems(tmp_path, TRACKED) == says


def test_the_packages_are_compared_with_the_repository_before_anything_uses_them():
    steps = [str(step) for step in CI["build"]["steps"]]
    compare = next(i for i, step in enumerate(steps) if ".github/contents.py dist" in step)
    upload = next(i for i, step in enumerate(steps) if "actions/upload-artifact" in step)
    assert compare < upload


def test_the_image_is_tried_on_every_processor_it_is_published_for():
    """The one for ARM was first built by the release, when PyPI already had the version."""
    published = next(
        step["with"]["platforms"]
        for step in RELEASE["docker"]["steps"]
        if "with" in step and "platforms" in step["with"]
    )
    machines = {"linux/amd64": "ubuntu-latest", "linux/arm64": "ubuntu-24.04-arm"}
    tried = CI["docker"]["strategy"]["matrix"]["os"]
    assert sorted(tried) == sorted(machines[platform] for platform in published.split(","))


def test_the_packages_are_tried_alone_on_every_python_and_system():
    job = CI["alone"]
    assert set(job["strategy"]["matrix"]["python"]) == PYTHONS
    assert set(job["strategy"]["matrix"]["os"]) == SYSTEMS
    commands = _commands(job)
    assert "dist/polanon-*.whl dist/polanon-*.tar.gz" in commands
    assert ".github/smoke.py" in commands
    assert not re.search(r"\[\w", commands), "an extra would hide what the core needs"


def test_the_sdist_runs_the_whole_suite_with_every_extra():
    """A list of files, kept by hand, left out the tests of the documentation's examples."""
    commands = _commands(CI["package"])
    extras = re.search(r'"\.\[([\w,]+)\]"', commands).group(1).split(",")
    assert set(extras) == set(PROJECT["optional-dependencies"])
    assert "-m pytest" in commands
    assert "tests/" not in commands


def test_the_hooks_have_the_tools_the_quality_bar_has():
    """The hooks had older releases than CI, and mypy read the changed files alone."""
    revisions = {repo["repo"].rsplit("/", 1)[1]: repo["rev"] for repo in HOOKS}
    pins = dict(
        requirement.split("==")
        for requirement in PROJECT["optional-dependencies"]["dev"]
        if "==" in requirement
    )
    assert pins == {
        "ruff": revisions["ruff-pre-commit"].removeprefix("v"),
        "mypy": revisions["mirrors-mypy"].removeprefix("v"),
    }
    hooks = {hook["id"]: hook for repo in HOOKS for hook in repo["hooks"]}
    assert {"ruff-check", "ruff-format", "mypy", "actionlint"} <= set(hooks)
    # Whitespace, line ends and a marker of a conflict are seen by no linter in a Markdown file.
    assert {"trailing-whitespace", "end-of-file-fixer", "check-merge-conflict"} <= set(hooks)
    assert hooks["mypy"]["args"] == ["polanon"]
    assert hooks["mypy"]["pass_filenames"] is False


@pytest.mark.parametrize(("job", "group"), [("docs", "docs"), ("gateway", "gateway")])
def test_a164_the_job_of_an_extra_runs_every_test_file_of_it(job, group):
    assert f"tests/test_{group}*.py" in _commands(CI[job]).replace("docs_*", "docs*")


def test_ci_runs_the_hooks_the_arbiter_and_every_week():
    assert "pre-commit run --all-files" in _commands(CI["hooks"])
    assert "[dev,arbiter]" in _commands(CI["arbiter"])
    assert "test_arbiter_runtime.py" in _commands(CI["arbiter"])
    # A minute, an hour, any day of any month, one day of the week.
    assert re.fullmatch(r"\d+ \d+ \* \* [0-6]", CI_EVENTS["schedule"][0]["cron"])


def test_the_packages_are_built_once_and_those_files_are_tested():
    builders = [n for n, job in CI.items() if re.search(r"python -m build", str(job))]
    assert builders == ["build"]
    assert "--require-hashes" in _commands(CI["build"])
    # What the release downloads is what this one job made: nobody else puts files there.
    assert [n for n, job in JOBS if "upload-artifact" in str(job)] == ["build"]
    for name in ("wheel", "alone", "package"):
        assert _needs(CI[name]) == {"build"}
        assert "actions/download-artifact" in _actions(CI[name])


def test_nothing_is_published_before_the_tests_pass():
    assert RELEASE["tests"]["uses"] == "./.github/workflows/ci.yml"
    assert "workflow_call" in CI_EVENTS
    assert _needs(RELEASE["pypi"]) == {"check", "tests"}
    for name in set(RELEASE) - {"check", "tests", "pypi"}:
        assert _needs(RELEASE[name]) == {"pypi"}


def _starts(tag, patterns):
    """Whether a pushed tag starts a workflow: as on GitHub, the last pattern that fits wins."""
    starts = False
    for pattern in patterns:
        wanted = re.escape(pattern.removeprefix("!"))
        wanted = wanted.replace(r"\[0\-9\]\+", "[0-9]+").replace(r"\*", "[^/]*")
        if re.fullmatch(wanted, tag):
            starts = not pattern.startswith("!")
    return starts


@pytest.mark.parametrize(
    ("tag", "starts"),
    [
        ("v0.8.0", True),
        ("v10.20.30", True),
        ("v1.0.0rc1", True),
        ("desktop-v1.0.0", False),
        ("desktop-v0.8.0", False),
        ("v-desktop", False),
        ("vdesktop-1.0.0", False),
    ],
)
def test_only_a_tag_of_the_engine_publishes_it(tag, starts):
    """Pushing the tag is the whole release: one of an app would have put the engine on PyPI."""
    assert set(RELEASE_EVENTS) == {"push"}
    assert set(RELEASE_EVENTS["push"]) == {"tags"}
    assert _starts(tag, RELEASE_EVENTS["push"]["tags"]) is starts


def test_the_apps_are_tested_apart_from_the_engine():
    """A job of theirs in ci.yml would hold the engine's release back when it is red."""
    events, jobs = _read("apps.yml")
    called = {job["uses"].removeprefix("./") for job in jobs.values() if "uses" in job}
    assert called == {".github/workflows/desktop-build.yml"}
    assert events["pull_request"]["paths"] == [
        "apps/**",
        "polanon/**",  # the app is built on the engine of the same commit
        "pyproject.toml",
        ".github/workflows/apps.yml",
        *called,
    ]
    assert events["push"]["paths"] == events["pull_request"]["paths"]
    # A job that calls a workflow has no limit of its own: the jobs it calls do.
    timed = [job for job in jobs.values() if "uses" not in job]
    timed += _read("desktop-build.yml")[1].values()
    assert all(0 < job["timeout-minutes"] <= 120 for job in timed)
    assert "apps/" not in "".join(_commands(job) for job in CI.values())


def test_a_release_of_the_app_never_reaches_pypi():
    events, jobs = _read("desktop-release.yml")
    patterns = events["push"]["tags"]
    assert _starts("desktop-v1.0.0", patterns)
    assert not _starts("v1.0.0", patterns)
    everything = str(jobs) + str(_read("desktop-build.yml"))
    assert not re.search(r"pypi|twine|id-token", everything, re.IGNORECASE)
    # Started by hand, it builds and publishes nothing.
    writers = [name for name, job in jobs.items() if "write" in str(job.get("permissions"))]
    assert writers == ["publish"]
    assert jobs["publish"]["if"] == "github.event_name == 'push'"
    assert _needs(jobs["publish"]) == {"collect"}
    assert _needs(jobs["collect"]) == {"build"}
    assert _needs(jobs["build"]) == {"check"}
    assert "--prerelease" in _commands(jobs["publish"])


@pytest.mark.skipif(sys.platform == "win32", reason="bash there may be the one of WSL")
@pytest.mark.parametrize(("tagged", "passes"), [("main", True), ("older", True), ("side", False)])
def test_a_tag_that_is_not_on_main_stops_the_release(tmp_path, tagged, passes):
    """The script itself, in a repository made here and cloned as checkout leaves it."""

    def git(folder, *arguments):
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.com"]
        subprocess.run(  # noqa: S603
            ["git", "-C", str(folder), *identity, *arguments],  # noqa: S607
            check=True,
            capture_output=True,
        )

    origin, clone = tmp_path / "origin", tmp_path / "clone"
    origin.mkdir()
    git(origin, "init", "-b", "main")
    git(origin, "commit", "--allow-empty", "-m", "one")
    git(origin, "tag", "older")
    git(origin, "checkout", "-b", "side")
    git(origin, "commit", "--allow-empty", "-m", "not merged")
    git(origin, "checkout", "main")
    git(origin, "commit", "--allow-empty", "-m", "two")
    git(tmp_path, "clone", str(origin), str(clone))
    git(clone, "checkout", "--detach", {"side": "origin/side"}.get(tagged, tagged))
    script = next(
        s["run"] for s in RELEASE["check"]["steps"] if s.get("name") == "The tag is on main"
    )
    done = subprocess.run(  # noqa: S603
        ["bash", "-e", "-c", script],  # noqa: S607
        cwd=clone,
        env={**os.environ, "GITHUB_REF_NAME": "v1.2.3"},
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert (done.returncode == 0) is passes, done.stderr
    assert ("v1.2.3 is not on main" in done.stdout) is not passes


def test_a110_what_pypi_reads_is_checked_before_it_is_published():
    assert "twine check --strict dist/*" in _commands(CI["package"])


def test_the_job_that_may_publish_runs_nothing_but_the_upload():
    trusted = [n for n, job in RELEASE.items() if "id-token" in job.get("permissions", {})]
    assert trusted == ["pypi"]
    assert "id-token" not in str(CI)
    assert _actions(RELEASE["pypi"]) == [
        "actions/download-artifact",
        "pypa/gh-action-pypi-publish",
    ]
    assert _commands(RELEASE["pypi"]).strip() == ""


def test_every_action_is_pinned_to_a_commit():
    for path in WORKFLOWS.glob("*.yml"):
        for action in re.findall(r"uses: (\S+)", path.read_text(encoding="utf-8")):
            assert action.startswith("./") or re.search(r"@[0-9a-f]{40}$", action), action


def test_no_job_can_hang_for_the_six_hours_github_allows():
    """The wheel's tests on Windows waited once for a password nobody would type."""
    unlimited = [
        name
        for name, job in JOBS
        if "steps" in job and not 0 < job.get("timeout-minutes", 0) <= 120
    ]
    assert unlimited == []


def test_a242_the_image_is_built_with_the_pinned_tools():
    """The job that publishes the image may write to the registry, and took the newest `build`."""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "--require-hashes -r build-requirements.txt" in dockerfile
    assert "python -m build --wheel --no-isolation" in dockerfile
    allowed = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    for line in re.findall(r"^COPY (?!--from)(.+) \S+$", dockerfile, re.MULTILINE):
        for source in line.split():
            assert f"!{source}" in allowed or f"!{source}/" in allowed, f"{source} is left out"


@pytest.mark.skipif(sys.platform == "win32", reason="bash there may be the one of WSL")
@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_every_script_of_the_workflows_is_one_bash_can_read():
    for name, job in JOBS:
        for step in job.get("steps", []):
            script = re.sub(r"\$\{\{.*?\}\}", "x", step.get("run", ""))
            done = subprocess.run(["bash", "-n"], input=script.encode(), capture_output=True)  # noqa: S607
            # A here-document without its end is only a warning.
            assert (done.returncode, done.stderr) == (0, b""), f"{name}: {done.stderr.decode()}"


def _python_of(job, folder, tag):
    """Run the Python inside a job's script in this folder, as the job does for the tag."""
    script = re.search(r"<<'PY'\n(.*?)\nPY$", _commands(job), re.MULTILINE | re.DOTALL)[1]
    return subprocess.run(  # noqa: S603 - the workflow's own script
        [sys.executable, "-X", "utf8", "-", tag],
        input=script,
        capture_output=True,
        encoding="utf-8",
        cwd=folder,
        check=False,
    )


@pytest.mark.parametrize(
    ("tag", "heading", "says"),
    [
        ("1.2.3", "## [1.2.3] - 2030-01-31", None),
        ("1.2.4", "## [1.2.4] - 2030-01-31", "tag v1.2.4 does not match polanon 1.2.3"),
        ("1.2.3", "## [Unreleased]", "CHANGELOG.md has no '## [1.2.3]' section"),
        ("1.2.3", "## [1.2.3]", "CHANGELOG.md has no release date for 1.2.3"),
        ("1.2.3", "## [Unreleased]\n\n## [1.2.3] - 2030-01-31", None),
        (
            "1.2.3",
            "## [Unreleased]\n\n### Fixed\n\n- x\n\n## [1.2.3] - 2030-01-31",
            "CHANGELOG.md still has entries under [Unreleased]",
        ),
    ],
)
def test_a_release_stops_at_a_tag_the_code_or_the_changelog_does_not_know(
    tmp_path, tag, heading, says
):
    """These scripts run on a tag alone, so nothing else tries them before a release."""
    (tmp_path / "polanon").mkdir()
    (tmp_path / "polanon" / "__init__.py").write_text('__version__ = "1.2.3"\n', encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text(f"# Changelog\n\n{heading}\n\n- ł\n", encoding="utf-8")
    done = _python_of(RELEASE["check"], tmp_path, tag)
    assert (done.returncode == 0) is (says is None), done.stderr
    assert says is None or says in done.stderr


def test_the_notes_of_a_release_are_its_section_of_the_changelog(tmp_path):
    newest, older = "## [1.2.3] - 2030-01-31\n\n- żółw\n", "## [1.2.2] - 2030-01-01\n\n- x\n"
    changelog = f"# Changelog\n\n{newest}\n{older}"
    (tmp_path / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    done = _python_of(RELEASE["github"], tmp_path, "1.2.3")
    assert (done.returncode, done.stdout) == (0, "- żółw\n"), done.stderr
    done = _python_of(RELEASE["github"], ROOT, "0.5.2")
    assert done.returncode == 0
    assert "###" in done.stdout
    assert not re.search(r"^## ", done.stdout, re.MULTILINE)
