# Evidence for issue #337: the Collector deletes the account data

The QA sandbox has no Docker. The engineer ran the live check and recorded it here. QA reads this file and does not
repeat it.

- Checked commit: `f506f6137e2dde80a4cf5f4ee70606f8f22bbd4e`
- Date: 2026-12-27
- Images (those of `compose.yaml`): `otel/opentelemetry-collector-contrib:0.161.0`, `prom/prometheus:v3.15.0`,
  `grafana/loki:3.7.8`

Between the checked commit and the head of the `## Engineer: DONE` range only this file is added, so this command
prints nothing:

```
git diff --stat f506f6137e2dde80a4cf5f4ee70606f8f22bbd4e HEAD -- plugin/ tests/ docs/specs/
```

All values are synthetic. The run used its own containers, volumes, network (`agk337-*`) and ports (14318, 19090,
13100), and removed them at the end. The stack `agk-monitor` and its volumes were not touched.

## Input

Four records, each with `agk.project` = `synthetic/kit` (it passes the filter) and a `session.id`:

| Record | The five account attributes are on |
|---|---|
| metric `synthetic.account.on.resource` | the resource |
| metric `synthetic.account.on.record` | the data point |
| event "synthetic event, account data on the resource" | the resource |
| event "synthetic event, account data on the record" | the log record |

The metrics are delta sums, as Claude Code sends them.

## Commands

`<tmp>` is a folder outside the repo with `run.sh` and `check.py` (both below). Run from the repo root:

```
sed '/^        - transform\/no_account_data$/d' plugin/skills/monitor/otel/collector.yaml > <tmp>/collector-without.yaml
diff plugin/skills/monitor/otel/collector.yaml <tmp>/collector-without.yaml
<tmp>/run.sh "$PWD" <tmp>/collector-without.yaml without
<tmp>/run.sh "$PWD" "$PWD/plugin/skills/monitor/otel/collector.yaml" with
docker ps -a --format '{{.Names}}' | grep agk337; docker volume ls -q | grep agk337; docker network ls | grep agk337
```

Output of `diff`: the config of the first run is the config of the commit without the delete step in the two pipelines.

```
106d105
<         - transform/no_account_data
119d117
<         - transform/no_account_data
```

The last line of the commands printed nothing: no container, volume or network of the run is left.

## Result without the delete step: the queries find all five attributes

```
agk337-without-collector otel/opentelemetry-collector-contrib:0.161.0
agk337-without-loki grafana/loki:3.7.8
agk337-without-prometheus prom/prometheus:v3.15.0
POST /v1/metrics: 200 {"partialSuccess":{}}
POST /v1/logs: 200 {"partialSuccess":{}}

Prometheus, instant query {__name__=~"synthetic_.*"}
- synthetic_account_on_record_total = 7
  session_id: session-record
  account attributes: ['organization_id', 'user_account_id', 'user_account_uuid', 'user_email', 'user_id']
  all labels: {"__name__": "synthetic_account_on_record_total", "agk_project": "synthetic/kit", "job": "synthetic", "organization_id": "synthetic-org", "service_name": "synthetic", "session_id": "session-record", "user_account_id": "synthetic-account", "user_account_uuid": "synthetic-uuid", "user_email": "user@example.test", "user_id": "synthetic-user"}
- synthetic_account_on_resource_total = 7
  session_id: session-resource
  account attributes: ['organization_id', 'user_account_id', 'user_account_uuid', 'user_email', 'user_id']
  all labels: {"__name__": "synthetic_account_on_resource_total", "agk_project": "synthetic/kit", "job": "synthetic", "organization_id": "synthetic-org", "service_name": "synthetic", "session_id": "session-resource", "user_account_id": "synthetic-account", "user_account_uuid": "synthetic-uuid", "user_email": "user@example.test", "user_id": "synthetic-user"}
- label names of the whole storage, /api/v1/labels: ['__name__', 'agk_project', 'job', 'organization_id', 'service_name', 'session_id', 'user_account_id', 'user_account_uuid', 'user_email', 'user_id']

Loki, query_range {agk_project="synthetic/kit"}
- 'synthetic event, account data on the record'
  session_id: session-record
  account attributes: ['organization_id', 'user_account_id', 'user_account_uuid', 'user_email', 'user_id']
  all labels: {"agk_project": "synthetic/kit", "detected_level": "unknown", "organization_id": "synthetic-org", "service_name": "synthetic", "session_id": "session-record", "user_account_id": "synthetic-account", "user_account_uuid": "synthetic-uuid", "user_email": "user@example.test", "user_id": "synthetic-user"}
- 'synthetic event, account data on the resource'
  session_id: session-resource
  account attributes: ['organization_id', 'user_account_id', 'user_account_uuid', 'user_email', 'user_id']
  all labels: {"agk_project": "synthetic/kit", "detected_level": "unknown", "organization_id": "synthetic-org", "service_name": "synthetic", "session_id": "session-resource", "user_account_id": "synthetic-account", "user_account_uuid": "synthetic-uuid", "user_email": "user@example.test", "user_id": "synthetic-user"}
Collector errors: 0
```

