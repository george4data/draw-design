"""Process type module: cards with chips, single-bend flows, checks."""

from __future__ import annotations

import copy
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> set[str]:
    _spec, findings = validate(data)
    return {f.code for f in findings}


def test_block_expands_into_nodes_and_edges() -> None:
    spec, _ = validate(example("process"))
    assert spec is not None
    assert len(spec.nodes) == 6
    kinds = {(e.src, e.dst): e.kind for e in spec.edges}
    assert kinds[("check", "allocate")] == "accent"  # into the focal node
    assert kinds[("allocate", "pack")] == "accent"  # out of the focal node
    assert kinds[("check", "capture")] == "async"  # trigger
    assert kinds[("place", "check")] == "default"


@pytest.mark.parametrize("size", ["doc-wide", "fit", "print-a3-landscape"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("process"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_cards_carry_chips_and_flows_have_one_bend() -> None:
    result = build(example("process"))
    root = ET.fromstring(result.xml)
    users = list(root.iter("UserObject"))
    chips = [u for u in users if u.get("dd-role") == "data-chip"]
    assert len(chips) == 10
    roles = [u for u in users if u.get("dd-role") == "role-chip"]
    assert {u.find("mxCell").get("parent") for u in roles} == {  # type: ignore[union-attr]
        f"dd-{n}" for n in ("place", "check", "allocate", "pack", "capture", "close")
    }
    for pe in result.page.edges:
        assert len(pe.path) in (2, 3)
        assert pe.src_port is not None and pe.src_port.side == "right"
        assert pe.dst_port is not None and pe.dst_port.side in ("top", "bottom", "left")


def test_focal_rules() -> None:
    data = copy.deepcopy(example("process"))
    data["process"]["nodes"][0]["focal"] = True
    assert "LR-Y-process-001" in _codes(data)
    data = copy.deepcopy(example("process"))
    data["process"]["steps"][0]["focal"] = True
    assert "LR-Y-process-002" in _codes(data)


def test_unknown_lane_and_shared_cell() -> None:
    data = copy.deepcopy(example("process"))
    data["process"]["nodes"][0]["lane"] = "nobody"
    assert "LR-Y-process-003" in _codes(data)
    data = copy.deepcopy(example("process"))
    data["process"]["nodes"][5]["step"] = "pay"
    data["process"]["nodes"][5]["lane"] = "finance"
    assert "LR-Y-process-004" in _codes(data)


def test_backward_and_blocked_flows() -> None:
    data = copy.deepcopy(example("process"))
    data["process"]["flows"].append({"from": "pack", "to": "check"})
    assert "LR-Y-process-005" in _codes(data)
    data = copy.deepcopy(example("process"))
    data["process"]["flows"].append({"from": "allocate", "to": "capture", "trigger": True})
    assert "LR-Y-process-006" in _codes(data)  # runs through "pack" in the warehouse lane


def test_chip_warnings_and_foreign_blocks() -> None:
    data = copy.deepcopy(example("process"))
    data["process"]["nodes"][0]["in"] = "LS"
    spec, findings = validate(data)
    assert spec is not None
    assert any(f.code == "LR-Y-process-007" and f.severity == "warn" for f in findings)
    data = copy.deepcopy(example("process"))
    data["edges"] = [{"from": "place", "to": "check"}]
    assert "LR-Y-process-008" in _codes(data)


def test_too_wide_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("process"))
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
