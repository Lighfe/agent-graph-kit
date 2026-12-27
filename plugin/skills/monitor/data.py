"""Loaders and joins for the monitor notebook `explore.py` (issue #265). Standard library only.

The notebook turns these lists of dicts into tables. Nothing here judges: the functions sum, group,
sort and join; they add no verdict, recommendation or cause group.
Spec: docs/specs/2026-11-04-kit-monitoring.md, Part 4
"""

import importlib.util
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOKEN_KINDS = ("input_tokens", "output_tokens", "cache_creation_tokens", "cache_read_tokens")
WEIGHT_KIND = {"input_tokens": "input", "output_tokens": "output",
               "cache_creation_tokens": "cache_creation", "cache_read_tokens": "cache_read"}
WEIGHT_LABEL = "estimate from price ratios, not measured plan use"
GROUP_FIELDS = ("project", "stage", "issue", "role", "model", "retry")
SKILL_WEIGHTS = HERE / "run-weights.json"


def _load(name, src):
    spec = importlib.util.spec_from_file_location(name, src)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The run-record script of the sibling skill: its record path, line reading and time parsing.
rr = _load("agk_run_record", HERE.parent / "run-record" / "run_record.py")


# --- files ------------------------------------------------------------------------------------

def steps_path():
    """`$STEPS_FILE`, else `$XDG_STATE_HOME/agent-graph-kit/steps.jsonl`, else the same under
    `~/.local/state` (the rule of `steps.py`)."""
    env = os.environ.get("STEPS_FILE")
    if env:
        return Path(env)
    state = os.environ.get("XDG_STATE_HOME")
    base = Path(state) if state else Path.home() / ".local" / "state"
    return base / "agent-graph-kit" / "steps.jsonl"


def last_per_id(rows):
    """The last row per `id`, in the order of first appearance; rows without `id` are all kept."""
    by_id, order = {}, []
    for row in rows:
        key = row.get("id")
        if key is None:
            order.append(("row", len(order), row))
            continue
        if key not in by_id:
            order.append(("id", key, None))
        by_id[key] = row
    return [by_id[k] if kind == "id" else row for kind, k, row in order]


def read_jsonl(path):
    """The JSON object lines of a file (a line that is not JSON is skipped), last line per `id`;
    [] when the file is missing."""
    return last_per_id(rr.read_records(path) or [])


def load_record(path=None):
    """The run record lines, without the issue line of a stage issue (role `issue`, `issue` equal to
    `stage`), which older records still hold. Lines of other roles on the stage issue stay."""
    return [r for r in read_jsonl(path or rr.record_path())
            if not (r.get("role") == "issue" and r.get("issue") == r.get("stage"))]


def load_steps(path=None):
    return read_jsonl(path or steps_path())


def weights_path(project_root=None):
    """`$RUN_WEIGHTS_FILE`, else `docs/run-weights.json` of the project when it exists, else the skill copy."""
    env = os.environ.get("RUN_WEIGHTS_FILE")
    if env:
        return Path(env)
    own = Path(project_root or Path.cwd()) / "docs" / "run-weights.json"
    return own if own.is_file() else SKILL_WEIGHTS


