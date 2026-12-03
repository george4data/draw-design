"""Fishbone type module: spine, 60° bones, sub-cause ticks, root-cause accent, checks."""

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


def _ends(u: ET.Element) -> tuple[tuple[float, float], tuple[float, float]]:
    g = u.find("mxCell/mxGeometry")
    assert g is not None
    pts = {p.get("as"): (float(p.get("x", "0")), float(p.get("y", "0"))) for p in g.findall("mxPoint")}
    return pts["sourcePoint"], pts["targetPoint"]


def test_effect_and_bones_become_nodes() -> None:
    spec, _ = validate(example("fishbone"))
    assert spec is not None
    assert [n.role for n in spec.nodes] == ["effect"] + ["category"] * 5
    assert [n.id for n in spec.nodes if n.focal] == ["effect", "data"]  # the 2-accent budget


@pytest.mark.parametrize("size", ["doc-wide", "fit", "print-a3-landscape"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("fishbone"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_six_bones_fit_and_three_causes_each() -> None:
    data = copy.deepcopy(example("fishbone"))
    data["size"] = "fit"
    data["fishbone"]["bones"].append({"id": "vendor", "label": "Vendor", "causes": ["CDN purge lag"]})
    for b in data["fishbone"]["bones"]:
        b["causes"] = (b["causes"] + ["retry storm", "cache cold start"])[:3]
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_bones_are_60_degrees_and_alternate_sides() -> None:
    root = ET.fromstring(build(example("fishbone")).xml)
    users = list(root.iter("UserObject"))
    spine = next(u for u in users if u.get("dd-role") == "spine")
    (_sx, sy), (hx, _hy) = _ends(spine)
    assert "endArrow=block" in (spine.find("mxCell").get("style") or "")  # type: ignore[union-attr]
    bones = [u for u in users if u.get("dd-role") == "bone"]
    assert len(bones) == 5
    sides = []
    for u in bones:
        (ax, ay), (fx, fy) = _ends(u)
        assert ay == sy and ax < hx
        assert math.degrees(math.atan2(abs(fy - ay), ax - fx)) == pytest.approx(60, abs=0.5)
        sides.append(fy < ay)
    assert sides == [True, False, True, False, True]
    focal = next(u for u in bones if u.get("dd-bone") == "data")
    other = next(u for u in bones if u.get("dd-bone") == "deploy")
    assert focal.find("mxCell").get("style") != other.find("mxCell").get("style")  # type: ignore[union-attr]
    ticks = [u for u in users if u.get("dd-role") == "cause-tick"]
    assert len(ticks) == 9
    for u in ticks:
        (x0, y0), (x1, y1) = _ends(u)
        assert y0 == y1 and x0 - x1 == 32


def test_doc_inline_is_over_capacity() -> None:
    data = copy.deepcopy(example("fishbone"))
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


@pytest.mark.parametrize(
    ("patch", "code", "severity"),
    [
        (lambda d: d["fishbone"]["bones"][1].pop("focal"), "LR-Y-fishbone-001", "warn"),
        (lambda d: d["fishbone"]["bones"][0].update(focal=True), "LR-Y-fishbone-001", "error"),
        (lambda d: d["fishbone"]["bones"][0].update(causes=[]), "LR-Y-fishbone-002", "error"),
        (
            lambda d: d["fishbone"]["bones"][0].update(causes=["deploy issue"]),
            "LR-Y-fishbone-003",
            "warn",
        ),
        (lambda d: d.update(nodes=[{"id": "x", "label": "X"}]), "LR-Y-fishbone-004", "error"),
    ],
)
def test_checks(patch: Any, code: str, severity: str) -> None:
    data = copy.deepcopy(example("fishbone"))
    patch(data)
    codes = _codes(data)
    assert codes.get(code) == severity, codes


def test_budget_is_schema_bounded() -> None:
    data = copy.deepcopy(example("fishbone"))
    data["fishbone"]["bones"][0]["causes"] = ["a", "b", "c", "d"]
    assert any(c.startswith("SPEC") for c in _codes(data))
    data = copy.deepcopy(example("fishbone"))
    data["fishbone"]["bones"] += [{"id": f"x{i}", "label": f"X{i}", "causes": ["c"]} for i in range(2)]
    assert any(c.startswith("SPEC") for c in _codes(data))
