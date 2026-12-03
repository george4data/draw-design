"""Shared chart helpers: nice ticks (1-2-5), scales, bands, number formats, cell grid."""

from __future__ import annotations

import math

import pytest

from ddraw.layout import axes
from ddraw.layout.grid import CellGrid, fit_cells


@pytest.mark.parametrize(
    ("lo", "hi", "values"),
    [
        (0, 110, (0, 20, 40, 60, 80, 100, 120)),
        (0, 72, (0, 20, 40, 60, 80)),
        (0, 13, (0, 5, 10, 15, 20)),  # padded to 4 intervals rather than 3
        (0, 7.5, (0, 2, 4, 6, 8)),
        (-40, -5, (-40, -30, -20, -10, 0)),  # all negative: the ceiling is 0
        (-3, 8, (-4, -2, 0, 2, 4, 6, 8)),  # mixed signs bracket zero
        (34, 71, (0, 20, 40, 60, 80)),  # never truncated to the data extremes
    ],
)
def test_nice_ticks(lo: float, hi: float, values: tuple[float, ...]) -> None:
    t = axes.nice_ticks(lo, hi)
    assert t.values == tuple(float(v) for v in values)


def test_nice_ticks_all_zero_falls_back_to_unit_span() -> None:
    t = axes.nice_ticks(0, 0)
    assert t.lo == 0 and t.hi == 1 and 4 <= t.intervals <= 6


def test_nice_ticks_small_fractions_have_no_float_noise() -> None:
    t = axes.nice_ticks(0, 0.37)
    assert t.values == (0.0, 0.1, 0.2, 0.3, 0.4)
    assert [t.label(v, "%") for v in t.values] == ["0%", "0.1%", "0.2%", "0.3%", "0.4%"]


@pytest.mark.parametrize("hi", [1, 3, 7, 9.5, 11, 17, 23, 49, 51, 99, 101, 640, 999, 12_400, 0.06])
def test_nice_ticks_always_four_to_six_intervals_by_1_2_5(hi: float) -> None:
    t = axes.nice_ticks(0, hi)
    assert 4 <= t.intervals <= 6
    assert t.lo == 0 and t.hi >= hi
    mantissa = t.step / 10 ** math.floor(math.log10(t.step) + 1e-9)
    assert round(mantissa, 6) in (1, 2, 5)


def test_nice_ticks_rejects_non_finite() -> None:
    with pytest.raises(ValueError):
        axes.nice_ticks(0, float("inf"))


def test_linear_scale_and_grid_span() -> None:
    s = axes.LinearScale(0, 120, 400, 100)
    assert s(0) == 400 and s(120) == 100 and s(60) == 250
    assert s.per_unit == 2.5
    assert axes.grid_span(301, 6) == 288  # 6 steps of 48
    assert axes.grid_span(301, 6) % 24 == 0


def test_band_layout_stays_on_grid_and_bars_fill_half_the_pitch() -> None:
    bands = axes.band_layout(120, 800, 8)
    assert [b.x for b in bands] == [120 + 100 * i for i in range(8)]
    for b in bands:
        assert b.mark_x % 4 == 0 and b.mark_w % 4 == 0
        assert b.mark_w >= b.pitch / 2
        assert b.mark_x - b.x == b.x + b.pitch - (b.mark_x + b.mark_w)  # centred
    assert axes.band_layout(0, 2000, 4, cap=176)[0].pitch == 176


@pytest.mark.parametrize(
    ("v", "unit", "out"),
    [
        (72, "", "72"),
        (47, "%", "47%"),
        (12_400, "$", "$12,400"),
        (-3.5, "$", "-$3.5"),
        (0.1 + 0.2, "", "0.3"),
        (8, "ms", "8 ms"),
    ],
)
def test_fmt_value(v: float, unit: str, out: str) -> None:
    assert axes.fmt_value(v, unit) == out


def test_data_attr_round_trips() -> None:
    for v in (72, 0.1 + 0.2, -3.5, 12_400):
        assert float(axes.data_attr(v)) == v


def test_cell_grid_and_fit() -> None:
    g = CellGrid(100, 200, 3, 4, 116, 56)
    assert g.cell(1, 2) == g.cell(1, 2)
    b = g.cell(1, 2)
    assert (b.x, b.y, b.w, b.h) == (100 + 2 * 120, 200 + 60, 116, 56)
    assert (g.w, g.h) == (4 * 116 + 12, 3 * 56 + 8)
    assert fit_cells(2000, 2000, 3, 4) == (116, 56)
    assert fit_cells(600, 400, 5, 6) == (96, 56)  # shrinks width towards the 80px floor
    assert fit_cells(400, 400, 5, 6) is None  # below the floor: caller reports LAYOUT-001
