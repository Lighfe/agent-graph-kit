# Evidence for issue #333: active time per role

The QA sandbox has no Docker and no `promtool`. The checks that need Docker were run by the engineer and are
recorded here. QA reads this file and does not repeat them.

- Checked commit: `af286e1ca8ec6e5eb7e827903b3f2e20509daf30` (`facts.py`, the rules and the boards)
- Date: 2026-12-27
- Images: the pinned images of `compose.yaml`

After the checked commit only docs and tests change, so this command prints nothing:

```
git diff --stat af286e1ca8ec6e5eb7e827903b3f2e20509daf30 HEAD -- plugin/skills/monitor/facts.py plugin/skills/monitor/otel plugin/skills/monitor/grafana
```

This file holds no e-mail, account id, organization id, user id, session id, command text or file path from the
events: only roles, issue numbers, times and sums.

## (a) `promtool test rules` on `agk_test.yaml`: all cases pass

```
docker run --rm --network none -v "$PWD/plugin/skills/monitor/otel/rules":/r:ro --entrypoint promtool prom/prometheus:v3.15.0 test rules --junit=/dev/stdout /r/agk_test.yaml
```

Full output:

```
  SUCCESS

<testsuites><testsuite name="/r/agk_test.yaml" tests="21" failures="0" errors="0" skipped="0" timestamp="2026-12-27T15:44:32"><testcase name="tokens_go_to_marker_issue"></testcase><testcase name="active_subagent_with_marker"></testcase><testcase name="active_orchestrator_next_to_a_subagent"></testcase><testcase name="codex_cached_input_split"></testcase><testcase name="stage_level_without_issue"></testcase><testcase name="no_marker_keeps_data"></testcase><testcase name="active_no_marker_keeps_data"></testcase><testcase name="active_long_tool_call_in_full"></testcase><testcase name="active_first_value_and_quiet_minutes"></testcase><testcase name="active_restart_with_a_new_run"></testcase><testcase name="active_restart_with_a_new_run_and_a_higher_value"></testcase><testcase name="active_restart_in_the_same_series"></testcase><testcase name="active_pause_without_restart"></testcase><testcase name="active_codex_next_to_claude"></testcase><testcase name="active_codex_at_most_60"></testcase><testcase name="tokens_restart_lower_value_after_pause"></testcase><testcase name="tokens_restart_higher_value_after_pause"></testcase><testcase name="tokens_short_pause_is_no_restart"></testcase><testcase name="tokens_restart_fall_without_pause"></testcase><testcase name="codex_restart_after_pause"></testcase><testcase name="runaway_issue_sum_after_restarts"></testcase></testsuite></testsuites>
EXIT: 0
```

## (b) Stored events of real launches through the whole path

The volume `agk-monitor_loki-data` was mounted read-only and copied into an own volume while the stack was down. An
own Loki served the copy. `replay.py` (below) read the events of real launches of 2026-11-15 from it and sent them
again with new times, in real time, to an own Collector, with the config files of the skill:

```
stored copy -> replay.py -> Collector -> Loki -> facts.py -> Prometheus (agk.yml)
```

`facts.py` read a fake `gh`, whose launch receipts appeared when each launch started; so the marker came through
`facts.py` and the scrape, with their real delay. Two projects ran side by side:

- `own/launches` (stage 72): one PM, one engineer and one `qa-engineer` launch, 3 minutes apart
- `own/real-gaps` (stage 71): 29 minutes of one session as they were, with the orchestrator and the real pauses
  between the launches (11 s, 5 min, 19 s)

`wall-clock` is from the start of the first call to the end of the last one. `union` is computed by `replay.py`
directly from the events, not with the code of `facts.py`. `active` is the query of the launches table, with `1h`
for `$__range`. The limit is 10 % of the union or 15 s, whichever is larger.

Commands (`<skill>` is `plugin/skills/monitor`, `<tmp>` a folder outside the repo):

