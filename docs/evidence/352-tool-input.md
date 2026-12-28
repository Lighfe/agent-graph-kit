# Evidence for issue #352: the Collector keeps only the file path and command of `tool_input`

The QA sandbox has no Docker. The engineer ran the live check and recorded it here. QA reads this file and does not
repeat it.

- Checked commit: `559b71447ad9859499ac0f1a7c0d19958b1fb858`
- Date: 2026-12-28
- Images (read from `compose.yaml`): `otel/opentelemetry-collector-contrib:0.161.0`, `grafana/loki:3.7.8`

Between the checked commit and the head of the `## Engineer: DONE` range only this file is added, so this command
prints nothing:

```
git diff --stat 559b71447ad9859499ac0f1a7c0d19958b1fb858 HEAD -- plugin/ tests/ docs/specs/
```

All values are synthetic. The run used its own containers, volumes, network (`agk352-*`) and ports (14318, 13100), and
removed them at the end. The stack `agk-monitor` and its volumes were not touched.

## Input

Twelve events with `agk.project` = `synthetic/kit` (it passes the filter), all of one synthetic agent: one
`claude_code.api_request` with the agent name (from it "Kit document reads per role" takes the role), and one
`claude_code.tool_result` for each of these cases. Every text that must not be stored starts with `SYNTHETIC-`.

- `Read` (a kit document), `Write`, `Edit`, `Bash`, `Agent`, `SubagentHandback`
- Values that are not a valid JSON object: cut JSON, a plain text, a JSON list, a JSON string, an empty value

The section "Result without the rule" shows each value as it was sent.

## Commands

`<tmp>` is a folder outside the repo with `run.sh` and `check.py` (both below). Run from the repo root:

```
sed '/^        - transform\/tool_input$/d' plugin/skills/monitor/otel/collector.yaml > <tmp>/collector-without.yaml
diff plugin/skills/monitor/otel/collector.yaml <tmp>/collector-without.yaml
<tmp>/run.sh "$PWD" <tmp>/collector-without.yaml without
<tmp>/run.sh "$PWD" "$PWD/plugin/skills/monitor/otel/collector.yaml" with
docker ps -a --format '{{.Names}}' | grep agk352; docker volume ls -q | grep agk352; docker network ls | grep agk352
```

Output of `diff`: the config of the first run is the config of the commit without the new processor in the logs
pipeline.

```
133d132
<         - transform/tool_input
```

The last line of the commands printed nothing: no container, volume or network of the run is left.

## Result without the rule: all synthetic texts are stored

```
agk352-without-collector otel/opentelemetry-collector-contrib:0.161.0
agk352-without-loki grafana/loki:3.7.8
POST /v1/logs: 200 {"partialSuccess":{}}

Stored events, query {agk_project="synthetic/kit"}: 12. The attribute tool_input of each tool_result:
- Read: {"file_path": "/synthetic/kit/docs/process.md", "limit": 20}
- Write: {"file_path": "/synthetic/kit/new.txt", "content": "SYNTHETIC-CONTENT"}
- Edit: {"file_path": "/synthetic/kit/old.txt", "old_string": "SYNTHETIC-OLD", "new_string": "SYNTHETIC-NEW"}
- Bash: {"command": "cat a.txt && echo \"it's done\" > b.txt", "description": "SYNTHETIC-DESCRIPTION"}
- Agent: {"subagent_type": "agk:pm", "prompt": "SYNTHETIC-PROMPT"}
- SubagentHandback: {"message": "SYNTHETIC-MESSAGE"}
- cut JSON: {"file_path": "/synthetic/kit/cut.txt", "content": "SYNTHETIC-CUT
- no JSON: SYNTHETIC-TEXT
- JSON list: ["SYNTHETIC-LIST"]
- JSON string: "SYNTHETIC-STRING"
- empty value: (absent)
Synthetic texts found anywhere in the stored events: ['SYNTHETIC-CONTENT', 'SYNTHETIC-OLD', 'SYNTHETIC-NEW', 'SYNTHETIC-DESCRIPTION', 'SYNTHETIC-PROMPT', 'SYNTHETIC-MESSAGE', 'SYNTHETIC-CUT', 'SYNTHETIC-TEXT', 'SYNTHETIC-LIST', 'SYNTHETIC-STRING']
Read: target unchanged: True
Write: target unchanged: True
Edit: target unchanged: True
Bash: target unchanged: True
```

