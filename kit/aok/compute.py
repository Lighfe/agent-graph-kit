"""Decides when and where a heavy command (tests, builds, browsers, Codex) runs.

Every heavy command of the kit goes through `run`. Only `_start` knows that the command runs on this
machine. State, shared by all projects of the machine, in `~/.local/state/agent-orchestration-kit/`
or `AOK_STATE_DIR`:

  running/<pid>.json   commands that run, named after the process that called `run`
  waiting/<pid>.json   commands that wait for room, with their number in the queue
  peaks.json           the highest memory use seen for each key
  lock                 held to read and change these files, never while a command runs
"""
from __future__ import annotations

import fcntl
import functools
import json
import os
import signal
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

PROC = Path("/proc")
UNKNOWN_NEED_MB = 1024
LOAD_PER_CPU = 1.5
POLL_S = 0.2


class ComputeError(Exception):
    """The state on disk cannot be used."""


@dataclass(frozen=True)
class Machine:
    total_mb: int
    available_mb: int
    load: float
    cpus: int


@dataclass(frozen=True)
class Running:
    need_mb: int
    used_mb: int


@dataclass(frozen=True)
class Result:
    exit: int | None  # None: no room, time limit or memory, see `reason`
    stdout: str
    stderr: str
    peak_mb: int
    waited_s: int
    reason: str


def has_room(need_mb: int, machine: Machine, running: list[Running]) -> bool:
    if not running:
        return True  # so that nothing waits forever
    if machine.load >= LOAD_PER_CPU * machine.cpus:
        return False
    still_to_take = sum(max(0, r.need_mb - r.used_mb) for r in running)
    return need_mb <= machine.available_mb - still_to_take - machine.total_mb / 10


def agent_slots() -> int:
    """How many tasks may be worked on at once: the agent cap of Claude Code, minus one for closing."""
    try:
        cap = int(os.environ["CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS"])
    except (KeyError, ValueError):
        cap = min(16, (os.cpu_count() or 1) - 2)
    return max(1, cap - 1)


def need_mb(key: str) -> int:
    return _peaks().get(key, UNKNOWN_NEED_MB)


def run(command: list[str] | str, *, cwd: Path, key: str, timeout_s: int,
        max_wait_s: int | None = None, stdin: str = "") -> Result:
    """Waits for room, then runs the command (a string goes to `sh`) and learns its memory use."""
    asked = time.monotonic()
    entry = _wait_for_room(key, timeout_s, max_wait_s)
    waited_s = int(time.monotonic() - asked)
    if entry is None:
        return Result(None, "", "", 0, waited_s, "no room")
    try:
        return _run_now(command, cwd, key, timeout_s, stdin, waited_s, entry)
    finally:
        entry.unlink(missing_ok=True)


def _run_now(command, cwd: Path, key: str, timeout_s: int, stdin: str, waited_s: int, entry: Path) -> Result:
    # Files, not pipes: a background child that keeps the output open cannot hold up the result.
    with tempfile.TemporaryFile() as given, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        given.write(stdin.encode())
        given.seek(0)
        try:
            process, capped = _start(command, cwd, given, out, err)
        except OSError as error:
            return Result(127, "", str(error), 0, waited_s, "")
        try:
            _write(entry, {**_read(entry), "command": {"pid": process.pid, "start": _start_time(process.pid)}})
            in_time, peak_mb, measured = _watch(process, timeout_s)
        finally:
            _end_group(process)

        reason = ""
        if not in_time:
            reason = "time limit"
        elif capped and process.returncode == -signal.SIGKILL:
            reason = "memory"
            # The last measurement can be far below the use at the kill. The command did reach the cap.
            _learn(key, max(need_mb(key), _cap_mb(read_machine())))
        if measured:
            _learn(key, peak_mb)
        texts = []
        for stream in (out, err):
            stream.seek(0)
            texts.append(stream.read().decode(errors="replace"))
        return Result(None if reason else process.returncode, *texts, peak_mb, waited_s, reason)


def _start(command, cwd: Path, stdin, stdout, stderr) -> tuple[subprocess.Popen, bool]:
    """The only place that starts a heavy command. Says also if the command has a memory cap.

    The process id is also the id of the process group: `systemd-run --scope` becomes the command.
    """
    argv = ["/bin/sh", "-c", command] if isinstance(command, str) else list(command)
    cap_mb = _cap_mb(read_machine())
    capped = cap_mb > 0 and _can_cap()
    if capped:
        argv = [*_cap_prefix(cap_mb), "--", *argv]
    process = subprocess.Popen(argv, cwd=cwd, stdin=stdin, stdout=stdout, stderr=stderr, start_new_session=True)
    return process, capped


def _cap_mb(machine: Machine) -> int:
    return machine.total_mb * 60 // 100


def _cap_prefix(cap_mb: int) -> list[str]:
    # OOMPolicy=kill: the whole command dies, not only the child that used the memory.
    # --expand-environment=no: otherwise systemd-run replaces `$` in the command itself.
    return ["systemd-run", "--user", "--scope", "--quiet", "-p", f"MemoryMax={cap_mb}M", "-p", "MemorySwapMax=0",
            "-p", "OOMPolicy=kill", "--expand-environment=no"]


