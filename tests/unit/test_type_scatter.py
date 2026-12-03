"""Scatter plot type: spec checks, labelled points as nodes, trend honesty and the scale lint."""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.layout.types import scatter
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


def test_only_printed_points_are_nodes() -> None:
    spec, _ = validate(example("scatter"))
    assert spec is not None
    assert [n.id for n in spec.nodes] == ["platform"]
    assert spec.nodes[0].focal


def test_every_point_is_a_dot_with_its_data() -> None:
    root = ET.fromstring(build(example("scatter")).xml)
    dots = [u for u in root.iter("UserObject") if u.get("dd-role") == "dot"]
    assert len(dots) == 12
    platform = next(u for u in dots if u.get("dd-category") == "Platform")
    assert (platform.get("dd-x"), platform.get("dd-y")) == ("18", "3")
    assert all(u.get("dd-mark") == "1" for u in dots)


@pytest.mark.parametrize("size", ["fit", "doc-wide", "slide-4x3"])
def test_example_builds_clean_at_other_sizes(size: str) -> None:
    data = example("scatter")
    data["size"] = size
    assert clean(data) == []


def test_annotated_points_and_callout() -> None:
    data = copy.deepcopy(example("scatter"))
    data["scatter"]["points"][0]["annotate"] = True
    data["scatter"]["points"][6]["annotate"] = True
    data["callouts"] = [{"text": "Fastest team", "target": "platform", "corner": "tr"}]
    assert clean(data) == []


def test_without_zero_the_domain_hugs_the_data() -> None:
    data = copy.deepcopy(example("scatter"))
    data["scatter"]["zero"] = False
    for p in data["scatter"]["points"]:
        p["x"] += 100
    data["scatter"]["corners"] = {}
    assert clean(data) == []


def test_focal_and_label_budget() -> None:
    data = copy.deepcopy(example("scatter"))
    data["scatter"]["points"][0]["focal"] = True
    assert codes(data)["LR-Y-scatter-001"] == "error"
    data = copy.deepcopy(example("scatter"))
    data["scatter"]["points"][10].pop("focal")
    assert codes(data)["LR-Y-scatter-001"] == "warn"
    data = copy.deepcopy(example("scatter"))
    for p in data["scatter"]["points"][:3]:
        p["annotate"] = True
    assert codes(data)["LR-Y-scatter-003"] == "error"


def test_point_budget() -> None:
    data = copy.deepcopy(example("scatter"))
    data["scatter"]["points"] += [{"label": f"T{i}", "x": i % 20, "y": 20 - i % 20} for i in range(20)]
    assert codes(data)["LR-Y-scatter-002"] == "error"
    data = copy.deepcopy(example("scatter"))
    data["scatter"]["points"] = data["scatter"]["points"][8:]
    assert codes(data)["LR-Y-scatter-002"] == "warn"


def test_trend_on_weak_correlation_is_refused() -> None:
    data = copy.deepcopy(example("scatter"))
    ys = [5, 18, 3, 12, 7, 16, 2, 14, 9, 4, 11, 6]
    for p, y in zip(data["scatter"]["points"], ys, strict=True):
        p["y"] = y
    assert "LR-Y-scatter-004" in codes(data)
    del data["scatter"]["trend"]
    assert "LR-Y-scatter-004" not in codes(data)


def test_least_squares() -> None:
    a, b = scatter.least_squares([0, 1, 2, 3], [1, 3, 5, 7])
    assert (a, b) == (1.0, 2.0)
    assert scatter.pearson([0, 1, 2, 3], [1, 3, 5, 7]) == pytest.approx(1.0)


def test_nodes_are_not_used_and_block_is_required() -> None:
    data = copy.deepcopy(example("scatter"))
    data["edges"] = [{"from": "a", "to": "b"}]
    assert "LR-Y-scatter-006" in codes(data)
    data = copy.deepcopy(example("scatter"))
    del data["scatter"]
    assert "LR-Y-scatter-000" in codes(data)


def test_crowded_label_is_over_capacity() -> None:
    data = copy.deepcopy(example("scatter"))
    data["scatter"]["trend"] = False
    data["scatter"]["corners"] = {}
    pts = data["scatter"]["points"]
    focal = next(p for p in pts if p.get("focal"))
    focal["label"] = "Platform engineering"
    # Surround the focal point on every side.
    pts[:8] = [
        {"label": f"N{i}", "x": 18 + dx, "y": 3 + dy}
        for i, (dx, dy) in enumerate(
            [(-0.6, 0), (0.6, 0), (0, 0.5), (0, -0.5), (-0.6, 0.5), (0.6, 0.5), (-0.6, -0.5), (0.6, -0.5)]
        )
    ]
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_catches_a_moved_dot() -> None:
    result = build(example("scatter"))
    xml = re.sub(
        r'(<UserObject[^>]*id="dd-billing-dot"[^>]*>\s*<mxCell[^>]*>\s*<mxGeometry [^>]*x=")([0-9.]+)',
        lambda m: m.group(1) + str(float(m.group(2)) + 40),
        result.xml,
    )
    assert xml != result.xml
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-scatter-010" in found
