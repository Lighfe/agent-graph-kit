#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Helper program of the agent-orchestration-kit. Prints one JSON object.

  aok.py run -- <command>   runs a heavy command in the current folder when the machine has room

Exit 0: there is an answer, also a negative one. Exit 2: `{"error": ...}`, wrong use or a broken state.
"""
from __future__ import annotations

import json
import shlex
import signal
import subprocess
import sys
from pathlib import Path

# This file hides the package `aok` as long as its own folder comes first.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aok import compute  # noqa: E402

# Together below the 600 seconds of a Bash call.
MAX_WAIT_S = 60
TIMEOUT_S = 480
OUTPUT_LINES = 60


class UsageError(Exception):
    pass


def main_checkout(cwd: Path) -> Path:
    """The same folder for all worktrees of a project. Outside a git repo: the folder itself."""
    try:
        git = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                             cwd=cwd, capture_output=True, text=True)
    except FileNotFoundError:
        return cwd
    return Path(git.stdout.strip()).parent if git.returncode == 0 else cwd


def tail(stdout: str, stderr: str) -> str:
    """The last lines of both streams. A long stream does not push out the end of the other one."""
    out, err = stdout.splitlines(), stderr.splitlines()
    keep_err = min(len(err), max(OUTPUT_LINES // 2, OUTPUT_LINES - len(out)))
    keep_out = OUTPUT_LINES - keep_err
    return "\n".join(out[-keep_out:] + err[len(err) - keep_err:])


def run(args: list[str]) -> dict:
    if len(args) < 2 or args[0] != "--":
        raise UsageError("use: aok.py run -- <command>")
    command, cwd = args[1:], Path.cwd()
    result = compute.run(command, cwd=cwd, key=f"{main_checkout(cwd)}: {shlex.join(command)}",
                         timeout_s=TIMEOUT_S, max_wait_s=MAX_WAIT_S)
    return {"exit": result.exit, "output": tail(result.stdout, result.stderr), "peak_mb": result.peak_mb,
            "waited_s": result.waited_s, "reason": result.reason}


COMMANDS = {"run": run}


def main(args: list[str]) -> int:
    try:
        if not args or args[0] not in COMMANDS:
            raise UsageError(f"use: aok.py {'|'.join(COMMANDS)} ...")
        answer, code = COMMANDS[args[0]](args[1:]), 0
    except (UsageError, compute.ComputeError, OSError) as error:
        answer, code = {"error": str(error)}, 2
    print(json.dumps(answer))
    return code


if __name__ == "__main__":
    # A stopped helper ends its command too: SystemExit runs the clean-up in compute.run.
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda received, _frame: sys.exit(128 + received))
    sys.exit(main(sys.argv[1:]))