```
docker volume create agk333-src
docker run --rm --user 0 --network none -v agk-monitor_loki-data:/src:ro -v agk333-src:/dst --entrypoint sh prom/prometheus:v3.15.0 -c 'cp -a /src/. /dst/'
docker run -d --name agk333-src-loki -p 127.0.0.1:13100:3100 -v <skill>/otel/loki.yaml:/etc/loki/loki.yaml:ro -v agk333-src:/loki grafana/loki:3.7.8 -config.file=/etc/loki/loki.yaml
docker network create agk333 >/dev/null
GW=$(docker network inspect agk333 --format '{{(index .IPAM.Config 0).Gateway}}')
echo "[{\"targets\": [\"$GW:19464\"]}]" > <tmp>/targets.json; chmod 644 <tmp>/targets.json
docker volume create agk333-loki >/dev/null; docker volume create agk333-prom >/dev/null
docker run -d --name agk333-loki --network agk333 --network-alias loki -p 127.0.0.1:23100:3100 -v <skill>/otel/loki.yaml:/etc/loki/loki.yaml:ro -v agk333-loki:/loki grafana/loki:3.7.8 -config.file=/etc/loki/loki.yaml
docker run -d --name agk333-prom --network agk333 --network-alias prometheus -p 127.0.0.1:29090:9090 -v <skill>/otel/prometheus.yml:/etc/prometheus/prometheus.yml:ro -v <skill>/otel/rules:/etc/prometheus/rules:ro -v <tmp>/targets.json:/etc/prometheus/targets/facts.json:ro -v agk333-prom:/prometheus prom/prometheus:v3.15.0 --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/prometheus --web.enable-remote-write-receiver
docker run -d --name agk333-collector --network agk333 -p 127.0.0.1:24318:4318 -e 'AGK_PROJECT_PATTERN=^(own/real-gaps|own/launches)$' -e AGK_PROMETHEUS_WRITE_URL=http://prometheus:9090/api/v1/write -e AGK_LOKI_OTLP_URL=http://loki:3100/otlp -v <skill>/otel/collector.yaml:/etc/otelcol/collector.yaml:ro otel/opentelemetry-collector-contrib:0.161.0 --config=/etc/otelcol/collector.yaml
echo "$GW" > <tmp>/gw
XDG_STATE_HOME=<tmp>/xdg PATH=<tmp>/bin:$PATH python3 <skill>/facts.py --host <gateway of agk333> --port 19464 --loki http://127.0.0.1:23100
python3 -I <tmp>/replay.py
python3 <tmp>/measure.py <skill>/grafana/boards panels
```

Output of `replay.py`:

```
own/real-gaps [{"issue": 900, "launch": "pm-1", "wall": 201.0, "union": 200.5, "events": 49}, {"issue": 900, "launch": "engineer-1", "wall": 835.3, "union": 595.7, "events": 78}, {"issue": 900, "launch": "qa-1", "wall": 273.7, "union": 273.1, "events": 29}, {"issue": 901, "launch": "pm-1", "wall": 103.7, "union": 103.3, "events": 29}]
own/launches [{"issue": 910, "launch": "pm-1", "wall": 112.9, "union": 112.3, "events": 28}, {"issue": 910, "launch": "engineer-1", "wall": 960.1, "union": 950.9, "events": 84}, {"issue": 910, "launch": "qa-1", "wall": 273.7, "union": 273.1, "events": 29}]
start 15:44:32
end 16:15:12
```

Launches (output of `measure.py`, first part):

time of the queries (UTC): 2026-12-27 16:17:47

QUERY (panel "Launches of this stage", column active time): sum by (issue, role, launch) (sum_over_time(agk:active_seconds:1m{agk_project="own/launches",stage="72",issue!="",role!="orchestrator"}[1h]))

| issue | launch | role on the board | wall-clock s | union s | active s | difference s | limit s | in limit |
|---|---|---|---|---|---|---|---|---|
| 910 | pm-1 | pm | 112.9 | 112.3 | 112.3 | +0.0 | 15.0 | yes |
| 910 | engineer-1 | engineer | 960.1 | 950.9 | 950.9 | +0.0 | 95.1 | yes |
| 910 | qa-1 | qa-claude | 273.7 | 273.1 | 273.1 | +0.0 | 27.3 | yes |

other rows (role, launch: s): none

QUERY: sum by (role) (sum_over_time(agk:active_seconds:1m{agk_project="own/launches"}[1h]))
  {'pm': 112.3, 'engineer': 950.9, 'qa-claude': 273.1}

QUERY: min(min_over_time(agk:active_seconds:1m{agk_project="own/launches"}[1h]))
  5.783000000000001

QUERY (panel "Launches of this stage", column active time): sum by (issue, role, launch) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage="71",issue!="",role!="orchestrator"}[1h]))

