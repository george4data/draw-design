"""Time scale for the time-family types (timeline, gantt): ISO dates → x (PRD §11.2 "time scale").

- `parse_date` reads `YYYY-MM-DD` or `YYYY-MM` (the first of the month) into a `datetime.date`.
- `build_scale` maps dates to x with honest spacing: one px-per-day for the whole axis. When marks
  are crowded (closer than `min_gap`) and one empty gap is wasting the width, that gap is cut out and
  replaced by a fixed-width **axis break** that the caller draws visibly. Both sides keep the same
  px-per-day, so spacing stays honest everywhere except across the announced break.
- Tick units (day / week / month / quarter / year) are chosen by span (`unit_for_span`) and coarsened
  until labels have room (`pick_unit`). `ticks` lists unit boundaries per segment, never inside a break.
- `thin_labels` and `assign_tiers` are 1-D label collision helpers.

Pure standard library; no layout state. Dates are handled as proleptic ordinals (`date.toordinal`).
"""

from __future__ import annotations

import calendar
import itertools
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

UNITS = ("day", "week", "month", "quarter", "year")
UNIT_DAYS = {"day": 1.0, "week": 7.0, "month": 30.44, "quarter": 91.31, "year": 365.25}
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
DATE_RE = re.compile(r"^(\d{4})-(\d{2})(?:-(\d{2}))?$")


# ---------------------------------------------------------------- dates


def parse_date(text: str) -> date:
    """`YYYY-MM-DD` or `YYYY-MM` (→ day 1). Raises ValueError for anything else or a non-date."""
    m = DATE_RE.match(text)
    if not m:
        raise ValueError(f"{text!r} is not an ISO date (YYYY-MM-DD or YYYY-MM)")
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3) or 1)
    return date(y, mo, d)


def is_date(text: str) -> bool:
    try:
        parse_date(text)
    except ValueError:
        return False
    return True


def precision(text: str) -> str:
    """Precision of an ISO date: `day` for `YYYY-MM-DD`, `month` for `YYYY-MM`."""
    return "month" if DATE_RE.match(text) and text.count("-") == 1 else "day"


def month_end(d: date) -> date:
    """Last day of d's month."""
    return add_unit(date(d.year, d.month, 1), "month") - timedelta(days=1)