## Result with the delete step: the same records arrive with `session_id` and without the five attributes

```
agk337-with-collector otel/opentelemetry-collector-contrib:0.161.0
agk337-with-loki grafana/loki:3.7.8
agk337-with-prometheus prom/prometheus:v3.15.0
POST /v1/metrics: 200 {"partialSuccess":{}}
POST /v1/logs: 200 {"partialSuccess":{}}

Prometheus, instant query {__name__=~"synthetic_.*"}
- synthetic_account_on_record_total = 7
  session_id: session-record
  account attributes: none
  all labels: {"__name__": "synthetic_account_on_record_total", "agk_project": "synthetic/kit", "job": "synthetic", "service_name": "synthetic", "session_id": "session-record"}
- synthetic_account_on_resource_total = 7
  session_id: session-resource
  account attributes: none
  all labels: {"__name__": "synthetic_account_on_resource_total", "agk_project": "synthetic/kit", "job": "synthetic", "service_name": "synthetic", "session_id": "session-resource"}
- label names of the whole storage, /api/v1/labels: ['__name__', 'agk_project', 'job', 'service_name', 'session_id']

Loki, query_range {agk_project="synthetic/kit"}
- 'synthetic event, account data on the record'
  session_id: session-record
  account attributes: none
  all labels: {"agk_project": "synthetic/kit", "detected_level": "unknown", "service_name": "synthetic", "session_id": "session-record"}
- 'synthetic event, account data on the resource'
  session_id: session-resource
  account attributes: none
  all labels: {"agk_project": "synthetic/kit", "detected_level": "unknown", "service_name": "synthetic", "session_id": "session-resource"}
Collector errors: 0
```

## `run.sh`

```bash
#!/usr/bin/env bash
# Issue #337: run the pinned Collector, Prometheus and Loki with empty storage, send synthetic OTLP, read it back.
# Usage: run.sh <repo> <collector.yaml> <name of the run>
set -euo pipefail
REPO=$1 CONFIG=$2 RUN=agk337-$3
HERE=$(dirname "$(readlink -f "$0")")
OTEL=$REPO/plugin/skills/monitor/otel
cleanup() {
  docker rm -f -v "$RUN-collector" "$RUN-prometheus" "$RUN-loki" >/dev/null 2>&1 || true
  docker volume rm "$RUN-prometheus" "$RUN-loki" >/dev/null 2>&1 || true
  docker network rm "$RUN" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker network create "$RUN" >/dev/null
docker volume create "$RUN-prometheus" >/dev/null
docker volume create "$RUN-loki" >/dev/null
docker run -d --name "$RUN-prometheus" --network "$RUN" --network-alias prometheus -m 1g -p 127.0.0.1:19090:9090 \
  -v "$OTEL/prometheus.yml:/etc/prometheus/prometheus.yml:ro" -v "$OTEL/rules:/etc/prometheus/rules:ro" \
  -v "$RUN-prometheus:/prometheus" prom/prometheus:v3.15.0 --config.file=/etc/prometheus/prometheus.yml \
  --storage.tsdb.path=/prometheus --storage.tsdb.retention.time=365d --web.enable-remote-write-receiver >/dev/null
docker run -d --name "$RUN-loki" --network "$RUN" --network-alias loki -m 1g -p 127.0.0.1:13100:3100 \
  -v "$OTEL/loki.yaml:/etc/loki/loki.yaml:ro" -v "$RUN-loki:/loki" \
  grafana/loki:3.7.8 -config.file=/etc/loki/loki.yaml >/dev/null
docker run -d --name "$RUN-collector" --network "$RUN" -m 512m -p 127.0.0.1:14318:4318 \
  -e AGK_PROJECT_PATTERN='^(synthetic/kit)$' -e AGK_PROMETHEUS_WRITE_URL=http://prometheus:9090/api/v1/write \
  -e AGK_LOKI_OTLP_URL=http://loki:3100/otlp -v "$CONFIG:/etc/otelcol/collector.yaml:ro" \
  otel/opentelemetry-collector-contrib:0.161.0 --config=/etc/otelcol/collector.yaml >/dev/null
docker ps --filter "name=$RUN-" --format '{{.Names}} {{.Image}}'
python3 "$HERE/check.py"
echo "Collector errors: $(docker logs "$RUN-collector" 2>&1 | grep -ciE $'\terror\t' || true)"
```

