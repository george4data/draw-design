"""Medallion type: tiers as swimlane cards, promotions as curved arcs over the top, checks."""

from __future__ import annotations

import copy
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


def test_tiers_become_nodes_and_promotions_edges() -> None:
    spec, _ = validate(example("medallion"))
    assert spec is not None
    assert [n.role for n in spec.nodes] == ["tier"] * 5
    assert [n.id for n in spec.nodes if n.focal] == ["marts"]
    assert [(e.src, e.dst, e.kind, e.transit) for e in spec.edges] == [
        ("raw", "anon", "default", False),
        ("anon", "staging", "default", False),
        ("staging", "marts", "accent", False),
        ("marts", "archive", "default", True),
    ]


@pytest.mark.parametrize("size", ["doc-wide", "fit", "print-a4-landscape"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("medallion"))
    data["size"] = size
    assert [f.human() for f in build(data).findings if f.severity in ("error", "warn")] == []


def test_cards_are_swimlanes_and_arcs_curve_over_the_top() -> None:
    root = ET.fromstring(build(example("medallion")).xml)
    users = {u.get("dd-id"): u for u in root.iter("UserObject") if u.get("dd-id")}
    cell = users["raw"].find("mxCell")
    assert cell is not None and (cell.get("style") or "").startswith("swimlane;")
    cold = users["archive"].find("mxCell")
    assert cold is not None and "dashed=1" in (cold.get("style") or "")
    for eid in ("promotion-1", "promotion-2", "promotion-3", "promotion-4"):
        e = users[eid].find("mxCell")
        assert e is not None
        style = e.get("style") or ""
        assert "curved=1" in style and "edgeStyle=none" in style and "exitY=0" in style
        pts = e.findall("mxGeometry/Array/mxPoint")
        assert len(pts) == 2 and pts[0].get("y") == pts[1].get("y")  # the arc's top segment
    accent = users["promotion-3"].find("mxCell")
    assert accent is not None and "strokeWidth=1.6" in (accent.get("style") or "")


def test_focal_and_style_rules() -> None:
    data = copy.deepcopy(example("medallion"))
    data["medallion"]["tiers"][1]["focal"] = True
    assert codes(data)["LR-Y-medallion-001"] == "error"
    data = copy.deepcopy(example("medallion"))
    del data["medallion"]["tiers"][3]["focal"]
    assert codes(data)["LR-Y-medallion-001"] == "warn"
    data = copy.deepcopy(example("medallion"))
    data["medallion"]["tiers"][1]["style"] = "cold"
    assert codes(data)["LR-Y-medallion-003"] == "warn"
    data = copy.deepcopy(example("medallion"))
    del data["medallion"]["tiers"][0]["example"]
    assert codes(data)["LR-Y-medallion-005"] == "warn"


def test_promotions_run_left_to_right_between_neighbours() -> None:
    data = copy.deepcopy(example("medallion"))
    data["medallion"]["promotions"][0] = {"from": "raw", "to": "staging", "label": "SKIP"}
    assert codes(data)["LR-Y-medallion-002"] == "error"
    data["medallion"]["promotions"][0] = {"from": "anon", "to": "raw", "label": "BACKFLOW"}
    assert codes(data)["LR-Y-medallion-002"] == "error"
    data["medallion"]["promotions"][0] = {"from": "raw", "to": "nowhere", "label": "LOST"}
    assert codes(data)["LR-Y-medallion-002"] == "error"
    data = copy.deepcopy(example("medallion"))
    data["medallion"]["promotions"].pop()
    assert codes(data)["LR-Y-medallion-006"] == "warn"


def test_block_and_nodes_rules() -> None:
    data = copy.deepcopy(example("medallion"))
    del data["medallion"]
    assert "LR-Y-medallion-000" in codes(data)
    data = copy.deepcopy(example("medallion"))
    data["nodes"] = [{"id": "x", "label": "X"}]
    assert "LR-Y-medallion-004" in codes(data)


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("medallion"))
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
    data = copy.deepcopy(example("medallion"))
    data["medallion"]["tiers"][0]["fields"]["tool"] = "analytics_marts.daily_conversion_rate_by_channel"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_hook_flags_a_promotion_into_a_non_focal_tier_as_accent() -> None:
    xml = build(example("medallion")).xml
    bad = xml.replace('dd-id="promotion-1" dd-kind="default"', 'dd-id="promotion-1" dd-kind="accent"')
    assert bad != xml
    assert "LR-Y-medallion-007" in {f.code for f in lint_text(bad)}
