"""Cell grid (PRD §11.2 "cell grid"): rows × columns of equal cells with fixed gutters.

Shared by grid types (heatmap; later matrix types, unit-grid, dp-security-matrix). Cells keep
their preferred size when it fits and shrink towards a floor otherwise; every coordinate stays
on the 4px grid, so grid cells can be ordinary nodes.
"""

from __future__ import annotations

from dataclasses import dataclass

from ddraw.ir import Box


@dataclass(frozen=True)
class CellGrid:
    x: float
    y: float
    rows: int
    cols: int
    cell_w: int
    cell_h: int
    gap: int = 4

    @property
    def w(self) -> int:
        return self.cols * self.cell_w + (self.cols - 1) * self.gap

    @property
    def h(self) -> int:
        return self.rows * self.cell_h + (self.rows - 1) * self.gap

    @property
    def box(self) -> Box:
        return Box(self.x, self.y, self.w, self.h)

    def cell(self, r: int, c: int) -> Box:
        return Box(
            self.x + c * (self.cell_w + self.gap),
            self.y + r * (self.cell_h + self.gap),
            self.cell_w,
            self.cell_h,
        )

    def col_cx(self, c: int) -> float:
        return self.x + c * (self.cell_w + self.gap) + self.cell_w / 2

    def row_cy(self, r: int) -> float:
        return self.y + r * (self.cell_h + self.gap) + self.cell_h / 2


def fit_cells(
    avail_w: float,
    avail_h: float,
    rows: int,
    cols: int,
    *,
    pref: tuple[int, int] = (116, 56),
    floor: tuple[int, int] = (80, 40),
    gap: int = 4,
) -> tuple[int, int] | None:
    """Cell (w, h) on the 4px grid: the preferred size, shrunk (never below `floor`) to fit
    `avail_w` × `avail_h`. None when even the floor does not fit (the caller reports LAYOUT-001)."""

    def side(avail: float, n: int, want: int, least: int) -> int | None:
        fit = int((avail - (n - 1) * gap) / n // 4) * 4
        size = min(want, fit)
        return size if size >= least else None

    w = side(avail_w, cols, pref[0], floor[0])
    h = side(avail_h, rows, pref[1], floor[1])
    if w is None or h is None:
        return None
    return w, h
