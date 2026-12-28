"""Tests for the boards of the monitor skill: the live board (issue #313, `grafana/boards/live.json`) and the
history board (issue #314, `grafana/boards/history.json`).

No test needs Grafana or Docker. The checks read the board JSON only."""

import importlib.util
import json
import math
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugin" / "skills" / "monitor"
LIVE = SKILL / "grafana" / "boards" / "live.json"
HISTORY = SKILL / "grafana" / "boards" / "history.json"
RULES = SKILL / "otel" / "rules" / "agk.yml"
PROMTOOL = SKILL / "otel" / "rules" / "agk_test.yaml"

ROLE_COLOURS = {"orchestrator": "#332288", "pm": "#DDCC77", "engineer": "#117733", "qa-codex": "#88CCEE",
                "qa-claude": "#882255", "planner": "#999933", "other": "#DDDDDD"}
KIND_COLOURS = {"cache_read": "#44AA99", "cache_creation": "#999933", "output": "#AA4499", "input": "#DDDDDD"}
ROSE = "#CC6677"
TEAL = "#44AA99"
ALLOWED_TYPES = {"stat", "text", "barchart", "state-timeline", "bargauge", "table", "timeseries", "row"}

TOP_PANELS = [
    ("Now", "stat"),
    ("Tokens per issue, by role", "barchart"),
    ("Active time per issue, by role", "barchart"),
    ("Timeline", "state-timeline"),
    ("Plan usage limit", "bargauge"),
    ("Launches of this stage", "table"),
    ("Telemetry", "row"),
]
TELEMETRY = [
    "Token rate by kind",
    "Active time per hour, Claude and Codex",
    "API requests per minute, Claude and Codex",
    "API latency p50 and p95",
    "API errors",
    "Tool calls by tool and p95 tool duration",
    "Lines of code added and removed",
    "Commits and pull requests",
]
TABLE_COLUMNS = ["issue", "role", "tokens", "tokens above typical", "active time", "active time above typical",
                 "return", "model", "start"]


def board():
    return json.loads(LIVE.read_text(encoding="utf-8"))


def history():
    return json.loads(HISTORY.read_text(encoding="utf-8"))


BOARDS = pytest.mark.parametrize("load", [board, history], ids=["live", "history"])


def panels(board):
    """All panels of a board in order, with the panels inside rows after their row."""
    out = []
    for p in board["panels"]:
        out.append(p)
        out.extend(p.get("panels", []))
    return out


def top(board):
    return {p["title"]: p for p in board["panels"]}


def queries(board, source=None):
    for p in panels(board):
        for t in p.get("targets", []):
            if source is None or t["datasource"]["type"] == source:
                yield p["title"], t


def colour_overrides(panel):
    """name -> fixed colour of the byName overrides of a panel."""
    out = {}
    for o in panel["fieldConfig"]["overrides"]:
        if o["matcher"]["id"] != "byName":
            continue
        for prop in o["properties"]:
            if prop["id"] == "color" and prop["value"].get("mode") == "fixed":
                out[o["matcher"]["options"]] = prop["value"]["fixedColor"]
    return out


def mapping_colours(panel):
    """text/value -> colour of the value mappings of a panel (defaults and overrides)."""
    out = {}
    sets = [panel["fieldConfig"]["defaults"].get("mappings", [])]
    sets += [p["value"] for o in panel["fieldConfig"]["overrides"] for p in o["properties"] if p["id"] == "mappings"]
    for maps in sets:
        for m in maps:
            if m["type"] == "value":
                for key, res in m["options"].items():
                    if "color" in res:
                        out[res.get("text", key)] = res["color"]
            elif m["type"] == "regex" and "color" in m["options"]["result"]:
                out[m["options"]["pattern"]] = m["options"]["result"]["color"]
    return out


def test_live_board_header():
    b = board()
    assert "id" not in b
    assert b["refresh"] == "30s"
    names = [v["name"] for v in b["templating"]["list"]]
    assert names == ["project", "stage", "now_agents"]
    assert [v["name"] for v in b["templating"]["list"] if v.get("hide")] == ["now_agents"]


def test_live_panel_types():
    b = board()
    assert [(p["title"], p["type"]) for p in b["panels"]] == TOP_PANELS
    all_panels = panels(b)
    assert {p["type"] for p in all_panels} <= ALLOWED_TYPES
    assert [p["title"] for p in all_panels if p["type"] == "table"] == ["Launches of this stage"]
    for p in all_panels:
        if p["title"] in ("Tokens per issue, by role", "Active time per issue, by role"):
            assert p["type"] == "barchart"
            assert p["options"]["stacking"] == "normal"


def test_role_colours():
    b = board()
    t = top(b)
    for title in ("Tokens per issue, by role", "Active time per issue, by role"):
        got = colour_overrides(t[title])
        for role, colour in ROLE_COLOURS.items():
            assert got[role] == colour, (title, role)
    # the timeline: every role as a block colour, and the return mark keeps it
    maps = {}
    for m in t["Timeline"]["fieldConfig"]["defaults"]["mappings"]:
        results = [m["options"]["result"]] if m["type"] == "regex" else list(m["options"].values())
        for res in results:
            role = res["text"].removeprefix("↺ ").split(" · ")[0]
            maps.setdefault(role, set()).add(res["color"])
            if res["text"].startswith("↺"):
                maps.setdefault("↺", set()).add(res["color"])
    for role, colour in ROLE_COLOURS.items():
        assert maps[role] == {colour}
    assert maps["↺"] == set(ROLE_COLOURS.values())
    # the table and the Now tile colour the role text
    for title in ("Launches of this stage", "Now"):
        got = mapping_colours(t[title])
        for role, colour in ROLE_COLOURS.items():
            assert got[role] == colour, (title, role)
    # the token kinds and the providers in the Telemetry row
    tel = {p["title"]: p for p in t["Telemetry"]["panels"]}
    got = colour_overrides(tel["Token rate by kind"])
    for kind, colour in KIND_COLOURS.items():
        assert got[kind] == colour
    got = colour_overrides(tel["Active time per hour, Claude and Codex"])
    assert got["Claude"] == "#332288" and got["Codex"] == "#88CCEE"
    assert set(colour_overrides(tel["API errors"]).values()) == {ROSE}


def test_launch_table_columns():
    b = board()
    p = top(b)["Launches of this stage"]
    organize = next(t for t in p["transformations"] if t["id"] == "organize")["options"]
    index = organize["indexByName"]
    rename = organize["renameByName"]
    order = sorted(index, key=index.get)
    assert [rename.get(n, n) for n in order] == TABLE_COLUMNS
    sort = next(t for t in p["transformations"] if t["id"] == "sortBy")["options"]["sort"]
    assert sort == [{"field": "Value #F", "desc": True}]
    # one row per launch of an issue: the queries join on a key of issue, role and launch (the launch name alone,
    # for example engineer-1, repeats on every issue), and only query A carries the label columns
    join = next(t for t in p["transformations"] if t["id"] == "joinByField")["options"]
    assert join == {"byField": "key", "mode": "outer"}
    for t in p["targets"]:
        assert '"key", "/", "issue", "role", "launch"' in t["expr"], t["refId"]
        if t["refId"] != "A":
            assert re.match(r"(sum|min|topk) by \(key\) \(", t["expr"]), t["refId"]
    keep = next(t for t in p["transformations"] if t["id"] == "filterFieldsByName")["options"]["include"]["names"]
    assert keep == order
    # no wrap; a fixed width of at most 60 px only on the two marker columns (Grafana cannot make a column
    # narrower than its share without one); no other column has a fixed width, no column has a minimum width
    assert p["fieldConfig"]["defaults"]["custom"]["wrapText"] is False
    for prop_id in ("width", "minWidth"):
        assert prop_id not in p["fieldConfig"]["defaults"]["custom"]
    widths = {}
    for o in p["fieldConfig"]["overrides"]:
        for prop in o["properties"]:
            assert prop["id"] != "custom.minWidth", o["matcher"]
            if prop["id"] == "custom.width":
                widths[o["matcher"]["options"]] = prop["value"]
    assert set(widths) == {"tokens above typical", "active time above typical"}
    # Grafana 13 draws a column at least 50 px wide but sizes the other columns with the set width,
    # so a smaller width pushes the last column out of the panel
    assert all(isinstance(w, int) and 50 <= w <= 60 for w in widths.values()), widths
    # the long header of a narrow marker column wraps instead of being cut
    for name in widths:
        ov = next(o for o in p["fieldConfig"]["overrides"] if o["matcher"]["options"] == name)
        assert {"id": "custom.wrapHeaderText", "value": True} in ov["properties"], name
    # the marker columns: "▲" in rose, from a p75 grouped and joined by role
    by_ref = {t["refId"]: t["expr"] for t in p["targets"]}
    for ref in ("B", "D"):
        assert re.search(r"quantile by \(role\) \(0\.75,", by_ref[ref]), ref
        assert "on (role)" in by_ref[ref], ref
    for name in ("Value #B", "Value #D", "tokens above typical", "active time above typical"):
        ov = next(o for o in p["fieldConfig"]["overrides"] if o["matcher"]["options"] == name)
        maps = next(pr["value"] for pr in ov["properties"] if pr["id"] == "mappings")
        assert maps[0]["options"]["1"] == {"text": "▲", "color": ROSE, "index": 0}
        # a table cell shows a mapping colour only as coloured text
        assert {"id": "custom.cellOptions", "value": {"type": "color-text"}} in ov["properties"]
        # the marker column is always there: the query gives 0 for a launch that is not above the p75
        assert maps[1]["options"]["0"]["text"].strip() == ""
    for ref in ("B", "D"):
        assert re.search(r"\* 0 \+ 1\) or \(\(sum by \(issue, role, launch\) .* != 0\) \* 0\)", by_ref[ref]), ref
        # the p75 is over the launches of the other stages, one value per launch of an issue
        assert "sum by (stage, issue, role, launch)" in by_ref[ref], ref
    # the running launch: a teal dot before the role, by value mapping
    assert mapping_colours(p)["^● .*"] == TEAL
    assert "● $1" in by_ref["A"]
    assert "agk_marker" in by_ref["A"]


