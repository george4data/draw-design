from __future__ import annotations

import copy
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.layout.types.event_modeling import looks_past
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def _base() -> dict[str, Any]:
    return copy.deepcopy(example("event-modeling"))


def _stages(data: dict[str, Any]) -> list[dict[str, Any]]:
    stages: list[dict[str, Any]] = data["eventModeling"]["stages"]
    return stages


def _stage(k: str) -> dict[str, Any]:
    return {
        "id": k,
        "label": k.title(),
        "command": {"label": f"Do {k}"},
        "event": {"label": f"{k.title()}Done"},
        "readModel": {"label": f"{k.title()} list"},
    }


def test_example_builds_clean_at_fit() -> None:
    data = _base()
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_three_lanes_and_typed_links() -> None:
    page = build(_base()).page
    roles = [pn.node.role for pn in page.nodes.values()]
    assert roles.count("command") == roles.count("event") == roles.count("read-model") == 3
    assert page.nodes["publish-event"].node.focal
    assert page.nodes["submit-command"].box.y < page.nodes["submit-event"].box.y
    assert page.nodes["submit-event"].box.y < page.nodes["submit-read-model"].box.y
    assert page.nodes["submit-command"].node.meta["ref"] == "CMD-01"
    labels = sorted(pe.edge.label for pe in page.edges)
    assert labels == ["EMITS"] * 3 + ["PROJECTS"] * 3
    for pe in page.edges:
        assert len({x for x, _ in pe.path}) == 1, "links run straight down the column"


def test_unknown_link_is_a_labelled_gap() -> None:
    data = _base()
    _stages(data)[2]["projects"] = False
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    assert len(result.page.edges) == 5
    assert any(
        x.role == "unknown-link" and x.user.get("dd-event-rel") == "projects" for x in result.page.extras
    )


def test_more_than_six_stages() -> None:
    data = _base()
    for k in ("archive", "reopen", "merge", "audit"):
        _stages(data).append(_stage(k))
    assert "LR-Y-event-modeling-001" in _codes(data)


def test_one_focal_stage() -> None:
    data = _base()
    _stages(data)[0]["focal"] = True
    assert "LR-Y-event-modeling-002" in _codes(data)


def test_free_edges_are_refused() -> None:
    data = _base()
    data["edges"] = [{"from": "submit-command", "to": "close-event"}]
    assert "LR-Y-event-modeling-003" in _codes(data)


def test_event_named_as_an_instruction_warns() -> None:
    data = _base()
    _stages(data)[0]["event"]["label"] = "SubmitFinding"
    _, findings = validate(data)
    assert [f.severity for f in findings if f.code == "LR-Y-event-modeling-004"] == ["warn"]
    assert looks_past("OrderPlaced") and looks_past("EmailSent") and looks_past("Payment taken")
    assert not looks_past("PlaceOrder")


def test_read_model_repeating_the_event_warns() -> None:
    data = _base()
    _stages(data)[0]["readModel"]["label"] = "FindingSubmitted"
    assert "LR-Y-event-modeling-005" in _codes(data)


def test_narrow_preset_fails_rather_than_shrinking_text() -> None:
    data = _base()
    data["size"] = "doc-inline"
    for k in ("archive", "reopen", "merge"):
        _stages(data).append(_stage(k))
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_rechecks_link_roles() -> None:
    result = build(_base())
    xml = result.xml.replace('target="dd-submit-event"', 'target="dd-close-event"')
    assert xml != result.xml
    codes = [f.code for f in lint_text(xml, result.theme, "<test>")]
    assert "LR-Y-event-modeling-006" in codes
