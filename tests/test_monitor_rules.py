"""Tests for the recording rules of the monitor skill (issue #312): `otel/rules/agk.yml` and `agk_test.yaml`.

No test needs Docker. The rules are checked by `promtool test rules` in the pinned Prometheus image
(see the header of `agk_test.yaml`); these tests only read the two files as text."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "plugin" / "skills" / "monitor" / "otel" / "rules"
FACTS_PY = RULES.parents[1] / "facts.py"
NAMES = ["agk:tokens:1m", "agk:active_seconds:1m"]


def _record_names():
    return re.findall(r"^\s*-\s*record:\s*(\S+)\s*$", (RULES / "agk.yml").read_text(), flags=re.M)


def test_rule_names():
    assert _record_names() == NAMES


def test_rule_group_interval():
    assert re.search(r"^\s*interval:\s*60s\s*$", (RULES / "agk.yml").read_text(), flags=re.M)


def test_rules_have_promtool_tests():
    text = (RULES / "agk_test.yaml").read_text()
    # the expected output of a case: an exp_samples entry whose labels start with the rule name
    for name in NAMES:
        assert re.search(r"^\s*(?:-\s*)?labels:\s*'" + re.escape(name) + r"\{", text, flags=re.M), name


def test_test_file_is_not_a_rule_file():
    assert not list(RULES.glob("*_test.yml"))
    assert (RULES / "agk_test.yaml").is_file()


def test_tokens_rule_counts_a_restarted_counter_in_full():
    # Issue #343: the Collector starts a counter again after a pause of more than 5 minutes. The promtool
    # cases check the behaviour; this test checks that every term of the rule has the same form.
    text = (RULES / "agk.yml").read_text()
    rule = text[text.index("- record: agk:tokens:1m"):text.index("- record: agk:active_seconds:1m")]
    counter = r'(?:claude_code_token_usage_tokens_total|codex_turn_token_usage_sum\{token_type="\w+"\})'
    term = rf"\(\(\(({counter}) - last_over_time\(\1\[5m\] offset 1m\)\) >= 0\) or \1\)"
    assert len(re.findall(term, rule)) == 14  # with and without a launch: 1 Claude and 6 Codex terms each
    assert not re.search(counter, re.sub(term, "", rule))


def test_promtool_case_uses_the_sum_of_the_runaway_issue_alert():
    alerts = RULES.parents[1] / "grafana" / "provisioning" / "alerting" / "agk-alerts.yaml"
    expr = 'sum by (agk_project, issue) (sum_over_time(agk:tokens:1m{issue!=""}[365d]))'
    assert expr in (RULES / "agk_test.yaml").read_text()
    assert expr in alerts.read_text(encoding="utf-8").replace('\\"', '"')


def test_active_seconds_rule_reads_the_counter_of_facts():
    # Issue #333: the counter claude_code.active_time.total names no role and stops after the first minutes.
    text = (RULES / "agk.yml").read_text()
    rule = text[text.index("- record: agk:active_seconds:1m"):]
    counter = "agk_claude_active_seconds_total"
    term = f"((({counter} - last_over_time({counter}[7d] offset 1m)) >= 0) or {counter})"
    # the launch comes from the labels of the counter, not from the marker of the minute
    assert rule.count(f"(sum by (agk_project, stage, issue, role, launch) ({term[1:-1]}) > 0)") == 1
    assert counter not in rule.replace(term, "")
    assert "# TYPE {name} counter" in FACTS_PY.read_text() and f'"{counter}"' in FACTS_PY.read_text()
    for name in ("agk.yml", "agk_test.yaml"):
        assert "claude_code_active_time_seconds_total" not in (RULES / name).read_text()


def test_promtool_cases_of_the_active_seconds():
    text = (RULES / "agk_test.yaml").read_text()
    for case in ("active_subagent_with_marker", "active_orchestrator_next_to_a_subagent",
                 "active_seconds_keep_their_launch",
                 "active_no_marker_keeps_data", "active_long_tool_call_in_full", "active_restart_with_a_new_run",
                 "active_restart_with_a_new_run_and_a_higher_value", "active_restart_in_the_same_series",
                 "active_pause_without_restart", "active_codex_next_to_claude"):
        assert f"  - name: {case}\n" in text, case


ROLES = ["orchestrator", "pm", "engineer", "qa-codex", "qa-claude", "planner", "other"]


def test_late_values_go_to_the_newest_launch_of_their_role():
    # Issue #335: the promtool cases check the behaviour; this test checks that both rules have the same join.
    text = (RULES / "agk.yml").read_text()
    split = text.index("- record: agk:active_seconds:1m")
    tokens, seconds = text[text.index("- record: agk:tokens:1m"):split], text[split:]
    for rule, select, roles, key in ((tokens, 'role!="orchestrator"', ROLES, "agk_project, role, kind, model"),
                                     (seconds, 'role="qa-codex"', ["qa-codex"], "agk_project, role")):
        marker = f"timestamp(agk_marker{{{select}}})"
        assert rule.count(f"(topk by (agk_project, role) (1, ({marker} or max_over_time({marker}[6m:15s])) >= time() - 300)"
                          " >= bool 0)") == 1
        # without a newer launch of the role: the marker of the minute, for every role that the rule records
        assert re.findall(r'label_replace\(max by \(agk_project, stage, issue, launch\) \(agk_marker\), "role", "([^"]+)", "", ""\)',
                          rule) == roles
        assert rule.count("* on (agk_project, role) group_left (stage, issue, launch)") == 1
        # and without any marker the value as it is
        assert rule.count(f"or on ({key})\n") == (1 if rule is tokens else 2)
    assert set(re.findall(r'"role", "([^"]+)", "(?:|agent_name|query_source)"', tokens)) == set(ROLES)


def test_promtool_cases_of_late_values():
    text = (RULES / "agk_test.yaml").read_text()
    for case in ("late_engineer_tokens_after_the_marker_changed_to_qa",
                 "late_codex_tokens_and_seconds_after_the_issue_was_closed",
                 "tokens_and_seconds_without_a_recent_marker_of_the_role", "late_tokens_at_most_5_minutes",
                 "late_tokens_go_to_the_newest_of_two_launches", "boards_launches_and_now"):
        assert f"  - name: {case}\n" in text, case
