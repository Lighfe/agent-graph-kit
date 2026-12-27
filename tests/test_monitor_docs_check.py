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
