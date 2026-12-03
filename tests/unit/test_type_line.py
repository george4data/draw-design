"""Line chart type: spec checks, gaps, end labels, data marks and the one-value-scale lint."""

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


def test_example_nodes_are_series() -> None:
    spec, _ = validate(example("line"))
    assert spec is not None
    assert [n.id for n in spec.nodes] == ["organic", "direct", "referral"]
    assert [n.id for n in spec.nodes if n.focal] == ["organic"]
    assert {n.role for n in spec.nodes} == {"series"}


@pytest.mark.parametrize("size", ["fit", "doc-wide", "slide-4x3"])
def test_example_builds_clean_at_other_sizes(size: str) -> None:
    data = example("line")
    data["size"] = size
    assert clean(data) == []


def test_focal_series_has_dots_and_others_do_not() -> None:
    root = ET.fromstring(build(example("line")).xml)
    dots = [u for u in root.iter("UserObject") if u.get("dd-role") == "dot"]
    assert len(dots) == 8
    assert {u.get("dd-series") for u in dots} == {"Organic"}
    assert {u.get("dd-category"): u.get("dd-value") for u in dots}["W8"] == "210"
    lines = [u for u in root.iter("UserObject") if u.get("dd-role") == "series-line"]
    assert len(lines) == 3
    assert all(u.get("dd-deco") == "1" for u in lines)


def test_gap_splits_the_line_and_builds_clean() -> None:
    data = copy.deepcopy(example("line"))
    data["line"]["area"] = False
    data["line"]["series"][1]["values"][3] = None
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    root = ET.fromstring(result.xml)
    ids = {u.get("id") for u in root.iter("UserObject") if u.get("dd-role") == "series-line"}
    assert {"dd-direct-line-1", "dd-direct-line-2"} <= ids


def test_negative_values_cross_zero() -> None:
    data = copy.deepcopy(example("line"))
    data["line"]["area"] = False
    data["line"]["series"][2]["values"] = [-20, -5, 10, 25, 5, -10, 15, 30]
    assert clean(data) == []


def test_two_focal_series_is_an_error_and_none_a_warning() -> None:
    data = copy.deepcopy(example("line"))
    data["line"]["series"][1]["focal"] = True
    assert codes(data)["LR-Y-line-001"] == "error"
    data = copy.deepcopy(example("line"))
    data["line"]["area"] = False
    data["line"]["series"][0].pop("focal")
    assert codes(data)["LR-Y-line-001"] == "warn"


def test_point_and_series_budget() -> None:
    data = copy.deepcopy(example("line"))
    data["line"]["x"] += [f"W{i}" for i in range(9, 14)]
    for s in data["line"]["series"]:
        s["values"] += [100] * 5
    assert codes(data)["LR-Y-line-002"] == "error"
    data = copy.deepcopy(example("line"))
    data["line"]["series"] += [{"name": f"S{i}", "values": [1] * 8} for i in range(3)]
    assert codes(data)["LR-Y-line-002"] == "error"
    data = copy.deepcopy(example("line"))
    data["line"]["x"] = data["line"]["x"][:3]
    for s in data["line"]["series"]:
        s["values"] = s["values"][:3]
    assert codes(data)["LR-Y-line-002"] == "warn"


def test_value_count_mismatch() -> None:
    data = copy.deepcopy(example("line"))
    data["line"]["series"][2]["values"].pop()
    assert codes(data)["LR-Y-line-003"] == "error"


def test_area_needs_a_clean_focal_series() -> None:
    data = copy.deepcopy(example("line"))
    data["line"]["series"][0]["values"][2] = -4
    assert "LR-Y-line-005" in codes(data)
    data = copy.deepcopy(example("line"))
    data["line"]["series"][0]["values"][2] = None
    assert "LR-Y-line-005" in codes(data)


def test_nodes_are_not_used_and_block_is_required() -> None:
    data = copy.deepcopy(example("line"))
    data["nodes"] = [{"id": "a", "label": "A"}]
    assert "LR-Y-line-006" in codes(data)
    data = copy.deepcopy(example("line"))
    del data["line"]
    assert "LR-Y-line-000" in codes(data)


def test_too_many_points_for_the_width_is_over_capacity() -> None:
    data = copy.deepcopy(example("line"))
    data["size"] = "social-square"
    data["line"]["x"] = [f"Sprint {i}" for i in range(1, 13)]
    for s in data["line"]["series"]:
        s["values"] = (s["values"] + s["values"])[:12]
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
    data["size"] = "fit"
    assert clean(data) == []


def test_end_labels_never_overlap() -> None:
    data = copy.deepcopy(example("line"))
    data["line"]["series"][1]["values"][-1] = 75  # ends on the same value as referral
    result = build(data)
    boxes = [pn.box for pn in result.page.nodes.values()]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            assert not a.intersects(b)


def test_lint_catches_a_moved_dot() -> None:
    result = build(example("line"))
    xml = re.sub(
        r'(<UserObject[^>]*id="dd-organic-dot-4"[^>]*>\s*<mxCell[^>]*>\s*<mxGeometry [^>]*y=")([0-9.]+)',
        lambda m: m.group(1) + str(float(m.group(2)) - 30),
        result.xml,
    )
    assert xml != result.xml
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-line-010" in found