@BOARDS
def test_panel_data_source_fits_its_queries(load):
    """Grafana sends every query of a panel to the data source of the panel, unless that is "-- Mixed --".
    A Loki query in a Prometheus panel is a query error (the warning icon of the Now panel)."""
    for p in panels(load()):
        kinds = {t["datasource"]["type"] for t in p.get("targets", [])}
        if not kinds:
            continue
        if len(kinds) > 1:
            assert p["datasource"] == {"type": "datasource", "uid": "-- Mixed --"}, p["title"]
        else:
            assert p["datasource"]["type"] in kinds, p["title"]
            assert p["datasource"]["uid"] in ("agk-prometheus", "agk-loki"), p["title"]
    if load is board:
        assert top(board())["Now"]["datasource"]["uid"] == "-- Mixed --"


def test_not_started_issues_keep_their_slot():
    """An issue with no data has the series "pending" with value 0. The bar chart must draw that series (with no
    colour): a field that is hidden from the chart leaves "No numeric fields found" when no issue has data."""
    t = top(board())
    for title in ("Tokens per issue, by role", "Active time per issue, by role"):
        p = t[title]
        expr = p["targets"][0]["expr"]
        assert re.search(r'label_replace\(.*agk_issue_info.* \* 0, "role", "pending", "", ""\) unless on \(issue\)', expr)
        ov = next(o for o in p["fieldConfig"]["overrides"] if o["matcher"]["options"] == "pending")
        props = {x["id"]: x["value"] for x in ov["properties"]}
        assert props["custom.hideFrom"] == {"legend": True, "tooltip": True, "viz": False}
        assert props["color"] == {"mode": "fixed", "fixedColor": "transparent"}
        matrix = next(x for x in p["transformations"] if x["id"] == "groupingToMatrix")["options"]
        assert (matrix["rowField"], matrix["columnField"], matrix["valueField"]) == ("slot", "role", "Value")
    # the timeline has a row for each issue of the stage, also with no launch: value 0, no colour
    tl = t["Timeline"]
    assert re.search(r"or \(label_join\(.*agk_issue_info.*\) \* 0\)\)$", tl["targets"][1]["expr"])
    zero = [m["options"]["0"] for m in tl["fieldConfig"]["defaults"]["mappings"] if "0" in m["options"]]
    assert zero == [{"text": " ", "color": "transparent", "index": 0}]
    # the colour mode "thresholds" makes the state timeline show the threshold range, not the mapped role
    assert tl["fieldConfig"]["defaults"]["color"]["mode"] == "fixed"


def _timeline_text(maps, value):
    """The text and colour Grafana gives a state: the first mapping in index order that matches the text value
    (a regex mapping matches only text, see the convertFieldType step)."""
    s = str(value)
    for m in sorted(maps, key=lambda m: min(r["index"] for r in (
            [m["options"]["result"]] if m["type"] == "regex" else m["options"].values()))):
        if m["type"] == "value" and s in m["options"]:
            return m["options"][s]["text"], m["options"][s]["color"]
        if m["type"] == "regex":
            rx = re.compile(m["options"]["pattern"])
            if rx.fullmatch(s):
                res = m["options"]["result"]
                return rx.sub(re.sub(r"\$(\d)", r"\\\1", res["text"]), s), res["color"]
    return None


def test_hover_shows_total_and_launch_details():
    t = top(board())
    # panels 2 and 3: a series "total" per issue, in the hover only: its own scale (a max of its own), so it is
    # not stacked on the segments, and no fill
    for title, scale in (("Tokens per issue, by role", " / 1e6"), ("Active time per issue, by role", "")):
        p = t[title]
        expr = p["targets"][0]["expr"]
        assert re.search(r'or label_replace\(sum by \(issue\) \(sum_over_time\(agk:[a-z_]+:1m\{[^}]*\}\[\$__range\]\)\)'
                         + re.escape(scale) + r' \* on \(issue\) group_left \(slot\) .*, "role", "total", "", ""\)$',
                         expr), title
        ov = next(o for o in p["fieldConfig"]["overrides"] if o["matcher"]["options"] == "total")
        props = {x["id"]: x["value"] for x in ov["properties"]}
        assert props["custom.hideFrom"] == {"legend": True, "tooltip": False, "viz": False}
        assert props["custom.fillOpacity"] == 0
        assert props["max"] >= 1e12
        assert props["custom.axisPlacement"] == "hidden"
        assert "unit" not in props  # the same unit as the segments
        order = next(x for x in p["transformations"] if x["id"] == "organize")["options"]["indexByName"]
        assert max(order, key=order.get) == "total"  # the last line of the hover
    assert t["Tokens per issue, by role"]["fieldConfig"]["defaults"]["unit"] == "suffix: M"
    assert t["Active time per issue, by role"]["fieldConfig"]["defaults"]["unit"] == "s"
    # panel 4: the state is a number R N AAAA TTTTT (role, return, active minutes, tokens / 1e4), made text, and a
    # regex mapping per role gives the hover text
    tl = t["Timeline"]
    conv = next(x for x in tl["transformations"] if x["id"] == "convertFieldType")["options"]["conversions"]
    assert conv == [{"targetField": "Value", "destinationType": "string"}]
    expr = tl["targets"][1]["expr"]
    assert "* 1e10" in expr and "* 1e9" in expr and "* 1e5" in expr and "/ 1e4" in expr
    assert "agk:active_seconds:1m" in expr and "agk:tokens:1m" in expr
    maps = tl["fieldConfig"]["defaults"]["mappings"]
    for n, (role, colour) in enumerate(ROLE_COLOURS.items(), start=1):
        assert _timeline_text(maps, n * 10**10 + 9 * 10**5 + 99) == (
            f"{role} · return 0 · 9 min active · 0.99 M tokens", colour)
        assert _timeline_text(maps, n * 10**10 + 2 * 10**9 + 1234 * 10**5 + 12345) == (
            f"↺ {role} · return 2 · 1234 min active · 123.45 M tokens", colour)
        assert _timeline_text(maps, n * 10**10) == (f"{role} · return 0 · 0 min active · 0.00 M tokens", colour)
    assert _timeline_text(maps, 0) == (" ", "transparent")
    assert _timeline_text(maps, 1) == ("orchestrator", ROLE_COLOURS["orchestrator"])


