import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def pytest_configure(config):
    config.addinivalue_line("markers", "integration: runs a real tool or a whole flow")


@pytest.fixture(autouse=True)
def state_dir(tmp_path_factory, monkeypatch):
    """No test reads or writes the real state folder of the machine."""
    folder = tmp_path_factory.mktemp("aok-state")
    monkeypatch.setenv("AOK_STATE_DIR", str(folder))
    monkeypatch.delenv("AOK_CODEX_LIMIT_FILE", raising=False)
    return folder


@pytest.fixture
def git():
    def call(folder, *args):
        done = subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        return done.stdout.rstrip("\n")
    return call


@pytest.fixture
def commit(git):
    def call(folder, files):
        for name, text in files.items():
            (folder / name).write_text(text)
        git(folder, "add", "--all")
        git(folder, "commit", "-q", "-m", "change")
    return call


@pytest.fixture
def project(tmp_path, monkeypatch, git, commit):
    """A git repo with one commit on `main` and tests that pass."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    folder = tmp_path / "project"
    git(tmp_path, "init", "-q", "-b", "main", str(folder))
    git(folder, "config", "user.name", "t")
    git(folder, "config", "user.email", "t@example.com")
    commit(folder, {
        ".gitignore": "__pycache__/\n",
        "calc.py": "def price():\n    return 2\n",
        "test_calc.py": "import unittest\n\nimport calc\n\n\nclass Test(unittest.TestCase):\n"
                        "    def test_price(self):\n        self.assertEqual(calc.price(), 2)\n",
    })
    return folder


@pytest.fixture
def plan():
    """plan("a", {"id": "b", "depends_on": ["a"]}, name="x"): what is not given gets a good value."""
    def call(*tasks, **fields):
        def full(task):
            given = {"id": task} if isinstance(task, str) else task
            return {"id": "a", "title": "A title", "instructions": "Do it", "criteria": ["It works"], "files": [],
                    "depends_on": [], **given}
        return {"name": "demo", "test_command": "python3 -m unittest -q", "tasks": [full(t) for t in tasks], **fields}
    return call


@pytest.fixture
def stage(project, plan):
    """The project with an open stage that has the tasks `a` and `b`."""
    from aok.state import init_stage
    init_stage(project, plan("a", "b"))
    return project


@pytest.fixture
def work(tmp_path, git, commit):
    """work(root, "x", {path: text}) commits the files on the new branch `x`, in a worktree, as a builder does."""
    def call(root, branch, files, start="HEAD"):
        tree = tmp_path / f"tree-{branch}"
        git(root, "worktree", "add", "-q", "-b", branch, str(tree), start)
        commit(tree, files)
        sha = git(tree, "rev-parse", "HEAD")
        git(root, "worktree", "remove", "--force", str(tree))
        return sha
    return call


class Codex:
    """What the fake `codex` and `uv` in `fakes/` do, and what they were called with."""

    def __init__(self, folder):
        self.script, self.log = folder / "codex.json", folder / "calls.jsonl"

    def does(self, *steps):
        """One entry for each call, see `fakes/codex`."""
        self.script.write_text(json.dumps(steps))

    def calls(self, tool="codex"):
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        return [call for call in map(json.loads, lines) if call["tool"] == tool]


@pytest.fixture
def codex(tmp_path_factory, monkeypatch):
    fake = Codex(tmp_path_factory.mktemp("codex"))
    monkeypatch.setenv("PATH", f"{Path(__file__).parent / 'fakes'}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(fake.log))
    monkeypatch.setenv("FAKE_CODEX", str(fake.script))
    return fake
