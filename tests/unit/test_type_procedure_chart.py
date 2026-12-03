from __future__ import annotations

import copy
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.layout.types import procedure_chart as pc
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def _base() -> dict[str, Any]:
    return copy.deepcopy(example("procedure-chart"))


def _step(data: dict[str, Any], n: int) -> dict[str, Any]:
    step: dict[str, Any] = data["procedureChart"]["steps"][n - 1]
    return step


def test_example_builds_clean() -> None:
    result = build(_base())
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_rows_lanes_and_connectors() -> None:
    page = build(_base()).page
    n = page.nodes
    # Every activity of one step shares the row's centre line.
    assert n["exp-001-01"].box.cy == n["exp-001-02"].box.cy
    # Two artifacts in the finance column keep separate lanes.
    assert n["exp-001-11"].box.cx != n["exp-001-12"].box.cx
    assert n["exp-001-11"].box.cx == n["exp-001-14"].box.cx
    kinds = {pe.edge.id.split("-")[0] for pe in page.edges}
    assert kinds == {"flow", "handoff", "takeoff"}
    handoff = next(pe for pe in page.edges if pe.edge.id == "handoff-exp-h1")
    assert (handoff.edge.src, handoff.edge.dst) == ("exp-001-04", "exp-001-05")
    assert ("endArrow", "block") in handoff.style_overrides
    flow = next(pe for pe in page.edges if pe.edge.id.startswith("flow-"))
    assert ("endArrow", "none") in flow.style_overrides and len(flow.path) == 2
    labels = {x.label for x in page.extras}
    assert "EXP-H1 Requester → Approver" in labels
    assert "EXP-001 · charted 2026-11-27 · analyst J. Doe · charted time 1 d 32 min" in labels
    assert not any("decision" in str(x.user.get("dd-proc-legend", "")) for x in page.extras)


def test_minutes_text() -> None:
    assert pc.minutes_text(0) == "0 min"
    assert pc.minutes_text(15) == "15 min"
    assert pc.minutes_text(90) == "1 h 30 min"
    assert pc.minutes_text(1472) == "1 d 32 min"


def test_one_focal_activity() -> None:
    data = _base()
    _step(data, 1)["paperwork"][0]["focal"] = True
    assert "LR-Y-procedure-chart-001" in _codes(data)


def test_unknown_references() -> None:
    data = _base()
    _step(data, 1)["paperwork"][0]["column"] = "nope"
    assert "LR-Y-procedure-chart-002" in _codes(data)
    data = _base()
    _step(data, 1)["personnel"]["role"] = "nope"
    assert "LR-Y-procedure-chart-002" in _codes(data)


def test_column_change_needs_a_move() -> None:
    data = _base()
    _step(data, 2)["paperwork"][0]["symbol"] = "operation"
    _step(data, 2)["paperwork"][0].pop("distance")
    _step(data, 2)["paperwork"][0].pop("handoff")
    assert "LR-Y-procedure-chart-004" in _codes(data)


def test_handoff_needs_a_personnel_move() -> None:
    data = _base()
    _step(data, 2)["personnel"]["symbol"] = "operation"
    assert "LR-Y-procedure-chart-005" in _codes(data)


def test_personnel_role_holds_the_paperwork() -> None:
    data = _base()
    _step(data, 1)["personnel"]["role"] = "finance"
    assert "LR-Y-procedure-chart-006" in _codes(data)


def test_disposition_and_origination() -> None:
    data = _base()
    data["procedureChart"]["artifacts"][0]["disposition"] = "destroy"
    assert "LR-Y-procedure-chart-007" in _codes(data)
    data = _base()
    data["procedureChart"]["artifacts"][1]["source"] = "approver"
    assert "LR-Y-procedure-chart-007" in _codes(data)


def test_take_off_target() -> None:
    data = _base()
    _step(data, 6)["paperwork"][0].pop("target")
    assert "LR-Y-procedure-chart-008" in _codes(data)
    data = _base()
    _step(data, 7)["paperwork"][0]["target"] = "exp-001-a2"
    assert "LR-Y-procedure-chart-008" in _codes(data)


def test_one_symbol_per_line_per_step() -> None:
    data = _base()
    _step(data, 7)["paperwork"].append(
        {
            "id": "exp-001-99",
            "symbol": "operation",
            "artifact": "exp-001-a1",
            "column": "finance",
            "text": "Stamped",
        }
    )
    assert "LR-Y-procedure-chart-009" in _codes(data)


def test_free_edges_are_refused() -> None:
    data = _base()
    data["edges"] = [{"id": "x", "from": "exp-001-01", "to": "exp-001-03"}]
    assert "LR-Y-procedure-chart-010" in _codes(data)


def test_decision_symbol_is_a_schema_error() -> None:
    data = _base()
    _step(data, 4)["paperwork"][0]["symbol"] = "decision"
    spec, findings = validate(data)
    assert spec is None and any(f.code.startswith("SPEC-") for f in findings)


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = _base()
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
