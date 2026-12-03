"""The per-type module plug-in point (ADR 0014): block schemas, hooks, decoration cells."""

from __future__ import annotations

import copy
import json
import xml.etree.ElementTree as ET

from ddraw import registry
from ddraw.layout.types import block_key, module_for
from ddraw.pipeline import build
from ddraw.spec.validate import spec_schema, validate
from helpers import SKILL, example


def test_block_key_is_camel_case() -> None:
    assert block_key("steps") == "steps"
    assert block_key("db-schema") == "dbSchema"
    assert block_key("org-chart") == "orgChart"


def test_every_block_schema_is_merged_and_owned_by_a_type() -> None:
    props = spec_schema()["properties"]
    for path in (SKILL / "schemas" / "blocks").glob("*.json"):
        assert path.stem in registry.types(), f"{path.name} has no type"
        assert block_key(path.stem) in props
        json.loads(path.read_text(encoding="utf-8"))


def test_every_shipped_type_module_imports() -> None:
    for t in registry.shipped():
        module_for(t.slug)  # None is fine (engine-only types); an import error is not


def test_unknown_block_field_is_a_schema_error() -> None:
    data = copy.deepcopy(example("steps"))
    data["steps"]["stages"][0]["colour"] = "red"
    spec, findings = validate(data)
    assert spec is None
    assert any(f.code == "SPEC-002" and f.pointer == "/steps/stages/0/colour" for f in findings)


def test_another_types_block_is_refused() -> None:
    data = copy.deepcopy(example("architecture"))
    data["steps"] = example("steps")["steps"]
    spec, findings = validate(data)
    assert spec is None
    assert any(f.code == "SPEC-013" and f.pointer == "/steps" for f in findings)


def test_prepare_expands_block_into_nodes() -> None:
    spec, _ = validate(example("steps"))
    assert spec is not None
    assert [n.id for n in spec.nodes] == ["frame", "research", "synth", "decide", "ship"]
    assert [n.id for n in spec.nodes if n.focal] == ["synth"]


def test_type_check_runs() -> None:
    data = copy.deepcopy(example("steps"))
    data["steps"]["stages"][0]["focal"] = True
    spec, findings = validate(data)
    assert spec is None
    assert any(f.code == "LR-Y-steps-001" for f in findings)


def test_decoration_cells_are_marked_and_not_nodes() -> None:
    xml = build(example("steps")).xml
    root = ET.fromstring(xml)
    deco = [u for u in root.iter("UserObject") if u.get("dd-deco") == "1"]
    assert deco and all(u.get("dd-role") not in ("step", "backend") for u in deco)
    nodes = [u for u in root.iter("UserObject") if u.get("dd-role") == "step"]
    assert len(nodes) == 5


def test_steps_over_capacity_fails_instead_of_shrinking() -> None:
    from ddraw.errors import DDError

    data = copy.deepcopy(example("steps"))
    data["size"] = "social-og"
    for s in data["steps"]["stages"]:
        s["title"] = "Gather the evidence base"
    try:
        build(data)
    except DDError as exc:
        assert exc.findings[0].code == "LAYOUT-001"
    else:
        raise AssertionError("expected LAYOUT-001")


def test_bottom_callout_stays_inside_safe_area_without_legend() -> None:
    data = copy.deepcopy(example("steps"))
    data["callouts"] = [{"text": "Synthesis is the hard part", "target": "synth", "corner": "br"}]
    result = build(data)
    assert not [f for f in result.findings if f.code == "LR-G003"], [f.human() for f in result.findings]


def test_decoration_polyline_is_a_free_edge_lint_ignores(monkeypatch: object) -> None:
    import pytest

    from ddraw.ir import Box, ExtraCell
    from ddraw.layout import kit

    mod = module_for("steps")
    assert mod is not None
    orig = mod.layout

    def layout(page, area, fit):  # type: ignore[no-untyped-def]
        orig(page, area, fit)
        theme = kit.theme_of(page)
        page.extras.append(
            ExtraCell(
                "curve",
                "series",
                Box(0, 0, 0, 0),
                style=kit.polyline_style(theme, "accent", 1.8, curved=True),
                points=[(area.x, area.y), (area.x + 40, area.y + 8), (area.x + 80, area.y)],
                z="back",
            )
        )

    assert isinstance(monkeypatch, pytest.MonkeyPatch)
    monkeypatch.setattr(mod, "layout", layout)
    result = build(example("steps"))
    root = ET.fromstring(result.xml)
    (curve,) = [u for u in root.iter("UserObject") if u.get("id") == "dd-curve"]
    cell = curve.find("mxCell")
    assert cell is not None and cell.get("edge") == "1" and not cell.get("source")
    pts = {p.get("as") for p in cell.iter("mxPoint")}
    assert {"sourcePoint", "targetPoint"} <= pts
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
