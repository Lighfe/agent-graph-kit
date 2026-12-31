import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "workflows" / "run-stage.js"
HARNESS = Path(__file__).with_name("run_stage_harness.mjs")
NODE = shutil.which("node")

pytestmark = [pytest.mark.integration,
              pytest.mark.skipif(NODE is None, reason="`node` is missing: the stage script was not tested")]

HELPER, BRANCH = "uv run aok.py", "aok/demo"
DIED = {"throws": "died"}
NO_FINDINGS, NO_CHECK = "The check failed without findings.", "The check gave no result."


def failed(findings):
    return {"verdict": "fail", "findings": findings}


class Run:
    def __init__(self, out):
        self.result, self.calls, self.events, self.logs = out["result"], out["calls"], out["events"], out["logs"]

    def of(self, kind, task):
        """The numbers of the calls, in order."""
        return [n for n, call in enumerate(self.calls) if (call["kind"], call["task"]) == (kind, task)]

    def prompts(self, kind, task):
        return [self.calls[n]["prompt"] for n in self.of(kind, task)]

    def steps(self, task):
        return [call["kind"] for call in self.calls if call["task"] == task]

    def at(self, event, number):
        return self.events.index(f"{event} {number}")

    def most_at_once(self, spans):
        """Each span is (place of the first event, place of the last event)."""
        return max(sum(first <= moment <= last for first, last in spans) for moment in range(len(self.events)))

    def reasons(self):
        return {task["id"]: task["reason"] for task in self.result["not_done"]}


@pytest.fixture
def run_stage(plan):
    def call(*tasks, slots=5, replies=None):
        given = {"args": {"tasks": plan(*tasks)["tasks"], "goalBranch": BRANCH, "slots": slots, "helper": HELPER},
                 "replies": replies or {}}
        done = subprocess.run([NODE, str(HARNESS), str(SCRIPT)], input=json.dumps(given), capture_output=True,
                              text=True, timeout=60)
        assert done.returncode == 0, done.stderr
        return Run(json.loads(done.stdout))
    return call


def test_independent_tasks_run_together_within_the_slots(run_stage):
    ids = list("abcdefg")
    run = run_stage(*ids, slots=5)
    assert run.result == {"merged": ids, "not_done": []}
    in_work = [(run.at("start", run.of("build", i)[0]), run.at("end", run.of("close", i)[-1])) for i in ids]
    assert run.most_at_once(in_work) == 5
    closers = [(run.at("start", n), run.at("end", n)) for i in ids for n in run.of("close", i)]
    assert run.most_at_once(closers) == 1


def test_one_slot_is_enough(run_stage):
    run = run_stage({"id": "b", "depends_on": ["a"]}, "a", "c", slots=1)
    assert run.result == {"merged": ["b", "a", "c"], "not_done": []}


@pytest.mark.parametrize("order", ["ab", "ba"])
def test_a_task_waits_for_the_merge_of_the_task_it_needs(run_stage, order):
    tasks = {"a": "a", "b": {"id": "b", "depends_on": ["a"]}}
    run = run_stage(*(tasks[i] for i in order))
    assert run.result == {"merged": list(order), "not_done": []}
    assert run.at("start", run.of("build", "b")[0]) > run.at("end", run.of("close", "a")[0])


def test_each_agent_gets_its_place_and_its_command(run_stage):
    run = run_stage("a")
    build, check, close = (call["opts"] for call in run.calls)
    assert (build["agentType"], build["isolation"]) == ("aok:builder", "worktree")
    assert (check["agentType"], check["isolation"]) == ("aok:checker", "worktree")
    assert close["agentType"] == "aok:closer" and "isolation" not in close
    prompts = [call["prompt"] for call in run.calls]
    assert BRANCH in prompts[0] and "Earlier work" not in prompts[0] and "findings" not in prompts[0]
    assert f"{HELPER} check a sha0" in prompts[1]
    assert f"{HELPER} close a sha0" in prompts[2]


def test_the_next_build_gets_the_findings_of_a_failed_check(run_stage):
    run = run_stage("a", replies={"check a": [failed("the price is 3")]})
    assert run.result == {"merged": ["a"], "not_done": []}
    assert run.steps("a") == ["build", "check", "build", "check", "close"]
    again = run.prompts("build", "a")[1]
    assert "the price is 3" in again and "commit sha0" in again and BRANCH in again
    assert "close a sha2" in run.prompts("close", "a")[0]


@pytest.mark.parametrize("reply, words", [(failed(""), NO_FINDINGS), (failed(" \n"), NO_FINDINGS),
                                          (None, NO_CHECK), (DIED, NO_CHECK)])
def test_the_next_build_hears_of_a_check_without_findings(run_stage, reply, words):
    run = run_stage("a", replies={"check a": [reply]})
    assert run.result == {"merged": ["a"], "not_done": []}
    assert words in run.prompts("build", "a")[1]


@pytest.mark.parametrize("checks, reason", [([failed("one"), failed("two"), failed("three")], "three"),
                                            ([failed("")] * 3, NO_FINDINGS), ([None] * 3, NO_CHECK)])
