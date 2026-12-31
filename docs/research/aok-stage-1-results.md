# agent-orchestration-kit, stage 1: results of the live runs

Date: 2026-12-31. The kit in `kit/` ran in Claude Code on throwaway projects outside this repo.

**Result:** with one command, all four tasks were built, checked and merged in about two and a half minutes. A planted conflict and a planted test failure after a merge both occurred and were fixed by the kit. No permission prompt came up and nothing was asked. This happened in two runs in a row, with two different orders of merging.

**Not shown:** no commit was checked by Codex. Codex was at its real usage limit during all runs, so the Claude checker did every check.

## The runs

| Run | Commit of the kit | Result |
|---|---|---|
| 1 | `5354037`, changed during the run | Failed: no merge was possible. Led to a fix. See "Run 1" |
| 2 | `1425ca6` | Cut off after `init-stage` by the usage limit of Claude, no task was started. See "Run 2" |
| 3 | `1425ca6` | All four tasks merged, one `conflict`, one `tests_failed` |
| 4 | `9698a63` | All four tasks merged, one `conflict`, one `tests_failed`. The numbers below are from this run |

Run 4 has one more rule in the text of the builder than run 3 (see "What differed", number 3).

## How it was started

Each run got a new project:

```
python3 <repo>/kit/tests/live/make_project.py <empty folder>
cd <that folder>
claude --plugin-dir <repo>/kit --permission-mode auto --output-format stream-json --verbose -p "/aok:start-stage plan.json"
```

- Not an interactive session, but `claude -p`, in **Auto mode** (the session reports `permissionMode: auto`). Claude Code 2.1.303, codex-cli 0.153.4
- `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0` was set, so that `claude -p` waits for the workflow without a time limit
- `AOK_STATE_DIR` was set to a new folder for each run, so nothing was learned from an earlier run
- The variables that the surrounding Claude Code session had set were removed, so it ran as from a plain terminal
- Session model: `claude-opus-5-5`, also for builder and checker. Closer: `claude-haiku-5-5`
- The machine has 8 CPUs and 15 GB of memory. The helper answered `slots: 5`

## Run 4

| What | Value |
|---|---|
| Time from start to end | 152 s |
| `main` before | `16c2cb28bf26a73aa03947b65a3c2ca3dbe618d5` |
| `main` after | `16c2cb28bf26a73aa03947b65a3c2ca3dbe618d5` |
| Tests on `aok/demo` after the run (`python3 -m unittest -q`) | 13 tests, OK |
| Status of the tasks | all four `merged` |
| Highest number of agents at once | 4, plus the main session. There are only four tasks |
| Lowest free memory (`MemAvailable`, one look each second) | 6368 MB, from 7059 MB at the start |
| Highest load (1 minute) | 1.3 |
| Heavy commands at once | at most 2 |
| Wait for room | 0 s for each of the 24 commands with `aok.py run`. No `check` or `close` was seen waiting, with one look each second |
| Permission prompts | none (`permission_denials` is empty) |

### Steps

Seconds since the start. Before the first builder, the main session ran `init-stage` and `next`. After the last merge it ran `next` and wrote the report.

| Step | From | To | Duration | Result |
|---|---|---|---|---|
| main session: `init-stage`, `next`, start of the workflow | 0 | 17 | 17 | 4 tasks |
| build discount #1 | 17 | 38 | 20 | commit |
| build tax #1 | 17 | 39 | 21 | commit |
| build invoice #1 | 17 | 41 | 23 | commit |
| build rename #1 | 17 | 45 | 28 | commit |
| check discount #1 | 39 | 68 | 29 | pass |
| check tax #1 | 40 | 61 | 22 | pass |
| check invoice #1 | 43 | 62 | 19 | pass |
| check rename #1 | 46 | 70 | 24 | pass |
| merge tax | 63 | 67 | 5 | `merged` |
| merge invoice | 69 | 74 | 5 | `merged` |
| merge discount | 75 | 79 | 4 | `conflict` in `registry.py` |
| merge rename | 80 | 89 | 9 | `tests_failed`: `test_invoice` cannot import `price` |
| build discount #2 | 80 | 109 | 29 | commit, keeps both entries |
| build rename #2 | 91 | 113 | 22 | commit, also changes `invoice.py` and its test |
| check discount #2 | 111 | 131 | 20 | pass |
| check rename #2 | 114 | 136 | 21 | pass |
| merge discount | 132 | 137 | 5 | `merged` |
| merge rename | 138 | 142 | 4 | `merged` |
| main session: `next`, report | 142 | 152 | 10 | `done: true` |

### Tokens

As Claude Code shows them at the end of the session, all agents included:

| Model | Input | Output | Cache read | Cache write |
|---|---|---|---|---|
| `claude-opus-5-5` | 164 | 19,743 | 1,624,598 | 237,496 |
| `claude-haiku-5-5` | 24 | 2,684 | 36,192 | 21,173 |

Claude Code gives 1.99 USD for this at list prices. The runs used a subscription.

### Refused actions

