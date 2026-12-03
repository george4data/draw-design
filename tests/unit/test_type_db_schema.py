"""Database schema type module (layout/types/db_schema.py): row-level FK ports, chips, checks."""

from __future__ import annotations

import copy
import xml.etree.ElementTree as ET
from typing import Any

import pytest

from ddraw.errors import DDError
from ddraw.pipeline import build
from ddraw.spec.validate import validate
from helpers import example


def _codes(data: dict[str, Any]) -> set[str]:
    _, findings = validate(data)
    return {f.code for f in findings}


@pytest.mark.parametrize("size", ["fit", "doc-wide"])
def test_builds_clean(size: str) -> None:
    data = example("db-schema")
    data["size"] = size
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []


def test_cascade_is_accent_and_its_table_is_focal() -> None:
    spec, _ = validate(example("db-schema"))
    assert spec is not None
    assert [e.id for e in spec.edges if e.kind == "accent"] == ["fk-2"]
    assert [n.id for n in spec.nodes if n.focal] == ["order-items"]
    assert [z.id for z in spec.zones] == ["schema-billing"]
    assert next(n for n in spec.nodes if n.id == "invoices").zone == "schema-billing"


def test_fk_edges_attach_at_row_centres() -> None:
    result = build(example("db-schema"))
    page = result.page
    for pe in page.edges:
        for port, nid in ((pe.src_port, pe.edge.src), (pe.dst_port, pe.edge.dst)):
            assert port is not None and port.side in ("left", "right")
            rel = port.y - page.nodes[nid].box.y
            assert rel > 40  # below the header: a column row, not the table box
    fk1 = next(pe for pe in page.edges if pe.edge.id == "fk-1")
    assert fk1.src_port is not None and fk1.dst_port is not None
    assert fk1.src_port.y == fk1.dst_port.y  # aligned rows: one straight line
    assert len(fk1.path) == 2


def test_chips_and_labels() -> None:
    root = ET.fromstring(build(example("db-schema")).xml)
    chips = [u.get("label", "") for u in root.iter("UserObject") if u.get("dd-role") == "chip"]
    assert any("FK" in c for c in chips)  # derived from foreignKeys
    assert sum("TABLE" in c for c in chips) == 5
    labels = [u.get("label", "") for u in root.iter("UserObject") if u.get("dd-role") == "edge"]
    assert any("ON DELETE CASCADE" in x for x in labels)


def test_too_many_rows_is_an_error() -> None:
    data = copy.deepcopy(example("db-schema"))
    data["dbSchema"]["tables"][0]["columns"] += [{"name": f"c{i}", "type": "text"} for i in range(6)]
    assert "LR-Y-db-schema-001" in _codes(data)


def test_unknown_fk_column_is_an_error() -> None:
    data = copy.deepcopy(example("db-schema"))
    data["dbSchema"]["foreignKeys"][0]["to"] = "customers.uuid"
    data2 = copy.deepcopy(example("db-schema"))
    data2["dbSchema"]["foreignKeys"][0]["to"] = "people.id"
    assert "LR-Y-db-schema-002" in _codes(data)
    assert "LR-Y-db-schema-002" in _codes(data2)


def test_unlabelled_fk_warns() -> None:
    data = copy.deepcopy(example("db-schema"))
    data["dbSchema"]["foreignKeys"][0].pop("onDelete")
    assert "LR-Y-db-schema-003" in _codes(data)


def test_two_cascades_need_a_focal_choice() -> None:
    data = copy.deepcopy(example("db-schema"))
    data["dbSchema"]["foreignKeys"][3]["onDelete"] = "cascade"
    assert "LR-Y-db-schema-005" in _codes(data)
    data["dbSchema"]["foreignKeys"][3]["focal"] = True
    spec, _ = validate(data)
    assert spec is not None
    assert [e.id for e in spec.edges if e.kind == "accent"] == ["fk-4"]


def test_name_without_schema_and_chip_noise_warn() -> None:
    data = copy.deepcopy(example("db-schema"))
    data["dbSchema"]["tables"][0]["name"] = "customers"
    t = data["dbSchema"]["tables"][1]
    for c in t["columns"]:
        c["constraints"] = ["NN", "UQ"]
    codes = _codes(data)
    assert {"LR-Y-db-schema-006", "LR-Y-db-schema-008"} <= codes


def test_too_many_indexes_warn() -> None:
    data = copy.deepcopy(example("db-schema"))
    data["dbSchema"]["tables"][1]["indexes"] = ["a", "b", "c", "d"]
    assert "LR-Y-db-schema-007" in _codes(data)


def test_over_capacity_fails_instead_of_shrinking() -> None:
    data = copy.deepcopy(example("db-schema"))
    data["size"] = "doc-inline"
    with pytest.raises(DDError) as exc:
        build(data)
    assert exc.value.findings[0].code == "LAYOUT-001"
