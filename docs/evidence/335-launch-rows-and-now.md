# Evidence for issue #335: one row per launch in the launches tables, and "Now" that agrees with it

The QA sandbox has no Docker. The checks that need it were run by the engineer and are recorded here. QA reads this
file and does not repeat them.

- Checked commit: `9f13f20` (the rules, the boards and the tests)
- Commit before the change (the old rules): `38aeb26`
- Date: 2026-12-27
- Images: the pinned images of `compose.yaml`

After the checked commit only docs change, so this command prints nothing:

```
git diff --stat 9f13f20 HEAD -- plugin/skills/monitor/otel plugin/skills/monitor/grafana plugin/skills/monitor/facts.py tests
```

This file holds no e-mail, account, organization, user, session or agent id, and no command text or file path from the
events. The targets in (e) are of synthetic events.

## (a) `promtool test rules`: all cases pass

```
docker run --rm --network none -v "$PWD/plugin/skills/monitor/otel/rules":/r:ro --entrypoint promtool prom/prometheus:v3.15.0 test rules --junit=/dev/stdout /r/agk_test.yaml
```

Full output:

```
  SUCCESS

<testsuites><testsuite name="/r/agk_test.yaml" tests="28" failures="0" errors="0" skipped="0" timestamp="2026-12-27T18:53:31"><testcase name="tokens_go_to_marker_issue"></testcase><testcase name="active_subagent_with_marker"></testcase><testcase name="active_orchestrator_next_to_a_subagent"></testcase><testcase name="active_seconds_keep_their_launch"></testcase><testcase name="codex_cached_input_split"></testcase><testcase name="stage_level_without_issue"></testcase><testcase name="no_marker_keeps_data"></testcase><testcase name="active_no_marker_keeps_data"></testcase><testcase name="active_long_tool_call_in_full"></testcase><testcase name="active_first_value_and_quiet_minutes"></testcase><testcase name="active_restart_with_a_new_run"></testcase><testcase name="active_restart_with_a_new_run_and_a_higher_value"></testcase><testcase name="active_restart_in_the_same_series"></testcase><testcase name="active_pause_without_restart"></testcase><testcase name="active_codex_next_to_claude"></testcase><testcase name="active_codex_at_most_60"></testcase><testcase name="tokens_restart_lower_value_after_pause"></testcase><testcase name="tokens_restart_higher_value_after_pause"></testcase><testcase name="tokens_short_pause_is_no_restart"></testcase><testcase name="tokens_restart_fall_without_pause"></testcase><testcase name="codex_restart_after_pause"></testcase><testcase name="runaway_issue_sum_after_restarts"></testcase><testcase name="late_engineer_tokens_after_the_marker_changed_to_qa"></testcase><testcase name="late_codex_tokens_and_seconds_after_the_issue_was_closed"></testcase><testcase name="tokens_and_seconds_without_a_recent_marker_of_the_role"></testcase><testcase name="late_tokens_at_most_5_minutes"></testcase><testcase name="late_tokens_go_to_the_newest_of_two_launches"></testcase><testcase name="boards_launches_and_now"></testcase></testsuite></testsuites>EXIT: 0
```

With the old rules the new cases `late_engineer_tokens_after_the_marker_changed_to_qa`,
`late_codex_tokens_and_seconds_after_the_issue_was_closed`, `tokens_and_seconds_without_a_recent_marker_of_the_role`,
`late_tokens_at_most_5_minutes` and `late_tokens_go_to_the_newest_of_two_launches` failed. The case
`boards_launches_and_now` runs the queries of both tables and of "Now" as they are in the boards; the test
`test_board_queries_have_promtool_cases` checks that they are the same.

## (b) The new rules over the stored counters

The volume `agk-monitor_prometheus-data` was mounted read-only and copied while the stack was down. `promtool tsdb
create-blocks-from rules` computed the old and the new rules over the same stored counters and markers (2026-11-13 to
2026-12-27, one value per minute). `compare.py` compares the two results sample by sample.

A mixed row is a row (project, stage, issue, role, launch) of the role `pm`, `engineer`, `qa-codex` or `qa-claude`
whose launch name is of another role. The percentages are shares of the tokens of these four roles.

| | before | after |
|---|---|---|
| mixed rows | 32 | 12 |
| their tokens | 11 783 590 (11.9 %) | 2 325 204 (2.3 %) |
| tokens of the four roles | 98 981 392 | 98 981 392 |

Output of `compare.py`:

```
== agk:tokens:1m: 5099 samples before, 5099 after
sum per project, role, kind and model of each minute equal: True (5099 sums)
| project | role | before | after | equal |
|---|---|---|---|---|
| Lighfe/agent-graph-kit | engineer | 58680516 | 58680516 | yes |
| Lighfe/agent-graph-kit | orchestrator | 41392709 | 41392709 | yes |
| Lighfe/agent-graph-kit | other | 1580141 | 1580141 | yes |
| Lighfe/agent-graph-kit | planner | 2389488 | 2389488 | yes |
| Lighfe/agent-graph-kit | pm | 4849190 | 4849190 | yes |
| Lighfe/agent-graph-kit | qa-claude | 505500 | 505500 | yes |
| Lighfe/agent-graph-kit | qa-codex | 11689111 | 11689111 | yes |
| Lighfe/quack-rl | engineer | 13030196 | 13030196 | yes |
| Lighfe/quack-rl | orchestrator | 10708173 | 10708173 | yes |
| Lighfe/quack-rl | other | 3542919 | 3542919 | yes |
| Lighfe/quack-rl | pm | 2231430 | 2231430 | yes |
| Lighfe/quack-rl | qa-claude | 1451501 | 1451501 | yes |
| Lighfe/quack-rl | qa-codex | 6543948 | 6543948 | yes |
before: rows of the four roles 88 with 98981392; mixed rows 32 with 11783590 (11.9 %); without a launch 2 with 1726223
after: rows of the four roles 70 with 98981392; mixed rows 12 with 2325204 (2.3 %); without a launch 2 with 1726223
youngest last marker of the role at a value that is left: 5.1 minutes old
left, mixed: the marker of the role came at most 2 minutes later: 48 samples with 2325204 in 12 rows
    Lighfe/agent-graph-kit / 332 / 325 / engineer / pm-1
    Lighfe/agent-graph-kit / 332 / 326 / engineer / pm-1
    Lighfe/agent-graph-kit / 332 / 326 / engineer / qa-2
    Lighfe/agent-graph-kit / 332 / 327 / engineer / pm-1
    Lighfe/agent-graph-kit / 332 / 327 / engineer / qa-1
    Lighfe/agent-graph-kit / 332 / 327 / engineer / qa-2
    Lighfe/agent-graph-kit / 332 / 327 / pm / qa-3
    Lighfe/agent-graph-kit / 332 / 327 / pm / qa-4
    Lighfe/agent-graph-kit / 332 / 329 / engineer / qa-1
    Lighfe/agent-graph-kit / 332 / 330 / pm / qa-2
    Lighfe/agent-graph-kit / 332 / 331 / engineer / pm-1
    Lighfe/quack-rl / 335 / 331 / engineer / pm-1
left, without a launch: the marker of the role came at most 2 minutes later: 12 samples with 1726223 in 2 rows
    Lighfe/agent-graph-kit / - / - / engineer / -
    Lighfe/agent-graph-kit / 332 / - / pm / -

== agk:active_seconds:1m: 238 samples before, 238 after
sum per project, role, kind and model of each minute equal: True (238 sums)
| project | role | before | after | equal |
|---|---|---|---|---|
| Lighfe/agent-graph-kit | engineer | 7473 | 7473 | yes |
| Lighfe/agent-graph-kit | orchestrator | 2 | 2 | yes |
| Lighfe/agent-graph-kit | qa-codex | -381 | -381 | yes |
| Lighfe/quack-rl | qa-codex | -415 | -415 | yes |
before: rows of the four roles 22 with 6677; mixed rows 0 with 0 (0.0 %); without a launch 1 with 4169
after: rows of the four roles 22 with 6677; mixed rows 0 with 0 (0.0 %); without a launch 1 with 4169
youngest last marker of the role at a value that is left: 0.2 minutes old
left, without a launch: the marker of the role came at most 2 minutes later: 31 samples with 4169 in 1 rows
    Lighfe/agent-graph-kit / - / - / engineer / -
```