@functools.cache
def _can_cap() -> bool:
    try:
        return subprocess.run([*_cap_prefix(100), "--", "true"], stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _watch(process: subprocess.Popen, timeout_s: int) -> tuple[bool, int, bool]:
    """Waits for the command: (ended in time, highest memory use, long enough to learn from).

    The first look comes right after the start and says nothing about the need of the command.
    """
    end = time.monotonic() + timeout_s
    peak_mb, looks = 0, 0
    while True:
        peak_mb, looks = max(peak_mb, _group_mb(process.pid)), looks + 1
        try:
            process.wait(timeout=min(1, max(0, end - time.monotonic())))
            return True, peak_mb, looks > 1
        except subprocess.TimeoutExpired:
            if time.monotonic() >= end:
                return False, peak_mb, looks > 1


def _end_group(process: subprocess.Popen) -> None:
    """Ends what is left of the command and waits until it is gone."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):  # macOS says PermissionError for a group of zombies
        pass
    process.wait()
    end = time.monotonic() + 5
    while _group(process.pid) and time.monotonic() < end:
        time.sleep(0.02)


# --- the queue ---

def _wait_for_room(key: str, timeout_s: int, max_wait_s: int | None) -> Path | None:
    """The entry in running/ when the command may start, None when there was no room in time."""
    pid, thread = os.getpid(), threading.current_thread()
    name = f"{pid}.json" if thread is threading.main_thread() else f"{pid}-{thread.native_id}.json"
    waiting, running = _state_dir() / "waiting" / name, _state_dir() / "running" / name
    me = {"pid": pid, "start": _start_time(pid)}
    end = None if max_wait_s is None else time.monotonic() + max_wait_s
    number = None
    try:
        while True:
            with _locked():
                queue = [entry["number"] for entry in _living("waiting")]
                if number is None:
                    number = max(queue, default=0) + 1
                    _write(waiting, {**me, "number": number})
                    queue.append(number)
                need = need_mb(key)
                if number == min(queue) and has_room(need, read_machine(), _running()):
                    _write(running, {**me, "need_mb": need, "ends": time.time() + timeout_s})
                    return running
            if end is not None and time.monotonic() >= end:
                return None
            time.sleep(POLL_S if end is None else min(POLL_S, max(0, end - time.monotonic())))
    finally:
        waiting.unlink(missing_ok=True)


def _running() -> list[Running]:
    return [Running(entry["need_mb"], _group_mb(entry["command"]["pid"]) if "command" in entry else 0)
            for entry in _living("running")]


def _living(folder: str) -> list[dict]:
    """The entries whose process exists. Removes the others."""
    found = []
    for path in (_state_dir() / folder).glob("*.json"):
        try:
            entry = _read(path)
        except FileNotFoundError:
            continue  # its process has just ended
        if _exists(entry) or _is_left_behind(entry):
            found.append(entry)
        else:
            path.unlink(missing_ok=True)
    return found


def _is_left_behind(entry: dict) -> bool:
    """The caller of `run` was killed, but its command goes on. It counts until its time limit."""
    return "command" in entry and _exists(entry["command"]) and time.time() < entry["ends"]


# --- files ---

def _state_dir() -> Path:
    return Path(os.environ.get("AOK_STATE_DIR") or Path.home() / ".local/state/agent-orchestration-kit")


@contextmanager
def _locked():
    for folder in ("running", "waiting"):
        (_state_dir() / folder).mkdir(parents=True, exist_ok=True)
    with open(_state_dir() / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except ValueError as error:
        raise ComputeError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(data, dict):
        raise ComputeError(f"{path} does not hold a JSON object")
    return data


def _write(path: Path, data: dict) -> None:
    """A reader sees the old or the new content, never a part."""
    new = path.with_suffix(".tmp")
    new.write_text(json.dumps(data))
    new.replace(path)


def _peaks() -> dict:
    try:
        return _read(_state_dir() / "peaks.json")
    except FileNotFoundError:
        return {}


def _learn(key: str, used_mb: int) -> None:
    with _locked():
        peaks = _peaks()
        if used_mb > peaks.get(key, 0):
            _write(_state_dir() / "peaks.json", {**peaks, key: used_mb})


# --- the machine ---

def read_machine() -> Machine:
    cpus = os.cpu_count() or 1
    try:
        memory = dict(line.split(":", 1) for line in (PROC / "meminfo").read_text().splitlines())
        total, available = (int(memory[name].split()[0]) // 1024 for name in ("MemTotal", "MemAvailable"))
        load = float((PROC / "loadavg").read_text().split()[0])
    except FileNotFoundError:
        return Machine(0, 0, 0.0, cpus)  # no room next to another command: one at a time
    return Machine(total, available, load, cpus)


def _stat(pid: int | str) -> list[str] | None:
    """The fields of /proc/<pid>/stat from the state on, None when the process does not exist."""
    try:
        return (PROC / str(pid) / "stat").read_text(errors="replace").rpartition(")")[2].split()
    except (FileNotFoundError, ProcessLookupError):
        return None


def _start_time(pid: int) -> int | None:
    """Tells a process from a later one with the same id."""
    stat = _stat(pid)
    return int(stat[19]) if stat else None


def _exists(process: dict) -> bool:
    if PROC.exists():
        stat = _stat(process["pid"])
        return stat is not None and stat[0] != "Z" and int(stat[19]) == process["start"]
    try:
        os.kill(process["pid"], 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def _group(pgid: int) -> list[str]:
    """The living processes of a process group."""
    pids = [path.name for path in PROC.glob("[0-9]*")]
    return [pid for pid in pids if (stat := _stat(pid)) and stat[0] != "Z" and int(stat[2]) == pgid]


def _group_mb(pgid: int) -> int:
    total_kb = 0
    for pid in _group(pgid):
        try:
            status = (PROC / pid / "status").read_text(errors="replace")
        except (FileNotFoundError, ProcessLookupError):
            continue
        total_kb += sum(int(line.split()[1]) for line in status.splitlines() if line.startswith("VmRSS:"))
    return total_kb // 1024
