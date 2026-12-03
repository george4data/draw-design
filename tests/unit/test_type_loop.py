"""Loop type module: stations on a ring, ring arcs on one circle, write-back spokes, checks."""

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


def _codes(data: dict[str, Any]) -> dict[str, str]:
    _spec, findings = validate(data)
    return {f.code: f.severity for f in findings}


def _box(u: ET.Element) -> tuple[float, float, float, float]:
    g = u.find("mxCell/mxGeometry")
    assert g is not None
    return tuple(float(g.get(k, "0")) for k in ("x", "y", "width", "height"))  # type: ignore[return-value]


def _stations(n: int) -> list[dict[str, Any]]:
    names = ["Capture", "Research", "Decide", "Act", "Measure", "Learn", "Share", "Plan"]
    return [{"id": f"s{i}", "label": names[i], "sublabel": "one short line"} for i in range(n)]


def _no_write_back(d: dict[str, Any]) -> None:
    for s in d["loop"]["stations"]:
        s.pop("spokeLabel", None)
        s["writeBack"] = False


def test_hub_stations_ring_and_spokes() -> None:
    spec, _ = validate(example("loop"))
    assert spec is not None
    assert [n.role for n in spec.nodes] == ["station"] * 6 + ["hub"]
    ring = [e for e in spec.edges if e.kind == "default"]
    spokes = [e for e in spec.edges if e.kind == "return"]
    assert len(ring) == 6 and len(spokes) == 6
    assert (ring[-1].src, ring[-1].dst) == ("learn", "capture")  # the last station returns to the first
    assert all(e.dst == "memory" for e in spokes)
    assert {e.label for e in spokes} == {"SIGNALS", "OUTCOMES", ""}


@pytest.mark.parametrize("size", ["doc-wide", "fit", "print-a3-landscape", "social-square"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("loop"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


@pytest.mark.parametrize("n", [5, 7, 8])
def test_station_counts_build_clean(n: int) -> None:
    data = copy.deepcopy(example("loop"))
    data["size"] = "fit"
    data["loop"]["stations"] = _stations(n)
    data["loop"]["stations"][0]["spokeLabel"] = "SIGNALS"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_ring_waypoints_lie_on_one_circle_and_spokes_are_dashed() -> None:
    root = ET.fromstring(build(example("loop")).xml)
    users = list(root.iter("UserObject"))
    hub = next(u for u in users if u.get("dd-role") == "hub")
    hx, hy, hw, hh = _box(hub)
    cx, cy = hx + hw / 2, hy + hh / 2
    radii = []
    for u in users:
        if u.get("dd-role") != "edge":
            continue
        style = u.find("mxCell").get("style") or ""  # type: ignore[union-attr]
        assert "curved=1" in style  # documented orthogonal exemption (PRD §12.6)
        if u.get("dd-kind") == "return":
            assert "dashed=1" in style
            continue
        pts = u.findall("mxCell/mxGeometry/Array/mxPoint")
        assert len(pts) >= 3
        radii += [math.hypot(float(p.get("x", "0")) - cx, float(p.get("y", "0")) - cy) for p in pts]
    assert max(radii) - min(radii) < 0.1


def test_doc_inline_is_over_capacity() -> None:
    data = copy.deepcopy(example("loop"))
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


@pytest.mark.parametrize(
    ("patch", "code", "severity"),
    [
        (lambda d: d["loop"]["stations"][0].update(focal=True), "LR-Y-loop-001", "error"),
        (_no_write_back, "LR-Y-loop-002", "error"),
        (lambda d: d["loop"]["stations"][0].update(writeBack=False), "LR-Y-loop-003", "error"),
        (
            lambda d: [s.update(spokeLabel="WRITES") for s in d["loop"]["stations"]],
            "LR-Y-loop-004",
            "warn",
        ),
        (lambda d: d.update(edges=[{"from": "capture", "to": "act"}]), "LR-Y-loop-005", "error"),
    ],
)
def test_checks(patch: Any, code: str, severity: str) -> None:
    data = copy.deepcopy(example("loop"))
    patch(data)
    codes = _codes(data)
    assert codes.get(code) == severity, codes


def test_station_count_is_schema_bounded() -> None:
    data = copy.deepcopy(example("loop"))
    data["loop"]["stations"] = _stations(4)
    assert any(c.startswith("SPEC") for c in _codes(data))
