"""Waterfall type: walk structure, exact conservation, carries and the geometry / arithmetic lint."""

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


def test_example_nodes_are_bars() -> None:
    spec, _ = validate(example("waterfall"))
    assert spec is not None
    assert [n.role for n in spec.nodes] == ["total", "delta", "delta", "delta", "delta", "total"]
    assert [n.id for n in spec.nodes if n.focal] == ["storage"]


@pytest.mark.parametrize("size", ["fit", "doc-wide", "slide-16x9"])
def test_example_builds_clean_at_other_sizes(size: str) -> None:
    data = example("waterfall")
    data["size"] = size
    assert clean(data) == []


def test_bridges_span_their_running_totals_and_carries_transport_them() -> None:
    root = ET.fromstring(build(example("waterfall")).xml)
    bars = {u.get("dd-category"): u for u in root.iter("UserObject") if u.get("dd-role") == "bar"}
    assert (bars["Headcount"].get("dd-from"), bars["Headcount"].get("dd-to")) == ("240", "304")
    assert (bars["Storage tiering"].get("dd-from"), bars["Storage tiering"].get("dd-to")) == ("288", "236")
    carries = [u.get("dd-carry") for u in root.iter("UserObject") if u.get("dd-role") == "carry"]
    assert carries == ["240", "304", "266", "288", "236"]


def test_signed_labels() -> None:
    root = ET.fromstring(build(example("waterfall")).xml)
    values = {
        u.get("id"): u.get("label") for u in root.iter("UserObject") if u.get("dd-role") == "value-label"
    }
    assert values["dd-headcount-value"] == "+64"
    assert values["dd-reserved-value"] == "−38"
    assert values["dd-fy25-value"] == "240"


def test_conservation_is_exact() -> None:
    data = copy.deepcopy(example("waterfall"))
    data["waterfall"]["bars"][-1]["value"] = 237
    assert codes(data)["LR-Y-waterfall-004"] == "error"


def test_decimal_walk_conserves_without_float_noise() -> None:
    data = copy.deepcopy(example("waterfall"))
    bars = data["waterfall"]["bars"]
    bars[0]["value"] = 0.1
    bars[1]["value"] = 0.2
    bars[2]["value"] = -0.05
    bars[3]["value"] = 0.04
    bars[4]["value"] = -0.03
    bars[5]["value"] = 0.26
    assert "LR-Y-waterfall-004" not in codes(data)
    assert clean(data) == []


def test_subtotal_and_negative_running_total() -> None:
    data = copy.deepcopy(example("waterfall"))
    bars = data["waterfall"]["bars"]
    bars.insert(3, {"id": "mid", "label": "H1 total", "kind": "subtotal", "value": 266})
    data["size"] = "doc-wide"
    assert clean(data) == []
    data = copy.deepcopy(example("waterfall"))
    bars = data["waterfall"]["bars"]
    bars[1]["value"] = -300
    bars[-1]["value"] = -128
    assert codes(data)["LR-Y-waterfall-007"] == "error"


def test_walk_structure() -> None:
    data = copy.deepcopy(example("waterfall"))
    data["waterfall"]["bars"][0]["kind"] = "delta"
    assert "LR-Y-waterfall-003" in codes(data)
    data = copy.deepcopy(example("waterfall"))
    data["waterfall"]["bars"][-1].pop("kind")
    assert "LR-Y-waterfall-003" in codes(data)
    data = copy.deepcopy(example("waterfall"))
    bars = data["waterfall"]["bars"]
    bars.insert(2, {"label": "S1", "kind": "subtotal", "value": 304})
    bars.insert(4, {"label": "S2", "kind": "subtotal", "value": 266})
    assert "LR-Y-waterfall-003" in codes(data)


def test_bar_budget_zero_bridge_and_start() -> None:
    data = copy.deepcopy(example("waterfall"))
    bars = data["waterfall"]["bars"]
    for i in range(3):
        bars.insert(1, {"label": f"Extra {i}", "value": 1})
    bars[-1]["value"] = 239
    assert codes(data)["LR-Y-waterfall-002"] == "error"
    data = copy.deepcopy(example("waterfall"))
    data["waterfall"]["bars"][3]["value"] = 0
    data["waterfall"]["bars"][-1]["value"] = 214
    assert "LR-Y-waterfall-005" in codes(data)
    data = copy.deepcopy(example("waterfall"))
    data["waterfall"]["bars"][0]["value"] = 0
    assert "LR-Y-waterfall-007" in codes(data)


def test_focal_rules() -> None:
    data = copy.deepcopy(example("waterfall"))
    data["waterfall"]["bars"][1]["focal"] = True
    assert codes(data)["LR-Y-waterfall-001"] == "error"
    data = copy.deepcopy(example("waterfall"))
    data["waterfall"]["bars"][4].pop("focal")
    data["waterfall"]["bars"][0]["focal"] = True
    assert codes(data)["LR-Y-waterfall-001"] == "error"


def test_nodes_are_not_used_and_block_is_required() -> None:
    data = copy.deepcopy(example("waterfall"))
    data["edges"] = [{"from": "fy25", "to": "fy26"}]
    assert "LR-Y-waterfall-006" in codes(data)
    data = copy.deepcopy(example("waterfall"))
    del data["waterfall"]
    assert "LR-Y-waterfall-000" in codes(data)


def test_long_labels_are_over_capacity_not_shrunk() -> None:
    data = copy.deepcopy(example("waterfall"))
    data["size"] = "social-square"
    for b in data["waterfall"]["bars"]:
        b["label"] = "Reserved instances"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
    data["size"] = "fit"
    assert clean(data) == []


def _shift(xml: str, cid: str, attr: str, dy: float) -> str:
    return re.sub(
        rf'(<UserObject[^>]*id="{cid}"[^>]*>\s*<mxCell[^>]*>\s*<mxGeometry [^>]*{attr}=")([0-9.]+)',
        lambda m: m.group(1) + str(float(m.group(2)) + dy),
        xml,
    )


def test_lint_catches_a_stretched_bridge() -> None:
    result = build(example("waterfall"))
    xml = _shift(result.xml, "dd-headcount-bar", "height", 30)
    assert xml != result.xml
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-waterfall-010" in found


def test_lint_catches_a_carry_at_the_wrong_level() -> None:
    result = build(example("waterfall"))
    xml = _shift(result.xml, "dd-carry-2", "y", -20)
    assert xml != result.xml
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-waterfall-011" in found


def test_lint_rechecks_conservation() -> None:
    result = build(example("waterfall"))
    xml = re.sub(r'(id="dd-headcount-bar"[^>]*?)dd-value="64"', r'\1dd-value="65"', result.xml)
    xml = re.sub(r'dd-value="64"([^>]*id="dd-headcount-bar")', r'dd-value="65"\1', xml)
    assert xml != result.xml
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-waterfall-012" in found