- The sum per project, role, kind and model of each single minute is the same, so no token is lost or counted twice
- The mixed rows that are left are the first tokens of a launch: they were recorded before the marker of the launch was
  there (it came at most 2 minutes later), and the last marker of the role was more than 5 minutes old. The issue wants
  such a value "recorded as today". The tables leave these rows out, the bar charts have the tokens
- "Without a launch": the same, while the marker named the orchestrator or there was no marker yet
- The Claude seconds without a launch come from the counter of `facts.py` (its labels), not from the join in the rules
- The Codex seconds have sums below 0. That is the restart fault of the Codex duration counters, issue #350. No Codex
  second in this data came late, so the promtool case is the check for them

The recorded series as they are stored (the old rules, also from before issue #343), output of `stored.py`. This is the
data that the tables have to clean:

```
agk:tokens:1m rows 150 fit 57 not 93 {'pm': 13, 'engineer': 24, 'other': 27, 'qa-codex': 25, 'qa-claude': 3, 'planner': 1}
  fit, not above 0: [('325', 'qa-codex', 'qa-1', '-234893'), ('326', 'qa-codex', 'qa-3', '-157630'), ('327', 'engineer', 'engineer-1', '-355370'), ('327', 'engineer', 'engineer-2', '-3739329'), ('327', 'engineer', 'engineer-3', '-427277'), ('327', 'engineer', 'engineer-4', '-3758767'), ('327', 'pm', 'pm-2', '-486235'), ('327', 'qa-codex', 'qa-2', '-175896'), ('328', 'engineer', 'engineer-1', '-1557968'), ('328', 'pm', 'pm-1', '-166751'), ('329', 'qa-codex', 'qa-1', '-164462'), ('331', 'engineer', 'engineer-1', '-4273523'), ('331', 'pm', 'pm-1', '-1025166'), ('331', 'pm', 'pm-1', '-468636'), ('331', 'qa-codex', 'qa-1', '-905842'), ('332', 'engineer', 'engineer-2', '-3250891'), ('332', 'pm', 'pm-1', '-98327'), ('334', 'engineer', 'engineer-1', '-476385'), ('337', 'engineer', 'engineer-2', '-154805'), ('338', 'pm', 'pm-1', '-251316')]
   {('Lighfe/agent-graph-kit', '308'): 3, ('Lighfe/agent-graph-kit', '332'): 34, ('Lighfe/agent-graph-kit', '348'): 4, ('Lighfe/quack-rl', '335'): 16}
agk:active_seconds:1m rows 111 fit 25 not 86 {'other': 61, 'qa-codex': 25}
  fit, not above 0: [('330', 'qa-codex', 'qa-2', '0'), ('332', 'qa-codex', 'qa-3', '0')]
   {('Lighfe/agent-graph-kit', '308'): 1, ('Lighfe/agent-graph-kit', '332'): 13, ('Lighfe/agent-graph-kit', '348'): 4, ('Lighfe/quack-rl', '335'): 7}
```

These numbers differ from "before" above, as they also hold `other` and `planner`, and values below 0 from before
issue #343, which the old rules of today no longer make. The tables keep such a launch (a sum below 0 is wrong old data,
but the launch is real) and leave out a row whose sum is 0.

## (c) The rendered tables

The recorded series in a copy of the stored data were replaced by the result of the new rules (`view.sh`), and an own
Grafana drew the boards of the checked commit on it. `tables.py` reads the rows from the browser page.

Launches of this stage: Lighfe/agent-graph-kit, stage 332

| issue | role | tokens | tokens above typical | active time | active time above typical | return | model | start |
|---|---|---|---|---|---|---|---|---|
| 331 | engineer | 191 K |  |  |  | 0 | claude-fable-5-2 | 18:37:53 |
| 331 | pm | 362 K |  |  |  | 0 | claude-opus-5-5 | 18:35:53 |
| 330 | qa-claude | 506 K |  |  |  | 1 | claude-opus-5-5 | 18:29:53 |
| 330 | qa-codex |  |  | -3.38 mins |  | 0 |  | 18:26:53 |
| 330 | engineer | 4.59 Mil |  |  |  | 0 | claude-fable-5-2 | 18:11:53 |
| 330 | pm | 1.15 Mil | ▲ |  |  | 0 | claude-opus-5-5 | 18:08:53 |
| 327 | qa-codex | 1.34 Mil | ▲ | -1.92 mins |  | 3 | gpt-6-astra | 18:03:53 |
| 327 | engineer | 2.39 Mil |  |  |  | 4 | claude-opus-5-5 | 17:54:53 |
| 327 | pm | 699 K | ▲ |  |  | 1 | claude-opus-5-5 | 17:52:53 |
| 329 | qa-codex | 884 K |  | -1.17 mins |  | 1 | gpt-6-astra | 17:48:53 |
| 329 | engineer | 265 K |  |  |  | 1 | claude-sonnet-5-5 | 17:44:53 |
| 329 | qa-codex | 856 K |  | 24.0 s |  | 0 | gpt-6-astra | 17:40:53 |
| 329 | engineer | 1.51 Mil |  |  |  | 0 | claude-sonnet-5-5 | 17:28:53 |
| 329 | pm | 320 K |  |  |  | 0 | claude-sonnet-5-5 | 17:27:53 |
| 328 | qa-codex | 1.03 Mil | ▲ | 30.2 s |  | 0 | gpt-6-astra | 17:21:53 |
| 328 | pm | 175 K |  |  |  | 0 | claude-sonnet-5-5 | 17:06:53 |
| 328 | engineer | 2.09 Mil |  |  |  | 0 | claude-opus-5-5 | 17:06:53 |
| 327 | qa-codex | 943 K |  | -1.36 mins |  | 2 | gpt-6-astra | 17:01:53 |
| 327 | engineer | 1.54 Mil |  |  |  | 3 | claude-opus-5-5 | 16:55:53 |
| 327 | qa-codex | 927 K |  | 54.7 s |  | 1 | gpt-6-astra | 16:50:53 |
| 327 | engineer | 700 K |  |  |  | 2 | claude-fable-5-2 | 16:42:53 |
| 327 | engineer | 1.07 Mil |  |  |  | 1 | claude-fable-5-2 | 13:10:53 |
| 327 | qa-codex | 1.12 Mil | ▲ | 3.46 s |  | 0 | gpt-6-astra | 13:05:53 |
| 327 | engineer | 4.60 Mil |  |  |  | 0 | claude-fable-5-2 | 12:50:53 |
| 327 | pm | 945 K | ▲ |  |  | 0 | claude-opus-5-5 | 12:46:53 |
| 326 | qa-codex | 858 K |  | -42.0 s |  | 2 | gpt-6-astra | 12:42:53 |
| 326 | engineer | 776 K |  |  |  | 2 | claude-opus-5-5 | 12:37:53 |
| 326 | qa-codex | 1.02 Mil | ▲ | -58.7 s |  | 1 | gpt-6-astra | 12:32:53 |
| 326 | engineer | 4.10 Mil |  |  |  | 1 | claude-opus-5-5 | 12:21:53 |
| 326 | qa-codex | 992 K | ▲ | -1.45 mins |  | 0 | gpt-6-astra | 12:17:53 |
| 326 | engineer | 3.70 Mil |  |  |  | 0 | claude-fable-5-2 | 12:01:53 |
| 326 | pm | 407 K | ▲ |  |  | 0 | claude-opus-5-5 | 11:58:53 |
| 325 | qa-codex | 743 K |  | 6.72 s |  | 0 | gpt-6-astra | 11:54:53 |
| 325 | engineer | 313 K |  |  |  | 0 | claude-sonnet-5-5 | 11:50:53 |

