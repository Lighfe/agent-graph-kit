#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Helper program of the agent-orchestration-kit. Prints one JSON object.

  aok.py run -- <command>        runs a heavy command in the current folder when the machine has room
  aok.py init-stage <plan.json>  makes the goal branch and the state of a stage from a plan
  aok.py next                    names the open tasks of the stage
  aok.py record-check <task> <sha> --verdict pass|fail --findings <text>
                                 keeps the result of a check
  aok.py check <task> <sha>      lets Codex check the commit of a task: pass, fail, unavailable or wait
  aok.py close <task> <sha>      merges a checked commit when the tests of the project pass with it
  aok.py give-up <task> --reason <text>
                                 marks a task as not done

Exit 0: there is an answer, also a negative one. Exit 2: `{"error": ...}`, wrong use or a broken state.
"""
from __future__ import annotations

import json
import shlex
import signal
import sys
from datetime import datetime
from pathlib import Path

# This file hides the package `aok` as long as its own folder comes first.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aok import check, compute, merge, state  # noqa: E402
from aok.state import tail  # noqa: E402

# Together below the 600 seconds of a Bash call.
MAX_WAIT_S = 60
TIMEOUT_S = 480
STOP_SIGNALS = (signal.SIGTERM, signal.SIGHUP)


class UsageError(Exception):
    pass


def main_checkout(cwd: Path) -> Path:
    """The same folder for all worktrees of a project. Outside a git repo: the folder itself."""
    try:
        return state.project_root(cwd)
    except (state.StateError, FileNotFoundError):
        return cwd


def run(args: list[str]) -> dict:
    if len(args) < 2 or args[0] != "--":
        raise UsageError("use: aok.py run -- <command>")
    command, cwd = args[1:], Path.cwd()
    result = compute.run(command, cwd=cwd, key=f"{main_checkout(cwd)}: {shlex.join(command)}",
                         timeout_s=TIMEOUT_S, max_wait_s=MAX_WAIT_S)
    return {"exit": result.exit, "output": tail(result.stdout, result.stderr), "peak_mb": result.peak_mb,
            "waited_s": result.waited_s, "reason": result.reason}


def init_stage(args: list[str]) -> dict:
    if len(args) != 1:
        raise UsageError("use: aok.py init-stage <plan.json>")
    try:
        plan = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    except ValueError as error:
        raise UsageError(f"{args[0]} is not valid JSON: {error}") from error
    return state.init_stage(state.project_root(Path.cwd()), plan)


def next_tasks(args: list[str]) -> dict:
    if args:
        raise UsageError("use: aok.py next")
    return merge.open_tasks(state.project_root(Path.cwd()))


def record_check(args: list[str]) -> dict:
    (task, sha), options = split(args, 2, ["--verdict", "--findings"],
                                 "record-check <task> <sha> --verdict pass|fail --findings <text>")
    merge.record_check(state.project_root(Path.cwd()), task, sha, options["--verdict"], options["--findings"], "claude")
    return {"task": task, "sha": sha, "verdict": options["--verdict"]}


def check_task(args: list[str]) -> dict:
    (task, sha), _ = split(args, 2, [], "check <task> <sha>")
    return check.check(state.project_root(Path.cwd()), task, sha, datetime.now().astimezone())


def close(args: list[str]) -> dict:
    (task, sha), _ = split(args, 2, [], "close <task> <sha>")
    return merge.close(state.project_root(Path.cwd()), task, sha)


def give_up(args: list[str]) -> dict:
    (task,), options = split(args, 1, ["--reason"], "give-up <task> --reason <text>")
    return merge.give_up(state.project_root(Path.cwd()), task, options["--reason"])


def split(args: list[str], count: int, names: list[str], usage: str) -> tuple[list[str], dict[str, str]]:
    """The first `count` arguments, and the options after them. The text of an option may begin with `--`."""
    first, rest = args[:count], args[count:]
    options = dict(zip(rest[::2], rest[1::2]))
    if len(first) != count or len(rest) != 2 * len(names) or set(options) != set(names):
        raise UsageError(f"use: aok.py {usage}")
    return first, options


COMMANDS = {"run": run, "init-stage": init_stage, "next": next_tasks,
            "record-check": record_check, "check": check_task, "close": close, "give-up": give_up}


def main(args: list[str]) -> int:
    try:
        if not args or args[0] not in COMMANDS:
            raise UsageError(f"use: aok.py {'|'.join(COMMANDS)} ...")
        answer, code = COMMANDS[args[0]](args[1:]), 0
    except (UsageError, state.StateError, compute.ComputeError, OSError) as error:
        answer, code = {"error": str(error)}, 2
    print(json.dumps(answer))
    return code


def stop(received: int, _frame) -> None:
    """A stopped helper ends its command too: SystemExit runs the clean-up. A second signal does not stop that."""
    for number in STOP_SIGNALS:
        signal.signal(number, signal.SIG_IGN)
    sys.exit(128 + received)


if __name__ == "__main__":
    for number in STOP_SIGNALS:
        signal.signal(number, stop)
    sys.exit(main(sys.argv[1:]))
