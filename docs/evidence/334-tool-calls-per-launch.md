# Evidence for issue #334: tool calls per launch, kit reads per role, last tool in "Now"

The QA sandbox has no Docker. The checks that need it were run by the engineer and are recorded here. QA reads this
file and does not repeat them.

- Checked commit: `06dae439909479b545fcf3e6bbc12d9f4d497d8a` (`facts.py`, the rules and the boards)
- Date: 2026-12-27
- Images: the pinned images of `compose.yaml`

After the checked commit only docs and tests change, so this command prints nothing:

```
git diff --stat 06dae439909479b545fcf3e6bbc12d9f4d497d8a HEAD -- plugin/skills/monitor/facts.py plugin/skills/monitor/otel plugin/skills/monitor/grafana
```

This file holds no e-mail, account, organization, user, session or agent id, no command text and no file path from the
events, except names of kit documents.

How the boards work now: `facts.py` serves the subagents of each launch as `agk_launch_agent` (agent id, role, launch).
A hidden variable of the board turns it into a list of agent ids, and the Loki queries filter `agent_id` with it. The
panel "Kit document reads per role" joins the role inside its Loki query. So all numbers below are query outputs with
the variables filled in, as the issue allows; `measure.py` reads the queries and the variables from the board files and
fills them in as Grafana does. Section (d) compares them with what Grafana draws.

## (a) Stored events of real launches through the whole path

The volume `agk-monitor_loki-data` was mounted read-only and copied into an own volume while the stack was down. An
own Loki served the copy. `replay.py` read the events of two sessions from it and sent them again with new times, in
real time, to an own Collector, with the config files of the skill:

```
stored copy -> replay.py -> Collector -> Loki -> facts.py -> Prometheus -> queries of the boards
```

- `own/kit`: 28 minutes of a session of `Lighfe/agent-graph-kit` (2026-11-15), two PM and two engineer launches
- `own/quack`: 24 minutes of a session of `Lighfe/quack-rl` (2026-12-07), an engineer, a `qa-engineer` and a PM launch;
  its agent names have the prefix `agk:`

Both with the orchestrator and the real pauses. The launch receipts came from a fake `gh` when each launch started.
"Tool calls in the events" counts the `claude_code.tool_result` events with the `agent_id` of the launch;
`measure.py` checks that `facts.py` found exactly that agent, and that all calls of the stored launch arrived.
"Inside the time range" is the range of the two step panels (`launch_ago` and `launch_span`).

Output of `replay.py`:

```
own/kit [{"issue": 900, "launch": "pm-1", "wall": 29.4, "tools": 11}, {"issue": 900, "launch": "engineer-1", "wall": 242.0, "tools": 13}, {"issue": 901, "launch": "pm-1", "wall": 112.9, "tools": 16}, {"issue": 901, "launch": "engineer-1", "wall": 960.1, "tools": 46}] all tool calls: 105
own/quack [{"issue": 910, "launch": "engineer-1", "wall": 514.6, "tools": 25}, {"issue": 910, "launch": "qa-1", "wall": 503.4, "tools": 21}, {"issue": 911, "launch": "pm-1", "wall": 66.1, "tools": 16}] all tool calls: 73
start 17:40:49
end 18:10:29
```

Output of `measure.py` for the launches:

time of the queries (UTC): 2026-12-27 18:13:53

project own/kit
| issue | launch | role | tool calls in the events | inside the time range of the panels | Steps of the launch (bars) | Steps of the launch (table), tool calls | last three equal | before the range | after the range |
|---|---|---|---|---|---|---|---|---|---|
| 900 | pm-1 | pm | 11 | 11 | 11 | 11 | yes | 0 | 0 |
| 900 | engineer-1 | engineer | 13 | 7 | 7 | 7 | yes | 6 | 0 |
| 901 | pm-1 | pm | 16 | 11 | 11 | 11 | yes | 5 | 0 |
| 901 | engineer-1 | engineer | 46 | 41 | 41 | 41 | yes | 5 | 0 |

pm-1 of 900: 1 agent id; the same calls, each once: True; every target right: True (10 calls with a target); tool_input or tool_parameters in an answer: False; API requests in the table: 8, on the context line: 8
engineer-1 of 900: 1 agent id; the same calls, each once: True; every target right: True (6 calls with a target); tool_input or tool_parameters in an answer: False; API requests in the table: 6, on the context line: 6
pm-1 of 901: 1 agent id; the same calls, each once: True; every target right: True (10 calls with a target); tool_input or tool_parameters in an answer: False; API requests in the table: 9, on the context line: 9
engineer-1 of 901: 1 agent id; the same calls, each once: True; every target right: True (36 calls with a target); tool_input or tool_parameters in an answer: False; API requests in the table: 35, on the context line: 35

