"""Tests for the step extractor `plugin/skills/monitor/steps.py` and its call in `run_record.py write`
(issue #263). All transcripts are synthetic."""

import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "plugin" / "skills" / "monitor" / "steps.py"
RR_SRC = ROOT / "plugin" / "skills" / "run-record" / "run_record.py"
FAKES = ROOT / "tests" / "fakes"
FIXTURES = FAKES / "monitor"
REAL_HOME = Path.home()  # read before the fixture below sets HOME


def load(name, src):
    spec = importlib.util.spec_from_file_location(name, src)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


st = load("steps_under_test", SRC)
rr = load("run_record_for_steps", RR_SRC)


@pytest.fixture(autouse=True)
def _own_home(tmp_path_factory, monkeypatch):
    """No test reads the real project list, the real run record or the real `~/.claude` (issue #307)."""
    base = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(base))
    monkeypatch.setenv("XDG_STATE_HOME", str(base / "state"))


# --- synthetic transcript lines ---------------------------------------------------------------

def user(text, t="2026-11-04T10:00:00.000Z"):
    return {"type": "user", "timestamp": t, "message": {"role": "user", "content": text}}


def results(*items, t="2026-11-04T10:00:30.000Z"):
    """A user line with tool results: items are (tool_use_id, content, is_error or None)."""
    blocks = []
    for tid, content, err in items:
        b = {"type": "tool_result", "tool_use_id": tid, "content": content}
        if err is not None:
            b["is_error"] = err
        blocks.append(b)
    return {"type": "user", "timestamp": t, "message": {"role": "user", "content": blocks}}


def usage(i=1, o=2, cc=3, cr=4):
    return {"input_tokens": i, "output_tokens": o, "cache_creation_input_tokens": cc, "cache_read_input_tokens": cr}


def asst(mid, blocks, t="2026-11-04T10:00:10.000Z", model="claude-x", u=None):
    return {"type": "assistant", "timestamp": t,
            "message": {"id": mid, "model": model, "role": "assistant", "content": blocks, "usage": u or usage()}}


def tool(tid, name, **inp):
    return {"type": "tool_use", "id": tid, "name": name, "input": inp}


def thinking(text="pondering"):
    return {"type": "thinking", "thinking": text, "signature": "sig"}


def text(t):
    return {"type": "text", "text": t}


def write(path, rows, tail=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows) + tail)
    return path


def steps_file():
    return Path(os.environ["STEPS_FILE"])


def read_rows():
    p = steps_file()
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def collect(folder, *extra, project="o/r"):
    return st.main(["collect", "--project", project, "--transcripts", str(folder), *extra])


@pytest.fixture
def fake_gh(tmp_path, monkeypatch):
    """Put the fake `gh` first on PATH; return the call log path and the FAKE_GH_API file."""
    bin_dir = tmp_path / "bin"  # only the fake `gh`: collect calls the real `git`
    bin_dir.mkdir()
    (bin_dir / "gh").symlink_to(FAKES / "gh")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    calls = tmp_path / "gh-calls.jsonl"
    api = tmp_path / "gh-api.json"
    monkeypatch.setenv("FAKE_GH_CALLS", str(calls))
    monkeypatch.setenv("FAKE_GH_API", str(api))
    monkeypatch.setenv("RUN_RECORD_FILE", str(tmp_path / "state" / "run-record.jsonl"))
    return calls, api


def gh_calls(calls):
    return [json.loads(x) for x in calls.read_text().splitlines()] if calls.exists() else []


# --- one row per message ----------------------------------------------------------------------

def test_split_message_is_one_row_with_both_tools_and_usage_once(tmp_path):
    write(tmp_path / "tr" / "launch-a.jsonl", [
        user("ROLE=engineer ISSUE=7"),
        asst("m1", [thinking()], t="2026-11-04T10:00:10.000Z", u=usage(10, 20, 30, 40)),
        asst("m1", [tool("t1", "Read", file_path="/repo/src/a.py")], t="2026-11-04T10:00:10.500Z", u=usage(10, 20, 30, 40)),
        asst("m1", [tool("t2", "Bash", command="ls -la")], t="2026-11-04T10:00:11.000Z", u=usage(10, 20, 30, 40)),
        results(("t1", "abcde", None), ("t2", [text("12"), text("345")], None)),
        asst("m2", [text("done")], t="2026-11-04T10:01:10.000Z", u=usage(1, 1, 1, 1)),
    ])
    assert collect(tmp_path / "tr", "--stage", "3") == 0
    rows = read_rows()
    assert len(rows) == 2
    row = rows[0]
    assert list(row) == list(st.FIELDS)
    assert row["v"] == 1 and row["id"] == "o/r:launch-a:m1" and row["launch"] == "launch-a"
    assert (row["project"], row["stage"], row["issue"], row["role"]) == ("o/r", 3, 7, "engineer")
    assert row["tool"] == ["Read", "Bash"] and row["target"] == ["/repo/src/a.py", "ls -la"]
    assert (row["input_tokens"], row["output_tokens"], row["cache_creation_tokens"], row["cache_read_tokens"]) == (10, 20, 30, 40)
    assert row["context_tokens"] == 80
    assert row["result_chars"] == 10 and row["is_error"] is False
    assert row["seq"] == 1 and row["time"] == "2026-11-04T10:00:10.000Z" and row["duration_s"] == 60.0
    assert row["model"] == "claude-x"
    last = rows[1]
    assert last["seq"] == 2 and last["duration_s"] is None
    assert (last["tool"], last["target"], last["result_chars"], last["is_error"]) == ([], [], 0, False)


