"""The state of a stage: the plan, the goal branch and how far each task is.

Only this module reads and writes `stage.json`. The state is in the folder `.aok/` of the main checkout, which
git does not see:

  stage.json   the plan, plus `goal_branch`, `closing`, and `status` and `note` in each task
  lock         held by a command that changes the state or the goal branch
  checks/      the newest check of each task, see `merge.py`
  checkout/    a clean checkout for a test run, only there while it runs
"""
from __future__ import annotations

import fcntl
import graphlib
import json
import os
import re
import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path

from aok import compute

NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
TEST_TIMEOUT_S = 3600
OUTPUT_LINES = 60
NAMED_FILES = 20
# Claude Code makes the worktrees of the agents in the project. They are no uncommitted work of the owner.
HIDDEN = (b".aok/", b".claude/worktrees/")
NO_HOOKS = ("-c", "core.hooksPath=/dev/null")


class StateError(Exception):
    """The plan, the project or the saved state cannot be used."""


def project_root(cwd: Path) -> Path:
    """The main checkout, the same folder for all worktrees of a project."""
    return Path(git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")).parent


# --- a stage ---

def init_stage(root: Path, plan: dict) -> dict:
    """Makes the goal branch and the state. A refusal changes neither the project nor a saved stage."""
    with locked(root):
        _check_plan(plan)
        if _file(root).exists():
            stage = load(root)
            if _open(stage):
                raise StateError(f"there is an open stage: {stage['goal_branch']}")
        branch = f"aok/{plan['name']}"
        if git(root, "for-each-ref", f"refs/heads/{branch}"):
            raise StateError(f"the branch {branch} exists already, the plan needs another name")
        _check_no_uncommitted_work(root)
        # Not in the project itself: the tests may write to files of the owner, also to ones that git ignores.
        with clean_checkout(root) as checkout:
            passed, output = run_tests(root, plan["test_command"], cwd=checkout)
            left = changed_files(checkout)
        if not passed:
            raise StateError(f"the tests of the project already fail in a clean checkout, which has no files that git "
                             f"ignores:\n{output}")
        if left:
            raise StateError(f"the test command leaves files that git shows (is a line in .gitignore missing?):\n{left}")
        _check_no_uncommitted_work(root)  # the owner may have worked during the tests
        # Without hooks: one that fails would leave the branch without a state.
        git(root, *NO_HOOKS, "switch", "--quiet", "--create", branch, "HEAD")
        tasks = [{**task, "status": "todo", "note": None} for task in plan["tasks"]]
        save(root, {**plan, "goal_branch": branch, "closing": None, "tasks": tasks})
    return {"goal_branch": branch, "tasks": len(tasks)}


def next_tasks(root: Path) -> dict:
    stage = load(root)
    tasks = _open(stage)
    return {"goal_branch": stage["goal_branch"], "done": not tasks, "slots": compute.agent_slots(), "tasks": tasks}


def _open(stage: dict) -> list[dict]:
    return [task for task in stage["tasks"] if task["status"] == "todo"]


def _check_plan(plan: dict) -> None:
    _check_fields("the plan", plan, texts=["name", "test_command"], lists=["tasks"])
    _check_name("the plan name", plan["name"])
    if not plan["tasks"]:
        raise StateError("the plan has no tasks")
    needs = {}
    for number, task in enumerate(plan["tasks"], start=1):
        _check_fields(f"task {number}", task, texts=["id"], lists=[])
        name = task["id"]
        _check_name("the task id", name)
        if name in needs:
            raise StateError(f"the task id {name} is there twice")
        lists = ["criteria", "files", "depends_on"]
        _check_fields(f"task {name}", task, texts=["title", "instructions"], lists=lists)
        for field in lists:
            if not all(isinstance(item, str) for item in task[field]):
                raise StateError(f"task {name}: {field} must be a list of texts")
        if not task["criteria"]:
            raise StateError(f"task {name} has no criteria")
        needs[name] = task["depends_on"]
    for name, others in needs.items():
        for other in others:
            if other not in needs:
                raise StateError(f"task {name} depends on {other}, which is not in the plan")
    try:
        graphlib.TopologicalSorter(needs).prepare()
    except graphlib.CycleError as error:
        raise StateError(f"the tasks depend on each other in a circle: {', '.join(error.args[1])}") from error


def _check_fields(what: str, data: dict, texts: list[str], lists: list[str]) -> None:
    if not isinstance(data, dict):
        raise StateError(f"{what} is not a JSON object")
    for field in texts:
        if not isinstance(data.get(field), str) or not data[field].strip():
            raise StateError(f"{what}: {field} is missing or not a text")
    for field in lists:
        if not isinstance(data.get(field), list):
            raise StateError(f"{what}: {field} is missing or not a list")


def _check_name(what: str, name: str) -> None:
    if not NAME.fullmatch(name):
        raise StateError(f"{what} {name!r} must match ^{NAME.pattern}$")


# --- the project ---

def run_tests(root: Path, command: str, cwd: Path | None = None) -> tuple[bool, str]:
    """Runs the tests of the project as soon as the machine has room: (passed, end of the output).

    `cwd` is another checkout of the project to run them in.
    """
    result = compute.run(command, cwd=cwd or root, key=f"{root}: {command}", timeout_s=TEST_TIMEOUT_S)
    output = tail(result.stdout, result.stderr)
    if result.exit is None:
        output = f"the test run was ended: {result.reason}\n{output}"
    return result.exit == 0, output


def tail(stdout: str, stderr: str) -> str:
    """The last lines of both streams. A long stream does not push out the end of the other one."""
    out, err = stdout.splitlines(), stderr.splitlines()
    keep_err = min(len(err), max(OUTPUT_LINES // 2, OUTPUT_LINES - len(out)))
    keep_out = OUTPUT_LINES - keep_err
    return "\n".join(out[-keep_out:] + err[len(err) - keep_err:])


@contextmanager
def clean_checkout(root: Path, commit: str = "HEAD"):
    """A worktree of this commit for the time of the block."""
    folder = root / ".aok" / "checkout"
    remove_checkout(root, folder)  # a killed command leaves one
    try:
        git(root, *NO_HOOKS, "worktree", "add", "--quiet", "--detach", str(folder), commit)
        yield folder
    finally:
        remove_checkout(root, folder)


def remove_checkout(root: Path, folder: Path) -> None:
    """Never fails. When something stays, the next `git worktree add` names it."""
    # The folder first: git does not remove a worktree that is only half there, but it forgets one that is gone.
    shutil.rmtree(folder, ignore_errors=True)
    try:
        git(root, "worktree", "remove", "--force", "--force", str(folder))
    except StateError:
        pass


def _check_no_uncommitted_work(root: Path) -> None:
    if files := changed_files(root):
        raise StateError(f"the project has uncommitted work:\n{files}")


def changed_files(root: Path) -> str:
    """What `git status` shows, also when the owner has set it to hide untracked files."""
    lines = git(root, "-c", "core.quotePath=false", "status", "--porcelain", "--untracked-files=normal").splitlines()
    more = [f"and {len(lines) - NAMED_FILES} more"] if len(lines) > NAMED_FILES else []
    return "\n".join(lines[:NAMED_FILES] + more)


def git(cwd: Path, *args: str, close_fds: bool = True, timeout_s: float | None = None) -> str:
    """`close_fds=False`: git keeps the lock of `locked` until its end, also when this process is killed."""
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                              close_fds=close_fds, timeout=timeout_s)
    except subprocess.TimeoutExpired as error:
        raise StateError(f"git {' '.join(args)}: no result after {timeout_s:.0f} s") from error
    if done.returncode != 0:
        raise StateError(f"git {' '.join(args)}: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.rstrip("\n")


# --- files ---

def load(root: Path) -> dict:
    path = _file(root)
    try:
        stage = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise StateError(f"{root} has no stage") from error
    except ValueError as error:
        raise StateError(f"{path} is not valid JSON: {error}") from error
    _check_fields(str(path), stage, texts=["goal_branch"], lists=["tasks"])
    for task in stage["tasks"]:
        _check_fields(f"{path}: a task", task, texts=["id", "status"], lists=[])
    return stage


def save(root: Path, stage: dict) -> None:
    _make_folder(root)
    write_json(_file(root), stage)


def write_json(path: Path, data: dict) -> None:
    """A process that is killed here leaves the old or the new file, never a part."""
    path.parent.mkdir(exist_ok=True)
    new = path.with_suffix(".tmp")
    with open(new, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
        file.flush()
        os.fsync(file.fileno())
    new.replace(path)


@contextmanager
def locked(root: Path):
    """One command at a time. The system frees the lock when the process ends."""
    _make_folder(root)
    with open(root / ".aok" / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        os.set_inheritable(lock.fileno(), True)  # only for `git(..., close_fds=False)`
        yield


def _file(root: Path) -> Path:
    return root / ".aok" / "stage.json"


def _make_folder(root: Path) -> None:
    """The folder `.aok/`, hidden from git before it exists."""
    exclude = root / ".git" / "info" / "exclude"
    exclude.parent.mkdir(exist_ok=True)
    text = exclude.read_bytes() if exclude.exists() else b""
    if missing := [line for line in HIDDEN if line not in text.splitlines()]:
        with open(exclude, "ab") as file:
            file.write((b"" if not text or text.endswith(b"\n") else b"\n") + b"\n".join(missing) + b"\n")
    (root / ".aok").mkdir(exist_ok=True)
