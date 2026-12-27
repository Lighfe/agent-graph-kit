"""Tests for the setup skill `plugin/skills/setup/setup.py` (issue #160). All data is synthetic."""

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

import build_plugin

ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / "plugin" / "skills" / "setup" / "setup.py"
TEMPLATES = ROOT / "plugin" / "templates"
README = (ROOT / "README.md").read_text()

COPIED = (["docs/process.md", "docs/task-template.md", "scripts/qa-codex"]
          + [p.relative_to(TEMPLATES).as_posix() for d in ("docs/team", "docs/checks")
             for p in sorted((TEMPLATES / d).rglob("*")) if p.is_file()])


def fake_bin(tmp_path, gh=True, uv=True, codex=True, git=True):
    """A folder with fake gh, uv and codex (exit 0), and the real git. gh and codex: flags choose exit 0 or 1."""
    b = tmp_path / "bin"
    b.mkdir(exist_ok=True)
    for name, ok in (("gh", gh), ("uv", uv), ("codex", codex)):
        if name == "uv" and not ok:
            continue
        if name != "uv" and ok is None:
            continue
        f = b / name
        f.write_text(f"#!/bin/sh\nexit {0 if ok else 1}\n")
        f.chmod(0o755)
    if git and not (b / "git").exists():
        (b / "git").symlink_to(shutil.which("git"))
    return b


def run(root, tmp_path, bin_dir=None, home=None, name="example-app", cmd="make test", root_arg=None, env=None):
    bin_dir = bin_dir or fake_bin(tmp_path)
    home = home or (tmp_path / "home")
    home.mkdir(exist_ok=True)
    env = {"PATH": str(bin_dir), "HOME": str(home), **(env or {})}
    return subprocess.run(
        [sys.executable, str(SETUP), "--root", str(root_arg or root), "--name", name, "--test-command", cmd,
         "--home", str(home)], capture_output=True, text=True, env=env, timeout=120)


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "project"
    p.mkdir()
    subprocess.run(["git", "init", "-q", str(p)], check=True)
    return p


@pytest.mark.integration
def test_fresh_directory_copies_every_file(project, tmp_path):
    r = run(project, tmp_path)
    assert r.returncode == 0, r.stderr
    assert "docs/team/orchestrator.md" in COPIED and "docs/checks/hook-activation.md" in COPIED
    for rel in COPIED:
        assert (project / rel).read_bytes() == (TEMPLATES / rel).read_bytes(), rel
    assert (project / "scripts/qa-codex").stat().st_mode & stat.S_IXUSR
    agents = (project / "AGENTS.md").read_text()
    assert agents.startswith("# example-app\n")
    assert "Test command: make test." in agents
    assert "\nStart commands: none yet" in agents
    assert "{{" not in agents and "}}" not in agents
    # the thin wrapper, not the launcher (issue #165): the launcher and its helpers stay in the plugin bin/
    assert (project / "scripts/qa-codex").read_text() == '#!/bin/sh\nexec qa-codex-launcher "$@"\n'
    assert not (project / "scripts/codex_exec.py").exists()
    assert not (project / "scripts/qa-result.schema.json").exists()


@pytest.mark.integration
def test_no_overwrite_reports_a_diff_and_keeps_the_entry_out(project, tmp_path):
    (project / "docs").mkdir()
    (project / "docs/process.md").write_bytes(b"my own process\n")
    (project / "docs/task-template.md").write_bytes((TEMPLATES / "docs/task-template.md").read_bytes())
    r = run(project, tmp_path)
    assert (project / "docs/process.md").read_bytes() == b"my own process\n"
    assert "docs/process.md" in r.stdout and "--- project/docs/process.md" in r.stdout
    assert "+++ plugin/docs/process.md" in r.stdout and "-my own process" in r.stdout
    files = json.loads((project / ".agent-graph-kit.lock").read_text())["files"]
    assert "docs/process.md" not in files
    assert "docs/task-template.md" in files
    assert "already identical" in r.stdout
    # the other files are still copied
    assert (project / "docs/team/pm.md").is_file() and (project / "AGENTS.md").is_file()