def test_launch_is_the_run_record_launch_part(tmp_path, monkeypatch):
    """`launch` equals the second part of the run-record `id` of the same transcript."""
    write(tmp_path / "tr" / "s1" / "subagents" / "agent-abc.jsonl", [
        user("ROLE=pm ISSUE=5"), asst("m1", [text("x")])])
    monkeypatch.setenv("RUN_RECORD_FILE", str(tmp_path / "rec.jsonl"))
    issues = tmp_path / "issues.json"
    issues.write_text(json.dumps([{"number": 5, "comments": []}]))
    lines = rr.build_lines("o/r", 9, rr.load_issues(issues), tmp_path / "tr")
    (row,) = st.launch_rows(tmp_path / "tr" / "s1" / "subagents" / "agent-abc.jsonl", "o/r", lambda _i: 9)
    assert row["launch"] == lines[0]["id"].split(":")[1] == "agent-abc"


def test_targets_and_kit_docs(tmp_path):
    long = "echo " + "x" * 400
    write(tmp_path / "tr" / "l.jsonl", [
        user("ROLE=qa ISSUE=7"),
        asst("m1", [tool("a", "Read", file_path="/home/u/repo/AGENTS.md"),
                    tool("b", "Edit", file_path="src/b.py", old_string="x", new_string="y"),
                    tool("c", "Write", file_path="src/c.py", content="z"),
                    tool("d", "NotebookEdit", notebook_path="n.ipynb", new_source="q"),
                    tool("e", "Bash", command=long),
                    tool("f", "Agent", subagent_type="qa-engineer", prompt="secret"),
                    tool("g", "Grep", pattern="foo")]),
        asst("m2", [tool("h", "Read", file_path="docs/process.md")], t="2026-11-04T10:00:20Z"),
        asst("m3", [tool("i", "Read", file_path="/r/docs/team/pm.md")], t="2026-11-04T10:00:30Z"),
        asst("m4", [tool("j", "Read", file_path="/r/docs/task-template.md")], t="2026-11-04T10:00:40Z"),
        asst("m5", [tool("k", "Read", file_path="/r/docs/specs/x.md")], t="2026-11-04T10:00:50Z"),
        asst("m6", [tool("l", "Edit", file_path="/r/AGENTS.md")], t="2026-11-04T10:01:00Z"),
    ])
    collect(tmp_path / "tr", "--stage", "1")
    rows = read_rows()
    assert rows[0]["tool"] == ["Read", "Edit", "Write", "NotebookEdit", "Bash", "Agent", "Grep"]
    assert rows[0]["target"] == ["/home/u/repo/AGENTS.md", "src/b.py", "src/c.py", "n.ipynb", long[:300], "qa-engineer", None]
    assert len(rows[0]["target"][4]) == 300
    assert [r["kit_doc"] for r in rows] == ["/home/u/repo/AGENTS.md", "docs/process.md", "/r/docs/team/pm.md",
                                           "/r/docs/task-template.md", None, None]


def test_result_chars_and_is_error(tmp_path):
    write(tmp_path / "tr" / "l.jsonl", [
        user("ROLE=qa ISSUE=7"),
        asst("m1", [tool("a", "Bash", command="false"), tool("b", "Read", file_path="x")]),
        results(("a", "boom!", True), ("b", [text("abc"), {"type": "image", "source": {}}], False)),
        asst("m2", [tool("c", "Bash", command="true")], t="2026-11-04T10:00:40Z"),
        results(("c", "ok", None)),
    ])
    collect(tmp_path / "tr", "--stage", "1")
    rows = read_rows()
    assert (rows[0]["result_chars"], rows[0]["is_error"]) == (8, True)
    assert (rows[1]["result_chars"], rows[1]["is_error"]) == (2, False)


# --- role and issue ---------------------------------------------------------------------------

GOAL = "<command-name>/goal</command-name>\n            <command-message>goal</command-message>"
STAGE = "<command-message>stage-start</command-message>\n<command-name>/stage-start</command-name>"
AGK_STAGE = "<command-message>agk:stage-start</command-message>\n<command-name>/agk:stage-start</command-name>"
OTHER = "<command-message>doctor</command-message>\n<command-name>/doctor</command-name>"


@pytest.mark.parametrize("prompts, role", [
    ([GOAL], "orchestrator"),
    ([STAGE], "planner"),
    ([AGK_STAGE], "planner"),
    ([OTHER, STAGE, GOAL], "planner"),
    ([OTHER, GOAL, STAGE], "orchestrator"),
    (["hello", OTHER], "main"),
    (["hello"], "main"),
    (["Please explain <command-name>/goal</command-name> without running it."], "main"),
    (["Run <command-name>/stage-start</command-name> later\nok"], "main"),
    ([[text("intro"), text("<command-name>/goal</command-name>\n<command-message>goal</command-message>")]],
     "orchestrator"),
])
def test_role_without_role_prompt(tmp_path, prompts, role):
    write(tmp_path / "tr" / "main-1.jsonl", [*(user(p) for p in prompts), asst("m1", [text("hi")])])
    collect(tmp_path / "tr", "--stage", "2")
    (row,) = read_rows()
    assert (row["role"], row["issue"]) == (role, None)


def test_role_prompt_only_counts_in_first_user_line(tmp_path):
    write(tmp_path / "tr" / "x.jsonl", [user("hello"), user("ROLE=qa ISSUE=5"), asst("m1", [text("hi")])])
    collect(tmp_path / "tr", "--stage", "2")
    (row,) = read_rows()
    assert (row["role"], row["issue"]) == ("main", None)