def test_now_panel_fields():
    p = top(board())["Now"]
    assert p["options"]["orientation"] == "auto"
    assert p["options"]["colorMode"] == "value"  # with "none" the role tile has no role colour
    shown = p["options"]["reduceOptions"]["fields"]
    for name in ("role", "issue", "return", "active time", "tokens", "since last step", "last tool", "target",
                 "facts age"):
        assert re.fullmatch(shown.strip("/"), name), name
    for name in ("tool_name", "agk_last_tool", "agk_target", "file_path", "full_command", "attempt", "launch"):
        assert not re.fullmatch(shown.strip("/"), name), name
    # the tiles "last tool" and "target" are the two labels of the Loki query
    names = {o["matcher"]["options"]: x["value"] for o in p["fieldConfig"]["overrides"] for x in o["properties"]
             if x["id"] == "displayName"}
    assert names == {"agk_last_tool": "last tool", "agk_target": "target"}
    # one automatic size for all tiles would make every tile unreadable next to a target of 100 characters
    assert p["options"]["text"]["valueSize"] >= 12
    legends = {t.get("legendFormat") for t in p["targets"]}
    assert {"active time", "tokens", "since last step", "facts age"} <= legends
    age = next(t for t in p["targets"] if t.get("legendFormat") == "facts age")
    assert age["expr"] == "(time() - agk_facts_last_success_seconds) > 120"


def test_now_shows_the_launch_of_its_table_row():
    """Issue #335: "Now" and the row of the launch in "Launches of this stage" show the same numbers."""
    p = top(board())["Now"]
    by_ref = {t["refId"]: t["expr"] for t in p["targets"]}
    # the return from the launch name of the marker, not from the launches in the data; none without a number
    assert by_ref["B"] == ('sum by (attempt) (label_replace(agk_marker{agk_project="$project",launch=~".+-[0-9]+"},'
                           ' "attempt", "$1", "launch", ".*-(\\\\d+)$"))')
    steps = {x["id"]: x["options"] for x in p["transformations"]}
    assert steps["convertFieldType"]["conversions"] == [{"targetField": "attempt", "destinationType": "number"}]
    assert steps["calculateField"]["alias"] == "return"
    assert steps["calculateField"]["binary"] == {"left": "attempt", "operator": "-", "right": "1"}
    # tokens and active time of the role and launch of the marker, not of all roles
    for ref, name in (("C", "agk:active_seconds:1m"), ("D", "agk:tokens:1m")):
        assert by_ref[ref] == (
            f'sum(sum_over_time({name}{{agk_project="$project"}}[$__range]) * on (agk_project, stage, issue, role, launch)'
            ' group_left () agk_marker{agk_project="$project"}) != 0'), ref


LAUNCH_ROLES = {'role="pm"': "pm", 'role="engineer"': "engineer", 'role=~"qa-codex|qa-claude"': "qa"}


@pytest.mark.parametrize("load, title", [(board, "Launches of this stage"), (history, "Launches of the issue")],
                         ids=["live", "history"])
