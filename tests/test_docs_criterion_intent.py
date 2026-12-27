"""Fact tests for the rules on the intent of a criterion and its hard details (issue #267).

They read the repo copies and the plugin copies of the PM and QA role files. No subprocess runs.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASES = [ROOT / "docs/team", ROOT / "plugin/templates/docs/team"]

both_copies = pytest.mark.parametrize("base", BASES, ids=["source", "plugin copy"])


def flat(text):
    return re.sub(r"\s+", " ", text)


def pm_text(base):
    return (base / "pm.md").read_text(encoding="utf-8")


def pm_rule(base):
    return flat(pm_text(base).split("\n## Intent and hard details\n", 1)[1].split("\n## ", 1)[0])


def qa_text(base):
    return (base / "qa-engineer.md").read_text(encoding="utf-8")


def qa_rule(base):
    return flat(qa_text(base).split("\nIntent and exact values. ", 1)[1].split("\nTest run. ", 1)[0])


@both_copies
def test_pm_states_the_intent_and_marks_examples_and_free_details(base):
    rule = pm_rule(base)
    assert "State what the result must achieve" in rule
    assert "Mark an example or a free detail as such" in rule


@both_copies
def test_pm_sets_a_hard_detail_only_when_the_intent_needs_it(base):
    rule = pm_rule(base)
    assert "Set a hard detail (for example a count, an exact wording or a format) only when the intent needs it" in rule
    assert "say which hits do not count" in rule
    assert "Ask `## Engineer: DONE` to state a fact only when the checkout does not show it" in rule


@both_copies
def test_pm_check_and_definition_of_done_name_the_rule(base):
    text = flat(pm_text(base))
    assert "each criterion checkable and without a needless hard detail" in text
    done = text.split("Definition of done:", 1)[1].split("When you finish", 1)[0]
    assert '"Intent and hard details" below' in done


@both_copies
def test_qa_judges_an_example_or_a_format_detail_by_the_intent(base):
    rule = qa_rule(base)
    assert "Judge an example or a format detail" in rule
    assert "by the intent of the criterion" in rule
    assert "Mark the criterion FAIL when the result misses that intent, also when it matches the example" in rule


@both_copies
def test_qa_takes_an_exact_value_as_written(base):
    rule = qa_rule(base)
    assert "An exact value that the criterion sets as a requirement" in rule
    assert "a limit, a file name or a command that must pass" in rule
    assert "counts as written" in rule


@both_copies
def test_qa_notes_a_harmless_difference_under_a_pass(base):
    rule = qa_rule(base)
    assert "mark it PASS and add a line `Note: <the difference>` to its evidence" in rule


@both_copies
def test_qa_still_fails_without_evidence_for_the_intent(base):
    assert "When you cannot show that the result meets the intent, it is no such difference" in qa_rule(base)
    assert "A criterion without enough evidence cannot pass" in flat(qa_text(base))


@both_copies
def test_qa_fail_verdict_names_intent_and_exact_values(base):
    assert ("FAIL if a single acceptance criterion fails: the code or document misses its intent "
            "or an exact value it requires") in flat(qa_text(base))
