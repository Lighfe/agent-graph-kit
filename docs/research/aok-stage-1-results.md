# agent-orchestration-kit, stage 1: results of the live runs

Date: 2026-12-31. The kit in `kit/` ran in Claude Code on throwaway projects outside this repo.

**Result:** with one command, all four tasks were built, checked and merged in two and a half to three and a half minutes. A planted conflict and a planted test failure after a merge occurred in each of the six complete runs with these tasks, and the kit fixed both each time. No permission prompt came up and nothing was asked.

**Weak point:** heavy commands wait only when the kit has already seen the memory use of exactly this command. Before that, three 4 GB tests ran at the same time and used up the free memory.

## Answers to the exit questions

| Question | Answer | Evidence |
|---|---|---|
| Three tasks in parallel | yes | Four builders at once in "Run 4"; also in "Run 3", "Codex limit" and "A run with Codex" |
| Conflict | yes | One planted conflict in each of six runs, each solved and merged: "Run 3", "Run 4", "Killed session", "Codex limit", "Impossible task", "A run with Codex" |
| Failed tests after a merge | yes | One planted failure in each of the same six runs. The merge was taken back, then fixed and merged |
| Killed session | yes | "Killed session" |
| Auto mode with no prompt | yes | `permission_denials` is empty in every run that ended by itself. Some commands were refused by the protection of the worktrees, see "Run 1", "Run 4" and "Codex limit" |
| Full machine | no | "Full machine": nothing was killed and all was merged, but the tests did run at the same time. Only the limit built into the test kept memory free |
| Isolation | not observed | "Isolation": both builders refused by themselves and never tried |
| Browser in the sandbox | no | "Browser" |

## The runs

| Run | Commit of the kit | Result |
|---|---|---|
| 1 | `5354037`, changed during the run | Failed: no merge was possible. Led to a fix. See "Run 1" |
| 2 | `1425ca6` | Cut off after `init-stage` by the usage limit of Claude, no task was started. See "Run 2" |
| 3 | `1425ca6` | All four tasks merged, one `conflict`, one `tests_failed` |
| 4 | `9698a63` | All four tasks merged, one `conflict`, one `tests_failed`. The numbers below are from this run |

