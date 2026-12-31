import json
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

from aok import compute, state
from aok.compute import Result, agent_slots
from aok.state import StateError, init_stage, load, locked, next_tasks, project_root, run_tests, save

KIT = Path(__file__).resolve().parents[1]
CLI = KIT / "bin" / "aok.py"


@pytest.fixture
def refused(project, git):
    """The block must raise a StateError with these words and leave the project as it was."""
    def look():
        files = {path.relative_to(project): path.read_bytes() for path in project.rglob("*")
                 if path.is_file() and not {".git", ".aok", "__pycache__"} & set(path.parts)}
        saved = project / ".aok" / "stage.json"
        return (git(project, "for-each-ref"), git(project, "symbolic-ref", "HEAD"), git(project, "worktree", "list"),
                saved.read_bytes() if saved.exists() else None), files

    @contextmanager
    def check(*words):
        before, files = look()
        with pytest.raises(StateError) as error:
            yield
        for word in words:
            assert word in str(error.value)
        after, files_after = look()
        assert after == before
        assert files_after == files
    return check


def set_status(root, **status):
    stage = load(root)
    for task in stage["tasks"]:
        task["status"] = status.get(task["id"], task["status"])
    save(root, stage)


# --- a new stage ---

@pytest.mark.integration
def test_init_makes_the_goal_branch_and_keeps_main(project, plan, git):
    before = git(project, "rev-parse", "main")
    assert init_stage(project, plan("a", "b")) == {"goal_branch": "aok/demo", "tasks": 2}
    assert git(project, "branch", "--show-current") == "aok/demo"
    assert git(project, "rev-parse", "main") == git(project, "rev-parse", "HEAD") == before
    assert git(project, "status", "--porcelain") == ""
    assert ".aok/" in (project / ".git" / "info" / "exclude").read_text().splitlines()


@pytest.mark.integration
def test_the_state_holds_the_plan_and_the_progress(project, plan):
    given = plan("a", {"id": "b", "depends_on": ["a"]})
    init_stage(project, given)
    assert load(project) == {**given, "goal_branch": "aok/demo", "closing": None,
                             "tasks": [{**task, "status": "todo", "note": None} for task in given["tasks"]]}


@pytest.mark.integration
def test_the_exclude_file_of_the_owner_keeps_its_lines(project, plan):
    exclude = project / ".git" / "info" / "exclude"
    exclude.write_bytes(b"m\xefne")  # not UTF-8
    init_stage(project, plan("a"))
    set_status(project, a="merged")
    assert exclude.read_bytes() == b"m\xefne\n.aok/\n.claude/worktrees/\n"


@pytest.mark.integration
def test_the_exclude_file_of_an_older_stage_gets_only_what_is_missing(project, plan):
    exclude = project / ".git" / "info" / "exclude"
    exclude.write_text(".aok/\nmine\n")
    init_stage(project, plan("a"))
    assert exclude.read_text() == ".aok/\nmine\n.claude/worktrees/\n"


@pytest.mark.integration
def test_the_worktrees_of_the_agents_are_no_uncommitted_work(project, plan, git, refused):
    git(project, "worktree", "add", "-q", "-b", "x", ".claude/worktrees/wf-1")
    (project / ".claude" / "mine.txt").write_text("mine")
    with refused("uncommitted", ".claude/"):
        init_stage(project, plan("a"))
    (project / ".claude" / "mine.txt").unlink()
    init_stage(project, plan("a"))


@pytest.mark.integration
@pytest.mark.parametrize("tasks, words", [
    ([{"id": "a", "depends_on": ["b"]}, {"id": "b", "depends_on": ["a"]}], ["circle", "a", "b"]),
    ([{"id": "a", "depends_on": ["a"]}], ["circle", "a"]),
    ([{"id": "a", "depends_on": ["gone"]}], ["a", "gone"]),
    (["a", "a"], ["twice", "a"]),
    (["A b;"], ["id", "A b;"]),
    (["a\n"], ["id"]),
    (["a" * 41], ["id"]),
    ([{"id": "a", "criteria": []}], ["a", "criteria"]),
    ([{"id": "a", "criteria": "works"}], ["a", "criteria"]),
    ([{"id": "a", "title": 3}], ["a", "title"]),
    ([], ["no tasks"]),
])
def test_init_refuses_bad_tasks(project, plan, refused, tasks, words):
    with refused(*words):
        init_stage(project, plan(*tasks))