rows: 34; without issue, role or return: 0; launches with more than one row: 0

launches in the marker: 35; rows: 34; rows without a launch in the marker: []
launches without a row (issue, role, return, minutes of the marker): [('325', 'pm', '0', 0.5)]

So every row is a launch of the marker, and every launch of the marker has one row, except one: the marker of the PM
launch of issue 325 was there for 30 seconds only, and all its tokens were recorded before it, without a launch.
Active time is empty for the Claude launches, as they ran before issue #333. The values below 0 are issue #350.

"Launches of the issue", for the issues of the same stage:

Launches of the issue: Lighfe/agent-graph-kit, issue 325

| issue | role | tokens | active time | return | model | start |
|---|---|---|---|---|---|---|
| 325 | engineer | 313 K |  | 0 | claude-sonnet-5-5 | 11-15 11:49 |
| 325 | qa-codex | 743 K | 6.72 s | 0 | gpt-6-astra | 11-15 11:53 |

rows: 2; without issue, role or return: 0; launches with more than one row: 0

Launches of the issue: Lighfe/agent-graph-kit, issue 326

| issue | role | tokens | active time | return | model | start |
|---|---|---|---|---|---|---|
| 326 | pm | 407 K |  | 0 | claude-opus-5-5 | 11-15 11:57 |
| 326 | engineer | 3.70 Mil |  | 0 | claude-fable-5-2 | 11-15 12:00 |
| 326 | qa-codex | 992 K | -1.45 mins | 0 | gpt-6-astra | 11-15 12:16 |
| 326 | engineer | 4.10 Mil |  | 1 | claude-opus-5-5 | 11-15 12:20 |
| 326 | qa-codex | 1.02 Mil | -58.7 s | 1 | gpt-6-astra | 11-15 12:31 |
| 326 | engineer | 776 K |  | 2 | claude-opus-5-5 | 11-15 12:36 |
| 326 | qa-codex | 858 K | -42.0 s | 2 | gpt-6-astra | 11-15 12:41 |

rows: 7; without issue, role or return: 0; launches with more than one row: 0

Launches of the issue: Lighfe/agent-graph-kit, issue 327

| issue | role | tokens | active time | return | model | start |
|---|---|---|---|---|---|---|
| 327 | pm | 945 K |  | 0 | claude-opus-5-5 | 11-15 12:45 |
| 327 | engineer | 4.60 Mil |  | 0 | claude-fable-5-2 | 11-15 12:49 |
| 327 | qa-codex | 1.12 Mil | 3.46 s | 0 | gpt-6-astra | 11-15 13:04 |
| 327 | engineer | 1.07 Mil |  | 1 | claude-fable-5-2 | 11-15 13:09 |
| 327 | engineer | 700 K |  | 2 | claude-fable-5-2 | 11-15 16:41 |
| 327 | qa-codex | 927 K | 54.7 s | 1 | gpt-6-astra | 11-15 16:49 |
| 327 | engineer | 1.54 Mil |  | 3 | claude-opus-5-5 | 11-15 16:54 |
| 327 | qa-codex | 943 K | -1.36 mins | 2 | gpt-6-astra | 11-15 17:00 |
| 327 | pm | 699 K |  | 1 | claude-opus-5-5 | 11-15 17:51 |
| 327 | engineer | 2.39 Mil |  | 4 | claude-opus-5-5 | 11-15 17:53 |
| 327 | qa-codex | 1.34 Mil | -1.92 mins | 3 | gpt-6-astra | 11-15 18:02 |

rows: 11; without issue, role or return: 0; launches with more than one row: 0

Launches of the issue: Lighfe/agent-graph-kit, issue 328

| issue | role | tokens | active time | return | model | start |
|---|---|---|---|---|---|---|
| 328 | pm | 175 K |  | 0 | claude-sonnet-5-5 | 11-15 17:05 |
| 328 | engineer | 2.09 Mil |  | 0 | claude-opus-5-5 | 11-15 17:05 |
| 328 | qa-codex | 1.03 Mil | 30.2 s | 0 | gpt-6-astra | 11-15 17:20 |

rows: 3; without issue, role or return: 0; launches with more than one row: 0

Launches of the issue: Lighfe/agent-graph-kit, issue 329

| issue | role | tokens | active time | return | model | start |
|---|---|---|---|---|---|---|
| 329 | pm | 320 K |  | 0 | claude-sonnet-5-5 | 11-15 17:26 |
| 329 | engineer | 1.51 Mil |  | 0 | claude-sonnet-5-5 | 11-15 17:27 |
| 329 | qa-codex | 856 K | 24.0 s | 0 | gpt-6-astra | 11-15 17:39 |
| 329 | engineer | 265 K |  | 1 | claude-sonnet-5-5 | 11-15 17:43 |
| 329 | qa-codex | 884 K | -1.17 mins | 1 | gpt-6-astra | 11-15 17:47 |

rows: 5; without issue, role or return: 0; launches with more than one row: 0

Launches of the issue: Lighfe/agent-graph-kit, issue 330

| issue | role | tokens | active time | return | model | start |
|---|---|---|---|---|---|---|
| 330 | pm | 1.15 Mil |  | 0 | claude-opus-5-5 | 11-15 18:07 |
| 330 | engineer | 4.59 Mil |  | 0 | claude-fable-5-2 | 11-15 18:10 |
| 330 | qa-codex |  | -3.38 mins | 0 |  | 11-15 18:25 |
| 330 | qa-claude | 506 K |  | 1 | claude-opus-5-5 | 11-15 18:28 |

