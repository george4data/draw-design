"""Exploded axonometric: projection maths, gap rule, paint order, checks, lint re-projection."""

from __future__ import annotations

import copy
import itertools
import math
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.layout.types import _iso
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> set[str]:
    _spec, findings = validate(data)
    return {f.code for f in findings}


def _parts(data: dict[str, Any]) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = data["exploded"]["parts"]
    return parts


def _bezier(p0: _iso.Pt, op: _iso.Op, t: float) -> _iso.Pt:
    c1, c2, p3 = op
    u = 1 - t
    return (
        u**3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t**3 * p3[0],
        u**3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t**3 * p3[1],
    )


def test_iso_is_the_2_to_1_dimetric() -> None:
    assert _iso.iso(0, 0, 0) == (0, 0)
    assert _iso.iso(4, 0, 0) == (4, 2)  # x runs right and down
    assert _iso.iso(0, 4, 0) == (-4, 2)  # y runs left and down
    assert _iso.iso(0, 0, 4) == (0, -4)  # z runs straight up
    assert _iso.Projection(100, 50, 0.5)(8, 4, 2) == (102, 52)


def test_rounded_corners_are_circles_and_extremes_are_exact() -> None:
    rect = _iso.Rect(0, 0, 120, 80, 12)
    proj = _iso.Projection()
    samples: list[_iso.Pt] = []
    for chain in _iso.quarters(rect):
        p0 = chain.start
        for op in chain.ops:
            if len(op) == 3:
                for k in range(9):
                    samples.append(_bezier(p0, op, k / 8))
            p0 = op[-1]
    centres = [(12, 68), (108, 68), (108, 12), (12, 12)]
    for x, y in samples:  # every arc sample sits on its corner circle (cubic error < 0.1%)
        assert min(abs(math.hypot(x - cx, y - cy) - 12) for cx, cy in centres) < 0.012
    screen = [proj(x, y, 0) for x, y in samples]
    for side, pick in (("left", min), ("right", max)):
        ex = proj(*rect.extreme(side), 0)[0]
        assert abs(ex - pick(p[0] for p in screen)) < 1e-6
    bottom = proj(*rect.extreme("bottom"), 0)[1]
    assert abs(bottom - max(p[1] for p in screen)) < 1e-6
    # The ellipse of a projected corner: rx = r·√2, ry = r/√2.
    lf, rt = proj(*rect.extreme("left"), 0), proj(*rect.extreme("right"), 0)
    assert lf[0] - proj(0, 80, 0)[0] == pytest.approx(12 * (2 - math.sqrt(2)))
    assert rt[0] - lf[0] == pytest.approx(120 + 80 - 4 * 12 + 2 * 12 * math.sqrt(2))


def test_chain_reversal_round_trips() -> None:
    lb, _, _, _ = _iso.quarters(_iso.Rect(0, 0, 50, 40, 8))
    back = lb.reversed().reversed()
    assert back.start == lb.start and back.ops == lb.ops
    assert lb.reversed().start == lb.end


