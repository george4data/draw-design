"""UML class type module (layout/types/uml_class.py): compartments, relation markers, legend."""

from __future__ import annotations

import copy
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> set[str]:
    _, findings = validate(data)
    return {f.code for f in findings}


def _style(root: ET.Element, dd_id: str) -> str:
    u = next(u for u in root.iter("UserObject") if u.get("dd-id") == dd_id)
    cell = u.find("mxCell")
    assert cell is not None
    return cell.get("style", "")


@pytest.mark.parametrize(("size", "direction"), [("fit", ""), ("doc-wide", ""), ("fit", "LR")])
def test_builds_clean(size: str, direction: str) -> None:
    data = example("uml-class")
    data["size"] = size
    if direction:
        data["direction"] = direction
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_relation_markers_and_accent_generalization() -> None:
    root = ET.fromstring(build(example("uml-class")).xml)
    realize = _style(root, "rel-2")
    assert "endArrow=block" in realize and "endFill=0" in realize and "dashed=1" in realize
    assert "strokeColor=#bf4520" in realize  # realization into the focal interface
    compose = _style(root, "rel-4")
    assert "startArrow=diamondThin" in compose and "startFill=1" in compose
    assoc = _style(root, "rel-5")
    assert "endArrow=open" in assoc
    mult = [u.get("label") for u in root.iter("UserObject") if u.get("dd-role") == "cardinality"]
    assert len(mult) == 4


def test_legend_shows_all_six_relation_kinds() -> None:
    root = ET.fromstring(build(example("uml-class")).xml)
    texts = " ".join(u.get("label", "") for u in root.iter("UserObject") if u.get("dd-role") == "legend")
    for word in ("INHERITANCE", "REALIZATION", "COMPOSITION", "AGGREGATION", "ASSOCIATION", "DEPENDENCY"):
        assert word in texts


def test_interface_has_stereotype_line_and_compartments_are_hairlines() -> None:
    root = ET.fromstring(build(example("uml-class")).xml)
    method = next(u for u in root.iter("UserObject") if u.get("dd-id") == "method")
    assert "«interface»" in method.get("label", "")
    dividers = [u for u in root.iter("UserObject") if u.get("dd-role") == "divider"]
    assert len(dividers) == 7  # one per class with members


def test_too_many_members_warns_and_shows_ellipsis() -> None:
    data = copy.deepcopy(example("uml-class"))
    data["umlClass"]["classes"][4]["attributes"] = [f"- a{i}: Int" for i in range(7)]
    assert "LR-Y-uml-class-001" in _codes(data)
    root = ET.fromstring(build(data, run_lint=False).xml)
    assert any(u.get("label") == "…" for u in root.iter("UserObject"))


def test_association_without_multiplicity_warns() -> None:
    data = copy.deepcopy(example("uml-class"))
    data["umlClass"]["relations"][4].pop("multiplicity")
    assert "LR-Y-uml-class-002" in _codes(data)


def test_getters_warn() -> None:
    data = copy.deepcopy(example("uml-class"))
    data["umlClass"]["classes"][0]["operations"].append("+ getTotal(): Money")
    assert "LR-Y-uml-class-003" in _codes(data)


def test_no_operations_no_inheritance_is_er() -> None:
    data = copy.deepcopy(example("uml-class"))
    for c in data["umlClass"]["classes"]:
        c.pop("operations", None)
    data["umlClass"]["relations"] = [r for r in data["umlClass"]["relations"] if r["kind"] != "realization"]
    assert "LR-Y-uml-class-004" in _codes(data)


def test_two_focal_classes_is_an_error() -> None:
    data = copy.deepcopy(example("uml-class"))
    data["umlClass"]["classes"][0]["focal"] = True
    assert "LR-Y-uml-class-005" in _codes(data)


def test_wrong_generalization_kind_warns() -> None:
    data = copy.deepcopy(example("uml-class"))
    data["umlClass"]["relations"][1]["kind"] = "inheritance"
    assert "LR-Y-uml-class-006" in _codes(data)


def test_nodes_are_refused() -> None:
    data = copy.deepcopy(example("uml-class"))
    data["edges"] = [{"from": "card", "to": "method"}]
    assert "LR-Y-uml-class-007" in _codes(data)
