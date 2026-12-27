#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Facts for the monitoring boards (issue #310): stage issues, the attribution marker, the open launch
(issue #327), usage limits, the active seconds of Claude Code (issue #333) and the subagents of each launch (issue #334) as Prometheus metrics on 127.0.0.1 or, when `board.py up` asks, on the gateway of the Docker network.

  uv run --script facts.py [--host ADDRESS] [--port N] [--interval SECONDS] [--loki URL]

Every 30 s it reads GitHub with `gh` (read only: `issue list`, `issue view`, `api` GET) for each project of
`<state dir>/monitor-projects.json`, and the usage-limit files `usage-limits-claude.jsonl` and
`usage-limits-codex.jsonl` in the same folder. Every 10 s it reads the Claude Code events of the last minutes
from Loki (read only, default `http://127.0.0.1:<AGK_LOKI_PORT, default 3100>`) and counts the active seconds
per project, launch and role (see "active seconds" below). It serves the result at
`http://<host, default 127.0.0.1>:<AGK_FACTS_PORT, default 9464>/metrics`.
The host must be a private or loopback IP address; `0.0.0.0`, `::`, an empty host and a public address are refused. `board.py up` starts it and `board.py down` stops it.
An error in a read never stops the server: the previous metrics stay and the error goes to stderr (the log).
GitHub and Loki are read apart, so an error of one does not stop the other.
It writes no comment, no label and no file of a repo.
Spec: docs/specs/2026-11-13-otel-monitoring-boards.md, "Attribution to project, stage and issue"
"""

import argparse
import bisect
import importlib.util
import ipaddress
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_PORT = 9464
DEFAULT_INTERVAL = 30.0
HOST = "127.0.0.1"
GH_TIMEOUT = 120
DEFAULT_LOKI_PORT = "3100"
LOKI_TIMEOUT = 30

# The pattern LAUNCH of `.claude/hooks/issue_state.py`: a launch receipt.
ROLES = "pm|engineer|qa|planner"
LAUNCH = re.compile(rf"^## Launch: ((?:{ROLES}) \((?:attempt|continued, round) (\d+)\))$")
RECEIPT_ROLE = re.compile(rf"^({ROLES}) ")
NOT_STARTED = "## Launch not started: "


class HostRefused(ValueError):
    """The listen address is not one that facts.py may use."""


def check_host(host):
    """The listen address as a string, or raise HostRefused. Only a private, loopback or link-local IP
    address passes: never `0.0.0.0`, `::`, an empty host, a name or a public address."""
    text = (host or "").strip() if isinstance(host, str) else ""
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        raise HostRefused(f"host {host!r} is not an IP address") from None
    if addr.is_unspecified or addr.is_multicast:
        raise HostRefused(f"host {text} listens on every interface")
    if not (addr.is_private or addr.is_loopback or addr.is_link_local):
        raise HostRefused(f"host {text} is a public address")
    return text


class ReadError(Exception):
    """A read of GitHub or of a state file failed; the previous facts stay."""


def log(text):
    print(f"facts: {time.strftime('%Y-%m-%dT%H:%M:%S')} {text}", file=sys.stderr, flush=True)


def _load_data():
    spec = importlib.util.spec_from_file_location("agk_monitor_data", HERE / "data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def state_dir():
    """`data.state_dir()` of this skill: `$XDG_STATE_HOME/agent-graph-kit`, else under `~/.local/state`."""
    return _load_data().state_dir()


# --- reading GitHub (read only) ---------------------------------------------------------------

def run_gh(args, cwd):
    """Run `gh <args>` in `cwd` and return stdout. Only read calls are made by the callers."""
    try:
        res = subprocess.run(["gh", *args], cwd=cwd, capture_output=True, text=True, timeout=GH_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as e:
        raise ReadError(f"`gh {' '.join(args[:2])}` did not run in {cwd}: {e}")
    if res.returncode != 0:
        lines = (res.stderr or "").strip().splitlines()
        raise ReadError(f"`gh {' '.join(args[:2])}` failed in {cwd} (exit {res.returncode})"
                        + (f": {lines[-1]}" if lines else ""))
    return res.stdout


def gh_json(args, cwd):
    try:
        return json.loads(run_gh(args, cwd))
    except ValueError as e:
        raise ReadError(f"`gh {' '.join(args[:2])}` gave no JSON: {e}")


def gh_json_stream(args, cwd):
    """The objects of a stream of JSON values (what `gh api --paginate --jq '.[] | {...}'` prints)."""
    text = run_gh(args, cwd)
    dec, pos, out = json.JSONDecoder(), 0, []
    while True:
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos >= len(text):
            return out
        try:
            obj, pos = dec.raw_decode(text, pos)
        except ValueError as e:
            raise ReadError(f"`gh {' '.join(args[:2])}` gave no JSON: {e}")
        out.append(obj)


def _num(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def stage_issues(cwd):
    """The open stage issues: [{"number", "title"}], newest number first."""
    rows = gh_json(["issue", "list", "--label", "stage", "--state", "open", "--json", "number,title",
                    "--limit", "100"], cwd)
    if not isinstance(rows, list):
        raise ReadError("`gh issue list` gave no list")
    stages = [r for r in rows if isinstance(r, dict) and _num(r.get("number")) is not None]
    return sorted(stages, key=lambda r: -r["number"])


def sub_issues(cwd, stage):
    """The sub-issues of a stage in the list order of GitHub: [{"number", "title", "state", "closed_at"}]."""
    rows = gh_json_stream(["api", "--paginate", f"repos/{{owner}}/{{repo}}/issues/{stage}/sub_issues",
                           "--jq", ".[] | {number, title, state, closed_at}"], cwd)
    return [r for r in rows if isinstance(r, dict) and _num(r.get("number")) is not None]


def comments_of(cwd, number):
    data = gh_json(["issue", "view", str(number), "--json", "comments"], cwd)
    comments = data.get("comments") if isinstance(data, dict) else None
    if not isinstance(comments, list):
        raise ReadError(f"`gh issue view {number}` gave no comments")
    return [c for c in comments if isinstance(c, dict)]


# --- the marker -------------------------------------------------------------------------------

def _first_line(body):
    return body.strip().splitlines()[0].strip() if isinstance(body, str) and body.strip() else ""


def receipts(comments):
    """The launch receipts of one issue that count: from the owner, and not followed by a comment
    `## Launch not started: <same role and attempt>`. Each is {"createdAt", "role", "n", "agent", "open"}.
    `open` is true while no owner comment on the issue is newer than the receipt: a result, a
    `## Launch stopped by outage: …` comment or any other owner comment ends the launch."""
    owner = [c for c in comments if c.get("authorAssociation") == "OWNER" and isinstance(c.get("createdAt"), str)]
    owner.sort(key=lambda c: c["createdAt"])
    out = []
    for i, c in enumerate(owner):
        m = LAUNCH.match(_first_line(c.get("body")))
        if not m:
            continue
        label = m.group(1)
        if any(_first_line(later.get("body")) == NOT_STARTED + label for later in owner[i + 1:]):
            continue
        agent = ""
        for line in c["body"].strip().splitlines()[1:]:
            if line.startswith("Agent:"):
                agent = line[len("Agent:"):].strip()
                break
        out.append({"createdAt": c["createdAt"], "role": RECEIPT_ROLE.match(label).group(1),
                    "n": m.group(2), "agent": agent,
                    "open": not any(later["createdAt"] > c["createdAt"] for later in owner[i + 1:])})
    return out


def marker_role(receipt):
    if receipt["role"] == "qa":
        return "qa-codex" if receipt["agent"] == "qa-codex" else "qa-claude"
    return receipt["role"]


class Marker(dict):
    """The labels of `agk_marker`. `launch_open` tells whether the launch of the marker is still in work
    (the series `agk_launch_open`); it is not a label, so the marker compares like a plain dict."""

    launch_open = False


def pick_marker(stages, at=None):
    """The marker of one project now, or at the time `at` (text as `createdAt`). `stages` is a list of
    {"number", "receipts_stage", "subs"} where `subs` holds {"number", "state", "closed_at", "receipts"}. Receipts: planner on the stage issue, the others on the
    sub-issues. The newest receipt by `createdAt` wins; its issue closed and no newer receipt, or no
    receipt at all, gives the stage-level orchestrator marker. None when the project has no open stage.
    The result is a Marker: its `launch_open` is the `open` of the receipt it came from."""
    if not stages:
        return None
    best = None  # (createdAt, stage number, issue number or None, receipt, issue closed)

    def newer(r):
        return (at is None or r["createdAt"] <= at) and (best is None or r["createdAt"] > best[0])

    for st in stages:
        for r in st["receipts_stage"]:
            if r["role"] == "planner" and newer(r):
                best = (r["createdAt"], st["number"], None, r, False)
        for sub in st["subs"]:
            closed = sub["state"] == "closed" and (at is None or (sub.get("closed_at") or "") <= at)
            for r in sub["receipts"]:
                if r["role"] != "planner" and newer(r):
                    best = (r["createdAt"], st["number"], sub["number"], r, closed)
    if best is None:
        return Marker({"stage": str(stages[0]["number"]), "issue": "", "role": "orchestrator", "launch": ""})
    _, stage, issue, r, closed = best
    if closed:
        return Marker({"stage": str(stage), "issue": "", "role": "orchestrator", "launch": ""})
    marker = Marker({"stage": str(stage), "issue": "" if issue is None else str(issue), "role": marker_role(r),
                     "launch": f"{r['role']}-{r['n']}"})
    marker.launch_open = bool(r.get("open"))
    return marker


def read_project(entry):
    """Facts of one project: {"issues": [labels], "marker": labels or None, "stages": what `pick_marker` reads}."""
    project, cwd = entry["project"], entry["repo"]
    stages = []
    issues = []
    for st in stage_issues(cwd):
        subs = []
        for order, sub in enumerate(sub_issues(cwd, st["number"]), start=1):
            title = sub.get("title") if isinstance(sub.get("title"), str) else ""
            issues.append({"agk_project": project, "stage": str(st["number"]), "issue": str(sub["number"]),
                           "title": title, "order": str(order)})
            subs.append({"number": sub["number"], "state": str(sub.get("state", "")).lower(),
                         "closed_at": sub.get("closed_at"),
                         "receipts": receipts(comments_of(cwd, sub["number"]))})
        stages.append({"number": st["number"], "receipts_stage": receipts(comments_of(cwd, st["number"])),
                       "subs": subs})
    marker = pick_marker(stages)
    if marker is not None:
        launch_open = marker.launch_open
        marker = Marker({"agk_project": project, **marker})
        marker.launch_open = launch_open
    return {"issues": issues, "marker": marker, "stages": stages}


# --- usage limits -----------------------------------------------------------------------------

def read_usage_limits(directory):
    """{(provider, window): percent} from the two usage-limit files; the last valid line wins. A line is
    valid when `v` is 1, `used_percent` is a finite number and `provider` and `window` are non-empty text.
    A missing file gives nothing; a bad line is skipped."""
    limits = {}
    for name in ("usage-limits-claude.jsonl", "usage-limits-codex.jsonl"):
        path = Path(directory) / name
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            continue
        except OSError as e:
            log(f"cannot read {path}: {e}")
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                log(f"{path}:{lineno}: not JSON, skipped")
                continue
            if not isinstance(row, dict):
                continue
            v, pct, prov, win = row.get("v"), row.get("used_percent"), row.get("provider"), row.get("window")
            if (isinstance(v, int) and not isinstance(v, bool) and v == 1
                    and isinstance(pct, (int, float)) and not isinstance(pct, bool) and math.isfinite(pct)
                    and isinstance(prov, str) and prov.strip() and isinstance(win, str) and win.strip()):
                limits[(prov, win)] = float(pct)
            else:
                log(f"{path}:{lineno}: not a valid usage line, skipped")
    return limits


# --- active seconds of Claude Code (issue #333) ------------------------------------------------
#
# Each event `claude_code.api_request` and `claude_code.tool_result` in Loki has the duration of the call, and
# its time is the end of the call: a period of work. The active time is the union of the periods. Prometheus
# rules cannot read Loki, and a sum in Loki is no union, so it is computed here. The launch of a call comes from
# the times of the launch receipts, not from the minute in which it is counted: a launch can follow another one
# within seconds. All times are nanoseconds.

SECOND = 10**9
ACTIVE_INTERVAL = 10.0
SEED = 24 * 3600 * SECOND  # how far back the first read goes, to know what an earlier process counted
READ_OVERLAP = 600 * SECOND  # each read goes back this far before the last one, for events that come late
WAIT = 120 * SECOND  # how long seconds wait for the name of their subagent and for the launch receipts
PAGE = 5000  # the default max_entries_limit_per_query of Loki
# `keep` leaves out all other fields: no account data, session id, command text or file path is read.
EVENTS = ('{agk_project=~".+"} |~ "^claude_code[.](api_request|tool_result)$"'
          " | keep agk_project, event_name, duration_ms, agent_id, agent_name, query_source")
AGENT_ROLES = {"pm": "pm", "software-engineer": "engineer", "frontend-engineer": "engineer",
               "qa-engineer": "qa-claude", "planner": "planner"}
NO_WORK = {"prompt_suggestion", "generate_session_title"}  # query_source of requests that are no work


def agent_role(name):
    """The role of a subagent from its `agent_name`, with or without a plugin prefix (`agk:pm`)."""
    return AGENT_ROLES.get(name.rsplit(":", 1)[-1], "other")


def cover(periods, begin, end):
    """Add [begin, end] to `periods` (a sorted list of [begin, end] with gaps between them) and return how
    much of it was not covered before."""
    if end <= begin:
        return 0
    i = bisect.bisect_left(periods, begin, key=lambda p: p[1])
    j = bisect.bisect_right(periods, end, key=lambda p: p[0])
    old = periods[i:j]
    new = end - begin - sum(min(e, end) - max(b, begin) for b, e in old)
    periods[i:j] = [[min([begin] + [b for b, _ in old]), max([end] + [e for _, e in old])]]
    return new


def github_time(ns):
    """A time in the form of `createdAt` and `closed_at` of GitHub (full seconds), to compare with them."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ns // SECOND))


class ActiveTime:
    """The active seconds per project, launch and role since `start`, the start of this process.

    A stretch of time counts once per project: it goes to the role that was counted first, and among the
    events of one `add` to a subagent before the orchestrator. So an event that is read again adds nothing.
    A stretch is taken at once, but its seconds wait (at most WAIT) for the name of the subagent and for a read
    of GitHub that began after the call: the launch receipt is written before the first call of the launch.
    The launch is the marker (see `pick_marker`) at the end of the call: a call of a subagent never lasts longer
    than its launch, and a call of the orchestrator can be the one that starts the launch.
    An event that ended before `start` only covers its time: an earlier process may have counted it."""

    def __init__(self, start):
        self.start = start
        self.floor = start - SEED  # nothing before it is read or counted
        self.covered = {}  # project: periods
        self.roles = {}  # (project, agent_id): role
        self.counted = {}  # (project, stage, issue, role, launch): nanoseconds
        self.agents = set()  # (project, stage, issue, role, launch, agent_id), see `render_agents`
        self.waiting = []  # (end of the call, project, agent_id, nanoseconds)
        self.github = (0, {})  # the begin of the last read of GitHub that worked, and {project: stages}

    def add(self, events, now):
        """Count `events`, a list of (time, fields)."""
        for _, f in events:
            if f.get("agent_id") and f.get("agent_name"):
                self.roles[(f.get("agk_project"), f["agent_id"])] = agent_role(f["agent_name"])
        work = []
        for t, f in events:
            if f.get("query_source") in NO_WORK:
                continue
            try:
                duration = float(f.get("duration_ms"))
            except (TypeError, ValueError):
                continue
            if not math.isfinite(duration) or duration <= 0:
                continue
            begin = max(t - round(duration * 1e6), self.floor)
            work.append((t > self.start, not f.get("agent_id"), begin, t, f.get("agk_project", ""), f.get("agent_id")))
        github_read, stages = self.github
        # first the time before the start, then the subagents, then the orchestrator
        stretches, self.waiting = self.waiting, []
        for new, _, begin, end, project, agent in sorted(work, key=lambda w: w[:4]):
            ns = cover(self.covered.setdefault(project, []), begin, end)
            if new and ns:
                stretches.append((end, project, agent, ns))
        for end, project, agent, ns in stretches:
            role = self.roles.get((project, agent)) if agent else "orchestrator"
            if (role is None or github_read <= end) and now - end < WAIT:
                self.waiting.append((end, project, agent, ns))
                continue
            marker = pick_marker(stages.get(project), github_time(end)) or {"stage": "", "issue": "", "launch": ""}
            key = (project, marker["stage"], marker["issue"], role or "other", marker["launch"])
            self.counted[key] = self.counted.get(key, 0) + ns
            if agent and role == marker.get("role"):
                self.agents.add((*key, agent))

    def seconds(self):
        return {key: ns / SECOND for key, ns in self.counted.items()}


def default_loki_url():
    return f"http://127.0.0.1:{os.environ.get('AGK_LOKI_PORT') or DEFAULT_LOKI_PORT}"


# No proxy: Loki is on this machine.
fetch = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def loki_get(url):
    """The JSON answer of a GET."""
    try:
        with fetch(url, timeout=LOKI_TIMEOUT) as resp:
            return json.loads(resp.read())
    except (OSError, ValueError) as e:
        raise ReadError(str(e)) from None


def read_events(loki_url, begin, end):
    """The events from `begin` up to `end` as a list of (time, fields). An event can be in it twice."""
    events = []
    while True:
        query = urllib.parse.urlencode({"query": EVENTS, "start": begin, "end": end, "limit": PAGE,
                                        "direction": "forward"})
        answer = loki_get(f"{loki_url}/loki/api/v1/query_range?{query}")
        try:
            page = [(int(value[0]), stream["stream"]) for stream in answer["data"]["result"]
                    for value in stream["values"]]
        except (TypeError, KeyError, IndexError, ValueError):
            raise ReadError("the answer is not a list of streams") from None
        events += page
        if len(page) < PAGE:
            return events
        # The next page starts at the last time of this one, as more events may have that same time.
        last = max(t for t, _ in page)
        begin = last if last > begin else last + 1


def render_active(active):
    """The Prometheus text of the active seconds. `run` is the start of this process: after a restart the
    counter is a new series, so its first value is new time and never less than an old one."""
    name = "agk_claude_active_seconds_total"
    lines = [f"# HELP {name} Active seconds of Claude Code: the union of its model requests and tool calls.",
             f"# TYPE {name} counter"]
    lines += [_series(name, {**dict(zip(("agk_project", "stage", "issue", "role", "launch"), key)),
                             "run": active.start // SECOND}, repr(round(seconds, 3)))
              for key, seconds in sorted(active.seconds().items())]
    return "\n".join(lines) + "\n"


def render_agents(active):
    """The Prometheus text of the subagents of each launch: those with the role of the launch. The boards use it
    to find the tool calls of a launch in Loki, as a `tool_result` event has an `agent_id` but no role."""
    name = "agk_launch_agent"
    lines = [f"# HELP {name} The subagents that work for a launch, 1 each.", f"# TYPE {name} gauge"]
    lines += [_series(name, dict(zip(("agk_project", "stage", "issue", "role", "launch", "agent_id"), agent)), 1)
              for agent in sorted(active.agents)]
    return "\n".join(lines) + "\n"


# --- the full read and the text format --------------------------------------------------------

def read_projects_file(directory):
    path = Path(directory) / "monitor-projects.json"
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        raise ReadError(f"cannot read {path}: {e}")
    if not isinstance(entries, list):
        raise ReadError(f"{path}: not a list")
    return [e for e in entries
            if isinstance(e, dict) and isinstance(e.get("project"), str) and isinstance(e.get("repo"), str)]


def read_facts(directory):
    """One full read: {"issues", "markers", "limits", "stages"}. Raises ReadError when a GitHub read fails."""
    issues, markers, stages = [], [], {}
    for entry in read_projects_file(directory):
        facts = read_project(entry)
        issues += facts["issues"]
        stages[entry["project"]] = facts["stages"]
        if facts["marker"]:
            markers.append(facts["marker"])
    return {"issues": issues, "markers": markers, "limits": read_usage_limits(directory), "stages": stages}


def escape(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _series(name, labels, value):
    inner = ",".join(f'{k}="{escape(v)}"' for k, v in labels.items())
    return f"{name}{{{inner}}} {value}" if inner else f"{name} {value}"


def render(facts, success_time):
    """The Prometheus text format of one full read."""
    lines = []

    def block(name, help_text, rows):
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} gauge")
        lines.extend(rows)

    block("agk_issue_info", "Sub-issues of the open stage issues, 1 each.",
          [_series("agk_issue_info", {k: i[k] for k in ("agk_project", "stage", "issue", "title", "order")}, 1)
           for i in facts["issues"]])
    block("agk_marker", "The issue and role in work now, 1 for each project.",
          [_series("agk_marker", {k: m[k] for k in ("agk_project", "stage", "issue", "role", "launch")}, 1)
           for m in facts["markers"]])
    block("agk_launch_open", "The launch of the marker is in work: no owner comment after its receipt.",
          [_series("agk_launch_open", {k: m[k] for k in ("agk_project", "stage", "issue", "role", "launch")}, 1)
           for m in facts["markers"] if m["launch"] and getattr(m, "launch_open", False)])
    block("agk_usage_limit_percent", "Used share of a plan usage limit window, in percent.",
          [_series("agk_usage_limit_percent", {"provider": p, "window": w}, repr(v))
           for (p, w), v in sorted(facts["limits"].items())])
    block("agk_facts_last_success_seconds", "Unix time of the last full read.",
          [_series("agk_facts_last_success_seconds", {}, repr(float(success_time)))])
    return "\n".join(lines) + "\n"


# --- the server -------------------------------------------------------------------------------

class Facts:
    """The newest metrics text: the facts, refreshed by `refresh`, and the active seconds, refreshed by
    `refresh_active`. A failing read keeps the previous text of its part."""

    def __init__(self, directory=None, loki_url=None, start=None):
        self.directory = directory
        self.text = ""
        self.lock = threading.Lock()
        self.loki_url = loki_url or default_loki_url()
        self.active = ActiveTime(time.time_ns() if start is None else start)
        self.active_text = ""
        self.active_read = None  # the time of the last read of Loki that worked
        self.active_error = False

    def refresh(self):
        begin = time.time_ns()
        try:
            facts = read_facts(self.directory or state_dir())
            text = render(facts, time.time())
            self.active.github = (begin, facts["stages"])
        except Exception as e:  # any error: keep the previous facts, log it, go on
            log(f"read failed, previous facts kept: {e}")
            return False
        with self.lock:
            self.text = text
        return True

    def refresh_active(self, now=None):
        now = time.time_ns() if now is None else now
        begin = self.active.floor
        if self.active_read is not None:
            begin = max(begin, self.active_read - READ_OVERLAP)
        try:
            self.active.add(read_events(self.loki_url, begin, now), now)
            text = render_active(self.active) + render_agents(self.active)
        except Exception as e:  # any error: keep the previous seconds, log it once, go on
            if not self.active_error:
                log(f"active time: read of Loki failed, previous seconds kept: {e}")
            self.active_error = True
            return False
        if self.active_error:
            log("active time: Loki answers again")
        self.active_error = False
        self.active_read = now
        with self.lock:
            self.active_text = text
        return True

    def body(self):
        with self.lock:
            return self.text + self.active_text


def make_server(facts, port, host=HOST):
    host = check_host(host)
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.split("?")[0] != "/metrics":
                self.send_error(404)
                return
            body = facts.body().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            pass

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def refresh_loop(refresh, interval, stop):
    while not stop.is_set():
        refresh()
        stop.wait(interval)


def serve(port, interval, directory=None, host=HOST, loki_url=None):
    facts = Facts(directory, loki_url)
    server = make_server(facts, port, host)
    stop = threading.Event()
    for refresh, wait in ((facts.refresh, interval), (facts.refresh_active, ACTIVE_INTERVAL)):
        threading.Thread(target=refresh_loop, args=(refresh, wait, stop), daemon=True).start()
    log(f"serving http://{host}:{server.server_address[1]}/metrics every {interval:g} s")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=HOST, help="listen address (default 127.0.0.1); never 0.0.0.0 or a public address")
    ap.add_argument("--port", type=int, default=int(os.environ.get("AGK_FACTS_PORT") or DEFAULT_PORT))
    ap.add_argument("--interval", type=float, default=DEFAULT_INTERVAL)
    ap.add_argument("--loki", default=default_loki_url(), help="address of Loki, only read (default http://127.0.0.1:<AGK_LOKI_PORT>)")
    args = ap.parse_args(argv)
    try:
        host = check_host(args.host)
    except HostRefused as e:
        log(f"refused: {e}")
        return 2
    return serve(args.port, args.interval, host=host, loki_url=args.loki.rstrip("/"))


if __name__ == "__main__":
    sys.exit(main())
