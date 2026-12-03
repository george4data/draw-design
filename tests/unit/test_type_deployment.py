"""Deployment type module: zones, chips, replica badges, path colours and checks."""

from __future__ import annotations

import copy
import xml.etree.ElementTree as ET

import pytest

from ddraw.errors import DDError
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def codes(data: dict[str, object]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def test_block_expands_into_nodes_and_edges() -> None:
    spec, _ = validate(example("deployment"))
    assert spec is not None
    assert [n.id for n in spec.nodes] == ["cdn", "ingress", "app", "rds-primary", "rds-standby"]
    assert [n.tag for n in spec.nodes][:2] == ["CDN", "POD"]
    assert [e.kind for e in spec.edges] == ["link", "default", "link", "accent"]


def test_chips_badges_and_node_growth() -> None:
    result = build(example("deployment"))
    root = ET.fromstring(result.xml)
    roles = [u.get("dd-role") for u in root.iter("UserObject")]
    assert roles.count("artifact") == 6
    assert roles.count("artifact-version") == 6
    assert roles.count("replicas") == 1
    assert roles.count("zone") == 3
    chip = next(u for u in root.iter("UserObject") if u.get("id") == "dd-app-artifact-1")
    cell = chip.find("mxCell")
    assert cell is not None and cell.get("parent") == "dd-app"
    nodes = result.page.nodes
    assert nodes["app"].box.h > nodes["ingress"].box.h  # two chips vs one


def test_zones_are_dashed_and_contain_their_nodes() -> None:
    result = build(example("deployment"))
    zones = {x.id: x for x in result.page.extras if x.role == "zone"}
    assert all("dashPattern=4 4" in z.style for z in zones.values())
    assert zones["zone-prod"].box.contains(result.page.nodes["app"].box)
    assert zones["zone-data"].box.contains(result.page.nodes["rds-standby"].box)


def test_focal_async_path_stays_dashed() -> None:
    result = build(example("deployment"))
    wal = next(pe for pe in result.page.edges if pe.edge.kind == "accent")
    assert ("dashed", "1") in wal.style_overrides


@pytest.mark.parametrize("size", ["fit", "doc-inline"])
def test_other_sizes_build_clean(size: str) -> None:
    data = copy.deepcopy(example("deployment"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_chip_without_version_warns() -> None:
    data = copy.deepcopy(example("deployment"))
    del data["deployment"]["zones"][0]["nodes"][0]["artifacts"][0]["version"]
    _, findings = validate(data)
    hit = [f for f in findings if f.code == "LR-Y-deployment-001"]
    assert hit and hit[0].pointer == "/deployment/zones/0/nodes/0/artifacts/0/version"


def test_unlabelled_path_warns() -> None:
    data = copy.deepcopy(example("deployment"))
    del data["deployment"]["paths"][0]["label"]
    assert "LR-Y-deployment-002" in codes(data)


def test_chip_budget() -> None:
    data = copy.deepcopy(example("deployment"))
    data["deployment"]["zones"][1]["nodes"][1]["artifacts"] += [
        {"name": f"extra-{i}", "version": "v1"} for i in range(2)
    ]
    data["deployment"]["zones"][1]["nodes"][0]["artifacts"].append({"name": "x", "version": "v1"})
    data["deployment"]["zones"][0]["nodes"][0]["artifacts"].append({"name": "y", "version": "v1"})
    assert "LR-Y-deployment-003" in codes(data)


def test_one_node_per_replica_warns() -> None:
    data = copy.deepcopy(example("deployment"))
    zone = data["deployment"]["zones"][1]
    zone["nodes"][1]["label"] = "app-1"
    zone["nodes"].append({"id": "app2", "label": "app-2", "kind": "POD"})
    assert "LR-Y-deployment-004" in codes(data)


def test_no_placement_decision_warns() -> None:
    data = copy.deepcopy(example("deployment"))
    data["deployment"]["zones"] = data["deployment"]["zones"][1:2]
    del data["deployment"]["zones"][0]["nodes"][1]["replicas"]
    data["deployment"]["paths"] = data["deployment"]["paths"][1:2]
    assert "LR-Y-deployment-005" in codes(data)


def test_generic_blocks_refused() -> None:
    data = copy.deepcopy(example("deployment"))
    data["nodes"] = [{"id": "x", "label": "x"}]
    assert "LR-Y-deployment-006" in codes(data)


def test_zone_budget() -> None:
    data = copy.deepcopy(example("deployment"))
    data["deployment"]["zones"].append(
        {"id": "dr", "label": "dr", "nodes": [{"id": "dr-db", "label": "dr-db"}]}
    )
    assert "LR-B005" in codes(data)


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("deployment"))
    data["size"] = "doc-inline"
    data["deployment"]["zones"][1]["nodes"][1]["artifacts"] += [
        {"name": f"extra-{i}", "version": "v1"} for i in range(2)
    ]
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_counts_chips_on_the_file() -> None:
    result = build(example("deployment"))
    xml = result.xml.replace('dd-role="artifact-version"', 'dd-role="version-removed"', 1)
    found = [f.code for f in lint_text(xml, result.theme, "<test>")]
    assert "LR-Y-deployment-001" in found
