"""Docs of the monitoring check on real data (issue #315): the living spec and the monitor SKILL.md."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _section(text: str, heading: str) -> str:
    start = text.index(heading + "\n")
    rest = text[start + len(heading) + 1:]
    m = re.search(r"^## ", rest, re.M)
    return rest[: m.start()] if m else rest


def test_living_spec_monitoring_section_describes_the_new_stack():
    spec = (ROOT / "docs/specs/agent-graph-kit.md").read_text()
    sec = _section(spec, "## Monitoring stack (optional)")
    for word in ("Collector", "Prometheus", "Loki", "Grafana", "`facts.py`", "otelHeadersHelper",
                 "~/.claude/settings.json", "Forward only", "back-filled", "live board", "history board"):
        assert word in sec, word
    assert "still to come" not in sec
    assert "names no project" in sec
    # The SQLite store is named only as removed.
    for line in sec.splitlines():
        if "SQLite" in line:
            assert "removed" in line


def test_skill_names_the_limits_found_on_real_data():
    skill = (ROOT / "plugin/skills/monitor/SKILL.md").read_text()
    sec = _section(skill, "## Checked on real data")
    for word in ("claude_code.active_time.total", "claude_code.tool_result", "agent_name",
                 "agk:tokens:1m", "export interval", "418 MiB"):
        assert word in sec, word
    assert "418 MiB" in _section(skill, "## Monitoring stack (optional)")


def test_docs_name_the_source_of_the_active_time():
    # Issue #333: the events in Loki, not the counter of Claude Code
    skill = (ROOT / "plugin/skills/monitor/SKILL.md").read_text()
    living = _section((ROOT / "docs/specs/agent-graph-kit.md").read_text(), "## Monitoring stack (optional)")
    spec = (ROOT / "docs/specs/2026-11-13-otel-monitoring-boards.md").read_text()
    source = next(line for line in spec.splitlines() if line.startswith("- Source: "))
    header = (ROOT / "plugin/skills/monitor/otel/rules/agk.yml").read_text().split("\ngroups:")[0]
    for text in (_section(skill, "## Facts (`facts.py`)"), living, source, header):
        assert "claude_code.api_request" in text and "claude_code.tool_result" in text
    (entry,) = [line for line in _section(skill, "## Checked on real data").splitlines()
                if line.startswith("- Active time: ")]
    assert "all active time goes to" not in entry
    assert "no model request and no tool call" in entry and "background" in entry


def test_docs_say_how_the_boards_find_the_role_of_a_tool_call():
    # Issue #334: a tool_result has an agent_id but no agent_name, and its file path is only in tool_input
    skill = (ROOT / "plugin/skills/monitor/SKILL.md").read_text()
    living = _section((ROOT / "docs/specs/agent-graph-kit.md").read_text(), "## Monitoring stack (optional)")
    for text in (_section(skill, "## Facts (`facts.py`)"), _section(skill, "## The live board"),
                 _section(skill, "## The history board"), living):
        assert "`agk_launch_agent`" in text
    history = _section(skill, "## The history board")
    assert "`tool_input`" in history and "query_source" not in history
    (entry,) = [line for line in _section(skill, "## Checked on real data").splitlines()
                if line.startswith("- Tool calls: ")]
    assert "no tool calls" not in entry and "stays empty" not in entry
    assert "`agent_id`" in entry and "docs/evidence/334-tool-calls-per-launch.md" in entry
    assert (ROOT / "docs/evidence/334-tool-calls-per-launch.md").is_file()


def test_docs_say_which_parts_of_the_tool_input_are_stored():
    # Issue #352: the Collector keeps only the target of a tool call
    skill = (ROOT / "plugin/skills/monitor/SKILL.md").read_text()
    living = _section((ROOT / "docs/specs/agent-graph-kit.md").read_text(), "## Monitoring stack (optional)")
    for text in (_section(skill, "## Monitoring stack (optional)"), _section(skill, "## The history board"), living):
        (line,) = [x for x in text.splitlines() if "`tool_input`" in x]
        assert "only the keys `file_path` and `command`" in line
        assert re.search(r"[Ee]vents stored before [^.;]*issue #352\)? still hold", line)
        assert "`tool_input` also holds" not in line


def test_docs_say_what_the_panels_of_issue_336_show():
    skill = (ROOT / "plugin/skills/monitor/SKILL.md").read_text()
    spec = (ROOT / "docs/specs/2026-11-13-otel-monitoring-boards.md").read_text()
    live, hist = _section(skill, "## The live board"), _section(skill, "## The history board")
    for text in (live, spec):
        assert "`codex.websocket_request`" in text and "first value" in text
    for text in (hist, spec):
        assert "side by side" in text and "no issue (stage work)" in text and "add up to the stage total" in text
    # the steps window: the tokens of the launch, not its active seconds
    assert "`agk:tokens:1m`" in hist and "agk:active_seconds:1m" not in hist
    boards = (ROOT / "plugin/skills/monitor/grafana/boards/history.json").read_text()
    assert boards.count("5 minutes before the first to 5 minutes after the last tokens of the launch in agk:tokens:1m") == 2
    checked = _section(skill, "## Checked on real data")
    assert "docs/evidence/336-board-query-fixes.md" in checked and "Counters with one sample" not in checked
    assert (ROOT / "docs/evidence/336-board-query-fixes.md").is_file()
