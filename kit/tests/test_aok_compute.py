import importlib.util
import json
import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest

from aok import compute
from aok.compute import Machine, Running, agent_slots, has_room, need_mb, run

KIT = Path(__file__).resolve().parents[1]
CLI = KIT / "bin" / "aok.py"
IDLE = Machine(total_mb=16000, available_mb=8000, load=1.0, cpus=8)
FULL = replace(IDLE, available_mb=100)  # room only when nothing else runs
USE_300_MB = "import time; x = bytearray(b'x') * (300 * 2**20); time.sleep(%s)"


@pytest.fixture
def machine(monkeypatch):
    """Sets the state of the machine, so that a busy one does not change a result."""
    def set_to(state):
        monkeypatch.setattr(compute, "read_machine", lambda: state)
    set_to(IDLE)
    return set_to


def wait_until(condition, seconds=10):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "did not happen in time"
        time.sleep(0.02)


def alive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] != "Z"
    except (FileNotFoundError, ProcessLookupError):
        return False


def write_entry(state_dir, folder, pid, need=99999, **more):
    (state_dir / folder).mkdir(exist_ok=True)
    path = state_dir / folder / f"{pid}.json"
    path.write_text(json.dumps({"pid": pid, "start": compute._start_time(pid), "need_mb": need, **more}))
    return path


def entries(state_dir):
    return sorted(str(p.relative_to(state_dir)) for f in ("running", "waiting") for p in (state_dir / f).glob("*"))


def in_thread(*args, **kwargs):
    box = {}
    thread = threading.Thread(target=lambda: box.update(result=run(*args, **kwargs)))
    thread.start()
    return thread, box


@pytest.fixture
def dead_pid():
    process = subprocess.Popen(["true"])
    process.wait()
    return process.pid


# --- pure decisions ---

@pytest.mark.parametrize("need, state, running, expected", [
    (1000, IDLE, [Running(1000, 1000)], True),
    (7000, IDLE, [Running(1000, 1000)], False),
    (3000, IDLE, [Running(5000, 500)], False),
    (3000, IDLE, [Running(5000, 5000)], True),
    (1000, replace(IDLE, load=12.0), [Running(100, 100)], False),
    (99999, replace(IDLE, available_mb=100, load=99.0), [], True),
])
def test_has_room(need, state, running, expected):
    assert has_room(need, state, running) is expected


def test_a_command_that_uses_more_than_expected_makes_no_extra_room():
    assert has_room(6500, IDLE, [Running(100, 5000)]) is False


@pytest.mark.parametrize("cpus, variable, expected", [(8, None, 5), (8, "10", 9), (1, None, 1), (64, None, 15), (8, "1", 1)])
def test_agent_slots(monkeypatch, cpus, variable, expected):
    name = "CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS"
    monkeypatch.delenv(name, raising=False)
    if variable:
        monkeypatch.setenv(name, variable)
    monkeypatch.setattr(os, "cpu_count", lambda: cpus)
    assert agent_slots() == expected


def test_need_of_an_unknown_key():
    assert need_mb("never seen") == 1024


def test_a_machine_without_proc_runs_one_command_at_a_time(monkeypatch, tmp_path):
    monkeypatch.setattr(compute, "PROC", tmp_path / "no-proc")
    state = compute.read_machine()
    assert has_room(1, state, []) is True
    assert has_room(1, state, [Running(1, 0)]) is False


def test_plugin_manifest():
    manifest = json.loads((KIT / ".claude-plugin" / "plugin.json").read_text())
    assert (manifest["name"], manifest["version"], manifest["license"]) == ("aok", "0.0.1", "MIT")


# --- run ---

@pytest.mark.integration
def test_run_gives_back_the_result_of_the_command(machine, state_dir, tmp_path):
    out = run("cat; pwd; echo bad >&2; exit 3", cwd=tmp_path, key="k", timeout_s=20, stdin="in\n")
    assert (out.exit, out.stdout, out.stderr, out.reason) == (3, f"in\n{tmp_path}\n", "bad\n", "")
    assert entries(state_dir) == []


@pytest.mark.integration
def test_variables_in_a_command_reach_the_shell(machine, tmp_path):
    """systemd-run replaces ${x} itself unless it is told not to."""
    assert run("for x in a b; do echo ${x}; done", cwd=tmp_path, key="k", timeout_s=20).stdout == "a\nb\n"


@pytest.mark.integration
def test_run_learns_the_memory_use(machine, tmp_path):
    out = run([sys.executable, "-c", USE_300_MB % 3], cwd=tmp_path, key="k", timeout_s=30)
    assert out.exit == 0
    assert 280 <= need_mb("k") <= 500
    assert out.peak_mb == need_mb("k")


@pytest.mark.integration
def test_the_memory_of_children_counts_and_the_highest_use_stays(machine, tmp_path):
    child = f"{shlex.quote(sys.executable)} -c {shlex.quote(USE_300_MB % 2)}; true"
    run(child, cwd=tmp_path, key="k", timeout_s=30)
    high = need_mb("k")
    assert 280 <= high <= 500
    run("sleep 1.3", cwd=tmp_path, key="k", timeout_s=30)
    assert need_mb("k") == high


