from __future__ import annotations

from datetime import date

import pytest

from ddraw.layout import timescale as ts


def test_parse_date_accepts_day_and_month_precision() -> None:
    assert ts.parse_date("2026-04-15") == date(2026, 4, 15)
    assert ts.parse_date("2026-04") == date(2026, 4, 1)
    assert ts.precision("2026-04") == "month"
    assert ts.precision("2026-04-15") == "day"


@pytest.mark.parametrize("text", ["2026-02-30", "2026-13", "26-04-01", "2026/04/01", "April"])
def test_parse_date_rejects_non_dates(text: str) -> None:
    assert not ts.is_date(text)
    with pytest.raises(ValueError):
        ts.parse_date(text)


def test_unit_arithmetic() -> None:
    assert ts.floor_unit(date(2026, 5, 14), "week") == date(2026, 5, 11)  # Monday
    assert ts.floor_unit(date(2026, 5, 14), "quarter") == date(2026, 4, 1)
    assert ts.add_unit(date(2026, 1, 31), "month") == date(2026, 2, 28)
    assert ts.add_unit(date(2025, 11, 1), "quarter") == date(2026, 2, 1)
    assert ts.ceil_unit(date(2026, 4, 1), "month") == date(2026, 4, 1)
    assert ts.ceil_unit(date(2026, 4, 2), "month") == date(2026, 5, 1)
    assert ts.month_end(date(2024, 2, 10)) == date(2024, 2, 29)
    assert ts.boundaries(date(2026, 3, 15), date(2026, 6, 1), "month") == [
        date(2026, 4, 1),
        date(2026, 5, 1),
        date(2026, 6, 1),
    ]


def test_unit_for_span_and_pick_unit() -> None:
    assert ts.unit_for_span(14) == "day"
    assert ts.unit_for_span(91) == "week"
    assert ts.unit_for_span(400) == "month"
    assert ts.unit_for_span(1500) == "quarter"
    assert ts.unit_for_span(4000) == "year"
    # 400 days on 800px: a month is ~61px, too tight for 64px labels → quarter.
    assert ts.pick_unit(400, 2.0, 64) == "quarter"
    assert ts.pick_unit(400, 2.0, 48) == "month"


def test_tick_labels_carry_the_year_where_it_changes() -> None:
    assert ts.fmt_date(date(2025, 4, 1), "month") == "APR 2025"
    assert ts.fmt_date(date(2025, 4, 9)) == "9 APR 2025"
    scale = ts.build_scale(date(2025, 11, 1), date(2026, 2, 28), 0, 480)
    labels = [t.label for t in scale.ticks("month")]
    assert labels == ["NOV '25", "DEC", "JAN '26", "FEB"]
    kept = ts.relabel(scale.ticks("month")[2:], "month")
    assert kept[0].label == "JAN '26"


def test_linear_scale_is_honest() -> None:
    scale = ts.build_scale(date(2026, 1, 1), date(2026, 1, 10), 100, 100)
    assert scale.k == pytest.approx(10)
    assert scale.x(date(2026, 1, 1)) == pytest.approx(100)
    assert scale.x_end(date(2026, 1, 10)) == pytest.approx(200)
    assert scale.x(date(2026, 1, 6)) - scale.x(date(2026, 1, 4)) == pytest.approx(20)
    assert not scale.breaks


def test_crowded_marks_cut_the_long_gap_and_keep_one_px_per_day() -> None:
    marks = [date(2024, 3, 4), date(2024, 3, 6), date(2024, 3, 9), date(2024, 11, 20), date(2024, 12, 2)]
    linear = ts.build_scale(marks[0], marks[-1], 0, 800)
    broken = ts.build_scale(marks[0], marks[-1], 0, 800, marks=marks, min_gap=48)
    assert linear.min_spacing(marks) < 48
    assert len(broken.breaks) == 1
    assert broken.k > linear.k
    # Same px-per-day on both sides of the break.
    left = broken.x(marks[1]) - broken.x(marks[0])
    right = broken.x(marks[4]) - broken.x(marks[3])
    assert left / 2 == pytest.approx(right / 12)
    # The axis still spans the requested width and the break sits between the two clusters.
    assert broken.x1 == pytest.approx(800)
    bl, br = broken.breaks[0]
    assert broken.x(marks[2]) < bl < br < broken.x(marks[3])
    # No tick inside the break.
    assert all(not (bl < t.x < br) for t in broken.ticks("month"))


def test_even_marks_never_break() -> None:
    marks = [date(2026, m, 1) for m in range(1, 13)]
    scale = ts.build_scale(marks[0], marks[-1], 0, 880, marks=marks, min_gap=48)
    assert not scale.breaks


def test_extended_scale_adds_honest_padding() -> None:
    scale = ts.build_scale(date(2026, 1, 1), date(2026, 1, 10), 100, 100).extended(20)
    assert scale.x0 == pytest.approx(80)
    assert scale.x1 == pytest.approx(220)
    assert scale.x(date(2026, 1, 1)) == pytest.approx(100)


def test_label_helpers() -> None:
    assert ts.thin_labels([(0, 40), (30, 40), (60, 40), (200, 40)], gap=8) == [True, False, True, True]
    assert ts.clamp_span(10, 60, 0, 500) == 0
    assert ts.clamp_span(490, 60, 0, 500) == 440
    tiers = ts.assign_tiers([(0, 100), (50, 100), (90, 100), (400, 100)], gap=12)
    assert tiers == [(0, 0), (1, 0), (0, 1), (1, 0)]
    assert ts.assign_tiers([(0, 100)] * 5, gap=12) is None