| issue | launch | role on the board | wall-clock s | union s | active s | difference s | limit s | in limit |
|---|---|---|---|---|---|---|---|---|
| 900 | pm-1 | pm | 201.0 | 200.5 | 174.4 | -26.1 | 20.1 | NO |
| 900 | engineer-1 | engineer | 835.3 | 595.7 | 595.7 | +0.0 | 59.6 | yes |
| 900 | qa-1 | qa-claude | 273.7 | 273.1 | 273.1 | +0.0 | 27.3 | yes |
| 901 | pm-1 | pm | 103.7 | 103.3 | 99.2 | -4.1 | 15.0 | yes |

other rows (role, launch: s): {'900 pm, engineer-1': 20.8, '900 pm, qa-1': 4.1}

QUERY: sum by (role) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps"}[1h]))
  {'orchestrator': 62.9, 'pm': 303.8, 'engineer': 595.7, 'qa-claude': 273.1}

QUERY: min(min_over_time(agk:active_seconds:1m{agk_project="own/real-gaps"}[1h]))
  0.036999999999999034

What it shows:

- The seconds per role are the union: 112.3 of 112.3 s (pm), 950.9 of 950.9 s (engineer) and 273.1 of 273.1 s
  (qa-claude) in `own/launches`; 303.8 of 303.8 s, 595.7 of 595.7 s and 273.1 of 273.1 s in `own/real-gaps`. None is
  under `other`
- `own/launches`, one PM, one engineer and one `qa-engineer` launch with 3 minutes between them: each launch is inside
  the limit, with a difference of 0.0 s
- `own/real-gaps`: three of the four launches are inside the limit. **The PM launch of issue 900 is not: 174.4 of
  200.5 s, 26.1 s less, with a limit of 20.1 s.** Its seconds are counted, under the role `pm`, but not all in its row:
  - 20.8 s went to `engineer-1`. The engineer launch began 11 s after the PM launch ended, and the rule gives all
    seconds of one minute to the marker at the end of that minute
  - 5.4 s have no issue and no launch: they were recorded before the marker of the first launch reached Prometheus
    (GitHub is read every 30 s)
  - In the same way 4.1 s of the PM launch of issue 901 went to `qa-1`
- So a launch that follows another one within about a minute can lose up to about a minute to its neighbour. How much
  depends on where the minute of the rule falls: a run of the commit `12e2e79` on the same events had 18.2 s, 7.1 s and
  3.6 s in the wrong row, and every launch inside the limit. Clean rows per launch are issue #335
- No sample is below 0

## (c) The query of each panel, in the same run

Output of `measure.py`, second part, for the project `own/real-gaps`. The hidden queries B and the marker of query D
in "Launches of this stage" need three other stages of data, so B has no data and D gives 0 here.