rows: 4; without issue, role or return: 0; launches with more than one row: 0

Launches of the issue: Lighfe/agent-graph-kit, issue 331

| issue | role | tokens | return | model | start |
|---|---|---|---|---|---|
| 331 | pm | 362 K | 0 | claude-opus-5-5 | 11-15 18:34 |
| 331 | engineer | 191 K | 0 | claude-fable-5-2 | 11-15 18:36 |

rows: 2; without issue, role or return: 0; launches with more than one row: 0

A column has no header when no launch of the issue has a value for it (active time of issue 331).

"Now" and the running row at four times in the stored data, read from the same page (`now.py`):

```
Now: {'role': 'engineer', 'issue': '333', 'return': '2', 'active time': '15.6 mins', 'tokens': '2.45 Mil', 'since last step': '5.33 mins'} | target: no tile 
        row: {'role': 'engineer', 'issue': '333', 'return': '2', 'active time': '15.6 mins', 'tokens': '2.45 Mil'} | same as Now: True
Now: {'role': 'engineer', 'issue': '334', 'return': '0', 'active time': '26.5 mins', 'tokens': '5.61 Mil', 'since last step': '0 s', 'last tool': 'Read'} | target: 55 characters 
        row: {'role': 'engineer', 'issue': '334', 'return': '0', 'active time': '26.5 mins', 'tokens': '5.61 Mil'} | same as Now: True
Now: {'role': 'engineer', 'issue': '334', 'return': '0', 'active time': '38.6 mins', 'tokens': '6.35 Mil', 'since last step': '1 min', 'last tool': 'Bash'} | target: 100 characters 
        row: {'role': 'engineer', 'issue': '334', 'return': '0', 'active time': '38.6 mins', 'tokens': '6.35 Mil'} | same as Now: True
Now: {'role': 'orchestrator', 'tokens': '104 K', 'since last step': '2.18 hours', 'last tool': 'Bash'} | target: 37 characters 
        no running row
```

The first is a third attempt (return 2). It has no tool, as `agk_launch_agent` exists since issue #334. In the last the
marker names the orchestrator: no return number, and its own tokens (103 850) without the 104 364 tokens of the role
`other` at the same stage level.

## (d) Live run: the engineer's own launch

The stack was down before. `board.py up` started it at 18:45 UTC, during the engineer launch of issue 335, with the
rules and boards of the checked commit. The work before that did not reach the stack. `now.py` read the running row of
"Launches of this stage" and the panel "Now" at the same moment from one page of the live board, and compared tool and
target with the newest tool call of the launch in Loki:

```
18:57:15 Now: {'role': 'engineer', 'issue': '335', 'return': '0', 'active time': '8.53 mins', 'tokens': '2.29 Mil', 'since last step': '3.09 mins', 'last tool': 'Read'} | target: 90 characters | last tool and target: right (event 1 from the newest)
         row: {'role': 'engineer', 'issue': '335', 'return': '0', 'active time': '8.53 mins', 'tokens': '2.29 Mil'} | same as Now: True
18:58:21 Now: {'role': 'engineer', 'issue': '335', 'return': '0', 'active time': '11.4 mins', 'tokens': '3.19 Mil', 'since last step': '5.42 s', 'last tool': 'Read'} | target: 90 characters | last tool and target: right (event 1 from the newest)
         row: {'role': 'engineer', 'issue': '335', 'return': '0', 'active time': '11.4 mins', 'tokens': '3.19 Mil'} | same as Now: True
```

Role, issue, return, tokens and active time are the same in both, at both readings, and last tool and target are right.
An earlier reading of the same launch, with the last tool `Bash`, gave the same result (18:52:38 UTC: 1.42 Mil tokens,
5.19 mins, target right).

The row of the launch on the history board, some seconds later:

Launches of the issue: Lighfe/agent-graph-kit, issue 335

| issue | role | tokens | active time | return | model | start |
|---|---|---|---|---|---|---|
| 335 | engineer | 3.19 Mil | 11.4 mins | 0 | claude-opus-5-6 | 12-27 18:45 |

rows: 1; without issue, role or return: 0; launches with more than one row: 0

After the check `board.py down` stopped the stack.

## (e) Last tool and target

The query of "Now" over all stored tool calls of both projects, compared with the events one by one (`target.py`):

```
== Lighfe/agent-graph-kit
events: 1152 | with another tool or target than the event: 0
fields in the answers: {'agk_last_tool': 1152, 'agk_target': 1152}
longest target: 100 | cut at 100: 661 | more than one line: 0 | with a masked word: 4
tools with a target: ['Bash', 'Edit', 'Read', 'Write'] | without: ['Agent', 'Monitor', 'SendMessage', 'Skill', 'SubagentHandback', 'TaskStop', 'ToolSearch', 'WebFetch', 'WebSearch']
== Lighfe/quack-rl
events: 304 | with another tool or target than the event: 0
fields in the answers: {'agk_last_tool': 304, 'agk_target': 304}
longest target: 100 | cut at 100: 166 | more than one line: 0 | with a masked word: 0
tools with a target: ['Bash', 'Edit', 'Read', 'Write'] | without: ['Agent', 'Monitor', 'SubagentHandback', 'TaskStop', 'ToolSearch']
```

The same over the live events of this launch:

```
events: 25 | with another tool or target than the event: 0
fields in the answers: {'agk_last_tool': 25, 'agk_target': 25}
longest target: 100 | cut at 100: 20 | more than one line: 0 | with a masked word: 0
tools with a target: ['Bash', 'Read', 'Write'] | without: []
```

- The answers have the two fields `agk_last_tool` and `agk_target` and no other; the line is the tool name
- Tools other than `Read`, `Write`, `Edit` and `Bash` have an empty target

Synthetic events with an e-mail address, file contents and a prompt, the answers in full (`mask.py`; each is the stream,
the line and the fields):

```
[{}, "Bash", {"parsed": {"agk_last_tool": "Bash", "agk_target": "git config user.email ***"}}]
[{}, "Bash", {"parsed": {"agk_last_tool": "Bash", "agk_target": "cd /repo git commit --author=\"Jane *** \\ -m x"}}]
[{}, "Bash", {"parsed": {"agk_last_tool": "Bash", "agk_target": "echo aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa *** and m"}}]
[{}, "Read", {"parsed": {"agk_last_tool": "Read", "agk_target": "/repo/docs/process.md"}}]
[{}, "Write", {"parsed": {"agk_last_tool": "Write", "agk_target": "/repo/new.md"}}]
[{}, "Edit", {"parsed": {"agk_last_tool": "Edit", "agk_target": "/repo/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/d/"}}]
[{}, "Agent", {"parsed": {"agk_last_tool": "Agent", "agk_target": ""}}]
[{}, "Grep", {"parsed": {"agk_last_tool": "Grep", "agk_target": ""}}]
```

## The commands