def test_role_prompt_in_text_parts(tmp_path):
    first = {"type": "user", "timestamp": "2026-11-04T10:00:00Z",
             "message": {"content": [text("ROLE=pm ISSUE=12\nWork on it")]}}
    write(tmp_path / "tr" / "x.jsonl", [first, asst("m1", [text("hi")])])
    collect(tmp_path / "tr", "--stage", "2")
    (row,) = read_rows()
    assert (row["role"], row["issue"]) == ("pm", 12)


# --- stage ------------------------------------------------------------------------------------

def two_launches(tmp_path, issue=7):
    write(tmp_path / "tr" / "a.jsonl", [user(f"ROLE=pm ISSUE={issue}"), asst("m1", [text("x")])])
    write(tmp_path / "tr" / "b.jsonl", [user(f"ROLE=engineer ISSUE={issue}"), asst("m2", [text("y")])])


def test_stage_argument_wins_and_no_gh_call(tmp_path, fake_gh):
    calls, _ = fake_gh
    two_launches(tmp_path)
    assert collect(tmp_path / "tr", "--stage", "4") == 0
    assert {r["stage"] for r in read_rows()} == {4}
    assert gh_calls(calls) == []


def test_stage_from_run_record_line(tmp_path, fake_gh):
    calls, _ = fake_gh
    rec = Path(os.environ["RUN_RECORD_FILE"])
    rec.parent.mkdir(parents=True)
    rec.write_text(json.dumps({"id": "o/r:issue:7", "project": "o/r", "stage": 11, "issue": 7}) + "\n"
                   + json.dumps({"id": "x/y:issue:7", "project": "x/y", "stage": 99, "issue": 7}) + "\n")
    two_launches(tmp_path)
    assert collect(tmp_path / "tr") == 0
    assert {r["stage"] for r in read_rows()} == {11}
    assert gh_calls(calls) == []


@pytest.mark.integration
def test_stage_from_gh_parent_one_call_per_issue(tmp_path, fake_gh):
    calls, api = fake_gh
    api.write_text(json.dumps({"parent": {"7": {"number": 21, "title": "Stage"}}}))
    two_launches(tmp_path)
    write(tmp_path / "tr" / "main.jsonl", [user(GOAL), asst("m3", [text("z")])])
    assert collect(tmp_path / "tr") == 0
    rows = read_rows()
    assert {r["stage"] for r in rows if r["issue"] == 7} == {21}
    assert [r["stage"] for r in rows if r["issue"] is None] == [None]
    assert gh_calls(calls) == [["api", "repos/o/r/issues/7/parent"]]


@pytest.mark.integration
def test_stage_null_when_gh_fails(tmp_path, fake_gh, monkeypatch):
    calls, _ = fake_gh
    monkeypatch.setenv("FAKE_GH_FAIL", "1")
    two_launches(tmp_path)
    assert collect(tmp_path / "tr") == 0
    rows = read_rows()
    assert len(rows) == 2 and {r["stage"] for r in rows} == {None}
    assert len(gh_calls(calls)) == 1


@pytest.mark.integration
def test_stage_null_when_issue_has_no_parent(tmp_path, fake_gh):
    two_launches(tmp_path)
    assert collect(tmp_path / "tr") == 0
    assert {r["stage"] for r in read_rows()} == {None}


# --- repeat, cut line, missing folder ---------------------------------------------------------

def test_second_collect_adds_no_row(tmp_path, capsys):
    two_launches(tmp_path)
    collect(tmp_path / "tr", "--stage", "1")
    first = steps_file().read_text()
    collect(tmp_path / "tr", "--stage", "1")
    assert steps_file().read_text() == first
    assert "Wrote 0 step rows" in capsys.readouterr().out


def test_same_message_id_in_two_launches_gives_two_rows(tmp_path):
    write(tmp_path / "tr" / "a.jsonl", [user("ROLE=pm ISSUE=7"), asst("m1", [text("x")])])
    write(tmp_path / "tr" / "b.jsonl", [user("ROLE=pm ISSUE=7"), asst("m1", [text("x")])])
    collect(tmp_path / "tr", "--stage", "1")
    assert sorted(r["id"] for r in read_rows()) == ["o/r:a:m1", "o/r:b:m1"]


def test_cut_last_line_gives_rows_of_full_lines(tmp_path):
    cut = json.dumps(asst("m9", [tool("t9", "Bash", command="ls")]))[:40]
    write(tmp_path / "tr" / "a.jsonl", [user("ROLE=pm ISSUE=7"), asst("m1", [text("x")]),
                                        asst("m2", [text("y")], t="2026-11-04T10:00:20Z")], tail=cut)
    assert collect(tmp_path / "tr", "--stage", "1") == 0
    assert [r["id"] for r in read_rows()] == ["o/r:a:m1", "o/r:a:m2"]


def test_last_line_cut_inside_utf8_character_keeps_full_lines(tmp_path):
    path = tmp_path / "tr" / "a.jsonl"
    write(path, [user("ROLE=pm ISSUE=7"), asst("m1", [text("x")])])
    with open(path, "ab") as f:
        f.write(json.dumps(asst("m2", [text("\u00e4\u00f6")]), ensure_ascii=False).encode()[:-5]
                + "\u00e4".encode()[:1])
    assert collect(tmp_path / "tr", "--stage", "1") == 0
    assert [r["id"] for r in read_rows()] == ["o/r:a:m1"]


def test_missing_folder_exits_0(tmp_path, capsys):
    assert collect(tmp_path / "nope", "--stage", "1") == 0
    assert "No transcript folder" in capsys.readouterr().out
    assert read_rows() == []


# --- no text is written -----------------------------------------------------------------------