```
PANEL live.json "Now", query C, instant
  sum(sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps"}[1h]) * on (agk_project, stage, issue, role, launch) agk_marker{agk_project="own/real-gaps"})
  -> {} 99.2

PANEL live.json "Active time per issue, by role", query A, instant
  (sum by (issue, role) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage="71",issue!=""}[1h])) * on (issue) group_left (slot) label_join(label_replace(label_replace(label_replace(agk_issue_info{agk_project="own/real-gaps",stage="71"},"ord","0$1","order","^(\\d)$"),"ord","$1","order","^(\\d\\d+)$"),"short","$1","title","^(.{0,20}).*"),"slot"," · ","ord","issue","short")) or (label_replace(label_join(label_replace(label_replace(label_replace(agk_issue_info{agk_project="own/real-gaps",stage="71"},"ord","0$1","order","^(\\d)$"),"ord","$1","order","^(\\d\\d+)$"),"short","$1","title","^(.{0,20}).*"),"slot"," · ","ord","issue","short") * 0, "role", "pending", "", "") unless on (issue) sum by (issue) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage="71",issue!=""}[1h]))) or label_replace(sum by (issue) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage="71",issue!=""}[1h])) * on (issue) group_left (slot) label_join(label_replace(label_replace(label_replace(agk_issue_info{agk_project="own/real-gaps",stage="71"},"ord","0$1","order","^(\\d)$"),"ord","$1","order","^(\\d\\d+)$"),"short","$1","title","^(.{0,20}).*"),"slot"," · ","ord","issue","short"), "role", "total", "", "")
  -> {issue=900, role=pm, slot=01 · 900 · replay 900} 199.2
  -> {issue=900, role=orchestrator, slot=01 · 900 · replay 900} 52.4
  -> {issue=900, role=engineer, slot=01 · 900 · replay 900} 595.7
  -> {issue=900, role=qa-claude, slot=01 · 900 · replay 900} 273.1
  -> {issue=901, role=pm, slot=02 · 901 · replay 901} 99.2
  -> {issue=901, role=orchestrator, slot=02 · 901 · replay 901} 7.2
  -> {issue=900, role=total, slot=01 · 900 · replay 900} 1120.6
  -> {issue=901, role=total, slot=02 · 901 · replay 901} 106.3

PANEL live.json "Active time per issue, by role", query B (hidden), instant
  (quantile(0.5, sum by (stage, issue) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage!="71",stage!="",issue!=""}[365d]))) and on () (count(count by (stage) (last_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage!="71",stage!=""}[365d]))) >= 3))
  -> no data

PANEL live.json "Timeline", query A, range, step 60 s
  ((sum(agk:active_seconds:1m{agk_project="own/real-gaps",stage="71",role="orchestrator"}) > 0) * 0 + 1)
  -> {} 8 points, max 1.0, last 1.0

PANEL live.json "Timeline", query B, range, step 60 s
  max by (slot) ((max by (issue) (((max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",role="orchestrator"}) * 1e10) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",role="pm"}) * 2e10) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",role="engineer"}) * 3e10) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",role="qa-codex"}) * 4e10) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",role="qa-claude"}) * 5e10) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",role="planner"}) * 6e10) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",role!~"orchestrator|pm|engineer|qa-codex|qa-claude|planner"}) * 7e10)) + ((max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",launch=~".*-2"}) * 1e9) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",launch=~".*-3"}) * 2e9) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",launch=~".*-4"}) * 3e9) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",launch=~".*-5"}) * 4e9) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",launch=~".*-6"}) * 5e9) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",launch=~".*-7"}) * 6e9) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",launch=~".*-8"}) * 7e9) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",launch=~".*-9"}) * 8e9) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!="",launch=~".*-\\d\\d+"}) * 9e9) or (max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!=""}) * 0)) + (clamp_max(round(sum by (issue, role, launch) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage="71",issue!=""}[1h] @ end())) / 60), 9999) * 1e5 or max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!=""}) * 0) + (clamp_max(round(sum by (issue, role, launch) (sum_over_time(agk:tokens:1m{agk_project="own/real-gaps",stage="71",issue!=""}[1h] @ end())) / 1e4), 99999) or max by (issue, role, launch) (agk_marker{agk_project="own/real-gaps",stage="71",issue!=""}) * 0)) * on (issue) group_left (slot) label_join(label_replace(label_replace(label_replace(agk_issue_info{agk_project="own/real-gaps",stage="71"},"ord","0$1","order","^(\\d)$"),"ord","$1","order","^(\\d\\d+)$"),"short","$1","title","^(.{0,20}).*"),"slot"," · ","ord","issue","short")) or (label_join(label_replace(label_replace(label_replace(agk_issue_info{agk_project="own/real-gaps",stage="71"},"ord","0$1","order","^(\\d)$"),"ord","$1","order","^(\\d\\d+)$"),"short","$1","title","^(.{0,20}).*"),"slot"," · ","ord","issue","short") * 0))
  -> {slot=01 · 900 · replay 900} 33 points, max 50000500045.0, last 0.0
  -> {slot=02 · 901 · replay 901} 33 points, max 20000200036.0, last 20000200036.0

PANEL live.json "Launches of this stage", query C, instant
  sum by (key) (label_join(sum by (issue, role, launch) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage="71",issue!="",role!="orchestrator"}[1h])), "key", "/", "issue", "role", "launch"))
  -> {key=900/pm/pm-1} 174.4
  -> {key=900/pm/engineer-1} 20.8
  -> {key=900/engineer/engineer-1} 595.7
  -> {key=900/qa-claude/qa-1} 273.1
  -> {key=900/pm/qa-1} 4.1
  -> {key=901/pm/pm-1} 99.2

PANEL live.json "Launches of this stage", query D, instant
  sum by (key) (label_join((((sum by (issue, role, launch) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage="71",issue!="",role!="orchestrator"}[1h])) > on (role) group_left () quantile by (role) (0.75, sum by (stage, issue, role, launch) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage!="71",stage!="",issue!="",role!="orchestrator"}[365d]))) and on () (count(count by (stage) (last_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage!="71",stage!=""}[365d]))) >= 3)) * 0 + 1) or (sum by (issue, role, launch) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage="71",issue!="",role!="orchestrator"}[1h])) * 0)), "key", "/", "issue", "role", "launch"))
  -> {key=900/pm/pm-1} 0.0
  -> {key=900/pm/engineer-1} 0.0
  -> {key=900/engineer/engineer-1} 0.0
  -> {key=900/qa-claude/qa-1} 0.0
  -> {key=900/pm/qa-1} 0.0
  -> {key=901/pm/pm-1} 0.0

PANEL live.json "Active time per hour, Claude and Codex", query A, range, step 60 s
  sum(sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",role!="qa-codex"}[1h]))
  -> {} 32 points, max 1235.5, last 1235.5

PANEL history.json "Active time per stage, by role", query A, instant
  sum by (stage, role) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage!=""}[1h])) or label_replace(sum by (stage) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage!=""}[1h])), "role", "total", "", "")
  -> {role=orchestrator, stage=71} 62.9
  -> {role=pm, stage=71} 303.8
  -> {role=engineer, stage=71} 595.7
  -> {role=qa-claude, stage=71} 273.1
  -> {role=total, stage=71} 1235.5

PANEL history.json "Active time per stage, by role", query B (hidden), instant
  (quantile(0.5, sum by (stage) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage!="71",stage!=""}[365d]))) and on () (count(count by (stage) (last_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",stage!="71",stage!=""}[365d]))) >= 3))
  -> no data

PANEL history.json "Launches of the issue", query B, instant
  sum by (key) (label_join(sum by (issue, role, launch) (sum_over_time(agk:active_seconds:1m{agk_project="own/real-gaps",issue="900",role!="orchestrator"}[1h])), "key", "/", "issue", "role", "launch"))
  -> {key=900/pm/pm-1} 174.4
  -> {key=900/pm/engineer-1} 20.8
  -> {key=900/engineer/engineer-1} 595.7
  -> {key=900/qa-claude/qa-1} 273.1
  -> {key=900/pm/qa-1} 4.1

PANEL history.json "Launches of the issue", query D, instant
  min by (key) (label_join(min_over_time(timestamp(agk:active_seconds:1m{agk_project="own/real-gaps",issue="900",role!="orchestrator"})[1h:1m]), "key", "/", "issue", "role", "launch")) * 1000 - 60000
  -> {key=900/pm/pm-1} 1798386404232.0
  -> {key=900/pm/engineer-1} 1798386584232.0
  -> {key=900/engineer/engineer-1} 1798386584232.0
  -> {key=900/qa-claude/qa-1} 1798387724232.0
  -> {key=900/pm/qa-1} 1798387964232.0
```

