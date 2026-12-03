"""Pyramid / funnel type module: block expansion, checks, geometry."""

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


def _funnel() -> dict[str, Any]:
    data = copy.deepcopy(example("pyramid"))
    data["pyramid"] = {
        "orientation": "funnel",
        "levels": [
            {"id": "visit", "label": "Visitors", "value": 100},
            {"id": "signup", "label": "Sign-ups", "value": 80},
            {"id": "active", "label": "Activated", "value": 60, "focal": True},
            {"id": "paid", "label": "Paid", "value": 45},
        ],
    }
    return data


def test_levels_become_nodes_with_focal_painted_last() -> None:
    spec, _ = validate(example("pyramid"))
    assert spec is not None
    assert [n.id for n in spec.nodes] == ["book", "guides", "essays", "posts"]
    assert max(spec.nodes, key=lambda n: n.index).id == "book"


@pytest.mark.parametrize("size", ["doc-inline", "fit", "doc-wide"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("pyramid"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_levels_are_trapezoids_tapering_to_a_point() -> None:
    root = ET.fromstring(build(example("pyramid")).xml)
    levels = [u for u in root.iter("UserObject") if u.get("dd-role") == "level"]
    assert len(levels) == 4
    styles = {u.get("dd-id"): u.find("mxCell").get("style", "") for u in levels}  # type: ignore[union-attr]
    assert all("shape=trapezoid" in s for s in styles.values())
    assert "size=0.5;" in styles["book"]  # the apex is a triangle
    width = {u.get("dd-id"): float(u.find("mxCell/mxGeometry").get("width", "0")) for u in levels}  # type: ignore[union-attr]
    assert [width[k] for k in ("book", "guides", "essays", "posts")] == sorted(width.values())


def test_funnel_is_flipped_with_honest_widths() -> None:
    result = build(_funnel())
    assert [f.code for f in result.findings if f.severity in ("error", "warn")] == []
    root = ET.fromstring(result.xml)
    cells = {u.get("dd-id"): u.find("mxCell") for u in root.iter("UserObject") if u.get("dd-role") == "level"}
    assert all("flipV=1" in c.get("style", "") for c in cells.values())  # type: ignore[union-attr]
    w = {k: float(c.find("mxGeometry").get("width", "0")) for k, c in cells.items()}  # type: ignore[union-attr]
    assert w["visit"] > w["signup"] > w["active"] > w["paid"]
    assert abs(w["signup"] / w["visit"] - 0.8) < 0.02


def test_focal_count() -> None:
    data = copy.deepcopy(example("pyramid"))
    data["pyramid"]["levels"][1]["focal"] = True
    assert "LR-Y-pyramid-001" in _codes(data)
    data["pyramid"]["levels"][0]["focal"] = data["pyramid"]["levels"][1]["focal"] = False
    spec, findings = validate(data)
    assert spec is not None
    assert any(f.code == "LR-Y-pyramid-001" and f.severity == "warn" for f in findings)


def test_accent_never_on_the_base() -> None:
    data = copy.deepcopy(example("pyramid"))
    data["pyramid"]["levels"][0]["focal"] = False
    data["pyramid"]["levels"][3]["focal"] = True
    assert "LR-Y-pyramid-002" in _codes(data)
    funnel = _funnel()
    funnel["pyramid"]["levels"][2]["focal"] = False
    funnel["pyramid"]["levels"][0]["focal"] = True
    assert "LR-Y-pyramid-002" in _codes(funnel)


def test_values_rules() -> None:
    data = copy.deepcopy(example("pyramid"))
    data["pyramid"]["levels"][0]["value"] = 1
    assert "LR-Y-pyramid-003" in _codes(data)  # values on a pyramid
    funnel = _funnel()
    del funnel["pyramid"]["levels"][1]["value"]
    assert "LR-Y-pyramid-003" in _codes(funnel)  # partial values
    funnel = _funnel()
    funnel["pyramid"]["levels"][3]["value"] = 70
    assert "LR-Y-pyramid-004" in _codes(funnel)  # a funnel only narrows


def test_few_levels_warn_and_foreign_blocks_error() -> None:
    data = copy.deepcopy(example("pyramid"))
    data["pyramid"]["levels"] = data["pyramid"]["levels"][:3]
    assert "LR-Y-pyramid-005" in _codes(data)
    data = copy.deepcopy(example("pyramid"))
    data["edges"] = [{"from": "book", "to": "guides"}]
    assert "LR-Y-pyramid-006" in _codes(data)


def test_label_that_cannot_fit_fails_instead_of_shrinking() -> None:
    data = _funnel()
    data["pyramid"]["levels"][3]["value"] = 4
    data["pyramid"]["levels"][3]["label"] = "Paying customers now"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
