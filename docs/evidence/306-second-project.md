# Evidence for issue #306: `board.py up` in a second project

The QA sandbox has no Docker. The engineer ran the live check and recorded it here. QA reads this file and does not
repeat it.

- Checked commit: `d28a4958ee4627a562231a96d70ade0f3256d7ac`
- Date: 2026-12-27, 20:53 UTC. Images: the pinned images of `compose.yaml`
- Between the checked commit and the head of the `## Engineer: DONE` range only this file is added, so this command
  prints nothing: `git diff --stat d28a4958ee4627a562231a96d70ade0f3256d7ac HEAD -- plugin/ tests/ docs/specs/`

The run used the real `board.py`, `compose.yaml` and Docker, with a temporary `XDG_STATE_HOME`, the compose project
`agk306`, its own ports, two empty git repos and a fake `gh` that names the project after the folder. All names are
synthetic. The stack `agk-monitor`, its volumes and the real project list were not touched.

## Result

| Log record | sent | in Loki |
|---|---|---|
| "A before the second up" | after `up` in `project-a` | yes |
| "B before the second up" | after `up` in `project-a` | no, also not at the end of the run |
| "B after the second up" | after `up` in `project-b/sub`, while the stack ran | yes |
| "A after the second up" | after `up` in `project-b/sub`, while the stack ran | yes |

The Collector answers HTTP 200 also for a record that it drops. `stored.py` waits for the record it names and then
10 s more, before it lists all records in Loki.

`facts.py` did not start in this run: `board.py` looks up the Docker network by its fixed name `agk-monitor_default`,
and the run had its own compose project name. The check does not need it.

## Commands and output

`<scripts>` is a folder with the four scripts below, `<tmp>` an empty folder, both outside the repo. From the repo root:

```
<scripts>/run.sh "$PWD" <tmp>
```

Full output (of `up`, the lines of `board.py`, without the progress lines of Docker):

```
$ cd <tmp>/project-a && board.py up
board: added synthetic/project-a (<tmp>/project-a) to the project list <tmp>/state/agent-graph-kit/monitor-projects.json
board: otelHeadersHelper for the user settings: <tmp>/state/agent-graph-kit/otel-headers.py
board: facts.py was not started: no IPv4 gateway address found for the Docker network agk-monitor_default (`docker network inspect`). The boards miss the facts metrics; the rest runs.
board: Grafana: http://127.0.0.1:13000  (user admin, password in <tmp>/state/agent-graph-kit/grafana-admin)
board: OTLP: gRPC 127.0.0.1:14317, HTTP http://127.0.0.1:14318
board: Prometheus: http://127.0.0.1:19090  Loki: http://127.0.0.1:13100
board: the stack runs in the background; `board.py down` stops it.
exit 0

$ cat <tmp>/state/agent-graph-kit/monitor-projects.json
[
  {
    "project": "synthetic/project-a",
    "repo": "<tmp>/project-a"
  }
]
exit 0

$ AGK_PROJECT_PATTERN of the Collector container
AGK_PROJECT_PATTERN=^(synthetic/project-a)$

$ python3 <scripts>/send.py A before the second up synthetic/project-a
sent 'A before the second up' with agk.project=synthetic/project-a: HTTP 200
exit 0

$ python3 <scripts>/send.py B before the second up synthetic/project-b
sent 'B before the second up' with agk.project=synthetic/project-b: HTTP 200
exit 0

$ python3 <scripts>/stored.py A before the second up
in Loki: 1 record(s)
  agk.project=synthetic/project-a  'A before the second up'
exit 0

$ cd <tmp>/project-b/sub && board.py up
board: added synthetic/project-b (<tmp>/project-b) to the project list <tmp>/state/agent-graph-kit/monitor-projects.json
board: otelHeadersHelper for the user settings: <tmp>/state/agent-graph-kit/otel-headers.py
board: facts.py was not started: no IPv4 gateway address found for the Docker network agk-monitor_default (`docker network inspect`). The boards miss the facts metrics; the rest runs.
board: Grafana: http://127.0.0.1:13000  (user admin, password in <tmp>/state/agent-graph-kit/grafana-admin)
board: OTLP: gRPC 127.0.0.1:14317, HTTP http://127.0.0.1:14318
board: Prometheus: http://127.0.0.1:19090  Loki: http://127.0.0.1:13100
board: the stack runs in the background; `board.py down` stops it.
exit 0

$ cat <tmp>/state/agent-graph-kit/monitor-projects.json
[
  {
    "project": "synthetic/project-a",
    "repo": "<tmp>/project-a"
  },
  {
    "project": "synthetic/project-b",
    "repo": "<tmp>/project-b"
  }
]
exit 0

$ stat -c %a <tmp>/state/agent-graph-kit/monitor-projects.json
600
exit 0

$ AGK_PROJECT_PATTERN of the Collector container
AGK_PROJECT_PATTERN=^(synthetic/project-a|synthetic/project-b)$

$ python3 <scripts>/send.py B after the second up synthetic/project-b
sent 'B after the second up' with agk.project=synthetic/project-b: HTTP 200
exit 0

$ python3 <scripts>/send.py A after the second up synthetic/project-a
sent 'A after the second up' with agk.project=synthetic/project-a: HTTP 200
exit 0

$ python3 <scripts>/stored.py B after the second up
in Loki: 3 record(s)
  agk.project=synthetic/project-a  'A before the second up'
  agk.project=synthetic/project-b  'B after the second up'
  agk.project=synthetic/project-a  'A after the second up'
exit 0

$ board.py down, then docker compose down -v
exit 0
exit 0
left: 0 containers, 0 volumes, 0 networks
```

