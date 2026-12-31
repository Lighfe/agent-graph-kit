import json
import signal
import subprocess
import time

import pytest

from aok import merge, state
from aok.merge import close, give_up, open_tasks, passed_check, record_check, recover
from aok.state import StateError, init_stage, load, locked, save
from test_aok_state import cli, start_cli

pytestmark = pytest.mark.integration

RENAME_PRICE = {
    "calc.py": "def net_price():\n    return 2\n",
    "test_calc.py": "import unittest\n\nimport calc\n\n\nclass Test(unittest.TestCase):\n"
                    "    def test_price(self):\n        self.assertEqual(calc.net_price(), 2)\n",
}
NEW_USE_OF_PRICE = {
    "shop.py": "import calc\n\n\ndef total():\n    return calc.price() * 3\n",
    "test_shop.py": "import unittest\n\nimport shop\n\n\nclass Test(unittest.TestCase):\n"
                    "    def test_total(self):\n        self.assertEqual(shop.total(), 6)\n",
}
NEW = {"new.py": "x = 1\n"}


def close_checked(root, task, sha):
    record_check(root, task, sha, "pass", "", "codex")
    return close(root, task, sha)


def task_of(root, name):
    return next(task for task in load(root)["tasks"] if task["id"] == name)


def status(root, name):
    return task_of(root, name)["status"]


def set_tests(root, command):
    save(root, {**load(root), "test_command": command})


def install_hook(root, name):
    hook = root / ".git" / "hooks" / name
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)


def wait_for(path, process):
    end = time.monotonic() + 30
    while not path.exists():
        assert process.poll() is None and time.monotonic() < end
        time.sleep(0.02)


@pytest.fixture
def head(git):
    return lambda root: git(root, "rev-parse", "HEAD")


@pytest.fixture
def unchanged(git, head):
    """The goal branch is at this commit, nothing is half done, and the tree is clean."""
    def check(root, before):
        assert head(root) == before
        assert git(root, "branch", "--show-current") == "aok/demo"
        assert git(root, "status", "--porcelain") == ""
        assert not (root / ".git" / "MERGE_HEAD").exists()
        assert load(root)["closing"] is None
    return check


@pytest.fixture
def close_during_tests(tmp_path):
    """Starts `aok.py close` and gives its process when the tests of the project run. They end when `go` exists."""
    processes = []

    def start(root, task, sha, end="true"):
        started, go = tmp_path / "started", tmp_path / "go"
        set_tests(root, f"touch '{started}'; for i in $(seq 600); do [ -e '{go}' ] && break; sleep 0.05; done; {end}")
        record_check(root, task, sha, "pass", "", "codex")
        process = start_cli(root, "close", task, sha)
        processes.append(process)
        wait_for(started, process)
        return process, go
    yield start
    (tmp_path / "go").touch()
    for process in processes:
        process.kill()
        process.communicate()


def finish(process, go):
    go.touch()
    out, err = process.communicate(timeout=60)
    assert err == ""
    return process.returncode, json.loads(out)


# --- merge ---

def test_a_worktree_of_another_agent_does_not_stop_the_merge(stage, work, git):
    sha = work(stage, "a", NEW)
    git(stage, "worktree", "add", "-q", "-b", "x", ".claude/worktrees/wf-1")
    assert close_checked(stage, "a", sha)["result"] == "merged"


def test_merge_puts_the_work_on_the_goal_branch(stage, work, git, unchanged, head):
    main, sha = git(stage, "rev-parse", "main"), work(stage, "a", NEW)
    assert close_checked(stage, "a", sha)["result"] == "merged"
    assert status(stage, "a") == "merged" and status(stage, "b") == "todo"
    assert (stage / "new.py").read_text() == NEW["new.py"]
    assert git(stage, "rev-parse", "main") == main
    assert git(stage, "log", "-1", "--format=%P").split() == [main, sha]  # a merge commit, not a fast forward
    unchanged(stage, head(stage))


@pytest.mark.parametrize("hook", ["pre-merge-commit", "commit-msg", "prepare-commit-msg", "post-merge"])
def test_a_failing_hook_of_the_project_does_not_stop_the_merge(stage, work, hook, unchanged, head):
    sha = work(stage, "a", NEW)
    install_hook(stage, hook)
    assert close_checked(stage, "a", sha)["result"] == "merged"
    unchanged(stage, head(stage))


