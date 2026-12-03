from __future__ import annotations

import copy
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def _base() -> dict[str, Any]:
    return copy.deepcopy(example("gantt"))


def test_example_builds_clean_at_fit() -> None:
    data = _base()
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_bars_follow_the_dates() -> None:
    page = build(_base()).page
    n = page.nodes
    assert n["research"].box.x < n["interviews"].box.x < n["wireframes"].box.x
    # 21 days vs 28 days: widths in proportion (within 4px snapping).
    k = n["research"].box.w / 21
    assert n["prototype"].box.w == pytest.approx(28 * k, abs=4)
    assert all(pn.box.h == 24 for pn in n.values())
    assert [i for i, pn in n.items() if pn.treatment == "focal"] == ["review"]
    assert {x.role for x in page.extras} >= {"phase", "task-name", "gridline", "axis-label", "today"}


def test_one_accent_bar() -> None:
    data = _base()
    data["gantt"]["tasks"][0]["focal"] = True
    assert "LR-Y-gantt-001" in _codes(data)


def test_end_before_start_and_bad_dates() -> None:
    data = _base()
    data["gantt"]["tasks"][0]["end"] = "2026-03-20"
    assert "LR-Y-gantt-002" in _codes(data)
    data = _base()
    data["gantt"]["tasks"][0]["start"] = "2026-04-31"
    assert "LR-Y-gantt-003" in _codes(data)


def test_phase_rules() -> None:
    data = _base()
    data["gantt"]["tasks"][0]["phase"] = "nope"
    assert "LR-Y-gantt-004" in _codes(data)
    data = _base()
    data["gantt"]["tasks"][2]["phase"] = "discovery"
    data["gantt"]["tasks"][4]["phase"] = "discovery"
    assert "LR-Y-gantt-004" in _codes(data)  # discovery resumes after design
    data = _base()
    data["gantt"]["tasks"][0].pop("phase")
    assert "LR-Y-gantt-004" in _codes(data)


def test_dependency_arrows_are_refused() -> None:
    data = _base()
    data["edges"] = [{"id": "d1", "from": "research", "to": "wireframes"}]
    assert "LR-Y-gantt-005" in _codes(data)


def test_today_outside_plot_and_date_in_tag() -> None:
    data = _base()
    data["gantt"]["today"] = "2027-01-01"
    assert "LR-Y-gantt-007" in _codes(data)
    data = _base()
    data["gantt"]["tasks"][4]["tag"] = "Jun 10"
    assert "LR-Y-gantt-008" in _codes(data)


def test_too_many_parallel_tracks_warns() -> None:
    data = _base()
    data["gantt"].pop("phases")
    data["gantt"]["tasks"] = [
        {"id": f"t{i}", "label": f"Track {i}", "start": "2026-04-01", "end": "2026-04-30"} for i in range(6)
    ]
    data["gantt"]["tasks"][0]["focal"] = True
    assert "LR-Y-gantt-006" in _codes(data)


def test_task_budget() -> None:
    data = _base()
    data["gantt"].pop("phases")
    data["gantt"]["tasks"] = [
        {"id": f"t{i}", "label": f"Task {i}", "start": "2026-04-01", "end": "2026-04-10"} for i in range(13)
    ]
    data["gantt"]["tasks"][0]["focal"] = True
    assert "LR-B001" in _codes(data)


def test_too_tall_for_preset_fails() -> None:
    data = _base()
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
