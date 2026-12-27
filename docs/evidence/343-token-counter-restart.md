# Evidence for issue #343: token counters that start again

The QA sandbox has no Docker and no `promtool`. The checks that need Docker were run by the engineer and are
recorded here. QA reads this file and does not repeat them.

- Checked commit: `44d1c371e987e5d825e7df9994cb2f55435c337c`
- Commit before the fix (the old rule): `37d8ddaa554e6eba2372fc602a75e1474bce2d4e`
- Date: 2026-12-27
- Image: `prom/prometheus:v3.15.0` (the image of `compose.yaml`)

Between the checked commit and the head of the `## Engineer: DONE` range the rules do not change (the only later
commit adds this file), so this command prints nothing:

```
git diff --stat 44d1c371e987e5d825e7df9994cb2f55435c337c HEAD -- plugin/ tests/
```

This file holds only sums, counts and the label `issue`. It holds no e-mail, account id, organization id, user id
or session id.

## (a) `promtool test rules` on `agk_test.yaml`: all cases pass

Command, run from the repo root (`--junit=/dev/stdout` makes the output name each case):

```
docker run --rm --network none -v "$PWD/plugin/skills/monitor/otel/rules":/r:ro --entrypoint promtool prom/prometheus:v3.15.0 test rules --junit=/dev/stdout /r/agk_test.yaml
```

Full output:

```
  SUCCESS

<testsuites><testsuite name="/r/agk_test.yaml" tests="12" failures="0" errors="0" skipped="0" timestamp="2026-12-27T14:20:21"><testcase name="tokens_go_to_marker_issue"></testcase><testcase name="orchestrator_time_not_twice"></testcase><testcase name="codex_cached_input_split"></testcase><testcase name="stage_level_without_issue"></testcase><testcase name="no_marker_keeps_data"></testcase><testcase name="orchestrator_alone_and_cap"></testcase><testcase name="tokens_restart_lower_value_after_pause"></testcase><testcase name="tokens_restart_higher_value_after_pause"></testcase><testcase name="tokens_short_pause_is_no_restart"></testcase><testcase name="tokens_restart_fall_without_pause"></testcase><testcase name="codex_restart_after_pause"></testcase><testcase name="runaway_issue_sum_after_restarts"></testcase></testsuite></testsuites>
--- stderr ---

EXIT: 0
```

The new cases do find the fault: on the old `agk.yml`, `tokens_restart_lower_value_after_pause` gives a sum of 80
(expected 480) and a lowest sample of -350, `tokens_restart_higher_value_after_pause` gives 950 (expected 1350),
and the sum of `Runaway issue` gives 1989 (expected 3229). `tokens_short_pause_is_no_restart` passes with both.

## (b) The real stored data

The volume was mounted read-only and copied inside a separate container with no network. Prometheus ran on the copy:

```
docker run -d --name agk343-copy --network none -m 4g -v agk-monitor_prometheus-data:/src:ro \
  --entrypoint sh prom/prometheus:v3.15.0 -c 'mkdir -p /tmp/data && cp -r /src/. /tmp/data/ &&
  rm -f /tmp/data/lock && printf "global: {}\n" > /tmp/p.yml && exec prometheus --config.file=/tmp/p.yml \
  --storage.tsdb.path=/tmp/data --storage.tsdb.retention.time=365d --query.max-samples=500000000'
git show 37d8ddaa554e6eba2372fc602a75e1474bce2d4e:plugin/skills/monitor/otel/rules/agk.yml > <tmp>/agk-old.yml
python3 <tmp>/measure.py <tmp>/agk-old.yml plugin/skills/monitor/otel/rules/agk.yml
docker rm -f agk343-copy
```

What the output below shows:

- The cause (part 1): the Claude counter never fell after a pause of up to 301 s (0 of 1032 steps). After a pause of
  360 s and more it fell in 227 of 284 steps. No pause was between 302 s and 359 s. This fits the default `max_stale`
  of 5 minutes of the Collector's `delta_to_cumulative` processor. In the other 57 steps the new
  value was not lower than the old one. The stored data cannot show a restart there; that they are restarts too
  follows from the 5 minutes of the Collector