def test_merge_settings_of_the_owner_do_not_change_the_kind_of_merge(stage, work, git):
    git(stage, "config", "branch.aok/demo.mergeOptions", "--squash")
    git(stage, "config", "merge.ff", "only")
    sha = work(stage, "a", NEW)
    assert close_checked(stage, "a", sha)["result"] == "merged"
    assert git(stage, "log", "-1", "--format=%P").split()[1] == sha


# --- refusals ---

def test_no_merge_without_a_passed_check(stage, work, head, unchanged):
    before, sha = head(stage), work(stage, "a", NEW)
    out = close(stage, "a", sha)
    assert out["result"] == "error" and "check" in out["detail"]
    record_check(stage, "a", sha, "pass", "", "codex")
    record_check(stage, "a", sha, "fail", "it is wrong", "codex")
    out = close(stage, "a", sha)
    assert out["result"] == "error" and "check" in out["detail"]
    assert status(stage, "a") == "todo"
    unchanged(stage, before)


def test_no_merge_of_a_commit_after_the_check(stage, work, git, head, unchanged):
    before, first = head(stage), work(stage, "a", NEW)
    second = work(stage, "a2", {"new.py": "x = 2\n"}, start="a")
    record_check(stage, "a", "a", "pass", "", "codex")  # the name of a branch stands for its commit now
    git(stage, "branch", "--force", "a", second)
    for sha in (second, "a", "gone", "--all", ""):
        out = close(stage, "a", sha)
        assert out["result"] == "error" and out["detail"]
    assert first in close(stage, "a", second)["detail"]
    unchanged(stage, before)


def test_no_merge_when_the_goal_branch_is_not_checked_out(stage, work, git, head):
    before, sha = head(stage), work(stage, "a", NEW)
    git(stage, "switch", "-q", "main")
    out = close_checked(stage, "a", sha)
    assert out["result"] == "error" and "aok/demo" in out["detail"]
    assert git(stage, "branch", "--show-current") == "main"
    assert git(stage, "rev-parse", "main") == git(stage, "rev-parse", "aok/demo") == before


@pytest.mark.parametrize("name", ["calc.py", "note.txt"])
def test_changes_of_the_owner_stop_the_merge(stage, work, head, name):
    before, sha = head(stage), work(stage, "a", NEW)
    (stage / name).write_text("mine")
    out = close_checked(stage, "a", sha)
    assert out["result"] == "error" and name in out["detail"]
    assert (stage / name).read_text() == "mine" and head(stage) == before and status(stage, "a") == "todo"


@pytest.mark.parametrize("there, added", [("x.tmp", "x.tmp"), ("dir.tmp", "dir.tmp/x"), ("dir.tmp/x", "dir.tmp")])
def test_a_merge_does_not_overwrite_a_file_that_git_ignores(stage, commit, work, tmp_path, git, head, there, added):
    commit(stage, {".gitignore": "__pycache__/\n*.tmp\n"})
    tree = tmp_path / "tree"
    git(stage, "worktree", "add", "-q", "-b", "a", str(tree))
    for root, name, text in ((stage, there, "mine"), (tree, added, "theirs")):
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text(text)
    git(tree, "add", "--force", added)
    git(tree, "commit", "-qm", "x")
    before = head(stage)
    out = close_checked(stage, "a", head(tree))
    assert out["result"] == "error" and there in out["detail"]
    assert (stage / there).read_text() == "mine" and head(stage) == before


def test_a_merge_that_git_refuses_changes_nothing(stage, work, git, head, unchanged):
    before, sha = head(stage), work(stage, "a", NEW)
    git(stage, "config", "commit.gpgSign", "true")
    git(stage, "config", "gpg.program", "false")
    out = close_checked(stage, "a", sha)
    assert out["result"] == "error" and "sign" in out["detail"]
    unchanged(stage, before)


# --- conflict and failed tests ---