@pytest.mark.parametrize("size", ["doc-inline", "fit", "doc-wide"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("exploded"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def _silhouettes(xml: str) -> list[ET.Element]:
    root = ET.fromstring(xml)
    return [u for u in root.iter("UserObject") if u.get("dd-role") == "silhouette"]


def test_equal_gaps_and_bottom_to_top_paint_order() -> None:
    sil = _silhouettes(build(example("exploded")).xml)
    order = [u.get("dd-part") for u in sil]
    # Bottom level first; on the shared level the board (further back) paints before the battery.
    assert order == ["housing", "board", "battery", "display"]
    z = {u.get("dd-part"): float(u.get("dd-z", "0")) for u in sil}
    t = {p["id"]: p["t"] for p in _parts(example("exploded"))}
    assert z["housing"] == 0 and z["board"] == z["battery"]
    gap1 = z["board"] - (z["housing"] + t["housing"])
    gap2 = z["display"] - (z["board"] + max(t["board"], t["battery"]))
    assert gap1 == gap2 and gap1 % 4 == 0
    # gap ≥ k · top-face height (spread wide: k = 0.75) and ≥ 3 · thickest solid part.
    assert gap1 >= 0.75 * (140 + 280) / 2 and gap1 >= 3 * 8


def test_leaders_are_horizontal_and_labels_never_overlap() -> None:
    root = ET.fromstring(build(example("exploded")).xml)
    leaders = [u for u in root.iter("UserObject") if u.get("dd-role") == "leader"]
    assert len(leaders) == 4
    for u in leaders:
        pts = [(p.get("x"), p.get("y")) for p in u.iter("mxPoint")]
        assert len({y for _, y in pts}) == 1
    labels = [u for u in root.iter("UserObject") if u.get("dd-role") == "part"]
    boxes = sorted(
        (float(g.get("y", "0")), float(g.get("height", "0")))
        for u in labels
        if (g := u.find("mxCell/mxGeometry")) is not None
    )
    assert all(a[0] + a[1] <= b[0] for a, b in itertools.pairwise(boxes))


def test_parts_become_label_nodes() -> None:
    spec, _ = validate(example("exploded"))
    assert spec is not None
    assert [n.id for n in spec.nodes] == ["housing", "board", "battery", "display"]
    assert [n.id for n in spec.nodes if n.focal] == ["board"]


def test_checks() -> None:
    data = copy.deepcopy(example("exploded"))
    _parts(data)[0]["focal"] = True
    assert "LR-Y-exploded-001" in _codes(data)

    data = copy.deepcopy(example("exploded"))
    _parts(data)[3]["level"] = 4
    assert "LR-Y-exploded-002" in _codes(data)

    data = copy.deepcopy(example("exploded"))
    _parts(data)[2]["rect"] = [10, 100, 130, 268]  # battery runs into the board
    assert "LR-Y-exploded-003" in _codes(data)

    data = copy.deepcopy(example("exploded"))
    _parts(data)[3]["insets"] = [{"rect": [2, 6, 134, 274]}]
    assert "LR-Y-exploded-004" in _codes(data)

    data = copy.deepcopy(example("exploded"))
    data["edges"] = [{"from": "board", "to": "display"}]
    assert "LR-Y-exploded-005" in _codes(data)

    data = copy.deepcopy(example("exploded"))
    _parts(data)[0]["t"] = 6  # too thin for a floor and a cavity
    assert "LR-Y-exploded-006" in _codes(data)


def test_too_tall_is_over_capacity_not_squashed() -> None:
    data = copy.deepcopy(example("exploded"))
    for p in _parts(data):
        p["t"] = 120
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_same_level_label_clash_is_over_capacity() -> None:
    data = copy.deepcopy(example("exploded"))
    parts = _parts(data)
    parts[1]["rect"] = [8, 8, 64, 64]
    parts[1]["insets"] = []
    parts[2]["rect"] = [76, -60, 132, -4]  # same screen height as the board's right extreme
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_reprojects_silhouettes_and_counts_focal() -> None:
    result = build(example("exploded"))
    root = ET.fromstring(result.xml)
    sil = next(u for u in root.iter("UserObject") if u.get("dd-role") == "silhouette")
    geo = sil.find("mxCell/mxGeometry")
    assert geo is not None
    geo.set("x", str(float(geo.get("x", "0")) + 12))
    part = next(u for u in root.iter("UserObject") if u.get("dd-id") == "display")
    part.set("dd-focal", "1")
    found = {f.code for f in lint_text(ET.tostring(root, encoding="unicode"), result.theme, "<test>")}
    assert {"LR-Y-exploded-007", "LR-Y-exploded-001"} <= found
    clean = {f.code for f in lint_text(result.xml, result.theme, "<test>")}
    assert not clean & {"LR-Y-exploded-007", "LR-Y-exploded-001"}