- Every stored step of the Codex counter has a pause of 360 s or more, and the value fell in 30 of 90
- The old form (part 2) counts 41,156,184 Claude tokens and has samples down to -4,890,419. The new form counts
  120,708,248, which equals the full count that part 1 computes from the raw samples in Python (each pause of 360 s or more is a
  restart there), and its lowest sample is 0. The
  same holds for Codex (the numbers in part 2 add up all its `token_type` values, so parts are counted twice there)
- The whole rule as it is in `agk.yml` (part 3): the lowest sample goes from -4,890,419 to 0. Issue 327 has 23,510,262
  tokens, the next issue (326) 16,067,271. `issue=''` is work with no issue in the marker, or with no marker

`measure.py`:

```python
"""Issue #343: measure token counter restarts on a copy of the stored data. Prints only sums and counts."""
import json, subprocess, sys, urllib.parse
OLD, NEW = sys.argv[1], sys.argv[2]          # the agk.yml of the commit before the fix, and of the fix
END, DAYS = "2026-12-08T00:00:00Z", "25d"    # 2026-11-13 00:00 to 2026-12-08 00:00 UTC, all stored data
CLAUDE, CODEX = "claude_code_token_usage_tokens_total", "codex_turn_token_usage_sum"


def ask(query):
    out = subprocess.run(["docker", "exec", "agk343-copy", "wget", "-qO-", "--post-data",
                          urllib.parse.urlencode({"query": query, "time": END}),
                          "http://127.0.0.1:9090/api/v1/query"], capture_output=True, text=True, check=True).stdout
    return json.loads(out)["data"]["result"]


def number(query):
    return f"{float(ask(query)[0]['value'][1]):,.0f}"


def rule(path):
    text = open(path).read()
    text = text[text.index("- record: agk:tokens:1m"):text.index("- record: agk:active_seconds:1m")]
    return text.split("expr: |\n")[1]


print("1. Raw samples: steps between two samples of a series, by length of the pause")
for name in (CLAUDE, CODEX):
    query = f"{name}[{DAYS}]"
    print(f"QUERY: {query}  at {END}")
    steps = {"up to 301 s": [0, 0], "302 to 359 s": [0, 0], "360 s and more": [0, 0]}
    full = 0.0   # independent of PromQL: first value, rises, and the whole value after a restart
    for series in ask(query):
        v = [(float(t), float(x)) for t, x in series["values"]]
        full += v[0][1]
        for (t0, a), (t1, b) in zip(v, v[1:]):
            pause = t1 - t0
            key = "up to 301 s" if pause < 302 else "302 to 359 s" if pause < 359.5 else "360 s and more"
            steps[key][0] += 1
            steps[key][1] += b < a
            full += b if key == "360 s and more" or b < a else b - a
    for key, (n, falls) in steps.items():
        print(f"  pause {key}: {n} steps, the value fell in {falls}")
    print(f"  full count from the raw samples: {full:,.0f}")

print("\n2. Rule forms on one counter, all series summed")
for name in (CLAUDE, CODEX):
    last = f"last_over_time({name}[%s] offset 1m)"
    forms = {"old, 7d look-back": f"({name} - {last % '7d'}) or ({name} unless ignoring(__name__) {last % '7d'})",
             "7d look-back, a fall counts in full": f"(({name} - {last % '7d'}) >= 0) or {name}",
             "new, 5m look-back, a fall counts in full": f"(({name} - {last % '5m'}) >= 0) or {name}"}
    for label, form in forms.items():
        print(f"{name}, {label}\n  FORM: {form}")
        print("  sum_over_time(sum(FORM)[%s:1m]) = %s" % (DAYS, number(f"sum_over_time(sum({form})[{DAYS}:1m])")))
        print("  min_over_time(min(FORM)[%s:1m]) = %s" % (DAYS, number(f"min_over_time(min({form})[{DAYS}:1m])")))

print("\n3. The whole rule agk:tokens:1m (RULE = its expr in agk.yml), Claude and Codex")
for label, path in (("old agk.yml", OLD), ("new agk.yml", NEW)):
    r = rule(path)
    print(label)
    for fn in ("sum(sum_over_time((RULE)[%s:1m]))", "min(min_over_time((RULE)[%s:1m]))"):
        print(f"  {fn % DAYS} = {number((fn % DAYS).replace('RULE', r))}")
    top = f"topk(5, sum by (issue) (sum_over_time((RULE)[{DAYS}:1m])))"
    print(f"  {top}")
    for s in ask(top.replace("RULE", r)):
        print(f"    issue={s['metric'].get('issue', '')!r}: {float(s['value'][1]):,.0f}")
```

