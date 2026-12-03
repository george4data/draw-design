"""Bar chart type: spec checks, variants, data marks and the height ∝ value lint."""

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


def grouped() -> dict[str, Any]:
    return {
        "ddVersion": 1,
        "type": "bar",
        "title": "Adoption",
        "description": "Feature adoption in two years, grouped by feature.",
        "bar": {
            "mode": "grouped",
            "series": ["2025", "2026"],
            "unit": "%",
            "bars": [
                {"id": "search", "label": "Search", "values": [42, 71], "focal": True, "focalSeries": 1},
                {"id": "export", "label": "Export", "values": [38, 44]},
                {"id": "alerts", "label": "Alerts", "values": [22, 35]},
                {"id": "api", "label": "API", "values": [12, 0]},
            ],
        },
    }


def stacked() -> dict[str, Any]:
    data = grouped()
    data["bar"]["mode"] = "stacked"
    data["bar"]["series"] = ["Email", "Chat", "Phone"]
    for b, extra in zip(data["bar"]["bars"], (5, 6, 7, 8), strict=True):
        b["values"] = [*b["values"], extra]
    return data


def dumbbell() -> dict[str, Any]:
    data = grouped()
    data["bar"]["mode"] = "dumbbell"
    data["bar"]["order"] = "Sorted by change"
    for b in data["bar"]["bars"]:
        b.pop("focal", None)
        b.pop("focalSeries", None)
    return data


def test_example_nodes_are_categories() -> None:
    spec, _ = validate(example("bar"))
    assert spec is not None
    assert [n.id for n in spec.nodes][:3] == ["s1", "s2", "s3"]
    assert [n.id for n in spec.nodes if n.focal] == ["s5"]
    assert {n.role for n in spec.nodes} == {"category"}


@pytest.mark.parametrize("make", [grouped, stacked, dumbbell])
@pytest.mark.parametrize("size", ["doc-inline", "fit"])
def test_variants_build_clean(make: Any, size: str) -> None:
    data = make()
    data["size"] = size
    assert clean(data) == []


def test_example_builds_clean_at_fit() -> None:
    data = example("bar")
    data["size"] = "fit"
    assert clean(data) == []


def test_marks_carry_data_values() -> None:
    xml = build(example("bar")).xml
    root = ET.fromstring(xml)
    bars = [u for u in root.iter("UserObject") if u.get("dd-role") == "bar"]
    assert len(bars) == 8
    assert {u.get("dd-category"): u.get("dd-value") for u in bars}["S5"] == "110"
    assert all(u.get("dd-mark") == "1" for u in bars)


def test_two_focal_bars_is_an_error_and_none_a_warning() -> None:
    data = copy.deepcopy(example("bar"))
    data["bar"]["bars"][0]["focal"] = True
    assert codes(data)["LR-Y-bar-001"] == "error"
    for b in data["bar"]["bars"]:
        b.pop("focal", None)
    assert codes(data)["LR-Y-bar-001"] == "warn"


def test_more_than_eight_bars() -> None:
    data = copy.deepcopy(example("bar"))
    data["bar"]["bars"].append({"id": "s9", "label": "S9", "value": 90})
    assert codes(data)["LR-Y-bar-002"] == "error"


def test_negative_bars_are_refused() -> None:
    data = copy.deepcopy(example("bar"))
    data["bar"]["bars"][2]["value"] = -4
    assert "LR-Y-bar-004" in codes(data)


def test_series_shape_mismatch() -> None:
    data = grouped()
    data["bar"]["bars"][1]["values"] = [1, 2, 3]
    assert "LR-Y-bar-003" in codes(data)
    data = grouped()
    del data["bar"]["series"]
    assert "LR-Y-bar-003" in codes(data)
    data = copy.deepcopy(example("bar"))
    data["bar"]["bars"][0] = {"id": "s1", "label": "S1", "values": [1, 2]}
    assert "LR-Y-bar-003" in codes(data)


def test_dumbbell_rules() -> None:
    data = dumbbell()
    data["bar"]["bars"][0]["focal"] = True
    assert codes(data)["LR-Y-bar-001"] == "error"
    data = dumbbell()
    del data["bar"]["order"]
    assert codes(data)["LR-Y-bar-005"] == "warn"


def test_focal_series_out_of_range() -> None:
    data = grouped()
    data["bar"]["bars"][0]["focalSeries"] = 2
    assert "LR-Y-bar-007" in codes(data)


def test_nodes_are_not_used() -> None:
    data = copy.deepcopy(example("bar"))
    data["edges"] = [{"from": "s1", "to": "s2"}]
    assert "LR-Y-bar-006" in codes(data)


def test_missing_block() -> None:
    data = copy.deepcopy(example("bar"))
    del data["bar"]
    assert "LR-Y-bar-000" in codes(data)


def test_long_labels_are_over_capacity_not_shrunk() -> None:
    data = copy.deepcopy(example("bar"))
    for b in data["bar"]["bars"]:
        b["label"] = "Quarter of record"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
    data["size"] = "fit"
    assert clean(data) == []


def test_lint_catches_a_bar_resized_by_hand() -> None:
    result = build(example("bar"))
    xml = re.sub(
        r'(<UserObject[^>]*id="dd-s1-bar-1"[^>]*>\s*<mxCell[^>]*>\s*<mxGeometry [^>]*height=")([0-9.]+)',
        lambda m: m.group(1) + str(float(m.group(2)) + 40),
        result.xml,
    )
    assert xml != result.xml
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-bar-010" in found


def test_lint_catches_a_second_accent_bar() -> None:
    result = build(example("bar"))
    accent = result.theme.c("accent", 0.12)
    xml = re.sub(
        r'(<UserObject[^>]*id="dd-s1-bar-1"[^>]*>\s*<mxCell[^>]*fillColor=)([^;]+)',
        lambda m: m.group(1) + accent,
        result.xml,
    )
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-bar-012" in found


def test_bottom_corner_callout_stays_in_the_safe_area() -> None:
    data = copy.deepcopy(example("bar"))
    data["callouts"] = [{"text": "Record high", "target": "s5", "corner": "br"}]
    assert clean(data) == []
    data["legend"] = False
    assert clean(data) == []
