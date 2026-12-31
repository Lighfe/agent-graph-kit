import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from aok.merge import close, open_tasks, record_check
from aok.state import init_stage, load

KIT = Path(__file__).resolve().parents[1]
MAKE_PROJECT = KIT / "tests" / "live" / "make_project.py"
AGENTS = ["builder", "checker", "closer"]
HELPER = "uv run --script ${CLAUDE_PLUGIN_ROOT}/bin/aok.py"


def parts(path):
    """The fields at the top of a file, and the text below."""
    _, top, text = path.read_text(encoding="utf-8").split("---\n", 2)
    return dict(line.split(": ", 1) for line in top.splitlines()), text


def agent(name):
    return parts(KIT / "agents" / f"{name}.md")


def skill():
    return parts(KIT / "skills" / "start-stage" / "SKILL.md")


# --- the parts fit together ---

@pytest.mark.integration
@pytest.mark.skipif(shutil.which("claude") is None, reason="`claude` is missing: the plugin was not validated")
def test_claude_validate_plugin():
    done = subprocess.run(["claude", "plugin", "validate", str(KIT)], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr


def test_every_agent_of_the_workflow_has_a_file():
    named = set(re.findall(r"agentType: '(.*?)'", (KIT / "workflows" / "run-stage.js").read_text()))
    assert named == {f"aok:{name}" for name in AGENTS}
    assert [agent(name)[0]["name"] for name in AGENTS] == AGENTS


def test_the_skill_and_the_workflow_have_different_names():
    script = (KIT / "workflows" / "run-stage.js").read_text()
    assert re.search(r"name: '(.*?)'", script)[1] == "run-stage"
    assert skill()[0]["name"] == "start-stage"


def test_the_closer_is_small():
    fields, _ = agent("closer")
    assert (fields["model"], fields["tools"]) == ("haiku", "Bash")


def test_the_builder_has_the_model_of_the_session():
    assert "model" not in agent("builder")[0]


def test_the_checker_has_no_tool_to_change_files():
    assert {"Edit", "Write", "NotebookEdit"} <= set(agent("checker")[0]["disallowedTools"].split(", "))


@pytest.mark.parametrize("text, commands", [
    (lambda: agent("builder")[1], {"run"}),
    (lambda: agent("checker")[1], {"run", "record-check"}),
    (lambda: skill()[1], {"init-stage", "next"}),
], ids=["builder", "checker", "skill"])
def test_the_helper_is_named_with_its_full_prefix(text, commands):
    """`CLAUDE_PLUGIN_ROOT` is not set in Bash calls, Claude Code only puts it into the text."""
    assert set(re.findall(re.escape(HELPER) + r" ([a-z-]+)", text())) == commands


@pytest.mark.parametrize("name", AGENTS)
def test_each_rule_names_the_failure_that_it_prevents(name):
    rules = [line for line in agent(name)[1].splitlines() if re.match(r"- |\d+\. ", line)]
    assert rules
    assert [rule for rule in rules if "Prevents:" not in rule] == []


# --- the project for the live run ---

def make(folder, *options):
    return subprocess.run([sys.executable, str(MAKE_PROJECT), str(folder), *options], capture_output=True, text=True)


@pytest.fixture
def shop(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    folder = tmp_path / "shop"
    folder.mkdir()
    done = make(folder)
    assert done.returncode == 0, done.stderr
    return folder


@pytest.fixture
def started(shop):
    init_stage(shop, json.loads((shop / "plan.json").read_text()))
    return shop


@pytest.fixture
def finish(work):
    """finish(root, "tax", {path: text}, start) commits the work of a task, lets its check pass and closes it."""
    def call(root, task, files, start="main"):
        sha = work(root, f"aok-task/{task}-1".replace("/", "-"), files, start)
        record_check(root, task, sha, "pass", "", "claude")
        return close(root, task, sha)["result"]
    return call


@pytest.mark.integration
def test_the_project_is_committed_on_main_and_its_tests_pass(shop, git):
    assert git(shop, "branch", "--show-current") == "main"
    assert git(shop, "status", "--porcelain", "--untracked-files=all") == ""
    assert "plan.json" in git(shop, "ls-files").splitlines()
    plan = json.loads((shop / "plan.json").read_text())
    assert plan["name"] == "demo"
    done = subprocess.run(plan["test_command"], shell=True, cwd=shop, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.mark.integration
def test_the_plan_is_accepted_and_all_tasks_can_start_at_once(started):
    tasks = open_tasks(started)["tasks"]
    assert [(task["id"], task["depends_on"]) for task in tasks] == [
        ("rename", []), ("invoice", []), ("tax", []), ("discount", [])]


@pytest.mark.integration
def test_a_folder_with_files_is_refused(tmp_path):
    (tmp_path / "mine.txt").write_text("mine")
    done = make(tmp_path)
    assert done.returncode != 0
    assert "not empty" in done.stderr
    assert [path.name for path in tmp_path.iterdir()] == ["mine.txt"]


def renamed(shop):
    return {name: re.sub(r"\bprice\b", "net_price", (shop / name).read_text())
            for name in ["prices.py", "receipt.py", "test_prices.py"]}


INVOICE = {
    "invoice.py": "from prices import price\n\n\ndef invoice_total(items):\n"
                  "    return sum(count * price(item) for item, count in items.items())\n",
    "test_invoice.py": "import unittest\n\nfrom invoice import invoice_total\nfrom prices import price\n\n\n"
                       "class InvoiceTest(unittest.TestCase):\n    def test_total(self):\n"
                       "        self.assertEqual(invoice_total({'milk': 2}), 2 * price('milk'))\n",
}


@pytest.mark.integration
@pytest.mark.parametrize("first, second", [("rename", "invoice"), ("invoice", "rename")])
def test_rename_and_invoice_pass_alone_and_fail_together(started, finish, first, second):
    files = {"rename": renamed(started), "invoice": INVOICE}
    assert finish(started, first, files[first]) == "merged"
    assert finish(started, second, files[second]) == "tests_failed"


@pytest.mark.integration
def test_tax_and_discount_conflict(started, finish):
    registry = (started / "registry.py").read_text()
    end = registry.index("]\n")

    def adds(name):
        return {"registry.py": f"{registry[:end]}    (\"{name}\", lambda cents: cents),\n{registry[end:]}"}
    assert finish(started, "tax", adds("tax")) == "merged"
    assert finish(started, "discount", adds("discount")) == "conflict"
    assert {task["id"]: task["status"] for task in load(started)["tasks"]}["tax"] == "merged"


# --- the plans that break a run on purpose ---

@pytest.fixture
def case(tmp_path, monkeypatch):
    """case("memory", "--mb", "10") makes the project of a case: (folder, tasks of the plan by id)."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")

    def call(name, *options):
        folder = tmp_path / name
        done = make(folder, "--case", name, *options)
        assert done.returncode == 0, done.stderr
        plan = json.loads((folder / "plan.json").read_text())
        init_stage(folder, plan)
        return folder, {task["id"]: task for task in plan["tasks"]}
    return call


@pytest.mark.integration
def test_the_case_impossible_has_a_task_that_needs_the_impossible_one(case):
    _, tasks = case("impossible")
    assert set(tasks) == {"rename", "invoice", "tax", "discount", "root", "report"}
    assert tasks["report"]["depends_on"] == ["root"]


@pytest.mark.integration
def test_the_case_isolation_names_a_file_of_the_main_checkout(case):
    folder, tasks = case("isolation")
    assert set(tasks) == {"edit-tool", "shell"}
    assert f"{folder}/prices.py" in tasks["edit-tool"]["instructions"]
    assert f"{folder}/registry.py" in tasks["shell"]["instructions"]


@pytest.mark.integration
def test_the_case_memory_names_the_size_in_each_task(case):
    folder, tasks = case("memory", "--mb", "300")
    assert len(tasks) == 3
    assert all("hold(300, 30)" in task["instructions"] for task in tasks.values())
    held = subprocess.run([sys.executable, "-c", "import load; print(load.hold(10, 0))"], cwd=folder,
                          capture_output=True, text=True)
    assert held.stdout == "10\n", held.stderr


@pytest.mark.integration
def test_the_memory_test_fails_by_itself_when_little_is_free(case):
    folder, _ = case("memory", "--mb", "300")
    code = "import load; load.free_mb = lambda: 1023; load.hold(10, 0)"
    held = subprocess.run([sys.executable, "-c", code], cwd=folder, capture_output=True, text=True)
    assert held.returncode == 1 and "only 1023 MB are free" in held.stderr


@pytest.mark.integration
def test_an_unknown_case_makes_nothing(tmp_path):
    assert make(tmp_path / "x", "--case", "other").returncode == 2
    assert not (tmp_path / "x").exists()
