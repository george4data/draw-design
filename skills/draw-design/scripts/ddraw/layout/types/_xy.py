"""Shared drawing for the x/y chart types (line, scatter, waterfall). Private to those modules.

- `y_gutter` / `y_axis`: the value axis of a vertical chart (gridlines at every tick, tick labels
  right-aligned 8px left of the plot, axis lines in axis weight, optional rotated title).
- `misfits`: the linear-scale re-check the lint hooks run on data marks (every mark's pixel
  position must sit on one line through the lowest and highest value).
"""

from __future__ import annotations

from ddraw.ir import Box, Page
from ddraw.layout import axes
from ddraw.lint.model import Cell
from ddraw.theme.model import Theme

TITLE_W = 24  # rotated axis title column (16px text + 8px gap)


def tick_w(ticks: axes.Ticks, unit: str, size: int) -> int:
    return max(axes.text_w(ticks.label(v, unit), size) for v in ticks.values)


def y_gutter(ticks: axes.Ticks, unit: str, title: str, size: int) -> int:
    """Width left of the plot: tick labels + 8px gap (+ the rotated title column)."""
    return (TITLE_W if title else 0) + tick_w(ticks, unit, size) + 8


def y_axis(
    page: Page,
    theme: Theme,
    ticks: axes.Ticks,
    plot_x: float,
    plot_r: float,
    baseline: float,
    step_px: int,
    unit: str,
    title: str,
    size: int,
    *,
    zero_y: float | None = None,
) -> float:
    """Gridlines, tick labels, the y axis line and the x axis line (at `zero_y`, default the
    baseline), plus the rotated title. Returns the left edge of what it drew."""
    tw = tick_w(ticks, unit, size)
    top = baseline - ticks.intervals * step_px
    for k, v in enumerate(ticks.values):
        y = baseline - k * step_px
        if k and y != zero_y:
            page.extras.append(axes.hline(theme, f"grid-{k}", plot_x, plot_r, y))
        page.extras.append(
            axes.text(
                theme,
                f"tick-{k}",
                ticks.label(v, unit),
                Box(plot_x - 8 - tw, y - 8, tw, 16),
                size=size,
                align="right",
            )
        )
    page.extras.append(
        axes.hline(
            theme,
            "axis-x",
            plot_x,
            plot_r,
            baseline if zero_y is None else zero_y,
            stroke=("ink", 0.25),
            stroke_width=1.0,
            role="axis",
        )
    )
    page.extras.append(
        axes.vline(
            theme, "axis-y", plot_x, top, baseline, stroke=("ink", 0.25), stroke_width=1.0, role="axis"
        )
    )
    left = plot_x - 8 - tw
    if title:
        left -= TITLE_W
        page.extras.append(
            axes.text(
                theme,
                "axis-title",
                title.upper(),
                Box(left, top, 16, baseline - top),
                role="axis-title",
                tracking=0.14,
                vertical=True,
            )
        )
    return left


def misfits(pts: list[tuple[float, float, Cell]], tol: float = 1.0) -> list[tuple[Cell, float, float]]:
    """`(value, pixel, cell)` triples that should share one linear scale: the ones whose pixel is
    more than `tol` off the line through the lowest and highest value, as `(cell, got, want)`."""
    if len(pts) < 2:
        return []
    lo = min(pts, key=lambda p: p[0])
    hi = max(pts, key=lambda p: p[0])
    if hi[0] == lo[0]:
        return []
    k = (hi[1] - lo[1]) / (hi[0] - lo[0])
    out: list[tuple[Cell, float, float]] = []
    for v, px, c in pts:
        want = lo[1] + (v - lo[0]) * k
        if abs(px - want) > tol:
            out.append((c, px, want))
    return out


def num(c: Cell, key: str) -> float | None:
    try:
        return float(c.attrs[key])
    except (KeyError, ValueError):
        return None
