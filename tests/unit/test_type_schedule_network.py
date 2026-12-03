from __future__ import annotations

import copy
from decimal import Decimal
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.layout.types import schedule_network as sn
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def _base() -> dict[str, Any]:
    return copy.deepcopy(example("schedule-network"))


def test_example_builds_clean_at_fit() -> None:
    data = _base()
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_forward_and_backward_pass() -> None:
    timing, finish, rank = sn.schedule(_base()["scheduleNetwork"]["tasks"])
    assert finish == 9
    assert (timing["c"].es, timing["c"].ls, timing["c"].tf) == (2, 3, 1)
    assert [k for k, t in timing.items() if t.critical] == ["a", "b", "d", "e"]
    assert rank == {"a": 0, "b": 1, "c": 1, "d": 2, "e": 3}
    assert sn.critical_link(timing, "b", "d") and not sn.critical_link(timing, "c", "d")


def test_decimal_durations_are_exact() -> None:
    tasks = [
        {"id": "a", "name": "A", "duration": 0.1},
        {"id": "b", "name": "B", "duration": 0.2, "after": ["a"]},
    ]
    _, finish, _ = sn.schedule(tasks)
    assert finish == Decimal("0.3")
    assert sn.num(finish) == "0.3"


def test_printed_fields_and_weights() -> None:
    page = build(_base()).page
    labels = {x.id: x.label for x in page.extras}
    assert labels["c-tf"] == "TF 1" and labels["c-status"] == "FLOAT"
    assert labels["a-name"] == "A: Scope" and labels["b-duration"] == "DUR 4 days"
    assert labels["finish"] == "PROJECT FINISH 9 days"
    assert "strokeWidth=2" in page.nodes["b"].style and "strokeWidth=1;" in page.nodes["c"].style
    widths = {pe.edge.id: dict(pe.style_overrides)["strokeWidth"] for pe in page.edges}
    assert widths["b-to-d"] == "2" and widths["c-to-d"] == "1" and widths["a-to-c"] == "1"
    xs = {page.nodes[i].box.x for i in ("b", "c")}
    assert len(xs) == 1  # one rank, one x


def test_cycle_unknown_and_disconnected() -> None:
    data = _base()
    data["scheduleNetwork"]["tasks"][0]["after"] = ["e"]
    assert "LR-Y-schedule-network-001" in _codes(data)
    data = _base()
    data["scheduleNetwork"]["tasks"][1]["after"] = ["zz"]
    assert "LR-Y-schedule-network-002" in _codes(data)
    data = _base()
    data["scheduleNetwork"]["tasks"].append({"id": "f", "name": "Loose", "duration": 1})
    assert "LR-Y-schedule-network-003" in _codes(data)


def test_rank_budget() -> None:
    data = _base()
    tasks = data["scheduleNetwork"]["tasks"]
    tasks.append({"id": "f", "name": "Retro", "duration": 1, "after": ["e"]})
    tasks.append({"id": "g", "name": "Close", "duration": 1, "after": ["f"]})
    assert "LR-Y-schedule-network-004" in _codes(data)


def test_free_edges_are_refused() -> None:
    data = _base()
    data["edges"] = [{"id": "x", "from": "a", "to": "b"}]
    assert "LR-Y-schedule-network-005" in _codes(data)


def test_too_many_ranks_for_preset_fails() -> None:
    data = _base()
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