## `check.py`

```python
"""Issue #337: send four synthetic records to the Collector and print what Prometheus and Loki stored."""
import json, time, urllib.parse, urllib.request
OTLP, PROM, LOKI = "http://127.0.0.1:14318", "http://127.0.0.1:19090", "http://127.0.0.1:13100"
ACCOUNT = {"user.email": "user@example.test", "user.id": "synthetic-user", "user.account_uuid": "synthetic-uuid",
           "user.account_id": "synthetic-account", "organization.id": "synthetic-org"}
NAMES = sorted(name.replace(".", "_") for name in ACCOUNT)


def get(url, **query):
    with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(query), timeout=10) as r:
        return json.load(r)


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


def post(path, body):
    req = urllib.request.Request(OTLP + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        print(f"POST {path}: {r.status} {r.read().decode()}")


def attrs(d):
    return [{"key": k, "value": {"stringValue": v}} for k, v in d.items()]


for what, url in (("prometheus", PROM + "/-/ready"), ("loki", LOKI + "/ready")):
    wait(what, lambda: urllib.request.urlopen(url, timeout=5).status == 200)
wait("collector", lambda: urllib.request.urlopen(urllib.request.Request(
    OTLP + "/v1/logs", b"{}", {"Content-Type": "application/json"}), timeout=5).status == 200)

now = time.time_ns()
metrics, logs = [], []
for level in ("resource", "record"):
    resource = {"agk.project": "synthetic/kit", "service.name": "synthetic"} | (ACCOUNT if level == "resource" else {})
    record = {"session.id": f"session-{level}"} | (ACCOUNT if level == "record" else {})
    point = {"attributes": attrs(record), "startTimeUnixNano": str(now - 10**9), "timeUnixNano": str(now), "asDouble": 7}
    metrics.append({"resource": {"attributes": attrs(resource)}, "scopeMetrics": [{"metrics": [{
        "name": f"synthetic.account.on.{level}",
        "sum": {"aggregationTemporality": 1, "isMonotonic": True, "dataPoints": [point]}}]}]})
    logs.append({"resource": {"attributes": attrs(resource)}, "scopeLogs": [{"logRecords": [{
        "timeUnixNano": str(now), "body": {"stringValue": f"synthetic event, account data on the {level}"},
        "attributes": attrs(record)}]}]})
post("/v1/metrics", {"resourceMetrics": metrics})
post("/v1/logs", {"resourceLogs": logs})


def series():
    data = get(PROM + "/api/v1/query", query='{__name__=~"synthetic_.*"}')["data"]["result"]
    return data if len(data) == 2 else None


def events():
    data = get(LOKI + "/loki/api/v1/query_range", query='{agk_project="synthetic/kit"}',
               start=now - 60 * 10**9, end=now + 60 * 10**9)["data"]["result"]
    return data if len(data) == 2 else None


def report(title, labels):
    print(f"{title}\n  session_id: {labels.get('session_id')}\n  account attributes: "
          f"{[n for n in NAMES if n in labels] or 'none'}\n  all labels: {json.dumps(labels, sort_keys=True)}")


found = wait("two series in Prometheus", series)
print("\nPrometheus, instant query {__name__=~\"synthetic_.*\"}")
for s in sorted(found, key=lambda s: s["metric"]["__name__"]):
    report(f"- {s['metric']['__name__']} = {s['value'][1]}", s["metric"])
print("- label names of the whole storage, /api/v1/labels:", get(PROM + "/api/v1/labels")["data"])
print("\nLoki, query_range {agk_project=\"synthetic/kit\"}")
for s in sorted(wait("two events in Loki", events), key=lambda s: s["values"][0][1]):
    report(f"- {s['values'][0][1]!r}", s["stream"])
```