## (d) Live run: the engineer's own launch

The stack was down before. `board.py up` started it during the second engineer launch of issue 333, and `facts.py` of
the checked commit ran from 15:43:58 UTC on. The part of the launch before that is not counted. The queries go to the
Prometheus of the stack `agk-monitor`, the last one to its Loki. The row `engineer-1` is the launch before, recorded
by an earlier run of the stack:

```
time of the queries (UTC): 2026-12-27 16:19:36
facts.py started (UTC): 15:43:58
QUERY: sum by (issue, role, launch) (sum_over_time(agk:active_seconds:1m{agk_project="Lighfe/agent-graph-kit",issue="333"}[1h]))
  -> {"issue": "333", "launch": "engineer-1", "role": "engineer"} 953.779
  -> {"issue": "333", "launch": "engineer-2", "role": "engineer"} 2062.147
QUERY: sum by (role) (agk_claude_active_seconds_total{agk_project="Lighfe/agent-graph-kit",run="1798386238"})
  -> {"role": "engineer"} 2062.147
QUERY: sum by (event_name) (count_over_time({agk_project="Lighfe/agent-graph-kit"} |~ "^claude_code[.](api_request|tool_result)$" [1h]))
  -> {"event_name": "api_request"} 15
  -> {"event_name": "tool_result"} 26
union of the subagent's calls that ended after facts.py started, computed from the events: 2064.8 s; from that start to the last call: 2063.6 s
```

The events of the session reached the stack, and the seconds of this launch (`engineer-2`, 2062.1 s) are under the
role `engineer` with the right issue and launch. The union computed directly from the events is 2.7 s longer: the last
calls had ended, but the next read and scrape had not come yet. Much of the time is waiting for the replay in a
foreground command, which is a tool call and so counts.

