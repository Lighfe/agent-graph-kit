---
name: start-stage
description: Start a stage from a plan file, or go on with the open stage. Builds, checks and merges the tasks in parallel. Use when the user types /aok:start-stage, with or without a plan file.
argument-hint: "[plan.json]"
---

# Start a stage

Plan file: `$ARGUMENTS` (empty: go on with the open stage)

The helper prefix is `uv run --script ${CLAUDE_PLUGIN_ROOT}/bin/aok.py`. Each helper command prints one JSON object. When it is `{"error": ...}`, tell the user this error and stop: do not repair the project, and do not start the workflow. Give each helper command a Bash time limit of 600000 ms, because it may run the tests of the project.

Do the steps in order, in the folder of the project, and ask nothing in between.

1. Only with a plan file, run `uv run --script ${CLAUDE_PLUGIN_ROOT}/bin/aok.py init-stage <plan file>`. It makes the goal branch and the state of the stage.
2. Run `uv run --script ${CLAUDE_PLUGIN_ROOT}/bin/aok.py next`. When it answers `done: true`, no task is open: do not start the workflow, go to step 5.
3. Start the workflow `aok:run-stage` with the Workflow tool (`name`: `aok:run-stage`). Its `args` is a JSON object, not a text:
   - `tasks`: `tasks` from the answer, as it is, with every field
   - `slots`: `slots` from the answer
   - `goalBranch`: the value of `goal_branch` from the answer
   - `helper`: the helper prefix from above
4. The workflow runs in the background. Wait until it has ended. Do not work on the tasks yourself, and do not change files or branches in the meantime. Then run `next` again, as in step 2.
5. Report to the user: the goal branch, the merged tasks, and each task that is not merged with its reason. The result of the workflow has `merged` and `not_done`. The last answer of `next` has the tasks that are still open: `/aok:start-stage` without a file goes on with them. A task in `not_done` was given up: it is not started again and needs a new plan.