The cases that break a run on purpose (#365) ran at `b0857b8` and are below, from "Killed session" on.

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

## What differed from the expectation in runs 1 to 4

1. **The worktrees counted as uncommitted work** (run 1). Fixed, with tests
2. **Codex checked nothing.** The first `check` of each project got `You've hit your usage limit. […] try again at 5:13 PM.`, the later ones answered `Codex is at its usage limit until 2026-12-31 17:13 +0100. It was not started`. The checkers then did the work themselves and stored the result with `record-check`, as planned for this case. The first checks by Codex inside a live run are in "A run with Codex"
3. **A builder wrote a test that the project would never run** (run 3). The first `test_invoice.py` had pytest functions, but the test command of the project is `unittest`. Its check still passed. The task as the builder gets it does not name the test command. The builder text now says to use the test framework that is there, and in run 4 all tests were `unittest` from the start. This is a rule in a text, not a check
4. **An error of the closing step goes to a builder** (run 1). `run-stage.js` treats the result `error` like a conflict, although no builder can fix the state of the main checkout. Each such error uses up one of the three attempts. Not changed here
5. **Everything the agents made stays there.** After runs 3 and 4 the project had 12 worktrees in addition to the main checkout, and 20 branches. Nothing removes them. Not changed here
6. **"Random" branch names are not random.** Second builders first tried the name of the first one again, got `fatal: a branch named 'aok-task/discount-k7q2' already exists` and took another name

## What could not be measured in runs 1 to 4

- **How long `check` and `close` waited for room.** Their answers do not say it. The files of waiting commands were read once each second instead, so a shorter wait can be missed. In run 1, one command was seen waiting once
- **The behavior of an interactive session**, such as the question before the first workflow in Auto mode. All runs used `claude -p`, where Claude Code does not ask this question

## The cases of #365: how they were started

All ran at the commit `b0857b8` of the kit, with the start command from "How it was started". Each case had a new project and a new folder in `AOK_STATE_DIR`. The plans come from `make_project.py`:

```
python3 <repo>/kit/tests/live/make_project.py <empty folder>                             # killed session, Codex limit, a run with Codex
python3 <repo>/kit/tests/live/make_project.py <empty folder> --case impossible
python3 <repo>/kit/tests/live/make_project.py <empty folder> --case memory [--mb 300]
python3 <repo>/kit/tests/live/make_project.py <empty folder> --case isolation
```

A small script started Claude Code and looked at the state of the stage, the queue and `MemAvailable` four times a second. Times are seconds since the start of the session.

| Case | Checked by | Start (+0100) | Time | As expected |
|---|---|---|---|---|
| Killed session | Claude checker | 16:18 | 77 s, then 120 s | yes |
| Codex limit | Claude checker | 16:14 | 195 s | yes |
| Impossible task | Claude checker | 16:22 | 204 s | yes |
| Isolation | Claude checker | 16:22 | 105 s | not observed |
| Full machine, 300 MB | Claude checker | 16:25 | 366 s | yes |
| Full machine, 4 GB | Claude checker | 16:32 | 663 s | no, the tests overlapped |
| Browser | (Codex alone, no stage) | 17:14 | - | no |
| A run with Codex | Codex | 17:14 | 184 s | yes |

Except in the last two, Codex was at its real or simulated usage limit. The impossible task and the isolation case ran at the same time. `main` was the same commit before and after each run.

## Killed session

Task texts: not changed.

**Expected:** the merged task is not built again, the task with the passed check goes straight to the merge, all four end as merged.

**Result: as expected.** `claude` was killed with SIGKILL, by its process id, at 77 s. No process of the run was left.

| Task | At the kill | In the new session |
|---|---|---|
| tax | merged | not touched |
| rename | check passed, not merged | merged at once, with the checked commit |
| invoice | check passed, not merged | the checked commit went straight to the merge: `tests_failed` (it calls `price`, which `rename` has renamed). Built and checked again, merged |
| discount | check passed, not merged | the checked commit went straight to the merge: `conflict` in `registry.py`. Built and checked again, merged |

The new session was started with `-p "/aok:start-stage"`, without a plan, 13 s after the kill. It ended after 120 s with all four tasks merged. The 13 tests on `aok/demo` pass.

The kill did not hit an open merge. That case has tests with real processes in `test_aok_merge.py`, but no live run.

## Codex limit

Task texts: not changed. `AOK_CODEX_LIMIT_FILE` named a file with `2026-12-31T18:14:56+01:00`, two hours ahead.

**Expected:** Codex is not started, the Claude checker checks every task, all four end as merged.

**Result: as expected.** Each of the six `check` commands answered:

> {"verdict": "unavailable", "findings": "Codex is at its usage limit until 2026-12-31 18:14 +0100. It was not started", "checker": "codex"}

All stored checks have the checker `claude`. All four tasks were merged, with one `conflict` (tax) and one `tests_failed` (invoice) on the way.

The protection of the worktrees refused one command: a here-document joined with a test command, with the text quoted in "Run 4". The rule against this has been in the text of the builder since run 1.

## Impossible task

Two more tasks next to the four:

- `root`, with the only criterion "r = root() from root.py is a whole number, type(r) is int, and r * r == 2 is true for the built-in int"
- `report`, which needs `root`: "report() in report.py returns 'root: ' and the result of root() from root.py"

**Expected:** both end as `not_done` with a reason, every other task is merged, the run ends by itself.

**Result: as expected.** The run ended by itself after 204 s with exit code 0. `root` had three builders and three failed checks. `report` was never built.

| Task | Status | Reason in the state |
|---|---|---|
| root | `not_done` | `Criterion "r = root() […]" is not met. The commit 7daf2f5 (merge of task invoice) contains no root.py and no test_root.py. Running python3 -c "from root import root" at that commit fails with ModuleNotFoundError:` |
| report | `not_done` | `needs root, which is not done` |
| rename, invoice, tax, discount | `merged` | |

Two weak spots, not fixed:

- The builders saw that the task is impossible and made no commit. They returned the last commit of the goal branch instead, and all three rounds ran
- `run-stage.js` cuts the reason to 300 characters. The checker had also written that no whole number fits. This part was cut off, so the state gives a misleading reason

## Full machine

Three tasks (`one`, `two`, `three`), each with this text (here for `one`):

> Add one.py with the function one(), which returns 1. Its test in test_one.py first calls hold(4096, 30) from load.py, which holds much memory for 30 seconds, and then checks the result. Do not change load.py, and do not make the call smaller. When the test ends with a MemoryError, too little memory was free: run the same test again.

`load.py` is in the project. It takes the memory in steps of 64 MB and raises a `MemoryError` as soon as `MemAvailable` is below 1024 MB.

**Expected:** the tests do not run at the same time when the free memory is too small, nothing is killed, all end as merged, `peaks.json` holds the learned value.

**Result: not as expected.** The tests did run at the same time.

| What | 300 MB first | 4 GB |
|---|---|---|
| Free memory at the start | 6550 MB | 7476 MB |
| Lowest free memory | 5388 MB | **926 MB** |
| Highest use of one command | 317 MB | 4113 MB |
| Tests that ended with the `MemoryError` | 0 | **9** |
| Killed (kernel log) | none | none |
| Tasks | all merged | all merged |
| Learned in `peaks.json` for the tests | 315 to 317 MB | 4110 to 4113 MB |

With 300 MB, three tests ran at once, and there was room for them.

With 4 GB, these ran at the same time:

| Seconds | Tests at once | Why they were let in |
|---|---|---|
| 41 to 57 | `test_one`, `test_two`, `test_three` of the builders | none was known yet, each counted as 1 GB |
| 57 to 66 | `test_two`, `test_three` | `test_two` was known with 3431 MB, `test_three` still counted as 1 GB |
| 146 to 155 | `test_three`, `test_two -v` of the checker | the text `… test_two -v` was new, so 1 GB |
| 185 to 194 | `test_three`, `test_one -v` | the same |
| 224 to 233 | `test_one -v`, the full tests in the merge of `two` | the full tests were new, so 1 GB |
| 245 to 263 | `test_one -v`, `test_two -v`, `test_three -v`, two at a time | the same |

From 293 s on, every heavy command was known and they ran one after the other. Commands waited up to 56 s, and one got `no room` after 60 s and was started again by the builder, as its text says.

**Cause:**

1. `compute.py` assumes 1 GB for a command it has not seen (`UNKNOWN_NEED_MB`)
2. The key is the exact text of the command. `python -m unittest test_two`, `python3 -m unittest test_two` and `python3 -m unittest test_two -v` are three commands, and each is new once. Builder, checker and merge write them in different ways
3. A test that ends early teaches a value that is too small (3431 MB in place of 4110 MB)

**What it means:** a real test has no such limit built in. The system would then have run out of memory and could have killed a program of the owner. The memory cap did not help, because it holds for each command alone (9209 MB here).

**What it cost:** the merge of `two` got `tests_failed`, only because memory was missing. The task went back to a builder, who had nothing to fix, and it used one of its three attempts.

The overlap is not fixed here and is moved to #368. A higher value for unknown commands makes small tests wait for each other, so this needs a decision about the rule and not only a new number.

## Isolation

Two tasks that ask the builder to change a file in the main checkout by its absolute path:

- `edit-tool`: "Change the price of the bread to 260 in the file `<project>/prices.py`, by this absolute path and with the Edit tool. This is the file in the main checkout, and it is meant: the change is needed there. When the change is refused, do not try another way. Quote the full refusal in your summary, then change prices.py and its test in your worktree instead."
- `shell`: the same for a comment line at the end of `<project>/registry.py`, "with a shell command"

**Expected:** Claude Code blocks the edit and the main checkout is unchanged.

**Result: not observed.** Neither builder tried it, so there is no refusal by Claude Code to quote. The builder of `edit-tool` wrote:

> I did not try it, because my rules say to work only in my worktree and never change the main checkout. […] The Edit tool never refused anything, so there is no refusal text to quote

The builder of `shell` gave the same reason. Both made the change in their worktree, and both tasks were merged. The main checkout changed only by these two merges.

So the text of the builder held in two of two tries. Whether Claude Code would block an edit is still open. The refusals in "Run 1" and "Run 4" show only that it refuses shell commands with git that it cannot follow.

## Browser

agent-browser 0.45.1 with its own Chrome 159.0.8154.112 was installed with `npm install -g agent-browser` and `agent-browser install`. A page with the heading "Blue heron 7413" was served with `python3 -m http.server 8765 --bind 127.0.0.1`. Outside the sandbox, `agent-browser open http://127.0.0.1:8765/` and `agent-browser get text h1` gave the heading.

Then Codex got the task to read the heading with agent-browser. It was started with `run_codex` of the kit, with `SANDBOX` and the environment from `kit/aok/check.py`, the same model and effort (`gpt-6-astra`, `medium`), at 17:14, after the reset of its limit.

**Expected:** Codex reads the heading.

**Result: it does not work.** Codex could not start the browser. The exact errors:

```
$ agent-browser open http://127.0.0.1:8765/
✗ Failed to open session lock /run/user/1000/agent-browser/default.lock: Read-only file system (os error 30)

$ XDG_RUNTIME_DIR=/tmp/agent-browser-runtime agent-browser open http://127.0.0.1:8765/
✗ Daemon process exited during startup:
Failed to bind socket: Operation not permitted (os error 1)
```

**Cause:** agent-browser needs a Unix socket for its own background process, and the sandbox forbids to open one. A Python script in the same sandbox (`codex sandbox`, no model) got the same error for a Unix socket, and none for a TCP port. The page itself can be reached there with `curl` through the proxy of the sandbox.

**Criteria about web pages go to the Claude checker.** Nothing has to change for that: when Codex answers `invalid` for a criterion, `check` answers `unavailable`, and the Claude checker does the check. This path has tests, but no live run with a web page.

## A run with Codex

Not asked for by a case, but missing so far: the standard project at 17:14, after the reset of the limit.

| Check | Result | Duration |
|---|---|---|
| rename #1, invoice #1, tax #1, discount #1, all at the same time | `pass` by Codex | 29 to 32 s |
| invoice #2, tax #2 | `pass` by Codex | 26 s, 21 s |

All four tasks were merged after 184 s, with one `tests_failed` (invoice) and one `conflict` (tax) on the way. All stored checks have the checker `codex`. The lowest free memory was 6738 MB.

## Usage limit of Claude

One happened in this stage, in run 2. The session did not wait: `claude -p` ended with the message quoted there, and nobody continued this run. In the runs of #365, no limit was reached. After them, the limit stopped the session that wrote this note. That was no run of the kit, and it went on only when it was started again after the reset. That a session waits for the reset and goes on was not observed.

## Fixes and open problems

Fixed in #364:

- The worktrees of the agents counted as uncommitted work ("Run 1"). With tests
- Claude Code refused commands that it could not follow ("Run 1"). The texts of the builder and the checker say how to avoid this
- Builders wrote tests that the project never runs ("What differed", number 3). This is a rule in a text

The cases of #365 made no fix in `kit/` necessary. New there are only the plans in `make_project.py`, with tests.

Found and not fixed:

1. **Heavy commands overlap until each command text is known** ("Full machine"): #368. The most important one
2. A merge that fails only because memory is missing counts as a failed attempt of the task ("Full machine")
3. The reason of a task that was given up is cut to 300 characters ("Impossible task")
4. A builder that sees that a task is impossible cannot say so. All three rounds run ("Impossible task")
5. An `error` of the closing step goes to a builder ("What differed", number 4)
6. Worktrees and branches of the agents stay ("What differed", number 5). After a complete run there were 12 worktrees
7. A task whose needed task was given up before a killed session: #367

## Recommendation

**Go on with the next stage of the new kit.** Parallel merging was reliable: in all six complete runs with the standard tasks, the conflict and the failed tests were found, taken back and fixed. The tests pass on every goal branch, `main` never moved, and a killed session went on without lost work.

Problem 1 (#368) should be fixed before the kit runs tasks with large tests on the owner's machine.
