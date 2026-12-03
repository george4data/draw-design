"""Heatmap type: grid checks, the single ink ramp, focal cell and the monotone-ramp lint."""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.layout.types.heatmap import cell_id, ramp_alpha
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def codes(data: dict[str, Any]) -> dict[str, str]:
    _, findings = validate(data)
    return {f.code: f.severity for f in findings}


def test_example_cells_are_nodes_with_one_focal() -> None:
    spec, _ = validate(example("heatmap"))
    assert spec is not None
    assert len(spec.nodes) == 30
    assert [n.id for n in spec.nodes if n.focal] == ["payments-s4"]
    assert spec.nodes[0].id == "auth-s1"


def test_cell_ids_are_slugs() -> None:
    assert cell_id("api-gateway", "S1") == "api-gateway-s1"
    assert cell_id("2024", "Q1") == "c-2024-q1"
    assert cell_id("Team A", "Week 3") == "team-a-week-3"


@pytest.mark.parametrize(("v", "a"), [(0, 0.05), (1, 0.10), (4.5, 0.35), (9, 0.70), (100, 0.70)])
def test_ramp_alpha_is_bounded_and_stepped(v: float, a: float) -> None:
    assert ramp_alpha(v, 9) == pytest.approx(a)


def test_ramp_is_monotone() -> None:
    alphas = [ramp_alpha(v, 50) for v in range(51)]
    assert alphas == sorted(alphas)
    assert min(alphas) == 0.05 and max(alphas) == 0.70


def test_builds_clean_at_fit() -> None:
    data = example("heatmap")
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_value_text_flips_to_paper_on_dark_cells() -> None:
    result = build(example("heatmap"))
    root = ET.fromstring(result.xml)
    paper = result.theme.c("paper").lower()
    by_value = {
        (u.get("dd-row"), u.get("dd-col")): u.find("mxCell").get("style", "")  # type: ignore[union-attr]
        for u in root.iter("UserObject")
        if u.get("dd-role") == "cell-value"
    }
    assert f"fontColor={paper}" in by_value[("billing", "S3")]  # 9%: the darkest non-focal cell
    assert f"fontColor={paper}" not in by_value[("notifications", "S1")]  # 1%


def test_shape_and_label_checks() -> None:
    data = copy.deepcopy(example("heatmap"))
    data["heatmap"]["values"][2] = [1, 2, 3]
    assert "LR-Y-heatmap-003" in codes(data)
    data = copy.deepcopy(example("heatmap"))
    data["heatmap"]["rows"][1] = "auth"
    assert "LR-Y-heatmap-004" in codes(data)
    data = copy.deepcopy(example("heatmap"))
    data["heatmap"]["focal"]["col"] = "S9"
    assert codes(data)["LR-Y-heatmap-001"] == "error"
    del data["heatmap"]["focal"]
    assert codes(data)["LR-Y-heatmap-001"] == "warn"


def test_too_many_rows() -> None:
    data = copy.deepcopy(example("heatmap"))
    data["heatmap"]["rows"] += ["r6", "r7", "r8"]
    data["heatmap"]["values"] += [[1, 1, 1, 1, 1, 1]] * 3
    assert codes(data)["LR-Y-heatmap-002"] == "error"


def test_largest_grid_shrinks_cells_not_text_at_doc_inline() -> None:
    data = copy.deepcopy(example("heatmap"))
    data["heatmap"]["rows"] += ["search", "ledger"]
    data["heatmap"]["values"] += [[1] * 6, [2] * 6]
    data["heatmap"]["cols"] = [f"Week {i}" for i in range(1, 9)]
    data["heatmap"]["values"] = [[*row, 1, 2] for row in data["heatmap"]["values"]]
    data["heatmap"]["focal"]["col"] = "Week 4"
    result = build(data)
    assert [f for f in result.findings if f.severity in ("error", "warn")] == []
    cell = result.page.nodes["auth-week-1"].box
    assert 80 <= cell.w < 116 and 40 <= cell.h <= 56


def _swap_fill(xml: str, cid: str, fill: str) -> str:
    return re.sub(
        rf'(<UserObject[^>]*id="dd-{cid}"[^>]*>\s*<mxCell[^>]*fillColor=)([^;]+)',
        lambda m: m.group(1) + fill,
        xml,
    )


def test_lint_catches_a_non_monotone_ramp() -> None:
    result = build(example("heatmap"))
    # notifications × S1 is 1%; paint it as dark as the 9% cell
    xml = _swap_fill(result.xml, "notifications-s1", result.theme.c("ink", 0.70))
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-heatmap-011" in found


def test_lint_catches_an_off_ramp_fill_and_a_second_accent() -> None:
    result = build(example("heatmap"))
    xml = _swap_fill(result.xml, "auth-s1", result.theme.c("ink", 0.90))
    xml = _swap_fill(xml, "auth-s2", result.theme.c("accent", 0.85))
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert {"LR-Y-heatmap-010", "LR-Y-heatmap-012"} <= found
