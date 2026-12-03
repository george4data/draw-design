"""High-level type module: phase banner, sources zone, cluster, bar drops, concern strip, checks."""

from __future__ import annotations

import copy

import pytest

from ddraw.errors import DDError
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def codes(data: dict[str, object]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def test_nodes_centre_under_their_phase_chevron() -> None:
    result = build(example("high-level"))
    phases = {x.user["dd-phase"]: x.box for x in result.page.extras if x.role == "phase"}
    assert all("shape=step" in x.style for x in result.page.extras if x.role == "phase")
    nodes = result.page.nodes
    assert nodes["nifi"].box.cx == phases["Ingestion"].cx
    assert nodes["minio"].box.cx == nodes["trino"].box.cx == phases["Storage"].cx
    assert phases["Data sources"].x <= nodes["web"].box.x


def test_zones_bar_crosscuts_and_strip() -> None:
    result = build(example("high-level"))
    zones = result.page.zones
    assert "dashPattern=6 3" in zones["sources"].style
    cluster = zones["cluster"].box
    nodes = result.page.nodes
    assert cluster.contains(nodes["airflow"].box) and cluster.contains(nodes["minio"].box)
    assert nodes["identity"].box.y > cluster.bottom
    strip = [x for x in result.page.extras if x.role == "concern"]
    assert len(strip) == 2 and "direction=south" in strip[0].style
    drops = [pe for pe in result.page.edges if pe.edge.kind == "async"]
    assert drops and all(len(pe.path) == 2 for pe in drops)


def test_query_is_a_read_back_even_into_the_focal_hub() -> None:
    spec, _ = validate(example("high-level"))
    assert spec is not None
    kind = {(e.src, e.dst): e.kind for e in spec.edges}
    assert kind[("trino", "minio")] == "return"
    assert kind[("nifi", "minio")] == "accent"


def test_two_focal_nodes_is_an_error() -> None:
    data = copy.deepcopy(example("high-level"))
    data["highLevel"]["nodes"][0]["focal"] = True
    assert "LR-Y-high-level-001" in codes(data)


def test_unknown_phase_and_node_in_sources_phase() -> None:
    data = copy.deepcopy(example("high-level"))
    data["highLevel"]["nodes"][0]["phase"] = "Nowhere"
    data["highLevel"]["nodes"][1]["phase"] = "Data sources"
    assert codes(data).count("LR-Y-high-level-003") == 2


def test_crosscut_emits_no_edges() -> None:
    data = copy.deepcopy(example("high-level"))
    data["highLevel"]["connections"].append({"from": "identity", "to": "nifi"})
    assert "LR-Y-high-level-004" in codes(data)


def test_concerns_pair_one_to_one() -> None:
    data = copy.deepcopy(example("high-level"))
    data["highLevel"]["concerns"].append({"label": "Observability"})
    assert "LR-Y-high-level-005" in codes(data)


def test_fit_builds_clean() -> None:
    data = copy.deepcopy(example("high-level"))
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("high-level"))
    data["size"] = "social-og"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