def test_conflict_changes_nothing(stage, work, head, unchanged):
    a = work(stage, "a", {"calc.py": "def price():\n    return 1 + 1\n"})
    b = work(stage, "b", {"calc.py": "def price():\n    return 4 - 2\n", "öther.py": ""})
    assert close_checked(stage, "a", a)["result"] == "merged"
    before = head(stage)
    out = close_checked(stage, "b", b)
    assert out["result"] == "conflict" and "calc.py" in out["detail"] and "ther" not in out["detail"]
    assert status(stage, "b") == "todo"
    unchanged(stage, before)


def test_failing_tests_undo_the_merge(stage, work, head, unchanged):
    a, b = work(stage, "a", RENAME_PRICE), work(stage, "b", NEW_USE_OF_PRICE)
    assert close_checked(stage, "a", a)["result"] == "merged"
    before = head(stage)
    out = close_checked(stage, "b", b)
    assert out["result"] == "tests_failed" and "no attribute 'price'" in out["detail"]
    assert status(stage, "b") == "todo" and not (stage / "shop.py").exists()
    unchanged(stage, before)


@pytest.mark.parametrize("end, result", [("true", "merged"), ("false", "tests_failed")])
def test_the_test_run_does_not_touch_the_files_of_the_project(stage, work, commit, end, result):
    commit(stage, {".gitignore": "__pycache__/\n.env\n", "owner.txt": "original\n"})
    (stage / ".env").write_text("mine")
    sha = work(stage, "a", NEW)
    set_tests(stage, f"test -e new.py || exit 9; echo x > owner.txt; echo x > .env; echo x > left.txt; {end}")
    assert close_checked(stage, "a", sha)["result"] == result
    assert (stage / "owner.txt").read_text() == "original\n" and (stage / ".env").read_text() == "mine"
    assert not (stage / "left.txt").exists()


def test_tests_that_cannot_start_undo_the_merge(stage, work, head, unchanged, monkeypatch):
    def broken(*_args, **_options):
        raise OSError("disk full")
    before, sha = head(stage), work(stage, "a", NEW)
    monkeypatch.setattr(merge, "run_tests", broken)
    out = close_checked(stage, "a", sha)
    assert out["result"] == "error" and "disk full" in out["detail"]
    unchanged(stage, before)


# --- a repeated closing step ---

def test_a_second_close_of_a_merged_task_says_merged(stage, work, head):
    sha = work(stage, "a", NEW)
    close_checked(stage, "a", sha)
    before = head(stage)
    assert close(stage, "a", sha)["result"] == "merged" and head(stage) == before


def test_give_up_keeps_the_reason(stage):
    assert give_up(stage, "a", "no way") == {"result": "not_done", "detail": "no way"}
    assert (task_of(stage, "a")["status"], task_of(stage, "a")["note"]) == ("not_done", "no way")
    assert [task["id"] for task in open_tasks(stage)["tasks"]] == ["b"]


def test_give_up_of_a_merged_task_is_an_error(stage, work):
    close_checked(stage, "a", work(stage, "a", NEW))
    out = give_up(stage, "a", "no way")
    assert out["result"] == "error" and "merged" in out["detail"] and status(stage, "a") == "merged"


def test_close_of_a_given_up_task_is_an_error(stage, work, head, unchanged):
    before, sha = head(stage), work(stage, "a", NEW)
    give_up(stage, "a", "no way")
    out = close_checked(stage, "a", sha)
    assert out["result"] == "error" and "no way" in out["detail"] and status(stage, "a") == "not_done"
    unchanged(stage, before)


# --- check records ---

def test_the_newest_check_counts(stage, work):
    first, second = work(stage, "a", NEW), work(stage, "b", NEW)
    assert passed_check(stage, "a") is None
    for sha, verdict, passed in ((first, "pass", first), (second, "fail", None), (second, "pass", second)):
        record_check(stage, "a", sha, verdict, "text", "codex")
        assert passed_check(stage, "a") == passed
    assert passed_check(stage, "b") is None


@pytest.mark.parametrize("task, sha, verdict", [("gone", "HEAD", "pass"), ("../x", "HEAD", "pass"),
                                                ("a", "gone", "pass"), ("a", "HEAD", "maybe")])
def test_a_wrong_check_is_refused(stage, task, sha, verdict):
    with pytest.raises(StateError):
        record_check(stage, task, sha, verdict, "", "codex")
    assert passed_check(stage, "a") is None


