# agent-orchestration-kit: design

Status: draft, waits for the owner's approval.

Marks used here: **Owner** is a decision the owner made in the design talk on 2026-12-31. **Call** is a choice made while writing, open to correction. The owner left the choice of the best technical approach to the writer.

## Intent

The owner gives one high-level goal and leaves. The kit breaks it into stages, runs the work in parallel, adapts when something fails, and shows how far the goal is. The owner may take part at any time and never has to.

The new kit is distilled from agent-graph-kit (agk) in several stages inside this repo (**Owner**). It is not a fresh start. The result is published to `Lighfe/agent-orchestration-kit`.

## Why

Measured on the 260 issues that agk finished (comment timestamps, 2026-12-31):

| Finding | Consequence |
|---|---|
| One agent at a time in 99.7% of 80 working hours | The kit runs tasks in parallel |
| With the same plans, parallel work gives at most about 1.7x, or 1.3x when tasks that touch the same file wait for each other | Plans must be cut so that tasks do not share files |
| Working time: engineer 51%, QA 34%, PM 11% | No separate grooming step for each task |
| 49 of 247 first QA verdicts were FAIL (20%) | The independent check stays |
| 36 pauses of more than 3 hours, about 2,090 hours in total, nights and days off included | A run must go on without the owner |
| All 74 unavailable Codex checks were usage limits | Limits are a normal state, not an error |

The two parallel numbers are estimates from past plans that were written for one worker.

## Goals

- One goal in, a working result out, with no required human step between them
- Independent tasks run at the same time
- The plan changes after each stage, based on what the stage showed
- One page shows the goal, its stages, what is left, and the decisions the kit made
- A run survives a closed session, a crash and a usage limit without losing finished work
- Every rule sits where it works best: in code, in a permission, in a hook or in an instruction (see "Where a rule lives")

## Non-goals

- An own user interface. Backlog.md is the interface (**Owner**: use existing open source)
- GitHub issues, in any role (**Owner**)
- An own scheduler or coordinator program (**Owner**: Claude Code workflows)
- Support for agents other than Claude Code and Codex
- Several users or several machines
- Moving old issues of agk or quack-rl to the new kit
- The Lovable frontend lane

## Anti-goals

The kit fails, even if it works technically, when:

- it stops at night to ask something that it could have decided
- the page looks nearly finished while the goal is far away
- rules pile up and nobody can say which failure each one prevents
- a hook blocks harmless work
- it is faster only because it checks less

## Approaches

| Approach | For | Against |
|---|---|---|
| 1. Slim down the agk loop: the main session starts several agents | Closest to today | The order of steps stays as text that the model must remember. This is how agk got a 306-line orchestrator file and 2,245 lines of hooks |
| **2. A workflow script runs each stage, the model plans between stages** | The order of steps is code. Claude Code has it built in, and a plugin can ship it | The docs do not describe how parallel changes are merged. The kit must build that |
| 3. An own coordinator program | Most control, best recovery | Rebuilds what exists, such as waiting for a usage limit |

The owner picked approach 2.

## How a run works

```
goal ──> plan ──> run one stage (workflow) ──> review ──> goal reached? ──yes──> report
           ^        build ─> check ─> close      │              │
           │        build ─> check ─> close      │              no
           └──────────── replan <────────────────┴──────────────┘
```

### 1. Goal to plan

The main session is the **lead**. From the goal it writes:

- the **finish checks**: 3 to 10 statements that a command or a look at the result can prove. They define "done"
- the stages. Only the next stage gets tasks. Later stages have a title and one sentence
- the tasks of the next stage: acceptance criteria, the files the task may change, and the tasks it depends on

Rules for the plan, kept from agk because they prevented real failures:

- Uncertain things come first. An unclear rule or an untested library is settled in the first stage that needs it
- A premise is checked before it becomes a criterion (read the code, run the one-line check)
- A criterion must be checkable from a clean checkout, with no access to the internet or to files that git ignores
- Two tasks that may run at the same time do not name the same file. Otherwise one depends on the other

The owner can put limits into the goal: a time, a number of stages, things not to touch, and "ask me before …".

### 2. One stage

A workflow script gets the tasks as input. For each task whose dependencies are merged:

1. **Build.** A builder works in its own git worktree, on its own branch that starts from the goal branch, and runs the tests that belong to the task
2. **Check.** A checker that did not build the task tests each criterion. Codex is the first choice. A fresh Claude agent takes over while Codex is at its limit
3. **Fix.** After a failed check, a builder gets the findings. After the second failed fix, the task ends as "not done" and the stage goes on without it and without the tasks that need it
4. **Close.** Checked branches are merged one at a time into the goal branch. The full test suite runs after each merge. When it fails, the merge is undone and the task goes back to "Fix"

