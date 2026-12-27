"""Tests for the active seconds of `facts.py` (issue #333): the Loki events `claude_code.api_request` and
`claude_code.tool_result` become the counter `agk_claude_active_seconds_total` per project, launch and role.

No test needs Docker or a network: the answer of Loki is a fake. All events are synthetic. A time is given in
seconds after T0; the process that counts starts at T0 when a test does not say otherwise."""

import importlib.util
import json
import re
import time
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FACTS_PY = ROOT / "plugin" / "skills" / "monitor" / "facts.py"

spec = importlib.util.spec_from_file_location("agk_monitor_facts_active", FACTS_PY)
facts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(facts)

S = 10**9
T0 = 1_800_000_000 * S
LATER = T0 + 10**6 * S
P = "own/demo"


def request(end, seconds, agent=None, name=None, source=None, project=P):
    """An `api_request` event: `end` is its time in Loki, `seconds` its duration."""
    fields = {"event_name": "api_request", "agk_project": project, "duration_ms": f"{seconds * 1000:g}",
              "query_source": source or ("agent:custom" if agent else "sdk")}
    if agent:
        fields["agent_id"] = agent
    if name:
        fields["agent_name"] = name
    return T0 + int(end * S), fields


def tool(end, seconds, agent=None, project=P):
    """A `tool_result` event: it has an `agent_id` for a subagent and never an `agent_name`."""
    fields = {"event_name": "tool_result", "agk_project": project, "duration_ms": f"{seconds * 1000:g}"}
    if agent:
        fields["agent_id"] = agent
    return T0 + int(end * S), fields


def counter(start=T0, stages=(), read=LATER):
    """An ActiveTime that knows the `stages` of P from a read of GitHub at the time `read`."""
    active = facts.ActiveTime(start)
    active.github = (read, {P: list(stages)})
    return active


def count(*batches, start=T0):
    """The seconds per role of P after the batches, each read long after its events."""
    active = counter(start)
    for batch in batches:
        active.add(batch, LATER)
    return seconds(active)


def seconds(active, project=P):
    out = {}
    for (p, _, _, role, _), value in active.seconds().items():
        if p == project:
            out[role] = out.get(role, 0) + value
    return out


def per_launch(active):
    """The seconds of P as {(stage, issue, launch, role): seconds}."""
    return {(stage, issue, launch, role): value
            for (p, stage, issue, role, launch), value in active.seconds().items() if p == P}


