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
    return copy.deepcopy(example("packet-structure"))


def test_example_builds_clean_at_fit() -> None:
    data = _base()
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_widths_are_proportional_to_bits() -> None:
    page = build(_base()).page
    n = page.nodes
    assert n["length"].box.w == 4 * n["version"].box.w
    assert n["sequence"].box.w == 2 * n["length"].box.w
    assert n["flags"].box.x == n["version"].box.right  # adjacent fields share an edge
    assert n["sequence"].box.x == n["version"].box.x and n["sequence"].box.y > n["version"].box.y
    ranges = {x.label for x in page.extras if x.role == "field-range"}
    assert {"0–3 / 4b", "8–23 / 16b", "32–63 / 32b"} <= ranges
    assert any(x.role == "caption" and x.label == "Illustrative frame schema · 64 bits" for x in page.extras)


def test_one_focal_field() -> None:
    data = _base()
    data["packetStructure"]["fields"][0]["focal"] = True
    assert "LR-Y-packet-structure-001" in _codes(data)


def test_gap_and_overlap() -> None:
    data = _base()
    data["packetStructure"]["fields"][1]["offset"] = 6
    assert "LR-Y-packet-structure-002" in _codes(data)
    data = _base()
    data["packetStructure"]["fields"][1]["offset"] = 2
    assert "LR-Y-packet-structure-002" in _codes(data)


def test_field_crossing_a_row_boundary() -> None:
    data = _base()
    data["packetStructure"]["fields"][2]["bits"] = 20
    data["packetStructure"]["fields"][4]["bits"] = 28
    assert "LR-Y-packet-structure-003" in _codes(data)


def test_incomplete_last_row() -> None:
    data = _base()
    data["packetStructure"]["fields"][4]["bits"] = 16
    assert "LR-Y-packet-structure-004" in _codes(data)


def test_row_budget() -> None:
    data = _base()
    data["packetStructure"]["bitsPerRow"] = 8
    data["packetStructure"]["fields"][4]["bits"] = 8
    data["packetStructure"]["fields"] += [{"id": f"x{i}", "name": f"X{i}", "bits": 8} for i in range(3)]
    assert "LR-Y-packet-structure-005" in _codes(data)


def test_free_nodes_are_refused() -> None:
    data = _base()
    data["nodes"] = [{"id": "n", "label": "N"}]
    assert "LR-Y-packet-structure-006" in _codes(data)


def test_narrow_field_needs_an_abbrev_or_fails() -> None:
    data = _base()
    data["packetStructure"]["bitsPerRow"] = 64
    fields = data["packetStructure"]["fields"]
    fields[0]["name"] = "Protocol version"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
    fields[0]["abbrev"] = "Ver"
    result = build(data)
    assert any(x.id == "abbrev-key" for x in result.page.extras)
