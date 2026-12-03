"""Radar type: axis-label nodes, stencil series polygons, focal dots, checks."""

from __future__ import annotations

import copy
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


def test_axes_become_nodes() -> None:
    spec, _ = validate(example("radar"))
    assert spec is not None
    assert [n.id for n in spec.nodes] == [f"axis-{i}" for i in range(1, 6)]
    assert {n.role for n in spec.nodes} == {"axis"}


@pytest.mark.parametrize("size", ["doc-inline", "fit", "doc-wide", "social-square", "slide-16x9"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("radar"))
    data["size"] = size
    assert [f.human() for f in build(data).findings if f.severity in ("error", "warn")] == []


def test_series_are_stencils_with_translucent_fill_and_focal_dots() -> None:
    root = ET.fromstring(build(example("radar")).xml)
    users = list(root.iter("UserObject"))
    series = [u for u in users if u.get("dd-role") == "series"]
    assert len(series) == 4
    for u in series:
        style = u.find("mxCell").get("style") or ""  # type: ignore[union-attr]
        assert style.startswith("shape=stencil(") and "fillOpacity=18" in style
    # Focal series is painted last, with 1.8px and one dot per axis.
    assert series[-1].get("dd-focal-series") == "1"
    assert "strokeWidth=1.8" in (series[-1].find("mxCell").get("style") or "")  # type: ignore[union-attr]
    dots = [u for u in users if u.get("dd-role") == "dot"]
    assert len(dots) == 5 and {d.get("dd-series") for d in dots} == {"MinIO · recommended"}
    rings = [u for u in users if u.get("dd-role") == "gridline"]
    assert len(rings) == 5


def test_focal_rule() -> None:
    data = copy.deepcopy(example("radar"))
    data["radar"]["series"][1]["focal"] = True
    assert codes(data)["LR-Y-radar-001"] == "error"
    data = copy.deepcopy(example("radar"))
    del data["radar"]["series"][0]["focal"]
    assert codes(data)["LR-Y-radar-001"] == "warn"


def test_values_must_match_axes_and_scale() -> None:
    data = copy.deepcopy(example("radar"))
    data["radar"]["series"][1]["values"] = [1, 2, 3]
    assert codes(data)["LR-Y-radar-002"] == "error"
    data = copy.deepcopy(example("radar"))
    data["radar"]["series"][1]["values"][0] = 12
    assert codes(data)["LR-Y-radar-003"] == "error"
    data["radar"]["series"][1]["values"][0] = -1
    assert codes(data)["LR-Y-radar-003"] == "error"


def test_budgets_for_axes_and_series() -> None:
    data = copy.deepcopy(example("radar"))
    data["radar"]["axes"].append("Cost")
    for s in data["radar"]["series"]:
        s["values"].append(5)
    assert codes(data)["LR-Y-radar-004"] == "error"
    data = copy.deepcopy(example("radar"))
    extra = [{"id": f"x{i}", "label": f"X{i}", "values": [5] * 5} for i in range(2)]
    data["radar"]["series"] += extra
    assert codes(data)["LR-Y-radar-005"] == "error"
    data = copy.deepcopy(example("radar"))
    data["radar"]["series"] = data["radar"]["series"][:2]
    assert codes(data)["LR-Y-radar-005"] == "warn"


def test_block_and_nodes_rules() -> None:
    data = copy.deepcopy(example("radar"))
    del data["radar"]
    assert "LR-Y-radar-000" in codes(data)
    data = copy.deepcopy(example("radar"))
    data["edges"] = [{"from": "a", "to": "b"}]
    assert "LR-Y-radar-006" in codes(data)


def test_over_capacity_fails_instead_of_shrinking(monkeypatch: pytest.MonkeyPatch) -> None:
    from ddraw.layout.types import radar

    # The radius only shrinks down to R_MIN; past that the build fails, it never shrinks text.
    monkeypatch.setattr(radar, "R_MIN", 240)
    with pytest.raises(DDError) as exc:
        build(example("radar"))
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_hook_flags_dots_off_the_focal_series() -> None:
    xml = build(example("radar")).xml
    bad = xml.replace(
        'dd-series="MinIO · recommended" dd-value="9" dd-category="Small-file handling"',
        'dd-series="Ceph" dd-value="9" dd-category="Small-file handling"',
    )
    assert bad != xml
    assert "LR-Y-radar-007" in {f.code for f in lint_text(bad)}
