"""Requirement traceability: trace checks, explicit gap cells, tiers, capacity and the trace lint."""

from __future__ import annotations

import copy
import re
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example

NAME = "requirement-traceability"
P = "LR-Y-requirement-traceability"


def codes(data: dict[str, Any]) -> dict[str, str]:
    _, findings = validate(data)
    return {f.code: f.severity for f in findings}


def clean(data: dict[str, Any]) -> list[str]:
    return [f.human() for f in build(data).findings if f.severity in ("error", "warn")]


def _row(i: int) -> dict[str, Any]:
    return {
        "source": {"id": f"SRC-{i:02d}", "label": f"Review brief §{i}"},
        "requirement": {"id": f"REQ-{i:02d}", "label": "Retain decision source"},
        "satisfiedBy": {"id": f"DES-{i:02d}", "label": "Decision record"},
        "verifiedBy": {"id": f"TST-{i:02d}", "label": "Source link check"},
    }


def test_every_cell_is_a_node_and_the_gap_is_explicit() -> None:
    spec, _ = validate(example(NAME))
    assert spec is not None
    assert len(spec.nodes) == 16
    gap = next(n for n in spec.nodes if n.id == "req-04-verified")
    assert gap.role == "gap" and gap.focal and gap.label == "No verification linked"
    assert gap.meta["trace-missing"] == "true" and "trace-id" not in gap.meta
    assert [n.id for n in spec.nodes if n.focal] == ["req-04-verified"]


def test_focal_row_without_a_gap_accents_the_requirement() -> None:
    data = copy.deepcopy(example(NAME))
    rows = data["requirementTraceability"]["rows"]
    rows[3]["verifiedBy"] = {"id": "TST-04", "label": "Export check"}
    spec, _ = validate(data)
    assert spec is not None
    assert [n.id for n in spec.nodes if n.focal] == ["req-04"]
    assert clean(data) == []


def test_unfocused_gap_is_drawn_dashed() -> None:
    data = copy.deepcopy(example(NAME))
    rows = data["requirementTraceability"]["rows"]
    del rows[1]["satisfiedBy"]
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    assert "dashed=1" in result.page.nodes["req-02-satisfied"].style


def test_six_rows_switch_to_the_compact_tier_at_doc_inline() -> None:
    data = copy.deepcopy(example(NAME))
    data["requirementTraceability"]["rows"] = [_row(i) for i in range(1, 7)]
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    assert result.page.nodes["req-01"].box.h == 48


def test_fit_builds_clean() -> None:
    data = copy.deepcopy(example(NAME))
    data["size"] = "fit"
    assert clean(data) == []


def test_checks() -> None:
    data = copy.deepcopy(example(NAME))
    data["requirementTraceability"]["rows"] = [_row(i) for i in range(1, 8)]
    assert codes(data)[f"{P}-002"] == "error"

    data = copy.deepcopy(example(NAME))
    for r in data["requirementTraceability"]["rows"][:2]:
        r["focal"] = True
    assert codes(data)[f"{P}-001"] == "error"

    data = copy.deepcopy(example(NAME))
    data["requirementTraceability"]["rows"][1]["requirement"]["id"] = "REQ-01"
    assert codes(data)[f"{P}-003"] == "error"

    data = copy.deepcopy(example(NAME))
    data["nodes"] = [{"id": "x", "label": "X"}]
    assert codes(data)[f"{P}-004"] == "error"

    data = copy.deepcopy(example(NAME))
    del data["requirementTraceability"]["note"]
    assert codes(data)[f"{P}-005"] == "warn"

    data = copy.deepcopy(example(NAME))
    data["requirementTraceability"]["rows"][1]["verifiedBy"]["id"] = "TST-01"
    assert codes(data)[f"{P}-006"] == "info"

    data = copy.deepcopy(example(NAME))
    del data["requirementTraceability"]
    assert codes(data)[f"{P}-000"] == "error"


def test_over_capacity_is_a_layout_error() -> None:
    data = copy.deepcopy(example(NAME))
    data["size"] = "social-og"
    data["requirementTraceability"]["rows"] = [_row(i) for i in range(1, 7)]
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_catches_a_wrong_printed_id_and_a_deleted_gap() -> None:
    result = build(example(NAME))
    xml = result.xml.replace("DES-02&lt;/span", "DES-09&lt;/span")
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert f"{P}-011" in found
    xml = re.sub(r'<UserObject[^>]*id="dd-req-04-verified".*?</UserObject>\n', "", result.xml, flags=re.S)
    xml = re.sub(r'<UserObject[^>]*id="dd-req-04-verified-[a-z]+".*?</UserObject>\n', "", xml, flags=re.S)
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert f"{P}-010" in found
