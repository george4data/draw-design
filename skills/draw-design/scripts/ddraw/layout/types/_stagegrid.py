"""Shared stage-grid pieces for service-blueprint, journey, story-map and event-modeling.

Each of these types lays its content out as equal stage columns to the right of a left margin
that carries horizontal row labels (never rotated). This module holds the column maths, the
text / hairline decoration cells and the legend glyphs these types put in the page legend.
Private to those four types; other types should not import it.
"""

from __future__ import annotations

from typing import Any

from ddraw.emit import styles
from ddraw.ir import Box, ExtraCell, Legend, LegendSwatch, Page
from ddraw.layout import kit
from ddraw.layout.types import _tables as tb
from ddraw.theme.model import Theme

MARGIN = 96  # left margin for row labels
LegendEntry = tb.LegendEntry


def columns(
    area: Box, n: int, cap: float, gutter: float, fit: bool, *, margin: float = MARGIN
) -> tuple[float, float, list[float]]:
    """(x0, column width, column x positions). x0 is the left edge of the label margin; the
    grid is centred in the area unless `fit` (then it starts at area.x at its natural width)."""
    w = float(cap) if fit else kit.rhythm(area.w - margin, n, cap, gutter)
    total = margin + n * w + (n - 1) * gutter
    x0 = float(kit.round4(area.x + (0 if fit else (area.w - total) / 2)))
    xs = [x0 + margin + i * (w + gutter) for i in range(n)]
    return x0, w, xs


def need(have: float, want: float, what: str, fix: str, pointer: str) -> None:
    """LAYOUT-001 when text needs more room than the grid gives it (text never shrinks)."""
    if want > have:
        raise kit.over_capacity(f"{what} needs {want:.0f}px; it has {have:.0f}px", fix, pointer=pointer)


def text(
    page: Page,
    cid: str,
    role: str,
    box: Box,
    value: str,
    *,
    family: str = "sans",
    size: int = 12,
    color: kit.Colour = "ink",
    align: str = "center",
    bold: bool = False,
    track: float = 0.0,
    user: dict[str, str] | None = None,
) -> ExtraCell:
    """A text decoration cell. `track` > 0 renders upper-case tracked text (eyebrows, labels)."""
    theme = kit.theme_of(page)
    cell = ExtraCell(
        cid,
        role,
        box,
        label=kit.tracked(value.upper(), track) if track else value,
        html=bool(track),
        style=kit.text_style(theme, family=family, size=size, color=color, align=align, bold=bold),
        user=user or {},
    )
    page.extras.append(cell)
    return cell


def row_label(
    page: Page, cid: str, value: str, x0: float, y: float, h: float, margin: float = MARGIN
) -> None:
    """Mono 8px tracked upper-case label in the left margin, right-aligned, centred on the row."""
    text(
        page,
        cid,
        "row-label",
        Box(x0, y, margin - 16, h),
        value,
        family="mono",
        size=8,
        color="muted",
        align="right",
        track=0.14,
    )


def label_w(value: str, size: int = 8) -> float:
    """Width of a tracked mono label (eyebrow / row label)."""
    return kit.width(value.upper(), size, "mono", 0.14)


def hline(
    page: Page,
    cid: str,
    role: str,
    x0: float,
    x1: float,
    y: float,
    stroke: kit.Colour = ("ink", 0.12),
    width: float = 0.8,
    *,
    dashed: str = "",
    h: float = 8,
    z: str = "back",
    user: dict[str, str] | None = None,
) -> None:
    """A horizontal hairline through y (a `line` vertex `h` tall, centred on y)."""
    theme = kit.theme_of(page)
    page.extras.append(
        ExtraCell(
            cid,
            role,
            Box(x0, y - h / 2, x1 - x0, h),
            style=kit.line_style(theme, stroke, width, dashed),
            z=z,
            user=user or {},
        )
    )


def vline(
    page: Page,
    cid: str,
    role: str,
    x: float,
    y0: float,
    y1: float,
    stroke: kit.Colour = ("ink", 0.10),
    width: float = 0.8,
    *,
    dashed: str = "",
) -> None:
    """A vertical hairline through x (a `line` vertex 8px wide, direction south)."""
    theme = kit.theme_of(page)
    pairs: styles.Style = [
        ("html", "1"),
        ("strokeColor", kit.colour(theme, stroke)),
        ("strokeWidth", styles.fmt(float(width))),
        ("direction", "south"),
    ]
    if dashed:
        pairs += [("dashed", "1"), ("dashPattern", dashed)]
    page.extras.append(
        ExtraCell(cid, role, Box(x - 4, y0, 8, y1 - y0), style=styles.render("line", pairs), z="back")
    )


