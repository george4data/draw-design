"""DP integration type module: side columns, platform rows, topology-bound edge styles, AUTH lines."""

from __future__ import annotations

import copy

import pytest

from ddraw.errors import DDError
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def codes(data: dict[str, object]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def test_edge_styles_follow_topology() -> None:
    spec, _ = validate(example("dp-integration"))
    assert spec is not None
    kind = {(e.src, e.dst): e.kind for e in spec.edges}
    assert kind[("crm", "ingest")] == "default"
    assert kind[("ingest", "storage")] == "accent"  # touches a focal component
    assert kind[("erp", "query")] == "link"  # federated wins over focal
    assert kind[("orchestrator", "ingest")] == "async"  # bar → trigger
    assert kind[("query", "bi")] == "accent"


def test_layout_columns_zone_and_drops() -> None:
    result = build(example("dp-integration"))
    nodes, zone = result.page.nodes, result.page.zones["platform"].box
    assert nodes["crm"].box.right < zone.x and nodes["bi"].box.x > zone.right
    assert zone.contains(nodes["orchestrator"].box) and zone.contains(nodes["query"].box)
    assert nodes["idp"].box.y > zone.bottom
    drop = next(pe for pe in result.page.edges if pe.edge.dst == "storage" and pe.edge.kind == "async")
    assert len(drop.path) == 2 and drop.path[0][0] == drop.path[1][0] == nodes["storage"].box.cx
    auth = [x for x in result.page.extras if x.role == "auth-line"]
    assert len(auth) == 2 and all(x.points[-1][1] == zone.bottom for x in auth)


def test_exactly_two_focal() -> None:
    data = copy.deepcopy(example("dp-integration"))
    data["dpIntegration"]["rows"][1]["nodes"][1]["focal"] = False
    assert "LR-Y-dp-integration-001" in codes(data)


def test_footer_wired_to_a_component_is_refused() -> None:
    data = copy.deepcopy(example("dp-integration"))
    data["dpIntegration"]["flows"].append({"from": "idp", "to": "ingest", "label": "AUTH"})
    assert "LR-Y-dp-integration-002" in codes(data)


def test_unlabelled_wire_warns_and_trigger_label_warns() -> None:
    data = copy.deepcopy(example("dp-integration"))
    del data["dpIntegration"]["flows"][0]["label"]
    data["dpIntegration"]["flows"][6]["label"] = "RUN"
    c = codes(data)
    assert "LR-Y-dp-integration-003" in c and "LR-Y-dp-integration-004" in c


def test_bypass_and_malformed_row() -> None:
    data = copy.deepcopy(example("dp-integration"))
    data["dpIntegration"]["flows"].append({"from": "crm", "to": "bi", "label": "CSV"})
    assert "LR-Y-dp-integration-007" in codes(data)
    data = copy.deepcopy(example("dp-integration"))
    del data["dpIntegration"]["rows"][0]["label"]
    assert "LR-Y-dp-integration-009" in codes(data)


def test_budget_exception_allows_twenty_nodes() -> None:
    data = copy.deepcopy(example("dp-integration"))
    for side in ("sources", "consumers"):
        for k in range(2):
            data["dpIntegration"][side].append({"id": f"{side[:3]}-x{k}", "label": f"Extra {k}"})
    result = build(data)
    assert len(result.page.nodes) == 18
    assert not [f for f in result.findings if f.code == "LR-B001"]


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("dp-integration"))
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
