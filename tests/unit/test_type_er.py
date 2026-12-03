"""ER type module (layout/types/er.py): block expansion, checks, crow's-foot ends, legend."""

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
    _, findings = validate(data)
    return {f.code for f in findings}


def _cell(u: ET.Element) -> ET.Element:
    cell = u.find("mxCell")
    assert cell is not None
    return cell


def _clean(data: dict[str, Any]) -> None:
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_prepare_expands_entities_and_relations() -> None:
    spec, _ = validate(example("er"))
    assert spec is not None
    assert [n.id for n in spec.nodes] == ["author", "article", "tag", "article-tag"]
    assert [n.id for n in spec.nodes if n.focal] == ["article"]
    assert (spec.edges[0].src, spec.edges[0].dst) == ("author", "article")


@pytest.mark.parametrize("size", ["fit", "doc-wide", "slide-16x9"])
def test_builds_clean_at_sizes(size: str) -> None:
    data = example("er")
    data["size"] = size
    _clean(data)


def test_tb_direction_builds_clean() -> None:
    data = example("er")
    data["size"], data["direction"] = "fit", "TB"
    _clean(data)


def test_entities_are_swimlanes_with_deco_rows_and_crows_feet() -> None:
    root = ET.fromstring(build(example("er")).xml)
    article = next(u for u in root.iter("UserObject") if u.get("dd-id") == "article")
    cell = article.find("mxCell")
    assert cell is not None and cell.get("style", "").startswith("swimlane;")
    rows = [u for u in root.iter("UserObject") if u.get("dd-role") == "row"]
    assert rows and all(u.get("dd-deco") == "1" for u in rows)
    assert any(_cell(u).get("parent") == "dd-article" for u in rows)
    edge = next(u for u in root.iter("UserObject") if u.get("dd-id") == "rel-1")
    style = _cell(edge).get("style", "")
    assert "startArrow=ERmandOne" in style and "endArrow=ERmany" in style
    cards = [u.get("label") for u in root.iter("UserObject") if u.get("dd-role") == "cardinality"]
    assert len(cards) == 6
    keys = {u.get("dd-legend-key") for u in root.iter("UserObject") if u.get("dd-legend-key")}
    # Treatment keys cover the entity looks (LR-L001); the rest are custom keys (ADR 0015).
    assert keys == {"focal", "backend", "optional", "primary-key", "foreign-key", "cardinality-one-many"}


def test_two_roots_is_an_error() -> None:
    data = copy.deepcopy(example("er"))
    data["er"]["entities"][0]["root"] = True
    assert "LR-Y-er-001" in _codes(data)


def test_entity_without_primary_key_warns() -> None:
    data = copy.deepcopy(example("er"))
    data["er"]["entities"][0]["fields"][0].pop("key")
    assert "LR-Y-er-002" in _codes(data)


def test_mixed_cardinality_notation_warns() -> None:
    data = copy.deepcopy(example("er"))
    data["er"]["relations"][0]["cardinality"] = "1:0..*"
    assert "LR-Y-er-003" in _codes(data)


def test_nodes_with_er_are_refused() -> None:
    data = copy.deepcopy(example("er"))
    data["nodes"] = [{"id": "x", "label": "X"}]
    assert "LR-Y-er-004" in _codes(data)


def test_too_many_fields_warn_and_duplicates_error() -> None:
    data = copy.deepcopy(example("er"))
    data["er"]["entities"][0]["fields"] += [{"name": f"f{i}", "type": "text"} for i in range(8)]
    data["er"]["entities"][2]["fields"].append({"name": "slug", "type": "text"})
    codes = _codes(data)
    assert {"LR-Y-er-005", "LR-Y-er-006"} <= codes


def test_foreign_key_without_relationship_warns() -> None:
    data = copy.deepcopy(example("er"))
    data["er"]["relations"] = data["er"]["relations"][:1]
    assert "LR-Y-er-007" in _codes(data)


def test_bad_cardinality_is_a_schema_error() -> None:
    data = copy.deepcopy(example("er"))
    data["er"]["relations"][0]["cardinality"] = "one:many"
    spec, findings = validate(data)
    assert spec is None and any(f.pointer == "/er/relations/0/cardinality" for f in findings)


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("er"))
    data["size"] = "social-og"
    for e in data["er"]["entities"]:
        e["fields"] += [{"name": f"extra_{i}", "type": "text"} for i in range(10 - len(e["fields"]))]
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