def test_no_prompt_thinking_text_or_tool_output_is_written(tmp_path):
    write(tmp_path / "tr" / "a.jsonl", [
        user("ROLE=pm ISSUE=7 MARKER-PROMPT-1f3a"),
        asst("m1", [thinking("MARKER-THINK-9b2c"), text("MARKER-TEXT-77de"),
                    tool("t1", "Grep", pattern="MARKER-INPUT-5e5e")]),
        results(("t1", "MARKER-RESULT-c0de", None)),
        results(("t1", [text("MARKER-RESULT-LIST-aa11")], None)),
        user("MARKER-LATER-PROMPT-4242"),
        asst("m2", [text("ok")], t="2026-11-04T10:00:40Z"),
    ])
    collect(tmp_path / "tr", "--stage", "1")
    data = steps_file().read_text()
    assert len(read_rows()) == 2
    assert "MARKER" not in data


def test_fixture_transcript_has_no_text_in_output(tmp_path):
    """The synthetic fixture under tests/fakes/monitor/ (a split message with markers in each text)."""
    folder = tmp_path / "tr"
    folder.mkdir()
    (folder / "fixture-launch.jsonl").write_text((FIXTURES / "fixture-launch.jsonl").read_text())
    collect(folder, "--stage", "5")
    rows = read_rows()
    assert [r["tool"] for r in rows] == [["Read", "Bash"], []]
    assert rows[0]["input_tokens"] == 100 and rows[0]["result_chars"] == 11
    assert "SECRET" not in steps_file().read_text()


# --- file and paths ---------------------------------------------------------------------------

def test_file_mode_0600_new_and_existing(tmp_path):
    two_launches(tmp_path)
    collect(tmp_path / "tr", "--stage", "1")
    assert stat.S_IMODE(steps_file().stat().st_mode) == 0o600
    steps_file().chmod(0o644)
    write(tmp_path / "tr" / "c.jsonl", [user("ROLE=qa ISSUE=7"), asst("m3", [text("z")])])
    collect(tmp_path / "tr", "--stage", "1")
    assert stat.S_IMODE(steps_file().stat().st_mode) == 0o600
    assert len(read_rows()) == 3


def test_steps_path(tmp_path, monkeypatch):
    monkeypatch.setenv("STEPS_FILE", str(tmp_path / "x.jsonl"))
    assert st.steps_path() == tmp_path / "x.jsonl"
    monkeypatch.delenv("STEPS_FILE")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    assert st.steps_path() == tmp_path / "xdg" / "agent-graph-kit" / "steps.jsonl"
    monkeypatch.delenv("XDG_STATE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert st.steps_path() == tmp_path / "home" / ".local" / "state" / "agent-graph-kit" / "steps.jsonl"


def test_default_transcripts_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert st.default_transcripts("/home/u/my_proj.v2") == tmp_path / "home" / ".claude" / "projects" / "-home-u-my-proj-v2"
    # Claude Code names the folder after the resolved path, so `~` and a symlink in the list are resolved
    repo = tmp_path / "home" / "repo"
    repo.mkdir(parents=True)
    (tmp_path / "link").symlink_to(repo)
    assert st.default_transcripts("~/repo/") == st.default_transcripts(tmp_path / "link") == claude_folder(repo)


# --- the project of the transcripts (issue #307) ----------------------------------------------

def claude_folder(repo):
    """The Claude Code transcript folder of a repo folder, in the HOME of the test."""
    return Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(repo))


def make_repo(tmp_path, name, git=False):
    repo = tmp_path / "repos" / name
    repo.mkdir(parents=True)
    if git:
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
    return repo


def write_list(*entries):
    """Write `monitor-projects.json`: entries are (project, repo)."""
    path = Path(os.environ["XDG_STATE_HOME"]) / "agent-graph-kit" / "monitor-projects.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([{"project": p, "repo": str(r)} for p, r in entries]))
    return path


def launch(path, cwd=None, issue=7):
    """One launch with one message. `cwd` is on each line but the first, as the first line of a real
    transcript can be a line without it."""
    rows = [user(f"ROLE=engineer ISSUE={issue}"), asst("m1", [text("x")])]
    if cwd is not None:
        rows = [{"type": "summary"}] + [{**r, "cwd": str(cwd)} for r in rows]
    return write(path, rows)


def run_collect(project, *extra):
    return st.main(["collect", "--project", project, *extra])


def launches():
    return sorted(r["launch"] for r in read_rows())


@pytest.fixture
def two_projects(tmp_path, monkeypatch):
    """Two listed projects with one transcript each; the current folder is the repo of A."""
    a, b = make_repo(tmp_path, "a"), make_repo(tmp_path, "b")
    write_list(("Synth/a", a), ("Synth/b", b))
    launch(claude_folder(a) / "launch-a.jsonl", a)
    launch(claude_folder(b) / "launch-b.jsonl", b)
    monkeypatch.chdir(a)
    return a, b


@pytest.mark.integration
def test_collect_for_b_in_the_folder_of_a_writes_only_b(two_projects, fake_gh):
    """The case of the bug: the same issue number in two projects, with different parent stages."""
    calls, api = fake_gh
    api.write_text(json.dumps({"parent": {"Synth/a": {"7": {"number": 10}}, "Synth/b": {"7": {"number": 20}}}}))
    assert run_collect("Synth/b") == 0
    assert [(r["project"], r["launch"], r["stage"]) for r in read_rows()] == [("Synth/b", "launch-b", 20)]
    assert gh_calls(calls) == [["api", "repos/Synth/b/issues/7/parent"]]


def test_listed_project_ignores_letter_case_and_keeps_the_listed_spelling(two_projects):
    assert run_collect("sYNTH/B", "--stage", "1") == 0
    assert [(r["project"], r["id"]) for r in read_rows()] == [("Synth/b", "Synth/b:launch-b:m1")]


