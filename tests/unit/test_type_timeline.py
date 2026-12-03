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
    return copy.deepcopy(example("timeline"))


def test_example_builds_clean_at_fit() -> None:
    data = _base()
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_events_are_nodes_and_one_is_focal() -> None:
    result = build(_base())
    nodes = result.page.nodes
    assert set(nodes) == {"first-post", "v1", "v2", "v3", "skill"}
    assert [n for n, pn in nodes.items() if pn.treatment == "focal"] == ["v3"]
    xs = [nodes[e["id"]].box.cx for e in _base()["timeline"]["events"]]
    assert xs == sorted(xs)


def test_spacing_is_proportional_to_time() -> None:
    nodes = build(_base()).page.nodes
    feb_apr = nodes["v1"].box.cx - nodes["first-post"].box.cx  # 59 days
    apr_sep = nodes["v2"].box.cx - nodes["v1"].box.cx  # 153 days
    assert apr_sep / feb_apr == pytest.approx(153 / 59, rel=0.05)


def test_two_focal_events_is_an_error() -> None:
    data = _base()
    data["timeline"]["events"][0]["focal"] = True
    assert "LR-Y-timeline-001" in _codes(data)


def test_no_focal_event_warns() -> None:
    data = _base()
    data["timeline"]["events"][3].pop("focal")
    spec, findings = validate(data)
    assert spec is not None
    assert [f.severity for f in findings if f.code == "LR-Y-timeline-001"] == ["warn"]


def test_out_of_order_and_same_day_events() -> None:
    data = _base()
    ev = data["timeline"]["events"]
    ev[1]["date"], ev[2]["date"] = ev[2]["date"], ev[1]["date"]
    assert "LR-Y-timeline-002" in _codes(data)
    data = _base()
    data["timeline"]["events"][1]["date"] = "2025-02"
    assert "LR-Y-timeline-004" in _codes(data)


def test_invalid_date_and_bad_domain() -> None:
    data = _base()
    data["timeline"]["events"][0]["date"] = "2025-02-30"
    assert "LR-Y-timeline-003" in _codes(data)
    data = _base()
    data["timeline"]["start"] = "2025-03"
    assert "LR-Y-timeline-005" in _codes(data)


def test_edges_are_refused() -> None:
    data = _base()
    data["edges"] = [{"id": "e1", "from": "v1", "to": "v2"}]
    assert "LR-Y-timeline-006" in _codes(data)


def test_crowded_events_get_a_visible_axis_break() -> None:
    data = _base()
    data["timeline"]["events"] = [
        {"id": "a", "date": "2024-03-04", "title": "Alert fires"},
        {"id": "b", "date": "2024-03-06", "title": "Rollback"},
        {"id": "c", "date": "2024-03-09", "title": "Root cause", "focal": True},
        {"id": "d", "date": "2024-03-14", "title": "Postmortem"},
        {"id": "e", "date": "2024-11-20", "title": "Fix shipped"},
        {"id": "f", "date": "2024-12-02", "title": "Audit closed"},
    ]
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    assert any(x.role == "axis-break" for x in result.page.extras)
    n = result.page.nodes
    assert (n["b"].box.cx - n["a"].box.cx) / 2 == pytest.approx((n["f"].box.cx - n["e"].box.cx) / 12, rel=0.1)


def test_too_many_long_labels_fail_with_layout_error() -> None:
    data = _base()
    data["timeline"]["events"] = [
        {"id": f"e{i}", "date": f"2026-01-{3 * i + 1:02d}", "title": "A rather long event title"}
        for i in range(9)
    ]
    data["timeline"]["events"][0]["focal"] = True
    data["timeline"]["start"] = "2025-12-01"
    data["timeline"]["end"] = "2026-02-28"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_flags_dots_out_of_date_order() -> None:
    result = build(_base())
    xml = result.xml.replace('dd-meta-date="2025-02"', 'dd-meta-date="2025-12"')
    codes = [f.code for f in lint_text(xml, result.theme, "<test>")]
    assert "LR-Y-timeline-002" in codes
