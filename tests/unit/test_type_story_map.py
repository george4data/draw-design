from __future__ import annotations

import copy
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def _base() -> dict[str, Any]:
    return copy.deepcopy(example("story-map"))


def _block(data: dict[str, Any]) -> dict[str, Any]:
    blk: dict[str, Any] = data["storyMap"]
    return blk


def test_example_builds_clean_at_fit() -> None:
    data = _base()
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_stories_are_nodes_in_activity_columns_and_slices() -> None:
    page = build(_base()).page
    assert len(page.nodes) == 9
    assert [i for i, pn in page.nodes.items() if pn.node.focal] == ["rpt-114"]
    assert page.nodes["rpt-101"].box.x == page.nodes["rpt-110"].box.x == page.nodes["rpt-120"].box.x
    assert page.nodes["rpt-101"].box.y == page.nodes["rpt-104"].box.y < page.nodes["rpt-110"].box.y
    cut = next(x for x in page.extras if x.role == "release-cut")
    assert page.nodes["rpt-101"].box.bottom < cut.box.cy < page.nodes["rpt-110"].box.y
    assert any(x.role == "risk-tag" and x.parent == "rpt-114" for x in page.extras)
    assert any(x.role == "column-separator" for x in page.extras)


def test_too_many_activities() -> None:
    data = _base()
    for k in ("a", "b"):
        _block(data)["activities"].append({"id": f"extra-{k}", "label": "More"})
    assert "LR-Y-story-map-001" in _codes(data)


def test_too_many_slices() -> None:
    data = _base()
    _block(data)["slices"].append({"id": "someday", "label": "Someday"})
    assert "LR-Y-story-map-002" in _codes(data)


def test_too_many_cards_in_a_slice() -> None:
    data = _base()
    _block(data)["activities"].append({"id": "admin", "label": "Admin"})
    _block(data)["stories"].append(
        {"id": "rpt-105", "title": "Audit log", "activity": "admin", "slice": "mvp"}
    )
    assert "LR-Y-story-map-003" in _codes(data)


def test_unknown_activity() -> None:
    data = _base()
    _block(data)["stories"][0]["activity"] = "nowhere"
    assert "LR-Y-story-map-004" in _codes(data)


def test_one_story_per_cell() -> None:
    data = _base()
    _block(data)["stories"][1]["activity"] = "find"
    assert "LR-Y-story-map-005" in _codes(data)


def test_cut_under_last_slice_cuts_nothing() -> None:
    data = _base()
    _block(data)["cut"] = "later"
    assert "LR-Y-story-map-006" in _codes(data)


def test_one_risky_story() -> None:
    data = _base()
    _block(data)["stories"][0]["risk"] = True
    assert "LR-Y-story-map-007" in _codes(data)


def test_arrows_are_refused() -> None:
    data = _base()
    data["edges"] = [{"from": "rpt-101", "to": "rpt-110"}]
    assert "LR-Y-story-map-008" in _codes(data)


def test_narrow_preset_fails_rather_than_shrinking_text() -> None:
    data = _base()
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_requires_the_release_cut() -> None:
    result = build(_base())
    xml = result.xml.replace('dd-role="release-cut"', 'dd-role="rule"')
    assert xml != result.xml
    codes = [f.code for f in lint_text(xml, result.theme, "<test>")]
    assert "LR-Y-story-map-006" in codes
