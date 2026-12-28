"""006 T7 and 007 T8: the file that makes GitHub run the tests. The real proof is a run on GitHub."""

import json
import re
import shlex
import subprocess
import sys

import pytest
import yaml

from policylens.search.embeddings import ROOT

FILE = ROOT / ".github/workflows/tests.yml"
TEXT = FILE.read_text(encoding="utf-8")
WORKFLOW = yaml.safe_load(TEXT)
STEPS = WORKFLOW["jobs"]["tests"]["steps"]
PAGE = WORKFLOW["jobs"]["page"]
PAGE_COMMANDS = [step["run"] for step in PAGE["steps"] if "run" in step]
[TEST_COMMAND] = [step["run"] for step in STEPS if "pytest" in step.get("run", "")]


def test_it_runs_on_every_push():
    assert WORKFLOW[True] == "push"  # YAML reads the word "on" as true


def test_it_has_no_key_and_can_only_read():
    assert "secrets" not in TEXT and "OPENAI" not in TEXT
    assert not [job for job in WORKFLOW["jobs"].values() if "env" in job or [step for step in job["steps"] if "env" in step]]
    assert WORKFLOW["permissions"] == {"contents": "read"}


def test_it_installs_from_the_lock_file_and_runs_every_test():
    assert "uv sync --locked" in [step.get("run") for step in STEPS]
    assert TEST_COMMAND == "uv run --locked pytest -rfEs --no-fold-skipped"  # no folder or filter, so nothing is left out
    assert not [step for step in STEPS if "continue-on-error" in step or "if" in step]


def test_the_page_job_installs_from_the_lock_file_and_runs_every_page_test():
    assert PAGE["defaults"]["run"]["working-directory"] == "frontend"
    assert PAGE_COMMANDS == [
        "npm ci",
        "npx playwright install --with-deps chromium webkit",
        "npm run build",
        "npm test -- --reporter=verbose",  # names each skipped test
        "npm run test:browser",
    ]
    assert not {"if", "continue-on-error", "needs"} & set(PAGE)
    assert not [step for step in PAGE["steps"] if "continue-on-error" in step or "if" in step]
    # What those commands stand for: every test, in both browsers, after checking the types.
    scripts = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))["scripts"]
    assert [scripts[name] for name in ("build", "test", "test:browser")] == ["tsc --noEmit && vite build", "vitest run", "playwright test"]
    settings = (ROOT / "frontend/playwright.config.ts").read_text(encoding="utf-8")
    assert 'name: "chromium"' in settings and 'name: "webkit"' in settings and "retries" not in settings


def test_page_tests_that_can_be_skipped_say_why_in_their_name():
    """The page's test tools print a skipped test's name, but not its reason."""
    skips = 0
    for file in (ROOT / "frontend/tests").rglob("*.ts*"):
        text = file.read_text(encoding="utf-8")
        found = len(re.findall(r"\bskip(?:If)?\(", text))
        skips += found
        assert found == text.count("(needs data/app, which isn't in git)"), file.name
        assert ".only(" not in text and ".fixme(" not in text
    assert skips == 2


def test_it_fetches_every_commit():
    """A test of the frozen questions reads them from an earlier commit."""
    [checkout] = [step for step in STEPS if step.get("uses", "").startswith("actions/checkout@")]
    assert checkout["with"]["fetch-depth"] == 0


def test_outside_steps_are_fixed_to_one_exact_version():
    used = [step["uses"] for job in WORKFLOW["jobs"].values() for step in job["steps"] if "uses" in step]
    assert used and all(re.fullmatch(r"[\w-]+/[\w-]+@[0-9a-f]{40}", one) for one in used)


@pytest.mark.parametrize("broken, code", [(False, 0), (True, 1)])
def test_the_command_names_each_skipped_test_and_fails_on_a_broken_one(tmp_path, broken, code):
    (tmp_path / "test_small.py").write_text(
        "import pytest\n"
        "@pytest.mark.parametrize('n', [1, 2])\n"
        "def test_private(n):\n    pytest.skip('file not in git')\n"
        f"def test_simple():\n    assert {not broken}\n"
    )
    options = shlex.split(TEST_COMMAND.split("pytest", 1)[1])
    command = [sys.executable, "-m", "pytest", *options, "--rootdir", str(tmp_path), "-c", "/dev/null", str(tmp_path)]
    done = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == code, done.stdout
    for number in (1, 2):
        assert re.search(rf"SKIPPED .*test_private\[{number}\].*file not in git", done.stdout)
    assert ("FAILED" in done.stdout and "test_simple" in done.stdout.split("short test summary")[1]) == broken
