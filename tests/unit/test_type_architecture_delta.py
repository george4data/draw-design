"""Architecture delta type module: twin snapshots, iff-rules, generated ledger, status treatments."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def codes(data: dict[str, Any]) -> list[str]:
    _, findings = validate(data)
    return [f.code for f in findings]


def comp(data: dict[str, Any], cid: str) -> dict[str, Any]:
    found: dict[str, Any] = next(c for c in data["architectureDelta"]["components"] if c["id"] == cid)
    return found


def rel(data: dict[str, Any], rid: str) -> dict[str, Any]:
    found: dict[str, Any] = next(r for r in data["architectureDelta"]["relations"] if r["id"] == rid)
    return found


def test_snapshots_expand_into_twin_nodes() -> None:
    spec, _ = validate(example("architecture-delta"))
    assert spec is not None
    ids = [n.id for n in spec.nodes]
    assert "before-legacy" in ids and "after-legacy" not in ids
    assert "after-queue" in ids and "before-queue" not in ids
    edges = {e.id: (e.src, e.dst) for e in spec.edges}
    assert edges["before-r2"] == ("before-api", "before-legacy")
    assert edges["after-r2"] == ("after-api", "after-queue")


def test_after_reuses_before_coordinates() -> None:
    result = build(example("architecture-delta"))
    n = result.page.nodes
    dx = n["after-storefront"].box.x - n["before-storefront"].box.x
    assert n["after-db"].box.x - n["before-db"].box.x == dx
    assert n["after-api"].box.y == n["before-api"].box.y
    assert n["after-worker"].box.x - n["before-worker"].box.x != dx  # moved


def test_ledger_is_generated_from_statuses() -> None:
    result = build(example("architecture-delta"))
    rows = [x.user for x in result.page.extras if x.role == "ledger-change"]
    pairs = [(u["dd-change"], u["dd-target"]) for u in rows]
    assert pairs == [
        ("CHANGED", "api"),
        ("REMOVED", "legacy"),
        ("ADDED", "queue"),
        ("MOVED", "worker"),
        ("REWIRED", "r2"),
        ("REMOVED", "r3"),
        ("ADDED", "r4"),
    ]


def test_status_treatments() -> None:
    result = build(example("architecture-delta"))
    n = result.page.nodes
    assert "dashPattern=4 4" in n["before-legacy"].style
    assert "dashPattern=1 3" in n["after-worker"].style
    roles = {x.role for x in result.page.extras}
    assert {"changed-rule", "added-outline", "ledger-text"} <= roles
    r2 = next(pe for pe in result.page.edges if pe.edge.id == "after-r2")
    assert ("dashPattern", "1 3") in r2.style_overrides


def test_moved_iff_position_differs() -> None:
    data = copy.deepcopy(example("architecture-delta"))
    comp(data, "worker")["status"] = "unchanged"
    assert "LR-Y-architecture-delta-001" in codes(data)
    data = copy.deepcopy(example("architecture-delta"))
    del comp(data, "worker")["atAfter"]
    assert "LR-Y-architecture-delta-001" in codes(data)


def test_changed_iff_signature_differs() -> None:
    data = copy.deepcopy(example("architecture-delta"))
    del comp(data, "api")["sublabelAfter"]
    assert "LR-Y-architecture-delta-002" in codes(data)
    data = copy.deepcopy(example("architecture-delta"))
    comp(data, "db")["labelAfter"] = "Orders DB"
    assert "LR-Y-architecture-delta-002" in codes(data)


def test_rewired_iff_endpoints_differ() -> None:
    data = copy.deepcopy(example("architecture-delta"))
    rel(data, "r1")["toAfter"] = "queue"
    assert "LR-Y-architecture-delta-003" in codes(data)
    data = copy.deepcopy(example("architecture-delta"))
    del rel(data, "r2")["toAfter"]
    c = codes(data)
    assert "LR-Y-architecture-delta-003" in c and "LR-Y-architecture-delta-004" in c


def test_relation_to_a_missing_component() -> None:
    data = copy.deepcopy(example("architecture-delta"))
    rel(data, "r3")["status"] = "unchanged"
    assert "LR-Y-architecture-delta-004" in codes(data)


def test_grid_collision_and_focal_budget() -> None:
    data = copy.deepcopy(example("architecture-delta"))
    comp(data, "db")["at"] = [1, 0]
    comp(data, "db")["focal"] = True
    c = codes(data)
    assert "LR-Y-architecture-delta-006" in c and "LR-Y-architecture-delta-008" in c


def test_ledger_budget() -> None:
    data = copy.deepcopy(example("architecture-delta"))
    comp(data, "storefront")["status"] = "changed"
    comp(data, "storefront")["sublabelAfter"] = "web:v2"
    comp(data, "db")["status"] = "changed"
    comp(data, "db")["sublabelAfter"] = "PostgreSQL 16"
    assert "LR-Y-architecture-delta-005" in codes(data)


def test_lint_flags_drift_without_moved() -> None:
    result = build(example("architecture-delta"))
    xml = result.xml.replace('dd-id="after-db"', 'dd-id="after-db" dd-drift="1"')
    # Shift the After database 40px right in the file: lint must notice the unmarked move.
    start = xml.index('dd-id="after-db"')
    geo = xml.index('<mxGeometry x="', start) + len('<mxGeometry x="')
    end = xml.index('"', geo)
    xml = xml[:geo] + str(int(float(xml[geo:end])) + 40) + xml[end:]
    findings = lint_text(xml, result.theme, "<test>")
    assert any(f.code == "LR-Y-architecture-delta-001" for f in findings)


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("architecture-delta"))
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
