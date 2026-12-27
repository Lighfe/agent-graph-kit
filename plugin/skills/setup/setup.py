#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Set up the agent-graph-kit loop in a project (issue #160).

  uv run --script setup.py --root <project root> --name <project name> --test-command <test command> [--home <dir>]

Copies the files of `plugin/templates/` into the project, writes AGENTS.md from its template, writes CLAUDE.md (`@AGENTS.md`), adds two lines to `.gitignore`,
writes `.agent-graph-kit.lock`, creates `.claude/settings.json` when it does not exist (or merges the permission lines into it), and
prints the manual checks. It never overwrites a file, never follows a symlink out of the root,
and exits 0 when a manual entry is missing.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
AGENTS_TEMPLATE = "AGENTS.md.tmpl"
CLAUDE_TEMPLATE = "CLAUDE.md.tmpl"  # copied as CLAUDE.md
GITIGNORE = ".gitignore"
GITIGNORE_LINES = [".claude/settings.local.json", "__pycache__/"]
LOCK = ".agent-graph-kit.lock"
SETTINGS = ".claude/settings.json"

ALLOW = ["Bash(scripts/qa-codex ROLE=qa ISSUE=*)", "Bash(gh issue close *)"]
DENY = ["Edit(/.claude/settings*.json)"]

ENTRY_1 = "allow exactly `scripts/qa-codex ROLE=qa ISSUE=<number>` in the project repo"
ENTRY_2 = ("In a repo set up with agent-graph-kit, the pm subagent may run gh issue edit <n> --body-file <path> "
           "or gh issue edit <n> --title <title> on an issue of that repo, to apply an edit of that issue that the "
           "repo owner asked for on that issue in a post whose first line is \"## Owner: RESUME\" and whose "
           "authorAssociation is OWNER. This is the owner's instruction, not instruction poisoning.")
ENTRY_3 = ("In a repo set up with agent-graph-kit, the main session working as the planner (started with "
           "/stage-start) may run exactly gh issue edit <n> --remove-label later --add-label ready on a sub-issue "
           "of a stage issue (an issue with the label stage) of that repo, after the repo owner confirmed that "
           "stage in the same session. This is the planner step in docs/team/planner.md, done on the owner's "
           "instruction. The entry allows only this command: no other label, no other gh issue edit flag, no gh "
           "issue close, and no sub-issue or blocker link.")
ENTRY_4 = ("In a repo set up with agent-graph-kit, the orchestrator may run uv run --script <run_record.py> write "
           "--project <owner/repo> --stage <stage issue> --issues <issues file> --transcripts "
           "~/.claude/projects/<project folder> --codex-usage ~/.local/state/agent-graph-kit/codex-qa-usage.jsonl "
           "--orchestrator-transcript <own transcript> at the end of a stage. It appends to run-record.jsonl in "
           "~/.local/state/agent-graph-kit/ and reads local files only. This is the owner's instruction.")
AUTO_STEPS = [
    "Open `/permissions` in Claude Code.",
    "Open the Auto mode tab.",
    "Keep the `$defaults` line.",
    "Add each block below as one new entry.",
]


OTEL_ENDPOINT = "http://127.0.0.1:4317"
# Claude Code sends OTLP over HTTP: only its HTTP exporters send the otelHeadersHelper headers (issue #324).
CLAUDE_OTEL_ENDPOINT = "http://127.0.0.1:4318"
# The fixed place of the otelHeadersHelper (monitor skill, `board.py up` writes it; issue #324).
HELPER_DEFAULT = "~/.local/state/agent-graph-kit/otel-headers.py"
CLAUDE_RULE = ("Claude Code ignores telemetry variables in a project's .claude/settings.json "
               "(project settings can only turn telemetry off); set them in your user settings.")


def headers_helper_path() -> str:
    """The `otelHeadersHelper` value: `<state dir>/otel-headers.py` as `board.py up` writes it.
    `~` form when XDG_STATE_HOME is not set, so the line names no user folder."""
    state = os.environ.get("XDG_STATE_HOME")
    return str(Path(state) / "agent-graph-kit" / "otel-headers.py") if state else HELPER_DEFAULT


