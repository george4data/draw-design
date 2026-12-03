"""Axonometric plan: topological paint order, tags, checks, lint re-projection."""

from __future__ import annotations

import copy
import itertools
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.ir import Box
from ddraw.layout.types import _iso
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> set[str]:
    _spec, findings = validate(data)
    return {f.code for f in findings}


def _block(data: dict[str, Any]) -> dict[str, Any]:
    block: dict[str, Any] = data["axonometricPlan"]
    return block


def _campus() -> dict[str, Any]:
    return {
        "ddVersion": 1,
        "type": "axonometric-plan",
        "title": "North campus",
        "description": "A site plan with a road, trees, a warehouse rack row and three buildings.",
        "axonometricPlan": {
            "plate": {"size": [320, 240], "kind": "site"},
            "rooms": [],
            "marks": [
                {"rect": [0, 110, 320, 130], "kind": "road"},
                {"rect": [140, 130, 156, 240], "kind": "path"},
            ],
            "boxes": [
                {
                    "rect": [20, 20, 120, 90],
                    "kind": "building",
                    "h": 48,
                    "id": "labs",
                    "label": "Labs",
                    "sublabel": "phase 1",
                    "focal": True,
                },
                {
                    "rect": [180, 20, 300, 80],
                    "kind": "building",
                    "h": 32,
                    "id": "hall",
                    "label": "Hall",
                    "sublabel": "phase 2",
                },
                {"rect": [190, 150, 300, 220], "kind": "building", "h": 24, "id": "depot", "label": "Depot"},
                {"rect": [30, 150, 110, 166], "kind": "rack"},
                {"rect": [30, 190, 110, 206], "kind": "rack"},
                {"rect": [130, 30, 146, 46], "kind": "tree"},
                {"rect": [130, 70, 146, 86], "kind": "tree"},
            ],
        },
    }


def test_topological_order_beats_x_plus_y_on_long_walls() -> None:
    wall = _iso.Rect(100, 0, 106, 300)
    desk = _iso.Rect(80, 250, 96, 270)  # behind the wall (smaller x) but a larger x + y
    order = _iso.paint_order([(wall, 0, 22), (desk, 0, 10)], _iso.Projection())
    assert order == [1, 0]
    assert sorted([0, 1], key=lambda i: [wall, desk][i].x0 + [wall, desk][i].y0) == [0, 1]  # x + y fails


def test_paint_order_is_back_to_front_for_a_row() -> None:
    row = [(_iso.Rect(x, 0, x + 20, 20), 0.0, 10.0) for x in (60, 0, 30)]
    assert _iso.paint_order(row, _iso.Projection()) == [1, 2, 0]


@pytest.mark.parametrize("size", ["doc-inline", "fit", "doc-wide"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("axonometric-plan"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_campus_with_every_kind_builds_clean() -> None:
    result = build(_campus())
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    root = ET.fromstring(result.xml)
    kinds = {u.get("dd-kind") for u in root.iter("UserObject") if u.get("dd-role") == "silhouette"}
    assert kinds == {"plate", "building", "rack", "tree", "trunk"}
    tags = [u.get("dd-id") for u in root.iter("UserObject") if u.get("dd-role") == "building"]
    assert tags == ["labs", "hall", "depot"]


def test_tags_are_nodes_painted_after_every_box() -> None:
    root = ET.fromstring(build(example("axonometric-plan")).xml)
    objs = list(root.iter("UserObject"))
    last_box = max(i for i, u in enumerate(objs) if u.get("dd-role", "").endswith("-face"))
    tags = [i for i, u in enumerate(objs) if u.get("dd-role") == "room"]
    assert len(tags) == 5 and min(tags) > last_box
    focal = [u.get("dd-id") for u in objs if u.get("dd-focal") == "1"]
    assert focal == ["meeting"]


def test_crowded_tags_move_to_open_floor() -> None:
    data = copy.deepcopy(example("axonometric-plan"))
    rooms = _block(data)["rooms"]
    rooms[3]["tagAt"] = [160, 150]  # lobby, in its far corner
    rooms[4]["tagAt"] = [174, 150]  # booth, right next to it
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    root = ET.fromstring(result.xml)
    boxes = []
    for u in root.iter("UserObject"):
        g = u.find("mxCell/mxGeometry")
        if u.get("dd-role") == "room" and g is not None:
            boxes.append(Box(*(float(g.get(k, "0")) for k in ("x", "y", "width", "height"))))
    assert not any(a.intersects(b) for a, b in itertools.combinations(boxes, 2))


def test_checks() -> None:
    data = copy.deepcopy(example("axonometric-plan"))
    _block(data)["rooms"][0]["focal"] = True
    assert "LR-Y-axonometric-plan-001" in _codes(data)

    data = copy.deepcopy(example("axonometric-plan"))
    _block(data)["boxes"][0]["rect"] = [340, 28, 384, 52]
    assert "LR-Y-axonometric-plan-002" in _codes(data)

    data = copy.deepcopy(example("axonometric-plan"))
    _block(data)["boxes"][0]["rect"] = [0, 0, 40, 30]  # into the corner walls
    assert "LR-Y-axonometric-plan-003" in _codes(data)

    data = copy.deepcopy(example("axonometric-plan"))
    _block(data)["rooms"][0]["tagAt"] = [300, 200]
    assert "LR-Y-axonometric-plan-004" in _codes(data)

    data = copy.deepcopy(example("axonometric-plan"))
    data["edges"] = [{"from": "lobby", "to": "kitchen"}]
    assert "LR-Y-axonometric-plan-005" in _codes(data)

    data = copy.deepcopy(example("axonometric-plan"))
    _block(data)["walls"][0] = [0, 0, 360, 4]
    _spec, findings = validate(data)
    assert any(f.code == "LR-Y-axonometric-plan-006" and f.severity == "warn" for f in findings)

    data = copy.deepcopy(example("axonometric-plan"))
    _block(data)["boxes"][0]["label"] = "Desk"
    assert "LR-Y-axonometric-plan-008" in _codes(data)

    data = copy.deepcopy(example("axonometric-plan"))
    _block(data)["boxes"] += [{"rect": [10 + 4 * i, 200, 12 + 4 * i, 202]} for i in range(30)]
    assert "LR-Y-axonometric-plan-009" in _codes(data)


def test_oversized_plate_is_over_capacity() -> None:
    data = copy.deepcopy(example("axonometric-plan"))
    _block(data)["plate"]["size"] = [1600, 1200]
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_reprojects_boxes() -> None:
    result = build(example("axonometric-plan"))
    root = ET.fromstring(result.xml)
    sil = [u for u in root.iter("UserObject") if u.get("dd-role") == "silhouette"]
    assert sil[0].get("dd-kind") == "plate"
    sil[3].set("dd-z", "40")  # a box that claims to stand higher than it is drawn
    found = {f.code for f in lint_text(ET.tostring(root, encoding="unicode"), result.theme, "<test>")}
    assert "LR-Y-axonometric-plan-007" in found
    clean = {f.code for f in lint_text(result.xml, result.theme, "<test>")}
    assert "LR-Y-axonometric-plan-007" not in clean
