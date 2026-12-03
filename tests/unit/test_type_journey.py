from __future__ import annotations

import copy
import itertools
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.layout.types.journey import monotone
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def _base() -> dict[str, Any]:
    return copy.deepcopy(example("journey"))


def _stages(data: dict[str, Any]) -> list[dict[str, Any]]:
    stages: list[dict[str, Any]] = data["journey"]["stages"]
    return stages


def test_example_builds_clean_at_fit() -> None:
    data = _base()
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_dots_are_nodes_and_trough_is_focal() -> None:
    page = build(_base()).page
    assert [i for i, pn in page.nodes.items() if pn.node.focal] == ["limit"]
    ys = {i: pn.box.cy for i, pn in page.nodes.items()}
    assert ys["signup"] == ys["invite"] < ys["first-run"] == ys["upgrade"] < ys["limit"]
    curve = [x for x in page.extras if x.role == "sentiment-curve"]
    assert len(curve) == 2 and curve[1].user.get("dd-accent") == "1"
    assert len([x for x in page.extras if x.role == "pain-marker"]) == 2


def test_curve_passes_through_every_dot_without_overshoot() -> None:
    pts = [(0.0, 10.0), (100.0, 90.0), (200.0, 10.0), (300.0, 50.0)]
    segs = monotone(pts)
    assert [s[0] for s in segs] == pts[:-1] and segs[-1][-1] == pts[-1]
    for (a, b), seg in zip(itertools.pairwise(pts), segs, strict=True):
        lo, hi = min(a[1], b[1]), max(a[1], b[1])
        assert all(lo - 0.05 <= y <= hi + 0.05 for _, y in seg)


def test_tied_trough_must_be_marked() -> None:
    data = _base()
    _stages(data)[1]["sentiment"] = "low"
    assert "LR-Y-journey-001" in _codes(data)
    _stages(data)[3]["trough"] = True
    assert "LR-Y-journey-001" not in _codes(data)


def test_trough_marked_on_a_higher_stage() -> None:
    data = _base()
    _stages(data)[0]["trough"] = True
    assert "LR-Y-journey-001" in _codes(data)


def test_pain_only_on_the_trough() -> None:
    data = _base()
    _stages(data)[1]["pain"] = ["Slow import"]
    assert "LR-Y-journey-002" in _codes(data)


def test_flat_sentiment_warns() -> None:
    data = _base()
    for s in _stages(data):
        s["sentiment"] = "neutral"
        s.pop("pain", None)
    _stages(data)[0]["trough"] = True
    _, findings = validate(data)
    assert [f.severity for f in findings if f.code == "LR-Y-journey-004"] == ["warn"]


def test_notes_need_a_row_label() -> None:
    data = _base()
    for s in _stages(data):
        s["note"] = "growth"
    assert "LR-Y-journey-005" in _codes(data)
    data["journey"]["noteRow"] = "Owner"
    assert "LR-Y-journey-005" not in _codes(data)
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_incomplete_row_warns() -> None:
    data = _base()
    _stages(data)[2].pop("touchpoint")
    assert "LR-Y-journey-008" in _codes(data)


def test_arrows_are_refused() -> None:
    data = _base()
    data["edges"] = [{"from": "signup", "to": "limit"}]
    assert "LR-Y-journey-006" in _codes(data)


def test_more_than_six_stages() -> None:
    data = _base()
    for k in ("renew", "expand"):
        _stages(data).append({"id": k, "label": k.title(), "sentiment": "high", "action": "Renew"})
    assert "LR-Y-journey-007" in _codes(data)


def test_narrow_preset_fails_rather_than_shrinking_text() -> None:
    data = _base()
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_rechecks_named_levels() -> None:
    result = build(_base())
    xml = result.xml.replace('dd-meta-sentiment="high"', 'dd-meta-sentiment="87"', 1)
    assert xml != result.xml
    codes = [f.code for f in lint_text(xml, result.theme, "<test>")]
    assert "LR-Y-journey-009" in codes
