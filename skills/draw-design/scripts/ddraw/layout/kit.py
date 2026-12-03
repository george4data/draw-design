"""Building blocks for type modules (`layout/types/<slug>.py`): theme-bound styles and cells.

Every style here goes through `emit.styles.render`, so only allowlisted keys and theme colours
are emitted (LR-T001 / LR-T002 stay green). Colours are named by theme role plus an optional
alpha (`("ink", 0.05)`), composited to opaque hex like the rest of the compiler.
"""

from __future__ import annotations

from ddraw.emit import styles
from ddraw.emit.mxgraph import esc
from ddraw.errors import DDError, Finding
from ddraw.ir import Box, ExtraCell, Page
from ddraw.text.measure import ceil4, round4, width
from ddraw.theme.model import Theme

Colour = tuple[str, float | None] | str  # "ink" | ("ink", 0.05) | "none" | "series:2" | "#rrggbb"

__all__ = [
    "Box",
    "ExtraCell",
    "box_style",
    "ceil4",
    "colour",
    "ellipse_style",
    "esc",
    "line_style",
    "over_capacity",
    "polyline_style",
    "rhythm",
    "round4",
    "text_html",
    "text_style",
    "theme_of",
    "tracked",
    "width",
]


def theme_of(page: Page) -> Theme:
    """The theme a page is being built with (set by the pipeline before layout)."""
    assert page.theme is not None, "the pipeline sets page.theme before layout"
    return page.theme


def colour(theme: Theme, c: Colour) -> str:
    if isinstance(c, tuple):
        return theme.c(c[0], c[1])
    if c == "none" or c.startswith("#"):
        return c
    if c.startswith("series:"):
        return theme.series(int(c.split(":", 1)[1]))
    return theme.c(c)


def box_style(
    theme: Theme,
    *,
    fill: Colour = "nodeFill",
    stroke: Colour = "ink",
    stroke_width: float = 1.0,
    radius: int | None = None,
    dashed: str = "",
    shape: str = "",
    base: str = "",
    extra: list[tuple[str, str]] | None = None,
    sketch: bool = False,
) -> str:
    """A rectangle (or `shape=`) with a theme fill and stroke. `radius=None` uses radius.md."""
    r = theme.raw["radius"]["md"] if radius is None else radius
    pairs: styles.Style = []
    if shape:
        pairs.append(("shape", shape))
    if r and not base:
        pairs += [("rounded", "1"), ("arcSize", str(r)), ("absoluteArcSize", "1")]
    else:
        pairs.append(("rounded", "0"))
    pairs += [
        ("whiteSpace", "wrap"),
        ("html", "1"),
        ("fillColor", colour(theme, fill)),
        ("strokeColor", colour(theme, stroke)),
        ("strokeWidth", styles.fmt(float(stroke_width))),
        ("shadow", "0"),
    ]
    if dashed:
        pairs += [("dashed", "1"), ("dashPattern", dashed)]
    if sketch:
        pairs += [("sketch", "1"), ("curveFitting", "1"), ("jiggle", "2")]
    pairs += extra or []
    return styles.render(base, pairs)


def ellipse_style(
    theme: Theme,
    *,
    fill: Colour = "nodeFill",
    stroke: Colour = "ink",
    stroke_width: float = 1.0,
    dashed: str = "",
    extra: list[tuple[str, str]] | None = None,
) -> str:
    pairs: styles.Style = [
        ("html", "1"),
        ("whiteSpace", "wrap"),
        ("fillColor", colour(theme, fill)),
        ("strokeColor", colour(theme, stroke)),
        ("strokeWidth", styles.fmt(float(stroke_width))),
        ("perimeter", "ellipsePerimeter"),
        ("shadow", "0"),
    ]
    if dashed:
        pairs += [("dashed", "1"), ("dashPattern", dashed)]
    return styles.render("ellipse", pairs + (extra or []))


def line_style(
    theme: Theme, stroke: Colour = ("ink", 0.12), stroke_width: float = 0.8, dashed: str = ""
) -> str:
    """A hairline drawn as a `line` vertex. Give the cell a box 8px tall (horizontal: the line runs
    through its middle) or set `("direction", "south")` via a vertical box 8px wide."""
    pairs: styles.Style = [
        ("html", "1"),
        ("strokeColor", colour(theme, stroke)),
        ("strokeWidth", styles.fmt(float(stroke_width))),
    ]
    if dashed:
        pairs += [("dashed", "1"), ("dashPattern", dashed)]
    return styles.render("line", pairs)


def polyline_style(
    theme: Theme,
    stroke: Colour = "ink",
    stroke_width: float = 1.0,
    *,
    dashed: str = "",
    curved: bool = False,
    end_arrow: str = "none",
    start_arrow: str = "none",
) -> str:
    """A decoration edge through `ExtraCell.points` (series line, sentiment curve, bone, ray).
    Straight segments between the points unless `curved` (draw.io spline through the waypoints)."""
    pairs: styles.Style = [
        ("edgeStyle", "none"),
        ("html", "1"),
        ("rounded", "0"),
        ("curved", "1" if curved else "0"),
        ("endArrow", end_arrow),
        ("startArrow", start_arrow),
        ("strokeColor", colour(theme, stroke)),
        ("strokeWidth", styles.fmt(float(stroke_width))),
    ]
    if end_arrow != "none":
        pairs += [("endFill", "1"), ("endSize", "6")]
    if dashed:
        pairs += [("dashed", "1"), ("dashPattern", dashed)]
    return styles.render("", pairs)


def text_style(
    theme: Theme,
    *,
    family: str = "mono",  # title | sans | mono | callout
    size: int = 8,
    color: Colour = "soft",
    align: str = "center",
    valign: str = "middle",
    bold: bool = False,
    italic: bool = False,
    wrap: bool = False,
    extra: list[tuple[str, str]] | None = None,
) -> str:
    style_bits = (1 if bold else 0) | (2 if italic else 0)
    pairs: styles.Style = [
        ("html", "1"),
        ("whiteSpace", "wrap" if wrap else "nowrap"),
        ("align", align),
        ("verticalAlign", valign),
        ("fontFamily", theme.font(family)),
        ("fontSize", str(size)),
        ("fontColor", colour(theme, color)),
        ("spacing", "0"),
        ("fillColor", "none"),
        ("strokeColor", "none"),
    ]
    if style_bits:
        pairs.append(("fontStyle", str(style_bits)))
    return styles.render("text", pairs + (extra or []))


def tracked(text: str, em: float = 0.14) -> str:
    """Upper-case eyebrow text with letter-spacing, as HTML (set `html=True` on the cell)."""
    return f'<span style="letter-spacing:{em}em">{esc(text)}</span>'


def text_html(lines: list[str], *, line_height: float = 1.6) -> str:
    """Several escaped lines in one text cell (set `html=True`)."""
    body = "<br>".join(esc(x) for x in lines)
    return f'<div style="line-height:{line_height}">{body}</div>'


def rhythm(total: float, n: int, cap: float, gap: float = 0) -> float:
    """Largest pitch on the 4px grid so n items (+ gaps) fit in total, capped at cap."""
    if n <= 0:
        return 0
    pitch = (total - gap * (n - 1)) / n
    return float(min(cap, int(pitch // 4) * 4))


def over_capacity(message: str, fix: str, pointer: str = "/size") -> DDError:
    """FR-034: never shrink text to fit; fail with a suggestion instead."""
    return DDError([Finding("LAYOUT-001", message, pointer=pointer, fix=fix)])