@pytest.mark.integration
def test_a_command_too_short_to_measure_teaches_nothing(machine, tmp_path):
    run("true", cwd=tmp_path, key="k", timeout_s=20)
    assert need_mb("k") == 1024


@pytest.mark.integration
def test_commands_wait_and_start_in_the_order_in_which_they_asked(machine, state_dir, tmp_path):
    machine(FULL)
    log = tmp_path / "log"
    threads = []
    for i in range(4):
        threads.append(in_thread(f"echo start {i} >> log; sleep 0.4; echo end {i} >> log", cwd=tmp_path, key="k", timeout_s=20))
        wait_until(lambda: len(entries(state_dir)) == i + 1)
    for thread, _ in threads:
        thread.join()
    assert log.read_text().splitlines() == [f"{word} {i}" for i in range(4) for word in ("start", "end")]
    assert threads[3][1]["result"].waited_s >= 1


@pytest.mark.integration
def test_two_commands_that_ask_at_once_do_not_both_take_the_last_room(machine, tmp_path):
    machine(FULL)
    threads = [in_thread(f"echo start >> log; sleep 0.3; echo end >> log", cwd=tmp_path, key="k", timeout_s=20) for _ in range(5)]
    for thread, _ in threads:
        thread.join()
    assert (tmp_path / "log").read_text().split() == ["start", "end"] * 5


@pytest.mark.integration
def test_commands_run_side_by_side_when_there_is_room(machine, tmp_path):
    meet = "touch %s; for i in $(seq 100); do [ -e %s ] && exit 0; sleep 0.1; done; exit 1"
    threads = [in_thread(meet % names, cwd=tmp_path, key="k", timeout_s=20) for names in (("a", "b"), ("b", "a"))]
    for thread, _ in threads:
        thread.join()
    assert [box["result"].exit for _, box in threads] == [0, 0]


@pytest.mark.integration
def test_a_waiting_process_that_dies_does_not_block_those_behind_it(machine, state_dir, tmp_path):
    machine(FULL)
    occupant = write_entry(state_dir, "running", os.getpid())
    code = (f"import sys; sys.path.insert(0, {str(KIT)!r}); from pathlib import Path; from aok import compute; "
            f"compute.read_machine = lambda: compute.Machine(16000, 100, 1.0, 8); "
            f"compute.run('touch first', cwd=Path('.'), key='k', timeout_s=20)")
    first = subprocess.Popen([sys.executable, "-c", code], cwd=tmp_path)
    wait_until(lambda: f"waiting/{first.pid}.json" in entries(state_dir))
    thread, box = in_thread("touch second", cwd=tmp_path, key="k", timeout_s=20)
    wait_until(lambda: len(entries(state_dir)) == 3)
    first.kill()
    first.wait()
    occupant.unlink()
    thread.join(timeout=10)
    assert box["result"].exit == 0
    assert (tmp_path / "second").exists() and not (tmp_path / "first").exists()


@pytest.mark.integration
def test_waiting_has_an_end(machine, state_dir, tmp_path):
    machine(FULL)
    occupant = write_entry(state_dir, "running", os.getpid())
    out = run("touch started", cwd=tmp_path, key="k", timeout_s=5, max_wait_s=1)
    assert (out.exit, out.reason, out.waited_s) == (None, "no room", 1)
    assert not (tmp_path / "started").exists()
    assert entries(state_dir) == [f"running/{occupant.name}"]


@pytest.mark.integration
def test_a_dead_process_takes_no_room(machine, state_dir, tmp_path, dead_pid):
    machine(FULL)
    write_entry(state_dir, "running", dead_pid)
    write_entry(state_dir, "waiting", dead_pid, number=0)
    write_entry(state_dir, "running", os.getpid(), start=1)  # the pid now belongs to another process
    assert run("true", cwd=tmp_path, key="k", timeout_s=20, max_wait_s=0).exit == 0
    assert entries(state_dir) == []


@pytest.mark.integration
def test_a_command_whose_helper_died_still_takes_room(machine, state_dir, tmp_path, dead_pid):
    machine(FULL)
    orphan = subprocess.Popen(["sleep", "30"])
    command = {"pid": orphan.pid, "start": compute._start_time(orphan.pid)}
    try:
        write_entry(state_dir, "running", dead_pid, command=command, ends=time.time() + 30)
        assert run("true", cwd=tmp_path, key="k", timeout_s=5, max_wait_s=0).reason == "no room"
        write_entry(state_dir, "running", dead_pid, command=command, ends=time.time() - 1)
        assert run("true", cwd=tmp_path, key="k", timeout_s=5, max_wait_s=0).exit == 0
    finally:
        orphan.kill()
        orphan.wait()


@pytest.mark.integration
def test_a_time_limit_ends_the_grandchildren_too(machine, state_dir, tmp_path):
    out = run("sh -c 'sleep 60 & echo $! > pid; wait' & echo $$ > shell; echo before; wait", cwd=tmp_path, key="k", timeout_s=1)
    assert (out.exit, out.reason, out.stdout) == (None, "time limit", "before\n")
    assert not alive(int((tmp_path / "pid").read_text()))
    assert not alive(int((tmp_path / "shell").read_text()))
    assert entries(state_dir) == []


