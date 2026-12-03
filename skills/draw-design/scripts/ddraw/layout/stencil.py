"""Computed inline stencils (PRD §12.3 S3, §A.6, ADR 0008): filled paths draw.io cannot draw natively.

A type module describes a shape in **page coordinates** with `Path` (move / line / curve / arc /
close), then `stencil_cell` turns it into one `ExtraCell` whose box is the path's bounding box and
whose style is `shape=stencil(<compressed stencil XML>)`. Colours stay on the cell (`fillColor`,
`strokeColor`), so the theme and LR-T001 still apply, and the shape stays movable and resizable as
one cell (*Edit Shape* in draw.io shows the path).

    p = Path().move(x0, y0).curve(c1x, c1y, c2x, c2y, x1, y1).line(x1, y2).curve(...).close()
    page.extras.append(stencil_cell("ribbon-1", "ribbon", [p], theme, fill=("series:1", ...)))

Use it for sankey ribbons, radar fills, area fills and axonometric faces. Lines with no fill are
cheaper as `ExtraCell.points` polylines (`kit.polyline_style`).
"""

from __future__ import annotations

import base64
import urllib.parse
import zlib
from dataclasses import dataclass, field

from ddraw.emit import styles
from ddraw.ir import Box, ExtraCell, LegendSwatch
from ddraw.layout.kit import Colour, colour
from ddraw.theme.model import Theme

__all__ = ["Path", "compress", "stencil_cell", "stencil_style", "stencil_xml"]


def _n(v: float) -> str:
    """Compact, deterministic number formatting (2 decimals, no trailing zeros)."""
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


@dataclass
class Path:
    """One closed or open sub-path in page coordinates. Every op is (name, numbers)."""

    ops: list[tuple[str, tuple[float, ...]]] = field(default_factory=list)

    def move(self, x: float, y: float) -> Path:
        self.ops.append(("move", (x, y)))
        return self

    def line(self, x: float, y: float) -> Path:
        self.ops.append(("line", (x, y)))
        return self

    def curve(self, x1: float, y1: float, x2: float, y2: float, x3: float, y3: float) -> Path:
        """Cubic Bézier to (x3, y3) with control points (x1, y1), (x2, y2)."""
        self.ops.append(("curve", (x1, y1, x2, y2, x3, y3)))
        return self

    def quad(self, x1: float, y1: float, x2: float, y2: float) -> Path:
        self.ops.append(("quad", (x1, y1, x2, y2)))
        return self

    def arc(
        self, rx: float, ry: float, rotation: float, large: bool, sweep: bool, x: float, y: float
    ) -> Path:
        """SVG-style elliptical arc to (x, y). The bounding box uses only the end points, so keep
        arcs inside the box of the other points or add a `move` to the far extreme first."""
        self.ops.append(("arc", (rx, ry, rotation, float(large), float(sweep), x, y)))
        return self

    def close(self) -> Path:
        self.ops.append(("close", ()))
        return self

    @classmethod
    def polygon(cls, points: list[tuple[float, float]]) -> Path:
        p = cls().move(*points[0])
        for pt in points[1:]:
            p.line(*pt)
        return p.close()

    def points(self) -> list[tuple[float, float]]:
        """Every coordinate the path names (end and control points): its hull contains the path."""
        out: list[tuple[float, float]] = []
        for op, a in self.ops:
            if op in ("move", "line"):
                out.append((a[0], a[1]))
            elif op == "curve":
                out += [(a[0], a[1]), (a[2], a[3]), (a[4], a[5])]
            elif op == "quad":
                out += [(a[0], a[1]), (a[2], a[3])]
            elif op == "arc":
                out.append((a[5], a[6]))
        return out


def bbox(paths: list[Path]) -> Box:
    pts = [p for path in paths for p in path.points()]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return Box(min(xs), min(ys), max(max(xs) - min(xs), 1.0), max(max(ys) - min(ys), 1.0))