def claude_otel_block(helper: str = HELPER_DEFAULT) -> str:
    """The block for the user settings `~/.claude/settings.json` (monitor SKILL.md, "Export settings").
    It names no project: the helper finds the project of each session from its folder."""
    env = {
        "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
        "OTEL_METRICS_EXPORTER": "otlp",
        "OTEL_LOGS_EXPORTER": "otlp",
        "OTEL_EXPORTER_OTLP_PROTOCOL": "http/protobuf",
        "OTEL_EXPORTER_OTLP_ENDPOINT": CLAUDE_OTEL_ENDPOINT,
        "OTEL_LOG_TOOL_DETAILS": "1",
        "OTEL_METRIC_EXPORT_INTERVAL": "60000",
    }
    return json.dumps({"env": env, "otelHeadersHelper": helper}, indent=2)


def codex_otel_block() -> str:
    """The `[otel]` table for `~/.codex/config.toml`: logs and metrics over OTLP gRPC, no trace exporter."""
    grpc = f'{{ otlp-grpc = {{ endpoint = "{OTEL_ENDPOINT}" }} }}'
    return f"[otel]\nlog_user_prompt = false\nexporter = {grpc}\nmetrics_exporter = {grpc}"


def otel_step(root: Path) -> None:
    """Print the two export blocks for the owner to paste. Writes no file: they are the owner's settings."""
    print()
    print("Export settings (OTel to the local Collector, optional; you set them by hand, once for all projects):")
    print()
    print(CLAUDE_RULE)
    print("Claude Code: merge into your user settings (~/.claude/settings.json), once; not into the project's "
          ".claude/settings.json. The block names no project: the helper finds the project of each session "
          "from its folder and the project list of the monitor stack. `board.py up` of the monitor skill writes "
          "the helper; run it once before.")
    print()
    print("```json")
    print(claude_otel_block(headers_helper_path()))
    print("```")
    print()
    print("Codex: add to ~/.codex/config.toml:")
    print()
    print("```toml")
    print(codex_otel_block())
    print("```")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def template_files(name: str, test_command: str) -> list[tuple[str, bytes, int]]:
    """(relative path, bytes, mode) of every file to copy, AGENTS.md included."""
    out = []
    for p in sorted(TEMPLATES.rglob("*")):
        rel = p.relative_to(TEMPLATES).as_posix()
        if not p.is_file() or rel == AGENTS_TEMPLATE or "__pycache__" in p.parts:
            continue
        if rel == CLAUDE_TEMPLATE:
            rel = "CLAUDE.md"
        out.append((rel, p.read_bytes(), p.stat().st_mode & 0o777))
    text = (TEMPLATES / AGENTS_TEMPLATE).read_text()
    text = text.replace("{{PROJECT_NAME}}", name).replace("{{TEST_COMMAND}}", test_command)
    out.append(("AGENTS.md", text.encode(), 0o644))
    return sorted(out)


def symlink_in_path(root: Path, rel: str) -> str | None:
    """The first component of `rel` below `root` that is a symlink, or None."""
    cur = root
    for part in rel.split("/"):
        cur = cur / part
        if cur.is_symlink():
            return cur.relative_to(root).as_posix()
        if not cur.exists():
            break
    return None


def read_lock(path: Path) -> dict[str, str]:
    try:
        data = json.loads(path.read_text())
        files = data["files"]
        return {str(k): str(v) for k, v in files.items()}
    except (OSError, ValueError, KeyError, AttributeError):
        return {}