time of the queries (UTC): 2026-12-27 18:13:54

project own/quack
| issue | launch | role | tool calls in the events | inside the time range of the panels | Steps of the launch (bars) | Steps of the launch (table), tool calls | last three equal | before the range | after the range |
|---|---|---|---|---|---|---|---|---|---|
| 910 | engineer-1 | engineer | 25 | 19 | 19 | 19 | yes | 6 | 0 |
| 910 | qa-1 | qa-claude | 21 | 18 | 18 | 18 | yes | 3 | 0 |
| 911 | pm-1 | pm | 16 | 7 | 7 | 7 | yes | 9 | 0 |

engineer-1 of 910: 1 agent id; the same calls, each once: True; every target right: True (16 calls with a target); tool_input or tool_parameters in an answer: False; API requests in the table: 17, on the context line: 17
qa-1 of 910: 1 agent id; the same calls, each once: True; every target right: True (17 calls with a target); tool_input or tool_parameters in an answer: False; API requests in the table: 18, on the context line: 18
pm-1 of 911: 1 agent id; the same calls, each once: True; every target right: True (6 calls with a target); tool_input or tool_parameters in an answer: False; API requests in the table: 6, on the context line: 6

What it shows:

- In every launch the last three numbers are equal, with the same `tool_use_id` in the events, the bars and the table,
  each once, and the right target
- Calls are missing at the start of six of the seven launches (3 to 9 calls, 34 of 148 in all), because the time range
  starts after them. Issue #336 owns the range. A short launch loses the largest part: 9 of the 16 calls of the PM
  launch of issue 911. After the range no call is missing
- `tool_input` and `tool_parameters` are in no answer of the two panels

The queries, as they are in the board (`$project` stays, the agent ids are hidden):

```
queries (agent ids hidden):
  launch_agents: query_result(count by (agent_id) (last_over_time(agk_launch_agent{agk_project="$project",issue="$issue",launch="$launch"}[365d])) or label_replace(vector(0), "agent_id", "none", "", ""))
  A: {agk_project="$project"} |= "claude_code.tool_result" | agent_id=~"<agent id>|none" | line_format "{{.tool_input}}" | json file_path="file_path" | line_format "{{.tool_parameters}}" | json full_command="full_command" | line_format "{{.event_name}}" | drop tool_input, tool_parameters, __error__, __error_details__ | duration_ms <= 120000 | label_format agk_target="{{.file_path}}{{.full_command}}"
  B: {agk_project="$project"} |= "claude_code.api_request" | agent_id=~"<agent id>|none" | label_format agk_context=`{{ add (int .input_tokens) (int .cache_read_tokens) (int .cache_creation_tokens) }}`
  C: {agk_project="$project"} |= "claude_code.tool_result" | agent_id=~"<agent id>|none" | line_format "{{.tool_input}}" | json file_path="file_path" | line_format "{{.tool_parameters}}" | json full_command="full_command" | line_format "{{.event_name}}" | drop tool_input, tool_parameters, __error__, __error_details__ | duration_ms > 120000 | label_format agk_target="{{.file_path}}{{.full_command}}"
  A: {agk_project="$project"} |= "claude_code.tool_result" or "claude_code.api_request" | agent_id=~"<agent id>|none" | line_format "{{.tool_input}}" | json file_path="file_path" | line_format "{{.tool_parameters}}" | json full_command="full_command" | line_format "{{.event_name}}" | drop tool_input, tool_parameters, __error__, __error_details__ | label_format agk_tool=`{{ or .tool_name "API request" }}`, agk_target=`{{ .file_path }}{{ .full_command }}{{ if .input_tokens }}{{ .model }}{{ end }}`, agk_tokens=`{{ if .input_tokens }}{{ add (int .input_tokens) (int .output_tokens) (int .cache_read_tokens) (int .cache_creation_tokens) }}{{ end }}`
```

## (b) Kit document reads per role, in the same run

The direct count goes over the events one by one: each `Read` whose `file_path` is a kit document, with the role from
the `agent_name` of an event with the same `agent_id`, or `orchestrator` without an `agent_id`.

time of the queries (UTC): 2026-12-27 18:13:55

| project | role | reads on the panel | direct count | equal |
|---|---|---|---|---|
| own/kit | engineer | 4 | 4 | yes |
| own/kit | orchestrator | 2 | 2 | yes |
| own/kit | pm | 4 | 4 | yes |
| own/kit | all, per role and document | 10 | 10 | yes |
| own/quack | engineer | 1 | 1 | yes |
| own/quack | pm | 2 | 2 | yes |
| own/quack | qa-claude | 3 | 3 | yes |
| own/quack | all, per role and document | 6 | 6 | yes |