def stencil_xml(paths: list[Path], box: Box, *, fill: bool = True, stroke: bool = True) -> str:
    """The stencil for `paths` with coordinates relative to `box` (the cell's box)."""
    ox, oy = box.x, box.y
    body: list[str] = []
    for path in paths:
        body.append("<path>")
        for op, a in path.ops:
            if op == "move":
                body.append(f'<move x="{_n(a[0] - ox)}" y="{_n(a[1] - oy)}"/>')
            elif op == "line":
                body.append(f'<line x="{_n(a[0] - ox)}" y="{_n(a[1] - oy)}"/>')
            elif op == "curve":
                body.append(
                    f'<curve x1="{_n(a[0] - ox)}" y1="{_n(a[1] - oy)}" x2="{_n(a[2] - ox)}" '
                    f'y2="{_n(a[3] - oy)}" x3="{_n(a[4] - ox)}" y3="{_n(a[5] - oy)}"/>'
                )
            elif op == "quad":
                body.append(
                    f'<quad x1="{_n(a[0] - ox)}" y1="{_n(a[1] - oy)}" '
                    f'x2="{_n(a[2] - ox)}" y2="{_n(a[3] - oy)}"/>'
                )
            elif op == "arc":
                body.append(
                    f'<arc rx="{_n(a[0])}" ry="{_n(a[1])}" x-axis-rotation="{_n(a[2])}" '
                    f'large-arc-flag="{int(a[3])}" sweep-flag="{int(a[4])}" '
                    f'x="{_n(a[5] - ox)}" y="{_n(a[6] - oy)}"/>'
                )
            elif op == "close":
                body.append("<close/>")
        body.append("</path>")
    paint = "fillstroke" if fill and stroke else ("fill" if fill else "stroke")
    return (
        f'<shape w="{_n(box.w)}" h="{_n(box.h)}" aspect="variable" strokewidth="inherit">'
        f"<connections/><foreground>{_paint_each(body, paint)}</foreground></shape>"
    )


def _paint_each(body: list[str], paint: str) -> str:
    """`<path>…</path><fillstroke/>` per sub-path."""
    out: list[str] = []
    for part in body:
        out.append(part)
        if part == "</path>":
            out.append(f"<{paint}/>")
    return "".join(out)


def compress(xml: str) -> str:
    """draw.io `Graph.compress`: URI-encode, raw deflate, base64 (§A.6)."""
    encoded = urllib.parse.quote(xml, safe="~()*!.'-_")
    co = zlib.compressobj(9, zlib.DEFLATED, -15)
    raw = co.compress(encoded.encode("ascii")) + co.flush()
    return base64.b64encode(raw).decode("ascii")


def stencil_style(
    theme: Theme,
    stencil: str,
    *,
    fill: Colour = "nodeFill",
    stroke: Colour = "none",
    stroke_width: float = 1.0,
    dashed: str = "",
    extra: list[tuple[str, str]] | None = None,
) -> str:
    pairs: styles.Style = [
        ("shape", f"stencil({compress(stencil)})"),
        ("html", "1"),
        ("fillColor", colour(theme, fill)),
        ("strokeColor", colour(theme, stroke)),
        ("strokeWidth", styles.fmt(float(stroke_width))),
        ("shadow", "0"),
    ]
    if dashed:
        pairs += [("dashed", "1"), ("dashPattern", dashed)]
    return styles.render("", pairs + (extra or []))


def stencil_cell(
    cid: str,
    role: str,
    paths: list[Path],
    theme: Theme,
    *,
    fill: Colour = "nodeFill",
    stroke: Colour = "none",
    stroke_width: float = 1.0,
    dashed: str = "",
    z: str = "back",
    label: str = "",
    extra: list[tuple[str, str]] | None = None,
) -> ExtraCell:
    """One decoration cell drawing `paths` (page coordinates) in its bounding box. It is a data mark
    (exempt from the 4px grid): computed shapes rarely land on it."""
    box = bbox(paths)
    xml = stencil_xml(paths, box, fill=fill != "none", stroke=stroke != "none")
    style = stencil_style(
        theme, xml, fill=fill, stroke=stroke, stroke_width=stroke_width, dashed=dashed, extra=extra
    )
    return ExtraCell(cid, role, box, label=label, style=style, z=z, mark=True)


def stencil_swatch(
    theme: Theme,
    paths: list[Path],
    w: int = 20,
    h: int = 8,
    *,
    fill: Colour = "nodeFill",
    stroke: Colour = "none",
    stroke_width: float = 1.0,
    dashed: str = "",
) -> LegendSwatch:
    """A legend swatch (ADR 0015) drawing `paths` given in slot coordinates (0..w × 0..h): a ribbon,
    a filled area, a glyph draw.io has no shape for."""
    xml = stencil_xml(paths, Box(0, 0, w, h), fill=fill != "none", stroke=stroke != "none")
    style = stencil_style(theme, xml, fill=fill, stroke=stroke, stroke_width=stroke_width, dashed=dashed)
    return LegendSwatch(style, w, h)
