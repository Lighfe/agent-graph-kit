"""Fact tests for the rules on a "tests pass" criterion in a suite with the pytest marker
`integration` (issue #345).

They read the repo copies and the plugin copies of the PM and QA role files. No subprocess runs.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PM_PATHS = [ROOT / "docs/team/pm.md", ROOT / "plugin/templates/docs/team/pm.md"]
QA_PATHS = [ROOT / "docs/team/qa-engineer.md", ROOT / "plugin/templates/docs/team/qa-engineer.md"]


def paragraph(path, start, end, lead):
    """The one paragraph that starts with `lead`, between the lines that start with `start` and `end`."""
    text = path.read_text(encoding="utf-8")
    assert start in text, (path, start)
    part = text.split(start, 1)[1].split(end, 1)[0]
    found = [p for p in part.split("\n\n") if p.startswith(lead)]
    assert len(found) == 1, (path, lead, len(found))
    return re.sub(r"\s+", " ", found[0])


def pm_rule(path):
    return paragraph(path, "\n## Criteria QA can check\n", "\n## ", 'A "tests pass" criterion.')


def qa_rule(path):
    return paragraph(path, "\nTest run. ", "\nPre-step evidence. ", "Test command in a criterion.")


def test_pm_criterion_names_the_command_without_integration_tests():
    for path in PM_PATHS:
        rule = pm_rule(path)
        assert "suite has the pytest marker `integration`" in rule, path
        assert 'names the test command with `-m "not integration"` for QA' in rule, path
        assert '`uv run --with pytest pytest -m "not integration"`' in rule, path
        assert "the engineer states the result line of the full suite in `## Engineer: DONE`" in rule, path


def test_pm_reason_names_the_real_sandbox_limit():
    for path in PM_PATHS:
        rule = pm_rule(path)
        assert "the QA sandbox reaches only `localhost`" in rule, path
        assert "can stop a full run when a test starts a real tool that calls another host" in rule, path


def test_qa_runs_the_named_command_and_its_result_decides():
    for path in QA_PATHS:
        rule = qa_rule(path)
        assert "When a criterion names a test command, run that command as written" in rule, path
        assert "its result decides the criterion" in rule, path


def test_qa_stopped_extra_full_run_is_no_reason_for_invalid():
    for path in QA_PATHS:
        rule = qa_rule(path)
        assert "Do not mark such a criterion INVALID (which gives `## QA: UNVERIFIABLE`) only because" in rule, path
        assert "the command leaves out the integration tests" in rule, path
        assert "the sandbox stopped an extra run of the full suite" in rule, path
        assert "Name the stopped run in the `Tests:` line" in rule, path


def test_rules_name_no_test_count():
    for rule in [pm_rule(p) for p in PM_PATHS] + [qa_rule(p) for p in QA_PATHS]:
        assert not re.search(r"\d", rule), rule