`<skill>` is `plugin/skills/monitor`, `<tmp>` a folder outside the repo with the scripts below, `<tmp>/old/agk.yml` and
`<tmp>/new/agk.yml` the rule file of the two commits, `<tmp>/empty.yml` the line `global: {}`.

```
docker network create agk335
docker volume create agk335-src; docker volume create agk335-loki; docker volume create agk335-old; docker volume create agk335-new
docker run --rm --user 0 --network none -v agk-monitor_prometheus-data:/src:ro -v agk335-src:/dst --entrypoint sh prom/prometheus:v3.15.0 -c 'cp -a /src/. /dst/; rm -f /dst/lock'
docker run --rm --user 0 --network none -v agk-monitor_loki-data:/src:ro -v agk335-loki:/dst --entrypoint sh prom/prometheus:v3.15.0 -c 'cp -a /src/. /dst/'
# one Prometheus per volume, with <port> 19090 for src, 19091 for old and 19092 for new (old and new after the next command)
docker run -d --name agk335-<volume> --network agk335 -p 127.0.0.1:<port>:9090 -v <tmp>/empty.yml:/etc/prometheus/prometheus.yml:ro -v agk335-<volume>:/prometheus prom/prometheus:v3.15.0 --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/prometheus --storage.tsdb.retention.time=3650d --web.enable-admin-api
# for v in old new
docker run --rm --user 0 --network agk335 -v <tmp>/$v/agk.yml:/r/agk.yml:ro -v agk335-$v:/out --entrypoint promtool prom/prometheus:v3.15.0 tsdb create-blocks-from rules --start 1794576000 --end 1798395360 --url http://agk335-src:9090 --output-dir /out --eval-interval 60s /r/agk.yml
python3 -I <tmp>/compare.py http://127.0.0.1:19091 http://127.0.0.1:19092 http://127.0.0.1:19090
python3 -I <tmp>/stored.py
bash <tmp>/view.sh <skill>
uv run --with playwright python <tmp>/tables.py http://127.0.0.1:13000 replay 1798396000 Lighfe/agent-graph-kit,332 Lighfe/agent-graph-kit,332,325,326,327,328,329,330,331
python3 -I <tmp>/launches.py http://127.0.0.1:19093 Lighfe/agent-graph-kit 332 <tmp>/o_tables.txt
# for t in 1798391000 1798394700 1798395300 1796674500
uv run --with playwright python <tmp>/now.py http://127.0.0.1:13000 replay Lighfe/agent-graph-kit 348 1 1 $t
# for p in Lighfe/agent-graph-kit Lighfe/quack-rl
python3 -I <tmp>/target.py <skill>/grafana/boards http://127.0.0.1:13100 $p 1794576000 1798396000
python3 -I <tmp>/mask.py <skill>/grafana/boards http://127.0.0.1:13100
uv run --script <skill>/board.py up
LOKI=http://127.0.0.1:3100 PROM=http://127.0.0.1:9090 uv run --with playwright python <tmp>/now.py http://127.0.0.1:3000 <password file> Lighfe/agent-graph-kit 348 65 2
uv run --with playwright python <tmp>/tables.py http://127.0.0.1:3000 <password> <now> Lighfe/agent-graph-kit,348,335
python3 -I <tmp>/target.py <skill>/grafana/boards http://127.0.0.1:3100 Lighfe/agent-graph-kit <now - 3000> <now>
uv run --script <skill>/board.py down
```

The own containers, the network and the volumes `agk335-*`, with the copy of the stored data, were deleted at the end.

## The scripts

`compare.py`:

```python
"""Issue #335: the rules before and after, computed over the same stored counters.

compare.py <Prometheus with the old result> <Prometheus with the new result> <Prometheus with the counters>
A mixed row is a (project, stage, issue, role, launch) of a role pm, engineer, qa-codex or qa-claude whose launch
name is of another role. Reads the samples one by one, so nothing is lost between two minutes."""
import collections, json, re, sys, urllib.parse, urllib.request
OLD, NEW, SRC = sys.argv[1:4]
FIT = {"pm": "pm", "engineer": "engineer", "qa-codex": "qa", "qa-claude": "qa"}
BEGIN, END = 1794576000, 1798395360


def samples(url, name):
    """{(labels, time): value} of all samples of a recorded series."""
    out, t = {}, BEGIN
    while t < END + 86400:
        t += 86400
        q = urllib.parse.urlencode({"query": f'{{__name__="{name}"}}[86400s]', "time": t})
        for s in json.load(urllib.request.urlopen(f"{url}/api/v1/query?{q}", timeout=120))["data"]["result"]:
            labels = tuple(sorted((k, v) for k, v in s["metric"].items() if k != "__name__"))
            for at, v in s["values"]:
                out[labels, at] = float(v)
    return out


def total(data, *keys, only=lambda d: True):
    c = collections.Counter()
    for (labels, _), v in data.items():
        d = dict(labels)
        if only(d):
            c[tuple(d.get(k, "") for k in keys)] += v
    return c


def fits(d):
    return d["role"] in FIT and re.fullmatch(FIT[d["role"]] + r"-\d+", d.get("launch", ""))


def is_mixed(d):
    return d["role"] in FIT and bool(d.get("launch")) and not fits(d)


def no_launch(d):
    return d["role"] in FIT and not d.get("launch")


ROW = ("agk_project", "stage", "issue", "role", "launch")
for name in ("agk:tokens:1m", "agk:active_seconds:1m"):
    old, new = samples(OLD, name), samples(NEW, name)
    print(f"== {name}: {len(old)} samples before, {len(new)} after")
    minute = lambda data: {k: round(v, 6) for k, v in minute_sum(data).items()}

    def minute_sum(data):
        c = collections.Counter()
        for (labels, at), v in data.items():
            d = dict(labels)
            c[d["agk_project"], d["role"], d.get("kind", ""), d.get("model", ""), at] += v
        return c
    print("sum per project, role, kind and model of each minute equal:", minute(old) == minute(new), f"({len(minute(old))} sums)")
    print("| project | role | before | after | equal |\n|---|---|---|---|---|")
    a, b = total(old, "agk_project", "role"), total(new, "agk_project", "role")
    for k in sorted(a.keys() | b.keys()):
        print(f"| {k[0]} | {k[1]} | {a[k]:.0f} | {b[k]:.0f} | {'yes' if round(a[k], 3) == round(b[k], 3) else 'NO'} |")
    sub = lambda d: d["role"] in FIT
    for label, data in (("before", old), ("after", new)):
        rows = {k: v for k, v in total(data, *ROW, only=sub).items() if v}
        mixed = {k: v for k, v in total(data, *ROW, only=is_mixed).items() if v}
        bare = {k: v for k, v in total(data, *ROW, only=no_launch).items() if v}
        print(f"{label}: rows of the four roles {len(rows)} with {sum(rows.values()):.0f}; mixed rows {len(mixed)} with "
              f"{sum(mixed.values()):.0f} ({100 * sum(mixed.values()) / max(sum(rows.values()), 1):.1f} %); without a launch {len(bare)} with {sum(bare.values()):.0f}")
    # each mixed value that is left: how old the newest marker of its role is
    if name == "agk:tokens:1m" or any(is_mixed(dict(l)) or no_launch(dict(l)) for l, _ in new):
        q = lambda e, t: json.load(urllib.request.urlopen(f"{SRC}/api/v1/query?{urllib.parse.urlencode({'query': e, 'time': t})}", timeout=60))["data"]["result"]
        why, ages = collections.defaultdict(lambda: [0, 0.0, set()]), []
        for (labels, at), v in new.items():
            d = dict(labels)
            if v and (is_mixed(d) or no_launch(d)):
                sel = f'agk_marker{{agk_project="{d["agk_project"]}",role="{d["role"]}"}}'
                back = q(f"time() - max(max_over_time(timestamp({sel})[1d:15s]))", at)
                ahead = q(f"min(min_over_time(timestamp({sel})[5m:15s] offset -5m)) - time()", at)
                b_ = float(back[0]["value"][1]) if back else None
                ages.append(b_ if b_ is not None else float('inf'))
                a_ = float(ahead[0]["value"][1]) if ahead else None
                group = ("the marker of the role came at most 2 minutes later" if a_ is not None and a_ <= 120 else
                         "the last marker of the role is older than 5 minutes" if b_ is not None else "no marker of the role in the day before")
                why["mixed" if is_mixed(d) else "without a launch", group][0] += 1
                why["mixed" if is_mixed(d) else "without a launch", group][1] += v
                why["mixed" if is_mixed(d) else "without a launch", group][2].add(tuple(d.get(k, "") for k in ROW))
        print('youngest last marker of the role at a value that is left:', f'{min(ages) / 60:.1f} minutes old' if min(ages) < float('inf') else 'none in the day before')
        for k, (n, v, rows) in sorted(why.items()):
            print(f"left, {k[0]}: {k[1]}: {n} samples with {v:.0f} in {len(rows)} rows")
            for r in sorted(rows):
                print("   ", " / ".join(x or "-" for x in r))
    print()
```