After the check `board.py down` stopped the stack. The own containers, the network and the volumes `agk333-*`, and the
copy of the stored events, were deleted.

## The scripts

The fake `gh`:

```python
#!/usr/bin/env python3
"""Fake gh of the replay: answers the read calls of facts.py from fixture.json in the current folder."""
import json, sys
a = sys.argv[1:]
f = json.load(open("fixture.json"))
if a[:2] == ["issue", "list"]:
    print(json.dumps([{"number": f["stage"], "title": "replay"}]))
elif a[:1] == ["api"]:
    for n in f["issues"]:
        print(json.dumps({"number": n, "title": f"replay {n}", "state": "open"}))
elif a[:2] == ["issue", "view"]:
    print(json.dumps({"comments": f["comments"].get(a[2], [])}))
```

`replay.py`:

```python
"""Issue #333: send stored events of real launches again, in real time, through a Collector of its own.

Project own/launches: a PM, an engineer and a qa-engineer launch, 3 minutes apart.
Project own/real-gaps: 29 minutes of one session as they were, the orchestrator included.
Each launch gets a receipt (the marker) when it starts. Prints no field of an event."""
import datetime, json, os, sys, time, urllib.parse, urllib.request
W = os.path.dirname(os.path.abspath(__file__))
SRC, OTLP = "http://127.0.0.1:13100", "http://127.0.0.1:24318"
S = 10**9
ACCOUNT = ("user_email", "user_id", "user_account_uuid", "user_account_id", "organization_id")
KINDS = {"input": "input_tokens", "output": "output_tokens", "cacheRead": "cache_read_tokens", "cacheCreation": "cache_creation_tokens"}


def ns(text):
    return int(datetime.datetime.fromisoformat("2026-11-" + text + "+00:00").timestamp()) * S


def stored(begin, end):
    q = urllib.parse.urlencode({"query": '{agk_project="Lighfe/agent-graph-kit"} |~ "^claude_code[.](api_request|tool_result)$"',
                                "start": begin, "end": end, "limit": 5000, "direction": "forward"})
    res = json.load(urllib.request.urlopen(f"{SRC}/loki/api/v1/query_range?{q}", timeout=60))["data"]["result"]
    ev = [(int(v[0]), {k: x for k, x in s["stream"].items() if k not in ACCOUNT}, v[1]) for s in res for v in s["values"]]
    assert len(ev) < 5000
    return sorted(ev, key=lambda e: e[0])


def begin_of(e):
    return e[0] - round(float(e[1]["duration_ms"]) * 1e6)


def union(events):
    total, reach = 0, 0
    for b, e in sorted((begin_of(e), e[0]) for e in events):
        total += max(0, e - max(b, reach))
        reach = max(reach, e)
    return total / S


def launches(events):
    """The launches in the events: (role, events of its agent_id), by start."""
    names, out = {"pm": "pm", "software-engineer": "engineer", "qa-engineer": "qa"}, {}
    for e in events:
        if e[1].get("agent_id"):
            out.setdefault(e[1]["agent_id"], []).append(e)
    rows = [(names[next(x[1]["agent_name"] for x in ev if x[1].get("agent_name"))], ev) for ev in out.values()]
    return sorted(rows, key=lambda r: min(map(begin_of, r[1])))


def attrs(d):
    return [{"key": k, "value": {"stringValue": str(v)}} for k, v in d.items()]


def post(path, body):
    req = urllib.request.Request(OTLP + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20).read()


def send_logs(project, events):
    post("/v1/logs", {"resourceLogs": [{"resource": {"attributes": attrs({"agk.project": project, "service.name": "claude-code"})},
        "scopeLogs": [{"scope": {"name": "replay"}, "logRecords": [
            {"timeUnixNano": str(t), "observedTimeUnixNano": str(t), "body": {"stringValue": line}, "attributes": attrs(f)}
            for t, f, line in events]}]}]})


def send_tokens(project, events, since, now):
    """The token counter that Claude Code exports next to the events, made from the same requests."""
    sums = {}
    for _, f, _ in events:
        if f.get("event_name") == "api_request":
            who = {"query_source": "subagent" if f.get("agent_id") else "main", "model": f.get("model", "")}
            if f.get("agent_name"):
                who["agent_name"] = f["agent_name"]
            for kind, field in KINDS.items():
                key = json.dumps({**who, "type": kind}, sort_keys=True)
                sums[key] = sums.get(key, 0) + float(f.get(field) or 0)
    if sums:
        post("/v1/metrics", {"resourceMetrics": [{"resource": {"attributes": attrs({"agk.project": project})}, "scopeMetrics": [{"scope": {"name": "replay"},
            "metrics": [{"name": "claude_code.token.usage", "unit": "tokens", "sum": {"aggregationTemporality": 1, "isMonotonic": True,
                "dataPoints": [{"attributes": attrs(json.loads(k)), "startTimeUnixNano": str(since), "timeUnixNano": str(now), "asDouble": v}
                               for k, v in sums.items()]}}]}]}]})


class Project:
    def __init__(self, name, folder, stage, plan):
        """`plan`: (offset in ns, events with their old times, first old time, receipt role or None, issue)"""
        self.name, self.folder, self.stage, self.plan = name, folder, stage, plan
        self.comments, self.rows, self.queue, self.receipts = {}, [], [], []

    def lay_out(self, t0):
        for offset, events, first, marks in self.plan:
            shift = t0 + offset - first
            self.queue += [(t + shift, f, line) for t, f, line in events]
            for role, issue, begin, own in marks:
                n = 1 + sum(r[1] == role and r[2] == issue for r in self.receipts)
                self.receipts.append((begin + shift, role, issue, n))
                wall = (max(e[0] for e in own) - begin) / S
                self.rows.append({"issue": issue, "launch": f"{role}-{n}", "wall": round(wall, 1), "union": round(union(own), 1), "events": len(own)})
        self.queue.sort(key=lambda e: e[0])
        self.todo = sorted(self.receipts)
        self.write()

    def write(self):
        path = f"{W}/{self.folder}/fixture.json"
        json.dump({"stage": self.stage, "issues": sorted({r[2] for r in self.receipts}), "comments": self.comments}, open(path + ".tmp", "w"))
        os.replace(path + ".tmp", path)

    def step(self, now):
        while self.todo and self.todo[0][0] <= now:
            at, role, issue, n = self.todo.pop(0)
            agent = {"pm": "pm", "engineer": "software-engineer", "qa": "qa-engineer"}[role]
            self.comments.setdefault(str(issue), []).append({"body": f"## Launch: {role} (attempt {n})\nAgent: {agent}", "authorAssociation": "OWNER",
                "createdAt": datetime.datetime.fromtimestamp(at / S, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
            self.write()
        due = [e for e in self.queue if e[0] <= now]
        self.queue = self.queue[len(due):]
        if due:
            send_logs(self.name, due)
        return due


def main():
    whole = stored(ns("15 18:07:25"), ns("15 18:36:30"))
    first = min(map(begin_of, whole))
    real = [(role, 900 + i // 3, min(map(begin_of, own)), own) for i, (role, own) in enumerate(launches(whole))]
    a = Project("own/real-gaps", "repoA", 71, [(0, whole, first, real)])
    plan, offset = [], 0
    picks = [(ns("15 11:57:40"), ns("15 11:59:45")), (ns("15 11:59:45"), ns("15 12:15:55")), (ns("15 18:29:40"), ns("15 18:34:20"))]
    for begin, end in picks:
        (role, own), = [r for r in launches(stored(begin, end))]
        start = min(map(begin_of, own))
        plan.append((offset, own, start, [(role, 910, start, own)]))
        offset += max(e[0] for e in own) - start + 180 * S
    b = Project("own/launches", "repoB", 72, plan)
    t0 = time.time_ns() + 90 * S   # the marker of the first launch is there before its first event ends
    for p in (a, b):
        p.lay_out(t0)
        print(p.name, json.dumps(p.rows), flush=True)
    json.dump({p.name: p.rows for p in (a, b)}, open(f"{W}/rows.json", "w"))
    if "--dry" in sys.argv:
        return
    print("start", datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S"), flush=True)
    sent, last = {p.name: [] for p in (a, b)}, time.time_ns()
    while any(p.queue or p.todo for p in (a, b)):
        time.sleep(5)   # the default export interval of the events of Claude Code
        now = time.time_ns()
        for p in (a, b):
            sent[p.name] += p.step(now)
        if now - last >= 60 * S or not any(p.queue for p in (a, b)):   # OTEL_METRIC_EXPORT_INTERVAL
            for p in (a, b):
                send_tokens(p.name, sent[p.name], last, now)
                sent[p.name] = []
            last = now
    print("end", datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S"), flush=True)


main()
```

