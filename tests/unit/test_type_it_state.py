"""IT current-state type module: zones as containers, hand-off connectors, footer bars, checks."""

from __future__ import annotations

import copy
import xml.etree.ElementTree as ET

import pytest

from ddraw.errors import DDError
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def codes(data: dict[str, object]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def test_block_expands_into_zones_nodes_and_edges() -> None:
    spec, _ = validate(example("it-state"))
    assert spec is not None
    assert [z.id for z in spec.zones] == ["collection", "processing", "dissemination"]
    assert len(spec.nodes) == 9
    assert {n.zone for n in spec.nodes} == {"collection", "processing", "dissemination"}
    assert [e.kind for e in spec.edges][:4] == ["link", "link", "link", "accent"]


def test_components_are_zone_children_and_rows_align() -> None:
    result = build(example("it-state"))
    root = ET.fromstring(result.xml)
    drive = next(u for u in root.iter("UserObject") if u.get("id") == "dd-drive")
    cell = drive.find("mxCell")
    assert cell is not None and cell.get("parent") == "dd-processing"
    nodes = result.page.nodes
    assert nodes["pos"].box.y == nodes["drive"].box.y == nodes["portal"].box.y
    zone = result.page.zones["processing"].box
    assert zone.contains(nodes["rdbms"].box)


def test_dashed_connector_and_label_colour() -> None:
    result = build(example("it-state"))
    xlsx = next(pe for pe in result.page.edges if pe.edge.src == "supplier")
    assert ("dashPattern", "4 3") in xlsx.style_overrides
    assert any(k == "fontColor" for k, _ in xlsx.style_overrides)


def test_footer_bars_are_decoration() -> None:
    data = copy.deepcopy(example("it-state"))
    data["size"] = "fit"
    data["itState"]["footer"] = [
        {"label": "Identity manager", "sublabel": "Active Directory · LDAP", "tint": "rust"}
    ]
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    bars = [x for x in result.page.extras if x.role == "footer"]
    assert len(bars) == 1 and bars[0].box.y > max(pn.box.bottom for pn in result.page.nodes.values())


@pytest.mark.parametrize("size", ["fit", "print-a4-landscape"])
def test_other_sizes_build_clean(size: str) -> None:
    data = copy.deepcopy(example("it-state"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_vertical_direction_stacks_zones() -> None:
    data = copy.deepcopy(example("it-state"))
    data["size"] = "fit"
    data["direction"] = "TB"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity == "error"] == []
    zones = result.page.zones
    assert zones["collection"].box.bottom < zones["processing"].box.y


def test_three_focal_components_is_an_error() -> None:
    data = copy.deepcopy(example("it-state"))
    data["itState"]["zones"][0]["components"][0]["focal"] = True
    assert "LR-Y-it-state-001" in codes(data)


def test_too_many_tints() -> None:
    data = copy.deepcopy(example("it-state"))
    for z in data["itState"]["zones"]:
        for c in z["components"]:
            if not c.get("focal"):
                c["tint"] = "slate"
    assert "LR-Y-it-state-002" in codes(data)


def test_backward_connector_needs_external_and_dash() -> None:
    data = copy.deepcopy(example("it-state"))
    data["itState"]["connectors"].append({"from": "portal", "to": "drive", "label": "CSV"})
    assert "LR-Y-it-state-003" in codes(data)
    data["itState"]["connectors"][-1] = {"from": "managers", "to": "supplier", "label": "CSV", "dashed": True}
    assert "LR-Y-it-state-003" not in codes(data)


def test_unlabelled_connector_warns() -> None:
    data = copy.deepcopy(example("it-state"))
    del data["itState"]["connectors"][0]["label"]
    _, findings = validate(data)
    hit = [f for f in findings if f.code == "LR-Y-it-state-004"]
    assert hit and hit[0].severity == "warn" and hit[0].pointer == "/itState/connectors/0/label"


def test_top_level_nodes_are_refused() -> None:
    data = copy.deepcopy(example("it-state"))
    data["nodes"] = [{"id": "x", "label": "X"}]
    assert "LR-Y-it-state-005" in codes(data)


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("it-state"))
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
