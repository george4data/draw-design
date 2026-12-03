"""Bar chart (PRD §12.4 #22, reference type-bar.md): simple, grouped, stacked and dumbbell.

Spec block `bar` → one node per category: a transparent column (a row, for dumbbell) on the 4px
grid that holds the category's marks, value labels and name as child cells. The node is what
`focal`, callouts and the accent budget see; the marks inside sit at exact data positions
(`mark=True`, off the 4px grid) and carry `dd-value`, `dd-series` and `dd-category`, which the
lint hook re-reads to prove the geometry still encodes the data (bar height ∝ value).
"""

from __future__ import annotations

from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import axes, kit
from ddraw.lint.model import Cell, DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "bar"
SERIES_COUNT = {"simple": (1, 1), "grouped": (2, 2), "stacked": (2, 3), "dumbbell": (2, 2)}
VALUE_H = 12  # value label box height
CAT_ZONE = 24  # baseline → bottom of the category labels
TOP_ROOM = 20  # above the top tick: room for the value label of a full-height bar
FIT_H = 320  # natural plot height at size "fit"
MIN_H = 120  # smallest honest plot height
DOT_R = 6
DOT_R_CLOSE = 4  # both dots shrink when the pair is closer than CLOSE px (never moved)
CLOSE = 16


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def _bars(spec: Spec) -> list[dict[str, Any]]:
    bars: list[dict[str, Any]] = _block(spec).get("bars", [])
    return bars


def mode_of(block: dict[str, Any]) -> str:
    return str(block.get("mode") or ("grouped" if block.get("series") else "simple"))


def bar_id(bar: dict[str, Any], i: int) -> str:
    return str(bar.get("id") or f"bar-{i + 1}")


def values_of(bar: dict[str, Any]) -> list[float]:
    if "value" in bar:
        return [float(bar["value"])]
    return [float(v) for v in bar.get("values", [])]