**Web pages.** A criterion about a web page is checked in a real browser, with [agent-browser](https://github.com/vercel-labs/agent-browser) (**Call**; the owner is fine with it or with Claude's own browser). The reason: Codex is the first checker and cannot use Claude's browser. Each check gets its own session with no logins. When agent-browser does not run in the Codex sandbox, such criteria go to the Claude checker.

Facts about workflows that shape this ([docs](https://code.claude.com/docs/en/workflows.md), read on 2026-12-31):

- The script itself cannot read files or run commands. So every step with git or the board is one command of the kit's helper program, run by an agent
- A script cannot ask the user anything during a run. One stage is one run
- A run waits for a Claude usage limit by itself at most twice, only in an open terminal or Code tab session, and only when the limit resets within 24 hours

### 3. Review and replan

After the stage, the lead runs every finish check itself and records the result. Then it decides:

- all finish checks pass: write the report and stop
- otherwise: plan the next stage with what was learned. A task that ended as "not done" is cut differently, solved another way or dropped with a reason. It is not simply started again

The run also stops, with a report, when a limit from the goal is reached, or when two stages in a row bring no finish check forward.

### 4. Decide and log

**Owner:** the kit picks the most sensible answer, records it and goes on. There is one mode, no second one.

- Every decision is a record on the board: the question, the choice, the reason, the alternatives. Each task that builds on it is linked to it
- A new decision has the status "proposed", so it appears in the inbox of Backlog.md. Nothing waits for it (**Call**)
- When the owner rejects or replaces a decision, the lead sees it at the next stage boundary. It plans new tasks for exactly the linked work
- "Ask me before …" in the goal holds back only the tasks that need this answer

The kit does not spend money, publish anything, or delete anything outside the project, unless the goal names it. It logs such a step as "left for you" and goes on. Permission rules of Claude Code enforce this, not text alone.

A run works on its own branch, named after the goal. It does not push and does not merge into `main` unless the goal says so (**Call**).

## What the owner sees

Backlog.md, unchanged, started with one command:

| Idea | In Backlog.md |
|---|---|
| Goal | One top task. Its acceptance criteria are the finish checks, so it shows "3 of 7" |
| Stage | A milestone, with its percentage |
| Task | A task with criteria and dependencies |
| Decision | A decision record, linked from its tasks |
| Report | A document, rewritten after each stage: where things stand, what is left, what changed in the plan and why |

Rules for the board:

- A finish check is ticked only after the lead ran it. A percentage of tasks never counts as "goal reached"
- Only two places write to the board: the lead between stages, and the closing step of a task during a stage. The closing step merges the task, or records it as "not done" with the reason. It also records the decisions that the builder hands over with its result, and marks the tasks that can start next. Closing steps run one at a time, so there is never more than one writer. The reason: shared status across worktrees is still an open task in Backlog.md itself
- Builders and checkers never write to the board. They return their result to the stage script

## Recovery

The board and git hold the whole state. No step relies on the memory of a session or on the saved results of a workflow run.

After a crash or a closed session, one command reads the board: merged tasks stay done, every other task of the stage starts again from the goal branch. A builder branch that already passed its check is merged, not built again.

Codex limits: the helper program records the reset time that Codex names. Until then, checks go straight to the Claude checker.

## Parts

| Part | What it is | Comes from |
|---|---|---|
| Start and resume commands | Two skills | New, short |
| Lead instructions | One file: plan, review, replan, decide | Distilled from the planner, PM and orchestrator files |
| Builder instructions | One file | Distilled from the engineer file |
| Checker instructions | One file | Distilled from the QA file |
| Stage script | One workflow file | New. Replaces the orchestrator steps and the launch checks of the hooks |
| Hooks | Two small hooks | New. The way to test them comes from agk |
| Helper program | One command-line tool: merge, board, Codex check, resume, and the decision when and where a heavy command runs | The Codex part comes from `scripts/qa-codex` and `scripts/codex_exec.py`: sandbox, result schema, error classes, memory cap |

Dropped from agk: GitHub issues and comment markers, launch receipts, the four hooks of today (they guard comments and launches that no longer exist), the PM step for each task, the run record, the Grafana boards, the kit copies inside each project.

### Where a rule lives

There is no fixed limit on the number of lines or hooks (**Owner**). Instead, each rule goes to the first place in this list that can hold it:

1. **Stage script or helper program:** the order of steps, who may merge, how often a fix is tried
2. **Permission rule:** what no agent may do, such as push or publish
3. **Hook:** what must hold although a model decides, and what the first two cannot see
4. **Instruction:** judgment, such as how to cut a goal into tasks

The kit starts with these hooks (**Call**):

| Hook | What it does | Failure it prevents |
|---|---|---|
| Stop | The lead cannot end its turn while a finish check is open, no stage is running and no limit is reached | A run that ends silently after one stage |
| Session start, also after the context was shortened | Gives the lead the state of the run from the board | A lead that forgets the goal or plans finished work again |

Builders need no hook of their own: Claude Code already blocks an agent in its own worktree from editing the main checkout ([docs](https://code.claude.com/docs/en/worktrees.md)).

Rules for hooks, learned from agk:

- A hook looks at the state of the run (board, branch, folder). It does not guess from the text of a shell command. The guard of agk did that, and it blocked harmless read-only commands
- Every hook has a test with harmless actions that must pass
- The Stop hook has a limit on how often it may send the lead back in a row, so it can never trap a session

Each hook and each instruction names the failure it prevents. The review of each stage in this repo removes those that prevented nothing.

### Load limits

There is no fixed number of builders (**Owner**: "a bit more intelligence, not fixed rules"). Agents need little memory. The commands they start (tests, builds, browsers) fill the machine. So the kit decides at the moment a heavy command wants to start (**Call**):

- Every heavy command goes through one part of the helper program. It looks at the free memory, the load, and the memory that the running commands still need
- It learns: the highest memory use of a command is recorded, and the next run of the same command counts with it
- When there is no room, the command waits. When nothing else runs, it always starts, so nothing waits forever
- Each command runs under a memory cap, so one bad command cannot take the machine down
- The number of agents has only the ceiling that Claude Code sets from the number of CPUs (6 on the owner's machine). The kit keeps one of these places free for the closing step, so that finished work is merged before new work starts
- Only the closing step runs the full test suite, so it never runs twice at once

**Later: compute somewhere else** (**Owner**: plan for it). The same part of the helper is the only place that knows where a command runs. Another machine or a cloud container can be added there, with no change to the script or the agents. To keep that possible, a command from the start names only its folder and gives back only its exit code, its output and its memory use. The first version knows only the local machine. Moving whole agents, not only their commands, is a separate question for after stage 4.

## Stages in this repo

The kit is built in the folder `kit/` here and published from there (**Call**: the agk loop cannot check work in another repo). agk keeps working and is not changed.

1. **Prove the risky part.** A minimal stage script and helper on a throwaway project.
   Exit: three parallel tasks are built, checked and merged; a merge conflict and a failing test after a merge are handled; the run continues after a killed session; it runs in Auto mode with no prompt; heavy commands wait when the machine is full and nothing is killed; a builder cannot edit the main checkout; agent-browser opens a local page inside the Codex sandbox, or it is recorded that it does not. The behavior at a usage limit is tested with a simulated Codex limit and, when one happens, a real Claude limit.
   If parallel merging does not work reliably, the work stops here and the approach goes back to the owner.
2. **Distill the roles and connect the board.** The three instruction files, the Codex check without GitHub, Backlog.md as the only task store.
   Exit: one planned stage runs from the board, and the page shows its progress while it runs.
3. **Goals.** Finish checks, replanning, decision log, report, and the two hooks.
   Exit: a small goal is reached over at least two stages with no human step; one stage contains a planted failure that forces a new plan; one rejected decision leads to new tasks for exactly the linked work.
4. **Compare and publish.** One finished stage of quack-rl is built again from the commit before it (**Call**: it has real numbers to compare with). Then the kit is published, after the owner's yes.

Stages 1 and 2 are built with agk. Stage 3 is built with the new kit, when the exit of stage 2 is met (**Call**).

## How "10x faster" is measured

Stage 4 compares the same work on both kits, with the same acceptance criteria:

- time from start to finished, without owner pauses
- time from start to finished, with owner pauses
- number of owner steps
- tokens
- defects that an independent review finds in both results

10x is the target, not a promise. Usage limits may cap it: agents in parallel use up a plan's limit about as many times faster as there are agents.

## Known risks

| Risk | Answer |
|---|---|
| The docs do not describe worktrees or merging for workflows. The installed version (2.1.303) accepts `isolation: "worktree"` for an agent of a workflow; merging stays the kit's own part | Stage 1 tests exactly this |
| Auto mode does not count the text of a workflow script as a request of the user, so it may refuse an agent's action | Stage 1 lists the refused actions; the set-up adds narrow allow rules, which the owner approves |
| The desktop app needs Claude Code 2.1.319 or later for waiting at a limit; the installed command-line version is 2.1.303 | Run from the terminal, or update first |
| A run hits a Claude limit a third time, or a weekly limit | The resume command continues it from the board |
| Without the PM step, criteria may get worse | Stage 4 compares the rate of failed first checks with the 20% of agk |
| Backlog.md changes fast (version 2 is weeks old) | One pinned version; only the helper program calls it |

## Left to the builder

- Names of commands, files and the plugin
- The language of the helper program (Python with `uv`, as in agk, unless stage 1 shows a reason against it)
- The form of the data between the steps