def test_launches_tables_have_one_full_row_per_launch(load, title):
    """Issue #335: a row belongs to a launch when the role fits the launch name, and has issue, role and return."""
    p = top(load())[title]
    by_ref = {t["refId"]: t["expr"] for t in p["targets"]}
    selector = re.compile(r'(agk:(?:tokens|active_seconds):1m)\{([^}]*)\}')
    for ref, expr in by_ref.items():
        # the count of the stages with data needs no launch
        expr = re.sub(r"count\(count by \(stage\) \(last_over_time\([^)]*\)\)\)", "", expr)
        found = selector.findall(expr)
        assert found, ref
        roles = []
        for _, labels in found:
            m = re.search(r'(role=~?"[^"]+"),launch=~"(\w+)-\[0-9\]\+"$', labels)
            assert m and LAUNCH_ROLES[m.group(1)] == m.group(2), (ref, labels)
            roles.append(m.group(2))
        assert roles == ["pm", "engineer", "qa"] * (len(roles) // 3), ref
    # issue, role and attempt come from a query over tokens and active time, so each key has them
    for name in ("agk:tokens:1m", "agk:active_seconds:1m"):
        assert name in by_ref["A"]
        assert name in by_ref["F" if load is board else "D"]  # the start
    assert '"attempt", "$1", "launch"' in by_ref["A"]
    assert [ref for ref, expr in by_ref.items() if "attempt" in expr] == ["A"]
    names = next(t for t in p["transformations"] if t["id"] == "organize")["options"]["renameByName"]
    shown = {name: by_ref[value.removeprefix("Value #")] for value, name in names.items()}
    assert "agk:active_seconds:1m" not in shown["tokens"] and "agk:tokens:1m" not in shown["active time"]
    assert "Value #A" not in names


def test_board_queries_have_promtool_cases():
    """agk_test.yaml runs the queries of both tables and of "Now" on synthetic data; they must be those of the boards."""
    text = PROMTOOL.read_text(encoding="utf-8")
    stage = {"$__range": "1h", "$project": "p", "$stage": "s1", "$issue": "10"}
    for load, title, refs in ((board, "Launches of this stage", "ABCDEFG"), (history, "Launches of the issue", "ABCDE"),
                              (board, "Now", "BCD")):
        exprs = {t["refId"]: t["expr"] for t in top(load())[title]["targets"]}
        assert title == "Now" or "".join(sorted(exprs)) == refs
        for ref in refs:
            for project in ("p", "o") if title == "Now" else ("p",):
                expr = exprs[ref]
                for name, value in {**stage, "$project": project}.items():
                    expr = expr.replace(name, value)
                assert f"- expr: '{expr}'\n" in text, (title, ref, project)


def test_queries_of_issue_336_have_promtool_cases():
    """The counters of the Telemetry row, the stage and issue bars, the launch list and the launch window."""
    text = PROMTOOL.read_text(encoding="utf-8")

    def filled(expr, **values):
        # promtool has a small limit of samples in memory, too small for a year of minutes
        expr = expr.replace("[365d:1m]", "[1h:1m]")
        for name, value in {"__rate_interval_ms": "3600000", "__rate_interval": "1h", "__range": "1h", "project": "p",
                            "stage": "s1", "issue": "10", "launch_ago": "2100", "launch": "engineer-1", **values}.items():
            expr = expr.replace("$" + name, value)
        assert "$_" not in expr
        return expr

    def case(name):
        assert f"  - name: {name}\n" in text, name
        return text.split(f"  - name: {name}\n")[1].split("\n  - name: ")[0]

    counters = case("boards_counters_count_the_first_value_and_a_restart")
    panel = {p["title"]: p for p in panels(board())}
    for title in ("Lines of code added and removed", "Commits and pull requests"):
        for t in panel[title]["targets"]:
            assert f"- expr: '{filled(t['expr'])}'\n" in counters, (title, t["refId"])
    bars = case("boards_tokens_per_issue_add_up_to_the_stage")
    stage, issue = (filled(htop()[title]["targets"][0]["expr"])
                    for title in ("Tokens per stage, by role", "Selected stage: tokens per issue, by role"))
    for expr in (stage, issue):
        assert f"- expr: '{expr}'\n" in bars
    # the segments and the totals of the bars, each compared with the total of the stage
    assert len(re.findall(r"- expr: 'sum\(\(" + re.escape(issue) + r"\) .* == sum\(\(" + re.escape(stage) + r"\) ", bars)) == 2
    launch = case("boards_launch_list_and_window")
    rows = filled(htop()["Launches of the issue"]["targets"][0]["expr"])
    assert f"- expr: '{rows}'\n" in launch
    for name, values in (("launch", {}), ("launch", {"issue": "11"}), ("launch", {"issue": ""}), ("launch_ago", {}),
                         ("launch_span", {}), ("launch_span", {"launch_ago": "0"}),
                         ("launch_ago", {"issue": "11", "launch": ""}),
                         ("launch_span", {"issue": "11", "launch": "", "launch_ago": "0"})):
        assert f"- expr: '{filled(history_variable(name), **values)}'\n" in launch, (name, values)


def test_active_time_panels_read_the_recorded_seconds():
    # Issue #333: no board reads the old counter of Claude Code, which names no role
    for path in (LIVE, HISTORY):
        assert "claude_code_active_time" not in path.read_text(encoding="utf-8")
    for load, titles in ((board, ("Now", "Active time per issue, by role", "Timeline", "Launches of this stage",
                                  "Active time per hour, Claude and Codex")),
                         (history, ("Active time per stage, by role", "Launches of the issue"))):
        exprs = {title: "" for title in titles}
        for title, t in queries(load(), "prometheus"):
            if title in exprs:
                exprs[title] += t["expr"]
        for title, expr in exprs.items():
            assert "agk:active_seconds:1m" in expr, title
    now = next(t for title, t in queries(board()) if title == "Now" and t.get("legendFormat") == "active time")
    # the seconds of the role in work only, not those of the orchestrator next to it
    assert "* on (agk_project, stage, issue, role, launch) group_left () agk_marker" in now["expr"]


@BOARDS
def test_builtin_panels_only(load):
    b = load()
    for p in panels(b):
        assert p["type"] in ALLOWED_TYPES, p["title"]
        assert "pluginVersion" not in p
    for p in panels(b):
        if p["type"] != "row":
            assert p["datasource"]["uid"] in ("agk-prometheus", "agk-loki", "-- Mixed --"), p["title"]
    uids = {t["datasource"]["uid"] for _, t in queries(b)}
    assert uids <= {"agk-prometheus", "agk-loki"}
    assert {t["datasource"]["type"] for _, t in queries(b)} <= {"prometheus", "loki"}


@pytest.mark.parametrize("path, uid", [(LIVE, "agk-live"), (HISTORY, "agk-history")], ids=["live", "history"])
def test_board_has_no_instance_ids(path, uid):
    text = path.read_text(encoding="utf-8")
    b = json.loads(text)
    assert "id" not in b
    assert b["uid"] == uid
    # data sources only by uid: no numeric datasource id anywhere
    assert not re.search(r'"datasource":\s*\{[^}]*"id"', text)
    assert not re.search(r'"datasource":\s*(\d+|"[^"]*")', text)


# --- the names of the data-names criterion ------------------------------------------------------------
def _header_series():
    names = set()
    for line in RULES.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            names.update(re.findall(r"\b(?:claude_code|codex)_[a-z0-9_]+\b", line))
    return names


# Claude Code counters of the Telemetry row that the header of agk.yml does not list. Their names follow the
# rule of the header (dots become underscores, a counter gets _total); no live data confirmed them yet.
EXTRA_SERIES = {"claude_code_lines_of_code_count_total", "claude_code_commit_count_total",
                "claude_code_pull_request_count_total"}
RECORDED = {"agk:tokens:1m", "agk:active_seconds:1m"}
FACTS = {"agk_issue_info", "agk_marker", "agk_usage_limit_percent", "agk_facts_last_success_seconds",
         "agk_launch_agent"}
LABELS = {"agent_id", "agk_project", "stage", "issue", "title", "order", "role", "launch", "kind", "model", "provider", "window"}
# labels that a query makes itself (label_replace, label_join) or that the Claude counters carry
DERIVED = {"ord", "short", "slot", "attempt", "type", "key"}
# attributes of the Loki events (structured metadata)
LOKI_FIELDS = {"tool_name", "duration_ms"}
# Attributes the history board (#314) reads as Loki structured metadata, checked on real events (issue #334).
# A tool_result has an agent_id when a subagent made the call; only an api_request has the agent_name:
LOKI_ROLE_FIELDS = {"agent_id", "agent_name"}
# The tool details (OTEL_LOG_TOOL_DETAILS=1): the JSON attributes and the keys the board reads from them (the
# file path is only in tool_input, the command in tool_parameters):
LOKI_TOOL_FIELDS = {"tool_input", "file_path", "tool_parameters", "full_command", "event_name"}
# The token counts and the model of a claude_code.api_request event:
LOKI_API_FIELDS = {"input_tokens", "output_tokens", "cache_read_tokens", "cache_creation_tokens", "model"}
# Labels the history board makes in its LogQL pipelines (label_format), and the parser error labels it drops:
LOKI_DERIVED = {"agk_role", "agk_agent", "agk_target", "agk_last_tool", "agk_context", "agk_tool", "agk_tokens", "agk_doc",
                "__error__", "__error_details__"}
LOKI_ALL = LOKI_FIELDS | LOKI_ROLE_FIELDS | LOKI_TOOL_FIELDS | LOKI_API_FIELDS | LOKI_DERIVED
EVENTS = {"claude_code.tool_result", "claude_code.api_request", "claude_code.api_error", "codex.api_request",
          "codex.websocket_request"}


def _strings(expr):
    return re.findall(r'"((?:[^"\\]|\\.)*)"', expr)


def _strip_strings(expr):
    return re.sub(r'"(?:[^"\\]|\\.)*"', '""', expr)


def _strip_templates(expr):
    """LogQL text without its Go templates (backtick strings) and quoted strings."""
    return _strip_strings(re.sub(r"`[^`]*`", '""', expr))


@BOARDS
def test_queries_use_known_names(load):
    known = _header_series() | EXTRA_SERIES | RECORDED | FACTS
    assert "codex_turn_token_usage_sum" in known  # the header was read
    labels_ok = LABELS | DERIVED | LOKI_ALL
    for title, t in queries(load()):
        expr = t["expr"]
        bare = _strip_strings(expr)
        if t["datasource"]["type"] == "prometheus":
            for name in re.findall(r"\b((?:agk|claude_code|codex)[A-Za-z0-9_:]*)", bare):
                if name not in LABELS:
                    assert name in known, (title, name)
        for m in re.finditer(r"\{([^{}]*)\}", expr):
            # "$name = " in a Go template sets a variable of the template, not a label
            for lab in re.findall(r"(?<!\$)\b(\w+)\s*(?:=~|!~|!=|=)", re.sub(r'"(?:[^"\\]|\\.)*"', '""', m.group(1))):
                assert lab in labels_ok, (title, lab)
        for m in re.finditer(r"\b(?:by|on|group_left|group_right|without)\s*\(([^)]*)\)", bare):
            for lab in [x.strip() for x in m.group(1).split(",") if x.strip()]:
                assert lab in labels_ok, (title, lab)
        for lab in re.findall(r"unwrap\s+(\w+)", bare):
            assert lab in LOKI_ALL, (title, lab)
        if t["datasource"]["type"] == "loki":
            lines = [s for s in _strings(expr) if re.match(r"(claude_code|codex)\.", s)]
            assert lines, title
            assert set(lines) <= EVENTS, (title, lines)
            plain = _strip_templates(expr)
            # label filters, parsers, label_format and drop name only known fields
            for lab in re.findall(r"\|\s*(\w+)\s*(?:=~|!~|!=|==|=|<=|>=|<|>)", plain):
                assert lab in LOKI_ALL, (title, lab)
            for m in re.finditer(r"\|\s*(?:json|label_format|drop|keep)\s+([^|[]*)", plain):
                for lab in re.findall(r"(\w+)\s*(?:=|,|$)", m.group(1)):
                    assert lab in LOKI_ALL, (title, lab)
            # the fields a template reads
            for tpl in re.findall(r"\{\{(.*?)\}\}", expr):
                for lab in re.findall(r"(?<![\w\\])\.(\w+)", _strip_strings(tpl)):
                    assert lab in LOKI_ALL, (title, lab)
    # the variables use known names too
    for v in load()["templating"]["list"]:
        q = v["query"]["query"]
        for name in re.findall(r"\b(agk[A-Za-z0-9_:]*)", _strip_strings(q)):
            assert name in known or name in LABELS


def test_telemetry_row_collapsed():
    row = top(board())["Telemetry"]
    assert row["type"] == "row"
    assert row["collapsed"] is True
    assert [p["title"] for p in row["panels"]] == TELEMETRY
    assert {p["type"] for p in row["panels"]} == {"timeseries"}


def test_counters_count_every_value():
    """Issue #336: increase() leaves out the first value of a series. The form is the one of agk:tokens:1m."""
    tel = {p["title"]: p for p in top(board())["Telemetry"]["panels"]}
    for title, by, names in (("Lines of code added and removed", " by (type)", ["claude_code_lines_of_code_count_total"]),
                             ("Commits and pull requests", "", ["claude_code_commit_count_total",
                                                                "claude_code_pull_request_count_total"])):
        for t, name in zip(tel[title]["targets"], names, strict=True):
            x = f'{name}{{agk_project="$project"}}'
            # the sum inside: without it the subquery holds two series with the same labels (one has no name)
            assert t["expr"] == (f"sum{by} (sum_over_time(sum{by} ((({x} - last_over_time({x}[5m] offset 1m)) >= 0) or {x})"
                                 "[$__rate_interval:1m])) / ($__rate_interval_ms / 3600000)"), title
            # Grafana makes $__rate_interval the larger one of 4 times this interval (one hour) and the step plus
            # this interval, so the window never leaves out time between two points
            assert t["interval"] == "15m", title
        assert "per hour" in tel[title]["description"] and "first value" in tel[title]["description"]


def test_api_requests_per_minute_count_every_request():
    p = next(p for p in panels(board()) if p["title"] == "API requests per minute, Claude and Codex")
    window = "[$__interval])) / ($__interval_ms / 60000)"  # the step of the panel, and the value per minute
    assert {t["legendFormat"]: t["expr"] for t in p["targets"]} == {
        "Claude": 'sum(count_over_time({agk_project="$project"} |= "claude_code.api_request" ' + window,
        # the line of a Codex record is empty: its name is only in event_name
        "Codex": 'sum(count_over_time({agk_project="$project"} | event_name="codex.websocket_request" ' + window}
    assert p["interval"] == "1m"
    assert all("step" not in t and "resolution" not in t and "interval" not in t for t in p["targets"])
    assert "codex.websocket_request" in p["description"] and "per minute" in p["description"]


def test_highlight_needs_three_stages():
    b = board()
    t = top(b)
    guard = re.compile(r"and on \(\) \(count\(count by \(stage\) \(last_over_time\([^)]*\[365d\]\)\)\) >= 3\)")
    for title in ("Tokens per issue, by role", "Active time per issue, by role"):
        typical = [x for x in t[title]["targets"] if x["refId"] == "B"][0]
        assert "quantile(0.5," in typical["expr"]
        assert guard.search(typical["expr"]), title
        assert typical.get("hide") is True
        assert "not drawn" in t[title]["description"]
    table = t["Launches of this stage"]
    for ref in ("B", "D"):
        expr = [x for x in table["targets"] if x["refId"] == ref][0]["expr"]
        assert guard.search(expr), ref
        assert 'stage!="$stage"' in expr


# --- the history board (issue #314) ---------------------------------------------------------------------
HISTORY_PANELS = [
    ("Tokens per stage, by role", "barchart"),
    ("Active time per stage, by role", "barchart"),
    ("Token kinds per stage", "barchart"),
    ("Selected stage: tokens per issue, by role", "barchart"),
    ("Most expensive issues of all stages", "barchart"),
    ("Steps of the launch", "timeseries"),
    ("Launches of the issue", "table"),
    ("Steps of the launch (table)", "table"),
    ("Kit document reads per role", "barchart"),
]
PALETTE = set(ROLE_COLOURS.values()) | set(KIND_COLOURS.values()) | {ROSE, TEAL, "transparent"}


def htop():
    return {p["title"]: p for p in history()["panels"]}


def test_history_board_header():
    b = history()
    assert b["title"] == "Stages"
    names = [v["name"] for v in b["templating"]["list"]]
    assert names == ["project", "stage", "issue", "launch", "launch_ago", "launch_span", "launch_agents"]
    # the lists of earlier stages do not depend on the board range: an instant query over the stored year
    for v in b["templating"]["list"]:
        assert v["query"]["query"].startswith("query_result(")
        assert "[365d" in v["query"]["query"]
        # the filters are shown; the window of the launch (for the steps panels) is hidden
        assert v.get("hide", 0) == (2 if v["name"].startswith("launch_") else 0), v["name"]


def test_history_panel_types():
    b = history()
    assert [(p["title"], p["type"]) for p in b["panels"]] == HISTORY_PANELS
    assert {p["type"] for p in panels(b)} <= ALLOWED_TYPES
    assert [p["title"] for p in panels(b) if p["type"] == "table"] == ["Launches of the issue",
                                                                        "Steps of the launch (table)"]
    t = htop()
    for title in ("Tokens per stage, by role", "Active time per stage, by role", "Token kinds per stage",
                  "Selected stage: tokens per issue, by role", "Most expensive issues of all stages"):
        # issue #336: the roles of a stage side by side, all others stacked
        want = "none" if title == "Tokens per stage, by role" else "normal"
        assert t[title]["options"]["stacking"] == want, title
        assert t[title]["fieldConfig"]["defaults"]["custom"]["stacking"]["mode"] == want, title
    assert t["Most expensive issues of all stages"]["options"]["orientation"] == "horizontal"
    assert "topk(10," in t["Most expensive issues of all stages"]["targets"][0]["expr"]
    # panel 6: bars for the tool calls (rose above 2 minutes), a line for the context size
    steps = t["Steps of the launch"]
    assert steps["fieldConfig"]["defaults"]["custom"]["drawStyle"] == "bars"
    by_ref = {x["refId"]: x["expr"] for x in steps["targets"]}
    assert "| duration_ms <= 120000" in by_ref["A"] and "| duration_ms > 120000" in by_ref["C"]
    assert "add (int .input_tokens) (int .cache_read_tokens) (int .cache_creation_tokens)" in by_ref["B"]
    line = next(o for o in steps["fieldConfig"]["overrides"] if o["matcher"] == {"id": "byFrameRefID", "options": "B"})
    assert {"id": "custom.drawStyle", "value": "line"} in line["properties"]
    assert {"id": "displayName", "value": "context size"} in line["properties"]
    # the hover: tool and target of the one call under the mouse
    assert steps["fieldConfig"]["defaults"]["displayName"] == "${__field.labels.tool_name} · ${__field.labels.agk_target}"
    assert steps["options"]["tooltip"]["mode"] == "single"
    # panel 9: one bar per role, the documents only in the hover
    reads = t["Kit document reads per role"]
    assert reads["options"]["xField"] == "role" and reads["options"]["colorByField"] == "role"
    assert reads["fieldConfig"]["defaults"]["custom"]["hideFrom"] == {"legend": True, "tooltip": False, "viz": True}
    over = next(o for o in reads["fieldConfig"]["overrides"] if o["matcher"]["options"] == "reads")
    assert over["properties"] == [{"id": "custom.hideFrom", "value": {"legend": True, "tooltip": False, "viz": False}}]


def test_stage_total_stays_in_the_hover_of_the_grouped_bars():
    p = htop()["Tokens per stage, by role"]
    ov = next(o for o in p["fieldConfig"]["overrides"] if o["matcher"]["options"] == "total")
    props = {x["id"]: x["value"] for x in ov["properties"]}
    # Grafana drops a series from the hover when it is not drawn, so the total keeps an empty slot in the group
    assert props["custom.hideFrom"] == {"legend": True, "tooltip": False, "viz": False}
    assert props["custom.fillOpacity"] == 0 and props["custom.axisPlacement"] == "hidden" and props["max"] >= 1e12
    order = next(x for x in p["transformations"] if x["id"] == "organize")["options"]["indexByName"]
    assert max(order, key=order.get) == "total"  # the slot is at the end of the group
    assert p["options"]["tooltip"]["mode"] == "multi"
    assert "side by side" in p["description"] and "segment" not in p["description"]


STAGE_TOKENS = 'sum_over_time(agk:tokens:1m{agk_project="$project",stage="$stage",stage!=""}[$__range])'


def test_issue_bars_hold_all_tokens_of_the_stage():
    """Issue #336: the bars add up to the stage total. The promtool case compares the two sums; this test checks that
    no token of the stage is filtered out and that each kind of token has a bar."""
    t = htop()
    p = t["Selected stage: tokens per issue, by role"]
    expr = p["targets"][0]["expr"]
    # the same selection as the stage bar of panel 1: no filter on the issue
    assert set(re.findall(r"sum_over_time\([^)]*\)", expr)) == {STAGE_TOKENS}
    stages = t["Tokens per stage, by role"]["targets"][0]["expr"]
    assert set(re.findall(r"sum_over_time\([^)]*\)", stages)) == {STAGE_TOKENS.replace('stage="$stage",', "")}
    # every issue gets a slot: from the stage list, else its number, else the name of the bar without an issue
    slot = (f'or on (issue) label_replace(label_replace(sum by (issue) ({STAGE_TOKENS}) * 0 + 1, "slot", "issue $1", "issue",'
            ' "(.+)"), "slot", "no issue (stage work)", "issue", ""))')
    assert expr.count(slot) == 2  # for the segments and for the total
    assert expr.startswith(f"(sum by (issue, role) ({STAGE_TOKENS}) / 1e6 * on (issue) group_left (slot) (")
    assert expr.endswith(', "role", "total", "", "")')
    # the issues that did not start keep their empty slot, also those of a closed stage
    assert f'* 0, "role", "pending", "", "") unless on (issue) sum by (issue) ({STAGE_TOKENS}))' in expr
    info = 'topk by (issue) (1, last_over_time(agk_issue_info{agk_project="$project",stage="$stage"}[365d]))'
    assert expr.count("agk_issue_info") == expr.count(info) == 3
    # in the order of the names: the issues by their order number, then those without one, then the stage work
    assert p["transformations"][0] == {"id": "sortBy", "options": {"sort": [{"field": "slot"}]}}
    names = ["01 · 315 · Monitoring", "12 · 324 · Monitor", "issue 99", "no issue (stage work)"]
    assert sorted(names) == names
    assert "no issue (stage work)" in p["description"] and "add up" in p["description"]
    # the live chart shows the issues only
    live = top(board())["Tokens per issue, by role"]["targets"][0]["expr"]
    assert 'issue!=""' in live and "no issue" not in live


def _link(panel):
    links = panel["fieldConfig"]["defaults"]["links"]
    assert len(links) == 1
    return links[0]["url"]


def test_history_drilldown_links():
    t = htop()
    for title in ("Tokens per stage, by role", "Active time per stage, by role", "Token kinds per stage"):
        url = _link(t[title])
        assert "var-stage=${__data.fields.stage}" in url, title
        assert "var-issue" not in url and "var-launch" not in url
    for title in ("Selected stage: tokens per issue, by role", "Most expensive issues of all stages"):
        assert "var-issue=${__data.fields.issue}" in _link(t[title]), title
    assert "var-stage=${__data.fields.stage}" in _link(t["Most expensive issues of all stages"])
    url = _link(t["Launches of the issue"])
    # the launch link sets only the launch: the steps panels take the window of the launch from the variables
    # launch_ago and launch_span, so the board range (and the fixed range of the other panels) is not touched
    assert url.endswith("&var-launch=${__data.fields.launch}")
    assert "from=" not in url and "to=" not in url
    for p in history()["panels"]:
        if "links" in p["fieldConfig"]["defaults"]:
            url = _link(p)
            assert url.startswith("/d/agk-history/stages?var-project=${project:percentencode}"), p["title"]
            assert "${__from}" not in url and "${__to}" not in url  # an absolute range would end the fixed ranges
    # the fields the links read: the regexp that takes stage and issue from the bar label
    bars = "Selected stage: tokens per issue, by role"
    for title, sample, want in (
            (bars, "03 · 314 · History board: char", {"issue": "314"}), (bars, "12 · 7 · ", {"issue": "7"}),
            (bars, "issue 314", {"issue": "314"}),
            # a click on the bar without an issue sets no issue, also when a title looks like one
            (bars, "no issue (stage work)", None), (bars, "issue 314 again", None),
            ("Most expensive issues of all stages", "308 · #313", {"stage": "308", "issue": "313"})):
        ext = next(x for x in t[title]["transformations"] if x["id"] == "extractFields")["options"]
        assert ext["format"] == "regexp"
        m = re.match(ext["regExp"].strip("/").replace("(?<", "(?P<"), sample)
        assert (m and m.groupdict()) == want, (title, sample)


def _visible_columns(panel):
    organize = next(x for x in panel["transformations"] if x["id"] == "organize")["options"]
    index, rename = organize["indexByName"], organize["renameByName"]
    hidden = {o["matcher"]["options"] for o in panel["fieldConfig"]["overrides"]
              if {"id": "custom.hidden", "value": True} in o["properties"]}
    names = [rename.get(n, n) for n in sorted(index, key=index.get)]
    keep = next(x for x in panel["transformations"] if x["id"] == "filterFieldsByName")["options"]["include"]["names"]
    assert keep == sorted(index, key=index.get)
    return [n for n in names if n not in hidden], [n for n in names if n in hidden]


def test_history_table_columns():
    t = htop()
    shown, hidden = _visible_columns(t["Launches of the issue"])
    assert shown == ["issue", "role", "tokens", "active time", "return", "model", "start"]
    assert hidden == ["launch"]
    shown, hidden = _visible_columns(t["Steps of the launch (table)"])
    assert shown == ["step", "tool", "target", "duration", "tokens", "time"]
    assert hidden == []
    for title in ("Launches of the issue", "Steps of the launch (table)"):
        p = t[title]
        assert p["fieldConfig"]["defaults"]["custom"]["wrapText"] is False
        assert "width" not in p["fieldConfig"]["defaults"]["custom"]
        assert "minWidth" not in p["fieldConfig"]["defaults"]["custom"]
        for o in p["fieldConfig"]["overrides"]:
            for prop in o["properties"]:
                assert prop["id"] not in ("custom.width", "custom.minWidth"), (title, o["matcher"])


def test_history_colours():
    t = htop()
    for title in ("Tokens per stage, by role", "Active time per stage, by role",
                  "Selected stage: tokens per issue, by role", "Most expensive issues of all stages"):
        got = colour_overrides(t[title])
        for role, colour in ROLE_COLOURS.items():
            assert got[role] == colour, (title, role)
    got = colour_overrides(t["Token kinds per stage"])
    for kind, colour in KIND_COLOURS.items():
        assert got[kind] == colour
    for title in ("Launches of the issue", "Kit document reads per role"):
        got = mapping_colours(t[title])
        for role, colour in ROLE_COLOURS.items():
            assert got[role] == colour, (title, role)
    # the long tool calls in rose: the series of query C (only calls above 2 minutes; the partition into series
    # per tool and target drops the refId, so the match is by value) and the duration cell above 2 minutes
    steps = t["Steps of the launch"]
    overrides = steps["fieldConfig"]["overrides"]
    rose = {"id": "byValue", "options": {"reducer": "max", "op": "gt", "value": 120000}}
    c = next(i for i, o in enumerate(overrides) if o["matcher"] == rose)
    assert overrides[c]["properties"] == [{"id": "color", "value": {"mode": "fixed", "fixedColor": ROSE}}]
    # the context size line (B) comes later, so its teal wins over the rose of a context above 120000 tokens
    b = next(i for i, o in enumerate(overrides) if o["matcher"] == {"id": "byFrameRefID", "options": "B"})
    assert b > c and {"id": "color", "value": {"mode": "fixed", "fixedColor": TEAL}} in overrides[b]["properties"]
    assert steps["fieldConfig"]["defaults"]["color"] == {"mode": "fixed", "fixedColor": "#DDDDDD"}
    dur = next(o for o in t["Steps of the launch (table)"]["fieldConfig"]["overrides"]
               if o["matcher"]["options"] == "duration")
    steps_of = next(p["value"]["steps"] for p in dur["properties"] if p["id"] == "thresholds")
    assert steps_of[-1] == {"color": ROSE, "value": 120000}
    # no colour outside the palette of the live board, anywhere in the board
    text = HISTORY.read_text(encoding="utf-8")
    used = set(re.findall(r'"(?:fixedColor|color)":\s*"([^"]+)"', text))
    assert used and used <= PALETTE, used - PALETTE


def test_history_typical_stage_needs_three_stages():
    t = htop()
    guard = re.compile(r"and on \(\) \(count\(count by \(stage\) \(last_over_time\([^)]*\[365d\]\)\)\) >= 3\)")
    for title in ("Tokens per stage, by role", "Active time per stage, by role"):
        typical = [x for x in t[title]["targets"] if x["refId"] == "B"][0]
        assert "quantile(0.5, sum by (stage) (" in typical["expr"]
        assert 'stage!="$stage"' in typical["expr"]
        assert guard.search(typical["expr"]), title
        assert typical.get("hide") is True
        assert "not drawn" in t[title]["description"]


def test_history_time_ranges():
    """Panels 1-5 and 7 keep one year, panel 9 30 days (Loki refuses longer queries); the steps the launch window."""
    t = htop()
    for title, _ in HISTORY_PANELS:
        want = {"Steps of the launch": "${launch_span}s", "Steps of the launch (table)": "${launch_span}s",
                "Kit document reads per role": "30d"}.get(title, "365d")
        assert t[title].get("timeFrom") == want, title
        assert t[title].get("timeShift") == ("${launch_ago}s" if want == "${launch_span}s" else None), title
    assert history()["time"] == {"from": "now-24h", "to": "now"}


def history_variable(name):
    v = next(x for x in history()["templating"]["list"] if x["name"] == name)
    q = v["query"]["query"]
    assert v["definition"] == q and q.startswith("query_result(") and q.endswith(")"), name
    return q[len("query_result("):-1]


def test_history_launch_list_is_the_launches_table():
    """Issue #336: the list has the launches with a row in "Launches of the issue", and none without an issue."""
    rows = htop()["Launches of the issue"]["targets"][0]["expr"]
    m = re.fullmatch(r'label_replace\(label_join\((.*), "key", "/", "issue", "role", "launch"\), "attempt", .*\)', rows)
    own = m.group(1).replace("$__range", "365d")
    assert htop()["Launches of the issue"]["timeFrom"] == "365d"  # the $__range of the table
    query = history_variable("launch")
    assert query.count('issue="$issue",issue!=""') == query.count('issue="$issue"') == 6
    assert query.replace(',issue!=""', "") == f"count by (launch) ({own})"
    v = next(x for x in history()["templating"]["list"] if x["name"] == "launch")
    # no "All" and no stored value: Grafana takes the first launch of the list, or nothing when the list is empty
    assert v["includeAll"] is False and v["multi"] is False and "current" not in v and "allowCustomValue" not in v


MARGIN = 300  # seconds before the first and after the last tokens of a launch: the 5 minutes that are allowed


def _launch_window(now, first, last, load=0.0):
    """The steps range Grafana makes from the board: timeFrom launch_span, timeShift launch_ago, both computed
    from the absolute sample times when the board loads (the formulas of the two hidden variables). The panels ask
    some time (load) after the variables."""
    ago = max(math.floor(now - last - MARGIN), 0)
    span = math.ceil(now - ago - first + MARGIN)
    return now + load - ago - span, now + load - ago


def test_history_launch_window():
    """Issue #336: the window comes from the tokens of the launch, only of the role that fits its name, and has a
    margin of 5 minutes on each side. The promtool case runs the two queries."""
    parts = []
    for role, name in (('role="pm"', "pm"), ('role="engineer"', "engineer"), ('role=~"qa-codex|qa-claude"', "qa")):
        x = f'agk:tokens:1m{{agk_project="$project",issue="$issue",launch="$launch",{role},launch=~"{name}-[0-9]+"}}'
        # the rule records samples of value 0 for some minutes after the last tokens
        parts.append(f"(timestamp({x}) and {x} != 0)")
    at = f"({' or '.join(parts)})[365d:1m]"
    assert history_variable("launch_ago") == (
        f"clamp_min(floor(time() - max(max_over_time({at})) - {MARGIN}), 0) or vector(0)")
    assert history_variable("launch_span") == (
        f"ceil(time() - $launch_ago - min(min_over_time({at})) + {MARGIN}) or vector(86400)")
    for v in history()["templating"]["list"]:
        # computed again at each load and refresh: with the value in the URL, Grafana would keep the old one on a
        # reload, and the window would move by the time that went by
        hidden = v["name"] in ("launch_ago", "launch_span")
        assert (v.get("skipUrlSync", False), v["refresh"]) == ((True, 2) if hidden else (False, 1)), v["name"]
    regex = next(x["regex"] for x in history()["templating"]["list"] if x["name"] == "launch_ago")
    assert re.match(regex.strip("/").replace("(?<", "(?P<"), "{} 1845 1794585525738").group("value") == "1845"
    # calls 280 s before the first and 220 s after the last tokens are in the window
    start, end = _launch_window(5000, 600, 1200)
    assert (start, end) == (300, 1500) and start <= 320 and 1420 <= end
    # the same window after a reload at any later time, to within the seconds that the panels ask after the variables
    first, last = 1000.2, 1600.2
    for now in (1901, 1905.3, 2600.7, 1000 + 86400 * 30):
        for load in (0, 5):
            start, end = _launch_window(now, first, last, load=load)
            assert -1 <= start - load - (first - MARGIN) <= 0 and 0 <= end - load - (last + MARGIN) < 1, now
    # a launch in work: up to now, with the same start
    for now in (1600.9, 1700.3):
        start, end = _launch_window(now, first, last)
        assert -1 <= start - (first - MARGIN) <= 0 and end == now, now


def test_history_launch_window_margins_in_the_texts():
    """The panels, the skill and the spec name the same margin, and none says that every call is always inside: a
    call further away from the tokens than the margin is not."""
    texts = [htop()[title]["description"] for title in ("Steps of the launch", "Steps of the launch (table)")]
    texts.append((SKILL / "SKILL.md").read_text(encoding="utf-8").split("- Time ranges:")[1].split("\n")[0])
    texts.append((ROOT / "docs/specs/2026-11-13-otel-monitoring-boards.md").read_text(encoding="utf-8").split("**Drill-down**")[1].split("\n")[0])
    for text in texts:
        assert "from 5 minutes before the first to 5 minutes after the last tokens of the launch" in text
        assert "more than 5 minutes" in text and "4.5" not in text and "3.5" not in text


NO_AGENT = 'label_replace(vector(0), "agent_id", "none", "", "")'
FILE_PATH = 'line_format "{{.tool_input}}" | json file_path="file_path"'
# The target of a tool call: the file path from tool_input, the command from tool_parameters. Both attributes are
# dropped after that, as tool_input also holds prompts and file contents in events stored before issue #352.
TARGET = (FILE_PATH + ' | line_format "{{.tool_parameters}}" | json full_command="full_command"'
          ' | line_format "{{.event_name}}" | drop tool_input, tool_parameters, __error__, __error_details__')


def agent_variable(b, name):
    """The query of a hidden variable with agent ids. It stands for all its values, joined with "|" in a regex."""
    v = next(x for x in b["templating"]["list"] if x["name"] == name)
    assert v["includeAll"] is True and v["multi"] is True and v["hide"] == 2
    assert v["current"]["value"] == ["$__all"]
    assert re.search(v["regex"].strip("/").replace("(?<", "(?P<"), '{agent_id="ab12"} 1 1').group("value") == "ab12"
    # the value "none" is always there: an empty variable would match the events without an agent_id
    assert v["query"]["query"].endswith(f" or {NO_AGENT})")
    return v["query"]["query"]


def test_history_steps_of_the_launch_only():
    t = htop()
    # a tool_result has no agent_name: facts.py gives the subagents of the launch, by agent_id
    assert agent_variable(history(), "launch_agents") == (
        'query_result(count by (agent_id) (last_over_time(agk_launch_agent{agk_project="$project",issue="$issue",'
        f'launch="$launch"}}[365d])) or {NO_AGENT})')
    for title in ("Steps of the launch", "Steps of the launch (table)"):
        p = t[title]
        for x in p["targets"]:
            assert x["expr"].split(" | ")[1] == 'agent_id=~"$launch_agents"', (title, x["refId"])
            assert "agent_name" not in x["expr"] and "query_source" not in x["expr"], (title, x["refId"])
        assert "qa-codex" in p["description"] and "#322" in p["description"], title
        assert "agk_launch_agent" in p["description"], title
        # each event stays one bar, point or row: log queries, no metric aggregation over an interval
        # (QA counterexample of attempt 1: two calls of 20 and 30 ms in one interval became one 30 ms sample)
        for x in p["targets"]:
            assert x["expr"].startswith('{agk_project="$project"} |= "claude_code.'), (title, x["refId"])
            for agg in ("_over_time", "unwrap", "$__interval", "sum by", "max by", "max("):
                assert agg not in x["expr"], (title, x["refId"], agg)
            assert x["queryType"] == "range" and x["maxLines"] == 5000
    # panel 6: one series per tool and target (the hover names them), split only for the tool calls
    steps = t["Steps of the launch"]
    parts = [x for x in steps["transformations"] if x["id"] == "partitionByValues"]
    assert [x["filter"] for x in parts] == [{"id": "byRefId", "options": r} for r in ("A", "C")]
    for x in parts:
        assert x["options"]["fields"] == ["tool_name", "agk_target"] and x["options"]["naming"] == {"asLabels": True}
    keep = {x["filter"]["options"]: x["options"]["include"]["names"] for x in steps["transformations"]
            if x["id"] == "filterFieldsByName"}
    assert keep == {"A": ["Time", "tool_name", "agk_target", "duration_ms"], "B": ["Time", "agk_context"],
                    "C": ["Time", "tool_name", "agk_target", "duration_ms"]}


def test_history_target_of_a_tool_call():
    t = htop()
    bars = {x["refId"]: x["expr"] for x in t["Steps of the launch"]["targets"]}
    for ref in ("A", "C"):
        assert f" | {TARGET} | " in bars[ref], ref
        assert bars[ref].endswith('label_format agk_target="{{.file_path}}{{.full_command}}"'), ref
    (row,) = t["Steps of the launch (table)"]["targets"]
    assert f" | {TARGET} | " in row["expr"]
    assert "agk_target=`{{ .file_path }}{{ .full_command }}{{ if .input_tokens }}{{ .model }}{{ end }}`" in row["expr"]


@BOARDS
def test_no_panel_shows_the_tool_input(load):
    """Events stored before issue #352 hold prompts, file contents and reports in tool_input: a query takes only the
    file path out of it."""
    for title, t in queries(load()):
        if t["datasource"]["type"] != "loki" or "claude_code.tool_result" not in t["expr"]:
            continue
        assert "tool_input" not in t["expr"].replace(FILE_PATH, "").replace("| drop tool_input", ""), title
        if "_over_time" not in t["expr"]:  # a log query gives all attributes that it does not drop
            if title == "Now":
                assert t["expr"].endswith("| keep agk_last_tool, agk_target")
            else:
                assert "| drop tool_input" in t["expr"], (title, t["refId"])
    for p in panels(load()):
        assert "tool_input" not in json.dumps(p.get("transformations", [])), p["title"]


def test_now_shows_the_last_tool_of_the_role_in_work():
    b = board()
    (tool,) = [x for x in top(b)["Now"]["targets"] if x["datasource"]["type"] == "loki"]
    assert tool["maxLines"] == 1
    # an event without agent_id is from the orchestrator
    assert '| label_format agk_agent=`{{ or .agent_id "orchestrator" }}` | agk_agent=~"$now_agents"' in tool["expr"]
    # the subagents of the launch of the marker, and the orchestrator only when the marker names it
    assert agent_variable(b, "now_agents") == (
        'query_result(count by (agent_id) (last_over_time(agk_launch_agent{agk_project="$project"}[1d])'
        ' * on (agk_project, stage, issue, role, launch) group_left () agk_marker{agk_project="$project"})'
        ' or label_replace(agk_marker{agk_project="$project",role="orchestrator"}, "agent_id", "orchestrator", "", "")'
        f" or {NO_AGENT})")
    # it is read again at each refresh of the board
    assert next(v for v in b["templating"]["list"] if v["name"] == "now_agents")["refresh"] == 2


def test_now_target_of_the_last_tool():
    p = top(board())["Now"]
    (expr,) = [x["expr"] for x in p["targets"] if x["datasource"]["type"] == "loki"]
    # the answer has the two labels and nothing else of the event: the line is the tool name, and the parser errors
    # (they can quote the text, and "keep" does not take them out) are dropped
    assert expr.endswith(' | line_format "{{.agk_last_tool}}" | drop __error__, __error_details__'
                         " | keep agk_last_tool, agk_target")
    template = re.search(r"agk_target=`(.*?)`", expr).group(1)
    assert template.startswith(
        '{{ $target := "" }}{{ if or (eq .tool_name "Read") (eq .tool_name "Write") (eq .tool_name "Edit") }}'
        '{{ $target = .file_path }}{{ else if eq .tool_name "Bash" }}{{ $target = .full_command }}{{ end }}')
    assert set(re.findall(r"\.(\w+)", _strip_strings(template))) == {"tool_name", "file_path", "full_command"}
    # masked and put on one line before the cut, so that no part of an address is left at the end
    m = re.fullmatch(r'\{\{ regexReplaceAll "([^"]+)" \(regexReplaceAll "([^"]+)" \$target "([^"]+)"\) "([^"]+)"'
                     r" \| trim \| trunc (\d+) \}\}", template[template.index("{{ regexReplaceAll"):])
    space, mail, stars, blank, size = m.groups()
    assert int(size) == 100

    def shown(text):
        text = re.sub(mail.replace("\\\\", "\\"), stars, text)
        return re.sub(space.replace("\\\\", "\\"), blank, text).strip()[:int(size)]

    for text, want in (
            ("git config user.email jane@example.com", "git config user.email ***"),
            ('git commit --author="Jane <jane.doe+x@mail.example.com>" -m x', 'git commit --author="Jane *** -m x'),
            ("curl https://x.example/?to=jane%40example.com&n=1", "curl https://x.example/***"),
            ("cd /r\n  ls\t-l\n", "cd /r ls -l"),
            ("/r/node_modules/@types/node/index.d.ts", "/r/node_modules/***/node/index.d.ts"),
            ("/r/docs/process.md", "/r/docs/process.md"),
            ("x" * 95 + " jane@example.com", "x" * 95 + " ***"),
            ("y" * 300, "y" * 100)):
        assert shown(text) == want
    # a long path gets places to break in the narrow tile, and no visible change
    target = next(o for o in p["fieldConfig"]["overrides"] if o["matcher"]["options"] == "agk_target")
    ((mapping,),) = [x["value"] for x in target["properties"] if x["id"] == "mappings"]
    result = re.sub(r"\$(\d+)", r"\\g<\1>", mapping["options"]["result"]["text"])
    for text in ("/home/u/repo/docs/process.md", "ls -l", "/a" * 30):
        got = re.sub(mapping["options"]["pattern"], result, text)
        assert got.replace("\u200b", "") == text
        assert "/\u200b" in got or "/" not in text


def test_history_role_of_a_kit_read():
    expr = htop()["Kit document reads per role"]["targets"][0]["expr"]
    events = 'count_over_time({agk_project="$project"} |= "claude_code.tool_result"'
    # the reads by agent_id, times the role that the events of that agent_id with an agent_name give
    reads = "sum by (agent_id, agk_doc) (" + expr.split("sum by (agent_id, agk_doc) (")[1].split(" * on (agent_id)")[0]
    names = "count by (agent_id, agk_role) (" + expr.split("count by (agent_id, agk_role) (")[1].split(" > bool 0")[0]
    assert expr == (f"sum by (agk_role, agk_doc) ({reads} * on (agent_id) group_left (agk_role) ({names} > bool 0)"
                    f' or label_replace({reads} unless on (agent_id) {names}, "agk_role", "other", "", ""))')
    assert events in reads and f"| {FILE_PATH} |" in reads
    assert "agent_name" not in reads and "tool_parameters" not in expr
    assert events + ' or "claude_code.api_request" | agent_id="" or agent_name!="" | label_format agk_role=`' in names
    # the same names and roles as facts.py
    spec = importlib.util.spec_from_file_location("agk_monitor_facts_boards", SKILL / "facts.py")
    facts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(facts)
    role = re.search(r"agk_role=`(.*?)`", names).group(1)
    start = '{{ if not .agent_id }}orchestrator{{ else }}{{ with regexReplaceAll "^.*:" .agent_name "" }}'
    end = "{{ else }}other{{ end }}{{ end }}{{ end }}"
    assert role.startswith(start) and role.endswith(end)
    got = {}
    for condition, value in re.findall(r"\{\{ (?:else )?if (.*?) \}\}([\w-]+)", role[len(start):-len(end)]):
        got.update({name: value for name in re.findall(r'eq \. "([^"]+)"', condition)})
    assert got == facts.AGENT_ROLES


def test_history_kit_documents():
    expr = htop()["Kit document reads per role"]["targets"][0]["expr"]
    assert '| tool_name="Read"' in expr
    rx = re.search(r'agk_doc=~"([^"]+)"', expr).group(1).replace("\\\\", "\\")
    cut = re.search(r'regexReplaceAll "([^"]+)" \.file_path', expr).group(1).replace("\\\\", "\\")
    for path, doc in (("/home/u/repo/docs/team/pm.md", "docs/team/pm.md"), ("/r/AGENTS.md", "AGENTS.md"),
                      ("/r/CLAUDE.md", "CLAUDE.md"), ("/r/.agents/skills/x/SKILL.md", ".agents/skills/x/SKILL.md"),
                      ("/r/plugin/skills/monitor/SKILL.md", "plugin/skills/monitor/SKILL.md"),
                      ("/r/src/app.py", None), ("/r/README.md", None), ("/r/MY_AGENTS.md", None)):
        got = re.sub(cut, r"\1", path)
        assert (got if re.fullmatch(rx, got) else None) == doc, path