def _series_names(block: dict[str, Any]) -> list[str]:
    names: list[str] = block.get("series", [])
    return names


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    if BLOCK not in spec.raw:
        return
    spec.nodes = [
        Node(id=bar_id(b, i), label=b["label"], role="category", focal=bool(b.get("focal", False)), index=i)
        for i, b in enumerate(_bars(spec))
    ]


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                "LR-Y-bar-000",
                'bar diagrams need a "bar" block with bars',
                pointer="/bar",
                fix="see references/type-bar.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    bars = _bars(spec)
    mode = mode_of(block)
    names = _series_names(block)
    budget = registry.type_budget("bar", spec.detail)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-bar-006",
                "bar charts are drawn from the bar block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="move the data into bar.bars and remove nodes/edges",
            )
        )
    lo, hi = SERIES_COUNT[mode]
    n_series = max(1, len(names))
    if mode == "simple" and names:
        out.append(
            Finding(
                "LR-Y-bar-003",
                "a simple bar chart has one series; series names need mode grouped, stacked or dumbbell",
                pointer="/bar/series",
                fix='set "mode" or remove "series"',
            )
        )
    elif mode != "simple" and not lo <= len(names) <= hi:
        want = f"{lo}" if lo == hi else f"{lo}–{hi}"
        out.append(
            Finding(
                "LR-Y-bar-003",
                f"{mode} bars need {want} series names, got {len(names)}",
                pointer="/bar/series",
                fix="name each series once, in the order of every bar's values",
            )
        )
    for i, b in enumerate(bars):
        ptr = f"/bar/bars/{i}"
        if mode == "simple":
            if "value" not in b or "values" in b:
                out.append(
                    Finding(
                        "LR-Y-bar-003",
                        "a simple bar takes one number in value",
                        pointer=ptr,
                        fix='use "value": <number>',
                    )
                )
        elif "values" not in b or "value" in b or len(b["values"]) != n_series:
            out.append(
                Finding(
                    "LR-Y-bar-003",
                    f"each {mode} bar needs values with one number per series ({n_series})",
                    pointer=ptr,
                    fix='use "values": [..] in series order',
                )
            )
        if mode != "dumbbell" and any(v < 0 for v in values_of(b)):
            out.append(
                Finding(
                    "LR-Y-bar-004",
                    "negative values: bars grow from a zero baseline and this type draws them upward only",
                    pointer=ptr,
                    fix="use mode dumbbell for signed comparisons, or plot magnitudes",
                )
            )
        fs = b.get("focalSeries")
        if fs is not None and (mode in ("simple", "dumbbell") or fs >= n_series):
            out.append(
                Finding(
                    "LR-Y-bar-007",
                    f"focalSeries {fs} does not name a series of this {mode} chart",
                    pointer=f"{ptr}/focalSeries",
                    fix="use a 0-based series index, only on grouped or stacked bars",
                )
            )
    n = len(bars)
    if n > budget.get("bars", 8):
        out.append(
            Finding(
                "LR-Y-bar-002",
                f"{n} bars; at most {budget.get('bars', 8)} stay legible",
                pointer="/bar/bars",
                fix="group categories into periods, or split into two charts",
            )
        )
    elif n < 4:
        out.append(
            Finding(
                "LR-Y-bar-002",
                f"{n} bars; a table or a sentence says this with less ink (4–8 bars)",
                pointer="/bar/bars",
                severity="warn",
            )
        )
    focal = [i for i, b in enumerate(bars) if b.get("focal")]
    if mode == "dumbbell":
        if focal:
            out.append(
                Finding(
                    "LR-Y-bar-001",
                    "a dumbbell accents its second series on every row, not one row",
                    pointer=f"/bar/bars/{focal[0]}/focal",
                    fix="remove focal; the row order already carries rank",
                )
            )
        if not block.get("order"):
            out.append(
                Finding(
                    "LR-Y-bar-005",
                    "the dumbbell does not state its row order",
                    pointer="/bar",
                    severity="warn",
                    fix='add "order", e.g. "Sorted by absolute change"',
                )
            )
    elif len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-bar-001",
                f"{len(focal)} focal bars; a bar chart accents exactly one",
                pointer="/bar/bars",
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the one bar the title is about with focal: true",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, 8, 8), treatment="focal" if n.focal else "mark") for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    keys, note = _keys(page)
    return Legend(keys, note)


def layout(page: Page, area: Box, fit: bool) -> None:
    if mode_of(_block(page.spec)) == "dumbbell":
        _dumbbell(page, area, fit)
    else:
        _columns(page, area, fit)


# ---------------------------------------------------------------- styles and keys


def mark_style(theme: Theme, mode: str, series: int, focal: bool) -> str:
    if mode == "simple":
        return kit.box_style(
            theme,
            fill=("accent", 0.12) if focal else ("muted", 0.15),
            stroke="accent" if focal else "muted",
            radius=0,
        )
    fill: kit.Colour = "accent" if focal else f"series:{series}"
    if mode == "stacked":
        return kit.box_style(theme, fill=fill, stroke="paper", radius=0)
    return kit.box_style(theme, fill=fill, stroke="none", radius=0)


def dot_style(theme: Theme, focal: bool) -> str:
    if focal:
        return kit.ellipse_style(theme, fill="accent", stroke="ink", stroke_width=1.0)
    return kit.ellipse_style(theme, fill="paper", stroke="muted", stroke_width=1.5)


