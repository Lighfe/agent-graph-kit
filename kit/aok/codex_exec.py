"""Runs `codex exec` once and says what came out of it. Cut down from `scripts/codex_exec.py` of agk.

Codex is started with `compute.run`. The reset time of a usage limit is in the file `codex-limit` in the state
folder of `compute`, or in the file named in `AOK_CODEX_LIMIT_FILE`.
"""
from __future__ import annotations

import json
import os
import re
import signal
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aok import compute


@dataclass(frozen=True)
class CodexRun:
    status: str  # "ok" | "no_room" | "transient" | "timeout" | "invalid_output" | "unavailable" | "unknown"
    output: dict | None
    reason: str


# Keep the user config, AGENTS.md, skills, hooks and apps out of the run, report errors as JSON events on stdout,
# and end a network outage after a few minutes.
BASE_FLAGS: list[str] = [
    "--json", "--ephemeral", "--ignore-user-config",
    "--disable", "hooks", "--disable", "apps", "--disable", "unbounded_connection_retries",
    "-c", "project_doc_max_bytes=0", "-c", "skills.include_instructions=false",
]

# The first match wins, no match is "unknown".
FAILURE_PATTERNS: list[tuple[str, re.Pattern]] = [(status, re.compile(rx, re.MULTILINE)) for status, rx in [
    ("unavailable", r"codex'?: (?:(?:command )?not found|No such file or directory)|No such file or directory: 'codex'"),
    ("unavailable", r"^(?:ERROR: )?(?:unexpected status 401 Unauthorized|Not logged in$)"),
    ("unavailable", r"^(?:ERROR: )?(?:You've hit your usage limit|You hit your spend cap|Your workspace is out of credits"
                    r"|Quota exceeded\. Check your plan|To use Codex with your ChatGPT plan)"),
    ("transient", r"^(?:ERROR: )?exceeded retry limit, last status: 429"),
    ("transient", r"^(?:ERROR: )?rate limit exceeded: "),
    ("transient", r"^(?:ERROR: )?We're currently experiencing high demand"),
    ("transient", r"^(?:ERROR: )?Selected model is at capacity"),
    ("transient", r"^(?:ERROR: )?(?:unexpected status 5\d\d|exceeded retry limit, last status: 5\d\d)"),
    ("transient", r"^(?:ERROR: )?(?:Connection failed: |stream disconnected before completion: )"),
]]

PANIC_PATTERN = re.compile(r"^thread '[^'\n]*' panicked at.*$", re.MULTILINE)
SIGNAL_MAX = 64
REASON_MAX = 500

# --- redaction ---

REDACTED = "[redacted]"
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD", re.IGNORECASE)
SECRET_MIN = 8
SECRET_PATTERNS: list[tuple[re.Pattern, str]] = [(re.compile(rx, re.IGNORECASE), repl) for rx, repl in [
    (r"(authorization:)[^\n]*", r"\1 " + REDACTED),
    (r"\b(bearer)[ \t]+\S{8,}", r"\1 " + REDACTED),
    (r"gh[pousr]_[a-z0-9]{20,}", REDACTED),
    (r"github_pat_[a-z0-9_]{20,}", REDACTED),
    (r"sk-[a-z0-9_-]{20,}", REDACTED),
    (r"((?:token|key|password)=)[^\s&\"'`]+", r"\1" + REDACTED),
]]


def _secret_values(environ) -> list[str]:
    """Values of secret-looking env vars (and their whitespace-joined, JSON- and repr-escaped
    forms, and each stripped line of a multi-line value), at least SECRET_MIN characters, longest
    first, so a longer form is always replaced before a shorter one."""
    values: set[str] = set()
    for name, value in environ.items():
        if not SECRET_NAME.search(name) or len(value) < SECRET_MIN:
            continue
        lines = [line.strip() for line in value.splitlines()]
        for form in (value, " ".join(value.split()), json.dumps(value)[1:-1], repr(value)[1:-1], *lines):
            if len(form) >= SECRET_MIN:
                values.add(form)
    return sorted(values, key=len, reverse=True)


def redact(text: str, environ=None) -> str:
    """Replace secret-looking env values and common credential patterns with [redacted]."""
    for value in _secret_values(os.environ if environ is None else environ):
        text = text.replace(value, REDACTED)
    for pattern, repl in SECRET_PATTERNS:
        text = pattern.sub(repl, text)
    return text


def one_line(text: str) -> str:
    """One redacted line, cut to REASON_MAX. Redacted first: a cut secret no longer matches."""
    line = " ".join(redact(text).split())
    return line if len(line) <= REASON_MAX else line[:REASON_MAX - 3] + "..."


# --- failures ---

def _turn_failed(stdout: str) -> str | None:
    """Message of the last `turn.failed` event on stdout (`--json`), or None."""
    message = None
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "turn.failed":
            error = event.get("error")
            if isinstance(error, dict) and isinstance(error.get("message"), str):
                message = error["message"]
    return message


def _table_status(text: str) -> str | None:
    for status, pattern in FAILURE_PATTERNS:
        if pattern.search(text):
            return status
    return None


def _signal_number(returncode: int) -> int | None:
    if returncode < 0:
        return -returncode
    if 128 < returncode <= 128 + SIGNAL_MAX:
        return returncode - 128
    return None


def _crash(returncode: int, text: str) -> str | None:
    """"codex crashed (panic): <panic line>" or "codex crashed (signal <NAME>)", or None."""
    panic = PANIC_PATTERN.search(text)
    if panic:
        return "codex crashed (panic): " + one_line(panic.group(0))
    number = _signal_number(returncode)
    if number is None:
        return None
    try:
        name = signal.Signals(number).name
    except ValueError:
        name = str(number)
    return f"codex crashed (signal {name})"