def test_a_task_is_given_up_after_three_failed_checks(run_stage, checks, reason):
    run = run_stage("a", {"id": "b", "depends_on": ["a"]}, "c", replies={"check a": checks})
    needs = "needs a, which is not done"
    assert run.result == {"merged": ["c"], "not_done": [{"id": "a", "merged": False, "reason": reason},
                                                        {"id": "b", "merged": False, "reason": needs}]}
    assert run.steps("a") == ["build", "check"] * 3 + ["give-up"]
    assert run.steps("b") == ["give-up"]
    assert f'{HELPER} give-up a --reason "{reason}"' in run.prompts("give-up", "a")[0]
    assert f'{HELPER} give-up b --reason "{needs}"' in run.prompts("give-up", "b")[0]


@pytest.mark.parametrize("result", ["conflict", "tests_failed", "error"])
def test_a_failed_merge_leads_to_a_new_build(run_stage, result):
    run = run_stage("a", replies={"close a": [{"result": result, "detail": "in calc.py"}]})
    assert run.result == {"merged": ["a"], "not_done": []}
    assert run.steps("a") == ["build", "check", "close"] * 2
    again = run.prompts("build", "a")[1]
    assert f"{result}: in calc.py" in again and "commit sha0" in again


def test_failed_merges_and_failed_checks_share_the_limit(run_stage):
    run = run_stage("a", replies={"check a": [failed("x")], "close a": [{"result": "conflict", "detail": "y"}] * 2})
    assert run.steps("a") == ["build", "check", "build", "check", "close", "build", "check", "close", "give-up"]
    assert run.reasons() == {"a": "conflict: y"}


@pytest.mark.parametrize("reply", [None, DIED])
def test_a_builder_without_a_result_counts_as_a_build(run_stage, reply):
    run = run_stage("a", replies={"build a": [reply]})
    assert run.result == {"merged": ["a"], "not_done": []}
    assert run.steps("a") == ["build", "build", "check", "close"]
    run = run_stage("a", replies={"build a": [reply] * 3})
    assert run.steps("a") == ["build"] * 3 + ["give-up"]
    assert run.reasons() == {"a": "The last builder ended without a result."}


def test_a_builder_without_a_result_does_not_lose_the_findings(run_stage):
    first = {"branch": "x", "sha": "first", "summary": ""}
    run = run_stage("a", replies={"build a": [first, None], "check a": [failed("the price is 3")]})
    assert run.result == {"merged": ["a"], "not_done": []}
    second, third = run.prompts("build", "a")[1:]
    assert "the price is 3" in second and "commit first" in second and third == second


@pytest.mark.parametrize("reply", [None, DIED])
def test_a_closer_without_a_result_runs_once_more(run_stage, reply):
    run = run_stage("a", replies={"close a": [reply]})
    assert run.result == {"merged": ["a"], "not_done": []}
    assert run.steps("a") == ["build", "check", "close", "close"]
    first, second = run.prompts("close", "a")
    assert first == second
    run = run_stage("a", replies={"close a": [reply] * 2})
    assert run.steps("a") == ["build", "check", "close", "close", "build", "check", "close"]


@pytest.mark.parametrize("reply", [None, DIED])
def test_a_give_up_without_a_result_runs_once_more(run_stage, reply):
    run = run_stage("a", replies={"build a": [None] * 3, "give-up a": [reply]})
    first, second = run.prompts("give-up", "a")
    assert first == second and list(run.reasons()) == ["a"]


def test_a_checked_task_goes_straight_to_the_merge(run_stage):
    run = run_stage({"id": "a", "checked": {"sha": "old"}})
    assert run.result == {"merged": ["a"], "not_done": []}
    assert run.steps("a") == ["close"] and "close a old" in run.prompts("close", "a")[0]


def test_a_checked_task_that_does_not_merge_is_built_and_checked_again(run_stage):
    run = run_stage({"id": "a", "checked": {"sha": "old"}},
                    replies={"close a": [{"result": "conflict", "detail": "in calc.py"}]})
    assert run.result == {"merged": ["a"], "not_done": []}
    assert run.steps("a") == ["close", "build", "check", "close"]
    build = run.prompts("build", "a")[0]
    assert "commit old" in build and "conflict: in calc.py" in build


def test_a_needed_task_that_is_not_in_the_list_counts_as_merged(run_stage):
    assert run_stage({"id": "b", "depends_on": ["a"]}).result == {"merged": ["b"], "not_done": []}


def test_the_reason_is_safe_in_the_command_line(run_stage):
    findings = 'say "no" to `id` and $(id) \\ ' + "é" * 400
    run = run_stage("a", replies={"check a": [failed(findings)] * 3})
    command = run.prompts("give-up", "a")[0].splitlines()[-1]
    assert "`" not in command and "$" not in command
    quoted = command.removeprefix(f"{HELPER} give-up a --reason ")
    text = json.loads(quoted)
    assert text == findings[:300].replace("`", "").replace("$", "")
    # The shell gives the text to the helper as one argument.
    done = subprocess.run(["sh", "-c", f"printf '%s|' {quoted}"], capture_output=True, text=True)
    assert done.stdout == text + "|"
    assert run.reasons() == {"a": findings}


def test_the_script_begins_with_its_name():
    assert SCRIPT.read_text(encoding="utf-8").startswith("export const meta = { name: 'run-stage', description: '")
