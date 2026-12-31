"""Gets checked work onto the goal branch, one task at a time, and takes a bad merge back.

  .aok/checks/<task id>.json   the newest check of a task

While a merge is not tested, `closing` in the state names the task and the commit before the merge.
When the process is killed, the next command that changes the goal branch or reads the open tasks
finds it and takes the merge back.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from aok.compute import ComputeError
from aok.state import (NO_HOOKS, StateError, changed_files, clean_checkout, git, load, locked, next_tasks, run_tests,
                       save, write_json)

# What could keep running after the merge, and with it the lock.
NO_DAEMONS = ("-c", "gc.auto=0", "-c", "maintenance.auto=false", "-c", "core.fsmonitor=false")
FAILURES = (StateError, ComputeError, OSError)


# --- checks ---

def record_check(root: Path, task_id: str, sha: str, verdict: str, findings: str, checker: str) -> None:
    """Each task has its own file, so checks may run at the same time. It takes no lock."""
    stage = load(root)
    task = find_task(stage, task_id)
    if verdict not in ("pass", "fail"):
        raise StateError(f"the verdict {verdict!r} is not pass or fail")
    write_json(_check_file(root, task_id), {"sha": commit_id(root, sha), "verdict": verdict, "findings": findings,
                                            "checker": checker, "of": _checked_text(stage, task)})


def passed_check(root: Path, task_id: str) -> str | None:
    stage = load(root)
    task, path = find_task(stage, task_id), _check_file(root, task_id)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        passed = record["verdict"] == "pass" and record["of"] == _checked_text(stage, task)
        return record["sha"] if passed else None
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError) as error:
        raise StateError(f"{path} is not a check record: {error!r}") from error


def _check_file(root: Path, task_id: str) -> Path:
    return root / ".aok" / "checks" / f"{task_id}.json"


def _checked_text(stage: dict, task: dict) -> dict:
    """A later stage can have a task with the same id. A check does not count for that one."""
    return {"goal_branch": stage["goal_branch"], **{key: task.get(key) for key in ("title", "instructions", "criteria")}}


# --- closing steps ---

def close(root: Path, task_id: str, sha: str) -> dict:
    """Merges the checked commit of a task when the tests pass with it. Otherwise the goal branch stays as it was."""
    find_task(load(root), task_id)
    with locked(root):
        try:
            return _close(root, task_id, sha)
        except FAILURES as error:
            return _answer("error", str(error))


def give_up(root: Path, task_id: str, reason: str) -> dict:
    find_task(load(root), task_id)
    with locked(root):
        try:
            recover(root)
        except StateError as error:
            return _answer("error", str(error))
        stage = load(root)
        task = find_task(stage, task_id)
        if task["status"] == "merged":
            return _answer("error", f"task {task_id} is already merged")
        task.update(status="not_done", note=reason)
        save(root, stage)
    return _answer("not_done", reason)


def open_tasks(root: Path) -> dict:
    load(root)  # without a stage there is no folder for the lock
    with locked(root):
        recover(root)
        out = next_tasks(root)
        for task in out["tasks"]:
            sha = passed_check(root, task["id"])
            if sha and _says_yes(root, "cat-file", "-e", f"{sha}^{{commit}}"):
                task["checked"] = {"sha": sha}
    return out


def _close(root: Path, task_id: str, sha: str) -> dict:
    recover(root)
    stage = load(root)
    task = find_task(stage, task_id)
    if task["status"] == "merged":
        return _answer("merged", f"task {task_id} was already merged")
    if task["status"] != "todo":
        raise StateError(f"task {task_id} was given up: {task.get('note')}")
    if not _on_goal_branch(root, stage):
        raise StateError(f"the goal branch {stage['goal_branch']} is not checked out in {root}")
    if files := changed_files(root):
        raise StateError(f"the project has uncommitted work:\n{files}")
    commit, passed = commit_id(root, sha), passed_check(root, task_id)
    if commit != passed:
        raise StateError(f"there is no passed check for {commit}" + (f". The check passed for {passed}" if passed else ""))

    before = commit_id(root, "HEAD")
    _check_nothing_in_the_way(root, f"{before}...{commit}")
    stage["closing"] = {"task": task_id, "before": before}
    save(root, stage)
    try:
        answer = _merge_and_test(root, stage, task_id, commit)
        if answer["result"] == "merged":
            task["status"], stage["closing"] = "merged", None
            save(root, stage)
            return answer
    except FAILURES as error:
        answer = _answer("error", str(error))
    try:
        recover(root)
        if load(root)["closing"]:
            raise StateError(f"the goal branch {stage['goal_branch']} is not checked out. The merge is taken back "
                             "by the next command after it is")
    except StateError as error:
        return _answer("error", f"{error}\n\nThis came after the result {answer['result']}:\n{answer['detail']}")
    return answer


def _merge_and_test(root: Path, stage: dict, task_id: str, commit: str) -> dict:
    try:
        # The options win over settings of the owner such as `merge.ff` and `branch.<name>.mergeOptions`.
        # `_is_merge` needs the log of the branch.
        _change(root, "-c", "rerere.enabled=false", "-c", "core.logAllRefUpdates=true", "merge", "--no-ff", "--commit",
                "--no-squash", "--no-edit", "-m", message(task_id), commit)
    except StateError:
        if files := _paths(root, "diff", "--name-only", "--diff-filter=U"):
            return _answer("conflict", "conflicts in:\n" + "\n".join(files))
        raise
    merged = commit_id(root, "HEAD")
    with clean_checkout(root, merged) as checkout:
        passed, output = run_tests(root, stage["test_command"], cwd=checkout)
    if not passed:
        return _answer("tests_failed", output)
    if not _says_yes(root, "merge-base", "--is-ancestor", merged, f"refs/heads/{stage['goal_branch']}"):
        raise StateError(f"the merge {merged} left the goal branch during the tests")
    return _answer("merged", f"merge commit {merged}")


# --- undo ---

def recover(root: Path) -> None:
    """Takes back a merge that did not come to its end. The caller holds the lock.

    Work of the owner stays. When that is not possible, nothing changes and the error says why.
    """
    stage = load(root)
    closing = stage.get("closing")
    if not closing or not _on_goal_branch(root, stage):
        return
    before, subject = closing["before"], message(closing["task"])
    if _says_yes(root, "rev-parse", "--quiet", "--verify", "MERGE_HEAD"):
        text = root / git(root, "rev-parse", "--git-path", "MERGE_MSG")
        lines = text.read_text(encoding="utf-8", errors="replace").splitlines() if text.exists() else []
        if commit_id(root, "HEAD") != before or subject not in lines:
            raise StateError(f"cannot take back the merge of task {closing['task']}: there is another open merge in "
                             f"{root}. End it with `git merge --abort` first")
        _change(root, "merge", "--abort")
    elif commit_id(root, "HEAD") != before:
        if not _is_merge(root, stage, before, subject):
            raise StateError(
                f"cannot take back the merge of task {closing['task']}: {stage['goal_branch']} has other commits on top "
                f"of it, or it was amended. Keep them on another branch, then run `git reset --keep {before}` in {root}")
        try:
            _check_nothing_in_the_way(root, f"HEAD..{before}")
            _change(root, "reset", "--quiet", "--keep", before)
        except StateError as error:
            raise StateError(f"cannot take back the merge of task {closing['task']} without losing a change in {root}. "
                             f"Move the change away first. {error}") from error
    stage["closing"] = None
    save(root, stage)


def message(task_id: str) -> str:
    """The merge commit has this subject. `recover` knows it by that."""
    return f"aok: merge task {task_id}"


def _is_merge(root: Path, stage: dict, before: str, subject: str) -> bool:
    """Is `HEAD` the merge that `close` made on `before`, and not an amended one?

    An amended merge can have the same parents, subject and times. But then the goal branch has moved twice since
    `before`, and the log of the branch shows that. Without the log the answer is no.
    """
    parents, found = git(root, "show", "--no-patch", "--no-show-signature", "--format=%P%n%s", "HEAD").split("\n", 1)
    first, *others = parents.split() or [""]
    try:
        previous = commit_id(root, f"refs/heads/{stage['goal_branch']}@{{1}}")
    except StateError:
        return False
    return first == previous == before and len(others) == 1 and found == subject


def _check_nothing_in_the_way(root: Path, change: str) -> None:
    """git overwrites a file that it ignores without a word when a commit brings a file to the same place."""
    places = set()
    for name in _paths(root, "diff", "--name-only", "--no-renames", "--diff-filter=A", change):
        path = root / name
        places.update(str(place.relative_to(root)) for place in (path, *path.parents)
                      if place != root and root in place.parents and os.path.lexists(place)
                      and (place == path or place.is_symlink() or not place.is_dir()))
    if places and (files := _paths(root, "ls-files", "--others", "--", *sorted(places))):
        raise StateError("these files are not in git and would be overwritten:\n" + "\n".join(files))


# --- small parts ---

def find_task(stage: dict, task_id: str) -> dict:
    for task in stage["tasks"]:
        if task["id"] == task_id:
            return task
    raise StateError(f"the stage has no task {task_id!r}")


def _answer(result: str, detail: str) -> dict:
    return {"result": result, "detail": detail}


def commit_id(root: Path, name: str) -> str:
    """The full id of a commit: a branch may move later."""
    try:
        return git(root, "rev-parse", "--quiet", "--verify", "--end-of-options", f"{name}^{{commit}}")
    except StateError as error:
        raise StateError(f"there is no commit {name!r}") from error


def _on_goal_branch(root: Path, stage: dict) -> bool:
    return git(root, "branch", "--show-current") == stage["goal_branch"]


def _change(root: Path, *args: str) -> None:
    """A git command that changes the checkout. It keeps the lock until its end, also when this process is killed."""
    git(root, *NO_HOOKS, *NO_DAEMONS, *args, close_fds=False)


def _paths(root: Path, command: str, *args: str) -> list[str]:
    return [name for name in git(root, "--literal-pathspecs", command, "-z", *args).split("\0") if name]


def _says_yes(root: Path, *args: str) -> bool:
    try:
        git(root, *args)
    except StateError:
        return False
    return True