def _keys(page: Page) -> tuple[list[LegendEntry], str]:
    theme = kit.theme_of(page)
    block = _block(page.spec)
    mode = mode_of(block)
    names = _series_names(block)
    labels: dict[str, str] = block.get("keys", {})
    note = str(block.get("note", ""))
    has_focal = any(b.get("focal") for b in _bars(page.spec))
    keys: list[LegendEntry] = []
    if mode == "simple":
        if has_focal:
            keys = [
                LegendEntry(
                    "focal", labels.get("focal", "Focal"), [LegendSwatch(mark_style(theme, mode, 0, True))]
                ),
                LegendEntry(
                    "other", labels.get("other", "Other"), [LegendSwatch(mark_style(theme, mode, 0, False))]
                ),
            ]
    elif mode == "dumbbell":
        keys = [
            LegendEntry("start", names[0], [LegendSwatch(dot_style(theme, False), 12, 12)]),
            LegendEntry("end", names[1], [LegendSwatch(dot_style(theme, True), 12, 12)]),
        ]
        note = " · ".join(x for x in (str(block.get("order", "")), note) if x)
    else:
        keys = [
            LegendEntry(f"series-{s}", name, [LegendSwatch(mark_style(theme, mode, s, False))])
            for s, name in enumerate(names)
        ]
        if has_focal:
            keys.append(
                LegendEntry(
                    "focal", labels.get("focal", "Focal"), [LegendSwatch(mark_style(theme, mode, 0, True))]
                )
            )
    return keys, note


def _container_style(theme: Theme) -> str:
    return kit.box_style(theme, fill="none", stroke="none", radius=0)


def _data(value: float, series: str, category: str) -> dict[str, str]:
    return {"dd-value": axes.data_attr(value), "dd-series": series, "dd-category": category}


# ---------------------------------------------------------------- columns (simple, grouped, stacked)