def load_weights(path=None, project_root=None):
    """The weights as a dict; {} when the file cannot be read."""
    try:
        data = json.loads(Path(path or weights_path(project_root)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


# --- helpers ----------------------------------------------------------------------------------

def parse_time(text):
    try:
        return rr.parse_time(text) if text else None
    except (ValueError, TypeError):
        return None


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def tidy(value):
    return int(value) if isinstance(value, float) and value == int(value) else value


def seconds(line):
    """`end` minus `start` in seconds, or None when one of them is missing."""
    start, end = parse_time(line.get("start")), parse_time(line.get("end"))
    return tidy((end - start).total_seconds()) if start and end else None


def token_counts(row, codex):
    """The four token kinds of one row. For a Codex row `input_tokens` is only the non-cached part,
    max(input - cached, 0), since Codex input_tokens includes the cached input (cache_read_tokens)."""
    counts = {k: number(row.get(k)) for k in TOKEN_KINDS}
    if codex:
        counts["input_tokens"] = max(counts["input_tokens"] - counts["cache_read_tokens"], 0)
    return counts


def weighted(line, weights):
    """The weighted tokens of one line, or None when its provider has no factors (also provider null).
    A Codex line weighs max(input - cached, 0) as input, since its input_tokens includes the cached input."""
    table = weights.get(line.get("provider")) if isinstance(weights, dict) and line.get("provider") else None
    if not isinstance(table, dict):
        return None
    counts = token_counts(line, line.get("provider") == "codex")
    return sum(counts[k] * number(table.get(WEIGHT_KIND[k])) for k in TOKEN_KINDS)


def select(rows, where):
    """The rows whose fields equal each value of `where`; a value None means no filter on that field."""
    return [r for r in rows if all(v is None or r.get(k) == v for k, v in where.items())]


def values(rows, field):
    """The distinct values of a field, sorted (None last)."""
    found = {r.get(field) for r in rows}
    return sorted((v for v in found if v is not None), key=lambda v: (str(type(v)), v)) + \
        ([None] if None in found else [])


# --- totals -----------------------------------------------------------------------------------

def totals(record, by, weights=None):
    """One row per group of `by` fields and `estimate` (estimate lines apart from measured lines):
    `lines`, the four token kinds, `seconds` (sum of `end` minus `start`) and `weighted`, a dict
    {provider: weighted tokens}. Providers are never added together; provider null adds nothing."""
    groups = {}
    for line in record:
        key = tuple(line.get(f) for f in by) + (bool(line.get("estimate")),)
        g = groups.get(key)
        if g is None:
            g = groups[key] = {**dict(zip(by, key)), "estimate": key[-1], "lines": 0,
                               **{k: 0 for k in TOKEN_KINDS}, "seconds": 0, "weighted": {}}
        g["lines"] += 1
        for k in TOKEN_KINDS:
            g[k] += number(line.get(k))
        g["seconds"] = tidy(g["seconds"] + (seconds(line) or 0))
        w = weighted(line, weights or {})
        if w is not None:
            g["weighted"][line["provider"]] = g["weighted"].get(line["provider"], 0) + w
    return sorted(groups.values(), key=lambda g: tuple(str(g[f]) for f in by) + (g["estimate"],))


# --- drill-down -------------------------------------------------------------------------------

CODEX_ROLE = "qa-" + "codex"


def codex_launch_starts(steps):
    """{(project, issue): [(attempt start, launch)]} of the Codex QA step rows. The attempt start
    is the earliest step `time` of the launch (every Codex row carries the attempt start)."""
    firsts = {}
    for row in steps or []:
        launch, when = row.get("launch"), parse_time(row.get("time"))
        if row.get("role") != CODEX_ROLE or launch is None or when is None:
            continue
        key = (row.get("project"), row.get("issue"), launch)
        if key not in firsts or when < firsts[key]:
            firsts[key] = when
    out = {}
    for (project, issue, launch), when in firsts.items():
        out.setdefault((project, issue), []).append((when, launch))
    return out


def launch_of(line, steps=None, codex_starts=None):
    """The `launch` value of the step rows of a record line, or None when it cannot be built.

    Claude line: the middle part of `<project>:<transcript name>:<model>`.
    Codex line: its `start` is the time Codex reported the usage, later than the attempt start that
    names the stream file. So the launch is the Codex QA launch of the same project and issue in
    `steps` with the newest attempt start at or before the line's `start` (this also finds a name
    with a `-2` suffix). With no such launch: `<project with / as __>-<issue>-<start %Y%m%dT%H%M%S>`.
    `codex_starts`: the result of `codex_launch_starts(steps)`, to reuse it for many lines."""
    ident, project = line.get("id"), line.get("project")
    if not isinstance(ident, str) or not isinstance(project, str) or not ident.startswith(project + ":"):
        return None
    rest = ident[len(project) + 1:]
    if line.get("provider") == "codex":
        start = parse_time(line.get("start"))
        if start is None or line.get("issue") is None:
            return None
        if codex_starts is None:
            codex_starts = codex_launch_starts(steps)
        before = [c for c in codex_starts.get((project, line["issue"]), []) if c[0] <= start]
        if before:
            return max(before)[1]
        return f"{project.replace('/', '__')}-{line['issue']}-{start.strftime('%Y%m%dT%H%M%S')}"
    model = line.get("model")
    if isinstance(model, str) and rest.endswith(":" + model):
        return rest[:-len(model) - 1]
    return None


def launches(record, where, group=None, steps=None):
    """The record lines of one total, each with `launch` and `seconds` added, sorted by start.
    `where`: the filters (None = any); `group`: the fields of the total row, matched exactly (None =
    the field is null), with `estimate` as a bool; `steps`: the step rows, for the Codex join."""
    group = group or {}
    picked = [r for r in select(record, where)
              if all((bool(r.get(k)) if k == "estimate" else r.get(k)) == v for k, v in group.items())]
    starts = codex_launch_starts(steps)
    rows = [{**r, "launch": launch_of(r, codex_starts=starts), "seconds": seconds(r)} for r in picked]
    return sorted(rows, key=lambda r: str(r.get("start") or ""))


def launch_steps(steps, launch):
    """The step rows of one launch in `seq` order; [] when it has none."""
    rows = [r for r in steps if r.get("launch") == launch]
    return sorted(rows, key=lambda r: number(r.get("seq")))


def kit_doc_reads(steps, by):
    """The count of steps with a kit document (`kit_doc` not null) per `by` fields and document."""
    groups = {}
    for row in steps:
        if not row.get("kit_doc"):
            continue
        key = tuple(row.get(f) for f in by) + (row["kit_doc"],)
        g = groups.setdefault(key, {**dict(zip(by, key)), "kit_doc": row["kit_doc"], "reads": 0})
        g["reads"] += 1
    return sorted(groups.values(), key=lambda g: tuple(str(g[f]) for f in by) + (g["kit_doc"],))


# --- retry cases and owner tags (issue #266) --------------------------------------------------

NO_TAG = "no tag"
ROLE_RE = re.compile(r"## ([^:\s][^:]*):")
CASE_FIELDS = ("id", "project", "stage", "issue", "round", "marker", "role", "tag", "note", "criteria",
               "failed_lines", "next_markers", "commit", "files_changed", "lines_added", "lines_removed",
               "body_edited", "tokens", "seconds", "comment_url")


def state_dir():
    """`$XDG_STATE_HOME/agent-graph-kit`, else `~/.local/state/agent-graph-kit` (the rule of `cases.py`)."""
    state = os.environ.get("XDG_STATE_HOME")
    base = Path(state) if state else Path.home() / ".local" / "state"
    return base / "agent-graph-kit"


def cases_path():
    return state_dir() / "retry-cases.jsonl"


def tags_path():
    return state_dir() / "retry-tags.jsonl"


def load_cases(path=None):
    """The case rows of `cases.py`, last line per `id`; [] when the file is missing."""
    return read_jsonl(path or cases_path())


def load_tags(path=None):
    """{case_id: {"tag", "note", "time"}} of the tag file; the last line per `case_id` wins.
    {} when the file is missing; a line that is not JSON is skipped."""
    out = {}
    for row in rr.read_records(path or tags_path()) or []:
        if isinstance(row, dict) and isinstance(row.get("case_id"), str):
            out[row["case_id"]] = {"tag": row.get("tag") or "", "note": row.get("note") or "",
                                   "time": row.get("time")}
    return out


def save_tag(case_id, tag, note, path=None):
    """Append one line `{case_id, tag, note, time}` (time in UTC) to the tag file. Creates the folder
    and the file when missing; the file mode is 0600 afterwards, also when it existed with 0644.
    An empty tag and note is a line like any other: it clears the tag."""
    path = Path(path or tags_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"case_id": case_id, "tag": tag or "", "note": note or "",
                       "time": rr.iso(now_utc())}, ensure_ascii=False)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, (line + "\n").encode("utf-8"))
    finally:
        os.close(fd)


