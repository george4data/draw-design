"""Wardley map type: value chain checks, straight dependency edges, movement and band lint."""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def codes(data: dict[str, Any]) -> dict[str, str]:
    _, findings = validate(data)
    return {f.code: f.severity for f in findings}


def clean(data: dict[str, Any]) -> list[str]:
    result = build(data)
    return [f.human() for f in result.findings if f.severity in ("error", "warn")]


def test_components_are_nodes_and_needs_are_edges() -> None:
    spec, _ = validate(example("wardley"))
    assert spec is not None
    assert len(spec.nodes) == 8
    assert [n.id for n in spec.nodes if n.focal] == ["agents"]
    assert ("agents", "llm") in {(e.src, e.dst) for e in spec.edges}
    assert len(spec.edges) == 8


@pytest.mark.parametrize("size", ["fit", "doc-wide", "slide-16x9"])
def test_example_builds_clean_at_other_sizes(size: str) -> None:
    data = example("wardley")
    data["size"] = size
    assert clean(data) == []


def test_dependencies_are_straight_undirected_and_attached() -> None:
    root = ET.fromstring(build(example("wardley")).xml)
    edges = [c for c in root.iter("mxCell") if c.get("edge") == "1" and c.get("source")]
    assert len(edges) == 8
    for c in edges:
        style = c.get("style", "")
        assert "edgeStyle=none" in style and "curved=1" in style and "endArrow=none" in style
        assert c.find("mxGeometry/Array") is None  # no waypoints: one straight segment
    moves = [u for u in root.iter("UserObject") if u.get("dd-role") == "movement"]
    assert len(moves) == 1 and moves[0].get("dd-to") == "product"


def test_custom_stage_names_and_two_movements() -> None:
    data = copy.deepcopy(example("wardley"))
    data["wardley"]["stages"] = ["Concept", "Emerging", "Good", "Best"]
    data["wardley"]["components"][4]["movesTo"] = "commodity"
    assert clean(data) == []


def test_movement_budget_and_direction() -> None:
    data = copy.deepcopy(example("wardley"))
    comps = data["wardley"]["components"]
    comps[0]["movesTo"] = "product"
    comps[3]["movesTo"] = "custom"
    assert codes(data)["LR-Y-wardley-001"] == "error"
    data = copy.deepcopy(example("wardley"))
    data["wardley"]["components"][4]["movesTo"] = "custom"
    assert codes(data)["LR-Y-wardley-004"] == "error"


def test_unknown_need_orphan_and_upward_need() -> None:
    data = copy.deepcopy(example("wardley"))
    data["wardley"]["components"][0]["needs"] = ["nope"]
    found = codes(data)
    assert found["LR-Y-wardley-003"] == "error"
    assert found["LR-Y-wardley-005"] == "warn"  # answer is now unlinked
    data = copy.deepcopy(example("wardley"))
    data["wardley"]["components"][6]["needs"] = ["eval"]
    assert codes(data)["LR-Y-wardley-007"] == "warn"


def test_component_and_link_budget() -> None:
    data = copy.deepcopy(example("wardley"))
    comps = data["wardley"]["components"]
    comps += [{"id": f"x{i}", "label": f"X{i}", "stage": "commodity"} for i in range(2)]
    comps[-3]["needs"] = ["x0", "x1"]
    assert codes(data)["LR-Y-wardley-002"] == "error"


def test_nodes_are_not_used_and_block_is_required() -> None:
    data = copy.deepcopy(example("wardley"))
    data["edges"] = [{"from": "answer", "to": "gpu"}]
    assert "LR-Y-wardley-006" in codes(data)
    data = copy.deepcopy(example("wardley"))
    del data["wardley"]
    assert "LR-Y-wardley-000" in codes(data)


def test_crowded_map_is_over_capacity() -> None:
    data = copy.deepcopy(example("wardley"))
    data["size"] = "social-og"
    data["subtitle"] = "A subtitle that takes some vertical room on the page"
    for c in data["wardley"]["components"]:
        c["label"] = (c["label"] + " with a long tail")[:32]
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_catches_a_movement_pointing_back() -> None:
    result = build(example("wardley"))
    xml = re.sub(r'(id="dd-agents-movement"[^>]*?)dd-to="product"', r'\1dd-to="genesis"', result.xml)
    xml = re.sub(r'dd-to="product"([^>]*id="dd-agents-movement")', r'dd-to="genesis"\1', xml)
    assert xml != result.xml
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-wardley-010" in found


def test_lint_catches_a_dot_dragged_out_of_its_band() -> None:
    result = build(example("wardley"))
    xml = re.sub(
        r'(<UserObject[^>]*id="dd-eval"[^>]*>\s*<mxCell[^>]*>\s*<mxGeometry [^>]*x=")([0-9.]+)',
        lambda m: m.group(1) + str(float(m.group(2)) + 400),
        result.xml,
    )
    assert xml != result.xml
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-wardley-011" in found
