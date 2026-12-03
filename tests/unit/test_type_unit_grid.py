"""Unit grid: 100 equal units in reading order, one focal unit, printed count and the recount lint."""

from __future__ import annotations

import copy
import re
from typing import Any

import pytest

from ddraw import registry
from ddraw.errors import DDError
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example

NAME = "unit-grid"
P = "LR-Y-unit-grid"


def codes(data: dict[str, Any]) -> dict[str, str]:
    _, findings = validate(data)
    return {f.code: f.severity for f in findings}


def clean(data: dict[str, Any]) -> list[str]:
    return [f.human() for f in build(data).findings if f.severity in ("error", "warn")]


def test_example_is_a_hundred_equal_units_in_reading_order() -> None:
    result = build(example(NAME))
    nodes = result.page.nodes
    assert len(nodes) == 100
    assert {(n.box.w, n.box.h) for n in nodes.values()} == {(20, 20)}
    assert sum(n.node.meta["unit"] == "filled" for n in nodes.values()) == 64
    assert [n.id for n in nodes.values() if n.node.focal] == ["unit-63"]
    # reading order: unit 10 starts the second row, 24px below unit 0
    assert nodes["unit-10"].box.x == nodes["unit-0"].box.x
    assert nodes["unit-10"].box.y == nodes["unit-0"].box.y + 24
    labels = {x.role: x.label for x in result.page.extras if x.role in ("unit-percent", "unit-count")}
    assert labels == {"unit-percent": "64%", "unit-count": "64 complete · 36 remaining"}


@pytest.mark.parametrize("filled", [0, 1, 100])
def test_edge_counts_build_clean(filled: int) -> None:
    data = copy.deepcopy(example(NAME))
    data["unitGrid"]["filled"] = filled
    data["unitGrid"].pop("focal")
    assert clean(data) == []


def test_fit_builds_clean() -> None:
    data = copy.deepcopy(example(NAME))
    data["size"] = "fit"
    assert clean(data) == []


def test_checks() -> None:
    data = copy.deepcopy(example(NAME))
    data["unitGrid"]["focal"] = 64  # the first remaining unit
    assert codes(data)[f"{P}-001"] == "error"

    data = copy.deepcopy(example(NAME))
    data["unitGrid"]["total"] = 120
    assert "SPEC-003" in codes(data)

    data = copy.deepcopy(example(NAME))
    data["nodes"] = [{"id": "x", "label": "X"}]
    assert codes(data)[f"{P}-002"] == "error"

    data = copy.deepcopy(example(NAME))
    del data["unitGrid"]
    assert codes(data)[f"{P}-000"] == "error"


def test_short_preset_is_over_capacity(monkeypatch: pytest.MonkeyPatch) -> None:
    presets = copy.deepcopy(registry.presets())
    presets["presets"]["doc-inline"]["height"] = 400
    monkeypatch.setattr(registry, "presets", lambda: presets)
    with pytest.raises(DDError) as exc:
        build(example(NAME))
    assert exc.value.findings[0].code == "LAYOUT-001"


def _swap_fill(xml: str, cid: str, fill: str) -> str:
    return re.sub(
        rf'(<UserObject[^>]*id="dd-{cid}"[^>]*>\s*<mxCell[^>]*fillColor=)([^;]+)',
        lambda m: m.group(1) + fill,
        xml,
    )


def test_lint_recounts_the_grid() -> None:
    result = build(example(NAME))
    theme = result.theme
    # paint a remaining unit out of reading order: the count and the order both break
    xml = _swap_fill(result.xml, "unit-80", theme.c("ink"))
    found = {f.code for f in lint_text(xml, theme, "<test>")}
    assert {f"{P}-010", f"{P}-013"} <= found
    xml = _swap_fill(result.xml, "unit-1", theme.c("accent"))
    found = {f.code for f in lint_text(xml, theme, "<test>")}
    assert f"{P}-011" in found
    xml = re.sub(
        r'(id="dd-unit-5"[^>]*>\s*<mxCell[^>]*>\s*<mxGeometry[^>]*width=")20', r"\g<1>24", result.xml
    )
    found = {f.code for f in lint_text(xml, theme, "<test>")}
    assert f"{P}-012" in found