`stored.py`:

```python
"""Issue #335: the launch rows in the recorded data as it is stored."""
import collections, json, re, sys, urllib.parse, urllib.request
U = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:19090'
FIT = {'pm': 'pm', 'engineer': 'engineer', 'qa-codex': 'qa', 'qa-claude': 'qa'}


def q(e, t=1798395360):
    return json.load(urllib.request.urlopen(U + '/api/v1/query?' + urllib.parse.urlencode({'query': e, 'time': t}), timeout=100))['data']['result']


def fit(m):
    return FIT.get(m['role'], '?') == re.sub(r'-\d+$', '', m.get('launch', '-'))


for n in ('agk:tokens:1m', 'agk:active_seconds:1m'):
    r = q('sum by (agk_project,stage,issue,role,launch) (sum_over_time(%s{role!="orchestrator"}[365d]))' % n)
    good, bad = [x for x in r if fit(x['metric'])], [x for x in r if not fit(x['metric'])]
    print(n, 'rows', len(r), 'fit', len(good), 'not', len(bad), dict(collections.Counter(x['metric']['role'] for x in bad)))
    print('  fit, not above 0:', [(x['metric'].get('issue'), x['metric']['role'], x['metric']['launch'], x['value'][1]) for x in good if float(x['value'][1]) <= 0])
    print('  ', dict(collections.Counter((x['metric']['agk_project'], x['metric'].get('stage')) for x in good)))
```

`launches.py`:

```python
"""Issue #335: launches of the marker of a stage, and which of them have no row in the table."""
import json, re, sys, urllib.parse, urllib.request
U, project, stage, tables = sys.argv[1:5]
q = urllib.parse.urlencode({"query": f'(max by (issue, role, launch) (max_over_time(timestamp(agk_marker{{agk_project="{project}",stage="{stage}",issue!=""}})[60d:15s])) - min by (issue, role, launch) (min_over_time(timestamp(agk_marker{{agk_project="{project}",stage="{stage}",issue!=""}})[60d:15s]))) / 60', "time": 1798396000})
marker = {(m["metric"]["issue"], m["metric"]["role"], str(int(m["metric"]["launch"].split("-")[1]) - 1)): float(m["value"][1]) for m in json.load(urllib.request.urlopen(f"{U}/api/v1/query?{q}"))["data"]["result"]}
text = open(tables).read().split(f"Launches of this stage: {project}, stage {stage}")[1].split("rows:")[0]
rows = [[c.strip() for c in l.strip("|").split("|")] for l in text.splitlines() if re.match(r"\| \d", l)]
seen = {(r[0], r[1].replace("● ", ""), r[6]) for r in rows}
print(f"launches in the marker: {len(marker)}; rows: {len(rows)}; rows without a launch in the marker: {sorted(seen - marker.keys())}")
print("launches without a row (issue, role, return, minutes of the marker):", [(*k, round(marker[k], 1)) for k in sorted(marker.keys() - seen)])
```

`view.sh`:

```bash
#!/bin/bash
# Issue #335: a copy of the stored data in which the recorded series are the result of the new rules,
# and a Grafana with the boards of this repo on it.
set -e
W=$(dirname "$(readlink -f "$0")")
SKILL=$1
P=prom/prometheus:v3.15.0
docker rm -f agk335-view agk335-grafana agk335-lokicopy >/dev/null 2>&1 || true
docker volume rm agk335-view >/dev/null 2>&1 || true
docker volume create agk335-view >/dev/null
docker stop agk335-src agk335-new >/dev/null
docker run --rm --user 0 --network none -v agk335-src:/s:ro -v agk335-view:/d --entrypoint sh $P -c 'cp -a /s/. /d/; rm -f /d/lock'
start() { docker run -d --name agk335-view --network agk335 --network-alias prometheus -p 127.0.0.1:19093:9090 -v $W/empty.yml:/etc/prometheus/prometheus.yml:ro -v agk335-view:/prometheus $P --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/prometheus --storage.tsdb.retention.time=3650d --web.enable-admin-api >/dev/null; until curl -sf 127.0.0.1:19093/-/ready >/dev/null; do sleep 1; done; }
start
curl -sf -g -X POST '127.0.0.1:19093/api/v1/admin/tsdb/delete_series?match[]=agk:tokens:1m&match[]=agk:active_seconds:1m'
curl -sf -X POST 127.0.0.1:19093/api/v1/admin/tsdb/clean_tombstones
# the snapshot writes the newest samples to a block: from the WAL alone Prometheus would drop them next to newer blocks
curl -sf -X POST 127.0.0.1:19093/api/v1/admin/tsdb/snapshot >/dev/null
docker rm -f agk335-view >/dev/null
docker run --rm --user 0 --network none -v agk335-new:/s:ro -v agk335-view:/d --entrypoint sh $P -c 'cd /d; rm -rf 01* wal chunks_head; mv snapshots/*/01* .; cp -a /s/01* /d/; chown -R 65534:65534 /d; rm -f /d/lock'
start
docker start agk335-src agk335-new >/dev/null
docker run -d --name agk335-lokicopy --network agk335 --network-alias loki -p 127.0.0.1:13100:3100 -v $SKILL/otel/loki.yaml:/etc/loki/loki.yaml:ro -v agk335-loki:/loki grafana/loki:3.7.8 -config.file=/etc/loki/loki.yaml >/dev/null
docker run -d --name agk335-grafana --network agk335 -p 127.0.0.1:13000:3000 -e GF_SECURITY_ADMIN_PASSWORD=replay -e GF_ANALYTICS_REPORTING_ENABLED=false -e GF_PLUGINS_PREINSTALL_AUTO_UPDATE=false -e AGK_PROMETHEUS_URL=http://prometheus:9090 -e AGK_LOKI_URL=http://loki:3100 -v $SKILL/grafana/provisioning/datasources:/etc/grafana/provisioning/datasources:ro -v $SKILL/grafana/provisioning/dashboards:/etc/grafana/provisioning/dashboards:ro -v $SKILL/grafana/boards:/var/lib/agk-boards:ro grafana/grafana:13.2.4 >/dev/null
until curl -sf 127.0.0.1:13000/api/health >/dev/null; do sleep 1; done
echo up
```

