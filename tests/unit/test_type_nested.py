"""Nested type module: concentric levels, accent on one level, core node and checks."""

from __future__ import annotations

import copy
import itertools
import re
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


def test_levels_nest_as_child_cells_with_even_insets() -> None:
    result = build(example("nested"))
    rings = [x for x in result.page.extras if x.role == "level"]
    assert [x.id for x in rings] == [
        "level-global",
        "level-vault",
        "level-business",
        "level-marketing",
        "level-project",
    ]
    assert rings[0].parent == ""
    for outer, inner in itertools.pairwise(rings):
        assert inner.parent == outer.id
        assert (inner.box.x, inner.box.y) == (32, 36)
        assert inner.box.w == outer.box.w - 64 and inner.box.h == outer.box.h - 72


def test_accent_on_exactly_the_focal_level() -> None:
    result = build(example("nested"))
    accent = result.theme.c("accent")
    rings = [x for x in result.page.extras if x.role == "level"]
    stroked = [x.id for x in rings if f"strokeColor={accent}" in x.style]
    assert stroked == ["level-project"]


def test_focal_can_sit_on_an_outer_level() -> None:
    data = copy.deepcopy(example("nested"))
    data["nested"]["levels"][4].pop("focal")
    data["nested"]["levels"][2]["focal"] = True
    result = build(data)
    accent = result.theme.c("accent")
    stroked = [x.id for x in result.page.extras if x.role == "level" and f"strokeColor={accent}" in x.style]
    assert stroked == ["level-business"]
    assert not result.page.nodes["project"].node.focal


def test_core_node_is_the_innermost_title() -> None:
    spec, _ = validate(example("nested"))
    assert spec is not None
    assert [(n.id, n.label, n.focal) for n in spec.nodes] == [("project", "PROJECT GUIDANCE", True)]
    data = copy.deepcopy(example("nested"))
    data["callouts"] = [{"text": "no imports, no configuration", "target": "project"}]
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_file_glyphs_and_labels_are_children() -> None:
    root = ET.fromstring(build(example("nested")).xml)
    glyphs = [u for u in root.iter("UserObject") if u.get("dd-role") == "file-glyph"]
    assert len(glyphs) == 4
    assert all(u.find("mxCell").get("parent", "").startswith("dd-level-") for u in glyphs)  # type: ignore[union-attr]


@pytest.mark.parametrize("size", ["fit", "doc-inline", "social-og"])
def test_other_sizes_build_clean(size: str) -> None:
    data = copy.deepcopy(example("nested"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_two_focal_levels() -> None:
    data = copy.deepcopy(example("nested"))
    data["nested"]["levels"][0]["focal"] = True
    assert "LR-Y-nested-001" in codes(data)


def test_too_many_levels() -> None:
    data = copy.deepcopy(example("nested"))
    data["nested"]["levels"][0:0] = [{"id": f"x{i}", "label": f"x{i}"} for i in range(2)]
    assert "LR-Y-nested-002" in codes(data)


def test_two_levels_warn() -> None:
    data = copy.deepcopy(example("nested"))
    data["nested"]["levels"] = data["nested"]["levels"][3:]
    _, findings = validate(data)
    assert any(f.code == "LR-Y-nested-003" and f.severity == "warn" for f in findings)


def test_title_on_an_outer_level() -> None:
    data = copy.deepcopy(example("nested"))
    data["nested"]["levels"][1]["title"] = "Vault"
    assert "LR-Y-nested-004" in codes(data)


def test_generic_blocks_refused() -> None:
    data = copy.deepcopy(example("nested"))
    data["edges"] = [{"from": "a", "to": "b"}]
    assert "LR-Y-nested-005" in codes(data)


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("nested"))
    data["size"] = "social-og"
    data["nested"]["levels"].insert(0, {"id": "root", "label": "/"})
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def test_lint_flags_uneven_insets_and_second_accent_level() -> None:
    result = build(example("nested"))
    xml = result.xml
    # Move the business level 8px right inside its parent, and mark a second level focal.
    m = re.search(r'(id="dd-level-business"><mxCell[^>]*><mxGeometry x=")(\d+)', xml)
    assert m is not None
    xml = xml[: m.start(2)] + str(int(m.group(2)) + 8) + xml[m.end(2) :]
    xml = xml.replace('dd-level="1"', 'dd-level="1" dd-focal="1"', 1)
    found = {f.code for f in lint_text(xml, result.theme, "<test>")}
    assert {"LR-Y-nested-006", "LR-Y-nested-001"} <= found