The rest of this output (the board queries) differs from the run with the rule only in these lines:

```diff
--- without
+++ with
-- cut JSON: tool=Write target='/synthetic/kit/cut.txt' tool_input=(absent)
+- cut JSON: tool=Write target='' tool_input=(absent)
-- cut JSON: tool=Write target='/synthetic/kit/cut.txt' tool_input=(absent)
+- cut JSON: tool=Write target='' tool_input=(absent)
-Collector log: 0 statement warnings, 0 errors, 0 lines with a synthetic text
+Collector log: 4 statement warnings, 0 errors, 0 lines with a synthetic text
```

The boards showed a file path for the cut JSON before, and show none now: nothing of a value that is not a valid JSON
object is stored.

## Result with the rule: no synthetic text is stored, and the boards give the same targets

The queries are read from the board files of the commit, with the board variables filled in by hand. `tool_input=(absent)`
in the panel output is the `drop tool_input` of the queries. In "Now" each case is its own query that ends right after
the event of the case.

```
agk352-with-collector otel/opentelemetry-collector-contrib:0.161.0
agk352-with-loki grafana/loki:3.7.8
POST /v1/logs: 200 {"partialSuccess":{}}

Stored events, query {agk_project="synthetic/kit"}: 12. The attribute tool_input of each tool_result:
- Read: {"file_path":"/synthetic/kit/docs/process.md"}
- Write: {"file_path":"/synthetic/kit/new.txt"}
- Edit: {"file_path":"/synthetic/kit/old.txt"}
- Bash: {"command":"cat a.txt \u0026\u0026 echo \"it's done\" \u003e b.txt"}
- Agent: (absent)
- SubagentHandback: (absent)
- cut JSON: (absent)
- no JSON: (absent)
- JSON list: (absent)
- JSON string: (absent)
- empty value: (absent)
Synthetic texts found anywhere in the stored events: none
Read: target unchanged: True
Write: target unchanged: True
Edit: target unchanged: True
Bash: target unchanged: True

"Steps of the launch", query A:
  {agk_project="synthetic/kit"} |= "claude_code.tool_result" | agent_id=~"synthetic-agent|none" | line_format "{{.tool_input}}" | json file_path="file_path" | line_format "{{.tool_parameters}}" | json full_command="full_command" | line_format "{{.event_name}}" | drop tool_input, tool_parameters, __error__, __error_details__ | duration_ms <= 120000 | label_format agk_target="{{.file_path}}{{.full_command}}"
- Read: tool=Read target='/synthetic/kit/docs/process.md' tool_input=(absent)
- Write: tool=Write target='/synthetic/kit/new.txt' tool_input=(absent)
- Bash: tool=Bash target='cat a.txt && echo "it\'s done" > b.txt' tool_input=(absent)
- Agent: tool=Agent target='' tool_input=(absent)
- SubagentHandback: tool=SubagentHandback target='' tool_input=(absent)
- cut JSON: tool=Write target='' tool_input=(absent)
- no JSON: tool=Write target='' tool_input=(absent)
- JSON list: tool=Write target='' tool_input=(absent)
- JSON string: tool=Write target='' tool_input=(absent)
- empty value: tool=Write target='' tool_input=(absent)

"Steps of the launch", query C:
  {agk_project="synthetic/kit"} |= "claude_code.tool_result" | agent_id=~"synthetic-agent|none" | line_format "{{.tool_input}}" | json file_path="file_path" | line_format "{{.tool_parameters}}" | json full_command="full_command" | line_format "{{.event_name}}" | drop tool_input, tool_parameters, __error__, __error_details__ | duration_ms > 120000 | label_format agk_target="{{.file_path}}{{.full_command}}"
- Edit: tool=Edit target='/synthetic/kit/old.txt' tool_input=(absent)

"Steps of the launch (table)", query A:
  {agk_project="synthetic/kit"} |= "claude_code.tool_result" or "claude_code.api_request" | agent_id=~"synthetic-agent|none" | line_format "{{.tool_input}}" | json file_path="file_path" | line_format "{{.tool_parameters}}" | json full_command="full_command" | line_format "{{.event_name}}" | drop tool_input, tool_parameters, __error__, __error_details__ | label_format agk_tool=`{{ or .tool_name "API request" }}`, agk_target=`{{ .file_path }}{{ .full_command }}{{ if .input_tokens }}{{ .model }}{{ end }}`, agk_tokens=`{{ if .input_tokens }}{{ add (int .input_tokens) (int .output_tokens) (int .cache_read_tokens) (int .cache_creation_tokens) }}{{ end }}`
- Read: tool=Read target='/synthetic/kit/docs/process.md' tool_input=(absent)
- Write: tool=Write target='/synthetic/kit/new.txt' tool_input=(absent)
- Edit: tool=Edit target='/synthetic/kit/old.txt' tool_input=(absent)
- Bash: tool=Bash target='cat a.txt && echo "it\'s done" > b.txt' tool_input=(absent)
- Agent: tool=Agent target='' tool_input=(absent)
- SubagentHandback: tool=SubagentHandback target='' tool_input=(absent)
- cut JSON: tool=Write target='' tool_input=(absent)
- no JSON: tool=Write target='' tool_input=(absent)
- JSON list: tool=Write target='' tool_input=(absent)
- JSON string: tool=Write target='' tool_input=(absent)
- empty value: tool=Write target='' tool_input=(absent)
- api_request: tool=API request target='synthetic-model' tool_input=(absent)

"Kit document reads per role", instant query A:
  sum by (agk_role, agk_doc) (sum by (agent_id, agk_doc) (count_over_time({agk_project="synthetic/kit"} |= "claude_code.tool_result" | tool_name="Read" | line_format "{{.tool_input}}" | json file_path="file_path" | drop __error__, __error_details__ | label_format agk_doc=`{{ regexReplaceAll "^.*/((?:docs|\\.agents/skills|plugin/skills)/.+|AGENTS\\.md|CLAUDE\\.md)$" .file_path "${1}" }}` | agk_doc=~"(docs|\\.agents/skills|plugin/skills)/.+|AGENTS\\.md|CLAUDE\\.md" [1h])) * on (agent_id) group_left (agk_role) (count by (agent_id, agk_role) (count_over_time({agk_project="synthetic/kit"} |= "claude_code.tool_result" or "claude_code.api_request" | agent_id="" or agent_name!="" | label_format agk_role=`{{ if not .agent_id }}orchestrator{{ else }}{{ with regexReplaceAll "^.*:" .agent_name "" }}{{ if eq . "pm" }}pm{{ else if or (eq . "software-engineer") (eq . "frontend-engineer") }}engineer{{ else if eq . "qa-engineer" }}qa-claude{{ else if eq . "planner" }}planner{{ else }}other{{ end }}{{ end }}{{ end }}` [1h])) > bool 0) or label_replace(sum by (agent_id, agk_doc) (count_over_time({agk_project="synthetic/kit"} |= "claude_code.tool_result" | tool_name="Read" | line_format "{{.tool_input}}" | json file_path="file_path" | drop __error__, __error_details__ | label_format agk_doc=`{{ regexReplaceAll "^.*/((?:docs|\\.agents/skills|plugin/skills)/.+|AGENTS\\.md|CLAUDE\\.md)$" .file_path "${1}" }}` | agk_doc=~"(docs|\\.agents/skills|plugin/skills)/.+|AGENTS\\.md|CLAUDE\\.md" [1h])) unless on (agent_id) count by (agent_id, agk_role) (count_over_time({agk_project="synthetic/kit"} |= "claude_code.tool_result" or "claude_code.api_request" | agent_id="" or agent_name!="" | label_format agk_role=`{{ if not .agent_id }}orchestrator{{ else }}{{ with regexReplaceAll "^.*:" .agent_name "" }}{{ if eq . "pm" }}pm{{ else if or (eq . "software-engineer") (eq . "frontend-engineer") }}engineer{{ else if eq . "qa-engineer" }}qa-claude{{ else if eq . "planner" }}planner{{ else }}other{{ end }}{{ end }}{{ end }}` [1h])), "agk_role", "other", "", ""))
- {'agk_doc': 'docs/process.md', 'agk_role': 'engineer'} = 1

"Now", query E, newest call (limit 1) at the time of each case:
  {agk_project="synthetic/kit"} |= "claude_code.tool_result" | label_format agk_agent=`{{ or .agent_id "orchestrator" }}` | agk_agent=~"synthetic-agent|none" | line_format "{{.tool_input}}" | json file_path="file_path" | line_format "{{.tool_parameters}}" | json full_command="full_command" | label_format agk_last_tool=`{{ .tool_name }}`, agk_target=`{{ $target := "" }}{{ if or (eq .tool_name "Read") (eq .tool_name "Write") (eq .tool_name "Edit") }}{{ $target = .file_path }}{{ else if eq .tool_name "Bash" }}{{ $target = .full_command }}{{ end }}{{ regexReplaceAll "\\s+" (regexReplaceAll "[^\\s/]*(?:@|%40)[^\\s/]*" $target "***") " " | trim | trunc 100 }}` | line_format "{{.agk_last_tool}}" | drop __error__, __error_details__ | keep agk_last_tool, agk_target
- Read: {"agk_last_tool": "Read", "agk_target": "/synthetic/kit/docs/process.md"}
- Write: {"agk_last_tool": "Write", "agk_target": "/synthetic/kit/new.txt"}
- Edit: {"agk_last_tool": "Edit", "agk_target": "/synthetic/kit/old.txt"}
- Bash: {"agk_last_tool": "Bash", "agk_target": "cat a.txt && echo \"it's done\" > b.txt"}

Collector log: 4 statement warnings, 0 errors, 0 lines with a synthetic text
```

