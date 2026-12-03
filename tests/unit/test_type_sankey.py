"""Sankey type: three columns, one scale, ribbons as stencils, conservation and other checks."""

from __future__ import annotations

import base64
import copy
import re
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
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


def _geom(u: ET.Element) -> tuple[float, float, float, float]:
    g = u.find("mxCell/mxGeometry")
    assert g is not None
    return tuple(float(g.get(k, "0")) for k in ("x", "y", "width", "height"))  # type: ignore[return-value]


def test_nodes_carry_column_and_quantity() -> None:
    spec, _ = validate(example("sankey"))
    assert spec is not None
    meta = {n.id: (n.meta["column"], n.meta["value"]) for n in spec.nodes}
    assert meta["ci"] == ("0", "12000")
    assert meta["unit"] == ("1", "5200")
    assert meta["passed"] == ("2", "9400")


@pytest.mark.parametrize("size", ["doc-wide", "doc-inline", "fit", "social-square", "slide-16x9"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("sankey"))
    data["size"] = size
    assert [f.human() for f in build(data).findings if f.severity in ("error", "warn")] == []


def test_one_exact_scale_and_ribbons_with_horizontal_tangents() -> None:
    root = ET.fromstring(build(example("sankey")).xml)
    users = list(root.iter("UserObject"))
    bars = {u.get("dd-id"): _geom(u) for u in users if u.get("dd-role") == "stage"}
    # Grid-friendly data (multiples of 200 min): every bar is exactly value × k, k = 0.02 px/min.
    assert bars["ci"][3] == 240 and bars["unit"][3] == 104 and bars["lint"][3] == 16
    assert bars["passed"][3] == 188 and bars["flaked"][3] == 20 and bars["failed"][3] == 32
    for col in (("ci",), ("unit", "e2e", "build", "lint"), ("flaked", "passed", "failed")):
        assert sum(bars[n][3] for n in col) == 240  # conservation in pixels
    ribbons = [u for u in users if u.get("dd-role") == "ribbon"]
    assert len(ribbons) == 12
    assert all(int(u.get("dd-thickness", "0")) >= 4 for u in ribbons)
    # Accent ribbons are painted after the ordinary ones.
    focal = [i for i, u in enumerate(ribbons) if u.get("dd-focal-flow") == "1"]
    assert focal == [10, 11]
    style = ribbons[0].find("mxCell").get("style") or ""  # type: ignore[union-attr]
    assert style.startswith("shape=stencil(") and "fillOpacity=18" in style


def test_ribbon_controls_sit_on_the_mid_x() -> None:
    """Both control points of each ribbon edge are on the mid x (horizontal tangents at the bars)."""
    root = ET.fromstring(build(example("sankey")).xml)
    for u in root.iter("UserObject"):
        if u.get("dd-role") != "ribbon":
            continue
        style = u.find("mxCell").get("style") or ""  # type: ignore[union-attr]
        packed = re.search(r"shape=stencil\(([^)]*)\)", style)
        assert packed is not None
        raw = zlib.decompress(base64.b64decode(packed.group(1)), -15).decode("ascii")
        shape = ET.fromstring(urllib.parse.unquote(raw))
        w = float(shape.get("w", "0"))
        curves = shape.findall(".//curve")
        assert len(curves) == 2
        for c in curves:
            assert float(c.get("x1", "-1")) == float(c.get("x2", "-2")) == pytest.approx(w / 2, abs=0.01)


def test_exactly_three_columns() -> None:
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["columns"] = ["Budget", "Outcome"]
    assert codes(data)["LR-Y-sankey-001"] == "error"
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["columns"].append("Fourth")
    assert codes(data)["LR-Y-sankey-001"] == "error"
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["nodes"][7]["column"] = 3
    assert codes(data)["LR-Y-sankey-001"] == "error"


def test_conservation() -> None:
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["flows"][5]["value"] = 4000  # unit takes 5,200 but sends 4,800
    assert codes(data)["LR-Y-sankey-002"] == "error"
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["nodes"][0]["value"] = 11000
    assert codes(data)["LR-Y-sankey-002"] == "error"
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["nodes"].append({"id": "skipped", "label": "Skipped", "column": 2})
    assert codes(data)["LR-Y-sankey-002"] == "error"


def test_flow_rules() -> None:
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["flows"][0] = {"from": "ci", "to": "passed", "value": 5200}
    assert codes(data)["LR-Y-sankey-003"] == "error"
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["flows"][0]["value"] = 0
    assert codes(data)["LR-Y-sankey-005"] == "error"
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["flows"].append(dict(data["sankey"]["flows"][11]))
    assert codes(data)["LR-Y-sankey-007"] == "error"


def test_budget_and_focal_path() -> None:
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["nodes"].append({"id": "cancelled", "label": "Cancelled", "column": 2})
    data["sankey"]["flows"].append({"from": "lint", "to": "cancelled", "value": 200})
    assert codes(data)["LR-Y-sankey-004"] == "error"
    data = copy.deepcopy(example("sankey"))
    data["sankey"]["flows"][3]["focal"] = True  # ci → lint: not connected to the flaked path
    assert codes(data)["LR-Y-sankey-006"] == "error"
    data = copy.deepcopy(example("sankey"))
    for f in data["sankey"]["flows"]:
        f.pop("focal", None)
    assert codes(data)["LR-Y-sankey-006"] == "warn"


def test_block_rules() -> None:
    data = copy.deepcopy(example("sankey"))
    del data["sankey"]
    assert "LR-Y-sankey-000" in codes(data)
    data = copy.deepcopy(example("sankey"))
    data["nodes"] = [{"id": "x", "label": "X"}]
    assert "LR-Y-sankey-008" in codes(data)


def test_unfriendly_numbers_round_by_at_most_one_step() -> None:
    data = copy.deepcopy(example("sankey"))
    flows = data["sankey"]["flows"]
    flows[0]["value"], flows[4]["value"], flows[5]["value"] = 5213.7, 813.7, 4400  # unit 5,213.7
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("sankey"))
    data["size"] = "social-og"
    data["subtitle"] = "Per stage, per outcome"
    data["sankey"]["flows"][10]["value"] = 1  # a sliver next to 5,200: thinner than 4px at any scale
    data["sankey"]["flows"][11]["value"] = 799
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_hook_rechecks_columns_and_scale() -> None:
    xml = build(example("sankey")).xml
    bad = re.sub(r'dd-meta-value="9400"', 'dd-meta-value="9000"', xml)
    assert "LR-Y-sankey-002" in {f.code for f in lint_text(bad)}
