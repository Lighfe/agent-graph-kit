# Evidence for issue #336: smaller query fixes of the two boards

The QA sandbox has no Docker. The checks that need it were run by the engineer and are recorded here. QA reads this
file and does not repeat them.

- Checked commit: `883172c` (boards, promtool cases, docs)
- Second round, after `## QA: FAIL`: the margins of the steps window are 5 minutes on each side since `a63a264` (before:
  4.5 and 3.5). (a), the "After" part of (d), (e) and the second live run in (f) ran with the boards and rules of `a63a264`; the
  other parts were not run again, so the first live run in (f) has the old margins.
  The boards change only in these margins and two descriptions: `git diff fb381ee a63a264 -- plugin/skills/monitor/grafana`
- Commit before the change: `0cd7816` ("before" below)
- Date: 2026-12-27. Images: the pinned images of `compose.yaml` (Grafana 13.2.4, Prometheus 3.15.0, Loki 3.7.8)
- After it, up to `fb381ee`, only the description text of two Telemetry panels and docs change: `git diff 883172c fb381ee -- plugin/skills/monitor/otel
  plugin/skills/monitor/grafana tests` shows only the two lines `description` in `live.json`
- The Telemetry checks in (b) on the stored data ran on `83a8b73`. The queries of `live.json` are the same in both commits:
  `git diff --stat 83a8b73 883172c -- plugin/skills/monitor/grafana/boards/live.json` prints nothing

The stored data are of 2026-11-13 to 2026-12-27, from a copy of the two volumes (mounted read-only, copied while the
stack was down). An own Grafana drew the boards of both commits on it, and the scripts below read what the page got and
showed. This file holds no e-mail, account, organization, user, session or agent id, prompt, command text or file path
from the events.

## Summary

| Panel | before | after |
|---|---|---|
| API requests per minute, 7 days (2026-11-13 to 11-20) | looked at 96 of 938 Claude requests, no Codex line | all 938 Claude and all 289 Codex requests |
| the same, 7 days to 2026-12-27 | 6 of 107 Claude requests | 107 of 107 (no Codex run in this week) |
| Commits and pull requests, first 7 days | about 4 of 17 commits | 17 of 17 |
| the same, 7 days to 2026-12-27 | 0 of 7 | 7 of 7 (so 24 of 24 together) |
| Lines of code added, first 7 days | about 3300 of 4479 | 4479 of 4479 |
| Launch list, issue 324 | `engineer-1`, no row in the table | empty |
| Steps of `engineer-1` of issue 334 | 66 of 79 calls, 61 after a reload, 54 after the refresh button | 79 of 79 each time |
| Tokens per stage, by role | stacked | side by side, the total in the hover |
| Tokens per issue, stage 308 | the bars add up to 11.64 M of 25.22 M | 25.22 M |
| Tokens per issue, stage 332 | the bars add up to 8.89 M of 9.32 M | 9.32 M |

No pull request is in the stored data, so that line has no data on both sides. The promtool case has one.

## (a) `promtool test rules`: all cases pass

```
docker run --rm --network none -v "$PWD/plugin/skills/monitor/otel/rules":/r:ro --entrypoint promtool prom/prometheus:v3.15.0 test rules --junit=/dev/stdout /r/agk_test.yaml
```

Full output:

```
  SUCCESS

<testsuites><testsuite name="/r/agk_test.yaml" tests="31" failures="0" errors="0" skipped="0" timestamp="2026-12-27T20:33:20"><testcase name="tokens_go_to_marker_issue"></testcase><testcase name="active_subagent_with_marker"></testcase><testcase name="active_orchestrator_next_to_a_subagent"></testcase><testcase name="active_seconds_keep_their_launch"></testcase><testcase name="codex_cached_input_split"></testcase><testcase name="stage_level_without_issue"></testcase><testcase name="no_marker_keeps_data"></testcase><testcase name="active_no_marker_keeps_data"></testcase><testcase name="active_long_tool_call_in_full"></testcase><testcase name="active_first_value_and_quiet_minutes"></testcase><testcase name="active_restart_with_a_new_run"></testcase><testcase name="active_restart_with_a_new_run_and_a_higher_value"></testcase><testcase name="active_restart_in_the_same_series"></testcase><testcase name="active_pause_without_restart"></testcase><testcase name="active_codex_next_to_claude"></testcase><testcase name="active_codex_at_most_60"></testcase><testcase name="tokens_restart_lower_value_after_pause"></testcase><testcase name="tokens_restart_higher_value_after_pause"></testcase><testcase name="tokens_short_pause_is_no_restart"></testcase><testcase name="tokens_restart_fall_without_pause"></testcase><testcase name="codex_restart_after_pause"></testcase><testcase name="runaway_issue_sum_after_restarts"></testcase><testcase name="late_engineer_tokens_after_the_marker_changed_to_qa"></testcase><testcase name="late_codex_tokens_and_seconds_after_the_issue_was_closed"></testcase><testcase name="tokens_and_seconds_without_a_recent_marker_of_the_role"></testcase><testcase name="late_tokens_at_most_5_minutes"></testcase><testcase name="late_tokens_go_to_the_newest_of_two_launches"></testcase><testcase name="boards_launches_and_now"></testcase><testcase name="boards_counters_count_the_first_value_and_a_restart"></testcase><testcase name="boards_tokens_per_issue_add_up_to_the_stage"></testcase><testcase name="boards_launch_list_and_window"></testcase></testsuite></testsuites>
```

The three last cases are new and run the queries of the boards (the pytest `test_queries_of_issue_336_have_promtool_cases`
checks that they are the same, with `[365d:1m]` as `[1h:1m]`, as promtool has a small limit of samples in memory).

## (b) The Telemetry panels

`telemetry.py` counts the stored events and counter values one by one, and adds up the points that Grafana draws.
"Times the step" is the number that the drawn points stand for: points per minute (or hour) times the minutes (hours)
between two points. For the old requests panel, each point is a count of one minute only, so its "sum of the points" is
the number of requests that it looked at.

