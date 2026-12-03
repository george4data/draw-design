"""Chart axes (PRD §11.2 "axes"): scales, nice ticks, gridlines, tick labels and a chart legend strip.

Shared by chart type modules (bar, quadrant, heatmap; later line, scatter, waterfall):

- `nice_ticks(lo, hi)`: a zero-anchored domain cut into 4–6 intervals by the 1-2-5 rule.
- `LinearScale` maps data to pixels; `band_layout` places n equal bands on the 4px grid.
- `hline` / `vline` / `text`: decoration cells (gridlines, axis lines, tick labels).
- Chart keys (dots, ramps, series, lines) go in the page legend: the type's `legend_items` returns
  `ir.LegendEntry` keys with custom `LegendSwatch`es and an optional note (ADR 0015).

Data marks use exact computed positions (`ExtraCell(mark=True)`, exempt from the 4px grid);
everything structural here stays on the grid.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ddraw.emit import styles
from ddraw.ir import Box, ExtraCell
from ddraw.layout import kit
from ddraw.text.measure import ceil4, width
from ddraw.theme.model import Theme

MANTISSAS = (1, 2, 5)


@dataclass(frozen=True)
class Ticks:
    """A nice domain `[lo, hi]` cut into equal steps; `values` includes both ends."""

    lo: float
    hi: float
    step: float
    values: tuple[float, ...]
    decimals: int

    @property
    def intervals(self) -> int:
        return len(self.values) - 1

    def label(self, v: float, unit: str = "") -> str:
        return fmt_value(v, unit, self.decimals)


def _decimals(step: float) -> int:
    return max(0, -math.floor(math.log10(step) + 1e-9))


def nice_ticks(lo: float, hi: float, *, min_n: int = 4, max_n: int = 6, zero: bool = True) -> Ticks:
    """Ticks by the 1-2-5 rule with `min_n`–`max_n` intervals.

    With `zero` (the default, and the only honest choice for bars) the domain always contains 0:
    all-positive data anchors the floor at 0, all-negative data anchors the ceiling at 0, mixed
    data brackets both sides, and all-zero data falls back to `[0, 1]`. The domain follows the
    data's range, never its observed extremes (no truncated axis).
    """
    if not (math.isfinite(lo) and math.isfinite(hi)):
        raise ValueError("tick bounds must be finite")
    if lo > hi:
        lo, hi = hi, lo
    if zero:
        lo, hi = min(lo, 0.0), max(hi, 0.0)
    if lo == hi:
        lo, hi = (0.0, 1.0) if lo == 0 else (lo - abs(lo) / 2, hi + abs(hi) / 2)
    span = hi - lo
    exp = math.floor(math.log10(span / max_n)) - 1
    while True:
        for m in MANTISSAS:
            step = m * 10.0**exp
            k_lo = math.floor(lo / step + 1e-9)
            k_hi = math.ceil(hi / step - 1e-9)
            n = k_hi - k_lo
            if n > max_n:
                continue
            while n < min_n:  # pad on the side away from zero (the data's open side)
                if k_hi > 0 or k_lo == 0:
                    k_hi += 1
                else:
                    k_lo -= 1
                n += 1
            dec = _decimals(step)
            values = tuple(round(k * step, dec) for k in range(k_lo, k_hi + 1))
            return Ticks(values[0], values[-1], round(step, dec), values, dec)
        exp += 1


@dataclass(frozen=True)
class LinearScale:
    """Maps the data domain `[d0, d1]` onto the pixel range `[r0, r1]` (r1 < r0 for y up)."""

    d0: float
    d1: float
    r0: float
    r1: float

    def __call__(self, v: float) -> float:
        if self.d1 == self.d0:
            return self.r0
        return self.r0 + (v - self.d0) / (self.d1 - self.d0) * (self.r1 - self.r0)

    @property
    def per_unit(self) -> float:
        return abs(self.r1 - self.r0) / (self.d1 - self.d0) if self.d1 != self.d0 else 0.0


def grid_span(avail: float, intervals: int) -> int:
    """Largest axis length ≤ avail whose `intervals` equal steps all land on the 4px grid."""
    unit = 4 * intervals
    return int(avail // unit) * unit


@dataclass(frozen=True)
class Band:
    x: float  # left of the slot (pitch)
    pitch: float
    mark_x: float  # left of the mark inside the slot
    mark_w: float

    @property
    def cx(self) -> float:
        return self.x + self.pitch / 2


def band_layout(start: float, length: float, n: int, *, ratio: float = 0.64, cap: float = 176) -> list[Band]:
    """n equal slots from `start`, pitch on the 4px grid (≤ cap), each with a centred mark of about
    `ratio` × pitch whose left edge and width also stay on the grid."""
    pitch = min(cap, int(length / n // 4) * 4)
    gap = 8 * max(1, round(pitch * (1 - ratio) / 8))
    mark_w = pitch - gap
    return [Band(start + i * pitch, pitch, start + i * pitch + gap / 2, mark_w) for i in range(n)]


# ---------------------------------------------------------------- numbers


def fmt_number(v: float, decimals: int | None = None) -> str:
    """`72`, `0.25`, `12,400`, `-3.5`: no float noise, thousands grouped."""
    if decimals is None:
        decimals = 0 if float(v).is_integer() else min(3, len(repr(float(v)).split(".")[1]))
    s = f"{v:,.{decimals}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


PREFIX_UNITS = ("$", "€", "£", "¥")


def fmt_value(v: float, unit: str = "", decimals: int | None = None) -> str:
    """A number with its unit: currency symbols prefix (`$12`), everything else suffixes (`47%`)."""
    s = fmt_number(v, decimals)
    if not unit:
        return s
    if unit in PREFIX_UNITS:
        return f"-{unit}{s[1:]}" if s.startswith("-") else f"{unit}{s}"
    return f"{s}{unit}" if unit == "%" else f"{s} {unit}"


def data_attr(v: float) -> str:
    """Canonical string for a `dd-value` attribute (round-trips through float())."""
    return fmt_number(v).replace(",", "") if float(v).is_integer() else repr(float(v))


# ---------------------------------------------------------------- decoration cells


def hline(
    theme: Theme,
    cid: str,
    x0: float,
    x1: float,
    y: float,
    *,
    stroke: kit.Colour = ("ink", 0.08),
    stroke_width: float = 0.8,
    role: str = "gridline",
    z: str = "back",
    mark: bool = False,
    parent: str = "",
    user: dict[str, str] | None = None,
) -> ExtraCell:
    """A horizontal hairline through `y` (the cell is 8px tall, the line runs through its middle)."""
    return ExtraCell(
        cid,
        role,
        Box(x0, y - 4, x1 - x0, 8),
        style=kit.line_style(theme, stroke, stroke_width),
        z=z,
        mark=mark,
        parent=parent,
        user=dict(user or {}),
    )


def vline(
    theme: Theme,
    cid: str,
    x: float,
    y0: float,
    y1: float,
    *,
    stroke: kit.Colour = ("ink", 0.08),
    stroke_width: float = 0.8,
    role: str = "gridline",
    z: str = "back",
    mark: bool = False,
    parent: str = "",
) -> ExtraCell:
    """A vertical hairline through `x` (8px wide cell, `direction=south`)."""
    style = styles.render(
        "line",
        [
            ("html", "1"),
            ("strokeColor", kit.colour(theme, stroke)),
            ("strokeWidth", styles.fmt(float(stroke_width))),
            ("direction", "south"),
        ],
    )
    return ExtraCell(cid, role, Box(x - 4, y0, 8, y1 - y0), style=style, z=z, mark=mark, parent=parent)


def arrowhead(
    theme: Theme, cid: str, tip: tuple[float, float], direction: str, colour: kit.Colour
) -> ExtraCell:
    """A small filled triangle (8×8) whose point sits at `tip`, pointing north/south/east/west."""
    x, y = tip
    box = {
        "north": Box(x - 4, y, 8, 8),
        "south": Box(x - 4, y - 8, 8, 8),
        "east": Box(x - 8, y - 4, 8, 8),
        "west": Box(x, y - 4, 8, 8),
    }[direction]
    style = styles.render(
        "",
        [
            ("shape", "triangle"),
            ("direction", direction),
            ("html", "1"),
            ("fillColor", kit.colour(theme, colour)),
            ("strokeColor", "none"),
            ("shadow", "0"),
        ],
    )
    return ExtraCell(cid, "axis", box, style=style)


def text(
    theme: Theme,
    cid: str,
    label: str,
    box: Box,
    *,
    role: str = "tick-label",
    family: str = "mono",
    size: int = 8,
    color: kit.Colour = "muted",
    align: str = "center",
    valign: str = "middle",
    bold: bool = False,
    italic: bool = False,
    tracking: float = 0.0,
    vertical: bool = False,
    parent: str = "",
    user: dict[str, str] | None = None,
) -> ExtraCell:
    """A text decoration cell. `tracking` > 0 renders letter-spaced (eyebrow) HTML;
    `vertical` rotates the text to read bottom-to-top (`horizontal=0`)."""
    extra = [("horizontal", "0")] if vertical else []
    style = kit.text_style(
        theme,
        family=family,
        size=size,
        color=color,
        align=align,
        valign=valign,
        bold=bold,
        italic=italic,
        extra=extra,
    )
    html = tracking > 0
    return ExtraCell(
        cid,
        role,
        box,
        label=kit.tracked(label, tracking) if html else label,
        html=html,
        style=style,
        parent=parent,
        user=dict(user or {}),
    )


def text_w(label: str, size: float, family: str = "mono", tracking: float = 0.0) -> int:
    """Measured width of a label on the 4px grid (+4 slack)."""
    kind = {"title": "serif", "callout": "serif"}.get(family, family)
    return ceil4(width(label, size, kind, tracking) + 4)