def test_a_check_of_an_earlier_stage_does_not_count(stage, plan, work):
    record_check(stage, "a", work(stage, "a", NEW), "pass", "", "codex")
    for task in ("a", "b"):
        give_up(stage, task, "no way")
    init_stage(stage, plan({"id": "a", "instructions": "Something else"}, name="other"))
    assert passed_check(stage, "a") is None


def test_open_tasks_name_a_passed_check_whose_commit_exists(stage, work, git):
    sha = work(stage, "a", NEW)
    record_check(stage, "a", sha, "pass", "", "codex")
    a, b = open_tasks(stage)["tasks"]
    assert a["checked"] == {"sha": sha} and "checked" not in b
    git(stage, "branch", "-D", "a")
    git(stage, "reflog", "expire", "--expire=now", "--all")
    git(stage, "gc", "-q", "--prune=now")
    assert "checked" not in open_tasks(stage)["tasks"][0]


# --- kill, and the owner at work ---

def test_next_after_a_kill_during_the_tests(stage, work, head, close_during_tests, unchanged):
    before, sha = head(stage), work(stage, "a", NEW)
    process, _ = close_during_tests(stage, "a", sha)
    assert head(stage) != before and load(stage)["closing"] == {"task": "a", "before": before}
    process.send_signal(signal.SIGKILL)
    process.communicate()
    code, out = cli(stage, "next")
    assert code == 0 and out["tasks"][0]["id"] == "a" and out["tasks"][0]["checked"] == {"sha": sha}
    unchanged(stage, before)


def test_next_after_a_kill_during_the_merge(stage, work, commit, git, head, tmp_path, unchanged):
    """git goes on without its caller. The next command waits for it."""
    started = tmp_path / "started"
    commit(stage, {".gitattributes": "new.py filter=slow\n"})
    before, sha = head(stage), work(stage, "a", NEW)
    git(stage, "config", "filter.slow.smudge", f"touch '{started}'; sleep 1; cat")
    record_check(stage, "a", sha, "pass", "", "codex")
    process = start_cli(stage, "close", "a", sha)
    wait_for(started, process)
    process.kill()
    process.communicate()
    assert cli(stage, "next")[0] == 0
    unchanged(stage, before)
    time.sleep(1.5)  # longer than the filter: git would have made the commit by now
    unchanged(stage, before)


def test_recover_ends_a_merge_with_a_conflict(stage, work, commit, head, git, unchanged):
    sha = work(stage, "a", {"calc.py": "x = 1\n"})
    commit(stage, {"calc.py": "x = 2\n"})
    before = head(stage)
    save(stage, {**load(stage), "closing": {"task": "a", "before": before}})
    subprocess.run(["git", "merge", "-q", "--no-ff", "-m", merge.message("a"), sha], cwd=stage, capture_output=True)
    assert (stage / ".git" / "MERGE_HEAD").exists()
    with locked(stage):
        recover(stage)
    unchanged(stage, before)


def test_recover_does_not_end_a_merge_of_the_owner(stage, work, head, git):
    sha = work(stage, "x", NEW)
    save(stage, {**load(stage), "closing": {"task": "a", "before": head(stage)}})
    git(stage, "merge", "-q", "--no-ff", "--no-commit", sha)
    with pytest.raises(StateError, match="merge"):
        open_tasks(stage)
    assert (stage / ".git" / "MERGE_HEAD").exists() and (stage / "new.py").exists()


def test_an_edit_during_failing_tests_is_kept(stage, work, head, close_during_tests):
    before = head(stage)
    process, go = close_during_tests(stage, "a", work(stage, "a", NEW), end="false")
    (stage / "calc.py").write_text("mine")
    code, out = finish(process, go)
    assert (code, out["result"]) == (0, "tests_failed")
    assert head(stage) == before and (stage / "calc.py").read_text() == "mine" and not (stage / "new.py").exists()


def test_an_edit_during_failing_tests_in_a_merged_file_stops_the_undo(stage, work, head, close_during_tests):
    process, go = close_during_tests(stage, "a", work(stage, "a", NEW), end="echo broken; false")
    merged = head(stage)
    (stage / "new.py").write_text("mine")
    code, out = finish(process, go)
    assert (code, out["result"]) == (0, "error")
    assert "broken" in out["detail"] and "new.py" in out["detail"]
    assert head(stage) == merged and (stage / "new.py").read_text() == "mine" and status(stage, "a") == "todo"
    code, out = cli(stage, "next")
    assert code == 2 and "new.py" in out["error"]
    assert close(stage, "a", "HEAD")["result"] == give_up(stage, "a", "x")["result"] == "error"
    assert (stage / "new.py").read_text() == "mine"


