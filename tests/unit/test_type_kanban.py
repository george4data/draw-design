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
    return copy.deepcopy(example("kanban"))


def test_example_builds_clean_at_fit() -> None:
    data = _base()
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_cards_are_nodes_with_state_treatments() -> None:
    page = build(_base()).page
    t = {i: pn.treatment for i, pn in page.nodes.items()}
    assert t["ava-118"] == "security" and t["ava-183"] == "optional" and t["ava-090"] == "store"
    assert t["ava-201"] == "backend"
    assert all(pn.box.h == 56 for pn in page.nodes.values())
    chips = {x.id: x for x in page.extras if x.role == "wip-chip"}
    assert chips["col-doing-wip"].user.get("dd-accent") == "1"
    assert "dd-accent" not in chips["col-review-wip"].user
    assert any(x.role == "more-card" and "+2" in x.label for x in page.extras)
    assert any(x.role == "blocked-bar" and x.parent == "ava-118" for x in page.extras)


def test_over_limit_column_is_reported_as_info() -> None:
    _, findings = validate(_base())
    over = [f for f in findings if f.code == "LR-Y-kanban-007"]
    assert len(over) == 1 and over[0].severity == "info"


def test_more_than_four_cards_per_column() -> None:
    data = _base()
    data["kanban"]["columns"][0]["cards"].append({"id": "ava-300", "title": "Extra", "ticket": "AVA-300"})
    data["kanban"]["columns"][0]["cards"].append({"id": "ava-301", "title": "Extra", "ticket": "AVA-301"})
    assert "LR-Y-kanban-001" in _codes(data)


def test_more_than_twelve_cards() -> None:
    data = _base()
    data["kanban"]["columns"].append(
        {
            "id": "archive",
            "label": "Archive",
            "cards": [{"id": f"x-{i}", "title": "Old"} for i in range(2)],
        }
    )
    assert "LR-Y-kanban-002" in _codes(data)


def test_in_process_column_without_limit_warns() -> None:
    data = _base()
    data["kanban"]["columns"][2].pop("limit")
    _, findings = validate(data)
    assert [f.severity for f in findings if f.code == "LR-Y-kanban-003"] == ["warn"]


def test_accent_budget_counts_blocked_cards_and_over_limit_chips() -> None:
    data = _base()
    data["kanban"]["columns"][2]["cards"][0]["state"] = "blocked"
    assert "LR-Y-kanban-004" in _codes(data)


def test_arrows_are_refused() -> None:
    data = _base()
    data["edges"] = [{"id": "e1", "from": "ava-201", "to": "ava-118"}]
    assert "LR-Y-kanban-005" in _codes(data)


def test_narrow_preset_fails_rather_than_shrinking_text() -> None:
    data = _base()
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_rechecks_wip_chip_against_its_count() -> None:
    result = build(_base())
    xml = result.xml.replace('dd-count="2" dd-limit="3"', 'dd-count="5" dd-limit="3"')
    assert xml != result.xml
    codes = [f.code for f in lint_text(xml, result.theme, "<test>")]
    assert "LR-Y-kanban-006" in codes
