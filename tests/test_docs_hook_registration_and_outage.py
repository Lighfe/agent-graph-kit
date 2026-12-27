"""The hook doc names who registers the hooks, and "Escalation" states the outage rule (issue #347)."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASES = [ROOT / "docs", ROOT / "plugin" / "templates" / "docs"]


@pytest.mark.parametrize("base", BASES, ids=["source", "plugin copy"])
def test_hook_doc_names_both_registrations(base):
    text = (base / "checks" / "hook-activation.md").read_text(encoding="utf-8")
    intro = text.split("\n## The three hooks\n", 1)[1].split("\n- ", 1)[0]
    sentences = intro.strip().split(". ")
    plugin = next((s for s in sentences if "plugin project" in s), "")
    kit = next((s for s in sentences if "kit repo" in s), "")
    assert "`agk` plugin" in plugin and "`hooks.json`" in plugin and "settings.json" not in plugin
    assert "`.claude/settings.json`" in kit
    assert "from the next tool call" in intro


@pytest.mark.parametrize("base", BASES, ids=["source", "plugin copy"])
def test_escalation_states_the_outage_rule(base):
    text = (base / "process.md").read_text(encoding="utf-8")
    section = text.split("\n## Escalation\n", 1)[1].split("\n## ", 1)[0]
    bullet = next(b for b in section.split("\n- ") if "A tool problem with a fix issue" in b)
    assert "unchanged" not in bullet
    outage = bullet[bullet.index("outage deny"):]
    assert "posts no result and ends" in outage
    assert "`## Launch stopped by outage: …`" in outage
    assert '"Denied action" in `## Rules`' in outage