def iso(second):
    """The time of a comment on GitHub, in full seconds."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(T0 // S + int(second)))


def receipt(second, role, n=1, agent=None):
    return {"createdAt": iso(second), "role": role, "n": str(n), "agent": agent or role, "open": True}


def stage(*subs, number=5, planner=()):
    """An open stage issue. `subs`: (issue number, its receipts, the second in which it was closed or None)."""
    return {"number": number, "receipts_stage": list(planner), "subs": [
        {"number": n, "receipts": list(rs), "state": "open" if closed is None else "closed",
         "closed_at": None if closed is None else iso(closed)} for n, rs, closed in subs]}


# --- the union and the roles ------------------------------------------------------------------

def test_two_overlapping_calls_count_once():
    assert count([request(10, 10, "a", "pm"), tool(15, 10, "a")]) == {"pm": 15}


def test_overlap_counts_once_when_the_calls_come_in_two_reads():
    assert count([request(10, 10, "a", "pm")], [tool(15, 10, "a")]) == {"pm": 15}


def test_overlapping_calls_of_the_main_session_count_once():
    assert count([request(10, 10), tool(15, 10)]) == {"orchestrator": 15}


def test_a_gap_is_not_active_time():
    assert count([request(10, 10, "a", "pm"), request(110, 10, "a", "pm")]) == {"pm": 20}


def test_a_call_that_joins_two_periods_counts_only_the_gap():
    assert count([request(10, 10, "a", "pm"), request(40, 10, "a", "pm")], [tool(45, 45, "a")]) == {"pm": 45}


def test_long_tool_call_counts_in_full():
    assert count([request(5, 5, "a", "software-engineer"), tool(185, 180, "a")]) == {"engineer": 185}


@pytest.mark.parametrize("name, role", [
    ("pm", "pm"), ("software-engineer", "engineer"), ("frontend-engineer", "engineer"),
    ("qa-engineer", "qa-claude"), ("planner", "planner"), ("general-purpose", "other"), ("not-a-pm", "other")])
@pytest.mark.parametrize("prefix", ["", "agk:"])
def test_role_of_a_subagent(prefix, name, role):
    # the tool_result has no agent_name: its role comes from the api_request with the same agent_id
    assert count([request(10, 10, "a", prefix + name), tool(20, 10, "a")]) == {role: 20}


def test_event_without_agent_id_is_the_orchestrator():
    assert count([request(10, 10), tool(20, 10)]) == {"orchestrator": 20}


def test_role_is_known_from_an_earlier_read():
    assert count([request(10, 10, "a", "pm")], [tool(20, 10, "a")]) == {"pm": 20}


def test_request_of_a_web_tool_gets_the_role_of_its_agent():
    web = request(20, 10, "a", source="web_fetch_apply")
    assert count([request(10, 10, "a", "pm"), web]) == {"pm": 20}


def test_subagent_with_an_unknown_name_waits_and_then_counts_as_other():
    active = counter()
    call = tool(20, 10, "a")
    active.add([call], T0 + 25 * S)
    assert seconds(active) == {}
    # the name comes with the next read, which gives the waiting event again: it still counts once
    active.add([call, request(10, 10, "a", "pm")], T0 + 35 * S)
    assert seconds(active) == {"pm": 20}
    late = tool(520, 10, "b")
    active.add([late], T0 + 525 * S)
    assert seconds(active) == {"pm": 20}
    active.add([late], T0 + 520 * S + facts.WAIT)
    assert seconds(active) == {"pm": 20, "other": 10}


@pytest.mark.parametrize("source", ["prompt_suggestion", "generate_session_title"])
def test_requests_that_are_no_work_do_not_count(source):
    assert count([request(10, 10, source=source), request(30, 5)]) == {"orchestrator": 5}


@pytest.mark.parametrize("duration", [None, "", "x", "-5", "nan", "inf", "0"])
def test_a_bad_duration_counts_nothing(duration):
    t, fields = request(10, 10)
    fields["duration_ms"] = duration
    assert count([(t, fields), request(30, 5)]) == {"orchestrator": 5}


# --- the agents of a project together ---------------------------------------------------------

def test_subagent_wins_over_the_orchestrator_when_both_are_known():
    # the orchestrator works from 0 to 30, the subagent from 10 to 20; the order of the events does not matter
    events = [request(30, 30), request(20, 10, "a", "pm")]
    assert count(events) == {"pm": 10, "orchestrator": 20}
    assert count(events[::-1]) == {"pm": 10, "orchestrator": 20}


def test_subagent_with_no_known_name_yet_wins_over_the_orchestrator():
    # both calls are known in the first read, only the name of the subagent comes later
    calls = [request(30, 30), tool(20, 10, "a")]
    named = request(38, 3, "a", "software-engineer")
    active = counter()
    active.add(calls, T0 + 35 * S)
    assert seconds(active) == {"orchestrator": 20}
    active.add(calls + [named], T0 + 40 * S)
    assert seconds(active) == {"orchestrator": 20, "engineer": 13}


def test_subagent_whose_name_never_comes_keeps_its_stretch_as_other():
    calls = [request(30, 30), tool(20, 10, "a")]
    active = counter()
    active.add(calls, T0 + 35 * S)
    active.add([], T0 + 20 * S + facts.WAIT - 1)
    assert seconds(active) == {"orchestrator": 20}
    active.add([], T0 + 20 * S + facts.WAIT)  # also when the read does not give the event again
    assert seconds(active) == {"orchestrator": 20, "other": 10}
    # a name after that changes nothing that is counted: a counter never falls
    active.add(calls + [request(200, 5, "a", "pm")], T0 + 205 * S)
    assert seconds(active) == {"orchestrator": 20, "other": 10, "pm": 5}


def test_a_waiting_stretch_is_kept_against_a_later_call_of_the_orchestrator():
    active = counter()
    active.add([tool(20, 10, "a")], T0 + 25 * S)
    active.add([request(30, 30)], T0 + 35 * S)
    active.add([request(38, 3, "a", "pm")], T0 + 40 * S)
    assert seconds(active) == {"orchestrator": 20, "pm": 13}


def test_the_time_of_the_name_does_not_change_the_seconds():
    calls = [request(30, 30), tool(20, 10, "a"), tool(45, 20, "b"), request(60, 25)]
    names = [request(62, 1, "a", "pm"), request(64, 1, "b", "planner")]
    active = counter()
    for i in range(3):
        active.add(calls + names[:i], T0 + (65 + 10 * i) * S)
    assert seconds(active) == count(calls + names) == {"orchestrator": 30, "pm": 11, "planner": 21}


def test_a_stretch_stays_with_the_role_that_was_counted_first():
    # the orchestrator is counted for 10 to 30; the 100 s call of the subagent is known only later
    assert count([request(30, 20)], [request(100, 100, "a", "pm")]) == {"orchestrator": 20, "pm": 80}


def test_roles_of_a_project_never_get_more_than_the_union():
    events = [request(100, 60), tool(150, 80), request(90, 50, "a", "pm"), tool(130, 70, "a"),
              request(170, 90, "b", "software-engineer"), tool(300, 20)]
    union = (170 - 40) + 20
    for batches in ([events], [[e] for e in events], [[e] for e in events[::-1]]):
        assert sum(count(*batches).values()) == union


def test_projects_are_counted_apart():
    active = counter()
    active.add([request(10, 10, "a", "pm"), request(10, 10, "a", "planner", project="own/two")], LATER)
    assert seconds(active) == {"pm": 10}
    assert seconds(active, "own/two") == {"planner": 10}


# --- the launch of the seconds ----------------------------------------------------------------

def test_a_launch_soon_after_another_one_keeps_its_own_seconds():
    # the engineer starts 11 s after the end of the PM, and both are counted in the same read
    stages = [stage((10, [receipt(0, "pm"), receipt(61, "engineer")], None))]
    active = counter(stages=stages)
    active.add([request(50, 50, "a", "pm"), request(70, 9, "b", "software-engineer")], LATER)
    assert per_launch(active) == {("5", "10", "pm-1", "pm"): 50, ("5", "10", "engineer-1", "engineer"): 9}


def test_a_first_call_that_begins_before_its_receipt_counts_for_its_launch():
    # the clock of GitHub, which gives the time of the receipt, is one second ahead of this machine
    active = counter(stages=[stage((10, [receipt(0, "pm"), receipt(61, "engineer")], None))])
    active.add([request(65, 5, "b", "software-engineer")], LATER)
    assert per_launch(active) == {("5", "10", "engineer-1", "engineer"): 5}


def test_the_read_in_which_a_call_comes_does_not_change_its_launch():
    stages = [stage((10, [receipt(0, "pm")], 55), (11, [receipt(61, "pm")], None))]
    calls = [request(50, 50, "a", "pm"), request(70, 9, "b", "pm"), tool(75, 5, "b")]
    want = {("5", "10", "pm-1", "pm"): 50, ("5", "11", "pm-1", "pm"): 14}
    for batches in ([calls], [[c] for c in calls]):
        active = counter(stages=stages)
        for batch in batches:
            active.add(batch, LATER)
        assert per_launch(active) == want


def test_an_agent_that_is_continued_counts_for_the_new_launch():
    # SendMessage continues the same agent_id under a new receipt
    active = counter(stages=[stage((10, [receipt(0, "engineer"), receipt(100, "engineer", 2)], None))])
    active.add([request(20, 20, "a", "software-engineer"), request(130, 30, "a", "software-engineer")], LATER)
    assert per_launch(active) == {("5", "10", "engineer-1", "engineer"): 20, ("5", "10", "engineer-2", "engineer"): 30}


def test_the_orchestrator_counts_for_the_launch_in_which_its_call_ends():
    stages = [stage((10, [receipt(20, "pm"), receipt(100, "engineer")], 200), planner=[receipt(300, "planner")])]
    active = counter(stages=stages)
    active.add([request(10, 5), tool(90, 80), request(150, 5), request(250, 5), request(310, 5)], LATER)
    assert per_launch(active) == {
        ("5", "", "", "orchestrator"): 5 + 5,  # before the first launch, and after the issue was closed
        ("5", "10", "pm-1", "orchestrator"): 80, ("5", "10", "engineer-1", "orchestrator"): 5,
        ("5", "", "planner-1", "orchestrator"): 5}


def test_without_a_stage_the_seconds_have_no_launch():
    active = counter()
    active.add([request(10, 10, "a", "pm"), request(20, 5)], LATER)
    assert per_launch(active) == {("", "", "", "pm"): 10, ("", "", "", "orchestrator"): 5}


def test_seconds_wait_until_github_was_read_after_the_call():
    # the read of GitHub at 5 s began before the launch of the call: its receipt can be missing
    active = counter(read=T0 + 5 * S)
    active.add([request(20, 10, "a", "pm")], T0 + 21 * S)
    assert active.seconds() == {}
    active.github = (T0 + 35 * S, {P: [stage((10, [receipt(9, "pm")], None))]})
    active.add([], T0 + 41 * S)
    assert per_launch(active) == {("5", "10", "pm-1", "pm"): 10}


def test_seconds_count_with_the_known_launches_when_github_does_not_answer():
    active = counter(stages=[stage((10, [receipt(0, "pm")], None))], read=T0 + 5 * S)
    active.add([request(20, 10, "a", "pm")], T0 + 20 * S + facts.WAIT - 1)
    assert active.seconds() == {}
    active.add([], T0 + 20 * S + facts.WAIT)
    assert per_launch(active) == {("5", "10", "pm-1", "pm"): 10}


# --- the subagents of a launch (issue #334) ---------------------------------------------------

def test_agents_of_a_launch_are_the_subagents_with_its_role():
    active = counter(stages=[stage((10, [receipt(0, "pm"), receipt(61, "engineer")], None))])
    active.add([request(50, 50, "a", "agk:pm"), request(70, 9, "b", "software-engineer"), tool(75, 5, "b"),
                request(90, 5, "c", "general-purpose"), request(100, 5)], LATER)
    # neither the helper agent "c" nor the orchestrator is an agent of the launch
    assert active.agents == {(P, "5", "10", "pm", "pm-1", "a"), (P, "5", "10", "engineer", "engineer-1", "b")}


@pytest.mark.parametrize("agent, roles", [("qa-engineer", {"qa-claude"}), ("qa-codex", set())])
def test_agent_of_a_qa_launch(agent, roles):
    active = counter(stages=[stage((10, [receipt(0, "qa", agent=agent)], None))])
    active.add([request(50, 50, "a", "qa-engineer")], LATER)
    assert {a[3] for a in active.agents} == roles


def test_a_continued_agent_belongs_to_both_launches():
    active = counter(stages=[stage((10, [receipt(0, "engineer"), receipt(100, "engineer", 2)], None))])
    active.add([request(20, 20, "a", "software-engineer"), request(130, 30, "a", "software-engineer")], LATER)
    assert {(a[4], a[5]) for a in active.agents} == {("engineer-1", "a"), ("engineer-2", "a")}


def test_an_agent_without_a_launch_is_not_listed():
    active = counter()
    active.add([request(10, 10, "a", "pm")], LATER)
    assert active.agents == set()


# --- no event twice, also after a restart -----------------------------------------------------

def test_an_event_that_is_read_again_counts_once():
    events = [request(10, 10, "a", "pm"), tool(20, 10, "a"), request(25, 5)]
    assert count(events, events, events[1:]) == {"pm": 20, "orchestrator": 5}


def test_restart_counts_no_event_twice():
    before = [request(10, 10, "a", "pm"), tool(50, 40, "a")]
    after = [tool(130, 20, "a")]
    first = count(before)
    second = count(before + after, start=T0 + 60 * S)
    assert (first, second) == ({"pm": 50}, {"pm": 20})


def test_restart_long_call_over_the_restart_counts_only_what_is_new():
    # the first process counted 0 to 50; a call of the orchestrator from 30 to 130 ends after the restart
    before = [request(50, 50, "a", "pm")]
    assert count(before + [tool(130, 100)], start=T0 + 60 * S) == {"orchestrator": 80}


def test_restart_event_from_before_the_start_never_counts_also_when_it_comes_late():
    # the process before may have counted it
    late = [request(50, 50, "a", "pm")]
    assert count([request(130, 20, "a", "pm")], late, start=T0 + 60 * S) == {"pm": 20}


def test_a_call_that_began_before_the_time_read_at_the_start_is_cut():
    long_call = tool(70, facts.SEED / S + 1000)
    assert count([long_call], start=T0 + 60 * S) == {"orchestrator": facts.SEED / S + 10}


# --- reading Loki -----------------------------------------------------------------------------

class FakeLoki:
    """Answers `facts.loki_get` like `query_range` of Loki: forward, start inclusive, end exclusive, at most
    `limit` entries. `down` makes every call fail."""

    def __init__(self, monkeypatch):
        self.events, self.urls, self.down = [], [], False
        monkeypatch.setattr(facts, "loki_get", self.get)

    def get(self, url):
        self.urls.append(url)
        if self.down:
            raise facts.ReadError("connection refused")
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
        assert q["direction"] == "forward"
        found = sorted((e for e in self.events if int(q["start"]) <= e[0] < int(q["end"])), key=lambda e: e[0])
        streams = {}
        for t, fields in found[:int(q["limit"])]:
            streams.setdefault(json.dumps(fields, sort_keys=True), []).append([str(t), "claude_code.x"])
        return {"status": "success", "data": {"resultType": "streams", "result": [
            {"stream": json.loads(k), "values": v} for k, v in streams.items()]}}


@pytest.fixture
def loki(monkeypatch):
    return FakeLoki(monkeypatch)


def test_read_events_reads_every_page(loki, monkeypatch):
    monkeypatch.setattr(facts, "PAGE", 4)
    loki.events = [request(i // 2, 1, "a", "pm") for i in range(1, 30)]  # two events with the same time
    got = facts.read_events("http://loki", T0, T0 + 100 * S)
    assert {t for t, _ in got} == {t for t, _ in loki.events}
    assert len(loki.urls) > 5


def test_read_events_goes_on_when_a_page_holds_one_time_only(loki, monkeypatch):
    monkeypatch.setattr(facts, "PAGE", 2)
    loki.events = [request(5, 1, "a", "pm")] * 3 + [request(6, 1, "a", "pm")]
    assert {t for t, _ in facts.read_events("http://loki", T0, T0 + 100 * S)} == {T0 + 5 * S, T0 + 6 * S}


def test_query_asks_only_for_the_fields_it_needs(loki):
    # no account data, session id, command text or file path leaves Loki
    facts.read_events("http://loki", T0, T0 + S)
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(loki.urls[0]).query)["query"][0]
    assert loki.urls[0].startswith("http://loki/loki/api/v1/query_range?")
    kept = re.search(r"\| keep ([\w, ]+)$", query).group(1)
    assert {f.strip() for f in kept.split(",")} == {"agk_project", "event_name", "duration_ms", "agent_id",
                                                    "agent_name", "query_source"}


@pytest.mark.parametrize("answer", [
    [], {}, {"data": None}, {"data": {"result": None}}, {"data": {"result": [1]}},
    {"data": {"result": [{"stream": {}}]}}, {"data": {"result": [{"stream": {}, "values": [["x", "y"]]}]}}])
def test_an_answer_in_another_form_is_a_read_error(monkeypatch, answer):
    monkeypatch.setattr(facts, "loki_get", lambda url: answer)
    with pytest.raises(facts.ReadError):
        facts.read_events("http://loki", T0, T0 + S)


def test_loki_is_only_read():
    text = FACTS_PY.read_text(encoding="utf-8")
    assert re.findall(r"/loki/api/v1/\w+", text) == ["/loki/api/v1/query_range"]
    assert "data=" not in text and "method=" not in text  # urllib then sends GET


# --- in the server ----------------------------------------------------------------------------

def body_seconds(server):
    return {m[1]: float(m[2]) for m in re.finditer(
        r'^agk_claude_active_seconds_total\{agk_project="own/demo",[^}]*role="([^"]*)",[^}]*\} (\S+)$',
        server.body(), flags=re.M)}


def test_metrics_have_the_counter_with_the_launch_and_the_run(loki, monkeypatch):
    monkeypatch.setattr(facts, "read_facts", lambda d: {
        "issues": [], "markers": [], "limits": {}, "stages": {P: [stage((10, [receipt(0, "pm")], None))]}})
    monkeypatch.setattr(facts.time, "time_ns", lambda: T0 + 25 * S)
    f = facts.Facts("dir", loki_url="http://loki", start=T0)
    assert f.refresh() is True
    loki.events = [request(10, 10, "a", "pm"), tool(20.5, 10.5, "a")]
    assert f.refresh_active(now=T0 + 30 * S) is True
    assert "# TYPE agk_claude_active_seconds_total counter\n" in f.body()
    assert (f'agk_claude_active_seconds_total{{agk_project="own/demo",stage="5",issue="10",role="pm",launch="pm-1",'
            f'run="{T0 // S}"}} 20.5\n') in f.body()
    assert "# TYPE agk_launch_agent gauge\n" in f.body()
    assert ('agk_launch_agent{agk_project="own/demo",stage="5",issue="10",role="pm",launch="pm-1",agent_id="a"} 1\n'
            in f.body())


def test_events_after_a_time_without_loki_are_read(loki):
    f = facts.Facts(loki_url="http://loki", start=T0)
    f.active.github = (LATER, {})
    loki.events = [request(10, 10, "a", "pm")]
    f.refresh_active(now=T0 + 30 * S)
    loki.down = True
    assert f.refresh_active(now=T0 + 40 * S) is False
    assert body_seconds(f) == {"pm": 10}
    loki.down = False
    loki.events.append(tool(2000, 100, "a"))
    f.refresh_active(now=T0 + 9000 * S)
    assert body_seconds(f) == {"pm": 110}


def test_loki_not_reachable_keeps_the_other_metrics_and_logs(tmp_path, monkeypatch, capsys):
    reads = iter([5.0, 6.0])
    monkeypatch.setattr(facts, "read_facts",
                        lambda d: {"issues": [], "markers": [], "stages": {},
                                   "limits": {("claude", "5h"): next(reads)}})
    # port 9 of this machine: nothing listens there
    f = facts.Facts(tmp_path, loki_url="http://127.0.0.1:9", start=T0)
    for percent in ("5.0", "6.0"):
        assert f.refresh() is True
        assert f.refresh_active() is False
        assert f'agk_usage_limit_percent{{provider="claude",window="5h"}} {percent}\n' in f.body()
    err = capsys.readouterr().err
    assert err.count("active time: read of Loki failed") == 1  # one line per outage, not one per read


def test_a_failing_github_read_does_not_stop_the_active_seconds(loki, tmp_path):
    (tmp_path / "monitor-projects.json").write_text("{not json")
    f = facts.Facts(tmp_path, loki_url="http://loki", start=T0)
    loki.events = [request(10, 10, "a", "pm")]
    assert f.refresh() is False
    assert f.refresh_active(now=T0 + 10 * S + facts.WAIT) is True
    assert body_seconds(f) == {"pm": 10}


def test_loki_address_comes_from_the_port_of_the_stack(monkeypatch):
    monkeypatch.delenv("AGK_LOKI_PORT", raising=False)
    assert facts.default_loki_url() == "http://127.0.0.1:3100"
    monkeypatch.setenv("AGK_LOKI_PORT", "13100")
    assert facts.default_loki_url() == "http://127.0.0.1:13100"