Full output:

```
1. Raw samples: steps between two samples of a series, by length of the pause
QUERY: claude_code_token_usage_tokens_total[25d]  at 2026-12-08T00:00:00Z
  pause up to 301 s: 1032 steps, the value fell in 0
  pause 302 to 359 s: 0 steps, the value fell in 0
  pause 360 s and more: 284 steps, the value fell in 227
  full count from the raw samples: 120,708,248
QUERY: codex_turn_token_usage_sum[25d]  at 2026-12-08T00:00:00Z
  pause up to 301 s: 0 steps, the value fell in 0
  pause 302 to 359 s: 0 steps, the value fell in 0
  pause 360 s and more: 90 steps, the value fell in 30
  full count from the raw samples: 53,783,772

2. Rule forms on one counter, all series summed
claude_code_token_usage_tokens_total, old, 7d look-back
  FORM: (claude_code_token_usage_tokens_total - last_over_time(claude_code_token_usage_tokens_total[7d] offset 1m)) or (claude_code_token_usage_tokens_total unless ignoring(__name__) last_over_time(claude_code_token_usage_tokens_total[7d] offset 1m))
  sum_over_time(sum(FORM)[25d:1m]) = 41,156,184
  min_over_time(min(FORM)[25d:1m]) = -4,890,419
claude_code_token_usage_tokens_total, 7d look-back, a fall counts in full
  FORM: ((claude_code_token_usage_tokens_total - last_over_time(claude_code_token_usage_tokens_total[7d] offset 1m)) >= 0) or claude_code_token_usage_tokens_total
  sum_over_time(sum(FORM)[25d:1m]) = 117,362,619
  min_over_time(min(FORM)[25d:1m]) = 0
claude_code_token_usage_tokens_total, new, 5m look-back, a fall counts in full
  FORM: ((claude_code_token_usage_tokens_total - last_over_time(claude_code_token_usage_tokens_total[5m] offset 1m)) >= 0) or claude_code_token_usage_tokens_total
  sum_over_time(sum(FORM)[25d:1m]) = 120,708,248
  min_over_time(min(FORM)[25d:1m]) = 0
codex_turn_token_usage_sum, old, 7d look-back
  FORM: (codex_turn_token_usage_sum - last_over_time(codex_turn_token_usage_sum[7d] offset 1m)) or (codex_turn_token_usage_sum unless ignoring(__name__) last_over_time(codex_turn_token_usage_sum[7d] offset 1m))
  sum_over_time(sum(FORM)[25d:1m]) = 8,730,211
  min_over_time(min(FORM)[25d:1m]) = -939,037
codex_turn_token_usage_sum, 7d look-back, a fall counts in full
  FORM: ((codex_turn_token_usage_sum - last_over_time(codex_turn_token_usage_sum[7d] offset 1m)) >= 0) or codex_turn_token_usage_sum
  sum_over_time(sum(FORM)[25d:1m]) = 26,367,180
  min_over_time(min(FORM)[25d:1m]) = 0
codex_turn_token_usage_sum, new, 5m look-back, a fall counts in full
  FORM: ((codex_turn_token_usage_sum - last_over_time(codex_turn_token_usage_sum[5m] offset 1m)) >= 0) or codex_turn_token_usage_sum
  sum_over_time(sum(FORM)[25d:1m]) = 53,783,772
  min_over_time(min(FORM)[25d:1m]) = 0

3. The whole rule agk:tokens:1m (RULE = its expr in agk.yml), Claude and Codex
old agk.yml
  sum(sum_over_time((RULE)[25d:1m])) = 44,181,769
  min(min_over_time((RULE)[25d:1m])) = -4,890,419
  topk(5, sum by (issue) (sum_over_time((RULE)[25d:1m])))
    issue='': 15,613,295
    issue='315': 11,373,819
    issue='326': 10,170,391
    issue='330': 5,205,696
    issue='337': 3,331,500
new agk.yml
  sum(sum_over_time((RULE)[25d:1m])) = 138,941,307
  min(min_over_time((RULE)[25d:1m])) = 0
  topk(5, sum by (issue) (sum_over_time((RULE)[25d:1m])))
    issue='': 25,667,614
    issue='327': 23,510,262
    issue='326': 16,067,271
    issue='332': 14,406,907
    issue='315': 12,022,725
```