@pytest.mark.integration
def test_existing_lock_entry_stays_when_the_file_differs(project, tmp_path):
    run(project, tmp_path)
    (project / "docs/process.md").write_bytes(b"changed\n")
    before = json.loads((project / ".agent-graph-kit.lock").read_text())["files"]["docs/process.md"]
    run(project, tmp_path)
    after = json.loads((project / ".agent-graph-kit.lock").read_text())["files"]["docs/process.md"]
    assert before == after
    assert (project / "docs/process.md").read_bytes() == b"changed\n"


@pytest.mark.integration
def test_symlink_out_of_the_root_is_refused(project, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (project / "docs").symlink_to(outside)
    r = run(project, tmp_path)
    assert r.returncode == 0
    assert list(outside.iterdir()) == []
    assert "REFUSED" in r.stdout and "docs/process.md" in r.stdout
    files = json.loads((project / ".agent-graph-kit.lock").read_text())["files"]
    assert not any(k.startswith("docs/") for k in files)
    assert "scripts/qa-codex" in files


@pytest.mark.integration
def test_missing_root_is_an_error_and_writes_nothing(tmp_path):
    missing = tmp_path / "nope"
    r = run(missing, tmp_path)
    assert r.returncode != 0
    assert not missing.exists()


@pytest.mark.integration
def test_lock_file_matches_the_files_and_a_second_run_changes_nothing(project, tmp_path):
    import hashlib
    run(project, tmp_path)
    lock_text = (project / ".agent-graph-kit.lock").read_text()
    lock = json.loads(lock_text)
    assert lock["version"] == 1
    assert set(lock["files"]) == set(COPIED) | {"AGENTS.md", "CLAUDE.md"}
    for rel, digest in lock["files"].items():
        assert digest == hashlib.sha256((project / rel).read_bytes()).hexdigest(), rel
    snap = {p: p.read_bytes() for p in project.rglob("*") if p.is_file() and ".git" not in p.parts}
    r = run(project, tmp_path)
    assert r.returncode == 0
    assert {p: p.read_bytes() for p in project.rglob("*") if p.is_file() and ".git" not in p.parts} == snap
    assert (project / ".agent-graph-kit.lock").read_text() == lock_text


@pytest.mark.integration
def test_settings_file_is_created_with_the_permission_block(project, tmp_path):
    run(project, tmp_path)
    data = json.loads((project / ".claude/settings.json").read_text())
    assert data == {"permissions": {
        "allow": ["Bash(scripts/qa-codex ROLE=qa ISSUE=*)", "Bash(gh issue close *)"],
        "deny": ["Edit(/.claude/settings*.json)"]}}


ALLOW = ["Bash(scripts/qa-codex ROLE=qa ISSUE=*)", "Bash(gh issue close *)"]
DENY = ["Edit(/.claude/settings*.json)"]


def write_settings(project, text):
    (project / ".claude").mkdir(exist_ok=True)
    f = project / ".claude/settings.json"
    f.write_text(text)
    return f


@pytest.mark.integration
def test_existing_settings_with_only_enabled_plugins_gets_the_permissions(project, tmp_path):
    f = write_settings(project, json.dumps({"enabledPlugins": {"agk@x": True}, "model": "m"}))
    r = run(project, tmp_path)
    assert r.returncode == 0
    assert json.loads(f.read_text()) == {"enabledPlugins": {"agk@x": True}, "model": "m",
                                         "permissions": {"allow": ALLOW, "deny": DENY}}
    assert "permissions merged" in r.stdout
    assert "exists; not changed" not in r.stdout


@pytest.mark.integration
def test_existing_permissions_are_kept_in_order_without_duplicates(project, tmp_path):
    f = write_settings(project, json.dumps({"permissions": {
        "allow": ["Bash(ls)", ALLOW[1]], "ask": ["Bash(rm *)"], "defaultMode": "plan"}}))
    run(project, tmp_path)
    perms = json.loads(f.read_text())["permissions"]
    assert perms["allow"] == ["Bash(ls)", ALLOW[1], ALLOW[0]]
    assert perms["deny"] == DENY
    assert perms["ask"] == ["Bash(rm *)"] and perms["defaultMode"] == "plan"


@pytest.mark.integration
def test_second_run_on_merged_settings_changes_nothing(project, tmp_path):
    f = write_settings(project, json.dumps({"enabledPlugins": {"a": True}}))
    run(project, tmp_path)
    first = f.read_bytes()
    run(project, tmp_path)
    assert f.read_bytes() == first


@pytest.mark.integration
def test_invalid_json_settings_is_not_written_and_rules_are_printed(project, tmp_path):
    f = write_settings(project, "{not json")
    r = run(project, tmp_path)
    assert r.returncode == 0
    assert f.read_text() == "{not json"
    for rule in ALLOW + DENY:
        assert rule in r.stdout


@pytest.mark.integration
def test_symlinked_settings_is_not_written_and_rules_are_printed(project, tmp_path):
    (project / ".claude").mkdir()
    target = tmp_path / "elsewhere.json"
    target.write_text("{}")
    (project / ".claude/settings.json").symlink_to(target)
    r = run(project, tmp_path)
    assert target.read_text() == "{}"
    for rule in ALLOW + DENY:
        assert rule in r.stdout


def test_skill_and_readme_no_longer_tell_the_owner_to_merge_by_hand_for_an_existing_file():
    skill = (SETUP.parent / "SKILL.md").read_text()
    assert "already existed, the permission lines" not in skill
    assert "merges the missing" in skill and "merges the permission lines" in README


def status_line(out, label):
    return next(l for l in out.splitlines() if l.rstrip().endswith(label) and not l.startswith(" "))


@pytest.mark.integration
def test_manual_checks_all_ok(project, tmp_path):
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    root = os.path.realpath(project)
    (home / ".codex/config.toml").write_text(f'[projects."{root}"]\ntrust_level = "trusted"\n')
    r = run(project, tmp_path, home=home)
    assert r.returncode == 0
    for label in ("gh login", "uv", "Codex login", "Codex trust entry"):
        assert status_line(r.stdout, label).startswith("OK"), label


def trust_cmd(out):
    return out.split("```bash\n")[1].split("\n```")[0]


def run_trust_cmd(cmd, home):
    return subprocess.run(["sh", "-c", cmd], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"], "HOME": str(home)})


@pytest.mark.integration
def test_manual_checks_missing(project, tmp_path):
    b = fake_bin(tmp_path, gh=False, uv=False, codex=False)
    r = run(project, tmp_path, bin_dir=b)
    assert r.returncode == 0
    for label in ("gh login", "uv", "Codex login", "Codex trust entry"):
        assert status_line(r.stdout, label).startswith("MISSING"), label
    assert "gh auth login" in r.stdout
    assert "the kit's README" in r.stdout
    assert "https://github.com/Lighfe/agent-graph-kit#set-up-the-agent-graph-kit" in r.stdout
    assert "codex login" in r.stdout
    assert "```bash\n" in r.stdout and "project folder only" in r.stdout
    assert os.path.realpath(project) in trust_cmd(r.stdout)


@pytest.mark.integration
def test_codex_missing_program_is_missing(project, tmp_path):
    b = fake_bin(tmp_path)
    (b / "codex").unlink()
    r = run(project, tmp_path, bin_dir=b)
    assert status_line(r.stdout, "Codex login").startswith("MISSING")


@pytest.mark.integration
def test_trust_entry_for_other_path_or_level_is_missing(project, tmp_path):
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    (home / ".codex/config.toml").write_text('[projects."/somewhere/else"]\ntrust_level = "trusted"\n'
                                             f'[projects."{os.path.realpath(project)}"]\ntrust_level = "untrusted"\n')
    r = run(project, tmp_path, home=home)
    assert status_line(r.stdout, "Codex trust entry").startswith("MISSING")


@pytest.mark.integration
def test_trust_entry_without_a_git_repo_says_git_init(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    r = run(plain, tmp_path)
    assert r.returncode == 0
    assert status_line(r.stdout, "Codex trust entry").startswith("MISSING")
    assert "git init" in r.stdout


@pytest.mark.integration
def test_auto_mode_entries_are_always_check_by_hand(project, tmp_path):
    home = tmp_path / "home"
    r = run(project, tmp_path, home=home)
    for n in (1, 2, 3, 4):
        assert status_line(r.stdout, f"Auto mode entry {n}").startswith("CHECK BY HAND")
        assert "OK" not in status_line(r.stdout, f"Auto mode entry {n}")
    assert "scripts/qa-codex ROLE=qa ISSUE=<number>" in r.stdout


@pytest.mark.integration
def test_auto_mode_entries_print_as_four_paste_blocks(project, tmp_path):
    r = run(project, tmp_path)
    parts = r.stdout.split("```text\n")
    assert len(parts) == 5
    blocks = [p.split("```")[0].rstrip("\n") for p in parts[1:]]
    sys.path.insert(0, str(SETUP.parent))
    try:
        import setup as s
    finally:
        sys.path.pop(0)
    assert blocks == [s.ENTRY_1, s.ENTRY_2, s.ENTRY_3, s.ENTRY_4]
    for b in blocks:
        assert "\n" not in b and not b.startswith("Entry")
    steps = r.stdout.split("Auto mode entries:")[1].split("```text")[0]
    assert "1. Open `/permissions`" in steps and "$defaults" in steps and "4. Add each block" in steps
    assert setup_entry(1) == " ".join(s.ENTRY_1.split())


def setup_entry(n):
    """The entry text of README.md, in the set-up steps, as one line."""
    section = route_section()
    block = section.split(f"Entry {n} ")[1].split("```text\n")[1].split("```")[0]
    return " ".join(block.split())


def test_entries_in_the_script_equal_the_readme():
    sys.path.insert(0, str(SETUP.parent))
    try:
        import setup as s
    finally:
        sys.path.pop(0)
    assert " ".join(s.ENTRY_2.split()) == setup_entry(2)
    assert " ".join(s.ENTRY_3.split()) == setup_entry(3)
    assert "allow exactly `scripts/qa-codex ROLE=qa ISSUE=<number>` in the project repo" in README


def run_record_entry():
    """The run-record entry block of README.md (entry 4 of the set-up steps), as one line."""
    return setup_entry(4)


def test_entry_4_equals_the_readme_run_record_entry():
    sys.path.insert(0, str(SETUP.parent))
    try:
        import setup as s
    finally:
        sys.path.pop(0)
    assert run_record_entry().startswith("In a repo set up with agent-graph-kit, the orchestrator may run uv run")
    assert " ".join(s.ENTRY_4.split()) == run_record_entry()


def test_skill_and_readme_step_no_longer_say_three_entries():
    skill = (SETUP.parent / "SKILL.md").read_text()
    assert "three" not in skill.lower()
    step = README.split("   2. Add the ")[1].split("Auto mode entries")[0]
    assert "three" not in step and "four" in step


def test_skill_names_the_lovable_lane_as_optional():
    text = (ROOT / "plugin/skills/setup/SKILL.md").read_text()
    assert text.startswith("---\nname: setup\n")
    section = text.split("## Lovable lane")[1]
    assert "separate" in section and "optional" in section and "after setup" in section
    assert "works without it" in section


def test_templates_are_checked_by_the_build(monkeypatch, tmp_path):
    copy = tmp_path / "plugin"
    shutil.copytree(ROOT / "plugin", copy)
    monkeypatch.setattr(build_plugin, "PLUGIN", copy)
    assert build_plugin.differences() == []
    (copy / "templates/docs/process.md").write_text("changed\n")
    (copy / "templates/docs/team/stray.md").write_text("x\n")
    (copy / "templates/scripts/other.py").write_text("x\n")
    (copy / "templates/docs/checks/hook-activation.md").unlink()
    got = build_plugin.differences()
    assert "differs: plugin/templates/docs/process.md" in got
    assert "extra: plugin/templates/docs/team/stray.md" in got
    assert "extra: plugin/templates/scripts/other.py" in got
    assert "missing: plugin/templates/docs/checks/hook-activation.md" in got


GI_LINES = [".claude/settings.local.json", "__pycache__/"]


@pytest.mark.integration
def test_claude_md_is_written_and_listed_in_the_lock(project, tmp_path):
    run(project, tmp_path)
    assert (project / "CLAUDE.md").read_text() == "@AGENTS.md\n"
    assert (project / "CLAUDE.md").read_bytes() == (ROOT / "CLAUDE.md").read_bytes()
    assert "CLAUDE.md" in json.loads((project / ".agent-graph-kit.lock").read_text())["files"]


@pytest.mark.integration
def test_gitignore_is_created_with_the_two_lines(project, tmp_path):
    run(project, tmp_path)
    assert (project / ".gitignore").read_text().splitlines() == GI_LINES


@pytest.mark.integration
def test_second_run_changes_neither_claude_md_nor_gitignore(project, tmp_path):
    run(project, tmp_path)
    snap = ((project / "CLAUDE.md").read_bytes(), (project / ".gitignore").read_bytes())
    assert run(project, tmp_path).returncode == 0
    assert ((project / "CLAUDE.md").read_bytes(), (project / ".gitignore").read_bytes()) == snap


@pytest.mark.integration
def test_existing_claude_md_is_kept_and_a_diff_is_printed(project, tmp_path):
    (project / "CLAUDE.md").write_text("my own notes\n")
    r = run(project, tmp_path)
    assert (project / "CLAUDE.md").read_text() == "my own notes\n"
    assert "CONFLICT  CLAUDE.md" in r.stdout and "+@AGENTS.md" in r.stdout
    assert "CLAUDE.md" not in json.loads((project / ".agent-graph-kit.lock").read_text())["files"]


@pytest.mark.integration
def test_existing_gitignore_gets_only_the_missing_lines(project, tmp_path):
    (project / ".gitignore").write_text("node_modules/\n__pycache__/")
    run(project, tmp_path)
    assert (project / ".gitignore").read_text() == "node_modules/\n__pycache__/\n.claude/settings.local.json\n"
    (project / ".gitignore").write_text("a\n.claude/settings.local.json\n__pycache__/\n")
    run(project, tmp_path)
    assert (project / ".gitignore").read_text() == "a\n.claude/settings.local.json\n__pycache__/\n"


@pytest.mark.integration
def test_gitignore_line_with_leading_space_is_not_the_required_line(project, tmp_path):
    (project / ".gitignore").write_text(" __pycache__/\n" + GI_LINES[0] + "\n")
    run(project, tmp_path)
    assert (project / ".gitignore").read_text() == " __pycache__/\n" + GI_LINES[0] + "\n__pycache__/\n"


def route_section():
    return README.split("## Set-up the Agent Graph Kit")[1].split("\n## ")[0]


def test_route_readme_names_labels_and_closing_steps_and_skill_lists_the_files():
    route = route_section()
    for label in ("ready", "needs-owner", "later", "stage"):
        assert f"gh label create {label} " in route
    # order: trust dialog, plugin, setup, labels, push, hook check, Lovable, stage-start
    order = ["trust dialog", "claude plugin install agk@", "/agk:setup", "gh label create ready",
             "git push", "/agk:hook-activation-check", "Optional: set up the Lovable frontend lane",
             "Plan the first stage with `/stage-start`"]
    positions = [route.index(x) for x in order]
    assert positions == sorted(positions)
    assert "ignored" in route and "permissions.allow" in route
    skill = (ROOT / "plugin/skills/setup/SKILL.md").read_text().split("## What the script writes")[1]
    assert "`CLAUDE.md`" in skill and "`.gitignore`" in skill


def test_route_readme_has_a_runnable_repo_creation_and_no_kit_repo_lines():
    route = route_section()
    assert route.index("git init") < route.index("git commit") < route.index("gh repo create example-app")
    assert "git status" not in route and "main...origin/main" not in route
    assert "manual steps of" not in route and "## Install the kit as a plugin" not in README


@pytest.mark.integration
def test_skill_shows_the_same_steps_and_blocks_as_the_output(project, tmp_path):
    out = run(project, tmp_path).stdout
    skill = (SETUP.parent / "SKILL.md").read_text()
    sys.path.insert(0, str(SETUP.parent))
    try:
        import setup as s
    finally:
        sys.path.pop(0)
    for i, step in enumerate(s.AUTO_STEPS, 1):
        assert f"{i}. {step}" in skill
        assert f"{i}. {step}" in out
    for e in (s.ENTRY_1, s.ENTRY_2, s.ENTRY_3, s.ENTRY_4):
        assert f"```text\n{e}\n```" in skill


@pytest.mark.integration
def test_trust_command_makes_the_check_ok_and_toml_valid(project, tmp_path):
    import tomllib
    home = tmp_path / "home"
    r = run(project, tmp_path, home=home)
    assert not (home / ".codex").exists()  # setup itself writes nothing into home
    assert run_trust_cmd(trust_cmd(r.stdout), home).returncode == 0
    data = tomllib.loads((home / ".codex/config.toml").read_text())
    assert data["projects"][os.path.realpath(project)]["trust_level"] == "trusted"
    again = run(project, tmp_path, home=home)
    assert status_line(again.stdout, "Codex trust entry").startswith("OK")
    assert "```bash" not in again.stdout


@pytest.mark.integration
def test_trust_command_with_file_without_final_newline(project, tmp_path):
    import tomllib
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    old = '[projects."/somewhere/else"]\ntrust_level = "trusted"'
    (home / ".codex/config.toml").write_text(old)
    r = run(project, tmp_path, home=home)
    assert run_trust_cmd(trust_cmd(r.stdout), home).returncode == 0
    text = (home / ".codex/config.toml").read_text()
    assert text.startswith(old + "\n")
    data = tomllib.loads(text)
    assert data["projects"]["/somewhere/else"]["trust_level"] == "trusted"
    assert status_line(run(project, tmp_path, home=home).stdout, "Codex trust entry").startswith("OK")


@pytest.mark.parametrize("dirname", ["my project", "it's here", 'qu"ote'])
@pytest.mark.integration
def test_trust_command_with_odd_git_root(tmp_path, dirname):
    import tomllib
    proj = tmp_path / dirname
    proj.mkdir()
    subprocess.run(["git", "init", "-q", str(proj)], check=True)
    home = tmp_path / "home"
    r = run(proj, tmp_path, home=home)
    assert run_trust_cmd(trust_cmd(r.stdout), home).returncode == 0
    tomllib.loads((home / ".codex/config.toml").read_text())
    assert status_line(run(proj, tmp_path, home=home).stdout, "Codex trust entry").startswith("OK")


def test_skill_and_readme_describe_the_trust_command():
    skill = (SETUP.parent / "SKILL.md").read_text()
    assert "fenced block" in skill and "project folder only" in skill
    assert "prints one command" in README and "project folder only" in README
    assert "Codex trust entry" in route_section()


def test_route_readme_names_superpowers_the_owner_rule_and_the_channels():
    """Issue #330: the set-up section holds what "Project set-up reference" gave, and the channels."""
    route = route_section()
    prereq = route.split("### Prerequisites")[1].split("### Steps")[0]
    assert "claude plugin install superpowers@claude-plugins-official" in prereq
    assert "](docs/lovable-frontend-lane.md)" in prereq
    owner = [l for l in route.splitlines() if "owned by your GitHub user account" in l]
    assert len(owner) == 1
    assert "logged in as that user" in owner[0] and "`OWNER`" in owner[0]
    assert "claude plugin marketplace add Lighfe/agent-graph-kit#stable" in route
    dev = [l for l in route.splitlines() if "`dev` channel" in l]
    assert len(dev) == 1
    for k in ("`#dev`", "`agent-graph-kit-dev`", "`agk@agent-graph-kit-dev`"):
        assert k in dev[0]
    for n in (1, 2, 3, 4):
        assert setup_entry(n)


@pytest.mark.integration
def test_generated_agents_md_makes_no_false_claim_about_agents_or_skills_link(project, tmp_path):
    r = run(project, tmp_path)
    assert r.returncode == 0, r.stderr
    agents = (project / "AGENTS.md").read_text()
    assert ".claude/agents" not in agents
    assert "symlink" not in agents and ".claude/skills" not in agents
    assert "come from the agk plugin" in agents and "`docs/team/`" in agents


CLAUDE_KEYS = {
    "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
    "OTEL_METRICS_EXPORTER": "otlp",
    "OTEL_LOGS_EXPORTER": "otlp",
    "OTEL_EXPORTER_OTLP_PROTOCOL": "http/protobuf",
    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:4318",
    "OTEL_LOG_TOOL_DETAILS": "1",
    "OTEL_METRIC_EXPORT_INTERVAL": "60000",
}


def fence(stdout, lang):
    start = stdout.index(f"```{lang}\n") + len(lang) + 4
    return stdout[start:stdout.index("\n```", start)]


def gh_printing(tmp_path, text):
    b = fake_bin(tmp_path)
    (b / "gh").write_text(f"#!/bin/sh\n[ \"$1\" = repo ] && echo '{text}'\nexit 0\n")
    return b


@pytest.mark.integration
def test_setup_prints_otel_blocks(project, tmp_path):
    # issue #324: one user-level block for all projects; it names no project and no plugin path
    import tomllib
    r = run(project, tmp_path, bin_dir=gh_printing(tmp_path, "Synthetic/demo"))
    assert r.returncode == 0, r.stderr
    block = json.loads(fence(r.stdout, "json"))
    assert block["env"] == CLAUDE_KEYS
    assert block["otelHeadersHelper"] == "~/.local/state/agent-graph-kit/otel-headers.py"
    assert set(block) == {"env", "otelHeadersHelper"}
    otel = tomllib.loads(fence(r.stdout, "toml"))["otel"]
    grpc = {"otlp-grpc": {"endpoint": "http://127.0.0.1:4317"}}
    assert otel == {"log_user_prompt": False, "exporter": grpc, "metrics_exporter": grpc}
    assert "OTEL_LOG_USER_PROMPTS" not in r.stdout and "OTEL_RESOURCE_ATTRIBUTES" not in r.stdout
    assert "Synthetic/demo" not in fence(r.stdout, "json") and "agk.project" not in r.stdout
    assert "plugins/cache" not in r.stdout
    assert "OTEL" not in "".join(p.read_text() for p in project.rglob("*.json"))  # nothing is written for it


@pytest.mark.integration
def test_setup_names_the_user_settings_and_the_claude_code_rule(project, tmp_path):
    r = run(project, tmp_path, bin_dir=gh_printing(tmp_path, "Synthetic/demo"))
    text = r.stdout[r.stdout.index("Export settings"):]
    claude_part = text[:text.index("```json")]
    assert "merge into your user settings (~/.claude/settings.json), once" in claude_part
    assert "not into the project's .claude/settings.json" in claude_part
    assert "Claude Code ignores telemetry variables in a project's .claude/settings.json" in claude_part
    assert "can only turn telemetry off" in claude_part
    assert "board.py up" in claude_part
    # the old instruction is gone
    assert "settings file of this project" not in r.stdout
    assert "merge into the `env` of the" not in r.stdout


@pytest.mark.integration
def test_setup_same_output_without_owner_name(project, tmp_path):
    r = run(project, tmp_path, bin_dir=fake_bin(tmp_path, gh=False))
    assert r.returncode == 0, r.stderr
    assert json.loads(fence(r.stdout, "json"))["env"] == CLAUDE_KEYS
    assert "<owner/name>" not in r.stdout and "OTEL_LOG_USER_PROMPTS" not in r.stdout


@pytest.mark.integration
def test_setup_helper_path_follows_xdg_state_home(project, tmp_path):
    state = tmp_path / "xdg-state"
    r = run(project, tmp_path, env={"XDG_STATE_HOME": str(state)})
    helper = json.loads(fence(r.stdout, "json"))["otelHeadersHelper"]
    assert helper == str(state / "agent-graph-kit" / "otel-headers.py")


def test_monitor_skill_blocks_match_the_setup_output():
    import importlib.util
    spec = importlib.util.spec_from_file_location("agk_setup", SETUP)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    skill = (ROOT / "plugin/skills/monitor/SKILL.md").read_text()
    assert mod.claude_otel_block() in skill
    assert mod.CLAUDE_RULE in skill
    assert mod.codex_otel_block() in skill


def test_monitor_skill_export_settings_name_no_per_project_step():
    # issue #324, QA round 1: an older project export block must not become a step per project
    skill = (ROOT / "plugin/skills/monitor/SKILL.md").read_text()
    part = skill[skill.index("## Export settings"):skill.index("## ", skill.index("## Export settings") + 3)]
    assert "), remove it" not in part
    assert "the user block is the only place" not in part
    assert "is not a step" in part
    assert "no step per project" in part


def write_installed(home, text):
    f = home / ".claude" / "plugins" / "installed_plugins.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)


def test_superpowers_installed_four_cases(tmp_path):
    sys.path.insert(0, str(SETUP.parent))
    try:
        import setup as setup_mod
    finally:
        sys.path.pop(0)
    home = tmp_path / "h"
    home.mkdir()
    assert setup_mod.superpowers_installed(home) is None
    write_installed(home, "not json")
    assert setup_mod.superpowers_installed(home) is None
    write_installed(home, '{"plugins": {"agk@x": [{"scope": "user"}]}}')
    assert setup_mod.superpowers_installed(home) is False
    write_installed(home, '[1]')
    assert setup_mod.superpowers_installed(home) is False
    write_installed(home, '{"plugins": []}')
    assert setup_mod.superpowers_installed(home) is False
    write_installed(home, '{"plugins": {"superpowers@claude-plugins-official": [{"scope": "project"}]}}')
    assert setup_mod.superpowers_installed(home) is True


@pytest.mark.integration
def test_setup_prints_the_superpowers_line_in_each_case(project, tmp_path):
    home = tmp_path / "home"
    r = run(project, tmp_path, home=home)
    assert r.returncode == 0
    assert "CHECK BY HAND superpowers plugin" in r.stdout
    write_installed(home, '{"plugins": {}}')
    r = run(project, tmp_path, home=home)
    assert r.returncode == 0
    assert ("MISSING       superpowers plugin\n              fix: claude plugin install "
            "superpowers@claude-plugins-official\n") in r.stdout
    write_installed(home, '{"plugins": {"superpowers@claude-plugins-official": []}}')
    r = run(project, tmp_path, home=home)
    assert r.returncode == 0
    assert "OK            superpowers plugin\n" in r.stdout
    out = r.stdout
    assert out.index("Codex login") < out.index("superpowers plugin") < out.index("Codex trust entry")


def test_skill_names_the_superpowers_check():
    assert "superpowers" in (ROOT / "plugin/skills/setup/SKILL.md").read_text()
