"""Kit texts that a project gets are clear when read inside that project (issue #346).

Fact tests: `docs/` files are read in the repo copy and in the plugin copy. No subprocess runs.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin"
BASES = [ROOT / "docs", PLUGIN / "templates" / "docs"]
README_URL = "https://github.com/Lighfe/agent-graph-kit#set-up-the-agent-graph-kit"

both_copies = pytest.mark.parametrize("base", BASES, ids=["source", "plugin copy"])


def flat(text):
    return re.sub(r"\s+", " ", text)


def read(path):
    return path.read_text(encoding="utf-8")


def paragraph(text, lead):
    found = [p for p in text.split("\n\n") if p.startswith(lead)]
    assert len(found) == 1, (lead, len(found))
    return flat(found[0])


def browser_check(base):
    text = read(base / "team" / "qa-engineer.md")
    return text.split("\nBrowser check. ", 1)[1].split("\nYour output is a verdict", 1)[0]


@both_copies
def test_smoke_check_names_the_board_script_of_the_monitor_skill(base):
    rule = paragraph(read(base / "team" / "qa-engineer.md"), "Monitor smoke check.")
    assert "the monitor skill's `board.py up` and `down`" in rule
    assert rule.count("board.py") == 1


@both_copies
def test_browser_check_takes_start_commands_from_the_agents_line(base):
    step = next(line for line in browser_check(base).splitlines() if line.startswith("1. "))
    assert "from the `Start commands:` line of `AGENTS.md`" in step
    assert "no such line or it says `none yet`" in step
    assert "from the newest `## Engineer: DONE`" in step


@both_copies
def test_browser_check_opens_the_printed_port_and_describes_screenshots(base):
    rule = flat(browser_check(base))
    assert "`http://127.0.0.1` with the port that the server printed" in rule
    assert "State in words what each screenshot shows" in rule


def test_agents_template_has_one_start_commands_line_after_the_test_command():
    lines = [line for line in read(PLUGIN / "templates" / "AGENTS.md.tmpl").splitlines() if line]
    found = [i for i, line in enumerate(lines) if line.startswith("Start commands:")]
    assert len(found) == 1
    line = lines[found[0]]
    assert lines[found[0] - 1].startswith("Test command:")
    assert line.startswith("Start commands: none yet")
    assert "replace" in line and "start the service and the app" in line


def test_setup_skill_tells_the_owner_about_the_start_commands_line():
    rule = next(p for p in read(PLUGIN / "skills/setup/SKILL.md").split("\n\n") if "`Start commands:" in p)
    assert "`AGENTS.md`" in rule and "owner" in rule and "none yet" in rule


def merge_proposal():
    return read(PLUGIN / "skills/update/SKILL.md").split("\n## Merge proposal\n", 1)[1].split("\n## ", 1)[0]


def test_update_skill_shows_the_start_commands_line_before_the_merge():
    rule = next(p for p in re.split(r"\n\n|\n- ", merge_proposal()) if "`Start commands:" in p)
    assert "start commands that the template does not have" in rule
    assert "by hand" in rule and "before the merge removes them" in rule
    assert "never edits `AGENTS.md`" in rule


def test_update_skill_writes_merges_with_edit_or_write():
    rule = next(p for p in re.split(r"\n\n|\n- ", merge_proposal()) if "here-document" in p)
    assert "Edit or Write tool" in rule and "not with a Bash here-document" in rule
    assert "G8" in rule and "settings files" in rule


@both_copies
def test_hook_doc_links_the_readme_of_the_kit(base):
    text = read(base / "checks" / "hook-activation.md")
    assert f"[the kit's README]({README_URL})" in text
    assert "the README" not in text


def test_setup_script_names_the_readme_of_the_kit():
    line = next(x for x in read(PLUGIN / "skills/setup/setup.py").splitlines() if "fix: install uv" in x)
    assert "the kit's README" in line and README_URL in line
    assert "README.md" not in line


def test_readme_has_the_linked_section():
    assert "\n## Set-up the Agent Graph Kit\n" in read(ROOT / "README.md")


@both_copies
def test_process_has_a_monitoring_section(base):
    rule = flat(read(base / "process.md").split("\n## Monitoring (optional)\n", 1)[1].split("\n## ", 1)[0])
    assert "monitor skill of the agk plugin (`/agk:monitor`)" in rule
    assert "`board.py up`" in rule and "before a stage" in rule
    assert "`board.py down`" in rule and "after" in rule
    assert "Grafana" in rule and "`http://127.0.0.1:3000`" in rule
    assert "needs Docker" in rule
    assert "One stack serves all projects on the machine" in rule and "stops it for all" in rule
    assert "no step of the loop" in rule
    assert "no role starts or stops it unless the owner asks" in rule


def test_monitor_description_covers_the_stack():
    desc = re.search(r'^description: "(.*)"$', read(PLUGIN / "skills/monitor/SKILL.md"), re.M).group(1)
    assert "step rows" in desc
    assert re.search(r"start\w* (and|or) stop\w* the monitoring stack", desc)
    assert "Grafana" in desc