```
== before
range: 7 days
stored: Claude requests 938 | Codex websocket requests 289 | lines {'added': 4479, 'removed': 52} | commits {'': 17} | pull requests {}
panel 22 A Claude: step 600 s, 18 points, highest 12, sum of the points 96.00, times the step 960.00
panel 22 B Codex: no data
panel 26 A added: step 600 s, 44 points, highest 1.13e+03, sum of the points 19784.38, times the step 3297.40
panel 26 A removed: step 600 s, 44 points, highest 42, sum of the points 325.59, times the step 54.27
panel 27 A commits: step 600 s, 24 points, highest 5.33, sum of the points 25.97, times the step 4.33
panel 27 B pull requests: no data
== after
range: 7 days
stored: Claude requests 938 | Codex websocket requests 289 | lines {'added': 4479, 'removed': 52} | commits {'': 17} | pull requests {}
panel 22 A Claude: step 600 s, 43 points, highest 7.6, sum of the points 93.80, times the step 938.00
panel 22 B Codex: step 600 s, 17 points, highest 2.9, sum of the points 28.90, times the step 289.00
panel 26 A added: step 900 s, 35 points, highest 1.82e+03, sum of the points 17916.00, times the step 4479.00
panel 26 A removed: step 900 s, 35 points, highest 32, sum of the points 208.00, times the step 52.00
panel 27 A commits: step 900 s, 28 points, highest 7, sum of the points 68.00, times the step 17.00
panel 27 B pull requests: no data
== before
range: 7 days
stored: Claude requests 107 | Codex websocket requests 0 | lines {'added': 1525, 'removed': 0} | commits {'': 7} | pull requests {}
panel 22 A Claude: step 600 s, 6 points, highest 1, sum of the points 6.00, times the step 60.00
panel 22 B Codex: no data
panel 26 A added: step 600 s, 26 points, highest 504, sum of the points 7088.94, times the step 1181.49
panel 26 A removed: step 600 s, 26 points, highest 0, sum of the points 0.00, times the step 0.00
panel 27 A commits: step 600 s, 17 points, highest 0, sum of the points 0.00, times the step 0.00
panel 27 B pull requests: no data
== after
range: 7 days
stored: Claude requests 107 | Codex websocket requests 0 | lines {'added': 1525, 'removed': 0} | commits {'': 7} | pull requests {}
panel 22 A Claude: step 600 s, 19 points, highest 1.7, sum of the points 10.70, times the step 107.00
panel 22 B Codex: no data
panel 26 A added: step 900 s, 19 points, highest 671, sum of the points 6100.00, times the step 1525.00
panel 26 A removed: step 900 s, 19 points, highest 0, sum of the points 0.00, times the step 0.00
panel 27 A commits: step 900 s, 19 points, highest 3, sum of the points 28.00, times the step 7.00
panel 27 B pull requests: no data
== before
range: 30 days
stored: Claude requests 985 | Codex websocket requests 289 | lines {'added': 4673, 'removed': 52} | commits {'': 17} | pull requests {}
panel 22 A Claude: step 3600 s, 4 points, highest 12, sum of the points 29.00, times the step 1740.00
panel 22 B Codex: no data
panel 26 A added: step 3600 s, 10 points, highest 1.13e+03, sum of the points 3133.56, times the step 3133.56
panel 26 A removed: step 3600 s, 10 points, highest 39, sum of the points 66.72, times the step 66.72
panel 27 A commits: step 3600 s, 3 points, highest 4, sum of the points 4.00, times the step 4.00
panel 27 B pull requests: no data
== after
range: 30 days
stored: Claude requests 985 | Codex websocket requests 289 | lines {'added': 4673, 'removed': 52} | commits {'': 17} | pull requests {}
panel 22 A Claude: step 3600 s, 19 points, highest 2.85, sum of the points 16.42, times the step 985.00
panel 22 B Codex: step 3600 s, 8 points, highest 1.48, sum of the points 4.82, times the step 289.00
panel 26 A added: step 3600 s, 13 points, highest 1.45e+03, sum of the points 4678.40, times the step 4678.40
panel 26 A removed: step 3600 s, 13 points, highest 20.8, sum of the points 44.80, times the step 44.80
panel 27 A commits: step 3600 s, 9 points, highest 5.6, sum of the points 17.60, times the step 17.60
panel 27 B pull requests: no data
== before
range: 45 days
stored: Claude requests 1092 | Codex websocket requests 289 | lines {'added': 6198, 'removed': 52} | commits {'': 24} | pull requests {}
panel 26 A added: step 3600 s, 15 points, highest 1.13e+03, sum of the points 4301.27, times the step 4301.27
panel 26 A removed: step 3600 s, 15 points, highest 39, sum of the points 66.72, times the step 66.72
panel 27 A commits: step 3600 s, 6 points, highest 4, sum of the points 4.00, times the step 4.00
panel 27 B pull requests: no data
== after
range: 45 days
stored: Claude requests 1092 | Codex websocket requests 289 | lines {'added': 6198, 'removed': 52} | commits {'': 24} | pull requests {}
panel 26 A added: step 3600 s, 19 points, highest 1.45e+03, sum of the points 6689.60, times the step 6689.60
panel 26 A removed: step 3600 s, 19 points, highest 20.8, sum of the points 44.80, times the step 44.80
panel 27 A commits: step 3600 s, 15 points, highest 5.6, sum of the points 25.60, times the step 25.60
panel 27 B pull requests: no data
== before
range: 364 days
stored: Claude requests 1092 | Codex websocket requests 289 | lines {'added': 6198, 'removed': 52} | commits {'': 24} | pull requests {}
panel 26 A added: step 43200 s, 1 points, highest 250, sum of the points 250.00, times the step 3000.00
panel 26 A removed: step 43200 s, 1 points, highest 0, sum of the points 0.00, times the step 0.00
panel 27 A commits: no data
panel 27 B pull requests: no data
== after
range: 364 days
stored: Claude requests 1092 | Codex websocket requests 289 | lines {'added': 6198, 'removed': 52} | commits {'': 24} | pull requests {}
panel 26 A added: step 43200 s, 6 points, highest 253, sum of the points 505.96, times the step 6071.51
panel 26 A removed: step 43200 s, 6 points, highest 2.86, sum of the points 4.24, times the step 50.94
panel 27 A commits: step 43200 s, 5 points, highest 1.14, sum of the points 2.12, times the step 25.47
panel 27 B pull requests: no data
```

- Requests: over 7 and 30 days the points stand for exactly the stored requests, for Claude and for Codex. Loki refuses
  more than 721 hours, so the ranges of 45 and 364 days have the counters only
- Counters over 7 days: exactly the stored values. From 30 days on, the window of a point is 15 minutes longer than the
  step, so a value near the edge of two points is in both: every value is counted, and the sum is near the stored one,
  not equal

## (c) The launch list, and the filters after opening, picking and clicking

Before (`clicks.py`, only the lists):

```
opened with only a project: {'stage': '348', 'issue': '335', 'launch': 'engineer-1'} | launch list: ['engineer-1'] | table rows: [('engineer', '0')]
opened with stage 308: {'stage': '308', 'issue': '324', 'launch': 'engineer-1'} | launch list: ['engineer-1'] | table rows: []
issue 315 picked from the list: {'stage': '308', 'issue': '315', 'launch': 'engineer-2'} | launch list: ['engineer-2', 'pm-4', 'qa-1'] | table rows: [('pm', '3'), ('engineer', '1'), ('qa-codex', '0')]
issue 324 picked from the list: {'stage': '308', 'issue': '324', 'launch': 'engineer-1'} | launch list: ['engineer-1'] | table rows: []
issue 315 and launch qa-1 picked: {'stage': '308', 'issue': '315', 'launch': 'qa-1'} | launch list: ['engineer-2', 'pm-4', 'qa-1'] | table rows: [('pm', '3'), ('engineer', '1'), ('qa-codex', '0')]
stage 348 picked from the list: {'stage': '348', 'issue': '335', 'launch': 'engineer-1'} | launch list: ['engineer-1'] | table rows: [('engineer', '0')]
opened with stage 308 and no issue: {'stage': '308', 'issue': '324', 'launch': 'engineer-1'} | launch list: ['engineer-1'] | table rows: []
```

After:

```
opened with only a project: {'stage': '348', 'issue': '335', 'launch': 'engineer-1'} | launch list: ['engineer-1'] | table rows: [('engineer', '0')]
opened with stage 308: {'stage': '308', 'issue': '324', 'launch': ''} | launch list: [] | table rows: []
issue 315 picked from the list: {'stage': '308', 'issue': '315', 'launch': 'engineer-2'} | launch list: ['engineer-2', 'pm-4', 'qa-1'] | table rows: [('pm', '3'), ('engineer', '1'), ('qa-codex', '0')]
issue 324 picked from the list: {'stage': '308', 'issue': '324', 'launch': ''} | launch list: [] | table rows: []
issue 315 and launch qa-1 picked: {'stage': '308', 'issue': '315', 'launch': 'qa-1'} | launch list: ['engineer-2', 'pm-4', 'qa-1'] | table rows: [('pm', '3'), ('engineer', '1'), ('qa-codex', '0')]
stage 348 picked from the list: {'stage': '348', 'issue': '335', 'launch': 'engineer-1'} | launch list: ['engineer-1'] | table rows: [('engineer', '0')]
opened with 308, 315, qa-1: {'stage': '308', 'issue': '315', 'launch': 'qa-1'} | launch list: ['engineer-2', 'pm-4', 'qa-1'] | table rows: [('pm', '3'), ('engineer', '1'), ('qa-codex', '0')]
   hover: slot\role 10 · 324 · Monitor: Claude Code orchestrator 0.303 M other 0.00832 M total 0.311 M issue 324 Launches of this issue Filter for '10 · 324 · Monitor: Claude Code'
click on the bar of issue 324: {'stage': '308', 'issue': '324', 'launch': ''} | launch list: [] | table rows: []
   hover: slot\role no issue (stage work) orchestrator 10.2 M planner 2.39 M other 0.963 M total 13.6 M issue Launches of this issue Filter for 'no issue (stage work)'
click on the bar without an issue: {'stage': '308', 'issue': '', 'launch': ''} | launch list: [] | table rows: []
the same after a reload: {'stage': '308', 'issue': '324', 'launch': ''} | launch list: [] | table rows: []
   hover: stage 348 orchestrator 0.278 M engineer 21.2 M other -0.199 M total 21.2 M Select this stage Filter for '348'
click on a stage bar: {'stage': '348', 'issue': '335', 'launch': 'engineer-1'} | launch list: ['engineer-1'] | table rows: [('engineer', '0')]
engineer-1 of issue 324 written into the URL: {'stage': '308', 'issue': '324', 'launch': 'engineer-1'} | launch list: [] | table rows: []
```

- After opening, after picking a stage or an issue and after a click on a bar, the launch is one of the selected issue,
  or empty. The list always has the launches of the table
