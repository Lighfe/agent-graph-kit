# Sort of the QA return rounds, December 2026

Issue #267 asked why QA sends work back: because a criterion was read too literally, or because something was wrong. This file sorts the rounds that the retry case collector (`plugin/skills/monitor/cases.py`) found on 2026-12-27.

## Result

27 rounds: 19 real defect, 6 wording only, 2 unclear. All of them have the marker `## QA: FAIL`; the collector found no `## QA: INVALID` round.

| Stage | Rounds | Real defect | Wording only | Unclear |
|---|---|---|---|---|
| Stage 23 (stage issue #342) | 1 | 1 | 0 | 0 |
| Stage 22 (stage issue #332) | 6 | 2 | 2 | 2 |
| Stage 21 (stage issue #308) | 10 | 9 | 1 | 0 |
| Stage 20 (stage issue #288) | 4 | 3 | 1 | 0 |
| Stage 19 (stage issue #269) | 5 | 4 | 1 | 0 |
| Lighfe/quack-rl (only the round of #246) | 1 | 0 | 1 | 0 |
| Total | 27 | 19 | 6 | 2 |

The rounds have 41 failed criterion lines: 30 real defect, 8 wording only, 3 unclear.

What the wording-only lines have in common:

- a count or a format that the intent did not need (one sentence, two files, a list of 98 ids)
- a search or a file list whose extra hit had nothing to do with the intent
- a fact that DONE did not state, although QA saw it in the checkout

Two of the wording-only rounds (#327 round 3 and #286 round 3) also had lines that QA could not check (INVALID). Without the literal fail they would have been `## QA: UNVERIFIABLE` rounds, so a softer reading alone would not have saved them.

## How the lines were sorted

- Wording only: the result met the intent, and the fail came from a literal reading
- Real defect: the result missed something the intent needs
- Unclear: the QA comment and the fix do not settle it
- A round counts as real defect when one of its lines is a real defect, otherwise as unclear when one is unclear, otherwise as wording only
- A fact missing from `## Engineer: DONE` is wording only when the checkout showed QA the same fact. It is a real defect when only DONE could show it (for example a live result with Docker), because QA then has no evidence
- Lines that QA marked INVALID inside these rounds (7 lines) are not sorted

The kinds are the judgment of one engineer who read each QA comment and the next `## Engineer: DONE`. The round number is the one of the collector, which also counts other markers.

## Stage 23 (stage issue #342)

### #340, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/340#issuecomment-6930379737)

- Each fact in the spec matches the code - **real defect**. The spec said that the alert `Stuck launch` fires after 45 minutes. The rule also needs 45 minutes without tokens. The fix added this condition.

## Stage 22 (stage issue #332)

### #326, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/326#issuecomment-6894222819)

- Both workflow files have the test step before any tag or branch step - **unclear**. `release-stable` had no test step, but it refused a tag whose commit had no passed CI run, and another criterion of the issue asked only for that. So two criteria did not agree. The fix added the step and tests for its order.
- Each checklist step is one command or one click, then the exact expected output - **real defect**. Several steps only described success, so the owner could not compare the output, and some steps held several clicks. The fix gave the real output and split the clicks.

### #326, round 2: unclear

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/326#issuecomment-6894401940)

- Each checklist step is one command or one click, then the exact expected output - **unclear**. The last action asked the owner to send back a version he had written down one action earlier. It was easy to follow, but it had no exact output to compare. The fix removed the action.

### #327, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/327#issuecomment-6894792206)

- `Stuck launch` fires when a launch is open for 45 minutes and no tokens were counted - **real defect**. The query added the samples up, so +100 and -100 looked like no activity and the alert could fire on a working launch. The fix looks at each sample alone.

### #327, round 2: unclear

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/327#issuecomment-6897962811)

- The default limit is 23000000; DONE gives the measurement query and its top result again - **unclear**. The default was right and DONE gave the top value, but not the query it came from, so QA could not tell if it was the required measurement. The fix only repeated the query in the comment; no code changed.

### #327, round 3: wording only

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/327#issuecomment-6898102357)

- DONE says which way puts the limits into the alert file - **wording only**. QA itself found in the code and tests that `board.py` writes the values. Only the sentence in DONE was missing. The fix added the sentence; no code changed for it.

### #329, round 1: wording only

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/329#issuecomment-6898604867)

- No text still points to the removed README sections; two `grep` calls show hits only in named folders - **wording only**. The one extra hit was a test that asserts the old title is gone. QA wrote that it is not a stale reference. The fix split the string in the test into two parts.

## Stage 21 (stage issue #308)

### #309, round 2: wording only

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/309#issuecomment-6850341254)

- Grafana provisions two data sources, Prometheus and Loki ("two data source files") - **wording only**. Both data sources were there, in one file. The fix split the file into two; Grafana works the same.

### #309, round 3: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/309#issuecomment-6850496846)

- Exact image versions; DONE states each tag with its release date - **wording only**. The tags and dates were in `compose.yaml`, where QA saw them. The fix repeated them in DONE.
- The Collector drops data of other projects; DONE states the live result - **real defect**. DONE had no live result, and QA has no Docker to get one. The fix ran the check again and stated it.
- The logs pipeline deletes prompt text; DONE states the live result - **real defect**. The same: no live result. The fix stated it.
- Grafana login rules; DONE states the live result - **real defect**. The same: no live 401 and no data source health. The fix stated both.
- `board.py up` and `down` work; DONE states the live result - **real defect**. The same: no live start and stop. The fix stated both.
- DONE records the RAM of each container, together below 1 GB - **real defect**. DONE had no measurement. The fix measured and stated it.

### #313, round 3: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/313#issuecomment-6854080145)

- DONE gives the panel list, live query results and a screenshot - **real defect**. There was no live data and no screenshot, because the facts server was not reachable from the containers (fixed in #321). The next round ran the board live.

### #313, round 5: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/313#issuecomment-6854615582)

- Panels in order, with the described behaviour - **real defect**. Two bar charts showed "No numeric fields found" on the live stack, and one panel showed an error icon. The fix repaired the panels and data sources.

### #313, round 7: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/313#issuecomment-6855737627)

- Panels in this order, with the described behaviour - **real defect**. The hover showed no total and no launch details. The fix added both. One more part (narrow columns without a fixed width) was a contradiction in the criterion, which the PM settled.

### #314, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/314#issuecomment-6858053115)

- Nine panels in order; one bar per tool call in "Steps of the launch" - **real defect**. Two calls in one interval became one bar. The fix reads each event as its own log line.
- The step panels show only the events of the selected launch - **real defect**. The time window moved on each reload, so it could show another launch. The fix computes it from stored times.

### #319, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/319#issuecomment-6850864428)

- The files hold no password and no token - **real defect**. A log line was cut before the redaction, so the start of the password stayed in the file. The fix redacts first.

### #319, round 2: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/319#issuecomment-6851053023)

- The files hold no password and no token - **real defect**. The same leak in a second field. The fix sends every field through one path that redacts first.

### #324, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/324#issuecomment-6860022220)

- The export needs at most one user step and no step per project - **real defect**. The skill told users to remove an old block in each project. The fix showed that no such step is needed and removed the text.
- With the stack down, sessions start as before, measured with and without the export - **real defect**. The "without" run still had the export settings on, so the comparison showed nothing. The fix measured both sides again.

### #324, round 2: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/324#issuecomment-6860306282)

- One user step; DONE quotes the step in full - **wording only**. The full step was in the skill file, where QA could read it. DONE only summed it up. The fix quoted it.
- Live check: a session outside the repo adds no data; DONE shows both queries - **real defect**. DONE had no result for the session outside the repo, which is the point of the check. The fix ran and stated it.

## Stage 20 (stage issue #288)

### #279, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/279#issuecomment-6691213481)

- The test command passes - **real defect**. The plain command gave 1 failed test. The cause was stray files in `/tmp`, not the change, but the suite was red. The files were moved, and #298 later made the test robust.

### #282, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/282#issuecomment-6704776338)

- A last line without a newline is skipped - **real defect**. One input file was read past its last newline. The fix reads full lines only.
- `rebuild` gives the same rows as the incremental loads - **real defect**. `rebuild` gave zero cases instead of three. The fix made both read the same lines.
- A load error writes a failed row and exits non-zero - **real defect**. An unreadable file was reported as `ok`. The fix makes the load fail.

### #283, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/283#issuecomment-6705276446)

- At most 400 MB RAM together - **real defect**. The peak was 453 MiB. The fix brought it down to 352 MiB.

### #286, round 3: wording only

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/286#issuecomment-6707502728)

- `git diff --stat` of the task lists only the named files - **wording only**. The task touched only the named files. The extra file came from a commit of another issue in the same range. The PM reworded the criterion; no code changed.

## Stage 19 (stage issue #269)

### #255, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/255#issuecomment-6637272702)

- Each section names each faulty line of the run record - **real defect**. The file named only examples of the faulty `retry` lines and called correct values wrong. The fix listed the 24 faulty lines.
- Each finding that needs a change has a proposed follow-up - **real defect**. The wrong start time on 83 lines had no follow-up. The fix added it.

### #255, round 2: wording only

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/255#issuecomment-6637399423)

- Each section names each faulty line of the run record - **wording only**. The file said that all 98 issue lines have the fault, so no line was left open. The fix listed the 98 ids.

### #263, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/263#issuecomment-6637732074)

- The role comes from a user line that starts with the command tag - **real defect**. A tag in the middle of a sentence set a wrong role. The fix checks the start of the line.
- A transcript with a cut last line gives the rows of its full lines - **real defect**. A cut inside a UTF-8 character lost all rows. The fix decodes each line alone.

### #264, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/264#issuecomment-6638577999)

- The collector reads the edit times of each issue - **real defect**. It read only the first 100 edits. The fix reads every page.
- `failed_lines` holds the lines that start with `- [ ]` - **real defect**. An indented example line was taken as a failed line. The fix keeps the indent.

### #265, round 1: real defect

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/agent-graph-kit/issues/265#issuecomment-6638963483)

- Drill-down from a launch to its steps - **real defect**. A Codex launch showed no steps, because two times that differ were compared. The fix joins them by the attempt start.

## Lighfe/quack-rl

### #246, round 1: wording only

`## QA: FAIL`, [QA comment](https://github.com/Lighfe/quack-rl/issues/246#issuecomment-6466409741)

- `event_text` returns one plain sentence per event kind, for example … - **wording only**. The line "Game over: p1 wins. Points: p1 50, p2 0." is two sentences. It is readable and has no internal names. The fix joined them into one sentence.