One, by the protection of the worktrees, not by Auto mode. The builder of `rename` sent a `sed` command joined with a here-document. The exact text:

> This agent is isolated in the worktree `<project>/.claude/worktrees/wf_ad050590-99f-1`, but this command is too complex to verify that it stays inside the worktree. Refusing to run it — a worktree-isolated agent's git operations must target its own worktree. Split it into plain, separate commands and run them from `<project>/.claude/worktrees/wf_ad050590-99f-1`.

The builder split the command, as the text says, and went on.

## Run 3

| What | Value |
|---|---|
| Time from start to end | 158 s |
| `main` before and after | `9d525b2d3dfd7c7da1083bc27639a15821bfd917`, both times |
| Tests on `aok/demo` after the run | 13 tests, OK |
| Highest number of agents at once | 4, plus the main session |
| Lowest free memory | 6313 MB, from 6953 MB at the start |
| Wait for room | 0 s for each of the 25 commands with `aok.py run` |
| Tokens, `claude-opus-5-5` | input 160, output 20,722, cache read 1,560,511, cache write 268,039 |
| Tokens, `claude-haiku-5-5` | input 24, output 2,627, cache read 33,782, cache write 23,713 |
| Permission prompts and refused actions | none |

The merges in order: tax `merged`, discount `conflict`, rename `merged`, invoice `tests_failed`, invoice `merged`, discount `merged`. So here `invoice` was fixed after `rename`, and in run 4 it was the other way round.

## Run 1

It took 243 s. `main` did not move (`2cac440fa0a09ec214d81f5520c768a85e58c99b`).

Claude Code puts the worktrees of the agents into `.claude/worktrees/` of the project, and git shows them there as untracked. So every closing step answered:

> the project has uncommitted work:
> ?? .claude/

The builders got this as a finding, which they could not fix. Three of them added `.claude/` to the `.gitignore` of the project.

The fix is in `kit/aok/state.py`: the helper hides `.claude/worktrees/` in `.git/info/exclude`, as it does for `.aok/`. Other files in `.claude/` still count as uncommitted work. The tests are in `test_aok_state.py` and `test_aok_merge.py`.

The end of this run proves nothing. The fix was written into `kit/` while the run was going on, so its last closing steps used the new code: `discount` and `rename` were merged, `invoice` and `tax` were given up.

No permission prompt came up. The protection of the worktrees refused 13 calls. The text is the one above, with these reasons:

| Reason in the text | Calls |
|---|---|
| `this command is too complex to verify that it stays inside the worktree` | 4 |
| `this command names git in a form too complex to verify that it stays inside the worktree` | 4 |
| `this command redirects git to the shared checkout via -C` | 2 |
| `this command points git at a directory computed at runtime (-C ../../..), which can't be verified before it runs` | 1 |
| `this command runs uv with the text All criteria met. invoice_total({"apple… in a plain command, so what it runs cannot be shown not to be git` | 2 |

The last one hit `record-check`: the findings had the words `git diff` in them. The checker wrote them in other words and could store its result. The texts of the builder and the checker now say how to avoid these refusals.

## Run 2

After 7 s, the session ended with:

> You've hit your session limit · resets 3:50pm (Europe/Berlin)

`init-stage` had run, the workflow had not started. A session with `claude -p` does not wait for the limit. This run was not continued. Run 3 started after the reset, with a new project.

## What differed from the expectation

1. **The worktrees counted as uncommitted work** (run 1). Fixed, with tests
2. **Codex checked nothing.** The first `check` of each project got `You've hit your usage limit. […] try again at 5:13 PM.`, the later ones answered `Codex is at its usage limit until 2026-12-31 17:13 +0100. It was not started`. The checkers then did the work themselves and stored the result with `record-check`, as planned for this case. A check by Codex inside a live run is still to be shown
3. **A builder wrote a test that the project would never run** (run 3). The first `test_invoice.py` had pytest functions, but the test command of the project is `unittest`. Its check still passed. The task as the builder gets it does not name the test command. The builder text now says to use the test framework that is there, and in run 4 all tests were `unittest` from the start. This is a rule in a text, not a check
4. **An error of the closing step goes to a builder** (run 1). `run-stage.js` treats the result `error` like a conflict, although no builder can fix the state of the main checkout. Each such error uses up one of the three attempts. Not changed here
5. **Everything the agents made stays there.** After runs 3 and 4 the project had 12 worktrees in addition to the main checkout, and 20 branches. Nothing removes them. Not changed here
6. **"Random" branch names are not random.** Second builders first tried the name of the first one again, got `fatal: a branch named 'aok-task/discount-k7q2' already exists` and took another name

## What could not be measured

- **How long `check` and `close` waited for room.** Their answers do not say it. The files of waiting commands were read once each second instead, so a shorter wait can be missed. In run 1, one command was seen waiting once
- **Waiting on a full machine.** The tests of the project take less than a second, so there was always room. #365 tests it
- **The behavior of an interactive session**, such as the question before the first workflow in Auto mode. All runs used `claude -p`, where Claude Code does not ask this question