`tables.py`:

```python
"""Issue #335: the rows of the two launches tables as Grafana draws them.

tables.py <Grafana> <password> <time of the board in s> <project>,<stage>[,<issue>...] ...
With only a stage: "Launches of this stage" of live.json. With issues: "Launches of the issue" of history.json."""
import glob, os, sys
from playwright.sync_api import sync_playwright
W = os.path.dirname(os.path.abspath(__file__))
CHROME = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")))[-1]
URL, PASSWORD, NOW, *args = sys.argv[1:]
NOW = int(NOW)


def rows(page):
    page.wait_for_selector('[role="columnheader"]', timeout=60000)
    page.wait_for_timeout(6000)
    out = page.evaluate("""() => [...document.querySelectorAll('[role="row"]')].map(r =>
        [...r.querySelectorAll('[role="columnheader"],[role="gridcell"]')].map(c => c.innerText.trim().replace(/\\s+/g, ' ')))""")
    return [r for r in out if r]


def show(title, table):
    print(f"\n{title}\n")
    head, body = table[0], table[1:]
    print("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    for r in body:
        print("| " + " | ".join(r) + " |")
    i, r, n = (head.index(x) for x in ("issue", "role", "return"))
    keys = [(b[i], b[r].replace("● ", ""), b[n]) for b in body]
    print(f"\nrows: {len(body)}; without issue, role or return: {sum(not all(k) for k in keys)}; launches with more than one row: {len(keys) - len(set(keys))}")


with sync_playwright() as p:
    c = p.chromium.launch(executable_path=CHROME).new_context(viewport={"width": 1800, "height": 2400}, timezone_id="UTC")
    assert c.request.post(f"{URL}/login", data={"user": "admin", "password": PASSWORD}).ok
    for arg in args:
        project, stage, *issues = arg.split(",")
        page = c.new_page()
        if not issues:
            page.goto(f"{URL}/d/agk-live/now?var-project={project}&var-stage={stage}&from={(NOW - 45 * 86400) * 1000}&to={NOW * 1000}&viewPanel=panel-6")
            show(f"Launches of this stage: {project}, stage {stage}", rows(page))
            page.screenshot(path=f"{W}/live-{stage}.png")
        for issue in issues:
            page.goto(f"{URL}/d/agk-history/stages?var-project={project}&var-stage={stage}&var-issue={issue}&viewPanel=panel-7")
            show(f"Launches of the issue: {project}, issue {issue}", rows(page))
            page.screenshot(path=f"{W}/history-{issue}.png")
        page.close()
```

`now.py`:

```python
"""Issue #335: read the panel "Now" and the running row of "Launches of this stage" from one page of live.json.

now.py <Grafana> <password file or password> <project> <stage> <seconds between two readings> <readings> [<time of the board in s>]
Prints the tool name but never the target: only its length and the first word class (path or command)."""
import glob, json, os, re, sys, time, urllib.parse, urllib.request
from playwright.sync_api import sync_playwright
W = os.path.dirname(os.path.abspath(__file__))
CHROME = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")))[-1]
URL, password, project, stage, wait, n, *at = sys.argv[1:]
if os.path.exists(password):
    password = open(password).read().strip()
TILES = ("role", "issue", "return", "active time", "tokens", "since last step", "last tool", "target", "facts age")
LOKI, PROM = os.environ.get("LOKI"), os.environ.get("PROM")


def api(url, **q):
    return json.load(urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(q)}", timeout=60))["data"]["result"]


def right(tool, target, issue):
    """Is it the tool and target of the newest event of the launch, or of one that came while the page was loading?"""
    agents = "|".join(m["metric"]["agent_id"] for m in api(PROM + "/api/v1/query", query=f'agk_launch_agent{{agk_project="{project}",issue="{issue}"}} and on (issue, launch) agk_marker'))
    q = f'{{agk_project="{project}"}} |= "claude_code.tool_result" | agent_id=~"{agents}"'
    events = sorted(((int(v[0]), s["stream"]) for s in api(LOKI + "/loki/api/v1/query_range", query=q, limit=5, direction="backward") for v in s["values"]), key=lambda e: -e[0])
    for i, (at, f) in enumerate(events[:3]):
        text = json.loads(f["tool_input"])["file_path"] if f["tool_name"] in ("Read", "Write", "Edit") else json.loads(f["tool_parameters"])["full_command"] if f["tool_name"] == "Bash" else ""
        text = re.sub(r"\s+", " ", re.sub(r"[^\s/]*(?:@|%40)[^\s/]*", "***", text)).strip()[:100].strip()
        if (f["tool_name"], text) == (tool, target or ""):
            return f"right (event {i + 1} from the newest)"
    return "WRONG"


with sync_playwright() as p:
    c = p.chromium.launch(executable_path=CHROME).new_context(viewport={"width": 1800, "height": 1700}, timezone_id="UTC")
    assert c.request.post(f"{URL}/login", data={"user": "admin", "password": password}).ok
    page = c.new_page()
    time_range = f"&from={(int(at[0]) - 7 * 86400) * 1000}&to={int(at[0]) * 1000}" if at else ""
    page.goto(f"{URL}/d/agk-live/now?var-project={project}&var-stage={stage}{time_range}")
    page.wait_for_timeout(12000)
    for i in range(int(n)):
        if i:
            page.wait_for_timeout(int(wait) * 1000)
        text = page.locator('[data-testid="data-testid Panel header Now"]').inner_text().replace("\u200b", "").split("\n")
        if os.environ.get("RAW"):
            print(text)
        now = {k: text[j + 1] for k in TILES for j, x in enumerate(text[:-1]) if x == k}
        rows = page.evaluate("""() => { const t = [...document.querySelectorAll('section')].find(s => (s.getAttribute('data-testid') || '').endsWith('Launches of this stage'));
            return [...t.querySelectorAll('[role="row"]')].map(r => [...r.querySelectorAll('[role="columnheader"],[role="gridcell"]')].map(c => c.innerText.trim().replace(/\\s+/g, ' '))) }""")
        rows = rows or [[]]
        body = [dict(zip(rows[0], r)) for r in rows[1:]]
        running = [r for r in body if r.get("role", "").startswith("● ")]
        target = now.pop("target", None)
        print(time.strftime("%H:%M:%S", time.gmtime()), "Now:", now, "| target:", "no tile" if target is None else f"{len(target)} characters" if len(target) > 1 else repr(target),
              "" if not LOKI else "| last tool and target: " + right(now.get("last tool"), target, now.get("issue")))
        for r in running:
            row = {k: r.get(k, "") for k in ("role", "issue", "return", "active time", "tokens")}
            row["role"] = row["role"].removeprefix("● ")
            same = all(row[k] == now.get(k, "") for k in row)
            print("         row:", row, "| same as Now:", same)
        if not running:
            print("         no running row")
        page.screenshot(path=f"{W}/now-{i}.png")
```

