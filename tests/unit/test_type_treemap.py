"""Treemap: squarified layout, honest snapped areas, label tiers, checks and the area lint."""

from __future__ import annotations

import copy
import re
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.layout.types.treemap import _errors, fmt_share, ramp_alpha, snap, squarify
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example

NAME = "treemap"
P = "LR-Y-treemap"


def codes(data: dict[str, Any]) -> dict[str, str]:
    _, findings = validate(data)
    return {f.code: f.severity for f in findings}


def test_squarify_tiles_the_rectangle_in_input_order() -> None:
    areas = [6.0, 6.0, 4.0, 3.0, 2.0, 2.0, 1.0]  # Bruls et al.'s worked example on a 6 × 4 box
    rects = squarify(areas, 0, 0, 6, 4)
    got = [(x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in rects]
    assert got == pytest.approx(areas)
    assert rects[0] == pytest.approx((0, 0, 3, 2))  # the first two share the left column
    assert rects[1] == pytest.approx((0, 2, 3, 4))
    worst = max(max(x1 - x0, y1 - y0) / min(x1 - x0, y1 - y0) for x0, y0, x1, y1 in rects)
    assert worst < 3  # squarified, not stripes


def test_snap_keeps_the_grid_and_the_areas_honest() -> None:
    shares = [0.59, 0.18, 0.09, 0.08, 0.05, 0.01]
    w, h = 884.0, 388.0
    rects = squarify([s * w * h for s in shares], 40, 120, 40 + w, 120 + h)
    boxes = snap(rects, shares)
    assert boxes is not None
    for b in boxes:
        assert all(v % 4 == 0 for v in (b.x, b.y, b.w, b.h))
    assert max(_errors(boxes, shares)) < 0.05


def test_example_areas_within_three_percent_and_one_accent() -> None:
    result = build(example(NAME))
    nodes = list(result.page.nodes.values())
    errs = _errors([n.box for n in nodes], [float(n.node.meta["share"]) / 100 for n in nodes])
    assert max(errs) < 0.03
    assert [n.id for n in nodes if n.node.focal] == ["asia"]


def test_tiers_sliver_gets_a_disc_and_a_legend_entry() -> None:
    result = build(example(NAME))
    roles = {x.id: x.role for x in result.page.extras}
    assert roles.get("asia-name") == "part-name" and roles.get("asia-value") == "part-value"
    assert roles.get("oceania-info") == "info-mark"
    assert "oceania-name" not in roles
    legend = " ".join(item.entry.label for item in result.page.legend)
    assert "Oceania" in legend and "too small to label" in legend
    assert "stronger contrast is larger" in legend


def test_shares_and_ramp() -> None:
    assert fmt_share(0.5912) == "59%"
    assert fmt_share(0.00617) == "0.6%"
    alphas = [ramp_alpha(r) for r in range(10)]
    assert alphas == sorted(alphas, reverse=True) and alphas[0] <= 0.16


def test_rounded_parts_are_disclosed() -> None:
    data = copy.deepcopy(example(NAME))
    data["treemap"]["total"] = 8.09  # parts sum to 8.10: within display rounding
    assert codes(data).get(f"{P}-003") is None
    legend_note = build(data).page.legend_note
    assert legend_note is not None
    note = legend_note.text
    assert "parts rounded, may not sum" in note and "8.09B total" in note


def test_fit_builds_clean() -> None:
    data = copy.deepcopy(example(NAME))
    data["size"] = "fit"
    assert [f.human() for f in build(data).findings if f.severity in ("error", "warn")] == []


def test_checks() -> None:
    data = copy.deepcopy(example(NAME))
    data["treemap"]["items"] += [{"label": f"Part {i}", "value": 0.01} for i in range(3)]
    assert codes(data)[f"{P}-002"] == "error"

    data = copy.deepcopy(example(NAME))
    data["treemap"]["items"] = data["treemap"]["items"][:3]
    assert codes(data)[f"{P}-002"] == "warn"

    data = copy.deepcopy(example(NAME))
    data["treemap"]["items"][1]["focal"] = True
    assert codes(data)[f"{P}-001"] == "error"

    data = copy.deepcopy(example(NAME))
    data["treemap"]["items"][5]["value"] = 0
    assert codes(data)[f"{P}-006"] == "error"

    data = copy.deepcopy(example(NAME))
    data["treemap"]["total"] = 9.5
    assert codes(data)[f"{P}-003"] == "error"

    data = copy.deepcopy(example(NAME))
    data["treemap"]["items"][2]["label"] = "africa"
    assert codes(data)[f"{P}-004"] == "error"

    data = copy.deepcopy(example(NAME))
    data["nodes"] = [{"id": "x", "label": "X"}]
    assert codes(data)[f"{P}-005"] == "error"

    data = copy.deepcopy(example(NAME))
    del data["treemap"]
    assert codes(data)[f"{P}-000"] == "error"


def test_an_undrawable_part_is_over_capacity() -> None:
    data = copy.deepcopy(example(NAME))
    data["treemap"]["items"][5]["value"] = 0.00001
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_catches_a_resized_cell_and_a_broken_ramp() -> None:
    result = build(example(NAME))
    theme = result.theme
    w = int(result.page.nodes["oceania"].box.w)
    xml = re.sub(
        rf'(id="dd-oceania"[^>]*>\s*<mxCell[^>]*>\s*<mxGeometry[^>]*width="){w}"',
        rf'\g<1>{2 * w}"',
        result.xml,
    )
    assert xml != result.xml
    found = {f.code for f in lint_text(xml, theme, "<test>")}
    assert f"{P}-010" in found
    xml = re.sub(
        r'(<UserObject[^>]*id="dd-africa"[^>]*>\s*<mxCell[^>]*fillColor=)([^;]+)',
        lambda m: m.group(1) + theme.c("ink", 0.02),
        result.xml,
    )
    found = {f.code for f in lint_text(xml, theme, "<test>")}
    assert f"{P}-012" in found