def case_role(case):
    """The word between `## ` and the first `:` of the case `marker` (`## QA: FAIL` gives `QA`);
    None when the marker has another form."""
    marker = case.get("marker") if isinstance(case, dict) else None
    m = ROLE_RE.match(marker) if isinstance(marker, str) else None
    return m.group(1).strip() if m else None


def tokens_text(tokens):
    """A token dict per provider as one text (`claude: 1000, codex: 200`); None stays None."""
    if not isinstance(tokens, dict) or not tokens:
        return None
    return ", ".join(f"{k}: {v}" for k, v in tokens.items())


def case_table(cases, tags):
    """One row per case with `role`, the current `tag` and `note` (empty when none) and `tokens` as
    text. A tag whose case is not in `cases` is not shown."""
    rows = []
    for case in cases:
        t = tags.get(case.get("id")) or {}
        row = {**case, "role": case_role(case), "tag": t.get("tag") or "", "note": t.get("note") or "",
               "tokens": tokens_text(case.get("tokens"))}
        rows.append({k: row.get(k) for k in CASE_FIELDS})
    return rows


def tag_values(rows):
    """The tags in use, sorted, then `NO_TAG` when a row has no tag."""
    found = {r.get("tag") or "" for r in rows}
    return sorted(t for t in found if t) + ([NO_TAG] if "" in found else [])