The last row of each project compares each pair of role and document, not only the sums. The session of `own/quack` has
no kit read of the orchestrator.

The same query and the same direct count on the copy of the stored events, for the 30 days up to 2026-12-07 (these hold
most kit reads of the store):

```
Lighfe/agent-graph-kit panel {'engineer': 30, 'orchestrator': 16, 'qa-claude': 3, 'planner': 4, 'pm': 18, 'other': 1} direct {'engineer': 30, 'pm': 18, 'planner': 4, 'other': 1, 'qa-claude': 3, 'orchestrator': 16} True
```

The orchestrator is in it, and one read of a subagent that has none of the role names of the kit (`other`).

```
query of "Kit document reads per role": sum by (agk_role, agk_doc) (sum by (agent_id, agk_doc) (count_over_time({agk_project="$project"} |= "claude_code.tool_result" | tool_name="Read" | line_format "{{.tool_input}}" | json file_path="file_path" | drop __error__, __error_details__ | label_format agk_doc=`{{ regexReplaceAll "^.*/((?:docs|\\.agents/skills|plugin/skills)/.+|AGENTS\\.md|CLAUDE\\.md)$" .file_path "${1}" }}` | agk_doc=~"(docs|\\.agents/skills|plugin/skills)/.+|AGENTS\\.md|CLAUDE\\.md" [$__range])) * on (agent_id) group_left (agk_role) (count by (agent_id, agk_role) (count_over_time({agk_project="$project"} |= "claude_code.tool_result" or "claude_code.api_request" | agent_id="" or agent_name!="" | label_format agk_role=`{{ if not .agent_id }}orchestrator{{ else }}{{ with regexReplaceAll "^.*:" .agent_name "" }}{{ if eq . "pm" }}pm{{ else if or (eq . "software-engineer") (eq . "frontend-engineer") }}engineer{{ else if eq . "qa-engineer" }}qa-claude{{ else if eq . "planner" }}planner{{ else }}other{{ end }}{{ end }}{{ end }}` [$__range])) > bool 0) or label_replace(sum by (agent_id, agk_doc) (count_over_time({agk_project="$project"} |= "claude_code.tool_result" | tool_name="Read" | line_format "{{.tool_input}}" | json file_path="file_path" | drop __error__, __error_details__ | label_format agk_doc=`{{ regexReplaceAll "^.*/((?:docs|\\.agents/skills|plugin/skills)/.+|AGENTS\\.md|CLAUDE\\.md)$" .file_path "${1}" }}` | agk_doc=~"(docs|\\.agents/skills|plugin/skills)/.+|AGENTS\\.md|CLAUDE\\.md" [$__range])) unless on (agent_id) count by (agent_id, agk_role) (count_over_time({agk_project="$project"} |= "claude_code.tool_result" or "claude_code.api_request" | agent_id="" or agent_name!="" | label_format agk_role=`{{ if not .agent_id }}orchestrator{{ else }}{{ with regexReplaceAll "^.*:" .agent_name "" }}{{ if eq . "pm" }}pm{{ else if or (eq . "software-engineer") (eq . "frontend-engineer") }}engineer{{ else if eq . "qa-engineer" }}qa-claude{{ else if eq . "planner" }}planner{{ else }}other{{ end }}{{ end }}{{ end }}` [$__range])), "agk_role", "other", "", ""))
```

## (c) "Now", in the same run

A third project `own/now` with synthetic events (`now.py`). One browser page with `live.json` stayed open for the whole
check, so the panel changed only through the refresh of the board (30 s). The lines "panel Now" are the text that
Grafana drew (UTC):

```
17:40:56 receipt: pm (attempt 1)
17:40:59 event: subagent (pm) api_request 
17:41:01 event: subagent (pm) tool_result Read
17:41:03 event: orchestrator tool_result Bash
17:42:11 panel Now: {'role': 'pm', 'tool_name': 'Read'} as expected
17:42:11 event: orchestrator tool_result Agent
17:43:16 panel Now: {'role': 'pm', 'tool_name': 'Read'} as expected
17:43:16 event: subagent (pm) tool_result Edit
17:43:36 panel Now: {'role': 'pm', 'tool_name': 'Edit'} as expected
17:43:36 issue closed: the marker names the orchestrator
17:44:06 panel Now: {'role': 'orchestrator', 'tool_name': 'Agent'} as expected
```

- The subagent works: its `Read` stays, although the orchestrator made two newer calls (`Bash`, `Agent`). Then its own
  next call (`Edit`) shows
- The issue is closed, so the role in work is the orchestrator: its last tool (`Agent`) shows, although the `Edit` of
  the subagent is newer

## (d) What Grafana draws

`rendered.py` opened "Steps of the launch (table)" in a browser and counted the rows of the table:

```
own/kit issue 900 pm-1: rows 19, last step 19, API requests 8, tool calls 11
own/kit issue 900 engineer-1: rows 13, last step 13, API requests 6, tool calls 7
own/kit issue 901 pm-1: rows 20, last step 20, API requests 9, tool calls 11
own/kit issue 901 engineer-1: rows 76, last step 76, API requests 35, tool calls 41
own/quack issue 910 engineer-1: rows 36, last step 36, API requests 17, tool calls 19
own/quack issue 910 qa-1: rows 36, last step 36, API requests 18, tool calls 18
own/quack issue 911 pm-1: rows 13, last step 13, API requests 6, tool calls 7
```

The tool calls and API requests are those of the table in (a).

## (e) Live run: the engineer's own launch

The stack was down before. `board.py up` started it at 17:34 UTC, during the engineer launch of issue 334, with
`facts.py` and the boards of the checked commit. The calls before that did not reach the stack and are in no number.

time of the queries (UTC): 2026-12-27 18:14:00

project Lighfe/agent-graph-kit
| issue | launch | role | tool calls in the events | inside the time range of the panels | Steps of the launch (bars) | Steps of the launch (table), tool calls | last three equal | before the range | after the range |
|---|---|---|---|---|---|---|---|---|---|
| 334 | engineer-1 | engineer | 46 | 39 | 39 | 39 | yes | 6 | 1 |

engineer-1 of 334: 1 agent id; the same calls, each once: True; every target right: True (39 calls with a target); tool_input or tool_parameters in an answer: False; API requests in the table: 25, on the context line: 25