## Scripts

`run.sh`:

```bash
#!/bin/bash
# run.sh <repo root> <empty folder outside the repo>
board="$1/plugin/skills/monitor/board.py"; tmp="$2"; here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$tmp/bin" "$tmp/project-a" "$tmp/project-b/sub"
cp "$here/fake-gh" "$tmp/bin/gh"; chmod +x "$tmp/bin/gh"
git init -q "$tmp/project-a"; git init -q "$tmp/project-b"
export PATH="$tmp/bin:$PATH" XDG_STATE_HOME="$tmp/state" COMPOSE_PROJECT_NAME=agk306
export AGK_OTLP_GRPC_PORT=14317 AGK_OTLP_HTTP_PORT=14318 AGK_PROMETHEUS_PORT=19090 AGK_LOKI_PORT=13100 \
  AGK_GRAFANA_PORT=13000 AGK_FACTS_PORT=19464
list="$XDG_STATE_HOME/agent-graph-kit/monitor-projects.json"
run() { echo "\$ $*"; "$@" 2>&1 | sed "s#$tmp#<tmp>#g"; echo "exit ${PIPESTATUS[0]}"; echo; }
up() { echo "\$ cd ${PWD/#$tmp/<tmp>} && board.py up"; python3 "$board" up > "$tmp/up.log" 2>&1; local code=$?
  grep '^board:' "$tmp/up.log" | sed "s#$tmp#<tmp>#g"; echo "exit $code"; echo; }
pattern() { echo "\$ AGK_PROJECT_PATTERN of the Collector container"
  docker inspect agk306-collector-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | grep AGK_PROJECT_PATTERN; echo; }

cd "$tmp/project-a" && up
run cat "$list"
pattern
run python3 "$here/send.py" "A before the second up" synthetic/project-a
run python3 "$here/send.py" "B before the second up" synthetic/project-b
run python3 "$here/stored.py" "A before the second up"
cd "$tmp/project-b/sub" && up
run cat "$list"
run stat -c '%a' "$list"
pattern
run python3 "$here/send.py" "B after the second up" synthetic/project-b
run python3 "$here/send.py" "A after the second up" synthetic/project-a
run python3 "$here/stored.py" "B after the second up"
echo '$ board.py down, then docker compose down -v'
python3 "$board" down > "$tmp/down.log" 2>&1; echo "exit $?"
AGK_UID=0 AGK_GID=0 AGK_PROJECT_PATTERN=x AGK_GRAFANA_ADMIN_FILE="$XDG_STATE_HOME/agent-graph-kit/grafana-admin" \
  docker compose -p agk306 -f "$1/plugin/skills/monitor/compose.yaml" down -v > "$tmp/clean.log" 2>&1; echo "exit $?"
echo "left: $(docker ps -aq --filter label=com.docker.compose.project=agk306 | wc -l) containers," \
  "$(docker volume ls -q --filter label=com.docker.compose.project=agk306 | wc -l) volumes," \
  "$(docker network ls -q --filter label=com.docker.compose.project=agk306 | wc -l) networks"
```

`fake-gh`:

```sh
#!/bin/sh
# answers only: gh repo view --json nameWithOwner -q .nameWithOwner
[ "$1 $2" = "repo view" ] || exit 1
echo "synthetic/$(basename "$(git rev-parse --show-toplevel)")"
```

`send.py`:

```python
"""send.py <text> <project>: one OTLP log record with agk.project, to the Collector."""
import json, os, sys, time, urllib.request
text, project = sys.argv[1:]
body = {"resourceLogs": [{"resource": {"attributes": [
    {"key": "service.name", "value": {"stringValue": "synthetic"}},
    {"key": "agk.project", "value": {"stringValue": project}}]},
    "scopeLogs": [{"logRecords": [{"timeUnixNano": str(time.time_ns()), "body": {"stringValue": text}}]}]}]}
url = f"http://127.0.0.1:{os.environ['AGK_OTLP_HTTP_PORT']}/v1/logs"
for _ in range(60):
    try:
        req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            print(f"sent {text!r} with agk.project={project}: HTTP {r.status}")
            break
    except OSError:
        time.sleep(1)
else:
    sys.exit("the Collector does not answer")
```

`stored.py`:

```python
"""stored.py <text of a record that must arrive>: wait for it (at most 60 s) and 10 s more, then print all records in Loki."""
import json, os, sys, time, urllib.parse, urllib.request
def read():
    q = urllib.parse.urlencode({"query": '{agk_project=~".+"}', "start": time.time_ns() - 3600 * 10**9,
                                "end": time.time_ns() + 60 * 10**9, "limit": 100})
    url = f"http://127.0.0.1:{os.environ['AGK_LOKI_PORT']}/loki/api/v1/query_range?{q}"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            streams = json.load(r)["data"]["result"]
    except OSError:
        return []
    return sorted((int(t), s["stream"]["agk_project"], line) for s in streams for t, line in s["values"])
for _ in range(60):
    if any(line == sys.argv[1] for _, _, line in read()):
        break
    time.sleep(1)
else:
    print(f"NOT ARRIVED: {sys.argv[1]!r}")
time.sleep(10)
rows = read()
print(f"in Loki: {len(rows)} record(s)")
for _, project, line in rows:
    print(f"  agk.project={project}  {line!r}")
```