- The bar "no issue (stage work)" sets an empty issue: the launch list and the table are empty. After a reload Grafana
  takes the first issue of the list, as when the board opens
- A launch written into the URL by hand stays (accepted in the issue)

The list and the rows of the table as drawn (issue, role, tokens, active time, return, model, start):

```
issue 324: launch list [], selected '', table rows []
issue 334: launch list ['engineer-1'], selected 'engineer-1', table rows [['334', 'engineer', '6.35 Mil', '38.6 mins', '0', 'claude-opus-5-6', '12-27 17:34']]
issue 333: launch list ['engineer-1', 'engineer-2', 'engineer-3'], selected 'engineer-1', table rows [['333', 'engineer', '7.80 Mil', '35.1 mins', '0', 'claude-opus-5-6', '12-27 14:51'], ['333', 'engineer', '1.17 Mil', '34.4 mins', '1', 'claude-opus-5-6', '12-27 15:43'], ['333', 'engineer', '2.65 Mil', '15.6 mins', '2', 'claude-opus-5-6', '12-27 16:37']]
```

## (d) The window of the steps

`window.py` reads the time range that the two steps panels ask for and the calls that they get, and compares them with
all stored calls of the subagents of the launch. Between opening, reload and refresh are 70 seconds each.

Before, issue 334:

```
issue 334, engineer-1: subagents 1, calls in Loki 79, first 12-27 17:34:17, last 12-27 18:15:27
  opened, chart: window 12-27 17:35:44 to 12-27 18:14:46 | -87 s before the first call, -41 s after the last | calls 66
  opened, table: window 12-27 17:35:44 to 12-27 18:14:46 | -87 s before the first call, -41 s after the last | calls 66
  after a reload, chart: window 12-27 17:37:07 to 12-27 18:16:09 | -170 s before the first call, 42 s after the last | calls 61
  after a reload, table: window 12-27 17:37:07 to 12-27 18:16:09 | -170 s before the first call, 42 s after the last | calls 61
  after the refresh button, chart: window 12-27 17:38:31 to 12-27 18:17:33 | -254 s before the first call, 126 s after the last | calls 54
  after the refresh button, table: window 12-27 17:38:31 to 12-27 18:17:33 | -254 s before the first call, 126 s after the last | calls 54
```

After, issues 334 and 335:

```
issue 334, engineer-1: subagents 1, calls in Loki 79, first 12-27 17:34:17, last 12-27 18:15:27
  opened, chart: window 12-27 17:30:47 to 12-27 18:18:48 | 210 s before the first call, 201 s after the last | calls 79
  opened, table: window 12-27 17:30:47 to 12-27 18:18:48 | 210 s before the first call, 201 s after the last | calls 79
  after a reload, chart: window 12-27 17:30:46 to 12-27 18:18:47 | 211 s before the first call, 200 s after the last | calls 79
  after a reload, table: window 12-27 17:30:46 to 12-27 18:18:47 | 211 s before the first call, 200 s after the last | calls 79
  after the refresh button, chart: window 12-27 17:30:45 to 12-27 18:18:46 | 212 s before the first call, 199 s after the last | calls 79
  after the refresh button, table: window 12-27 17:30:45 to 12-27 18:18:46 | 212 s before the first call, 199 s after the last | calls 79
issue 335, engineer-1: subagents 1, calls in Loki 33, first 12-27 18:45:27, last 12-27 18:58:31
  opened, chart: window 12-27 18:41:47 to 12-27 19:02:48 | 219 s before the first call, 257 s after the last | calls 33
  opened, table: window 12-27 18:41:47 to 12-27 19:02:48 | 219 s before the first call, 257 s after the last | calls 33
  after a reload, chart: window 12-27 18:41:47 to 12-27 19:02:48 | 219 s before the first call, 257 s after the last | calls 33
  after a reload, table: window 12-27 18:41:47 to 12-27 19:02:48 | 219 s before the first call, 257 s after the last | calls 33
  after the refresh button, chart: window 12-27 18:41:44 to 12-27 19:02:45 | 222 s before the first call, 254 s after the last | calls 33
  after the refresh button, table: window 12-27 18:41:44 to 12-27 19:02:45 | 222 s before the first call, 254 s after the last | calls 33
```

Before, the window moved with each reload by the time that went by: Grafana puts the hidden variables into the URL and
takes the old value from there. They are no longer in the URL, and the refresh button computes them again. The lines
show the last answer that each panel got, which is what it shows. On opening and on a reload Grafana asks earlier too, before it
has the two variables: then for the last 24 hours, with the same calls.

The window goes from 5 minutes before the first to 5 minutes after the last tokens. The promtool case
`boards_launch_list_and_window` runs the two queries with tokens from 600 s to 1200 s: 2100 and 1200 at 3600 s, so the
window is 300 s to 1500 s, and calls at 320 s and 1420 s are in it.

All stored launches (`margins.py`: the first and last call of each subagent against the tokens of its launch, and what the
window leaves before the first and after the last call):

| project | issue | launch | calls | first call before the first tokens | last call after the last tokens | calls outside the window | margin before / after the calls |
|---|---|---|---|---|---|---|---|
| Lighfe/agent-graph-kit | 315 | pm-3 | 25 | no tokens under this launch | | | |
| Lighfe/agent-graph-kit | 315 | engineer-2 | 171 | 51 s | -16 s | 0 | 249 s / 316 s |
| Lighfe/agent-graph-kit | 325 | pm-1 | 19 | 89 s | -61 s | 0 | 211 s / 361 s |
| Lighfe/agent-graph-kit | 325 | engineer-1 | 23 | 111 s | 129 s | 0 | 189 s / 171 s |
| Lighfe/agent-graph-kit | 326 | pm-1 | 28 | 115 s | -64 s | 0 | 185 s / 364 s |
| Lighfe/agent-graph-kit | 326 | engineer-1 | 84 | 114 s | 4 s | 0 | 186 s / 296 s |
| Lighfe/agent-graph-kit | 326 | engineer-2 | 84 | 56 s | 6 s | 0 | 244 s / 294 s |
| Lighfe/agent-graph-kit | 326 | engineer-3 | 39 | 106 s | -48 s | 0 | 194 s / 348 s |
| Lighfe/agent-graph-kit | 327 | pm-1 | 42 | 105 s | -49 s | 0 | 195 s / 349 s |
| Lighfe/agent-graph-kit | 327 | engineer-1 | 80 | 99 s | 58 s | 0 | 201 s / 242 s |
| Lighfe/agent-graph-kit | 327 | engineer-2 | 58 | 105 s | 12805 s | 24 | 195 s / -12505 s |
| Lighfe/agent-graph-kit | 327 | engineer-4 | 54 | 84 s | -43 s | 0 | 216 s / 343 s |
| Lighfe/agent-graph-kit | 328 | pm-1 | 21 | 65 s | -30 s | 0 | 235 s / 330 s |
| Lighfe/agent-graph-kit | 328 | engineer-1 | 67 | 78 s | -44 s | 0 | 222 s / 344 s |
| Lighfe/agent-graph-kit | 329 | pm-1 | 23 | 108 s | -61 s | 0 | 192 s / 361 s |
| Lighfe/agent-graph-kit | 329 | engineer-1 | 45 | 110 s | -13 s | 0 | 190 s / 313 s |
| Lighfe/agent-graph-kit | 329 | engineer-2 | 19 | 75 s | -26 s | 0 | 225 s / 326 s |
| Lighfe/agent-graph-kit | 327 | pm-2 | 32 | 82 s | -39 s | 0 | 218 s / 339 s |
| Lighfe/agent-graph-kit | 327 | engineer-5 | 54 | 86 s | -25 s | 0 | 214 s / 325 s |
| Lighfe/agent-graph-kit | 330 | pm-1 | 49 | 73 s | 6 s | 0 | 227 s / 294 s |
| Lighfe/agent-graph-kit | 330 | engineer-1 | 78 | 102 s | 192 s | 0 | 198 s / 108 s |
| Lighfe/agent-graph-kit | 330 | qa-2 | 29 | 59 s | -28 s | 0 | 241 s / 328 s |
| Lighfe/agent-graph-kit | 331 | pm-1 | 29 | 66 s | -25 s | 0 | 234 s / 325 s |
| Lighfe/agent-graph-kit | 331 | engineer-1 | 16 | 74 s | -69 s | 0 | 226 s / 369 s |
| Lighfe/quack-rl | 337 | engineer-1 | 25 | 40 s | 200 s | 0 | 260 s / 100 s |
| Lighfe/quack-rl | 337 | engineer-2 | 41 | 68 s | 22 s | 0 | 232 s / 278 s |
| Lighfe/quack-rl | 334 | pm-1 | 46 | 72 s | -9 s | 0 | 228 s / 309 s |
| Lighfe/quack-rl | 334 | engineer-1 | 78 | 60 s | -20 s | 0 | 240 s / 320 s |
| Lighfe/quack-rl | 331 | pm-1 | 29 | 46 s | -55 s | 0 | 254 s / 355 s |
| Lighfe/quack-rl | 331 | engineer-1 | 36 | 105 s | 203 s | 0 | 195 s / 97 s |
| Lighfe/quack-rl | 332 | pm-1 | 35 | 73 s | 7 s | 0 | 227 s / 293 s |
| Lighfe/quack-rl | 332 | engineer-1 | 78 | 44 s | -7 s | 0 | 256 s / 307 s |
| Lighfe/quack-rl | 332 | engineer-2 | 47 | 73 s | 200 s | 0 | 227 s / 100 s |
| Lighfe/quack-rl | 332 | qa-3 | 41 | 60 s | 22 s | 0 | 240 s / 278 s |
| Lighfe/quack-rl | 338 | pm-1 | 28 | 83 s | -78 s | 0 | 217 s / 378 s |
| Lighfe/agent-graph-kit | 333 | engineer-1 | 89 | 38 s | 53 s | 0 | 262 s / 247 s |
| Lighfe/agent-graph-kit | 333 | engineer-2 | 30 | 49 s | 53 s | 0 | 251 s / 247 s |
| Lighfe/agent-graph-kit | 333 | engineer-3 | 41 | 76 s | 136 s | 0 | 224 s / 164 s |
| Lighfe/agent-graph-kit | 334 | engineer-1 | 79 | 87 s | 103 s | 0 | 213 s / 197 s |
| Lighfe/agent-graph-kit | 335 | engineer-1 | 33 | 77 s | 47 s | 0 | 223 s / 253 s |
| Lighfe/agent-graph-kit | 336 | engineer-1 | 106 | 62 s | 150 s | 0 | 238 s / 150 s |
launches with calls outside the window: 1

