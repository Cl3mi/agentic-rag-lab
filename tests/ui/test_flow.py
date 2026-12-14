# tests/ui/test_flow.py
from kmu_rag.types import AnswerResult, Source, Step
from kmu_rag.ui import flow


def result(steps, sources=(), route="internal", gave_up=False, role="user", fallback=None):
    return AnswerResult(id="a" * 32, question="q", role=role, config_name="S2", answer="x", route=route,
                        route_reason="Regel: Test", sources=list(sources), steps=steps, runs=1,
                        gave_up=gave_up, latency_ms=100, fallback_from=fallback)


def S(name, ms=10, **data):
    return Step(name=name, detail="d", data=data, ms=ms)


def src(i, t, roles=("manager", "user"), score=0.5):
    return Source(index=i, source_id=f"{t}:{i}", type=t, title="T", url=None, snippet="s",
                  access_roles=list(roles), score=score)


def test_visited_nodes_internal_route():
    r = result([S("route", method="rules"), S("retrieve"), S("grade"), S("generate"), S("reflect")])
    nodes = {n.id: n.visited for n in flow.flow_nodes(r)}
    assert nodes["manager"] and nodes["retrieval"] and nodes["grader"] and nodes["generator"] and nodes["reflector"]
    assert not nodes["data"] and not nodes["web"] and not nodes["giveup"]
    assert nodes["answer"]


def test_data_route_marks_data_not_retrieval():
    r = result([S("route"), S("data_analysis"), S("generate")], route="data")
    nodes = {n.id: n.visited for n in flow.flow_nodes(r)}
    assert nodes["data"] and not nodes["retrieval"] and nodes["generator"] and nodes["answer"]


def test_giveup_marks_giveup_not_answer():
    r = result([S("route"), S("retrieve"), S("grade"), S("generate"), S("reflect"), S("rewrite"),
                S("retrieve"), S("give_up")], gave_up=True)
    nodes = {n.id: n.visited for n in flow.flow_nodes(r)}
    assert nodes["giveup"] and not nodes["answer"]


def test_dot_marks_visited_edges_and_rewrite_loop():
    r = result([S("route"), S("retrieve"), S("grade"), S("generate"), S("reflect"), S("rewrite"),
                S("retrieve"), S("grade"), S("generate"), S("reflect")])
    dot = flow.to_dot(r)
    assert dot.startswith("digraph")
    assert '"reflector" -> "retrieval"' in dot
    assert "penwidth=2.5" in dot  # a visited edge is emphasised
    assert "<" not in dot.replace("->", "")  # no HTML-like labels, no injected markup


def test_dot_contains_only_constant_labels_and_numbers():
    r = result([S("route", ms=7), S("retrieve", ms=12)])
    dot = flow.to_dot(r)
    assert "7 ms" in dot and "12 ms" in dot
    assert "Regel: Test" not in dot  # untrusted/free text never enters the diagram


def test_source_badges_group_and_count():
    r = result([], sources=[src(1, "pdf"), src(2, "text"), src(3, "mail"), src(4, "csv"), src(5, "web"), src(6, "chat")])
    badges = {b.label: b.count for b in flow.source_badges(r)}
    assert badges == {"Dokumente": 2, "E-Mail": 1, "Daten": 1, "Web": 1, "Chat": 1}


def test_source_badges_empty_when_gave_up():
    assert flow.source_badges(result([], sources=[src(1, "pdf")], gave_up=True)) == []


def test_timeline_rows_labels_and_ms():
    rows = flow.timeline_rows(result([S("route", 5), S("retrieve", 40), S("weird", 1)]))
    assert rows == [{"Schritt": "1. Manager-Agent", "ms": 5}, {"Schritt": "2. Internal-Retrieval-Agent", "ms": 40},
                    {"Schritt": "3. weird", "ms": 1}]


def test_tech_facts_reports_model_preset_rbac_and_fallback():
    r = result([S("route", method="llm")], sources=[src(1, "pdf"), src(2, "mail", roles=("manager",))],
               role="manager", fallback="finetuned")
    facts = dict(flow.tech_facts(r, llm_model="qwen2.5:7b"))
    assert facts["Modell"] == "qwen2.5:7b"
    assert facts["Preset"] == "S2"
    assert "Basis-Embedding" in facts["Embedding"]
    assert "LLM" in facts["Routing-Methode"]
    assert "Manager" in facts["Zugriff (RBAC)"] and "1 nur Manager" in facts["Zugriff (RBAC)"]


def test_dot_is_legible_in_a_screenshot():
    dot = flow.to_dot(result([S("route"), S("retrieve")]))
    assert "fontsize=16" in dot and "fontsize=12" in dot  # node / edge label size
    assert "nodesep=" in dot and "ranksep=" in dot
    assert "fontsize=11" not in dot and "fontsize=9" not in dot  # old tiny sizes are gone


def test_timeline_chart_rows_use_route_colour_of_agent_in_execution_order():
    from kmu_rag.ui.palette import ACCENT, ROUTE_COLORS
    r = result([S("route", 5), S("data_analysis", 40), S("reflect", 3), S("weird", 1)])
    rows = flow.timeline_chart_rows(r)
    assert [x["Schritt"] for x in rows] == ["1. Manager-Agent", "2. Data-Analysis-Agent", "3. Reflektor-Agent", "4. weird"]
    assert [x["ms"] for x in rows] == [5, 40, 3, 1]
    assert rows[0]["Farbe"] == ROUTE_COLORS["internal"] and rows[1]["Farbe"] == ROUTE_COLORS["data"]
    assert rows[2]["Farbe"] == ACCENT and rows[3]["Farbe"] == "#14213D"  # unknown step: ink


def test_step_label_text_drops_repeated_leading_label():
    assert flow.dedupe_detail("Manager-Agent", "Manager-Agent (Regel): intern") == "(Regel): intern"
    assert flow.dedupe_detail("Manager-Agent", "Manager-Agent") == ""
    assert flow.dedupe_detail("Manager-Agent", "Manager-Agent: intern") == "intern"
    assert flow.dedupe_detail("Manager-Agent", "5 Treffer") == "5 Treffer"
    assert flow.dedupe_detail("Abbruch", "Abbruchgrund") == "Abbruchgrund"  # only whole-word repeats