The 4 statement warnings of the Collector are `ParseJSON` on the cut JSON, the plain text, the JSON string and the empty
value. They name the statement and the parse error and hold none of the synthetic texts.

## `run.sh`

```bash
#!/usr/bin/env bash
# Issue #352: run the pinned Collector and Loki with empty storage, send synthetic events, read them back.
# Usage: run.sh <repo> <collector.yaml> <name of the run>
set -euo pipefail
REPO=$1 CONFIG=$2 RUN=agk352-$3
HERE=$(dirname "$(readlink -f "$0")")
SKILL=$REPO/plugin/skills/monitor
image() { sed -n "s|^ *image: \($1:[^ ]*\).*|\1|p" "$SKILL/compose.yaml"; }
cleanup() {
  docker rm -f -v "$RUN-collector" "$RUN-loki" >/dev/null 2>&1 || true
  docker volume rm "$RUN-loki" >/dev/null 2>&1 || true
  docker network rm "$RUN" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker network create "$RUN" >/dev/null
docker volume create "$RUN-loki" >/dev/null
docker run -d --name "$RUN-loki" --network "$RUN" --network-alias loki -m 1g -p 127.0.0.1:13100:3100 \
  -v "$SKILL/otel/loki.yaml:/etc/loki/loki.yaml:ro" -v "$RUN-loki:/loki" \
  "$(image grafana/loki)" -config.file=/etc/loki/loki.yaml >/dev/null
# The metrics pipeline gets no data in this run, so its write address needs no Prometheus.
docker run -d --name "$RUN-collector" --network "$RUN" -m 512m -p 127.0.0.1:14318:4318 \
  -e AGK_PROJECT_PATTERN='^(synthetic/kit)$' -e AGK_PROMETHEUS_WRITE_URL=http://prometheus:9090/api/v1/write \
  -e AGK_LOKI_OTLP_URL=http://loki:3100/otlp -v "$CONFIG:/etc/otelcol/collector.yaml:ro" \
  "$(image otel/opentelemetry-collector-contrib)" --config=/etc/otelcol/collector.yaml >/dev/null
docker ps --filter "name=$RUN-" --format '{{.Names}} {{.Image}}'
python3 "$HERE/check.py" "$SKILL/grafana/boards"
docker logs "$RUN-collector" >"$HERE/$RUN-collector.log" 2>&1
echo
echo "Collector log: $(grep -c $'\twarn\t.*failed to execute statement' "$HERE/$RUN-collector.log" || true) statement warnings," \
  "$(grep -c $'\terror\t' "$HERE/$RUN-collector.log" || true) errors," \
  "$(grep -c SYNTHETIC "$HERE/$RUN-collector.log" || true) lines with a synthetic text"
```