- The one launch with calls outside the window is an agent that was continued under later receipts. Its later calls were
  made in the launches after it, whose windows hold them
- Issue 315, `pm-3`: its tokens were recorded under another launch before issue #335, so it has no row in the table
  and is not in the list

The same with the tokens as the rules of today give them (computed again over the stored counters):

| project | issue | launch | calls | first call before the first tokens | last call after the last tokens | calls outside the window | margin before / after the calls |
|---|---|---|---|---|---|---|---|
| Lighfe/agent-graph-kit | 315 | pm-3 | 25 | no tokens under this launch | | | |
| Lighfe/agent-graph-kit | 315 | engineer-2 | 171 | 60 s | -85 s | 0 | 240 s / 385 s |
| Lighfe/agent-graph-kit | 325 | pm-1 | 19 | no tokens under this launch | | | |
| Lighfe/agent-graph-kit | 325 | engineer-1 | 23 | 240 s | -60 s | 0 | 60 s / 360 s |
| Lighfe/agent-graph-kit | 326 | pm-1 | 28 | 65 s | -14 s | 0 | 235 s / 314 s |
| Lighfe/agent-graph-kit | 326 | engineer-1 | 84 | 123 s | -305 s | 0 | 177 s / 605 s |
| Lighfe/agent-graph-kit | 326 | engineer-2 | 84 | 65 s | -63 s | 0 | 235 s / 363 s |
| Lighfe/agent-graph-kit | 326 | engineer-3 | 39 | 115 s | -57 s | 0 | 185 s / 357 s |
| Lighfe/agent-graph-kit | 327 | pm-1 | 42 | 54 s | -58 s | 0 | 246 s / 358 s |
| Lighfe/agent-graph-kit | 327 | engineer-1 | 80 | 108 s | -11 s | 0 | 192 s / 311 s |
| Lighfe/agent-graph-kit | 327 | engineer-2 | 58 | 114 s | 436 s | 11 | 186 s / -136 s |
| Lighfe/agent-graph-kit | 327 | engineer-4 | 54 | 93 s | -52 s | 0 | 207 s / 352 s |
| Lighfe/agent-graph-kit | 328 | pm-1 | 21 | 75 s | -39 s | 0 | 225 s / 339 s |
| Lighfe/agent-graph-kit | 328 | engineer-1 | 67 | 27 s | -53 s | 0 | 273 s / 353 s |
| Lighfe/agent-graph-kit | 329 | pm-1 | 23 | 57 s | -11 s | 0 | 243 s / 311 s |
| Lighfe/agent-graph-kit | 329 | engineer-1 | 45 | 59 s | -22 s | 0 | 241 s / 322 s |
| Lighfe/agent-graph-kit | 329 | engineer-2 | 19 | 205 s | -35 s | 0 | 95 s / 335 s |
| Lighfe/agent-graph-kit | 327 | pm-2 | 32 | 31 s | -48 s | 0 | 269 s / 348 s |
| Lighfe/agent-graph-kit | 327 | engineer-5 | 54 | 35 s | -34 s | 0 | 265 s / 334 s |
| Lighfe/agent-graph-kit | 330 | pm-1 | 49 | 82 s | -63 s | 0 | 218 s / 363 s |
| Lighfe/agent-graph-kit | 330 | engineer-1 | 78 | 51 s | -57 s | 0 | 249 s / 357 s |
| Lighfe/agent-graph-kit | 330 | qa-2 | 29 | 9 s | -37 s | 0 | 291 s / 337 s |
| Lighfe/agent-graph-kit | 331 | pm-1 | 29 | 76 s | -34 s | 0 | 224 s / 334 s |
| Lighfe/agent-graph-kit | 331 | engineer-1 | 16 | 143 s | -18 s | 0 | 157 s / 318 s |
| Lighfe/quack-rl | 337 | engineer-1 | 25 | 50 s | -49 s | 0 | 250 s / 349 s |
| Lighfe/quack-rl | 337 | engineer-2 | 41 | 77 s | -47 s | 0 | 223 s / 347 s |
| Lighfe/quack-rl | 334 | pm-1 | 46 | 81 s | -78 s | 0 | 219 s / 378 s |
| Lighfe/quack-rl | 334 | engineer-1 | 78 | 69 s | -89 s | 0 | 231 s / 389 s |
| Lighfe/quack-rl | 331 | pm-1 | 29 | 55 s | -64 s | 0 | 245 s / 364 s |
| Lighfe/quack-rl | 331 | engineer-1 | 36 | 115 s | -46 s | 0 | 185 s / 346 s |
| Lighfe/quack-rl | 332 | pm-1 | 35 | 82 s | -62 s | 0 | 218 s / 362 s |
| Lighfe/quack-rl | 332 | engineer-1 | 78 | 53 s | -77 s | 0 | 247 s / 377 s |
| Lighfe/quack-rl | 332 | engineer-2 | 47 | 82 s | -49 s | 0 | 218 s / 349 s |
| Lighfe/quack-rl | 332 | qa-3 | 41 | 69 s | -47 s | 0 | 231 s / 347 s |
| Lighfe/quack-rl | 338 | pm-1 | 28 | 92 s | -87 s | 0 | 208 s / 387 s |
| Lighfe/agent-graph-kit | 333 | engineer-1 | 89 | 47 s | 44 s | 0 | 253 s / 256 s |
| Lighfe/agent-graph-kit | 333 | engineer-2 | 30 | 58 s | 43 s | 0 | 242 s / 257 s |
| Lighfe/agent-graph-kit | 333 | engineer-3 | 41 | 85 s | 127 s | 0 | 215 s / 173 s |
| Lighfe/agent-graph-kit | 334 | engineer-1 | 79 | 96 s | 94 s | 0 | 204 s / 206 s |
| Lighfe/agent-graph-kit | 335 | engineer-1 | 33 | 86 s | 38 s | 0 | 214 s / 262 s |
| Lighfe/agent-graph-kit | 336 | engineer-1 | 106 | 71 s | 141 s | 0 | 229 s / 159 s |
launches with calls outside the window: 1

In issue 326, `engineer-1`, the last tokens are late: the first tokens of `engineer-2` came before its marker and went to
the newest launch of the role, which is the rule of issue #335.

Why calls can be before the first or after the last tokens:

- Before: the first tokens can be recorded before the marker of the launch, so they do not count for it. The next ones
  come after the next model request. The largest distance is 240 s
- After: a launch ends with a model request, whose tokens are recorded after all its calls. The last call comes after the last
  tokens when that request was not recorded for the launch. Looked at one by one: in issue 334, `engineer-1` (103 s), and issue 336,
  `engineer-1` (150 s), the token counter has no sample after the last requests, and the stored data end there, as the stack was stopped
- Limit: the window has no call that is more than 5 minutes away from these tokens. That needs a call of about 4 minutes or
  more right after tokens without the launch, or a stack that is stopped before the tokens after a long call. No stored
  launch has it. `SKILL.md`, the two panel descriptions and the spec say the limit

## (e) The issue bars add up to the stage total

`show.py` runs the queries of the two panels ("panel 1" is the stage total of "Tokens per stage, by role", in millions),
the launch list next to the table, and the window. The first bar numbers are the sum of the totals and the sum of the
segments of all bars:

```
324 list [] table []
315 list ['engineer-2', 'pm-4', 'qa-1'] table ['engineer-2', 'pm-4', 'qa-1']
    engineer-2 3745095 1921 from 1794652184
    pm-4 3746475 601 from 1794652124
    qa-1 3744795 601 from 1794653804
333 list ['engineer-1', 'engineer-2', 'engineer-3'] table ['engineer-1', 'engineer-2', 'engineer-3']
    engineer-1 13395 2941 from 1798382864
    engineer-2 10575 2641 from 1798385984
    engineer-3 7455 2521 from 1798389224
334 list ['engineer-1'] table ['engineer-1']
    engineer-1 3675 2881 from 1798392644
335 list ['engineer-1'] table ['engineer-1']
    engineer-1 1035 1261 from 1798396904
(empty) list [] table []
308 panel 1 ['25.224148'] bars 25.224148 segments 25.224148 [('08 · 315 · Monitoring ', 11.329034), ('10 · 324 · Monitor: Cl', 0.311019), ('no issue (stage work)', 13.584095)] pending 8
332 panel 1 ['9.322985'] bars 9.322985000000001 segments 9.322985 [('01 · 325 · Setup: chec', 1.320475), ('02 · 326 · Release cha', 10.121736), ('03 · 327 · Monitor: al', -5.772473), ('04 · 328 · Tests: mark', -1.814862), ('05 · 329 · Docs: Lovab', 2.938777), ('06 · 330 · README: pur', 5.447085), ('07 · 331 · README: new', -3.351725), ('no issue (stage work)', 0.433972)] pending 0
342 panel 1 ['1.61372'] bars 1.61372 segments 1.61372 [('no issue (stage work)', 1.61372)] pending 5
348 panel 1 ['21.237888'] bars 21.237887999999998 segments 21.237888 [('05 · 333 · Monitor: ac', 11.800277), ('06 · 334 · History boa', 6.351912), ('07 · 335 · Boards: lau', 3.188986), ('no issue (stage work)', -0.103287)] pending 15
 panel 1 [] bars 0 segments 0 [] pending 0
```

Before, the bars added up to 11.640053 M for stage 308 and to 8.889013 M for stage 332. The bars below 0 are old values
from before issue #343. They are in both sums.

## (f) Live run: the engineer's own launch

The stack was down before. `board.py up` started it at 19:20 UTC, at the start of the engineer launch of issue 336.

The launch in the list and in the table, on the history board:

```
opened with the stage: {'stage': '348', 'issue': '336', 'launch': 'engineer-1'} | launch list: ['engineer-1'] | table rows: [('engineer', '0')]
issue 336 picked: {'stage': '348', 'issue': '336', 'launch': 'engineer-1'} | launch list: ['engineer-1'] | table rows: [('engineer', '0')]
```

Its steps, against the calls of this launch in Loki at the start of the script:

```
issue 336, engineer-1: subagents 1, calls in Loki 91, first 12-27 19:20:42, last 12-27 20:04:54
  opened, chart: window 12-27 19:17:17 to 12-27 20:06:00 | 205 s before the first call, 66 s after the last | calls 91
  opened, table: window 12-27 19:17:17 to 12-27 20:06:00 | 205 s before the first call, 66 s after the last | calls 91
  after a reload, chart: window 12-27 19:17:16 to 12-27 20:06:34 | 206 s before the first call, 100 s after the last | calls 91
  after a reload, table: window 12-27 19:17:16 to 12-27 20:06:34 | 206 s before the first call, 100 s after the last | calls 91
  after the refresh button, chart: window 12-27 19:17:16 to 12-27 20:07:08 | 206 s before the first call, 134 s after the last | calls 91
  after the refresh button, table: window 12-27 19:17:16 to 12-27 20:07:08 | 206 s before the first call, 134 s after the last | calls 91
```

A launch in work has a window that ends now. More calls than counted before are calls made while the script ran.

The second engineer launch, with the margins of 5 minutes (the stack was down before and started at 20:25 UTC, during the launch;
the calls before that are not recorded):

```
issue 336, engineer-2: subagents 1, calls in Loki 17, first 12-27 20:25:45, last 12-27 20:31:34
  opened, chart: window 12-27 20:21:47 to 12-27 20:31:51 | 238 s before the first call, 18 s after the last | calls 18
  opened, table: window 12-27 20:21:47 to 12-27 20:31:51 | 238 s before the first call, 18 s after the last | calls 18
  after a reload, chart: window 12-27 20:21:48 to 12-27 20:32:27 | 238 s before the first call, 53 s after the last | calls 18
  after a reload, table: window 12-27 20:21:48 to 12-27 20:32:27 | 238 s before the first call, 53 s after the last | calls 18
  after the refresh button, chart: window 12-27 20:21:46 to 12-27 20:32:59 | 239 s before the first call, 85 s after the last | calls 18
  after the refresh button, table: window 12-27 20:21:46 to 12-27 20:32:59 | 239 s before the first call, 85 s after the last | calls 18
```

The Telemetry panels of the live board over the last hour:

```
range: 1 h
stored: Claude requests 41 | Codex websocket requests 0 | lines {'added': 671, 'removed': 139} | commits {'': 2} | pull requests {}
panel 22 A Claude: step 60 s, 28 points, highest 3, sum of the points 41.00, times the step 41.00
panel 22 B Codex: no data
panel 26 A added: step 900 s, 5 points, highest 815, sum of the points 2742.00, times the step 685.50
panel 26 A removed: step 900 s, 5 points, highest 0, sum of the points 0.00, times the step 0.00
panel 27 A commits: step 900 s, 5 points, highest 2, sum of the points 10.00, times the step 2.50
panel 27 B pull requests: no data
```

The panel has all 41 requests of the hour. For lines and commits, "times the step" does not fit a range of one hour: each
point holds the hour before it, also the part before the range. The points are 15 minutes apart, and the last one was at
20:00. The 153 added and 139 removed lines of an export at 20:02 are not in it; the point of 20:15 has them (671 added and 139 removed lines, the stored numbers).

The points of "API requests per minute" over 7 days, one by one against the events in Loki (`last.py`):

```
== aligned end | read at 27 20:11:31
   points: 23 | other than the events in Loki: 0 | sum: 143 | last points (time, panel, Loki): [('27 19:30:00', 16.0, 16), ('27 19:40:00', 5.0, 5), ('27 19:50:00', 4.0, 4), ('27 20:00:00', 11.0, 11)]
== end +250 s | read at 27 20:11:40
   points: 25 | other than the events in Loki: 0 | sum: 150 | last points (time, panel, Loki): [('27 19:50:00', 4.0, 4), ('27 20:00:00', 11.0, 11), ('27 20:10:00', 5.0, 5), ('27 20:20:00', 2.0, 2)]
== now | read at 27 20:11:50
   points: 25 | other than the events in Loki: 0 | sum: 150 | last points (time, panel, Loki): [('27 19:50:00', 4.0, 4), ('27 20:00:00', 11.0, 11), ('27 20:10:00', 5.0, 5), ('27 20:20:00', 2.0, 2)]
```

Every point is equal to the count in Loki. With "now" as the end, Grafana draws one more point for the newest events. When
an absolute range ends exactly on a step ("aligned end"), it leaves out the last point; the old panel had the same.

After the check `board.py down` stopped the stack.

## The commands

`<skill>` is `plugin/skills/monitor`, `<tmp>` a folder outside the repo with the scripts, `<tmp>/old-boards` the boards of
`0cd7816`, `<tmp>/empty.yml` the line `global: {}`.