def floor_unit(d: date, unit: str) -> date:
    if unit == "day":
        return d
    if unit == "week":
        return d - timedelta(days=d.weekday())  # ISO weeks start on Monday
    if unit == "month":
        return date(d.year, d.month, 1)
    if unit == "quarter":
        return date(d.year, (d.month - 1) // 3 * 3 + 1, 1)
    if unit == "year":
        return date(d.year, 1, 1)
    raise ValueError(f"unknown unit {unit!r}")


def add_unit(d: date, unit: str, n: int = 1) -> date:
    if unit == "day":
        return d + timedelta(days=n)
    if unit == "week":
        return d + timedelta(days=7 * n)
    months = {"month": 1, "quarter": 3, "year": 12}.get(unit)
    if months is None:
        raise ValueError(f"unknown unit {unit!r}")
    total = d.year * 12 + (d.month - 1) + months * n
    y, mo = total // 12, total % 12 + 1
    return date(y, mo, min(d.day, calendar.monthrange(y, mo)[1]))


def ceil_unit(d: date, unit: str) -> date:
    f = floor_unit(d, unit)
    return f if f == d else add_unit(f, unit)


def boundaries(start: date, end: date, unit: str) -> list[date]:
    """Unit starts d with start <= d <= end."""
    out = []
    d = ceil_unit(start, unit)
    while d <= end:
        out.append(d)
        d = add_unit(d, unit)
    return out


def unit_for_span(days: float) -> str:
    """The natural tick unit for a span: ≤3 weeks → day, ≤4 months → week, ≤2 years → month,
    ≤6 years → quarter, else year."""
    if days <= 21:
        return "day"
    if days <= 120:
        return "week"
    if days <= 730:
        return "month"
    if days <= 2190:
        return "quarter"
    return "year"


def coarser(unit: str) -> str:
    i = UNITS.index(unit)
    return UNITS[min(i + 1, len(UNITS) - 1)]


def pick_unit(days: float, px_per_day: float, min_px: float) -> str:
    """`unit_for_span`, coarsened until one unit is at least `min_px` wide."""
    unit = unit_for_span(days)
    while UNIT_DAYS[unit] * px_per_day < min_px and unit != "year":
        unit = coarser(unit)
    return unit


def fmt_date(d: date, prec: str = "day") -> str:
    """Eyebrow date: `APR 2025` (month precision) or `12 APR 2025`."""
    if prec == "month":
        return f"{MONTHS[d.month - 1]} {d.year}"
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def fmt_tick(d: date, unit: str, with_year: bool = False) -> str:
    """Axis tick label for a unit boundary (upper-case, short)."""
    yy = f"'{d.year % 100:02d}"
    if unit in ("day", "week"):
        return f"{d.day} {MONTHS[d.month - 1]}" + (f" {yy}" if with_year else "")
    if unit == "month":
        return MONTHS[d.month - 1] + (f" {yy}" if with_year or d.month == 1 else "")
    if unit == "quarter":
        q = f"Q{(d.month - 1) // 3 + 1}"
        return f"{q} {yy}" if with_year or d.month == 1 else q
    return str(d.year)


# ---------------------------------------------------------------- scale


@dataclass(frozen=True)
class Segment:
    """A continuous, honestly scaled stretch of the axis: ordinals [lo, hi) drawn from x0."""

    lo: float
    hi: float
    x0: float

    def x1(self, k: float) -> float:
        return self.x0 + (self.hi - self.lo) * k


@dataclass(frozen=True)
class Tick:
    day: date
    x: float
    label: str


@dataclass
class Scale:
    start: date
    end: date  # inclusive last day of the domain
    k: float  # px per day, the same on every segment
    segments: list[Segment] = field(default_factory=list)
    breaks: list[tuple[float, float]] = field(default_factory=list)  # (x_left, x_right) of each break

    @property
    def x0(self) -> float:
        return self.segments[0].x0

    @property
    def x1(self) -> float:
        return self.segments[-1].x1(self.k)

    def x(self, d: date | float) -> float:
        """x of the start of day d (or of a fractional ordinal). Dates inside a break clamp to its edge."""
        o = float(d.toordinal()) if isinstance(d, date) else d
        segs = self.segments
        if o <= segs[0].lo:
            return segs[0].x0 + (o - segs[0].lo) * self.k
        for i, s in enumerate(segs):
            if o <= s.hi:
                return s.x0 + (max(o, s.lo) - s.lo) * self.k
            if i + 1 < len(segs) and o < segs[i + 1].lo:
                return s.x1(self.k)  # inside a cut gap
        last = segs[-1]
        return last.x0 + (o - last.lo) * self.k

    def x_end(self, d: date) -> float:
        """x of the end of day d (inclusive end dates: bars, spans)."""
        return self.x(d.toordinal() + 1.0)

    def visible(self, d: date) -> bool:
        o = d.toordinal()
        return any(s.lo <= o <= s.hi for s in self.segments)

    def ticks(self, unit: str, *, edge_clear: float = 0.0) -> list[Tick]:
        """Unit boundaries inside the segments. With `edge_clear`, drop ticks that close to a break.
        Labels carry the year on the first tick and where the year changes (see `relabel`)."""
        out: list[Tick] = []
        for s in self.segments:
            lo = date.fromordinal(int(s.lo))
            hi = date.fromordinal(min(int(s.hi), self.end.toordinal() + 1))
            for d in boundaries(lo, hi, unit):
                o = d.toordinal()
                if o < s.lo or o > s.hi or o > self.end.toordinal():
                    continue
                x = self.x(d)
                if any(bl - edge_clear < x < br + edge_clear for bl, br in self.breaks):
                    continue
                out.append(Tick(d, x, fmt_tick(d, unit)))
        return relabel(out, unit)

    def extended(self, px: float) -> Scale:
        """The same scale with `px` of honest axis added before the start and after the end."""
        d = px / self.k
        segs = list(self.segments)
        first, last = segs[0], segs[-1]
        segs[0] = Segment(first.lo - d, first.hi, first.x0 - px)
        if len(segs) == 1:
            segs[0] = Segment(segs[0].lo, segs[0].hi + d, segs[0].x0)
        else:
            segs[-1] = Segment(last.lo, last.hi + d, last.x0)
        lo, hi = segs[0].lo, segs[-1].hi
        return Scale(
            date.fromordinal(int(lo)), date.fromordinal(max(int(lo), int(hi) - 1)), self.k, segs, self.breaks
        )

    def min_spacing(self, days: list[date]) -> float:
        xs = sorted({self.x(d) for d in days})
        return min((b - a for a, b in itertools.pairwise(xs)), default=float("inf"))


def _layout(
    lo: float,
    hi: float,
    cuts: list[tuple[float, float]],
    x0: float,
    width: float,
    gap_w: float,
    margin: float,
) -> Scale:
    """Segments for domain ordinals [lo, hi) with whole gaps `cuts` replaced by fixed-width breaks."""
    kept = (hi - lo) - sum(b - a for a, b in cuts)
    k = (width - len(cuts) * (gap_w + 2 * margin)) / kept
    m = margin / k  # days of honest padding kept either side of a break
    edges = [lo]
    for a, b in sorted(cuts):
        edges += [a + m, b - m]
    edges.append(hi)
    segs: list[Segment] = []
    breaks: list[tuple[float, float]] = []
    x = x0
    for i in range(0, len(edges), 2):
        s = Segment(edges[i], edges[i + 1], x)
        segs.append(s)
        x = s.x1(k)
        if i + 2 < len(edges):
            breaks.append((x, x + gap_w))
            x += gap_w
    return Scale(date.fromordinal(int(lo)), date.fromordinal(int(hi) - 1), k, segs, breaks)


def build_scale(
    start: date,
    end: date,
    x0: float,
    width: float,
    *,
    marks: list[date] | None = None,
    min_gap: float = 0.0,
    break_w: float = 24.0,
    margin: float = 24.0,
    max_breaks: int = 1,
    min_share: float = 0.3,
) -> Scale:
    """Map [start, end] (inclusive days) onto [x0, x0 + width].

    If two `marks` would sit closer than `min_gap` px, cut the longest empty gap between marks
    (only if it is at least `min_share` of the span and cutting it widens the scale) and draw it as
    a break of `break_w` px with `margin` px of honest axis either side. Up to `max_breaks` cuts.
    """
    if end < start:
        raise ValueError("end is before start")
    lo, hi = float(start.toordinal()), float(end.toordinal() + 1)
    cuts: list[tuple[float, float]] = []
    scale = _layout(lo, hi, cuts, x0, width, break_w, margin)
    pts = sorted({float(d.toordinal()) for d in marks or []})
    while marks and min_gap > 0 and len(cuts) < max_breaks and scale.min_spacing(marks) < min_gap:
        gaps = [
            (b - a, a, b)
            for a, b in itertools.pairwise(pts)
            if not any(ca <= a and b <= cb for ca, cb in cuts)
        ]
        if not gaps:
            break
        g, a, b = max(gaps)
        if g < min_share * (hi - lo) or g * scale.k <= break_w + 2 * margin:
            break
        trial = _layout(lo, hi, [*cuts, (a, b)], x0, width, break_w, margin)
        if trial.k <= scale.k or margin / trial.k * 2 >= g:
            break
        cuts.append((a, b))
        scale = trial
    return scale


def relabel(ticks: list[Tick], unit: str) -> list[Tick]:
    """Year on the first tick and wherever the year changes from the previous tick (call again on
    the subset that survives thinning, so the reader never loses the year)."""
    out = []
    year = None
    for t in ticks:
        out.append(Tick(t.day, t.x, fmt_tick(t.day, unit, with_year=t.day.year != year)))
        year = t.day.year
    return out


# ---------------------------------------------------------------- label collisions


def thin_labels(items: list[tuple[float, float]], gap: float = 8.0) -> list[bool]:
    """Keep labels left to right; drop one whose span (centre x, width w) would touch the last kept."""
    keep: list[bool] = []
    right = float("-inf")
    for cx, w in items:
        ok = cx - w / 2 >= right + gap
        keep.append(ok)
        if ok:
            right = cx + w / 2
    return keep


def clamp_span(cx: float, w: float, lo: float, hi: float) -> float:
    """Left x of a span of width w centred on cx, pushed inside [lo, hi]."""
    return max(lo, min(cx - w / 2, hi - w))


def assign_tiers(
    spans: list[tuple[float, float]], *, sides: int = 2, tiers: int = 2, gap: float = 12.0
) -> list[tuple[int, int]] | None:
    """Place labels (left x, width) in order, alternating sides, on the lowest free tier.

    Returns (side, tier) per label, or None when some label cannot be placed. A label prefers the
    side opposite its predecessor, then its predecessor's side; on each side the nearest free tier.
    """
    right = [[float("-inf")] * tiers for _ in range(sides)]
    out: list[tuple[int, int]] = []
    prev = sides - 1
    for left, w in spans:
        order = [(prev + 1 + i) % sides for i in range(sides)]
        placed = None
        for tier in range(tiers):
            for side in order:
                if left >= right[side][tier] + gap:
                    placed = (side, tier)
                    break
            if placed:
                break
        if placed is None:
            return None
        side, tier = placed
        right[side][tier] = left + w
        out.append(placed)
        prev = side
    return out
