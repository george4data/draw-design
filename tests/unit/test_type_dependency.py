"""Dependency graph type module: ranks, fan-in badges, the one cycle and its checks."""

from __future__ import annotations

import copy
import itertools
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


def users(xml: str) -> list[ET.Element]:
    return list(ET.fromstring(xml).iter("UserObject"))


def test_example_ranks_and_badges() -> None:
    result = build(example("dependency"))
    cells = users(result.xml)
    badges = {u.get("id"): u.get("dd-fan-in") for u in cells if u.get("dd-role") == "fan-in"}
    assert badges["dd-shared-types-fan-in"] == "4"
    assert badges["dd-web-fan-in"] == "0"
    nodes = result.page.nodes
    rows = sorted({pn.box.y for pn in nodes.values()})
    assert len(rows) == 4 and all(b - a == 120 for a, b in itertools.pairwise(rows))
    assert nodes["db"].box.y == nodes["shared-types"].box.y  # place.rank shares the row
    assert all(pn.box.w >= 160 for pn in nodes.values())


def test_cycle_is_dashed_accent_outside_the_stack() -> None:
    result = build(example("dependency"))
    cyc = next(pe for pe in result.page.edges if pe.edge.kind == "accent")
    assert cyc.edge.label == "CYCLE"
    assert ("dashed", "1") in cyc.style_overrides
    boxes = [pn.box for pn in result.page.nodes.values()]
    xs = [p[0] for p in cyc.path]
    assert min(xs) < min(b.x for b in boxes) or max(xs) > max(b.right for b in boxes)


def test_treatments_leaf_and_external() -> None:
    nodes = build(example("dependency")).page.nodes
    assert nodes["tokens"].treatment == "store"
    assert nodes["zod"].treatment == "external"
    assert nodes["utils"].treatment == "backend"  # its only outgoing edge is the cycle


@pytest.mark.parametrize("size", ["fit", "slide-16x9"])
def test_other_sizes_build_clean(size: str) -> None:
    data = copy.deepcopy(example("dependency"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_same_rank_and_rank0_cycles_route() -> None:
    for src, dst in (("shared-types", "db"), ("utils", "admin"), ("tokens", "web")):
        data = copy.deepcopy(example("dependency"))
        data["edges"][-1] = {"from": src, "to": dst, "kind": "accent"}
        result = build(data)
        assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_two_accent_edges() -> None:
    data = copy.deepcopy(example("dependency"))
    data["edges"].append({"from": "zod", "to": "api", "kind": "accent"})
    assert "LR-Y-dependency-001" in codes(data)


def test_unmarked_cycle() -> None:
    data = copy.deepcopy(example("dependency"))
    data["edges"][-1].pop("kind")
    assert "LR-Y-dependency-002" in codes(data)


def test_accent_edge_that_closes_no_cycle() -> None:
    data = copy.deepcopy(example("dependency"))
    data["edges"].pop()
    data["edges"].append({"from": "zod", "to": "web", "kind": "accent"})
    data["edges"].append({"from": "web", "to": "admin", "kind": "accent"})
    found = codes(data)
    assert "LR-Y-dependency-003" in found


def test_focal_node_refused() -> None:
    data = copy.deepcopy(example("dependency"))
    data["nodes"][0]["focal"] = True
    assert "LR-Y-dependency-004" in codes(data)


def test_tree_shaped_data_warns() -> None:
    data = {
        "ddVersion": 1,
        "type": "dependency",
        "title": "t",
        "description": "A small tree-shaped graph.",
        "nodes": [{"id": i, "label": i} for i in ("a", "b", "c")],
        "edges": [{"from": "a", "to": "b"}, {"from": "a", "to": "c"}],
    }
    spec, findings = validate(data)
    assert spec is not None
    assert any(f.code == "LR-Y-dependency-005" and f.severity == "warn" for f in findings)


def test_too_many_ranks() -> None:
    data = copy.deepcopy(example("dependency"))
    data["nodes"][6]["place"] = {"rank": 6}
    assert "LR-Y-dependency-006" in codes(data)


def test_upward_forward_edge() -> None:
    data = copy.deepcopy(example("dependency"))
    data["nodes"][0]["place"] = {"rank": 3}  # web below what it depends on
    assert "LR-Y-dependency-007" in codes(data)


def test_external_without_version_warns() -> None:
    data = copy.deepcopy(example("dependency"))
    del data["nodes"][8]["sublabel"]
    assert "LR-Y-dependency-008" in codes(data)


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("dependency"))
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_reports_stale_badge_and_second_accent() -> None:
    result = build(example("dependency"))
    xml = result.xml.replace("&gt;4 IN&lt;", "&gt;5 IN&lt;")
    assert "&gt;5 IN&lt;" in xml
    xml = xml.replace('dd-kind="default"', 'dd-kind="accent"', 1)
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert {"LR-Y-dependency-009", "LR-Y-dependency-001"} <= found