```
docker network create agk336
docker run --rm --user 0 --network none -v agk-monitor_prometheus-data:/src:ro -v agk336-prom:/dst --entrypoint sh prom/prometheus:v3.15.0 -c 'cp -a /src/. /dst/; rm -f /dst/lock'
docker run --rm --user 0 --network none -v agk-monitor_loki-data:/src:ro -v agk336-loki:/dst --entrypoint sh prom/prometheus:v3.15.0 -c 'cp -a /src/. /dst/'
docker run -d --name agk336-prom --network agk336 --network-alias prometheus -p 127.0.0.1:19090:9090 -v <tmp>/empty.yml:/etc/prometheus/prometheus.yml:ro -v agk336-prom:/prometheus prom/prometheus:v3.15.0 --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/prometheus --storage.tsdb.retention.time=3650d
docker run -d --name agk336-loki --network agk336 --network-alias loki -p 127.0.0.1:13100:3100 -v <skill>/otel/loki.yaml:/etc/loki/loki.yaml:ro -v agk336-loki:/loki grafana/loki:3.7.8 -config.file=/etc/loki/loki.yaml
# two Grafanas: port 13001 with <boards> = <tmp>/old-boards, port 13000 with <boards> = <skill>/grafana/boards
docker run -d --network agk336 -p 127.0.0.1:<port>:3000 -e GF_SECURITY_ADMIN_PASSWORD=replay -e GF_ANALYTICS_REPORTING_ENABLED=false -e GF_PLUGINS_PREINSTALL_AUTO_UPDATE=false -e AGK_PROMETHEUS_URL=http://prometheus:9090 -e AGK_LOKI_URL=http://loki:3100 -v <skill>/grafana/provisioning/datasources:/etc/grafana/provisioning/datasources:ro -v <skill>/grafana/provisioning/dashboards:/etc/grafana/provisioning/dashboards:ro -v <boards>:/var/lib/agk-boards:ro grafana/grafana:13.2.4
# the rules of today over the stored counters, on port 19092 with the same Prometheus options
docker run --rm --user 0 --network agk336 -v <skill>/otel/rules/agk.yml:/r/agk.yml:ro -v agk336-new:/out --entrypoint promtool prom/prometheus:v3.15.0 tsdb create-blocks-from rules --start 1794576000 --end 1798402800 --url http://agk336-prom:9090 --output-dir /out --eval-interval 60s /r/agk.yml
P=Lighfe/agent-graph-kit
python3 show.py http://127.0.0.1:19090 http://127.0.0.1:13100 1798399200 <skill>/grafana/boards
# for each <from> <to>: 1794528000 1795132800, 1797800000 1798404800, 1794528000 1797120000, 1794528000 1798416000, 1767000000 1798416000
uv run --with playwright python telemetry.py http://127.0.0.1:<port> replay http://127.0.0.1:19090 http://127.0.0.1:13100 $P <from> <to>
uv run --with playwright python clicks.py http://127.0.0.1:<port> replay $P
uv run --with playwright python window.py http://127.0.0.1:<port> replay http://127.0.0.1:19090 http://127.0.0.1:13100 $P 348 334 engineer-1 70
python3 margins.py http://127.0.0.1:19090
python3 margins.py http://127.0.0.1:19090 http://127.0.0.1:19092   # with the tokens from port 19092
uv run --script <skill>/board.py up
uv run --with playwright python window.py http://127.0.0.1:3000 <password file> http://127.0.0.1:9090 http://127.0.0.1:3100 $P 348 336 engineer-1 20   # second launch: engineer-2
uv run --with playwright python telemetry.py http://127.0.0.1:3000 <password> http://127.0.0.1:9090 http://127.0.0.1:3100 $P <now - 3600> <now>
uv run --script <skill>/board.py down
```

The own containers, the network and the volumes `agk336-*`, with the copy of the stored data, were deleted at the end.

## The scripts

`margins.py` takes the function `get` of `events.py`: all events of a LogQL query, read in parts of 6 hours.

`show.py`:

```python
"""show.py <prom> <loki> <time> <boards folder>: the new queries on the stored data."""
import json, sys, urllib.parse, urllib.request
PROM, LOKI, T, B = sys.argv[1:5]
T = int(T)


def q(e, t=T):
    data = urllib.parse.urlencode({'query': e, 'time': t}).encode()
    return json.load(urllib.request.urlopen(PROM + '/api/v1/query', data, timeout=200))['data']['result']


h = json.load(open(f'{B}/history.json'))
V = {v['name']: v['query']['query'][len('query_result('):-1] for v in h['templating']['list']}
P = {p['id']: {t['refId']: t['expr'] for t in p['targets']} for p in h['panels']}


def fill(e, **kw):
    e = e.replace('$__range', '365d')
    for k, v in kw.items():
        e = e.replace('$' + k, v)
    return e


pr = 'Lighfe/agent-graph-kit'
for issue in ('324', '315', '333', '334', '335', ''):
    names = sorted(r['metric']['launch'] for r in q(fill(V['launch'], project=pr, issue=issue)))
    table = sorted({r['metric']['launch'] for r in q(fill(P[7]['A'], project=pr, issue=issue))})
    print(issue or '(empty)', 'list', names, 'table', table)
    for n in names:
        ago = q(fill(V['launch_ago'], project=pr, issue=issue, launch=n))
        span = q(fill(V['launch_span'].replace('$launch_ago', ago[0]['value'][1]), project=pr, issue=issue, launch=n))
        print('   ', n, ago[0]['value'][1], span[0]['value'][1], 'from', T - int(ago[0]['value'][1]) - int(span[0]['value'][1]))
for stage in ('308', '332', '342', '348', ''):
    one = [r for r in q(fill(P[1]['A'], project=pr)) if r['metric']['stage'] == stage and r['metric']['role'] == 'total']
    bars = q(fill(P[4]['A'], project=pr, stage=stage))
    tot = [(r['metric']['slot'][:22], round(float(r['value'][1]), 6)) for r in bars if r['metric']['role'] == 'total']
    seg = sum(float(r['value'][1]) for r in bars if r['metric']['role'] not in ('total', 'pending'))
    print(stage, 'panel 1', [r['value'][1] for r in one], 'bars', sum(v for _, v in tot), 'segments', seg, sorted(tot),
          'pending', sum(r['metric']['role'] == 'pending' for r in bars))
```

`telemetry.py`:

```python
"""Issue #336: the values that Grafana draws in the three changed Telemetry panels.
telemetry.py <Grafana> <password> <Prometheus> <Loki> <project> <from> <to> (seconds). Reads the answers that the page gets."""
import glob, json, os, sys, urllib.parse, urllib.request
from playwright.sync_api import sync_playwright
URL, PASSWORD, PROM, LOKI, PROJECT, A, B = sys.argv[1:8]
A, B = int(A), int(B)
W = os.path.dirname(os.path.abspath(__file__))
CHROME = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")))[-1]


def get(url, **q):
    return json.load(urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(q)}", timeout=100))["data"]["result"]


def loki(sel):
    """the number of events, one by one"""
    n, t = 0, A
    while t < B:
        e = min(t + 21600, B)
        n += sum(len(s["values"]) for s in get(LOKI + "/loki/api/v1/query_range", query=sel, start=t * 10**9, end=e * 10**9, limit=5000)); t = e
    return n


def counter(name, by):
    """the stored samples one by one: each value less the one before it, in full after a pause of 5 minutes or a fall"""
    out, prev = {}, {}
    t = A
    while t < B:
        t += 86400
        for s in get(PROM + "/api/v1/query", query=f'{name}{{agk_project="{PROJECT}"}}[1d]', time=t):
            key = json.dumps(s["metric"], sort_keys=True)
            for at, v in s["values"]:
                v = float(v); last = prev.get(key)
                add = v - last[1] if last and at - last[0] <= 330 and v >= last[1] else v
                if A < at <= B:
                    out[s["metric"].get(by, "")] = out.get(s["metric"].get(by, ""), 0) + add
                prev[key] = (at, v)
    return {k: round(v) for k, v in out.items()}


print(f"range: {(B - A) / 86400:.0f} days" if B - A > 86400 else f"range: {(B - A) / 3600:.0f} h")
print("stored: Claude requests", loki(f'{{agk_project="{PROJECT}"}} |= "claude_code.api_request"'), "| Codex websocket requests",
      loki(f'{{agk_project="{PROJECT}"}} | event_name="codex.websocket_request"'), "| lines", counter("claude_code_lines_of_code_count_total", "type"),
      "| commits", counter("claude_code_commit_count_total", "x"), "| pull requests", counter("claude_code_pull_request_count_total", "x"))
with sync_playwright() as p:
    c = p.chromium.launch(executable_path=CHROME).new_context(viewport={"width": 1300, "height": 600}, timezone_id="UTC")
    assert c.request.post(f"{URL}/login", data={"user": "admin", "password": PASSWORD}).ok
    for panel, unit in ((22, 60), (26, 3600), (27, 3600)):
        if panel == 22 and B - A > 721 * 3600:
            continue  # Loki refuses a query of more than 721 hours
        page, answers = c.new_page(), []
        page.on("response", lambda r: answers.append(r) if "/api/ds/query" in r.url else None)
        page.goto(f"{URL}/d/agk-live/now?var-project={PROJECT}&var-stage=348&from={A * 1000}&to={B * 1000}&viewPanel=panel-{panel}")
        page.wait_for_timeout(9000)
        seen = {}  # Grafana asks Loki in parts of a day, so the points of all answers together
        for r in answers:
            for ref, res in r.json()["results"].items():
                q = [x for x in json.loads(r.request.post_data)["queries"] if x["refId"] == ref][0]
                if panel == 22 and q["datasource"]["uid"] != "agk-loki" or panel != 22 and "claude_code" not in q.get("expr", ""):
                    continue
                name = q.get("legendFormat", "")
                seen.setdefault((ref, name), [0, []])
                for f in res.get("frames") or []:
                    if len(f["schema"]["fields"]) < 2:
                        continue
                    label = f["schema"]["fields"][1].get("labels", {}).get("type")
                    got = seen.setdefault((ref, label or name), [0, []])
                    got[0] = f["schema"]["fields"][0].get("config", {}).get("interval", 0) / 1000 or q["intervalMs"] / 1000
                    got[1] += [v for v in f["data"]["values"][1] if v is not None]
        for (ref, name), (step, vs) in sorted(seen.items()):
            if vs or "{{" not in name:
                print(f"panel {panel} {ref} {name}: " + (f"step {step:.0f} s, {len(vs)} points, highest {max(vs):.3g}, sum of the points {sum(vs):.2f}, times the step {sum(vs) * step / unit:.2f}" if vs else "no data"))
        page.screenshot(path=f"{W}/tel-{URL[-5:]}-{panel}-{(B - A) // 86400}.png"); page.close()
```

`clicks.py`:

```python
"""Issue #336: the filters of the history board after opening, picking and clicking. clicks.py <Grafana> <password> <project>"""
import glob, os, re, sys, urllib.parse
from playwright.sync_api import sync_playwright
URL, PASSWORD, PROJECT = sys.argv[1:4]
W = os.path.dirname(os.path.abspath(__file__))
CHROME = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")))[-1]
NAMES = ("stage", "issue", "launch")


def state(page, wait=7000):
    page.wait_for_timeout(wait)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(page.url).query, keep_blank_values=True)
    return {n: q.get(f"var-{n}", ["(not in the URL)"])[0] for n in NAMES}


def rows(page):
    return page.evaluate("""() => { const t = [...document.querySelectorAll('section')].find(s => (s.getAttribute('data-testid') || '').endsWith('Launches of the issue'));
        return t ? [...t.querySelectorAll('[role="row"]')].slice(1).map(r => [...r.querySelectorAll('[role="gridcell"]')].map(c => c.innerText.trim())) : null }""")


def options(page, name):
    box = page.locator('[data-testid="data-testid template variable"]').filter(has=page.locator(f'[data-testid$="submenu Label {name}"]')).locator("input")
    box.first.click(); page.wait_for_timeout(1200)
    out = [x.strip() for x in page.locator('[role="option"]').all_inner_texts()]
    return out


def pick(page, name, value):
    options(page, name)
    page.locator('[role="option"]').filter(has_text=re.compile(f"^{value}$")).first.click()


def show(page, what, listed=True):
    s = state(page)
    line = f"{what}: {s}"
    if listed:
        o = options(page, "launch"); page.keyboard.press("Escape")
        line += f" | launch list: {o}"
    r = rows(page)
    print(line, "| table rows:", [(x[1], x[4]) for x in r] if r else r)


def bar(page, title, at, link):
    """Click on a bar: at is the share of the width of the plot."""
    p = page.locator(f'[data-testid="data-testid Panel header {title}"]')
    p.scroll_into_view_if_needed(); page.wait_for_timeout(1500)
    b = p.locator(".u-over").bounding_box()
    for y in (0.99, 0.97, 0.9, 0.8, 0.6):
        page.mouse.move(b["x"] + b["width"] * at, b["y"] + b["height"] * y); page.wait_for_timeout(400)
        page.mouse.click(b["x"] + b["width"] * at, b["y"] + b["height"] * y); page.wait_for_timeout(900)
        a = page.get_by_text(link, exact=True)
        if a.count():
            page.screenshot(path=f"{W}/click.png")
            tip = page.locator('[data-testid="viz-tooltip-wrapper"], [id="grafana-portal-container"]').first.inner_text().split("\n")
            print("   hover:", " ".join(x for x in tip if x)[:260])
            a.first.click(); return
    page.screenshot(path=f"{W}/noclick.png")
    raise SystemExit(f"no link on {title} at {at}")


if __name__ == "__main__":
    with sync_playwright() as p:
        c = p.chromium.launch(executable_path=CHROME).new_context(viewport={"width": 1800, "height": 3300}, timezone_id="UTC")
        assert c.request.post(f"{URL}/login", data={"user": "admin", "password": PASSWORD}).ok
        page = c.new_page()
        base = f"{URL}/d/agk-history/stages"
        page.goto(base + f"?var-project={PROJECT}"); show(page, "opened with only a project")
        page.goto(f"{base}?var-project={PROJECT}&var-stage=308"); show(page, "opened with stage 308")
        pick(page, "issue", "315"); show(page, "issue 315 picked from the list")
        pick(page, "issue", "324"); show(page, "issue 324 picked from the list")
        pick(page, "issue", "315"); state(page); pick(page, "launch", "qa-1"); show(page, "issue 315 and launch qa-1 picked")
        pick(page, "stage", "348"); show(page, "stage 348 picked from the list")
        page.goto(f"{base}?var-project={PROJECT}&var-stage=308&var-issue=315&var-launch=qa-1"); show(page, "opened with 308, 315, qa-1")
        bar(page, "Selected stage: tokens per issue, by role", float(os.environ.get("AT324", 0.87)), "Launches of this issue"); show(page, "click on the bar of issue 324")
        page.goto(f"{base}?var-project={PROJECT}&var-stage=308&var-issue=315&var-launch=qa-1"); state(page)
        bar(page, "Selected stage: tokens per issue, by role", 0.96, "Launches of this issue"); show(page, "click on the bar without an issue")
        page.screenshot(path=f"{W}/noissue.png")
        page.reload(); show(page, "the same after a reload")
        page.goto(f"{base}?var-project={PROJECT}&var-stage=308&var-issue=315&var-launch=qa-1"); state(page)
        bar(page, "Tokens per stage, by role", float(os.environ.get("AT348", 0.8)), "Select this stage"); show(page, "click on a stage bar")
        page.goto(f"{base}?var-project={PROJECT}&var-stage=308&var-issue=324&var-launch=engineer-1"); show(page, "engineer-1 of issue 324 written into the URL")
```

`window.py`:

```python
"""Issue #336: the window of "Steps of the launch" as Grafana asks for it, against all stored calls of the launch.
window.py <Grafana> <password file or password> <Prometheus> <Loki> <project> <stage> <issue> <launch> [<seconds to wait before the reload>]"""
import glob, json, os, sys, time, urllib.parse, urllib.request
from playwright.sync_api import sync_playwright
URL, PASSWORD, PROM, LOKI, PROJECT, STAGE, ISSUE, LAUNCH = sys.argv[1:9]
WAIT = int((sys.argv[9:] or [90])[0])
if os.path.exists(PASSWORD):
    PASSWORD = open(PASSWORD).read().strip()
W = os.path.dirname(os.path.abspath(__file__))
CHROME = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")))[-1]
hm = lambda t: time.strftime("%m-%d %H:%M:%S", time.gmtime(t))


def get(url, **q):
    return json.load(urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(q)}", timeout=100))["data"]["result"]


now = int(time.time())
agents = {r["metric"]["agent_id"] for r in get(PROM + "/api/v1/query", query=f'last_over_time(agk_launch_agent{{agk_project="{PROJECT}",issue="{ISSUE}",launch="{LAUNCH}"}}[365d])', time=now)}
assert agents
calls, t = [], now - 20 * 86400
while t < now:
    for s in get(LOKI + "/loki/api/v1/query_range", query=f'{{agk_project="{PROJECT}"}} |~ "claude_code.(tool_result|api_request)" | agent_id=~"{"|".join(agents)}"', start=t * 10**9, end=min(t + 21600, now) * 10**9, limit=5000):
        calls += [int(v[0]) / 1e9 for v in s["values"]]
    t += 21600
calls.sort()
print(f"issue {ISSUE}, {LAUNCH}: subagents {len(agents)}, calls in Loki {len(calls)}, first {hm(calls[0])}, last {hm(calls[-1])}")
with sync_playwright() as p:
    c = p.chromium.launch(executable_path=CHROME).new_context(viewport={"width": 1800, "height": 3300}, timezone_id="UTC")
    assert c.request.post(f"{URL}/login", data={"user": "admin", "password": PASSWORD}).ok
    page, asked = c.new_page(), []
    page.on("response", lambda r: asked.append(r) if "/api/ds/query" in r.url else None)
    for i, what in enumerate(("opened", "after a reload", "after the refresh button")):
        if i:
            page.wait_for_timeout(WAIT * 1000)
        asked.clear()
        if i == 0:
            page.goto(f"{URL}/d/agk-history/stages?var-project={PROJECT}&var-stage={STAGE}&var-issue={ISSUE}&var-launch={LAUNCH}")
        elif i == 1:
            page.reload()
        else:
            page.get_by_test_id("data-testid RefreshPicker run button").click()
        page.wait_for_timeout(15000)
        last = {}
        for r in asked:  # what the panels asked for, in order; the last answer is what they show
            q = json.loads(r.request.post_data)
            if "agk_target" not in q["queries"][0].get("expr", ""):
                continue
            k = "table" if "agk_tool=" in q["queries"][0]["expr"] else "chart"
            n = 0
            for res in r.json()["results"].values():
                for f in res.get("frames") or []:
                    n += len(f["data"]["values"][0]) if f["data"]["values"] else 0
            last.setdefault(k, []).append((int(q["from"]) / 1000, int(q["to"]) / 1000, n))
        for k, asks in sorted(last.items()):
            a, b, n = asks[-1]
            print(f"  {what}, {k}: window {hm(a)} to {hm(b)} | {calls[0] - a:.0f} s before the first call, {b - calls[-1]:.0f} s after the last | calls {n}"
                  + ("" if len(asks) == 1 else " | asked before: " + ", ".join(f"{hm(x)} to {hm(y)} ({m})" for x, y, m in asks[:-1])))
        if i == 0:
            page.screenshot(path=f"{W}/steps-{ISSUE}-{LAUNCH}.png")
```

`margins.py`:

```python
"""Per launch: times of first/last call vs first/last fitting token sample. margins.py <prom> [<prom with the tokens>]"""
import json,sys,re,collections,urllib.parse,urllib.request
sys.path.insert(0,__file__.rsplit('/',1)[0])
from events import get
P=sys.argv[1]; TOKENS=sys.argv[-1]; A,B=1794500000,1798403100
def q(e,t,P=P):
    return json.load(urllib.request.urlopen(P+'/api/v1/query?'+urllib.parse.urlencode({'query':e,'time':t}),timeout=100))['data']['result']
ROLE={'pm':'pm','software-engineer':'engineer','frontend-engineer':'engineer','qa-engineer':'qa-claude','planner':'planner'}
def raw(sel,P=P):
    out=collections.defaultdict(list);t=A
    while t<B:
        t+=86400
        for s in q(sel+'[1d]',t,P):
            m=s['metric']; k=(m.get('agk_project'),m.get('issue',''),m.get('role'),m.get('launch',''))
            out[k]+=[x[0] for x in s['values'] if float(x[1])!=0 or sel=='agk_marker']
    return {k:sorted(set(v)) for k,v in out.items()}
tok=raw('agk:tokens:1m',TOKENS); mark=raw('agk_marker')
ev=get('{agk_project=~".+"} |~ "claude_code.(tool_result|api_request)" | agent_id!=""',A,B)
name={}; calls=collections.defaultdict(list)
for t,s,l in ev:
    if s.get('agent_name'): name[s['agent_id']]=s['agent_name'].split(':')[-1]
    calls[s['agk_project'],s['agent_id']].append(t)
fit={'pm':'pm','engineer':'engineer','qa-claude':'qa'}
print("| project | issue | launch | calls | first call before the first tokens | last call after the last tokens | calls outside the window | margin before / after the calls |\n|---|---|---|---|---|---|---|---|")
bad=0; rows=[]
for (p,a),ts in calls.items():
    r=ROLE.get(name.get(a),'other')
    if r not in fit: continue
    ks=[(sum(1 for m in ms if ts[0]-30<=m<=ts[-1]+30),k) for k,ms in mark.items() if k[0]==p and k[2]==r and k[3]]
    n,k=max(ks) if ks else (0,None)
    if not n or not tok.get(k): print(f"| {p} | {k[1] if n else '-'} | {k[3] if n else '-'} | {len(ts)} | no tokens under this launch | | | |"); continue
    s=tok[k]; lo,hi=s[0]-300,s[-1]+300; out=sum(not lo<=t<=hi for t in ts); bad+=bool(out)
    print(f"| {p} | {k[1]} | {k[3]} | {len(ts)} | {s[0]-ts[0]:.0f} s | {ts[-1]-s[-1]:.0f} s | {out} | {ts[0]-lo:.0f} s / {hi-ts[-1]:.0f} s |")
print("launches with calls outside the window:",bad)
```

`last.py`:

```python
"""Issue #336: the last points of "API requests per minute" (Claude, times the step in minutes) on the live board, against the events in Loki."""
import glob,json,os,sys,time,urllib.parse,urllib.request
from playwright.sync_api import sync_playwright
CHROME=sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")))[-1]
U="http://127.0.0.1:3000"; PW=open(os.path.expanduser("~/.local/state/agent-graph-kit/grafana-admin")).read().strip(); L="http://127.0.0.1:3100"
hm=lambda t: time.strftime("%d %H:%M:%S",time.gmtime(t))
def n(a,b):
    r=json.load(urllib.request.urlopen(L+"/loki/api/v1/query_range?"+urllib.parse.urlencode({"query":'{agk_project="Lighfe/agent-graph-kit"} |= "claude_code.api_request"',"start":int(a*1e9)+1,"end":int(b*1e9)+1,"limit":5000})))["data"]["result"]
    return sum(len(s["values"]) for s in r)
with sync_playwright() as p:
    c=p.chromium.launch(executable_path=CHROME).new_context(viewport={"width":1300,"height":600}); c.request.post(f"{U}/login",data={"user":"admin","password":PW})
    now=int(time.time()); N=now//600*600
    for name,rng in (("aligned end",f"from={(N-604800)*1000}&to={N*1000}"),("end +250 s",f"from={(N-604800+250)*1000}&to={(N+250)*1000}"),("now","from=now-7d&to=now")):
        page=c.new_page(); got=[]
        page.on("response",lambda r: got.append(r) if "/api/ds/query" in r.url and "count_over_time" in (r.request.post_data or "") else None)
        page.goto(f"{U}/d/agk-live/now?var-project=Lighfe/agent-graph-kit&var-stage=348&{rng}&viewPanel=panel-22"); page.wait_for_timeout(9000)
        pts={}; asks=[]
        for r in got:
            q=json.loads(r.request.post_data); x=[x for x in q["queries"] if x["refId"]=="A"]
            if not x: continue
            asks.append((int(q["from"])/1000,int(q["to"])/1000,x[0].get("step"),x[0]["intervalMs"]))
            for f in r.json()["results"]["A"].get("frames",[]):
                if len(f["data"]["values"])>1:
                    for t,v in zip(*f["data"]["values"]): pts.setdefault(t/1000,[]).append(v)
        print("==",name,"| read at",hm(time.time()))
        rows=[(hm(t),round(sum(v)*10,1),n(t-600,t)) for t,v in sorted(pts.items())]
        print("   points:",len(rows),"| other than the events in Loki:",sum(a!=b for _,a,b in rows),"| sum:",round(sum(a for _,a,_ in rows)),"| last points (time, panel, Loki):",rows[-4:])
        page.close()
```