## `check.py`

```python
"""Issue #352: send synthetic Claude Code events to the Collector, print what Loki stored and what the boards get."""
import json, sys, time, urllib.parse, urllib.request
from pathlib import Path
OTLP, LOKI, BOARDS = "http://127.0.0.1:14318", "http://127.0.0.1:13100", Path(sys.argv[1])
S = 10**9
DOC = "/synthetic/kit/docs/process.md"
COMMAND = "cat a.txt && echo \"it's done\" > b.txt"
AGENT = "synthetic-agent"
# (case, tool, tool_input as text, tool_parameters)
CASES = [
    ("Read", "Read", json.dumps({"file_path": DOC, "limit": 20}), {}),
    ("Write", "Write", json.dumps({"file_path": "/synthetic/kit/new.txt", "content": "SYNTHETIC-CONTENT"}), {}),
    ("Edit", "Edit", json.dumps({"file_path": "/synthetic/kit/old.txt", "old_string": "SYNTHETIC-OLD",
                                 "new_string": "SYNTHETIC-NEW"}), {}),
    ("Bash", "Bash", json.dumps({"command": COMMAND, "description": "SYNTHETIC-DESCRIPTION"}),
     {"bash_command": "cat", "full_command": COMMAND}),
    ("Agent", "Agent", json.dumps({"subagent_type": "agk:pm", "prompt": "SYNTHETIC-PROMPT"}), {}),
    ("SubagentHandback", "SubagentHandback", json.dumps({"message": "SYNTHETIC-MESSAGE"}), {}),
    ("cut JSON", "Write", '{"file_path": "/synthetic/kit/cut.txt", "content": "SYNTHETIC-CUT', {}),
    ("no JSON", "Write", "SYNTHETIC-TEXT", {}),
    ("JSON list", "Write", '["SYNTHETIC-LIST"]', {}),
    ("JSON string", "Write", '"SYNTHETIC-STRING"', {}),
    ("empty value", "Write", "", {}),
]
TEXTS = ["SYNTHETIC-" + x for x in ("CONTENT", "OLD", "NEW", "DESCRIPTION", "PROMPT", "MESSAGE", "CUT", "TEXT",
                                    "LIST", "STRING")]


def get(path, **query):
    with urllib.request.urlopen(LOKI + path + "?" + urllib.parse.urlencode(query), timeout=20) as r:
        return json.load(r)["data"]["result"]


def wait(what, check, seconds=120):
    end = time.time() + seconds
    while True:
        try:
            value = check()
            if value:
                return value
        except OSError:
            pass
        if time.time() > end:
            raise SystemExit(f"timeout: {what}")
        time.sleep(1)


def post(body):
    req = urllib.request.Request(OTLP + "/v1/logs", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status, r.read().decode()


def record(at, name, **attributes):
    attributes = {"event.name": name, "session.id": "synthetic-session", "agent_id": AGENT} | attributes
    return {"timeUnixNano": str(at), "body": {"stringValue": f"claude_code.{name}"},
            "attributes": [{"key": k, "value": {"stringValue": v}} for k, v in attributes.items()]}


def expr(board, title, ref):
    stack = list(json.loads((BOARDS / f"{board}.json").read_text())["panels"])
    for p in stack:
        stack.extend(p.get("panels", []))
    (panel,) = [p for p in stack if p["title"] == title]
    (target,) = [t for t in panel["targets"] if t["refId"] == ref]
    # the board variables, filled in by hand
    return (target["expr"].replace("$project", "synthetic/kit").replace("$launch_agents", f"{AGENT}|none")
            .replace("$now_agents", f"{AGENT}|none").replace("$__range", "1h"))


def rows(streams):
    return sorted(((int(at), s["stream"]) for s in streams for at, _ in s["values"]), key=lambda r: r[0])


wait("loki", lambda: urllib.request.urlopen(LOKI + "/ready", timeout=5).status == 200)
wait("collector", lambda: post({})[0] == 200)
base = time.time_ns() - 60 * S
times = {base + i * S: case for i, (case, *_) in enumerate(CASES)}
records = [record(at, "tool_result", tool_name=tool, tool_input=text, tool_parameters=json.dumps(parameters),
                  duration_ms="150000" if tool == "Edit" else "1200", success="true")
           for at, (_, tool, text, parameters) in zip(times, CASES)]
# gives the agent its name, from which "Kit document reads per role" takes the role
records.append(record(base + len(CASES) * S, "api_request", agent_name="agk:software-engineer", model="synthetic-model",
                      input_tokens="1", output_tokens="2", cache_read_tokens="3", cache_creation_tokens="4"))
print("POST /v1/logs:", *post({"resourceLogs": [{"resource": {"attributes": [
    {"key": k, "value": {"stringValue": v}} for k, v in (("agk.project", "synthetic/kit"),
                                                         ("service.name", "claude-code"))]},
    "scopeLogs": [{"logRecords": records}]}]}))

span = {"start": base - S, "end": base + 60 * S, "limit": 5000}
everything = '{agk_project="synthetic/kit"}'
stored = wait("all events", lambda: (lambda r: r if len(r) == len(records) else None)(
    rows(get("/loki/api/v1/query_range", query=everything, **span))))
print(f"\nStored events, query {everything}: {len(stored)}. The attribute tool_input of each tool_result:")
for at, s in stored:
    if at in times:
        print(f"- {times[at]}: {s.get('tool_input', '(absent)')}")
dump = json.dumps(get("/loki/api/v1/query_range", query=everything, **span))
print("Synthetic texts found anywhere in the stored events:", [t for t in TEXTS if t in dump] or "none")
for case, _, text, _ in CASES[:4]:
    sent, (kept,) = json.loads(text), [json.loads(s.get("tool_input") or "{}") for at, s in stored if times.get(at) == case]
    print(f"{case}: target unchanged:", all(kept.get(k) == sent[k] for k in ("file_path", "command") if k in sent))

for title, refs in (("Steps of the launch", "AC"), ("Steps of the launch (table)", "A")):
    for ref in refs:
        query = expr("history", title, ref)
        print(f'\n"{title}", query {ref}:\n  {query}')
        for at, s in rows(get("/loki/api/v1/query_range", query=query, **span)):
            print(f"- {times.get(at, 'api_request')}: tool={s.get('agk_tool', s.get('tool_name'))} "
                  f"target={s.get('agk_target', '')!r} tool_input={s.get('tool_input', '(absent)')}")

query = expr("history", "Kit document reads per role", "A")
print(f'\n"Kit document reads per role", instant query A:\n  {query}')
for s in get("/loki/api/v1/query", query=query, time=time.time_ns()):
    print(f"- {s['metric']} = {s['value'][1]}")

query = expr("live", "Now", "E")
print(f'\n"Now", query E, newest call (limit 1) at the time of each case:\n  {query}')
for at, case in times.items():
    if case in ("Read", "Write", "Edit", "Bash"):
        ((_, s),) = rows(get("/loki/api/v1/query_range", query=query, start=base - S, end=at + 1, limit=1,
                             direction="backward"))
        print(f"- {case}: {json.dumps({k: s.get(k) for k in ('agk_last_tool', 'agk_target')})}")
```