def test_letter_case_of_run_record_lines_and_stream_files(two_projects, tmp_path, monkeypatch):
    record = tmp_path / "rec.jsonl"
    monkeypatch.setenv("RUN_RECORD_FILE", str(record))
    write(record, [{"project": "synth/B", "issue": 7, "stage": 5}])
    write(tmp_path / "runs" / "synth__B-7-20261104T090807.jsonl", [turn()])
    assert run_collect("Synth/b", "--codex-runs", str(tmp_path / "runs")) == 0
    assert [(r["project"], r["role"], r["stage"]) for r in read_rows()] == [
        ("Synth/b", "engineer", 5), ("Synth/b", CODEX_ROLE, 5)]


@pytest.mark.parametrize("given", [False, True], ids=["default folder", "--transcripts"])
def test_listed_project_skips_transcripts_of_other_folders(two_projects, tmp_path, capsys, given):
    a, b = two_projects
    folder = tmp_path / "tr" if given else claude_folder(b)
    launch(folder / "in-b.jsonl", b)
    launch(folder / "below-b.jsonl", b / "sub" / "dir")
    launch(folder / "in-a.jsonl", a)
    launch(folder / "sibling.jsonl", f"{b}-other")  # the same start of the path, another folder
    launch(folder / "no-cwd.jsonl")
    assert run_collect("Synth/b", "--stage", "1", *(["--transcripts", str(folder)] if given else [])) == 0
    assert launches() == sorted(["in-b", "below-b", "no-cwd"] + ([] if given else ["launch-b"]))
    assert "Skipped 2 transcripts" in capsys.readouterr().out


def test_the_first_cwd_decides(two_projects):
    a, b = two_projects
    rows = [user("ROLE=pm ISSUE=7"), asst("m1", [text("x")])]
    write(claude_folder(b) / "from-b.jsonl", [{**rows[0], "cwd": str(b)}, {**rows[1], "cwd": str(a)}])
    write(claude_folder(b) / "from-a.jsonl", [{**rows[0], "cwd": str(a)}, {**rows[1], "cwd": str(b)}])
    assert run_collect("Synth/b", "--stage", "1") == 0
    assert launches() == ["from-b", "launch-b"]


def test_deepest_listed_folder_wins(two_projects, capsys):
    a, b = two_projects
    inner = b / "inner"
    write_list(("Synth/a", a), ("Synth/b", b), ("Synth/inner", inner))
    launch(claude_folder(b) / "in-inner.jsonl", inner)
    assert run_collect("Synth/b", "--stage", "1") == 0
    assert launches() == ["launch-b"]
    assert "Skipped 1 transcript " in capsys.readouterr().out


@pytest.mark.integration
def test_no_parent_read_for_a_skipped_transcript(two_projects, fake_gh):
    a, b = two_projects
    launch(claude_folder(b) / "in-a.jsonl", a, issue=99)
    assert run_collect("Synth/b") == 0
    assert gh_calls(fake_gh[0]) == [["api", "repos/Synth/b/issues/7/parent"]]


REPO_VIEW = ["repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"]