def select_cases(rows, where):
    """The case rows matching each value of `where` (None = no filter); the tag `NO_TAG` matches
    rows with an empty tag."""
    def ok(row, k, v):
        if v is None:
            return True
        if k == "tag" and v == NO_TAG:
            return not row.get("tag")
        return row.get(k) == v
    return [r for r in rows if all(ok(r, k, v) for k, v in where.items())]


# --- running stage ----------------------------------------------------------------------------

def running(steps, now, active_minutes=5, stage=None, project=None):
    """One row per launch of the steps (of `stage` and `project` when given): role, issue, start
    (first step time), run time (newest step time minus start), tokens so far (the four token kinds;
    the cached input of a Codex row counts once), the last step (highest `seq`) and `active` (newest
    step time at most `active_minutes` before `now`)."""
    by_launch = {}
    for row in select(steps, {"stage": stage, "project": project}):
        if row.get("launch") is not None:
            by_launch.setdefault(row["launch"], []).append(row)
    out = []
    for launch, rows in by_launch.items():
        times = [t for t in (parse_time(r.get("time")) for r in rows) if t is not None]
        first, newest = (min(times), max(times)) if times else (None, None)
        last = max(rows, key=lambda r: number(r.get("seq")))
        out.append({
            "launch": launch, "role": last.get("role"), "issue": last.get("issue"),
            "stage": last.get("stage"), "project": last.get("project"),
            "start": rr.iso(first), "newest_step": rr.iso(newest),
            "run_time_s": tidy((newest - first).total_seconds()) if times else None,
            "tokens": sum(sum(token_counts(r, r.get("role") == CODEX_ROLE).values()) for r in rows),
            "steps": len(rows), "last_seq": last.get("seq"), "last_tool": last.get("tool"),
            "last_target": last.get("target"),
            "active": newest is not None and (now - newest).total_seconds() <= active_minutes * 60,
        })
    return sorted(out, key=lambda r: str(r["start"] or ""))


def now_utc():
    return datetime.now(timezone.utc)


# --- refresh ----------------------------------------------------------------------------------

def collect_command(project):
    """The command that writes the current step rows of a project (`steps.py collect`)."""
    return [sys.executable, str(HERE / "steps.py"), "collect", "--project", project]


def run_command(cmd, cwd=None):
    """Run a collect command in `cwd` (default: the current dir, the project root).
    Return (exit code, output text)."""
    import subprocess
    try:
        res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)
    return res.returncode, (res.stdout + res.stderr).strip()


def collect_steps(project, cwd=None):
    """Run `steps.py collect --project <project>` in `cwd`. Return (exit code, output text)."""
    return run_command(collect_command(project), cwd)


def cases_collect_command(project, stage):
    """The command that writes the retry cases of one stage (`cases.py collect`). The project name
    is the `owner/name` form, so it is also the repo slug."""
    return [sys.executable, str(HERE / "cases.py"), "collect", "--project", project,
            "--repo-slug", project, "--stage", str(stage)]


def collect_cases(project, stage, cwd=None):
    """Run `cases.py collect` for one stage in `cwd`. Return (exit code, output text)."""
    return run_command(cases_collect_command(project, stage), cwd)
