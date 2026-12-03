"""SBGN type module: bipartite species / process graph, arc markers, glyphs, checks and lint."""

from __future__ import annotations

import copy
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.lint.runner import lint_text
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> dict[str, str]:
    _spec, findings = validate(data)
    return {f.code: f.severity for f in findings}


def _variant() -> dict[str, Any]:
    """Every glyph and arc kind: modulation, reversible, a sink."""
    return {
        "ddVersion": 1,
        "type": "sbgn",
        "size": "doc-wide",
        "title": "CCD1 cleaves beta-carotene",
        "description": "CCD1 modulates the cleavage of beta-carotene; the ionone product is degraded.",
        "sbgn": {
            "compartment": {"id": "cyt", "label": "Cytosol"},
            "species": [
                {"id": "bcar", "label": "B-carotene", "focal": True},
                {"id": "ccd1", "label": "CCD1", "sublabel": "enzyme"},
                {"id": "b10", "label": "B-10-apo"},
                {"id": "bio", "label": "B-ionone"},
                {"id": "sink", "kind": "source-sink"},
            ],
            "processes": [{"id": "v1", "focal": True}, {"id": "v2"}, {"id": "v3"}],
            "arcs": [
                {"from": "bcar", "to": "v1", "kind": "consumption"},
                {"from": "ccd1", "to": "v1", "kind": "modulation"},
                {"from": "v1", "to": "b10", "kind": "production"},
                {"from": "b10", "to": "v2", "kind": "reversible"},
                {"from": "v2", "to": "bio", "kind": "production"},
                {"from": "bio", "to": "v3", "kind": "consumption"},
                {"from": "v3", "to": "sink", "kind": "production"},
            ],
        },
    }


def test_species_processes_and_compartment() -> None:
    spec, _ = validate(example("sbgn"))
    assert spec is not None
    roles = [n.role for n in spec.nodes]
    assert roles.count("macromolecule") == 7 and roles.count("process") == 6
    assert [z.id for z in spec.zones] == ["cyt"]
    assert all(n.zone == "cyt" for n in spec.nodes)
    assert len(spec.edges) == 16
    assert [n.id for n in spec.nodes if n.focal] == ["bcar", "v1"]


@pytest.mark.parametrize("size", ["doc-wide", "fit", "print-a3-landscape"])
def test_example_builds_clean(size: str) -> None:
    data = copy.deepcopy(example("sbgn"))
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_markers_and_glyphs() -> None:
    result = build(_variant())
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    users = {u.get("dd-id") or u.get("id"): u for u in ET.fromstring(result.xml).iter("UserObject")}

    def style(key: str) -> str:
        return users[key].find("mxCell").get("style") or ""  # type: ignore[union-attr]

    assert "endArrow=oval" in style("arc-2") and "endFill=0" in style("arc-2")  # modulation
    assert "startArrow=block" in style("arc-4") and "endArrow=block" in style("arc-4")  # reversible
    assert "startArrow=none" in style("arc-1")  # consumption
    proc = users["v1"].find("mxCell/mxGeometry")
    assert proc is not None and proc.get("width") == proc.get("height")
    assert style("sink").startswith("ellipse")
    assert "dd-sink-bar" in users  # the empty-set diagonal
    legend = {u.get("label", "") for u in users.values() if u.get("dd-role") == "legend"}
    assert any("MODULATION" in x for x in legend) and any("SOURCE" in x for x in legend)


def test_doc_inline_is_over_capacity() -> None:
    data = copy.deepcopy(example("sbgn"))
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"


def _arc(d: dict[str, Any], i: int, **kw: str) -> None:
    d["sbgn"]["arcs"][i].update(kw)


@pytest.mark.parametrize(
    ("patch", "code", "severity"),
    [
        # Bipartite: species → species and process → process are both refused.
        (lambda d: _arc(d, 0, to="b10", kind="consumption"), "LR-Y-sbgn-001", "error"),
        (lambda d: _arc(d, 2, to="v2", kind="production"), "LR-Y-sbgn-001", "error"),
        (lambda d: _arc(d, 0, to="nowhere"), "LR-Y-sbgn-002", "error"),
        (lambda d: _arc(d, 2, kind="consumption"), "LR-Y-sbgn-003", "error"),  # process → species
        (
            lambda d: _arc(d, 6, **{"from": "sink", "to": "v3", "kind": "modulation"}),
            "LR-Y-sbgn-004",
            "error",
        ),
        (lambda d: d["sbgn"]["arcs"].pop(6), "LR-Y-sbgn-005", "warn"),  # v3 produces nothing
        (
            lambda d: d["sbgn"]["species"].extend({"id": f"m{i}", "label": f"M{i}"} for i in range(4)),
            "LR-Y-sbgn-006",
            "error",
        ),
        (lambda d: d.update(nodes=[{"id": "x", "label": "X"}]), "LR-Y-sbgn-007", "error"),
    ],
)
def test_checks(patch: Any, code: str, severity: str) -> None:
    data = _variant()
    patch(data)
    codes = _codes(data)
    assert codes.get(code) == severity, codes


def test_lint_rechecks_the_bipartite_rule() -> None:
    root = ET.fromstring(build(_variant()).xml)
    arc = next(u for u in root.iter("UserObject") if u.get("dd-id") == "arc-1")
    cell = arc.find("mxCell")
    assert cell is not None
    cell.set("target", "dd-b10")  # B-carotene → B-10-apo: two species
    codes = {f.code for f in lint_text(ET.tostring(root, encoding="unicode"))}
    assert "LR-Y-sbgn-001" in codes