@pytest.mark.integration
@pytest.mark.parametrize("fields, words", [
    ({"name": "../x"}, ["name", "../x"]),
    ({"name": ""}, ["name"]),
    ({"test_command": " "}, ["test_command"]),
    ({"tasks": {}}, ["tasks"]),
    ({"tasks": ["a"]}, ["task"]),
])
def test_init_refuses_bad_plan_fields(project, plan, refused, fields, words):
    with refused(*words):
        init_stage(project, plan("a", **fields))


@pytest.mark.integration
@pytest.mark.parametrize("field", ["name", "test_command", "tasks"])
def test_init_names_a_missing_plan_field(project, plan, refused, field):
    given = plan("a")
    del given[field]
    with refused(field):
        init_stage(project, given)


@pytest.mark.integration
@pytest.mark.parametrize("field", ["id", "title", "instructions", "criteria", "files", "depends_on"])
def test_init_names_a_missing_task_field(project, plan, refused, field):
    given = plan("a")
    del given["tasks"][0][field]
    with refused(field):
        init_stage(project, given)


@pytest.mark.integration
def test_init_refuses_a_plan_that_is_no_object(project, refused):
    with refused("object"):
        init_stage(project, [])


@pytest.mark.integration
def test_init_refuses_uncommitted_work(project, plan, refused, git):
    git(project, "config", "status.showUntrackedFiles", "no")
    (project / "calc.py").write_text("changed")
    (project / "nöte.txt").write_text("mine")
    with refused("uncommitted", "calc.py", "nöte.txt"):
        init_stage(project, plan("a"))


@pytest.mark.integration
def test_init_refuses_tests_that_already_fail(project, plan, refused, commit):
    commit(project, {"calc.py": "def price():\n    return 41\n"})
    with refused("already fail", "41 != 2", "FAILED (failures=1)"):
        init_stage(project, plan("a"))


@pytest.mark.integration
def test_init_refuses_tests_that_leave_files(project, plan, refused, commit, monkeypatch):
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)
    monkeypatch.delenv("PYTHONPYCACHEPREFIX", raising=False)
    commit(project, {".gitignore": ""})
    with refused("leave", "__pycache__/"):
        init_stage(project, plan("a"))


@pytest.mark.integration
@pytest.mark.parametrize("end, word", [("true", "leave"), ("false", "already fail")])
def test_a_test_command_that_writes_does_not_touch_the_files_of_the_owner(project, plan, refused, commit, end, word):
    commit(project, {".gitignore": "__pycache__/\n.env\n", "owner.txt": "original\n"})
    (project / ".env").write_text("mine")  # git could not bring this one back
    command = f"echo x > owner.txt; echo x > .env; echo x > new.txt; rm calc.py; git add --all; {end}"
    with refused(word):
        init_stage(project, plan("a", test_command=command))


@pytest.mark.integration
def test_init_refuses_work_that_came_during_the_tests(project, plan, git):
    with pytest.raises(StateError, match="(?s)uncommitted.*calc.py"):
        init_stage(project, plan("a", test_command=f"echo mine > '{project}/calc.py'"))
    assert (project / "calc.py").read_text() == "mine\n"
    assert git(project, "branch", "--list", "aok/*") == ""


@pytest.mark.integration
def test_init_works_after_a_kill_during_the_tests(project, plan, plan_file, tmp_path, git):
    started = tmp_path / "started"
    process = start_cli(project, "init-stage", plan_file("a", test_command=f"touch '{started}'; sleep 5"))
    while not started.exists():
        assert process.poll() is None
        time.sleep(0.02)
    process.kill()
    process.communicate()
    assert git(project, "status", "--porcelain") == ""
    assert init_stage(project, plan("a")) == {"goal_branch": "aok/demo", "tasks": 1}
    assert len(git(project, "worktree", "list").splitlines()) == 1


@pytest.mark.integration
def test_the_first_test_run_counts_for_the_memory_need_of_the_project(project, plan, monkeypatch):
    keys, real = [], compute.run
    monkeypatch.setattr(compute, "run", lambda *args, **options: keys.append(options["key"]) or real(*args, **options))
    init_stage(project, plan("a", test_command="true"))
    run_tests(project, "true")
    assert keys[0] == keys[1]


