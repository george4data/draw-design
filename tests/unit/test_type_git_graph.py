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
    return copy.deepcopy(example("git-graph"))


def _commit(data: dict[str, Any], cid: str) -> dict[str, Any]:
    c: dict[str, Any] = next(c for c in data["gitGraph"]["commits"] if c["id"] == cid)
    return c


def test_example_builds_clean_at_fit() -> None:
    data = _base()
    data["size"] = "fit"
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_commits_sit_on_the_lane_and_column_grid() -> None:
    page = build(_base()).page
    n = page.nodes
    assert n["c0"].box.cy == n["m1"].box.cy == n["m2"].box.cy
    pitch = n["c1"].box.cx - n["c0"].box.cx
    assert n["m2"].box.cx - n["c0"].box.cx == 8 * pitch
    assert all(pn.box.w == pn.box.h == 16 for pn in n.values())
    assert {x.role for x in page.extras} >= {"rail", "lane-label", "merge-ring", "tag", "axis-label"}


def test_connectors_are_elbows_without_arrowheads() -> None:
    page = build(_base()).page
    paths = {(pe.edge.src, pe.edge.dst): pe.path for pe in page.edges}
    n = page.nodes
    # Branch: vertical at the parent column, then horizontal on the child lane.
    assert paths[("c0", "c1")] == [
        (n["c0"].box.cx, n["c0"].box.bottom),
        (n["c0"].box.cx, n["c1"].box.cy),
        (n["c1"].box.x, n["c1"].box.cy),
    ]
    # Merge: horizontal on the source lane, then vertical into the merge dot.
    assert paths[("c2", "m1")] == [
        (n["c2"].box.right, n["c2"].box.cy),
        (n["m1"].box.cx, n["c2"].box.cy),
        (n["m1"].box.cx, n["m1"].box.bottom),
    ]
    assert sum(1 for pe in page.edges if pe.edge.dst == "m1") == 2
    assert all(("endArrow", "none") in pe.style_overrides for pe in page.edges)
    for pe in page.edges:
        xs = [p[0] for p in pe.path]
        assert xs == sorted(xs), "connectors never run right to left"


def test_at_most_two_focal_commits() -> None:
    data = _base()
    _commit(data, "c3")["focal"] = True
    assert "LR-Y-git-graph-001" in _codes(data)


def test_unknown_lane_and_parent() -> None:
    data = _base()
    _commit(data, "c1")["lane"] = "nope"
    assert "LR-Y-git-graph-002" in _codes(data)
    data = _base()
    _commit(data, "m1")["merge"] = ["c0", "zz"]
    assert "LR-Y-git-graph-002" in _codes(data)


def test_two_commits_on_one_cell() -> None:
    data = _base()
    _commit(data, "c2")["column"] = 1
    assert "LR-Y-git-graph-003" in _codes(data)


def test_parent_must_be_earlier() -> None:
    data = _base()
    _commit(data, "r0")["parent"] = "m2"
    assert "LR-Y-git-graph-004" in _codes(data)


def test_merge_parents_on_different_lanes() -> None:
    data = _base()
    _commit(data, "m2")["merge"] = ["c0", "c3"]
    assert "LR-Y-git-graph-005" in _codes(data)


def test_branch_needs_a_branch_point() -> None:
    data = _base()
    _commit(data, "c1").pop("parent")
    assert "LR-Y-git-graph-006" in _codes(data)


def test_shared_runs_and_pass_through_are_refused() -> None:
    data = _base()
    # Cut the release from c0 as well: two verticals at column 0 share a run.
    _commit(data, "r0")["parent"] = "c0"
    assert "LR-Y-git-graph-007" in _codes(data)
    data = _base()
    # The feature merge would run along main through c3 if the merge sat after it on main.
    data["gitGraph"]["commits"].append({"id": "x1", "lane": "billing", "column": 9, "parent": "c2"})
    _commit(data, "m2")["merge"] = ["c3", "c2"]
    assert "LR-Y-git-graph-007" in _codes(data)


def test_free_edges_are_refused() -> None:
    data = _base()
    data["edges"] = [{"id": "x", "from": "c0", "to": "c1"}]
    assert "LR-Y-git-graph-009" in _codes(data)


def test_colliding_labels_fail_instead_of_shrinking() -> None:
    data = _base()
    data["size"] = "doc-inline"
    _commit(data, "c1")["label"] = "billing-schema"
    _commit(data, "c2")["label"] = "billing-webhook"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