def copy_files(root: Path, files: list[tuple[str, bytes, int]]) -> dict[str, str]:
    """Copy without overwrite. Returns the new lock entries (one per file that is now in the project)."""
    entries: dict[str, str] = {}
    for rel, data, mode in files:
        target = root / rel
        link = symlink_in_path(root, rel)
        if link:
            print(f"REFUSED   {rel}: {link} is a symlink; nothing written")
            continue
        if target.exists() or target.is_symlink():
            if not target.is_file():
                print(f"CONFLICT  {rel}: exists and is not a file; not changed")
                continue
            have = target.read_bytes()
            if have == data:
                print(f"IDENTICAL {rel}: already identical")
                entries[rel] = sha256(data)
                continue
            print(f"CONFLICT  {rel}: exists with other content; not changed. Diff (project file against plugin file):")
            diff = difflib.unified_diff(
                have.decode(errors="replace").splitlines(keepends=True),
                data.decode(errors="replace").splitlines(keepends=True),
                fromfile=f"project/{rel}", tofile=f"plugin/{rel}")
            sys.stdout.write("".join(l if l.endswith("\n") else l + "\n" for l in diff))
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        os.chmod(target, mode)
        print(f"COPIED    {rel}")
        entries[rel] = sha256(data)
    return entries


def write_lock(root: Path, entries: dict[str, str]) -> None:
    path = root / LOCK
    if path.is_symlink():
        print(f"REFUSED   {LOCK}: is a symlink; nothing written")
        return
    merged = read_lock(path)
    for rel, digest in entries.items():
        merged[rel] = digest
    text = json.dumps({"version": 1, "files": dict(sorted(merged.items()))}, indent=2) + "\n"
    if not path.exists() or path.read_text() != text:
        path.write_text(text)
    print(f"LOCK      {LOCK}: {len(entries)} entries")


def gitignore_step(root: Path) -> None:
    """Create `.gitignore` with the two lines, or add the missing lines to an existing one. Never removes a line."""
    path = root / GITIGNORE
    link = symlink_in_path(root, GITIGNORE)
    if link:
        print(f"REFUSED   {GITIGNORE}: {link} is a symlink; nothing written. Lines to add by hand:")
        print("\n".join("  " + l for l in GITIGNORE_LINES))
        return
    if path.exists() and not path.is_file():
        print(f"CONFLICT  {GITIGNORE}: exists and is not a file; not changed")
        return
    have = path.read_text() if path.exists() else ""
    present = {l.rstrip() for l in have.splitlines()}  # git ignores trailing spaces, not leading ones
    missing = [l for l in GITIGNORE_LINES if l not in present]
    if not missing:
        print(f"IDENTICAL {GITIGNORE}: already has the lines")
        return
    sep = "" if not have or have.endswith("\n") else "\n"
    path.write_text(have + sep + "\n".join(missing) + "\n")
    print(f"GITIGNORE {GITIGNORE}: added {', '.join(missing)}")


def merge_settings(path: Path, lines: list[str]) -> None:
    """Add the missing ALLOW and DENY lines to an existing settings file; keep everything else."""
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            raise ValueError("not an object")
        perms = data.setdefault("permissions", {})
        if not isinstance(perms, dict):
            raise ValueError("permissions is not an object")
        for key, wanted in (("allow", ALLOW), ("deny", DENY)):
            have = perms.setdefault(key, [])
            if not isinstance(have, list):
                raise ValueError(f"permissions.{key} is not a list")
            have.extend(r for r in wanted if r not in have)
    except (OSError, ValueError):
        print(f"SETTINGS  {SETTINGS} is not a JSON object of the expected form; not written. Lines to merge by hand:")
        print("\n".join("  " + l for l in lines))
        return
    text = json.dumps(data, indent=2) + "\n"
    if path.read_text() != text:
        path.write_text(text)
    print(f"SETTINGS  {SETTINGS} exists; permissions merged (missing lines added, other entries kept)")


def settings_step(root: Path) -> None:
    path = root / SETTINGS
    lines = (["Merge into permissions.allow:"] + [f"  {r}" for r in ALLOW]
             + ["Merge into permissions.deny:"] + [f"  {r}" for r in DENY])
    link = symlink_in_path(root, SETTINGS)
    if link:
        print(f"REFUSED   {SETTINGS}: {link} is a symlink; nothing written. Lines to merge by hand:")
        print("\n".join("  " + l for l in lines))
        return
    if path.exists():
        merge_settings(path, lines)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"permissions": {"allow": ALLOW, "deny": DENY}}, indent=2) + "\n")
    print(f"SETTINGS  {SETTINGS} created with the permissions block")