The numbers are a snapshot during the launch: the calls after it are not in it. "Before the range" and "after the range"
are again the time range of the panels (#336): it starts with the first recorded minute of active seconds and ends with
the last one, and the newest seconds are recorded some time after the call. The queries are the ones in (a).

After the check `board.py down` stopped the stack. The own containers, the network and the volumes `agk334-*`, and the
copy of the stored events, were deleted.

## The commands

`<skill>` is `plugin/skills/monitor`, `<tmp>` a folder outside the repo.

```
docker volume create agk334-src
docker run --rm --user 0 --network none -v agk-monitor_loki-data:/src:ro -v agk334-src:/dst --entrypoint sh prom/prometheus:v3.15.0 -c 'cp -a /src/. /dst/'
docker run -d --name agk334-src-loki -p 127.0.0.1:13100:3100 -v <skill>/otel/loki.yaml:/etc/loki/loki.yaml:ro -v agk334-src:/loki grafana/loki:3.7.8 -config.file=/etc/loki/loki.yaml
docker network create agk334 >/dev/null
GW=$(docker network inspect agk334 --format '{{(index .IPAM.Config 0).Gateway}}')
echo "[{\"targets\": [\"$GW:19464\"]}]" > <tmp>/targets.json; chmod 644 <tmp>/targets.json
docker volume create agk334-loki >/dev/null; docker volume create agk334-prom >/dev/null
docker run -d --name agk334-loki --network agk334 --network-alias loki -p 127.0.0.1:23100:3100 -v <skill>/otel/loki.yaml:/etc/loki/loki.yaml:ro -v agk334-loki:/loki grafana/loki:3.7.8 -config.file=/etc/loki/loki.yaml
docker run -d --name agk334-prom --network agk334 --network-alias prometheus -p 127.0.0.1:29090:9090 -v <skill>/otel/prometheus.yml:/etc/prometheus/prometheus.yml:ro -v <skill>/otel/rules:/etc/prometheus/rules:ro -v <tmp>/targets.json:/etc/prometheus/targets/facts.json:ro -v agk334-prom:/prometheus prom/prometheus:v3.15.0 --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/prometheus --web.enable-remote-write-receiver
docker run -d --name agk334-collector --network agk334 -p 127.0.0.1:24318:4318 -e 'AGK_PROJECT_PATTERN=^(own/kit|own/quack|own/now)$' -e AGK_PROMETHEUS_WRITE_URL=http://prometheus:9090/api/v1/write -e AGK_LOKI_OTLP_URL=http://loki:3100/otlp -v <skill>/otel/collector.yaml:/etc/otelcol/collector.yaml:ro otel/opentelemetry-collector-contrib:0.161.0 --config=/etc/otelcol/collector.yaml
docker run -d --name agk334-grafana --network agk334 -p 127.0.0.1:23000:3000 -e GF_SECURITY_ADMIN_PASSWORD=replay -e GF_ANALYTICS_REPORTING_ENABLED=false -e GF_PLUGINS_PREINSTALL_AUTO_UPDATE=false -e AGK_PROMETHEUS_URL=http://prometheus:9090 -e AGK_LOKI_URL=http://loki:3100 -e AGK_ALERT_ISSUE_TOKENS=23000000 -e AGK_ALERT_STUCK_MINUTES=45 -v <skill>/grafana/provisioning/datasources:/etc/grafana/provisioning/datasources:ro -v <skill>/grafana/provisioning/dashboards:/etc/grafana/provisioning/dashboards:ro -v <skill>/grafana/boards:/var/lib/agk-boards:ro grafana/grafana:13.2.4
echo "$GW" > <tmp>/gw
XDG_STATE_HOME=<tmp>/xdg PATH=<tmp>/bin:$PATH python3 <skill>/facts.py --host $GW --port 19464 --loki http://127.0.0.1:23100
python3 -I <tmp>/replay.py
uv run --with playwright python <tmp>/now.py
python3 <tmp>/measure.py <skill>/grafana/boards http://127.0.0.1:23100 http://127.0.0.1:29090 launches own/kit 900/pm-1/pm 900/engineer-1/engineer 901/pm-1/pm 901/engineer-1/engineer
python3 <tmp>/measure.py <skill>/grafana/boards http://127.0.0.1:23100 http://127.0.0.1:29090 launches own/quack 910/engineer-1/engineer 910/qa-1/qa-claude 911/pm-1/pm
python3 <tmp>/measure.py <skill>/grafana/boards http://127.0.0.1:23100 http://127.0.0.1:29090 reads own/kit own/quack
uv run --with playwright python <tmp>/rendered.py own/kit,71,900,pm-1 own/kit,71,900,engineer-1 own/kit,71,901,pm-1 own/kit,71,901,engineer-1 own/quack,72,910,engineer-1 own/quack,72,910,qa-1 own/quack,72,911,pm-1
uv run --script <skill>/board.py up
python3 <tmp>/measure.py <skill>/grafana/boards http://127.0.0.1:3100 http://127.0.0.1:9090 launches Lighfe/agent-graph-kit 334/engineer-1/engineer
uv run --script <skill>/board.py down
```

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
        at = f.get("closed", {}).get(str(n))
        print(json.dumps({"number": n, "title": f"replay {n}", "state": "closed" if at else "open", "closed_at": at}))
elif a[:2] == ["issue", "view"]:
    print(json.dumps({"comments": f["comments"].get(a[2], [])}))
```

`replay.py`:

```python
"""Issue #334 (from the script of issue #333): send stored events of real launches again, in real time, through a Collector of its own.

own/kit: 28 minutes of a session of the kit repo; own/quack: 24 minutes of a session of the other stored
project. Both as they were, with the real gaps and the orchestrator.
Each launch gets a receipt (the marker) when it starts. Prints no field of an event."""
import datetime, json, os, sys, time, urllib.parse, urllib.request
W = os.path.dirname(os.path.abspath(__file__))
SRC, OTLP = "http://127.0.0.1:13100", "http://127.0.0.1:24318"
S = 10**9
ACCOUNT = ("user_email", "user_id", "user_account_uuid", "user_account_id", "organization_id")
KINDS = {"input": "input_tokens", "output": "output_tokens", "cacheRead": "cache_read_tokens", "cacheCreation": "cache_creation_tokens"}


def ns(text):
    return int(datetime.datetime.fromisoformat("2026-" + text + "+00:00").timestamp()) * S


def stored(project, begin, end):
    q = urllib.parse.urlencode({"query": '{agk_project="' + project + '"} |~ "^claude_code[.](api_request|tool_result)$"',
                                "start": begin, "end": end, "limit": 5000, "direction": "forward"})
    res = json.load(urllib.request.urlopen(f"{SRC}/loki/api/v1/query_range?{q}", timeout=60))["data"]["result"]
    ev = [(int(v[0]), {k: x for k, x in s["stream"].items() if k not in ACCOUNT}, v[1]) for s in res for v in s["values"]]
    assert len(ev) < 5000
    return sorted(ev, key=lambda e: e[0])


def begin_of(e):
    return e[0] - round(float(e[1]["duration_ms"]) * 1e6)


def launches(events):
    """The launches in the events: (role, events of its agent_id), by start."""
    names, out = {"pm": "pm", "software-engineer": "engineer", "qa-engineer": "qa"}, {}
    for e in events:
        if e[1].get("agent_id"):
            out.setdefault(e[1]["agent_id"], []).append(e)
    rows = [(names[next(x[1]["agent_name"] for x in ev if x[1].get("agent_name")).split(":")[-1]], ev) for ev in out.values()]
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
                self.rows.append({"issue": issue, "launch": f"{role}-{n}", "wall": round(wall, 1), "agent": own[0][1]["agent_id"], "tools": sum(e[1]["event_name"] == "tool_result" for e in own)})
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
    projects = []
    for name, folder, stage, source, begin, end, issues in (
            ("own/kit", "repoA", 71, "Lighfe/agent-graph-kit", "11-15 11:47:40", "11-15 12:15:55", (900, 900, 901, 901)),
            ("own/quack", "repoB", 72, "Lighfe/quack-rl", "12-07 20:04:25", "12-07 20:28:30", (910, 910, 911))):
        whole = stored(source, ns(begin), ns(end))
        found = launches(whole)
        assert len(found) == len(issues)
        marks = [(role, issue, min(map(begin_of, own)), own) for issue, (role, own) in zip(issues, found)]
        projects.append(Project(name, folder, stage, [(0, whole, min(map(begin_of, whole)), marks)]))
    a, b = projects
    t0 = time.time_ns() + 90 * S   # the marker of the first launch is there before its first event ends
    for p in (a, b):
        p.lay_out(t0)
        print(p.name, json.dumps([{k: v for k, v in r.items() if k != "agent"} for r in p.rows]), "all tool calls:", sum(e[1]["event_name"] == "tool_result" for e in p.queue), flush=True)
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
"""Issue #334: tool calls per launch and kit reads per role, from the events and from the queries of the boards.

measure.py <boards folder> <Loki> <Prometheus> launches <project> <issue>/<launch>/<role> ...
measure.py <boards folder> <Loki> <Prometheus> reads <project> ...
Prints no agent id, command text or file path other than kit document names."""
import collections, json, os, re, sys, time, urllib.parse, urllib.request
BOARDS, LOKI, PROM, what, *rest = sys.argv[1:]
S, NOW = 10**9, time.time()
W = os.path.dirname(os.path.abspath(__file__))
ROWS = json.load(open(f"{W}/rows.json"))   # written by replay.py: the launches in the stored events
board = json.load(open(f"{BOARDS}/history.json"))
PANEL = {p["title"]: p for p in board["panels"]}
VARS = {v["name"]: v for v in board["templating"]["list"]}
ROLES = {"pm": "pm", "software-engineer": "engineer", "frontend-engineer": "engineer", "qa-engineer": "qa-claude", "planner": "planner"}


def get(url, **q):
    return json.load(urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(q)}", timeout=120))["data"]["result"]


def fill(text, values):
    for k, v in values.items():
        text = text.replace("$" + k, str(v))
    return text


def variable(name, values):
    """The options of a query variable: the lines of query_result through the regex of the variable."""
    query = re.fullmatch(r"query_result\((.*)\)", fill(VARS[name]["query"]["query"], values)).group(1)
    regex = re.compile(VARS[name]["regex"].strip("/").replace("(?<", "(?P<"))
    lines = ["{%s} %s 0" % (",".join(f'{k}="{v}"' for k, v in s["metric"].items()), s["value"][1]) for s in get(PROM + "/api/v1/query", query=query, time=NOW)]
    return [m.group("value") for m in map(regex.search, lines) if m]


def events(query, begin, end):
    out = [(int(v[0]), s["stream"]) for s in get(LOKI + "/loki/api/v1/query_range", query=query, start=begin, end=end, limit=5000, direction="forward") for v in s["values"]]
    assert len(out) < 5000
    return out


def stored(project, days=30):
    return events('{agk_project="%s"} |= "claude_code.api_request" or "claude_code.tool_result"' % project, int((NOW - days * 86400) * S), int(NOW * S))


def launches(project, names):
    all_events = stored(project, 1)
    print(f"\nproject {project}\n| issue | launch | role | tool calls in the events | inside the time range of the panels | Steps of the launch (bars) | Steps of the launch (table), tool calls | last three equal | before the range | after the range |\n|---|---|---|---|---|---|---|---|---|---|")
    notes = []
    for name in names:
        issue, launch, role = name.split("/")
        values = {"project": project, "issue": issue, "launch": launch}
        agents = variable("launch_agents", values)
        ago, span = int(variable("launch_ago", values)[0]), int(variable("launch_span", values)[0])
        begin, end = int((NOW - ago - span) * S), int((NOW - ago) * S)
        # the tool calls of the launch directly from the events: by the agent_id, whose name gives the role
        own = [a for a in agents if a != "none"]
        if project in ROWS:   # the replay: the agent id and the number of calls come from the stored events, not from facts.py
            (row,) = [x for x in ROWS[project] if (str(x["issue"]), x["launch"]) == (issue, launch)]
            assert own == [row["agent"]]
        assert {ROLES.get(f["agent_name"].split(":")[-1]) for _, f in all_events if f.get("agent_id") in own and f.get("agent_name")} == {role}
        tools = [(t, f) for t, f in all_events if f["event_name"] == "tool_result" and f.get("agent_id") in own]
        assert project not in ROWS or len(tools) == row["tools"]
        inside = [(t, f) for t, f in tools if begin <= t < end]
        query = {"project": project, "launch_agents": "|".join(agents)}
        q = {x["refId"]: fill(x["expr"], query) for x in PANEL["Steps of the launch"]["targets"]}
        bars = [e for ref in "AC" for e in events(q[ref], begin, end)]
        table = events(fill(PANEL["Steps of the launch (table)"]["targets"][0]["expr"], query), begin, end)
        rows = [e for e in table if e[1]["agk_tool"] != "API request"]
        n = [len(inside), len(bars), len(rows)]
        print(f"| {issue} | {launch} | {role} | {len(tools)} | {n[0]} | {n[1]} | {n[2]} | {'yes' if len(set(n)) == 1 else 'NO'} | {sum(t < begin for t, _ in tools)} | {sum(t >= end for t, _ in tools)} |")
        # each call once, with the right target
        ids = lambda es: sorted(f["tool_use_id"] for _, f in es)
        want = {}
        for _, f in inside:
            j = json.loads(f.get("tool_input") or "{}")
            want[f["tool_use_id"]] = j["file_path"] if f["tool_name"] in ("Read", "Write", "Edit") else json.loads(f["tool_parameters"])["full_command"] if f["tool_name"] == "Bash" else ""
        right = all(f["agk_target"] == want[f["tool_use_id"]] for _, f in bars + rows)
        leak = any(k in f for _, f in bars + table for k in ("tool_input", "tool_parameters"))
        named = sum(bool(v) for v in want.values())
        notes.append(f"{launch} of {issue}: {len(own)} agent id; the same calls, each once: {ids(inside) == ids(bars) == ids(rows)}; every target right: {right} ({named} calls with a target); tool_input or tool_parameters in an answer: {leak}; API requests in the table: {len(table) - len(rows)}, on the context line: {len(events(q['B'], begin, end))}")
    print("\n" + "\n".join(notes))
    print("\nqueries (agent ids hidden):" + "".join(f"\n  {k}: {fill(x, {'launch_agents': '<agent id>|none'})}" for k, x in [("launch_agents", VARS["launch_agents"]["definition"])] + [(x["refId"], x["expr"]) for p in ("Steps of the launch", "Steps of the launch (table)") for x in PANEL[p]["targets"]]))


def reads(projects):
    expr = PANEL["Kit document reads per role"]["targets"][0]["expr"]
    print(f"\nquery of \"Kit document reads per role\": {expr}\n")
    print("| project | role | reads on the panel | direct count | equal |\n|---|---|---|---|---|")
    for project in projects:
        panel, direct = collections.Counter(), collections.Counter()
        for s in get(LOKI + "/loki/api/v1/query", query=fill(expr, {"project": project, "__range": "30d"}), time=int(NOW * S)):
            panel[s["metric"]["agk_role"], s["metric"]["agk_doc"]] += int(float(s["value"][1]))
        ev = stored(project)
        names = {f["agent_id"]: f["agent_name"].split(":")[-1] for _, f in ev if f.get("agent_id") and f.get("agent_name")}
        for _, f in ev:
            if f["event_name"] == "tool_result" and f["tool_name"] == "Read":
                m = re.search(r"/((?:docs|\.agents/skills|plugin/skills)/.+|AGENTS\.md|CLAUDE\.md)$", json.loads(f["tool_input"])["file_path"])
                if m:
                    role = ROLES.get(names.get(f["agent_id"]), "other") if f.get("agent_id") else "orchestrator"
                    direct[role, m.group(1)] += 1
        total = lambda c, role: sum(v for (r, _), v in c.items() if r == role)
        for role in sorted({r for r, _ in panel | direct}):
            print(f"| {project} | {role} | {total(panel, role)} | {total(direct, role)} | {'yes' if total(panel, role) == total(direct, role) else 'NO'} |")
        print(f"| {project} | all, per role and document | {sum(panel.values())} | {sum(direct.values())} | {'yes' if panel == direct else 'NO'} |")


print("time of the queries (UTC):", time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(NOW)))
launches(rest[0], rest[1:]) if what == "launches" else reads(rest)
```

`now.py`:

```python
"""Issue #334: the panel "Now" in a browser that stays open, with synthetic events of a PM launch and the orchestrator."""
import json, os, time, urllib.request
from playwright.sync_api import sync_playwright
W, OTLP, S = os.path.dirname(os.path.abspath(__file__)), "http://127.0.0.1:24318", 10**9
CHROME = "<path of a headless Chromium>"
fixture = {"stage": 73, "issues": [920], "comments": {}, "closed": {}}