@pytest.fixture
def killed(stage, work, close_during_tests, head):
    """A stage with a merge of `new.py` that was not tested to the end: (root, commit before, merge commit)."""
    before = head(stage)
    process, _ = close_during_tests(stage, "a", work(stage, "a", NEW))
    process.kill()
    process.communicate()
    return stage, before, head(stage)


def test_an_edit_after_a_kill_is_kept(killed, head, git):
    root, before, _ = killed
    (root / "calc.py").write_text("mine")
    (root / "test_calc.py").write_text("staged")
    (root / "note.txt").write_text("new")
    git(root, "add", "test_calc.py", "note.txt")
    open_tasks(root)
    assert head(root) == before and not (root / "new.py").exists()
    assert [(root / name).read_text() for name in ("calc.py", "test_calc.py", "note.txt")] == ["mine", "staged", "new"]


@pytest.mark.parametrize("how", [["-m", "mine"], ["--amend", "--no-edit"]])
def test_a_commit_of_the_owner_after_a_kill_is_kept(killed, head, git, how, monkeypatch):
    root, before, _ = killed
    (root / "calc.py").write_text("mine")
    # In the same second as the merge: the time does not tell the two commits apart.
    monkeypatch.setenv("GIT_COMMITTER_DATE", git(root, "log", "-1", "--format=%cI"))
    git(root, "commit", "-qa", *how)
    own = head(root)
    with pytest.raises(StateError, match=before):
        open_tasks(root)
    assert head(root) == own and (root / "calc.py").read_text() == "mine"
    assert load(root)["closing"] == {"task": "a", "before": before}


def test_an_amended_merge_is_kept_when_the_tests_fail(stage, work, git, head, close_during_tests, monkeypatch):
    process, go = close_during_tests(stage, "a", work(stage, "a", NEW), end="false")
    (stage / "calc.py").write_text("mine")
    monkeypatch.setenv("GIT_COMMITTER_DATE", git(stage, "log", "-1", "--format=%cI"))
    git(stage, "commit", "-qa", "--amend", "--no-edit")
    own = head(stage)
    out = finish(process, go)[1]
    assert out["result"] == "error" and "cannot take back" in out["detail"]
    assert head(stage) == own and (stage / "calc.py").read_text() == "mine"


def test_the_undo_works_when_the_owner_has_turned_the_reflog_off(stage, work, git, head, unchanged):
    before, sha = head(stage), work(stage, "a", NEW)
    git(stage, "config", "core.logAllRefUpdates", "false")
    (stage / ".git" / "logs" / "refs" / "heads" / "aok" / "demo").unlink()
    set_tests(stage, "false")
    assert close_checked(stage, "a", sha)["result"] == "tests_failed"
    unchanged(stage, before)


def test_an_undo_does_not_overwrite_a_file_that_git_ignores(stage, commit, git, head, tmp_path):
    (stage / ".env").write_text("old")
    commit(stage, {"x.txt": ""})
    tree = tmp_path / "tree"
    git(stage, "worktree", "add", "-q", "-b", "a", str(tree))
    git(tree, "rm", "-q", ".env")
    commit(tree, {".gitignore": "__pycache__/\n.env\n"})
    set_tests(stage, f"echo mine > '{stage}/.env'; false")  # as the owner would during the run
    out = close_checked(stage, "a", head(tree))
    assert out["result"] == "error" and ".env" in out["detail"]
    assert (stage / ".env").read_text() == "mine\n"


def test_recover_waits_until_the_goal_branch_is_checked_out(killed, git, head):
    root, before, merged = killed
    git(root, "switch", "-q", "main")
    open_tasks(root)
    assert git(root, "rev-parse", "aok/demo") == merged and load(root)["closing"]
    git(root, "switch", "-q", "aok/demo")
    open_tasks(root)
    assert head(root) == before and load(root)["closing"] is None


