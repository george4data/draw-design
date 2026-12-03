"""Data-flow type module: role lanes, typed payload chips, one labelled focal handoff, patterns."""

from __future__ import annotations

import copy
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> set[str]:
    _spec, findings = validate(data)
    return {f.code for f in findings}


def _ex() -> dict[str, Any]:
    return copy.deepcopy(example("data-flow"))


def _fan_in() -> dict[str, Any]:
    return {
        "ddVersion": 1,
        "type": "data-flow",
        "pattern": "fan-in-queue",
        "title": "Data requests fan in to one triage desk",
        "description": "Three kinds of request queue for one triage desk that clears eight a day.",
        "size": "doc-wide",
        "dataFlow": {
            "lanes": [
                {"id": "analysts", "label": "Analysts", "key": "ANL"},
                {"id": "triage", "label": "Platform triage", "key": "TRI"},
                {"id": "engineers", "label": "Data engineers", "key": "ENG"},
            ],
            "steps": [
                {"id": "request", "label": "Request"},
                {"id": "triage", "label": "Triage"},
                {"id": "build", "label": "Build"},
                {"id": "ship", "label": "Ship"},
            ],
            "nodes": [
                {"id": "adhoc", "lane": "analysts", "step": "request", "title": "Metric ask", "out": "FL"},
                {"id": "alert", "lane": "triage", "step": "request", "title": "Pipeline alert", "out": "FL"},
                {"id": "feature", "lane": "engineers", "step": "request", "title": "Schema", "out": "FL"},
                {
                    "id": "desk",
                    "lane": "triage",
                    "step": "triage",
                    "title": "Triage desk",
                    "in": "FL",
                    "out": "FL",
                    "focal": True,
                    "capacity": "8/day",
                    "queue": {"slots": 5, "depth": 4},
                },
                {"id": "backlog", "lane": "analysts", "step": "build", "title": "Backlog", "in": "FL"},
                {"id": "pipeline", "lane": "engineers", "step": "build", "title": "Build", "in": "FL"},
            ],
            "flows": [
                {"from": "adhoc", "to": "desk"},
                {"from": "alert", "to": "desk"},
                {"from": "feature", "to": "desk"},
                {"from": "desk", "to": "pipeline"},
                {"from": "desk", "to": "backlog", "kind": "defer"},
            ],
        },
    }


def _artifact() -> dict[str, Any]:
    return {
        "ddVersion": 1,
        "type": "data-flow",
        "pattern": "unstructured-to-artifact",
        "title": "Discovery call to deal brief",
        "description": "A discovery call becomes a deal brief; fields cite their line, budget stays unknown.",
        "size": "doc-wide",
        "dataFlow": {
            "lanes": [
                {"id": "customer", "label": "Customer", "key": "CUS"},
                {"id": "rep", "label": "Sales rep", "key": "REP"},
                {"id": "desk", "label": "Deal desk", "key": "DDK"},
            ],
            "steps": [
                {"id": "talk", "label": "Talk"},
                {"id": "extract", "label": "Extract"},
                {"id": "record", "label": "Record"},
            ],
            "nodes": [
                {
                    "id": "call",
                    "lane": "customer",
                    "step": "talk",
                    "title": "Discovery call",
                    "out": "FL",
                    "excerpt": [
                        "We need it live by June",
                        "Q: Which regions first?",
                        "EU only, for now",
                        "Budget isn't set yet",
                    ],
                },
                {
                    "id": "extract",
                    "lane": "rep",
                    "step": "extract",
                    "title": "Extract brief",
                    "in": "FL",
                    "out": "TB",
                    "focal": True,
                },
                {
                    "id": "brief",
                    "lane": "desk",
                    "step": "record",
                    "title": "Deal brief",
                    "in": "TB",
                    "fields": [
                        {"name": "go-live", "value": "June", "from": 1},
                        {"name": "region", "value": "EU", "from": 3},
                        {"name": "budget", "from": 4},
                        {"name": "owner", "value": "A. Patel"},
                    ],
                },
            ],
            "flows": [
                {"from": "call", "to": "extract", "focal": True, "label": "call notes"},
                {"from": "extract", "to": "brief"},
            ],
        },
    }


def _clean(data: dict[str, Any]) -> Any:
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    return result


def test_block_expands_into_nodes_and_edges() -> None:
    spec, _ = validate(example("data-flow"))
    assert spec is not None
    assert len(spec.nodes) == 8
    kinds = {(e.src, e.dst): e.kind for e in spec.edges}
    assert kinds[("stage", "model")] == "accent"
    assert kinds[("setup", "ingest")] == "async"  # trigger
    assert kinds[("findings", "query")] == "link"  # publish
    assert kinds[("raw", "stage")] == "default"
    labelled = [e for e in spec.edges if e.label]
    assert [(e.src, e.label) for e in labelled] == [("stage", "ANON DATA")]