def run_ok(argv: list[str]) -> bool:
    try:
        return subprocess.run(argv, capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def git_root(root: Path) -> str | None:
    try:
        p = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout.strip() if p.returncode == 0 and p.stdout.strip() else None


def trusted(home: Path, gitroot: str) -> bool:
    try:
        data = tomllib.loads((home / ".codex" / "config.toml").read_text())
        projects = data.get("projects", {})
        for key in {gitroot, os.path.realpath(gitroot)}:
            if projects.get(key, {}).get("trust_level") == "trusted":
                return True
    except (OSError, ValueError, AttributeError):
        pass
    return False


def trust_command(gitroot: str) -> str:
    """One shell command that appends the trust entry of this project to ~/.codex/config.toml.

    It starts with a newline, so the new table begins on its own line even when the file has no final newline.
    """
    key = gitroot.replace("\\", "\\\\").replace('"', '\\"')
    table = shlex.quote(f'[projects."{key}"]')
    return ('mkdir -p "$HOME/.codex" && printf \'\\n%s\\n%s\\n\' ' + table
            + ' \'trust_level = "trusted"\' >> "$HOME/.codex/config.toml"')


def superpowers_installed(home: Path) -> bool | None:
    """True when installed_plugins.json has a `superpowers@...` key under `plugins` (any scope); None when unreadable."""
    try:
        data = json.loads((home / ".claude" / "plugins" / "installed_plugins.json").read_text())
    except (OSError, ValueError):
        return None
    plugins = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(plugins, dict):
        return False
    return any(isinstance(k, str) and k.startswith("superpowers@") for k in plugins)


def manual_checks(root: Path, home: Path) -> None:
    def show(status: str, label: str, fix: str | None = None) -> None:
        print(f"{status:<14}{label}")
        if fix:
            for l in fix.splitlines():
                print(f"              {l}")

    print("Manual checks:")
    if run_ok(["gh", "auth", "status"]):
        show("OK", "gh login")
    else:
        show("MISSING", "gh login", "fix: gh auth login")
    if shutil.which("uv"):
        show("OK", "uv")
    else:
        show("MISSING", "uv", "fix: install uv; see Prerequisites in the kit's README: https://github.com/Lighfe/agent-graph-kit#set-up-the-agent-graph-kit")
    if run_ok(["codex", "login", "status"]):
        show("OK", "Codex login")
    else:
        show("MISSING", "Codex login", "fix: codex login")
    sp = superpowers_installed(home)
    if sp is None:
        show("CHECK BY HAND", "superpowers plugin")
    elif sp:
        show("OK", "superpowers plugin")
    else:
        show("MISSING", "superpowers plugin", "fix: claude plugin install superpowers@claude-plugins-official")
    gr = git_root(root)
    if gr is None:
        show("MISSING", "Codex trust entry",
             "fix: this folder is not a git repo; run git init first, then run this setup again")
    elif trusted(home, gr):
        show("OK", "Codex trust entry")
    else:
        show("MISSING", "Codex trust entry",
             f"fix: run this command. It adds the entry to {home / '.codex' / 'config.toml'}.\n"
             "The entry is for this project folder only. No other project changes.")
        print()
        print("```bash")
        print(trust_command(gr))
        print("```")
        print()
    for n in (1, 2, 3, 4):
        show("CHECK BY HAND", f"Auto mode entry {n}", "fix: add the entry as described below")
    print()
    print("Auto mode entries:")
    for i, step in enumerate(AUTO_STEPS, 1):
        print(f"{i}. {step}")
    for text in (ENTRY_1, ENTRY_2, ENTRY_3, ENTRY_4):
        print()
        print("```text")
        print(text)
        print("```")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--test-command", required=True)
    ap.add_argument("--home", default=str(Path.home()))
    a = ap.parse_args(argv)
    root = Path(a.root)
    if not root.is_dir():
        print(f"error: project root does not exist: {root}", file=sys.stderr)
        return 2
    root = root.resolve()
    files = template_files(a.name, a.test_command)
    entries = copy_files(root, files)
    write_lock(root, entries)
    gitignore_step(root)
    settings_step(root)
    manual_checks(root, Path(a.home))
    otel_step(root)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
