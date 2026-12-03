"""Quadrant type: standard items and the consultant variant."""

from __future__ import annotations

import copy
import re
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def codes(data: dict[str, Any]) -> dict[str, str]:
    _, findings = validate(data)
    return {f.code: f.severity for f in findings}


def noisy(data: dict[str, Any]) -> list[str]:
    return [f.human() for f in build(data).findings if f.severity in ("error", "warn")]


def consultant() -> dict[str, Any]:
    return {
        "ddVersion": 1,
        "type": "quadrant",
        "variant": "consultant",
        "size": "doc-wide",
        "title": "Workplace 2030",
        "description": "Four named futures across where work happens and how much AI carries it.",
        "quadrant": {
            "x": ["Human", "AI"],
            "y": ["In-person", "Remote"],
            "cells": [
                {
                    "id": "distributed",
                    "quadrant": "tl",
                    "title": "Distributed humans",
                    "description": ["Async-first"],
                },
                {"id": "agents", "quadrant": "tr", "title": "Agent teams", "focal": True},
                {"id": "office", "quadrant": "bl", "title": "Office classic"},
                {"id": "smart", "quadrant": "br", "title": "In-person + AI"},
            ],
        },
    }


def test_example_items_are_nodes() -> None:
    spec, _ = validate(example("quadrant"))
    assert spec is not None
    assert len(spec.nodes) == 8
    assert [n.id for n in spec.nodes if n.focal] == ["schematic"]


def test_example_builds_clean_at_fit() -> None:
    data = example("quadrant")
    data["size"] = "fit"
    assert noisy(data) == []


@pytest.mark.parametrize("size", ["doc-wide", "fit"])
def test_consultant_builds_clean(size: str) -> None:
    data = consultant()
    data["size"] = size
    assert noisy(data) == []


def test_consultant_corner_tags_match_the_axis_words() -> None:
    xml = build(consultant()).xml
    assert "02 · REMOTE / AI" in xml and "03 · IN-PERSON / HUMAN" in xml


def test_consultant_is_over_capacity_at_doc_inline() -> None:
    data = consultant()
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_item_on_the_axis_line() -> None:
    data = copy.deepcopy(example("quadrant"))
    data["quadrant"]["items"][1]["x"] = 51
    assert "LR-Y-quadrant-003" in codes(data)


def test_focal_rules() -> None:
    data = copy.deepcopy(example("quadrant"))
    data["quadrant"]["items"][2]["focal"] = True
    assert codes(data)["LR-Y-quadrant-001"] == "error"
    data = copy.deepcopy(example("quadrant"))
    data["quadrant"]["items"][0]["focal"] = False
    del data["quadrant"]["focalQuadrant"]
    assert codes(data)["LR-Y-quadrant-001"] == "warn"
    data = consultant()
    data["quadrant"]["cells"][0]["focal"] = True
    assert codes(data)["LR-Y-quadrant-001"] == "error"


def test_too_many_items() -> None:
    data = copy.deepcopy(example("quadrant"))
    for i in range(5):
        data["quadrant"]["items"].append({"id": f"extra-{i}", "label": "x", "x": 10 + i, "y": 10})
    assert codes(data)["LR-Y-quadrant-002"] == "error"


def test_axis_words_are_single_words_without_modifiers() -> None:
    data = copy.deepcopy(example("quadrant"))
    data["quadrant"]["x"] = "High effort"
    spec, findings = validate(data)
    assert spec is None and any(f.code == "SPEC-007" for f in findings)
    data["quadrant"]["x"] = ["Low", "High"]
    assert codes(data)["LR-Y-quadrant-005"] == "warn"


def test_consultant_needs_double_ended_axes_and_cells() -> None:
    data = consultant()
    data["quadrant"]["x"] = "AI"
    assert "LR-Y-quadrant-004" in codes(data)
    data = consultant()
    data["quadrant"]["items"] = [{"id": "a", "label": "A", "x": 10, "y": 10}]
    assert "LR-Y-quadrant-007" in codes(data)
    data = consultant()
    data["quadrant"]["cells"][3]["quadrant"] = "tl"
    assert "LR-Y-quadrant-007" in codes(data)
    data = consultant()
    del data["variant"]
    assert "LR-Y-quadrant-007" in codes(data)


def test_unnamed_scenario_warns() -> None:
    data = consultant()
    data["quadrant"]["cells"][2]["title"] = "Scenario 3"
    assert codes(data)["LR-Y-quadrant-008"] == "warn"


def test_crowded_labels_fail_instead_of_overlapping() -> None:
    data = copy.deepcopy(example("quadrant"))
    data["quadrant"]["items"] = [
        {"id": f"i{i}", "label": "A rather long item label", "x": 70 + (i % 2), "y": 70 + (i // 2)}
        for i in range(8)
    ]
    data["quadrant"]["items"][0]["focal"] = True
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_catches_a_dot_dragged_onto_the_axis() -> None:
    result = build(example("quadrant"))
    root_x = re.search(r'id="dd-axis-y".*?<mxGeometry x="([0-9.]+)"', result.xml, re.S)
    assert root_x is not None
    axis_x = float(root_x.group(1)) + 4
    node = re.search(r'id="dd-changelog".*?<mxGeometry x="([0-9.]+)"', result.xml, re.S)
    assert node is not None
    rel = axis_x - float(node.group(1)) - 4
    xml = re.sub(
        r'(<UserObject[^>]*id="dd-changelog-dot"[^>]*>\s*<mxCell[^>]*>\s*<mxGeometry x=")([0-9.\-]+)',
        lambda m: m.group(1) + f"{rel:g}",
        result.xml,
    )
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert "LR-Y-quadrant-010" in found