@pytest.mark.parametrize("size", ["doc-wide", "fit", "print-a3-landscape", "print-a4-landscape"])
def test_example_builds_clean(size: str) -> None:
    data = _ex()
    data["size"] = size
    _clean(data)


def test_cards_chips_and_routes() -> None:
    result = build(example("data-flow"))
    root = ET.fromstring(result.xml)
    users = list(root.iter("UserObject"))
    chips = [u for u in users if u.get("dd-role") == "data-chip"]
    assert len(chips) == 11
    assert {u.get("dd-chip") for u in chips} == {"in", "out"}
    roles = [u for u in users if u.get("dd-role") == "role-chip"]
    assert len(roles) == 8
    edges = {pe.edge.id: pe for pe in result.page.edges}
    for pe in edges.values():
        assert len(pe.path) in (2, 3)
    # Same-step triggers and the publish flow drop straight down between lanes.
    vertical = [pe for pe in edges.values() if pe.src_port and pe.src_port.side == "bottom"]
    assert {(pe.edge.src, pe.edge.dst) for pe in vertical} == {
        ("setup", "ingest"),
        ("access", "raw"),
        ("findings", "query"),
    }
    for pe in vertical:
        assert pe.path[0][0] == pe.path[1][0]
    focal = next(pe for pe in edges.values() if pe.edge.kind == "accent")
    assert focal.label_box is not None
    assert focal.dst_port is not None and focal.dst_port.side == "top"
    assert ("fontColor", result.theme.c("accent")) in focal.style_overrides


def test_focal_rules() -> None:
    data = _ex()
    data["dataFlow"]["nodes"][0]["focal"] = True
    assert "LR-Y-data-flow-001" in _codes(data)
    data = _ex()
    data["dataFlow"]["steps"][0]["focal"] = True
    assert "LR-Y-data-flow-002" in _codes(data)
    data = _ex()
    del data["dataFlow"]["nodes"][5]["focal"]
    _spec, findings = validate(data)
    assert any(f.code == "LR-Y-data-flow-001" and f.severity == "warn" for f in findings)


def test_only_the_focal_handoff_is_labelled() -> None:
    data = _ex()
    data["dataFlow"]["flows"][3]["label"] = "raw files"
    assert "LR-Y-data-flow-007" in _codes(data)
    data = _ex()
    del data["dataFlow"]["flows"][5]["label"]
    assert "LR-Y-data-flow-007" in _codes(data)
    data = _ex()
    data["dataFlow"]["flows"][3]["focal"] = True
    assert "LR-Y-data-flow-007" in _codes(data)  # two focal flows
    data = _ex()
    data["dataFlow"]["flows"][5]["to"] = "findings"
    assert "LR-Y-data-flow-007" in _codes(data)  # does not enter the focal node


def test_unknown_lane_and_shared_cell() -> None:
    data = _ex()
    data["dataFlow"]["nodes"][0]["lane"] = "nobody"
    assert "LR-Y-data-flow-003" in _codes(data)
    data = _ex()
    data["dataFlow"]["lanes"][1]["id"] = "admins"
    assert "LR-Y-data-flow-003" in _codes(data)
    data = _ex()
    data["dataFlow"]["nodes"][7]["lane"] = "scientists"
    assert "LR-Y-data-flow-004" in _codes(data)


def test_backward_and_blocked_flows() -> None:
    data = _ex()
    data["dataFlow"]["flows"].append({"from": "stage", "to": "ingest"})
    assert "LR-Y-data-flow-005" in _codes(data)
    data = _ex()
    data["dataFlow"]["flows"].append({"from": "ingest", "to": "stage"})
    assert "LR-Y-data-flow-006" in _codes(data)  # runs through "raw" in the engineers lane
    data = _ex()
    data["dataFlow"]["flows"].append({"from": "raw", "to": "findings"})
    assert "LR-Y-data-flow-006" in _codes(data)  # horizontal run passes "stage"
    data = _ex()
    data["dataFlow"]["flows"].append({"from": "setup", "to": "ingest"})
    data["dataFlow"]["nodes"][2]["lane"] = "scientists"
    data["dataFlow"]["nodes"].append({"id": "gate", "lane": "engineers", "step": "collect", "title": "Gate"})
    assert "LR-Y-data-flow-006" in _codes(data)  # same-step drop runs through "gate"


def test_payload_mismatch_lane_and_foreign_blocks() -> None:
    data = _ex()
    data["dataFlow"]["nodes"][3]["in"] = "TB"
    _spec, findings = validate(data)
    assert any(f.code == "LR-Y-data-flow-010" and f.severity == "warn" for f in findings)
    data = _ex()
    data["dataFlow"]["lanes"].pop()
    data["dataFlow"]["lanes"].insert(0, {"id": "idle", "label": "Idle", "key": "IDL"})
    data["dataFlow"]["nodes"] = [x for x in data["dataFlow"]["nodes"] if x["lane"] != "consumers"]
    data["dataFlow"]["flows"] = [f for f in data["dataFlow"]["flows"] if f["to"] != "query"]
    _spec, findings = validate(data)
    assert any(f.code == "LR-Y-data-flow-009" and f.severity == "warn" for f in findings)
    data = _ex()
    data["edges"] = [{"from": "setup", "to": "access"}]
    assert "LR-Y-data-flow-008" in _codes(data)