def test_failed_tests_with_another_branch_checked_out_are_not_undone_yet(stage, work, git, close_during_tests):
    process, go = close_during_tests(stage, "a", work(stage, "a", NEW), end="false")
    git(stage, "switch", "-q", "main")
    out = finish(process, go)[1]
    assert out["result"] == "error" and "aok/demo" in out["detail"] and load(stage)["closing"]


def test_a_merge_that_left_the_goal_branch_during_the_tests_is_not_merged(stage, work, git, close_during_tests, head,
                                                                         unchanged):
    before = head(stage)
    process, go = close_during_tests(stage, "a", work(stage, "a", NEW))
    git(stage, "reset", "-q", "--hard", before)
    assert finish(process, go)[1]["result"] == "error"
    assert status(stage, "a") == "todo"
    unchanged(stage, before)


# --- at the same time ---

def test_two_closes_run_one_after_the_other(stage, work, tmp_path, git):
    log = tmp_path / "log"
    a, b = work(stage, "a", NEW), work(stage, "b", {"other.py": ""})
    set_tests(stage, f"echo in >> '{log}'; sleep 0.3; echo out >> '{log}'")
    for task, sha in (("a", a), ("b", b)):
        record_check(stage, task, sha, "pass", "", "codex")
    both = [start_cli(stage, "close", task, sha) for task, sha in (("a", a), ("b", b))]
    assert [json.loads(process.communicate(timeout=60)[0])["result"] for process in both] == ["merged", "merged"]
    assert log.read_text().split() == ["in", "out"] * 2
    assert (stage / "new.py").exists() and (stage / "other.py").exists()


def test_next_waits_for_a_running_close(stage, work, close_during_tests):
    closing, go = close_during_tests(stage, "a", work(stage, "a", NEW))
    waiting = start_cli(stage, "next")
    with pytest.raises(subprocess.TimeoutExpired):
        waiting.wait(timeout=1)
    assert finish(closing, go)[1]["result"] == "merged"
    assert [task["id"] for task in json.loads(waiting.communicate(timeout=60)[0])["tasks"]] == ["b"]
    assert (stage / "new.py").exists()


# --- command line ---

def test_cli_checks_closes_and_gives_up(stage, work):
    sha = work(stage, "a", NEW)
    code, out = cli(stage, "close", "a", sha)
    assert (code, out["result"]) == (0, "error")
    code, out = cli(stage, "record-check", "a", sha, "--verdict", "pass", "--findings", "")
    assert (code, out) == (0, {"task": "a", "sha": sha, "verdict": "pass"})
    record = json.loads((stage / ".aok" / "checks" / "a.json").read_text())
    assert (record["checker"], record["findings"]) == ("claude", "")
    code, out = cli(stage, "close", "a", sha)
    assert (code, out["result"]) == (0, "merged")
    assert cli(stage, "give-up", "b", "--reason", "--no way") == (0, {"result": "not_done", "detail": "--no way"})
    code, out = cli(stage, "give-up", "a", "--reason", "x")
    assert (code, out["result"]) == (0, "error")


@pytest.mark.parametrize("args", [["close", "gone", "HEAD"], ["give-up", "gone", "--reason", "x"],
                                  ["record-check", "gone", "HEAD", "--verdict", "pass", "--findings", ""]])
def test_cli_unknown_task(stage, args):
    code, out = cli(stage, *args)
    assert code == 2 and set(out) == {"error"} and "gone" in out["error"]


@pytest.mark.parametrize("args", [
    ["close"], ["close", "a"], ["close", "a", "b", "c"], ["give-up", "a"], ["give-up", "a", "--reason"],
    ["give-up", "a", "--why", "x"], ["record-check", "a", "HEAD"], ["record-check", "a", "HEAD", "--verdict", "pass"],
])
def test_cli_wrong_use(stage, args):
    code, out = cli(stage, *args)
    assert code == 2 and set(out) == {"error"} and "use:" in out["error"]


@pytest.mark.parametrize("args", [["close", "a", "HEAD"], ["give-up", "a", "--reason", "x"],
                                  ["record-check", "a", "HEAD", "--verdict", "pass", "--findings", ""]])
def test_cli_without_a_stage(project, args):
    code, out = cli(project, *args)
    assert code == 2 and "no stage" in out["error"] and not (project / ".aok").exists()