def card_html(
    page: Page,
    title: str,
    sub: str = "",
    *,
    bold: bool = True,
    color: kit.Colour = "ink",
    sub_color: kit.Colour = "muted",
    sub_first: bool = False,
    eyebrow: bool = False,
) -> str:
    """Name line (sans, node size) with an optional mono sublabel line under (or over) it.
    `eyebrow` renders the sublabel as an 8px tracked upper-case eyebrow."""
    theme, ramp = kit.theme_of(page), page.ramp
    weight = "600" if bold else "400"
    name = (
        f'<div style="font-family:{theme.font("sans")};font-weight:{weight};font-size:{ramp["node"]}px;'
        f'line-height:1.25;color:{kit.colour(theme, color)}">{kit.esc(title)}</div>'
    )
    if not sub:
        return name
    gap = "margin-bottom:6px" if sub_first else ("margin-top:6px" if eyebrow else "margin-top:4px")
    px = 8 if eyebrow else ramp["sublabel"]
    track = ";letter-spacing:0.14em" if eyebrow else ""
    subline = (
        f'<div style="font-family:{theme.font("mono")};font-size:{px}px;line-height:1.3;'
        f'{gap}{track};color:{kit.colour(theme, sub_color)}">{kit.esc(sub.upper() if eyebrow else sub)}</div>'
    )
    return subline + name if sub_first else name + subline


def card_style(
    page: Page,
    *,
    fill: kit.Colour,
    stroke: kit.Colour,
    stroke_width: float = 1.0,
    dashed: str = "",
    align: str = "center",
    pad: int = 12,
    radius: int = 4,
) -> str:
    theme = kit.theme_of(page)
    return kit.box_style(
        theme,
        fill=fill,
        stroke=stroke,
        stroke_width=stroke_width,
        radius=radius,
        dashed=dashed,
        extra=[
            ("align", align),
            ("verticalAlign", "middle"),
            ("spacingLeft", str(pad)),
            ("spacingRight", str(pad)),
            ("fontColor", theme.c("ink")),
        ],
    )


def name_w(page: Page, value: str, bold: bool = True) -> float:
    """Width of a node-size sans name (bold adds ~6% for the heavier weight)."""
    w = kit.width(value, int(page.ramp["node"]), "sans")
    return w * 1.06 if bold else w


def sub_w(page: Page, value: str) -> float:
    return kit.width(value, int(page.ramp["sublabel"]), "mono")


# ---------------------------------------------------------------- legend


def page_legend(page: Page, entries: list[LegendEntry]) -> Legend:
    """The entries as page legend keys (ADR 0015). Glyphs `head:<name>` are drawn by `_glyph` below;
    others by `_tables`."""
    return tb.page_legend(page, entries, _glyph)


def _glyph(theme: Theme, e: LegendEntry) -> list[LegendSwatch]:
    _, _, name = e.glyph.partition(":")
    boxes: dict[str, tuple[kit.Colour, kit.Colour, float, str]] = {
        "visible": ("nodeFill", "ink", 1.0, ""),
        "hidden": (("ink", 0.05), "muted", 1.0, ""),
        "focal": (("accent", 0.10), "accent", 1.0, ""),
        "risk": (("accent", 0.05), "accent", 1.0, "3 2"),
        "pain": (("accent", 0.05), ("accent", 0.50), 1.0, "3 2"),
        "command": ("nodeFill", "link", 1.2, ""),
        "event": ("nodeFill", "ink", 1.2, ""),
        "read-model": ("nodeFill", ("ink", 0.30), 1.2, ""),
        "focal-event": ("nodeFill", "accent", 1.2, ""),
    }
    if name in boxes:
        fill, stroke, sw, dash = boxes[name]
        return [
            LegendSwatch(
                kit.box_style(theme, fill=fill, stroke=stroke, stroke_width=sw, radius=2, dashed=dash)
            )
        ]
    lines: dict[str, tuple[kit.Colour, float]] = {
        "visibility": (("ink", 0.55), 2.0),
        "curve": ("muted", 1.5),
        "trough": ("accent", 1.5),
        "cut": ("accent", 1.5),
    }
    colour, sw = lines[name]
    dot = [(Box(6, 0, 8, 8), kit.ellipse_style(theme, fill=colour, stroke="none"))]
    return [
        LegendSwatch(kit.line_style(theme, colour, sw), overlay=dot if name in ("curve", "trough") else [])
    ]


def block(page_or_spec: Any, key: str) -> dict[str, Any]:
    raw: dict[str, Any] = (page_or_spec.spec if isinstance(page_or_spec, Page) else page_or_spec).raw[key]
    return raw