def _failure(returncode: int, stdout: str, stderr: str) -> CodexRun:
    """Codex ended with an error. The reason never holds the prompt, which Codex prints on stderr."""
    message = _turn_failed(stdout)
    text = stderr if message is None else message
    status, crash = _table_status(text), _crash(returncode, redact(text))
    if status is None and _signal_number(returncode) == signal.SIGKILL:
        return CodexRun("unknown", None, "Codex was killed (SIGKILL), most likely because the memory was full")
    if status is None and crash:
        return CodexRun("transient", None, crash)
    return CodexRun(status or "unknown", None, _failure_reason(message, stderr))


def _failure_reason(message: str | None, stderr: str) -> str:
    if message is not None:
        return one_line(message) or "codex failed without a message"
    # Redacted before a line is picked: a secret can go over several lines.
    lines = [line for line in redact(stderr).splitlines() if line.strip()]
    for line in lines:
        if any(pattern.search(line) for _, pattern in FAILURE_PATTERNS):
            return one_line(line)
    return one_line(lines[-1]) if lines else "codex failed without a message"


# --- the run ---

def run_codex(prompt: str, *, schema: Path, out: Path, sandbox_args: list[str], model: str, effort: str, key: str,
              timeout_s: float, max_wait_s: float, cwd: Path) -> CodexRun:
    """One `codex exec` run in `cwd`. Codex writes its answer to the new file `out`."""
    command = ["codex", "exec", *BASE_FLAGS, "-m", model, "-c", f'model_reasoning_effort="{effort}"', *sandbox_args,
               "-C", str(cwd), "--output-schema", str(schema), "-o", str(out), "-"]
    result = compute.run(command, cwd=cwd, key=key, timeout_s=timeout_s, max_wait_s=max_wait_s, stdin=prompt)
    if result.reason == "no room":
        return CodexRun("no_room", None, "there was no room on the machine for Codex")
    if result.reason == "time limit":
        return CodexRun("timeout", None, f"Codex gave no result after {timeout_s:.0f} s")
    if result.reason:
        return CodexRun("unknown", None, f"Codex was killed: {result.reason}")
    if result.exit != 0:
        return _failure(result.exit, result.stdout, result.stderr)
    try:
        data = json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return CodexRun("invalid_output", None, f"the answer of Codex is not JSON: {one_line(str(error))}")
    if not isinstance(data, dict):
        return CodexRun("invalid_output", None, "the answer of Codex is not a JSON object")
    return CodexRun("ok", data, "")


# --- the reset time of a usage limit ---

_USAGE_LIMIT = re.compile(r"You've hit your usage limit", re.IGNORECASE)
_TRY_AGAIN = re.compile(r"try again at ([^\n]*)", re.IGNORECASE)
_DATE_TIME = re.compile(r"^([A-Za-z]{3})[A-Za-z]*\.? (\d{1,2})(?:st|nd|rd|th)?,? (?:(\d{4}),? )?"
                        r"(\d{1,2}):(\d{2}) ?([AaPp][Mm])$")
_TIME_ONLY = re.compile(r"^(\d{1,2}):(\d{2}) ?([AaPp][Mm])$")


def _hour24(hour: int, meridiem: str) -> int | None:
    if not 1 <= hour <= 12:
        return None
    return hour % 12 + (12 if meridiem.lower() == "pm" else 0)


def parse_reset_time(text: str, now: datetime) -> datetime | None:
    """The reset time of a usage limit message, as an aware datetime, or None. Local time of this
    machine; a time-only value is the next occurrence of that clock time after `now`; a date without
    a year is the next occurrence of that date. None for no usage limit, no time or an unparseable time."""
    if not _USAGE_LIMIT.search(text):
        return None
    m = _TRY_AGAIN.search(text)
    if m is None:
        return None
    value = " ".join(m.group(1).split()).rstrip(".").strip()
    local_now = now.astimezone()
    try:
        d = _DATE_TIME.match(value)
        if d is not None:
            month = datetime.strptime(d.group(1).title(), "%b").month
            hour = _hour24(int(d.group(4)), d.group(6))
            if hour is None:
                return None
            if d.group(3):
                return datetime(int(d.group(3)), month, int(d.group(2)), hour, int(d.group(5))).astimezone()
            for year in (local_now.year, local_now.year + 1):
                found = datetime(year, month, int(d.group(2)), hour, int(d.group(5))).astimezone()
                if found > local_now:
                    return found
            return None
        t = _TIME_ONLY.match(value)
        if t is not None:
            hour = _hour24(int(t.group(1)), t.group(3))
            if hour is None:
                return None
            found = local_now.replace(hour=hour, minute=int(t.group(2)), second=0, microsecond=0)
            if found <= local_now:
                found = (found.replace(tzinfo=None) + timedelta(days=1)).astimezone()
            return found
    except ValueError:
        return None
    return None


def format_reset_time(when: datetime) -> str:
    return when.astimezone().strftime("%Y-%m-%d %H:%M %z")


def limit_file() -> Path:
    named = os.environ.get("AOK_CODEX_LIMIT_FILE")
    return Path(named) if named else compute.state_dir() / "codex-limit"


def read_limit() -> datetime | None:
    """The stored reset time, None when the file is missing or broken."""
    try:
        when = datetime.fromisoformat(limit_file().read_text(encoding="utf-8").strip())
    except (OSError, ValueError, UnicodeError, RuntimeError):
        return None
    return when if when.tzinfo is not None else None


def write_limit(when: datetime) -> None:
    """Store the reset time. A failed write is ignored: the next run just calls Codex."""
    try:
        path = limit_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(when.astimezone(timezone.utc).isoformat() + "\n", encoding="utf-8")
    except (OSError, RuntimeError):
        pass