def say(*text):
    print(time.strftime("%H:%M:%S", time.gmtime()), *text, flush=True)


def iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def write():
    json.dump(fixture, open(f"{W}/repoC/fixture.json.tmp", "w"))
    os.replace(f"{W}/repoC/fixture.json.tmp", f"{W}/repoC/fixture.json")


def attrs(d):
    return [{"key": k, "value": {"stringValue": str(v)}} for k, v in d.items()]


def event(kind, **fields):
    t = str(time.time_ns())
    body = {"resourceLogs": [{"resource": {"attributes": attrs({"agk.project": "own/now", "service.name": "claude-code"})}, "scopeLogs": [{
        "scope": {"name": "synthetic"}, "logRecords": [{"timeUnixNano": t, "observedTimeUnixNano": t, "body": {"stringValue": "claude_code." + kind},
        "attributes": attrs({"event_name": kind, "duration_ms": 1000, **fields})}]}]}]}
    urllib.request.urlopen(urllib.request.Request(OTLP + "/v1/logs", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=20).read()
    say("event:", "subagent (pm)" if fields.get("agent_id") else "orchestrator", kind, fields.get("tool_name", ""))


with sync_playwright() as p:
    c = p.chromium.launch(executable_path=CHROME).new_context(viewport={"width": 1600, "height": 900})
    assert c.request.post("http://127.0.0.1:23000/login", data={"user": "admin", "password": "replay"}).ok
    page = c.new_page()

    def panel():
        text = page.locator('[data-testid="data-testid Panel header Now"]').inner_text().split("\n")
        return {k: text[i + 1] for k in ("role", "tool_name") for i, x in enumerate(text[:-1]) if x == k}

    def until(want, limit=240):
        end = time.time() + limit
        while (got := panel()) != want and time.time() < end:
            page.wait_for_timeout(2000)
        say("panel Now:", got, "as expected" if got == want else f"EXPECTED {want}")

    fixture["comments"]["920"] = [{"body": "## Launch: pm (attempt 1)\nAgent: pm", "authorAssociation": "OWNER", "createdAt": iso()}]
    write(); say("receipt: pm (attempt 1)"); time.sleep(3)
    event("api_request", agent_id="synthetic1", agent_name="agk:pm", query_source="agent:custom")
    time.sleep(2); event("tool_result", agent_id="synthetic1", tool_name="Read", tool_input='{"file_path": "/x/docs/a.md"}')
    time.sleep(2); event("tool_result", tool_name="Bash", tool_input='{"command": "x"}', tool_parameters='{"full_command": "x"}')
    time.sleep(60); page.goto("http://127.0.0.1:23000/d/agk-live/now?var-project=own/now"); page.wait_for_timeout(8000)
    until({"role": "pm", "tool_name": "Read"})
    event("tool_result", tool_name="Agent", tool_input='{"prompt": "x"}')
    page.wait_for_timeout(65000)   # two refreshes of the board
    until({"role": "pm", "tool_name": "Read"}, 0)
    page.screenshot(path=f"{W}/now1.png")
    event("tool_result", agent_id="synthetic1", tool_name="Edit", tool_input='{"file_path": "/x/docs/a.md", "new_string": "x"}')
    until({"role": "pm", "tool_name": "Edit"})
    fixture["closed"]["920"] = iso(); write(); say("issue closed: the marker names the orchestrator")
    until({"role": "orchestrator", "tool_name": "Agent"})
    page.screenshot(path=f"{W}/now2.png")
```

`rendered.py`:

```python
"""Issue #334: count what Grafana draws: the rows of "Steps of the launch (table)" and the bars of kit reads."""
import collections, sys
from playwright.sync_api import sync_playwright
CHROME = "<path of a headless Chromium>"
with sync_playwright() as p:
    c = p.chromium.launch(executable_path=CHROME).new_context(viewport={"width": 1800, "height": 6000})
    assert c.request.post("http://127.0.0.1:23000/login", data={"user": "admin", "password": "replay"}).ok
    for arg in sys.argv[1:]:
        project, stage, issue, launch = arg.split(",")
        page = c.new_page()
        page.goto(f"http://127.0.0.1:23000/d/agk-history/stages?var-project={project}&var-stage={stage}&var-issue={issue}&var-launch={launch}&viewPanel=panel-8")
        page.wait_for_timeout(12000)
        rows = [r.inner_text().split("\n") for r in page.locator('[role="row"]').all()]
        rows = [[x.strip() for x in r if x.strip()] for r in rows if r and r[0].strip().isdigit()]
        tools = collections.Counter(r[1] for r in rows)
        print(f"{project} issue {issue} {launch}: rows {len(rows)}, last step {rows[-1][0] if rows else '-'}, API requests {tools.pop('API request', 0)}, tool calls {sum(tools.values())}", flush=True)
        page.close()
```
