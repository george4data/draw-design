"""S3 computed inline stencils (PRD §12.3, §A.6, ADR 0008)."""

from __future__ import annotations

import base64
import urllib.parse
import xml.etree.ElementTree as ET
import zlib

from ddraw.layout.stencil import Path, bbox, compress, stencil_cell
from ddraw.lint.model import parse_style
from ddraw.theme.model import load_theme


def _inflate(payload: str) -> str:
    return urllib.parse.unquote(zlib.decompress(base64.b64decode(payload), -15).decode("ascii"))


def test_compress_round_trips_like_drawio() -> None:
    xml = '<shape w="10" h="5"><foreground><path><move x="0" y="0"/></path></foreground></shape>'
    assert _inflate(compress(xml)) == xml


def test_stencil_cell_is_relative_to_its_bounding_box() -> None:
    theme = load_theme()
    p = Path().move(100, 50).curve(160, 50, 160, 110, 220, 110).line(220, 140).line(100, 80).close()
    cell = stencil_cell("rib", "ribbon", [p], theme, fill=("accent", 0.25))
    assert (cell.box.x, cell.box.y, cell.box.w, cell.box.h) == (100, 50, 120, 90)
    assert cell.mark and cell.z == "back"
    _, style = parse_style(cell.style)
    shape = style["shape"]
    assert shape.startswith("stencil(") and shape.endswith(")")
    root = ET.fromstring(_inflate(shape[len("stencil(") : -1]))
    assert root.get("w") == "120" and root.get("h") == "90"
    fg = root.find("foreground")
    assert fg is not None
    move = fg.find("path/move")
    assert move is not None and (move.get("x"), move.get("y")) == ("0", "0")
    assert fg.find("fill") is not None  # stroke "none" → fill only


def test_polygon_and_bbox() -> None:
    p = Path.polygon([(0, 0), (40, 10), (20, 30)])
    assert [op for op, _ in p.ops] == ["move", "line", "line", "close"]
    b = bbox([p])
    assert (b.w, b.h) == (40, 30)
