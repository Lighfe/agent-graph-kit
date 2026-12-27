---
name: run-record
description: "Write the run record of a stage: one JSON line per Claude subagent launch and model, kept outside the repo. Use when the orchestrator ends a stage, or when the owner asks to record the cost of a stage's launches."
---

# Run record

This skill keeps the cost of every subagent launch after Claude Code deletes its transcripts. It reads local files only, calls no network, and writes no prompt, comment or output text.

## Steps

1. For each issue of the stage, save `gh issue view <n> --json number,comments,closedAt,labels` to one JSON file (one object, a list, or an object keyed by number).
2. Run the script from this skill's folder:

   ```bash
   uv run --script "${CLAUDE_SKILL_DIR}/run_record.py" write --project <owner/name> --stage <stage issue number> --issues <issues.json> --transcripts <transcript folder> [--codex-usage <codex-qa-usage.jsonl>] [--orchestrator-transcript <main-session transcript>] [--codex-runs <Codex stream folder>]
   ```

   `--project` must have the form `owner/name`. Any other form (for example only `name`) exits 2 and writes no line to any file: a second name would count as another project.

3. The script writes the Claude lines, the Codex QA lines (with `--codex-usage`) and one line per issue (time and escalations). It prints how many lines it wrote. Running it again adds no second line.

`write` also writes the step rows of the transcripts it reads (the launches of the `--issues` issues and the orchestrator transcript) with the extractor of the `monitor` skill, with stage `--stage` and no `gh` call. It also writes the Codex QA step rows (role `qa-codex`) of the `--issues` issues from the Codex event streams in `--codex-runs <folder>`; the default folder is `$CODEX_RUNS_DIR`, else `$XDG_STATE_HOME/agent-graph-kit/codex-runs`, else `~/.local/state/agent-graph-kit/codex-runs`. A missing folder gives no Codex step rows and no error. A failing step write prints a warning and does not change the run-record lines or the exit code.

The record file is `$RUN_RECORD_FILE`, else `$XDG_STATE_HOME/agent-graph-kit/run-record.jsonl`, else `~/.local/state/agent-graph-kit/run-record.jsonl`. Spec: `docs/specs/2026-10-21-run-record.md`.

To enter the percent of the session limit used at the start or end of a stage by hand: `uv run --script "${CLAUDE_SKILL_DIR}/run_record.py" limit --project <name> --stage <n> --point start|end --percent <0-100> --plan <text>`. It appends to `run-record-limits.jsonl` next to the record (`$RUN_RECORD_LIMITS_FILE` sets the whole path). `scripts/run_report.py --record <file> --limits <file>` prints the percent next to the weighted total; the weights are in `docs/run-weights.json`.

## Correct old `retry` values (one time)

Codex QA lines (role `qa-codex`) that were written before issue #275 of the kit have `retry` 0, also when they are a repeated QA launch. `write` does not correct them, because it skips an `id` that is in the file. This command does, for one project:

```bash
uv run --script "${CLAUDE_SKILL_DIR}/run_record.py" fix-retry --project <owner/name> --issues <issues.json>
```

`--issues` has the same form as for `write`; include every issue that has a Codex QA line. The command computes `retry` from the `## Launch: qa (...)` receipts at or before the `end` of the line. For each line with another value it appends a copy with the same `id` and the correct `retry`. It rewrites nothing: readers take the last line per `id`. A line whose issue is not in `--issues`, or that has no such receipt, keeps its value. The command prints how many lines it corrected and how many it left for that reason. A second run appends nothing. It is a repair by hand, not a step of the loop.
