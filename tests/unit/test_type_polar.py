"""Polar type module: radius-only encoding, label placement, checks and the ray lint."""

from __future__ import annotations

import copy
import math
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> set[str]:
    _spec, findings = validate(data)
    return {f.code for f in findings}


def _users(xml: str, role: str) -> list[ET.Element]:
    return [u for u in ET.fromstring(xml).iter("UserObject") if u.get("dd-role") == role]


def _ends(u: ET.Element) -> tuple[tuple[float, float], tuple[float, float]]:
    g = u.find("mxCell/mxGeometry")
    assert g is not None
    pts = {p.get("as"): (float(p.get("x", "0")), float(p.get("y", "0"))) for p in g.findall("mxPoint")}
    return pts["sourcePoint"], pts["targetPoint"]


def test_categories_become_nodes() -> None:
    spec, _ = validate(example("polar"))
    assert spec is not None
    assert [n.role for n in spec.nodes] == ["category"] * 8
    assert [n.id for n in spec.nodes if n.focal] == ["w12"]


@pytest.mark.parametrize("size", ["doc-inline", "fit", "doc-wide", "social-square", "slide-16x9"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("polar"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_ray_length_encodes_value_and_rings_step_by_a_fifth() -> None:
    xml = build(example("polar")).xml
    rays = _users(xml, "polar-ray")
    assert len(rays) == 8
    for u in rays:
        (x0, y0), (x1, y1) = _ends(u)
        r, v, top = (float(u.get(k, "0")) for k in ("dd-r", "dd-value", "dd-max"))
        assert math.hypot(x1 - x0, y1 - y0) == pytest.approx(r * v / top, abs=0.01)
    rings = sorted(
        float(g.get("width", "0")) / 2
        for u in _users(xml, "polar-ring")
        if (g := u.find("mxCell/mxGeometry")) is not None
    )
    assert len(rings) == 5
    assert rings == pytest.approx([rings[-1] * k / 5 for k in range(1, 6)])
    assert all(r % 4 == 0 for r in rings)
    assert "fillColor=none" in (_users(xml, "polar-ring")[0].find("mxCell").get("style") or "")  # type: ignore[union-attr]


def test_zero_value_draws_no_ray_but_keeps_its_label() -> None:
    data = copy.deepcopy(example("polar"))
    data["polar"]["categories"][1]["value"] = 0
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    assert "ray-w03" not in {u.get("id", "").removeprefix("dd-") for u in _users(result.xml, "polar-ray")}
    values = {u.get("id"): u.get("label") for u in _users(result.xml, "polar-value")}
    assert values["dd-value-w03"] == "0"


def test_labels_sit_outside_the_outer_ring() -> None:
    xml = build(example("polar")).xml
    ring = max(
        (u.find("mxCell/mxGeometry") for u in _users(xml, "polar-ring")),
        key=lambda g: float(g.get("width", "0")),  # type: ignore[union-attr]
    )
    assert ring is not None
    cx = float(ring.get("x", "0")) + float(ring.get("width", "0")) / 2
    cy = float(ring.get("y", "0")) + float(ring.get("height", "0")) / 2
    r = float(ring.get("width", "0")) / 2
    for u in _users(xml, "category"):
        g = u.find("mxCell/mxGeometry")
        assert g is not None
        x, y, w, h = (float(g.get(k, "0")) for k in ("x", "y", "width", "height"))
        nearest = math.hypot(max(x, min(cx, x + w)) - cx, max(y, min(cy, y + h)) - cy)
        assert nearest > r, u.get("dd-id")


@pytest.mark.parametrize(
    ("patch", "code"),
    [
        (lambda d: d["polar"]["scale"].update(min=10), "LR-Y-polar-001"),
        (lambda d: d["polar"]["scale"].update(max=0), "LR-Y-polar-002"),
        (lambda d: d["polar"]["categories"][0].update(value=140), "LR-Y-polar-002"),
        (lambda d: d["polar"]["categories"][0].update(value=-5), "LR-Y-polar-002"),
        (lambda d: d["polar"]["categories"][1].update(label="00–03 "), "LR-Y-polar-003"),
        (lambda d: d["polar"]["categories"][0].update(focal=True), "LR-Y-polar-004"),
        (lambda d: d.update(nodes=[{"id": "x", "label": "X"}]), "LR-Y-polar-005"),
    ],
)
def test_checks(patch: Any, code: str) -> None:
    data = copy.deepcopy(example("polar"))
    patch(data)
    assert code in _codes(data)


def test_category_count_is_schema_bounded() -> None:
    data = copy.deepcopy(example("polar"))
    data["polar"]["categories"] = data["polar"]["categories"][:3]
    assert any(c.startswith("SPEC") for c in _codes(data))


def test_over_capacity_is_a_layout_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from ddraw.layout.types import polar

    monkeypatch.setattr(polar, "R_MIN", 160)  # no shrinking: the full-size chart cannot fit
    data = copy.deepcopy(example("polar"))
    data["size"] = "social-og"
    data["subtitle"] = "Share of the daily peak, by three-hour UTC window"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_catches_a_ray_that_no_longer_encodes_its_value() -> None:
    xml = build(example("polar")).xml
    root = ET.fromstring(xml)
    marker = next(u for u in root.iter("UserObject") if u.get("id") == "dd-marker-w09")
    marker.set("dd-value", "20")
    findings = lint_text(ET.tostring(root, encoding="unicode"))
    assert "LR-Y-polar-006" in {f.code for f in findings}