@pytest.mark.integration
def test_a_background_child_does_not_hold_up_the_result(machine, tmp_path):
    before = time.monotonic()
    out = run("sleep 60 & echo $!", cwd=tmp_path, key="k", timeout_s=30)
    assert time.monotonic() - before < 10
    assert out.exit == 0 and not alive(int(out.stdout))


@pytest.mark.integration
@pytest.mark.parametrize("capped", [True, False])
def test_an_unknown_program(machine, state_dir, tmp_path, monkeypatch, capped):
    if not capped:
        monkeypatch.setattr(compute, "_can_cap", lambda: False)
    out = run(["no-such-program"], cwd=tmp_path, key="k", timeout_s=5)
    assert out.exit not in (0, None) and "no-such-program" in out.stderr
    assert entries(state_dir) == []


@pytest.mark.integration
@pytest.mark.parametrize("before", [None, 2000])
def test_a_child_that_reaches_the_memory_cap(machine, state_dir, tmp_path, monkeypatch, before):
    if not compute._can_cap():
        pytest.skip("systemd-run does not work here")
    monkeypatch.setattr(compute, "_cap_mb", lambda state: 100)
    if before:
        (state_dir / "peaks.json").write_text(json.dumps({"k": before}))
    child = f"{shlex.quote(sys.executable)} -c {shlex.quote(USE_300_MB % 5)}; echo survived"
    out = run(child, cwd=tmp_path, key="k", timeout_s=30)
    assert (out.exit, out.reason, out.stdout) == (None, "memory", "")
    assert need_mb("k") == (before or 1024)


def test_the_cap_is_60_percent_of_the_memory():
    assert compute._cap_mb(IDLE) == 9600


# --- command line ---

def cli(cwd, *args):
    return subprocess.run([sys.executable, str(CLI), *args], cwd=cwd, capture_output=True, text=True)


@pytest.fixture
def cli_module():
    spec = importlib.util.spec_from_file_location("aok_cli", CLI)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.integration
def test_cli_run_prints_one_json_object(tmp_path):
    done = cli(tmp_path, "run", "--", "sh", "-c", "seq 100; echo oops >&2; exit 1")
    out = json.loads(done.stdout)
    assert done.returncode == 0
    assert set(out) == {"exit", "output", "peak_mb", "waited_s", "reason"}
    assert (out["exit"], out["reason"]) == (1, "")
    assert out["output"].splitlines() == [str(i) for i in range(42, 101)] + ["oops"]


def test_cli_output_keeps_the_end_of_both_streams(cli_module):
    long = "".join(f"{i}\n" for i in range(100))
    lines = cli_module.tail(long, long).splitlines()
    assert lines == [str(i) for i in range(70, 100)] * 2


@pytest.mark.integration
def test_cli_run_answers_no_room(cli_module, machine, state_dir, tmp_path, monkeypatch, capsys):
    assert (cli_module.MAX_WAIT_S, cli_module.TIMEOUT_S) == (60, 480)
    machine(FULL)
    write_entry(state_dir, "running", os.getpid())
    monkeypatch.setattr(cli_module, "MAX_WAIT_S", 0)
    monkeypatch.chdir(tmp_path)
    assert cli_module.main(["run", "--", "true"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert (out["exit"], out["reason"]) == (None, "no room")


@pytest.mark.parametrize("args", [[], ["run"], ["run", "--"], ["run", "true"], ["dance"]])
def test_cli_wrong_use(cli_module, capsys, args):
    assert cli_module.main(args) == 2
    assert set(json.loads(capsys.readouterr().out)) == {"error"}


@pytest.mark.integration
def test_cli_names_a_broken_state(state_dir, tmp_path):
    (state_dir / "peaks.json").write_text("{")
    done = cli(tmp_path, "run", "--", "true")
    assert done.returncode == 2 and "peaks.json" in json.loads(done.stdout)["error"]


@pytest.mark.integration
def test_worktrees_share_a_key(cli_module, tmp_path):
    repo, tree, plain = tmp_path / "repo", tmp_path / "tree", tmp_path / "plain"
    plain.mkdir()
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q", str(repo)], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], cwd=repo, check=True)
    subprocess.run([*git, "worktree", "add", "-q", str(tree)], cwd=repo, check=True)
    assert cli_module.main_checkout(tree) == cli_module.main_checkout(repo) == repo
    assert cli_module.main_checkout(plain) == plain


@pytest.mark.integration
def test_ending_the_cli_ends_its_command(state_dir, tmp_path):
    helper = subprocess.Popen([sys.executable, str(CLI), "run", "--", "sh", "-c", "echo $$ > pid; sleep 60"],
                              cwd=tmp_path, stdout=subprocess.DEVNULL)
    pid = tmp_path / "pid"
    wait_until(lambda: pid.exists() and pid.read_text().strip())
    helper.send_signal(signal.SIGTERM)
    helper.wait(timeout=10)
    assert not alive(int(pid.read_text()))
    assert entries(state_dir) == []