@pytest.mark.integration
@pytest.mark.parametrize("listing", [None, "not json", '{"project": "Synth/c"}', "[1, {}]", "other project"])
@pytest.mark.parametrize("sub", ["", "sub/dir"], ids=["top folder", "subfolder"])
def test_project_not_listed_in_its_own_repo(tmp_path, monkeypatch, fake_gh, capsys, listing, sub):
    calls, api = fake_gh
    api.write_text(json.dumps({"repo_view": "Synth/c"}))
    repo = make_repo(tmp_path, "c", git=True)
    other = make_repo(tmp_path, "other")
    path = write_list(("Synth/other", other))
    if listing is None:
        path.unlink()
    elif listing != "other project":
        path.write_text(listing)
    launch(claude_folder(repo) / "in-c.jsonl", repo)
    launch(claude_folder(repo) / "in-other.jsonl", other)
    launch(claude_folder(repo) / "no-cwd.jsonl")
    (repo / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(repo / sub)
    assert run_collect("synth/C", "--stage", "1") == 0
    assert launches() == ["in-c", "no-cwd"]
    assert "Skipped 1 transcript " in capsys.readouterr().out
    assert gh_calls(calls) == [REPO_VIEW]


@pytest.mark.integration
@pytest.mark.parametrize("answer", ["Synth/a", None], ids=["another project", "gh fails"])
def test_project_not_listed_and_not_the_current_folder_writes_nothing(tmp_path, monkeypatch, fake_gh, capsys, answer):
    _, api = fake_gh
    api.write_text(json.dumps({"repo_view": answer} if answer else {}))
    repo = make_repo(tmp_path, "a", git=True)
    launch(claude_folder(repo) / "in-a.jsonl", repo)
    write(tmp_path / "runs" / "Synth__c-7-20261104T090807.jsonl", [turn()])
    monkeypatch.chdir(repo)
    assert run_collect("Synth/c", "--stage", "1", "--codex-runs", str(tmp_path / "runs")) == 2
    assert not steps_file().exists()
    err = capsys.readouterr().err
    for part in ("--project Synth/c", str(repo), "board.py up", "--transcripts"):
        assert part in err
    assert answer is None or answer in err


@pytest.mark.integration
def test_transcripts_with_a_project_that_is_not_listed(two_projects, tmp_path, fake_gh, capsys):
    calls, _ = fake_gh
    a, _ = two_projects
    launch(tmp_path / "tr" / "in-a.jsonl", a)
    launch(tmp_path / "tr" / "elsewhere.jsonl", tmp_path / "repos" / "c")
    launch(tmp_path / "tr" / "no-cwd.jsonl")
    assert run_collect("Synth/c", "--stage", "1", "--transcripts", str(tmp_path / "tr")) == 0
    assert launches() == ["elsewhere", "no-cwd"]
    assert gh_calls(calls) == []
    out = capsys.readouterr().out
    assert "Skipped 1 transcript " in out and "could not check" in out


@pytest.mark.integration
def test_one_parent_read_for_transcripts_and_streams(two_projects, tmp_path, fake_gh):
    calls, api = fake_gh
    api.write_text(json.dumps({"parent": {"Synth/b": {"7": {"number": 20}}}}))
    write(tmp_path / "runs" / "Synth__b-7-20261104T090807.jsonl", [turn()])
    assert run_collect("Synth/b", "--codex-runs", str(tmp_path / "runs")) == 0
    assert [(r["role"], r["stage"]) for r in read_rows()] == [("engineer", 20), (CODEX_ROLE, 20)]
    assert gh_calls(calls) == [["api", "repos/Synth/b/issues/7/parent"]]


@pytest.mark.parametrize("project", ["quack-rl", "a/b/c", "", "/b", "a/", "a b/c"])
def test_collect_needs_owner_and_name(tmp_path, capsys, project):
    two_launches(tmp_path)
    assert collect(tmp_path / "tr", "--stage", "1", project=project) == 2
    assert "owner/name" in capsys.readouterr().err
    assert not steps_file().exists()


def test_project_form_is_the_one_of_the_project_list():
    assert rr.PROJECT_RE.pattern == st.otel_headers.SLUG.pattern


def test_conftest_keeps_steps_out_of_real_state_dir():
    real = REAL_HOME / ".local" / "state" / "agent-graph-kit" / "steps.jsonl"
    assert os.environ.get("STEPS_FILE") and Path(os.environ["STEPS_FILE"]) != real


@pytest.mark.integration
def test_cli_runs_as_script(tmp_path):
    two_launches(tmp_path)
    res = subprocess.run([sys.executable, str(SRC), "collect", "--project", "o/r", "--transcripts",
                          str(tmp_path / "tr"), "--stage", "1"], capture_output=True, text=True, env=os.environ)
    assert res.returncode == 0, res.stderr
    assert "Wrote 2 step rows" in res.stdout


def test_standard_library_only():
    head = SRC.read_text().split("# ///", 2)[1]
    assert "dependencies" not in head
    assert "requires-python" in head


def test_skill_files_and_hand_skill():
    import build_plugin
    assert "monitor" in build_plugin.HAND_SKILLS
    skill = (ROOT / "plugin" / "skills" / "monitor" / "SKILL.md").read_text()
    assert skill.startswith("---\nname: monitor\n")
    desc = re.search(r"^description: (.*)$", skill, re.M).group(1)
    assert desc.startswith('"') and desc.endswith('"')
    assert "steps.py\" collect" in skill
    rr_skill = (ROOT / "plugin" / "skills" / "run-record" / "SKILL.md").read_text()
    assert "step rows" in rr_skill and "monitor" in rr_skill


# --- run_record.py write ----------------------------------------------------------------------

def stage_files(tmp_path):
    """Transcripts of a stage: launches of issue 5, one of issue 77 (not in --issues), and a main session."""
    tr = tmp_path / "tr"
    write(tr / "main-s.jsonl", [user(GOAL), asst("o1", [tool("x", "Agent", subagent_type="pm")])])
    write(tr / "main-s" / "subagents" / "agent-p.jsonl", [user("ROLE=pm ISSUE=5"), asst("p1", [text("x")]),
                                                          asst("p2", [text("y")], t="2026-11-04T10:00:20Z")])
    write(tr / "main-s" / "subagents" / "agent-q.jsonl", [user("ROLE=pm ISSUE=77"), asst("q1", [text("x")])])
    issues = tmp_path / "issues.json"
    issues.write_text(json.dumps([{"number": 5, "comments": []}]))
    return tr, issues


def run_write(monkeypatch, tr, issues, record):
    monkeypatch.setenv("RUN_RECORD_FILE", str(record))
    return rr.main(["write", "--project", "o/r", "--stage", "9", "--issues", str(issues), "--transcripts", str(tr)])


def test_write_also_writes_step_rows(tmp_path, fake_gh, monkeypatch, capsys):
    calls, _ = fake_gh
    tr, issues = stage_files(tmp_path)
    assert run_write(monkeypatch, tr, issues, tmp_path / "rec.jsonl") == 0
    rows = read_rows()
    assert sorted(r["id"] for r in rows) == ["o/r:agent-p:p1", "o/r:agent-p:p2", "o/r:main-s:o1"]
    assert {r["stage"] for r in rows} == {9}
    assert {(r["launch"], r["role"], r["issue"]) for r in rows} == {("agent-p", "pm", 5), ("main-s", "orchestrator", None)}
    assert gh_calls(calls) == []
    assert "Wrote 3 step rows" in capsys.readouterr().out


def test_failing_step_write_changes_nothing_in_the_record(tmp_path, fake_gh, monkeypatch, capsys):
    tr, issues = stage_files(tmp_path)
    real_write_steps = rr.write_steps
    monkeypatch.setattr(rr, "write_steps", lambda *a, **k: 0)  # a run without the step write
    plain = tmp_path / "plain.jsonl"
    code_plain = run_write(monkeypatch, tr, issues, plain)
    monkeypatch.setattr(rr, "write_steps", real_write_steps)
    blocker = tmp_path / "a-file"
    blocker.write_text("")
    monkeypatch.setenv("STEPS_FILE", str(blocker / "steps.jsonl"))  # its parent is a file: the step write raises
    capsys.readouterr()
    broken = tmp_path / "broken.jsonl"
    code_broken = run_write(monkeypatch, tr, issues, broken)
    out = capsys.readouterr().out
    assert code_broken == code_plain == 0
    assert broken.read_text() == plain.read_text() and plain.read_text()
    assert "Warning: no step rows written" in out


def test_failing_step_write_inside_extractor(tmp_path, fake_gh, monkeypatch, capsys):
    """The step write raises inside the extractor (its append), not only at the file path."""
    tr, issues = stage_files(tmp_path)
    real_load = importlib.util.spec_from_file_location

    def load_and_break(name, src, *a, **k):
        spec = real_load(name, src, *a, **k)
        if name == "agk_steps":
            orig = spec.loader.exec_module

            def exec_module(module):
                orig(module)
                module.append_rows = lambda rows: (_ for _ in ()).throw(RuntimeError("synthetic failure"))
            spec.loader.exec_module = exec_module
        return spec
    monkeypatch.setattr(importlib.util, "spec_from_file_location", load_and_break)
    assert run_write(monkeypatch, tr, issues, tmp_path / "rec.jsonl") == 0
    assert "Warning: no step rows written: RuntimeError: synthetic failure" in capsys.readouterr().out
    assert (tmp_path / "rec.jsonl").read_text()


# --- Codex QA streams (#268) ------------------------------------------------------------------

CMD_OUT_MARK = "CMD-OUTPUT-MARK"
MSG_MARK = "AGENT-MESSAGE-MARK"


def cmd_event(kind, iid, command, output="", code=None, status="in_progress"):
    return {"type": kind, "item": {"id": iid, "type": "command_execution", "command": command,
                                   "aggregated_output": output, "exit_code": code, "status": status}}


def turn(i=27461, cached=25088, write_=0, out=53):
    u = {"input_tokens": i, "cached_input_tokens": cached, "output_tokens": out, "reasoning_output_tokens": 0}
    if write_ is not None:
        u["cache_write_input_tokens"] = write_
    return {"type": "turn.completed", "usage": u}


LONG_CMD = "/bin/bash -lc 'echo " + "x" * 400 + "'"
FULL_STREAM = [
    {"type": "thread.started", "thread_id": "t"}, {"type": "turn.started"},
    cmd_event("item.started", "item_1", "/bin/bash -lc 'echo hello'"),
    cmd_event("item.completed", "item_1", "/bin/bash -lc 'echo hello'", CMD_OUT_MARK + "\n", 0, "completed"),
    {"type": "item.completed", "item": {"id": "item_2", "type": "agent_message", "text": MSG_MARK}},
    cmd_event("item.started", "item_3", LONG_CMD),
    cmd_event("item.completed", "item_3", LONG_CMD, "boom" + CMD_OUT_MARK, 2, "failed"),
    turn(),
]
PARTIAL_STREAM = [
    {"type": "thread.started", "thread_id": "t"},
    cmd_event("item.started", "item_1", "ls"),
    cmd_event("item.completed", "item_1", "ls", "a\nb\n", 0, "completed"),
    cmd_event("item.started", "item_2", "sleep 99"),
]
CODEX_ROLE = "qa-" + "codex"


def codex_collect(tmp_path, *extra, project="Synth/demo"):
    return st.main(["collect", "--project", project, "--transcripts", str(tmp_path / "no-tr"),
                    "--codex-runs", str(tmp_path / "runs"), *extra])


def write_streams(tmp_path):
    runs = tmp_path / "runs"
    write(runs / "Synth__demo-12-20261104T090807.jsonl", FULL_STREAM)
    write(runs / "Synth__demo-12-20261104T090807-2.jsonl", PARTIAL_STREAM, tail='{"type":"item.comp')
    write(runs / "Other__repo-12-20261104T090807.jsonl", FULL_STREAM)  # another project
    (runs / "Synth__demo-notes.txt").write_text("not a stream\n")
    return runs


def test_codex_stream_rows(tmp_path):
    write_streams(tmp_path)
    assert codex_collect(tmp_path, "--stage", "3") == 0
    rows = read_rows()
    assert all(list(r) == list(st.FIELDS) for r in rows)
    by_launch = {}
    for r in rows:
        by_launch.setdefault(r["launch"], []).append(r)
    assert set(by_launch) == {"Synth__demo-12-20261104T090807", "Synth__demo-12-20261104T090807-2"}
    full = by_launch["Synth__demo-12-20261104T090807"]
    assert [r["seq"] for r in full] == [1, 2, 3]
    for r in rows:
        assert (r["project"], r["stage"], r["issue"], r["role"]) == ("Synth/demo", 3, 12, CODEX_ROLE)
        assert r["time"] == "2026-11-04T09:08:07.000Z" and r["duration_s"] is None and r["model"] is None
        assert r["kit_doc"] is None and r["v"] == 1
    c1, c3, t = full
    assert c1["id"] == "Synth/demo:Synth__demo-12-20261104T090807:item_1"
    assert (c1["tool"], c1["target"], c1["result_chars"], c1["is_error"]) == (
        ["command_execution"], ["/bin/bash -lc 'echo hello'"], len(CMD_OUT_MARK) + 1, False)
    assert c3["target"] == [LONG_CMD[:300]] and len(c3["target"][0]) == 300
    assert c3["is_error"] is True and c3["result_chars"] == len("boom" + CMD_OUT_MARK)
    for c in (c1, c3):
        assert [c[k] for k in ("input_tokens", "output_tokens", "cache_creation_tokens", "cache_read_tokens",
                               "context_tokens")] == [0, 0, 0, 0, 0]
    assert (t["tool"], t["target"], t["result_chars"], t["is_error"]) == ([], [], 0, False)
    assert (t["input_tokens"], t["cache_read_tokens"], t["cache_creation_tokens"], t["output_tokens"],
            t["context_tokens"]) == (27461, 25088, 0, 53, 27461)
    partial = by_launch["Synth__demo-12-20261104T090807-2"]
    # the newest event of an id wins; exit code null is no error; no turn.completed gives no token row
    assert [(r["target"], r["result_chars"], r["is_error"]) for r in partial] == [
        (["ls"], 4, False), (["sleep 99"], 0, False)]
    assert len(rows) == 5


def test_codex_rows_hold_no_output_or_message_text(tmp_path):
    write_streams(tmp_path)
    codex_collect(tmp_path, "--stage", "3")
    text_out = steps_file().read_text()
    assert CMD_OUT_MARK not in text_out and MSG_MARK not in text_out and "boom" not in text_out


def test_codex_cache_write_missing_is_0_and_exit_code_rules(tmp_path):
    write(tmp_path / "runs" / "Synth__demo-4-20261104T000000.jsonl", [
        cmd_event("item.completed", "a", "x", "", True, "completed"),  # a bool is not an int
        cmd_event("item.completed", "b", "y", "", 0, "completed"),
        cmd_event("item.completed", "c", "z", "", 1, "completed"),
        turn(write_=None), turn(10, 2, 3, 4)])
    codex_collect(tmp_path, "--stage", "1")
    rows = read_rows()
    assert [r["is_error"] for r in rows[:3]] == [False, False, True]
    assert rows[3]["cache_creation_tokens"] == 0
    assert (rows[4]["input_tokens"], rows[4]["cache_read_tokens"], rows[4]["cache_creation_tokens"],
            rows[4]["context_tokens"]) == (10, 2, 3, 10)
    assert [r["id"].rsplit(":", 1)[1] for r in rows] == ["a", "b", "c", "turn-1", "turn-2"]


def test_second_codex_collect_adds_no_row(tmp_path, capsys):
    write_streams(tmp_path)
    codex_collect(tmp_path, "--stage", "3")
    first = steps_file().read_text()
    codex_collect(tmp_path, "--stage", "3")
    assert steps_file().read_text() == first
    assert "Wrote 0 step rows" in capsys.readouterr().out


def test_missing_codex_folder_no_rows_no_error(tmp_path):
    assert codex_collect(tmp_path, "--stage", "1") == 0  # neither folder exists
    assert read_rows() == []
    write(tmp_path / "tr" / "a.jsonl", [user("ROLE=pm ISSUE=7"), asst("m1", [text("x")])])
    assert st.main(["collect", "--project", "o/r", "--transcripts", str(tmp_path / "tr"),
                    "--codex-runs", str(tmp_path / "none"), "--stage", "1"]) == 0
    assert [r["id"] for r in read_rows()] == ["o/r:a:m1"]


def test_codex_rows_with_transcripts_and_default_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_RUNS_DIR", str(tmp_path / "runs"))
    write_streams(tmp_path)
    write(tmp_path / "tr" / "a.jsonl", [user("ROLE=pm ISSUE=7"), asst("m1", [text("x")])])
    assert st.main(["collect", "--project", "Synth/demo", "--transcripts", str(tmp_path / "tr"), "--stage", "2"]) == 0
    roles = [r["role"] for r in read_rows()]
    assert roles.count("pm") == 1 and roles.count(CODEX_ROLE) == 5


@pytest.mark.integration
def test_codex_stage_from_gh_parent(tmp_path, fake_gh):
    calls, api = fake_gh
    api.write_text(json.dumps({"parent": {"12": {"number": 40}}}))
    write_streams(tmp_path)
    assert codex_collect(tmp_path) == 0
    assert {r["stage"] for r in read_rows()} == {40}
    assert len([c for c in gh_calls(calls) if c[:1] == ["api"]]) == 1


def test_codex_runs_dir_rule(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_RUNS_DIR", str(tmp_path / "c"))
    assert st.codex_runs_dir() == tmp_path / "c"
    monkeypatch.delenv("CODEX_RUNS_DIR")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "x"))
    assert st.codex_runs_dir() == tmp_path / "x" / "agent-graph-kit" / "codex-runs"
    monkeypatch.delenv("XDG_STATE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "h"))
    assert st.codex_runs_dir() == tmp_path / "h" / ".local" / "state" / "agent-graph-kit" / "codex-runs"


def test_reader_matches_the_writer_file_name(tmp_path, monkeypatch):
    """The file name that codex_exec.save_stream writes is the one the reader parses."""
    import codex_exec
    from datetime import datetime, timezone
    monkeypatch.setenv("CODEX_RUNS_DIR", str(tmp_path / "runs"))
    when = datetime(2026, 11, 4, 9, 8, 7, tzinfo=timezone.utc)
    for _ in range(2):
        codex_exec.save_stream("Synth/demo", 12, when, "".join(json.dumps(e) + "\n" for e in FULL_STREAM))
    found = st.stream_files(tmp_path / "runs", "Synth/demo")
    assert [(p.name, n, t) for p, n, t in found] == [
        ("Synth__demo-12-20261104T090807-2.jsonl", 12, when), ("Synth__demo-12-20261104T090807.jsonl", 12, when)]
    codex_collect(tmp_path, "--stage", "1")
    assert len(read_rows()) == 6


def test_conftest_keeps_codex_runs_out_of_real_state_dir():
    real = REAL_HOME / ".local" / "state" / "agent-graph-kit" / "codex-runs"
    assert os.environ.get("CODEX_RUNS_DIR") and Path(os.environ["CODEX_RUNS_DIR"]) != real