def _columns(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    mode = mode_of(block)
    bars = _bars(spec)
    names = _series_names(block) or ["value"]
    unit = str(block.get("unit", ""))
    axis = str(block.get("axis", ""))
    name_px, arrow_px = int(ramp["node"]), int(ramp["arrow"])
    n = len(bars)
    totals = [sum(values_of(b)) if mode == "stacked" else max(values_of(b)) for b in bars]
    ticks = axes.nice_ticks(0, max(totals))
    content_bottom = area.bottom

    tick_w = max(axes.text_w(ticks.label(v, unit), arrow_px) for v in ticks.values)
    gutter = (24 if axis else 0) + tick_w + 8
    ratio, cap, natural = (0.76, 192, 144) if mode == "grouped" else (0.64, 176, 112)
    cat_need = max(axes.text_w(b["label"], name_px, "sans") for b in bars) + 8
    plot_x = kit.ceil4(area.x + gutter)
    if fit:
        pitch = max(natural, -(-cat_need // 8) * 8)
        bands = axes.band_layout(plot_x, n * pitch, n, ratio=ratio, cap=pitch)
    else:
        bands = axes.band_layout(plot_x, area.right - plot_x, n, ratio=ratio, cap=cap)
        pitch = int(bands[0].pitch)
        if cat_need > pitch:
            raise kit.over_capacity(
                f"{n} bars leave {pitch}px per category; the longest label needs {cat_need}px",
                "use doc-wide or fit, fewer bars, or shorter category labels",
                pointer="/bar/bars",
            )
        spare = area.right - (plot_x + n * pitch)
        if spare >= 8:  # pitch was capped: centre the chart
            plot_x += int(spare / 2 // 4) * 4
            bands = axes.band_layout(plot_x, n * pitch, n, ratio=ratio, cap=pitch)
    plot_r = plot_x + n * pitch
    k_int = ticks.intervals
    if fit:
        span = axes.grid_span(FIT_H, k_int)
        baseline = area.y + TOP_ROOM + span
    else:
        baseline = int((content_bottom - CAT_ZONE) // 4) * 4
        span = axes.grid_span(baseline - (area.y + TOP_ROOM), k_int)
        if span < MIN_H:
            raise kit.over_capacity(
                f"the plot is {span}px tall; a bar chart needs at least {MIN_H}px",
                "use a taller preset or fit, or drop the legend/subtitle",
            )
    top = baseline - span
    step_px = span // k_int
    scale = axes.LinearScale(ticks.lo, ticks.hi, baseline, top)

    # Gridlines, tick labels, axis lines, axis title.
    for k, v in enumerate(ticks.values):
        y = baseline - k * step_px
        if k:
            page.extras.append(axes.hline(theme, f"grid-{k}", plot_x, plot_r, y))
        page.extras.append(
            axes.text(
                theme,
                f"tick-{k}",
                ticks.label(v, unit),
                Box(plot_x - 8 - tick_w, y - 8, tick_w, 16),
                size=arrow_px,
                align="right",
            )
        )
    page.extras.append(
        axes.hline(
            theme, "axis-x", plot_x, plot_r, baseline, stroke=("ink", 0.25), stroke_width=1.0, role="axis"
        )
    )
    page.extras.append(
        axes.vline(
            theme, "axis-y", plot_x, top, baseline, stroke=("ink", 0.25), stroke_width=1.0, role="axis"
        )
    )
    left = plot_x - 8 - tick_w
    if axis:
        left -= 24
        page.extras.append(
            axes.text(
                theme,
                "axis-title",
                axis.upper(),
                Box(left, top, 16, span),
                role="axis-title",
                tracking=0.14,
                vertical=True,
            )
        )

    for i, (b, band) in enumerate(zip(bars, bands, strict=True)):
        _column(page, theme, mode, i, b, band, names, scale, baseline, unit, name_px, arrow_px)


def _column(
    page: Page,
    theme: Theme,
    mode: str,
    i: int,
    b: dict[str, Any],
    band: axes.Band,
    names: list[str],
    scale: axes.LinearScale,
    baseline: float,
    unit: str,
    name_px: int,
    arrow_px: int,
) -> None:
    nid = bar_id(b, i)
    vals = values_of(b)
    focal = bool(b.get("focal"))
    focal_s = int(b.get("focalSeries", 0)) if mode != "simple" else 0
    label = b["label"]
    # (x, w, top, bottom, series, value)
    rects: list[tuple[float, float, int, int, int, float]] = []
    if mode == "simple":
        rects.append((band.mark_x, band.mark_w, round(scale(vals[0])), int(baseline), 0, vals[0]))
    elif mode == "grouped":
        w2 = (band.mark_w - 4) / 2
        for s, v in enumerate(vals):
            rects.append((band.mark_x + s * (w2 + 4), w2, round(scale(v)), int(baseline), s, v))
    else:
        cum = 0.0
        for s, v in enumerate(vals):
            rects.append((band.mark_x, band.mark_w, round(scale(cum + v)), round(scale(cum)), s, v))
            cum += v
    # Value labels (above each bar; stacked: the total above the stack).
    labels: list[tuple[float, float, int, str, bool]] = []  # (cx, w, top, text, accent)
    if mode == "stacked":
        top_px = min(r[2] for r in rects)
        labels.append(
            (band.mark_x + band.mark_w / 2, band.mark_w, top_px, axes.fmt_value(sum(vals), unit), False)
        )
    else:
        for x, w, t, _bot, s, v in rects:
            labels.append((x + w / 2, w, t, axes.fmt_value(v, unit), focal and s == focal_s))
    tops = [int((t - 4) // 4) * 4 - VALUE_H for _cx, _w, t, _txt, _acc in labels]
    cy = min(tops)
    pn = page.nodes[nid]
    pn.box = Box(band.x, cy, band.pitch, baseline + CAT_ZONE - cy)
    pn.style = _container_style(theme)
    pn.label = ""

    for x, w, t, bot, s, v in rects:
        is_focal = focal and s == focal_s
        rel = Box(x - band.x, t - cy, w, bot - t)
        style = mark_style(theme, mode, s, is_focal)
        if bot - t <= 0:  # zero: a hairline on the baseline keeps the value in the file
            rel = Box(x - band.x, t - cy, w, 0)
            style = kit.line_style(theme, "accent" if is_focal else "muted", 1.0)
        series = names[s] if mode != "simple" else names[0]
        page.extras.append(
            ExtraCell(
                f"{nid}-bar-{s + 1}",
                "segment" if mode == "stacked" else "bar",
                rel,
                style=style,
                parent=nid,
                mark=True,
                user=_data(v, series, label),
            )
        )
        if mode == "stacked" and bot - t >= 16:
            txt = axes.fmt_value(v, unit)
            tw = max(axes.text_w(txt, arrow_px), 16)
            if tw <= w:
                mid = (t + bot) / 2
                page.extras.append(
                    axes.text(
                        theme,
                        f"{nid}-seg-{s + 1}",
                        txt,
                        Box(kit.round4(x + w / 2 - tw / 2) - band.x, kit.round4(mid - 6) - cy, tw, 12),
                        role="value-label",
                        size=arrow_px,
                        color="paper" if is_focal else "inkStrong",
                        parent=nid,
                    )
                )
    for j, (cx, w, t, txt, accent) in enumerate(labels):
        lw = max(kit.ceil4(w), axes.text_w(txt, arrow_px))
        ly = int((t - 4) // 4) * 4 - VALUE_H
        page.extras.append(
            axes.text(
                theme,
                f"{nid}-value-{j + 1}",
                txt,
                Box(kit.round4(cx - lw / 2) - band.x, ly - cy, lw, VALUE_H),
                role="value-label",
                size=arrow_px,
                color="accent" if accent else "muted",
                bold=accent,
                parent=nid,
            )
        )
    page.extras.append(
        axes.text(
            theme,
            f"{nid}-name",
            label,
            Box(0, baseline + 8 - cy, band.pitch, 16),
            role="category-label",
            family="sans",
            size=name_px,
            color="accent" if focal and mode == "simple" else "ink",
            bold=True,
            parent=nid,
        )
    )


# ---------------------------------------------------------------- dumbbell


def _dumbbell(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    bars = _bars(spec)
    names = _series_names(block)
    unit = str(block.get("unit", ""))
    axis = str(block.get("axis", ""))
    name_px, arrow_px = int(ramp["node"]), int(ramp["arrow"])
    n = len(bars)
    allv = [v for b in bars for v in values_of(b)]
    ticks = axes.nice_ticks(min(allv), max(allv))
    content_bottom = area.bottom

    gutter = max(axes.text_w(b["label"], name_px, "sans") for b in bars) + 12
    val_w = max(axes.text_w(axes.fmt_value(v, unit), arrow_px) for v in allv)
    plot_x = kit.ceil4(area.x + gutter)
    k_int = ticks.intervals
    if fit:
        span = axes.grid_span(640, k_int)
    else:
        span = axes.grid_span(area.right - (val_w + 16) - plot_x, k_int)
        if span < 240:
            raise kit.over_capacity(
                f"the value axis is {span}px wide; a dumbbell needs at least 240px",
                "use doc-wide or fit, or shorter row labels",
                pointer="/bar/bars",
            )
    plot_r = plot_x + span
    below = 16 + 8 + (20 if axis else 0)  # tick labels, gap, axis title
    if fit:
        pitch = 64 if n <= 6 else 52
    else:
        avail = content_bottom - below - area.y
        pitch = min(88, int(avail / n // 4) * 4)
        if pitch < 32:
            raise kit.over_capacity(
                f"{n} rows leave {pitch}px each; a dumbbell row needs 32px",
                "use a taller preset or fit, or fewer rows",
                pointer="/bar/bars",
            )
    top = area.y
    plot_b = top + n * pitch
    scale = axes.LinearScale(ticks.lo, ticks.hi, plot_x, plot_r)
    step_px = span // k_int
    for k, v in enumerate(ticks.values):
        x = plot_x + k * step_px
        floor_or_zero = k == 0 or (v == 0 and ticks.lo < 0)
        page.extras.append(
            axes.vline(
                theme,
                f"grid-{k}",
                x,
                top,
                plot_b,
                stroke=("ink", 0.25) if floor_or_zero else ("ink", 0.08),
                stroke_width=1.0 if floor_or_zero else 0.8,
                role="axis" if floor_or_zero else "gridline",
            )
        )
        tw = max(32, axes.text_w(ticks.label(v, unit), arrow_px))
        page.extras.append(
            axes.text(
                theme,
                f"tick-{k}",
                ticks.label(v, unit),
                Box(kit.round4(x - tw / 2), plot_b + 8, tw, 12),
                size=arrow_px,
            )
        )
    if axis:
        aw = axes.text_w(axis.upper(), 8, "mono", 0.14)
        page.extras.append(
            axes.text(
                theme,
                "axis-title",
                axis.upper(),
                Box(kit.round4(plot_x + span / 2 - aw / 2), plot_b + 28, aw, 12),
                role="axis-title",
                tracking=0.14,
            )
        )
    for i, b in enumerate(bars):
        nid = bar_id(b, i)
        y = top + i * pitch + int(pitch / 2 // 4) * 4
        ref, foc = values_of(b)
        xr, xf = round(scale(ref)), round(scale(foc))
        x_lo, x_hi = min(xr, xf), max(xr, xf)
        r = DOT_R if x_hi - x_lo >= CLOSE else DOT_R_CLOSE
        row_x = area.x
        row_w = kit.ceil4(plot_r + 12 + val_w - row_x)
        pn = page.nodes[nid]
        pn.box = Box(row_x, y - 12, row_w, 24)
        pn.style = _container_style(theme)
        pn.label = ""

        def rel(bx: Box, ox: float = row_x, oy: float = y - 12) -> Box:
            return Box(bx.x - ox, bx.y - oy, bx.w, bx.h)

        page.extras.append(
            axes.text(
                theme,
                f"{nid}-name",
                b["label"],
                Box(0, 0, plot_x - 12 - row_x, 24),
                role="category-label",
                family="sans",
                size=name_px,
                color="ink",
                bold=True,
                align="right",
                parent=nid,
            )
        )
        if x_hi > x_lo:
            page.extras.append(
                axes.hline(
                    theme,
                    f"{nid}-gap",
                    x_lo - row_x,
                    x_hi - row_x,
                    12,
                    stroke=("ink", 0.55),
                    stroke_width=1.0,
                    role="connector",
                    z="front",
                    mark=True,
                    parent=nid,
                )
            )
        for s, (v, x) in enumerate(((ref, xr), (foc, xf))):
            page.extras.append(
                ExtraCell(
                    f"{nid}-dot-{s + 1}",
                    "dot",
                    rel(Box(x - r, y - r, 2 * r, 2 * r)),
                    style=dot_style(theme, s == 1),
                    parent=nid,
                    mark=True,
                    user=_data(v, names[s], b["label"]),
                )
            )
        # Value labels outside the pair, by geometry: left value right-anchored, right value left.
        left_v, right_v = (ref, foc) if xr <= xf else (foc, ref)
        for side, v in (("left", left_v), ("right", right_v)):
            txt = axes.fmt_value(v, unit)
            tw = axes.text_w(txt, arrow_px)
            if side == "right":
                box = Box(kit.ceil4(x_hi + r + 6), y - 8, tw, 16)
                align = "left"
            else:
                rx = int((x_lo - r - 6) // 4) * 4
                box = Box(rx - tw, y - 8, tw, 16)
                align = "right"
                if box.x < plot_x + 4:  # floor exception: centre it above its dot
                    tw = max(tw, 16)
                    box = Box(kit.round4(x_lo - tw / 2), y - 12 - 16, tw, 16)
                    align = "center"
            page.extras.append(
                axes.text(
                    theme,
                    f"{nid}-value-{side}",
                    txt,
                    rel(box),
                    role="value-label",
                    size=arrow_px,
                    align=align,
                    parent=nid,
                )
            )


# ---------------------------------------------------------------- lint


def _value(c: Cell) -> float | None:
    try:
        return float(c.attrs["dd-value"])
    except (KeyError, ValueError):
        return None


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    marks = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-deco") == "1" and c.abs_box is not None and _value(c) is not None
    ]
    bars = [c for c in marks if c.role in ("bar", "segment")]
    if bars:
        # px per unit: the median ratio over the taller marks (robust to one edited bar).
        ratios = sorted(
            c.abs_box.h / v
            for c in bars
            if c.abs_box is not None and (v := _value(c) or 0.0) > 0 and c.abs_box.h >= 20
        )
        k = ratios[len(ratios) // 2] if ratios else 0.0
        for c in bars:
            assert c.abs_box is not None
            want = (_value(c) or 0.0) * k
            # integer-pixel rounding: one rounded edge for a bar, two for a stacked segment
            slack = (1.5 if c.role == "segment" else 1.0) + 0.01 * want
            if abs(c.abs_box.h - want) > slack:
                out.append(
                    Finding(
                        "LR-Y-bar-010",
                        f"bar is {c.abs_box.h:.1f}px; value {c.attrs['dd-value']} needs {want:.1f}px",
                        cell=c.id,
                        fix="rebuild from the spec; bar height must stay proportional to value",
                    )
                )
        floors: dict[str, float] = {}
        for c in bars:
            assert c.abs_box is not None
            cat = c.attrs.get("dd-category", c.id)
            floors[cat] = max(floors.get(cat, c.abs_box.bottom), c.abs_box.bottom)
        if floors and max(floors.values()) - min(floors.values()) > 0.5:
            out.append(
                Finding(
                    "LR-Y-bar-011",
                    "bars do not share one zero baseline",
                    fix="every bar grows from the same baseline at value 0",
                )
            )
        if ctx.theme is not None:
            accent = {ctx.theme.c("accent").lower(), ctx.theme.c("accent", 0.12).lower()}
            hot = [c for c in bars if c.style.get("fillColor", "").lower() in accent]
            if len(hot) > 1:
                out.append(
                    Finding(
                        "LR-Y-bar-012",
                        f"{len(hot)} accent bars; accent marks exactly one",
                        cell=hot[1].id,
                        fix="keep focal on one bar",
                    )
                )
    dots = [c for c in marks if c.role == "dot"]
    if len(dots) >= 2:
        pts = [(_value(c) or 0.0, (c.abs_box.cx if c.abs_box else 0.0), c) for c in dots]
        lo = min(pts, key=lambda p: p[0])
        hi = max(pts, key=lambda p: p[0])
        if hi[0] != lo[0]:
            k = (hi[1] - lo[1]) / (hi[0] - lo[0])
            for v, x, c in pts:
                want = lo[1] + (v - lo[0]) * k
                if abs(x - want) > 1.0:
                    out.append(
                        Finding(
                            "LR-Y-bar-010",
                            f"dot sits at x={x:.1f}; its value {c.attrs['dd-value']} maps to {want:.1f}",
                            cell=c.id,
                            fix="rebuild from the spec; both dots share one linear scale",
                        )
                    )
        rows: dict[str, list[float]] = {}
        for _v, x, c in pts:
            rows.setdefault(c.attrs.get("dd-category", c.id), []).append(x)
        for cat, xs in sorted(rows.items()):
            if len(xs) == 2 and 0 < abs(xs[0] - xs[1]) < 9:
                out.append(
                    Finding(
                        "LR-Y-bar-013",
                        f"row {cat!r}: the two dots are {abs(xs[0] - xs[1]):.1f}px apart and read as one",
                        severity="warn",
                        fix="print both values and say the row is too close to resolve, or widen the chart",
                    )
                )
    return out