@pytest.mark.integration
def test_init_refuses_a_second_open_stage(project, plan, refused):
    init_stage(project, plan("a", "b"))
    set_status(project, a="merged")
    with refused("open stage", "demo"):
        init_stage(project, plan("c", name="other"))


@pytest.mark.integration
def test_init_refuses_a_goal_branch_that_exists(project, plan, refused, git):
    git(project, "branch", "aok/demo")
    with refused("aok/demo", "exists"):  # before the tests run
        init_stage(project, plan("a", test_command="false"))


@pytest.mark.integration
def test_init_refuses_when_git_cannot_make_the_branch(project, plan, refused, git):
    git(project, "branch", "aok")
    with refused("aok"):
        init_stage(project, plan("a"))


@pytest.mark.integration
def test_a_failing_git_hook_of_the_owner_does_not_leave_half_a_stage(project, plan, git):
    hook = project / ".git" / "hooks" / "post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    init_stage(project, plan("a"))
    assert load(project)["goal_branch"] == git(project, "branch", "--show-current")


@pytest.mark.integration
def test_a_finished_stage_makes_room_for_the_next(project, plan, refused):
    init_stage(project, plan("a", "b"))
    set_status(project, a="merged", b="not_done")
    with refused("aok/demo", "exists"):
        init_stage(project, plan("c"))
    assert init_stage(project, plan("c", name="other")) == {"goal_branch": "aok/other", "tasks": 1}


# --- what is open ---

@pytest.mark.integration
def test_next_lists_the_open_tasks_in_plan_order(project, plan):
    init_stage(project, plan("d", "a", {"id": "c", "depends_on": ["a"]}, "b"))
    set_status(project, a="merged", b="not_done")
    out = next_tasks(project)
    assert [task["id"] for task in out.pop("tasks")] == ["d", "c"]
    assert out == {"goal_branch": "aok/demo", "done": False, "slots": agent_slots()}


@pytest.mark.integration
def test_next_says_when_the_stage_is_done(project, plan):
    init_stage(project, plan("a", "b"))
    set_status(project, a="merged", b="not_done")
    out = next_tasks(project)
    assert (out["done"], out["tasks"]) == (True, [])


# --- files ---

@pytest.mark.integration
def test_project_root(project, tmp_path, git):
    git(project, "worktree", "add", "-q", str(tmp_path / "tree"), "-b", "x")
    (project / "sub").mkdir()
    assert project_root(project) == project_root(project / "sub") == project_root(tmp_path / "tree") == project


@pytest.mark.integration
def test_project_root_outside_a_repo(tmp_path):
    with pytest.raises(StateError, match="git"):
        project_root(tmp_path)


@pytest.mark.integration
def test_a_kill_in_the_middle_of_a_save_keeps_the_old_state(project, plan):
    init_stage(project, plan("a"))
    before = load(project)
    # The kernel ends the process when a file grows over the limit, here in the middle of the write.
    code = (f"import resource, signal, sys; sys.path.insert(0, {str(KIT)!r}); from pathlib import Path; "
            "from aok.state import load, save; root = Path('.'); stage = load(root); "
            "signal.signal(signal.SIGXFSZ, signal.SIG_DFL); resource.setrlimit(resource.RLIMIT_CORE, (0, 0)); "
            "resource.setrlimit(resource.RLIMIT_FSIZE, (50000, 50000)); save(root, {**stage, 'x': 'x' * 100000})")
    done = subprocess.run([sys.executable, "-c", code], cwd=project)
    assert done.returncode < 0
    assert load(project) == before
    save(project, {**before, "x": 1})
    assert load(project) == {**before, "x": 1}


@pytest.mark.integration
def test_locked_lets_one_in_at_a_time(project):
    log = []

    def work():
        with locked(project):
            log.append("in")
            time.sleep(0.05)
            log.append("out")
    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert log == ["in", "out"] * 4


# --- the tests of the project ---

@pytest.mark.integration
def test_run_tests_gives_the_end_of_both_streams(tmp_path):
    passed, text = run_tests(tmp_path, "seq 100; echo oops >&2")
    assert passed is True
    assert text.splitlines() == [str(i) for i in range(42, 101)] + ["oops"]
    assert run_tests(tmp_path, "echo bad; exit 3") == (False, "bad")