`measure.py`:

```python
"""Issue #333: the launches of the replay and the board queries, read from the Prometheus of the replay."""
import json, os, sys, time, urllib.parse, urllib.request
W = os.path.dirname(os.path.abspath(__file__))
PROM, BOARDS = "http://127.0.0.1:29090", sys.argv[1]
now = time.time()


def ask(kind, **q):
    return json.load(urllib.request.urlopen(f"{PROM}/api/v1/{kind}?{urllib.parse.urlencode(q)}", timeout=60))["data"]["result"]


def table(project, stage):
    query = (f'sum by (issue, role, launch) (sum_over_time(agk:active_seconds:1m{{agk_project="{project}",'
             f'stage="{stage}",issue!="",role!="orchestrator"}}[1h]))')
    print(f"\nQUERY (panel \"Launches of this stage\", column active time): {query}")
    got = {(s["metric"]["issue"], s["metric"]["launch"], s["metric"]["role"]): float(s["value"][1]) for s in ask("query", query=query, time=now)}
    print("| issue | launch | role on the board | wall-clock s | union s | active s | difference s | limit s | in limit |\n|---|---|---|---|---|---|---|---|---|")
    for r in json.load(open(f"{W}/rows.json"))[project]:
        role = {"pm": "pm", "engineer": "engineer", "qa": "qa-claude"}[r["launch"].split("-")[0]]
        active = got.pop((str(r["issue"]), r["launch"], role), 0.0)
        diff, limit = active - r["union"], max(15, r["union"] / 10)
        print(f"| {r['issue']} | {r['launch']} | {role} | {r['wall']} | {r['union']} | {active:.1f} | {diff:+.1f} | {limit:.1f} | {'yes' if abs(diff) <= limit else 'NO'} |")
    print("other rows (role, launch: s):", {f"{k[0]} {k[2]}, {k[1]}": round(v, 1) for k, v in got.items()} or "none")
    by_role = f'sum by (role) (sum_over_time(agk:active_seconds:1m{{agk_project="{project}"}}[1h]))'
    print(f"QUERY: {by_role}\n ", {s["metric"]["role"]: round(float(s["value"][1]), 1) for s in ask("query", query=by_role, time=now)})
    low = f'min(min_over_time(agk:active_seconds:1m{{agk_project="{project}"}}[1h]))'
    print(f"QUERY: {low}\n ", ask("query", query=low, time=now)[0]["value"][1])


def panels(project, stage, issue):
    wanted = {"live": ["Now", "Active time per issue, by role", "Timeline", "Launches of this stage", "Active time per hour, Claude and Codex"],
              "history": ["Active time per stage, by role", "Launches of the issue"]}
    for board, titles in wanted.items():
        found = {}
        def walk(ps):
            for p in ps:
                found[p["title"]] = p
                walk(p.get("panels", []))
        walk(json.load(open(f"{BOARDS}/{board}.json"))["panels"])
        for title in titles:
            for t in found[title]["targets"]:
                if "agk:active_seconds:1m" not in t["expr"]:
                    continue
                expr = t["expr"]
                for name, value in (("$project", project), ("$stage", stage), ("$issue", issue), ("$__range", "1h")):
                    expr = expr.replace(name, value)
                print(f"\nPANEL {board}.json \"{title}\", query {t['refId']}{' (hidden)' if t.get('hide') else ''}, {'instant' if t.get('instant') else 'range, step 60 s'}\n  {expr}")
                if t.get("instant"):
                    out = [(s["metric"], [float(s["value"][1])]) for s in ask("query", query=expr, time=now)]
                else:
                    out = [(s["metric"], [float(v[1]) for v in s["values"]]) for s in ask("query_range", query=expr, start=now - 3600, end=now, step=60)]
                for metric, values in out:
                    labels = ", ".join(f"{k}={v}" for k, v in sorted(metric.items()))
                    print(f"  -> {{{labels}}} " + (f"{values[0]:.1f}" if t.get("instant") else f"{len(values)} points, max {max(values):.1f}, last {values[-1]:.1f}"))
                if not out:
                    print("  -> no data")


print("time of the queries (UTC):", time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(now)))
table("own/launches", "72")
table("own/real-gaps", "71")
if len(sys.argv) > 2:
    panels("own/real-gaps", "71", "900")
```