def test_budget_limits_are_schema_errors() -> None:
    data = _ex()
    data["dataFlow"]["lanes"].append({"id": "extra", "label": "Extra", "key": "EXT"})
    spec, findings = validate(data)
    assert spec is None and any(f.pointer == "/dataFlow/lanes" for f in findings)
    data = _ex()
    data["dataFlow"]["steps"] += [{"id": "s6", "label": "Six"}, {"id": "s7", "label": "Seven"}]
    spec, findings = validate(data)
    assert spec is None and any(f.pointer == "/dataFlow/steps" for f in findings)
    data = _ex()
    data["dataFlow"]["flows"][5]["label"] = "anonymised tables"  # > 14 characters
    spec, _ = validate(data)
    assert spec is None


def test_too_wide_fails_instead_of_shrinking() -> None:
    data = _ex()
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_fan_in_queue_pattern() -> None:
    result = _clean(_fan_in())
    root = ET.fromstring(result.xml)
    slots = [u.get("dd-queue") for u in root.iter("UserObject") if u.get("dd-role") == "queue-slot"]
    assert slots == ["empty", "filled", "filled", "filled", "filled"]
    capacity = [u for u in root.iter("UserObject") if u.get("dd-role") == "capacity"]
    assert len(capacity) == 1 and "8/DAY" in (capacity[0].get("label") or "")
    sides = {
        pe.edge.src: pe.dst_port.side for pe in result.page.edges if pe.edge.dst == "desk" and pe.dst_port
    }
    assert sides == {"adhoc": "top", "alert": "left", "feature": "bottom"}
    kinds = {pe.edge.dst: pe.edge.kind for pe in result.page.edges if pe.edge.src == "desk"}
    assert kinds == {"pipeline": "default", "backlog": "return"}


def test_fan_in_queue_primitives() -> None:
    data = _fan_in()
    data["dataFlow"]["flows"] = [f for f in data["dataFlow"]["flows"] if f.get("kind") != "defer"]
    assert "LR-Y-data-flow-012" in _codes(data)  # no deferred outcome
    data = _fan_in()
    flows = data["dataFlow"]["flows"]
    data["dataFlow"]["flows"] = [f for f in flows if f["from"] not in ("adhoc", "feature")]
    assert "LR-Y-data-flow-012" in _codes(data)  # one source
    data = _fan_in()
    del data["dataFlow"]["nodes"][3]["capacity"]
    assert "LR-Y-data-flow-012" in _codes(data)  # no bottleneck
    data = _fan_in()
    data["dataFlow"]["nodes"][3]["queue"]["depth"] = 5
    data["dataFlow"]["nodes"][3]["queue"]["slots"] = 3
    assert "LR-Y-data-flow-014" in _codes(data)


def test_unstructured_to_artifact_pattern() -> None:
    result = _clean(_artifact())
    root = ET.fromstring(result.xml)
    users = list(root.iter("UserObject"))
    refs = [u for u in users if u.get("dd-role") == "provenance"]
    assert len(refs) == 6  # three excerpt lines and three fields
    assert len([u for u in users if u.get("dd-role") == "field-unknown"]) == 1
    assert len([u for u in users if u.get("dd-role") == "excerpt"]) == 4


def test_unstructured_to_artifact_primitives() -> None:
    data = _artifact()
    data["dataFlow"]["nodes"][2]["fields"][2]["value"] = "100k"
    assert "LR-Y-data-flow-013" in _codes(data)  # nothing unknown
    data = _artifact()
    data["dataFlow"]["nodes"][0]["excerpt"][1] = "Mostly EU"
    assert "LR-Y-data-flow-013" in _codes(data)  # no clarifying question
    data = _artifact()
    for f in data["dataFlow"]["nodes"][2]["fields"]:
        f.pop("from", None)
    assert "LR-Y-data-flow-013" in _codes(data)  # no provenance
    data = _artifact()
    data["dataFlow"]["nodes"][1]["focal"] = False
    data["dataFlow"]["nodes"][2]["focal"] = True
    data["dataFlow"]["flows"][0]["focal"] = False
    data["dataFlow"]["flows"][0].pop("label")
    assert "LR-Y-data-flow-013" in _codes(data)  # focal is not the transformation
    data = _artifact()
    data["dataFlow"]["nodes"][2]["fields"][0]["from"] = 4
    data["dataFlow"]["nodes"][0]["excerpt"] = data["dataFlow"]["nodes"][0]["excerpt"][:2]
    assert "LR-Y-data-flow-015" in _codes(data)  # cites a missing line


def test_other_patterns_are_refused() -> None:
    data = _ex()
    data["pattern"] = "stage-slots"
    assert "LR-Y-data-flow-011" in _codes(data)