@pytest.mark.integration
def test_run_tests_has_a_time_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "TEST_TIMEOUT_S", 1)
    passed, text = run_tests(tmp_path, "echo begun; sleep 60")
    assert passed is False and "begun" in text and "time limit" in text


def test_run_tests_waits_for_room_without_an_end(tmp_path, monkeypatch):
    calls = []

    def fake(command, **options):
        calls.append((command, options))
        return Result(None, "", "", 9000, 0, "memory")
    monkeypatch.setattr(compute, "run", fake)
    passed, text = run_tests(tmp_path, "make test")
    assert passed is False and "memory" in text
    (command, options), = calls
    assert (command, options["cwd"], options["timeout_s"]) == ("make test", tmp_path, state.TEST_TIMEOUT_S)
    assert options.get("max_wait_s") is None
    assert str(tmp_path) in options["key"] and "make test" in options["key"]


# --- command line ---

def start_cli(cwd, *args):
    return subprocess.Popen([sys.executable, str(CLI), *args], cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)


def cli(cwd, *args):
    process = start_cli(cwd, *args)
    out, err = process.communicate(timeout=60)
    assert err == ""
    return process.returncode, json.loads(out)


@pytest.fixture
def plan_file(tmp_path, plan):
    def write(*tasks, **fields):
        path = tmp_path / f"plan-{len(list(tmp_path.glob('plan-*')))}.json"
        path.write_text(json.dumps(plan(*tasks, **fields)))
        return str(path)
    return write


@pytest.mark.integration
def test_cli_makes_a_stage_and_names_the_next_tasks(project, plan_file, tmp_path, git):
    git(project, "worktree", "add", "-q", str(tmp_path / "tree"), "-b", "x")
    assert cli(tmp_path / "tree", "init-stage", plan_file("a")) == (0, {"goal_branch": "aok/demo", "tasks": 1})
    code, out = cli(tmp_path / "tree", "next")
    assert code == 0 and out == next_tasks(project)


@pytest.mark.integration
def test_cli_gives_an_error_for_a_bad_plan_file(project, plan_file, tmp_path):
    (tmp_path / "broken.json").write_text("{")
    (tmp_path / "binary.json").write_bytes(b"\xff\xfe")
    for path, word in ((plan_file(), "no tasks"), ("gone.json", "gone.json"),
                       (str(tmp_path / "broken.json"), "broken.json"), (str(tmp_path / "binary.json"), "binary.json")):
        code, out = cli(project, "init-stage", path)
        assert code == 2 and set(out) == {"error"} and word in out["error"]


@pytest.mark.integration
def test_cli_next_without_a_usable_state(project, plan_file):
    code, out = cli(project, "next")
    assert code == 2 and set(out) == {"error"} and "stage" in out["error"]
    assert not (project / ".aok").exists()
    cli(project, "init-stage", plan_file("a"))
    for broken in ("{", "[]", "{}", '{"goal_branch": "x", "tasks": [1]}'):
        (project / ".aok" / "stage.json").write_text(broken)
        code, out = cli(project, "next")
        assert code == 2 and set(out) == {"error"} and "stage.json" in out["error"]


@pytest.mark.integration
def test_cli_outside_a_git_repo(tmp_path, plan_file):
    for args in (["next"], ["init-stage", plan_file("a")]):
        code, out = cli(tmp_path, *args)
        assert code == 2 and set(out) == {"error"} and "git" in out["error"]


@pytest.mark.integration
@pytest.mark.parametrize("args", [["init-stage"], ["init-stage", "a", "b"], ["next", "a"]])
def test_cli_wrong_use_of_the_stage_commands(project, args):
    code, out = cli(project, *args)
    assert code == 2 and "use:" in out["error"]


@pytest.mark.integration
def test_two_stages_that_start_at_once(project, plan_file):
    both = [start_cli(project, "init-stage", plan_file("a", name=name)) for name in ("one", "two")]
    outs = [json.loads(process.communicate(timeout=60)[0]) for process in both]
    assert sorted(process.returncode for process in both) == [0, 2]
    refusal, = [out["error"] for out in outs if "error" in out]
    assert "open stage" in refusal
