"""DP security matrix: matrix checks, level styling, capacity and the level / connector lint."""

from __future__ import annotations

import copy
import re
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.layout import kit
from ddraw.layout.types.dp_security_matrix import STYLE, cell_id
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example

NAME = "dp-security-matrix"
P = "LR-Y-dp-security-matrix"


def codes(data: dict[str, Any]) -> dict[str, str]:
    _, findings = validate(data)
    return {f.code: f.severity for f in findings}


def test_example_cells_are_nodes_with_one_focal() -> None:
    spec, _ = validate(example(NAME))
    assert spec is not None
    assert len(spec.nodes) == 25
    assert [n.id for n in spec.nodes if n.focal] == ["bi-tool-external-partner"]
    first = spec.nodes[0]
    assert first.id == "object-storage-data-engineer"
    assert first.label == "Write" and first.meta["level"] == "rw"


def test_cell_ids() -> None:
    assert cell_id("MinIO · raw bucket", "Data Consumers") == "minio-raw-bucket-data-consumers"
    assert cell_id("3rd-party API", "Ops") == "c-3rd-party-api-ops"


def test_level_drives_fill_and_value_override_keeps_level() -> None:
    result = build(example(NAME))
    theme = result.theme
    admin = result.page.nodes["object-storage-administrator"]
    assert f"fillColor={kit.colour(theme, STYLE['full'][0])}" in admin.style
    focal = result.page.nodes["bi-tool-external-partner"]
    assert f"strokeColor={theme.c('accent')}" in focal.style
    assert "shared dashboards" in (focal.label or "")


def test_fourteen_components_fit_a_tall_preset_not_doc_inline() -> None:
    data = copy.deepcopy(example(NAME))
    comps = data["dpSecurityMatrix"]["components"]
    data["dpSecurityMatrix"]["components"] = comps + [
        {"name": f"Service {i}", "access": ["read", "none", "none", "full", "none"]} for i in range(9)
    ]
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
    data["size"] = "fit"
    assert [f.human() for f in build(data).findings if f.severity in ("error", "warn")] == []


def test_six_long_roles_are_over_capacity_at_doc_inline() -> None:
    data = copy.deepcopy(example(NAME))
    block = data["dpSecurityMatrix"]
    block["roles"].append({"name": "Platform Operations", "code": "GRP-PLATFORM-OPS"})
    for c in block["components"]:
        c["access"].append("read")
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
    data["size"] = "doc-wide"
    assert [f.human() for f in build(data).findings if f.severity in ("error", "warn")] == []


def test_checks() -> None:
    data = copy.deepcopy(example(NAME))
    data["dpSecurityMatrix"]["components"][0]["access"].pop()
    assert codes(data)[f"{P}-003"] == "error"

    data = copy.deepcopy(example(NAME))
    data["dpSecurityMatrix"]["cells"].append({"component": "Notebooks", "role": "Analyst", "focal": True})
    assert codes(data)[f"{P}-001"] == "error"

    data = copy.deepcopy(example(NAME))
    data["dpSecurityMatrix"]["cells"][0]["role"] = "Partner"
    assert codes(data)[f"{P}-005"] == "error"

    data = copy.deepcopy(example(NAME))
    data["dpSecurityMatrix"]["components"][1]["name"] = "Object Storage"
    assert codes(data)[f"{P}-004"] == "error"

    data = copy.deepcopy(example(NAME))
    block = data["dpSecurityMatrix"]
    block["roles"] += [{"name": "Auditor"}, {"name": "Service account"}]
    for c in block["components"]:
        c["access"] += ["read", "rw"]
    assert codes(data)[f"{P}-002"] == "error"

    data = copy.deepcopy(example(NAME))
    data["edges"] = [{"id": "e1", "from": "a", "to": "b"}]
    assert f"{P}-006" in codes(data)

    data = copy.deepcopy(example(NAME))
    del data["dpSecurityMatrix"]
    assert codes(data)[f"{P}-000"] == "error"


def _swap_fill(xml: str, cid: str, fill: str) -> str:
    return re.sub(
        rf'(<UserObject[^>]*id="dd-{cid}"[^>]*>\s*<mxCell[^>]*fillColor=)([^;]+)',
        lambda m: m.group(1) + fill,
        xml,
    )


def test_lint_catches_wrong_level_styling_and_a_second_accent() -> None:
    result = build(example(NAME))
    theme = result.theme
    # a 'none' cell painted like 'full', and a second accent cell
    xml = _swap_fill(result.xml, "object-storage-analyst", kit.colour(theme, STYLE["full"][0]))
    xml = _swap_fill(xml, "notebooks-analyst", kit.colour(theme, STYLE["focal"][0]))
    found = {f.code for f in lint_text(xml, theme, "<test>")}
    assert {f"{P}-010", f"{P}-011"} <= found