`target.py`:

```python
"""Issue #335: the query "last tool" of the panel "Now" over stored events. Prints counts only, no target.

target.py <boards folder> <Loki> <project> <begin> <end>
The answer is compared with the events one by one: the tool, the target, and the names of all fields."""
import collections, json, re, sys, urllib.parse, urllib.request
BOARDS, LOKI, project, begin, end = sys.argv[1:6]
S = 10**9
board = json.load(open(f"{BOARDS}/live.json"))
(expr,) = [t["expr"] for p in board["panels"] if p["title"] == "Now" for t in p["targets"] if t["datasource"]["type"] == "loki"]


def get(query, a, b, flags=False):
    q = urllib.parse.urlencode({"query": query, "start": a, "end": b, "limit": 5000, "direction": "forward"})
    # Grafana asks with this header: the answer then says of each field where it comes from
    req = urllib.request.Request(f"{LOKI}/loki/api/v1/query_range?{q}", headers={"X-Loki-Response-Encoding-Flags": "categorize-labels"} if flags else {})
    res = json.load(urllib.request.urlopen(req, timeout=120))["data"]["result"]
    out = [(int(v[0]), s["stream"], v[1], v[2] if len(v) > 2 else {}) for s in res for v in s["values"]]
    assert len(out) < 5000, len(out)
    return out


def want(f):
    if f["tool_name"] in ("Read", "Write", "Edit"):
        text = json.loads(f["tool_input"])["file_path"]
    elif f["tool_name"] == "Bash":
        text = json.loads(f["tool_parameters"])["full_command"]
    else:
        return ""
    text = re.sub(r"[^\s/]*(?:@|%40)[^\s/]*", "***", text)
    return re.sub(r"\s+", " ", text).strip()[:100]


n, fields, bad, longest, multi, masked, cut = collections.Counter(), collections.Counter(), 0, 0, 0, 0, 0
t = int(begin)
while t < int(end):
    a, b = t * S, min(t + 86400, int(end)) * S
    t += 86400
    events = get('{agk_project="%s"} |= "claude_code.tool_result"' % project, a, b)
    answer = get(expr.replace("$project", project).replace("$now_agents", ".*"), a, b, True)
    left = collections.Counter((e[0], e[1]["tool_name"], want(e[1])) for e in events)
    for at, stream, line, meta in answer:
        got = {**stream, **{k: v for part in meta.values() for k, v in part.items()}}
        fields.update(got.keys())
        target = got.get("agk_target", "")
        n[got["agk_last_tool"], bool(target)] += 1
        left[at, got["agk_last_tool"], target] -= 1
        longest, multi = max(longest, len(target)), multi + ("\n" in target)
        masked, cut = masked + ("***" in target), cut + (len(target) == 100)
        bad += "@" in target or line != got["agk_last_tool"]
    bad += sum(abs(v) for v in left.values())
print("events:", sum(n.values()), "| with another tool or target than the event:", bad)
print("fields in the answers:", dict(fields))
print("longest target:", longest, "| cut at 100:", cut, "| more than one line:", multi, "| with a masked word:", masked)
print("tools with a target:", sorted({k for (k, has) in n if has}), "| without:", sorted({k if not k.startswith("mcp") else "mcp__..." for (k, has) in n if not has}))
```

`mask.py`:

```python
"""Issue #335: the last tool query on synthetic events, sent to the own Loki. Prints the answers in full."""
import json, sys, time, urllib.parse, urllib.request
BOARDS, LOKI = sys.argv[1:3]
S = 10**9
board = json.load(open(f"{BOARDS}/live.json"))
(expr,) = [t["expr"] for p in board["panels"] if p["title"] == "Now" for t in p["targets"] if t["datasource"]["type"] == "loki"]
PROJECT = f"own/mask{int(time.time())}"
CASES = [
    ("Bash", {"command": "x"}, {"full_command": "git config user.email jane@example.com"}),
    ("Bash", {"command": "x"}, {"full_command": "cd /repo\n  git commit --author=\"Jane <jane@example.com>\" \\\n\t-m x"}),
    ("Bash", {"command": "x"}, {"full_command": "echo " + "a" * 85 + " jane@example.com and more"}),
    ("Read", {"file_path": "/repo/docs/process.md"}, {}),
    ("Write", {"file_path": "/repo/new.md", "content": "secret text jane@example.com"}, {}),
    ("Edit", {"file_path": "/repo/" + "d/" * 60 + "x.md", "old_string": "secret", "new_string": "text"}, {}),
    ("Agent", {"prompt": "secret prompt", "file_path": "/repo/not-a-target"}, {"subagent_type": "pm"}),
    ("Grep", {"pattern": "secret"}, {}),
]


def attrs(d):
    return [{"key": k, "value": {"stringValue": str(v)}} for k, v in d.items()]


base = time.time_ns() - 60 * S
records = [{"timeUnixNano": str(base + i * S), "observedTimeUnixNano": str(base + i * S), "body": {"stringValue": "claude_code.tool_result"},
            "attributes": attrs({"event_name": "tool_result", "tool_name": tool, "tool_input": json.dumps(i_), "tool_parameters": json.dumps(p_),
                                 "duration_ms": 10, "session_id": "synthetic-session", "user_email": "jane@example.com", "agent_id": "a1"})}
           for i, (tool, i_, p_) in enumerate(CASES)]
body = {"resourceLogs": [{"resource": {"attributes": attrs({"agk.project": PROJECT})}, "scopeLogs": [{"scope": {"name": "s"}, "logRecords": records}]}]}
urllib.request.urlopen(urllib.request.Request(LOKI + "/otlp/v1/logs", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=20).read()
time.sleep(3)
q = urllib.parse.urlencode({"query": expr.replace("$project", PROJECT).replace("$now_agents", "a1|none"), "start": base - S, "end": time.time_ns(), "limit": 100, "direction": "forward"})
req = urllib.request.Request(f"{LOKI}/loki/api/v1/query_range?{q}", headers={"X-Loki-Response-Encoding-Flags": "categorize-labels"})
res = json.load(urllib.request.urlopen(req, timeout=60))["data"]["result"]
rows = sorted((int(v[0]), json.dumps([s["stream"], *v[1:]])) for s in res for v in s["values"])
assert len(rows) == len(CASES)
for _, r in rows:
    print(r)
```
