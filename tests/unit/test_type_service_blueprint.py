from __future__ import annotations

import copy
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example

SLUG = "service-blueprint"


def _codes(data: dict[str, Any]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def _base() -> dict[str, Any]:
    return copy.deepcopy(example(SLUG))


def _stages(data: dict[str, Any]) -> list[dict[str, Any]]:
    stages: list[dict[str, Any]] = data["serviceBlueprint"]["stages"]
    return stages


def test_example_builds_clean_at_fit() -> None:
    data = _base()
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_cells_are_nodes_on_one_stage_grid() -> None:
    page = build(_base()).page
    assert len(page.nodes) == 25
    assert page.nodes["dunning"].treatment == "focal"
    assert page.nodes["signup-backstage"].treatment == "store"
    assert page.nodes["signup-customer"].treatment == "backend"
    xs: dict[str, set[float]] = {pn.node.meta["stage"]: set() for pn in page.nodes.values()}
    for pn in page.nodes.values():
        xs[pn.node.meta["stage"]].add(pn.box.x)
    assert all(len(v) == 1 for v in xs.values())
    vis = next(x for x in page.extras if x.role == "visibility")
    front = max(pn.box.bottom for pn in page.nodes.values() if pn.node.role == "frontstage")
    back = min(pn.box.y for pn in page.nodes.values() if pn.node.role == "backstage")
    assert front <= vis.box.cy <= back


def test_missing_required_layer() -> None:
    data = _base()
    _stages(data)[1].pop("frontstage")
    assert "LR-Y-service-blueprint-001" in _codes(data)


def test_partial_optional_layer() -> None:
    data = _base()
    _stages(data)[0].pop("evidence")
    assert "LR-Y-service-blueprint-002" in _codes(data)


def test_optional_layers_can_be_dropped_entirely() -> None:
    data = _base()
    for s in _stages(data):
        s.pop("evidence")
        s.pop("support")
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    assert {pn.node.role for pn in result.page.nodes.values()} == {"customer", "frontstage", "backstage"}


def test_one_focal_cell() -> None:
    data = _base()
    _stages(data)[0]["customer"] = {"label": "Create account", "focal": True}
    assert "LR-Y-service-blueprint-003" in _codes(data)


def test_arrows_are_refused() -> None:
    data = _base()
    data["edges"] = [{"from": "signup-customer", "to": "signup-frontstage"}]
    assert "LR-Y-service-blueprint-004" in _codes(data)


def test_more_than_six_stages() -> None:
    data = _base()
    for k in ("renew", "churn"):
        _stages(data).append(
            {"id": k, "label": k.title(), "evidence": "—", "customer": "—", "frontstage": "—",
             "backstage": "—", "support": "—"}
        )  # fmt: skip
    assert "LR-Y-service-blueprint-005" in _codes(data)


def test_empty_cell_cannot_be_focal() -> None:
    data = _base()
    _stages(data)[2]["backstage"] = {"label": "—", "focal": True}
    assert "LR-Y-service-blueprint-006" in _codes(data)


def test_narrow_preset_fails_rather_than_shrinking_text() -> None:
    data = _base()
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_rechecks_visibility_line_position() -> None:
    result = build(_base())
    xml = result.xml.replace('dd-role="visibility"', 'dd-role="moved"')
    assert xml != result.xml
    codes = [f.code for f in lint_text(xml, result.theme, "<test>")]
    assert "LR-Y-service-blueprint-007" in codes
