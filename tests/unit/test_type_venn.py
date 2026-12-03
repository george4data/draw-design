"""Venn type module: set and intersection labels, placement, checks."""

from __future__ import annotations

import copy
import math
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


def _geom(u: ET.Element) -> tuple[float, float, float, float]:
    g = u.find("mxCell/mxGeometry")
    assert g is not None
    return tuple(float(g.get(k, "0")) for k in ("x", "y", "width", "height"))  # type: ignore[return-value]


def test_sets_and_intersections_become_nodes() -> None:
    spec, _ = validate(example("venn"))
    assert spec is not None
    assert [n.role for n in spec.nodes] == ["set"] * 3 + ["intersection"] * 4
    assert [n.id for n in spec.nodes if n.focal] == ["shippable"]


@pytest.mark.parametrize("size", ["doc-inline", "fit", "doc-wide"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("venn"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_geometry_labels_outside_circles_and_focal_inside_all() -> None:
    root = ET.fromstring(build(example("venn")).xml)
    users = list(root.iter("UserObject"))
    circles = [_geom(u) for u in users if u.get("dd-role") == "set-circle"]
    assert len(circles) == 3
    assert all(
        "fillOpacity=" in (u.find("mxCell").get("style") or "")
        for u in users
        if u.get("dd-role") == "set-circle"
    )  # type: ignore[union-attr]
    discs = [(x + w / 2, y + h / 2, w / 2) for x, y, w, h in circles]

    def inside(px: float, py: float, d: tuple[float, float, float]) -> bool:
        return math.hypot(px - d[0], py - d[1]) < d[2]

    for u in users:
        if u.get("dd-role") != "set":
            continue
        x, y, w, h = _geom(u)
        corners = [(x, y), (x + w, y), (x, y + h), (x + w, y + h)]
        own = discs[["desirable", "feasible", "viable"].index(u.get("dd-id", ""))]
        assert not any(inside(cx, cy, own) for cx, cy in corners), u.get("dd-id")
    focal = next(u for u in users if u.get("dd-focal") == "1")
    x, y, w, h = _geom(focal)
    assert all(inside(px, py, d) for px, py in ((x, y), (x + w, y + h)) for d in discs)


def test_two_sets_with_weights_and_a_leader() -> None:
    data = copy.deepcopy(example("venn"))
    data["venn"] = {
        "sets": [
            {"id": "a", "label": "Analytics", "weight": 1.4},
            {"id": "b", "label": "Engineering"},
        ],
        "intersections": [
            {
                "id": "ae",
                "sets": ["a", "b"],
                "label": "Analytics eng.",
                "sublabel": "dbt, contracts",
                "focal": True,
            }
        ],
    }
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    root = ET.fromstring(result.xml)
    circles = [_geom(u) for u in root.iter("UserObject") if u.get("dd-role") == "set-circle"]
    assert circles[0][2] > circles[1][2]


def test_checks() -> None:
    data = copy.deepcopy(example("venn"))
    data["venn"]["intersections"][1]["focal"] = True
    assert "LR-Y-venn-001" in _codes(data)
    data = copy.deepcopy(example("venn"))
    data["venn"]["intersections"][1]["sets"] = ["desirable", "nope"]
    assert "LR-Y-venn-002" in _codes(data)
    data = copy.deepcopy(example("venn"))
    data["venn"]["intersections"][1]["sets"] = ["feasible", "desirable"]
    data["venn"]["intersections"][3]["sets"] = ["desirable", "feasible"]
    assert "LR-Y-venn-003" in _codes(data)
    data = copy.deepcopy(example("venn"))
    data["venn"]["sets"][0]["weight"] = 0
    assert "LR-Y-venn-004" in _codes(data)
    data = copy.deepcopy(example("venn"))
    data["nodes"] = [{"id": "x", "label": "X"}]
    assert "LR-Y-venn-005" in _codes(data)


def test_four_sets_are_a_schema_error() -> None:
    data = copy.deepcopy(example("venn"))
    data["venn"]["sets"].append({"id": "fourth", "label": "Fourth"})
    spec, findings = validate(data)
    assert spec is None
    assert any(f.pointer == "/venn/sets" for f in findings)


def test_too_small_area_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("venn"))
    data["size"] = "social-og"
    data["venn"]["sets"][0]["label"] = "Desirable to buyers"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
