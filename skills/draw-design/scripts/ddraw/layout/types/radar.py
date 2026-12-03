"""Radar / spider: 3–5 entities scored on 3–5 criteria (PRD §12.4 #47, reference type-radar.md).

Spec block `radar` → one node per axis (its label, placed 16px outside the outer ring, so callouts
can target a criterion). Everything else is a data mark or decoration: five grid rings and the
spokes are closed `ExtraCell.points` polylines; each series is one filled S3 stencil polygon
(`layout/stencil.py`, fill at 18% opacity so overlaps stay legible); the focal series is accent,
drawn last, 1.8px, with vertex dots. Non-focal series take the theme series palette in order.
`legend_items` returns the series keys (focal first) and the note for the page legend.
"""

from __future__ import annotations

import math
from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import axes, kit
from ddraw.layout.stencil import Path, stencil_cell
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "radar"
RINGS = (0.2, 0.4, 0.6, 0.8, 1.0)
R_FIT = 160
R_MAX = 200
R_MIN = 96
LABEL_GAP = 16  # outer ring → axis label
DOT_R = 4
FILL_OPACITY = 18  # percent
TICK_GAP = 6


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def _axes(spec: Spec) -> list[str]:
    names: list[str] = _block(spec).get("axes", [])
    return names


def _series(spec: Spec) -> list[dict[str, Any]]:
    series: list[dict[str, Any]] = _block(spec).get("series", [])
    return series


def scale_max(block: dict[str, Any]) -> float:
    return float(block.get("max", 10))


def axis_id(i: int) -> str:
    return f"axis-{i + 1}"


def series_colours(series: list[dict[str, Any]]) -> list[kit.Colour]:
    """Accent for the focal series; the theme series palette, in order, for the others."""
    out: list[kit.Colour] = []
    k = 0
    for s in series:
        if s.get("focal"):
            out.append("accent")
        else:
            out.append(f"series:{k}")
            k += 1
    return out


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    if BLOCK not in spec.raw:
        return
    spec.nodes = [Node(id=axis_id(i), label=a, role="axis", index=i) for i, a in enumerate(_axes(spec))]


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                "LR-Y-radar-000",
                'radar diagrams need a "radar" block with axes and series',
                pointer="/radar",
                fix="see references/type-radar.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    names = _axes(spec)
    series = _series(spec)
    budget = registry.type_budget("radar", spec.detail)
    top = scale_max(block)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-radar-006",
                "radar charts are drawn from the radar block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="move the scores into radar.series",
            )
        )
    n_max = budget.get("axes", 5)
    if not 3 <= len(names) <= n_max:
        out.append(
            Finding(
                "LR-Y-radar-004",
                f"{len(names)} axes; a radar reads with 3–{n_max}",
                pointer="/radar/axes",
                fix="above five, split the criteria or use a comparison table; below three, use bars",
            )
        )
    s_max = budget.get("series", 5)
    if len(series) > s_max:
        out.append(
            Finding(
                "LR-Y-radar-005",
                f"{len(series)} series; more than {s_max} polygons turn to mush",
                pointer="/radar/series",
                fix="split into two charts or use a comparison table",
            )
        )
    elif len(series) < 3:
        out.append(
            Finding(
                "LR-Y-radar-005",
                f"{len(series)} series; a radar compares 3–{s_max} entities",
                pointer="/radar/series",
                severity="warn",
                fix="for one or two entities a grouped bar chart or a table is clearer",
            )
        )
    focal = [i for i, s in enumerate(series) if s.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-radar-001",
                f"{len(focal)} focal series; a radar accents exactly one",
                pointer="/radar/series",
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the recommended option focal: true (accent, vertex dots)",
            )
        )
    for i, s in enumerate(series):
        vals = s["values"]
        if len(vals) != len(names):
            out.append(
                Finding(
                    "LR-Y-radar-002",
                    f"series {s['id']!r} has {len(vals)} values for {len(names)} axes",
                    pointer=f"/radar/series/{i}/values",
                    fix="give one score per axis, in axis order",
                )
            )
        for j, v in enumerate(vals):
            if not 0 <= v <= top:
                out.append(
                    Finding(
                        "LR-Y-radar-003",
                        f"score {v} is outside the 0–{axes.fmt_number(top)} scale",
                        pointer=f"/radar/series/{i}/values/{j}",
                        fix="normalise every axis to the same 0–max scale first (the grid starts at 0)",
                    )
                )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {n.id: PNode(node=n, box=Box(0, 0, 8, 8), treatment="mark") for n in spec.nodes}


def legend_items(page: Page) -> Legend:
    keys, note = _keys(page)
    return Legend(keys, note)


# ---------------------------------------------------------------- geometry


def _unit(i: int, n: int) -> tuple[float, float]:
    a = -math.pi / 2 + 2 * math.pi * i / n
    return math.cos(a), math.sin(a)


def _label_boxes(names: list[str], r: float, px: int) -> list[Box]:
    """Axis label boxes relative to the centre: 16px outside the outer ring along the axis;
    top/bottom labels centred, right-side labels start at the anchor, left-side ones end there."""
    out: list[Box] = []
    h = kit.ceil4(px * 1.4)
    for i, name in enumerate(names):
        ux, uy = _unit(i, len(names))
        ax, ay = (r + LABEL_GAP) * ux, (r + LABEL_GAP) * uy
        w = kit.ceil4(kit.width(name, px, "sans") * 1.05 + 4)
        if abs(ux) < 0.2:
            x, y = ax - w / 2, (ay - h if uy < 0 else ay)
        elif ux > 0:
            x, y = ax, ay - h / 2
        else:
            x, y = ax - w, ay - h / 2
        out.append(Box(kit.round4(x), kit.round4(y), w, h))
    return out


def _tick_labels(block: dict[str, Any]) -> list[str]:
    top = scale_max(block)
    unit = str(block.get("unit", ""))
    return [axes.fmt_value(round(top * f, 6), unit) for f in RINGS]


def _extent(names: list[str], block: dict[str, Any], r: float, px: int) -> Box:
    ext = Box(-r, -r, 2 * r, 2 * r)
    for b in _label_boxes(names, r, px):
        ext = ext.union(b)
    tw = max(axes.text_w(t, 8) for t in _tick_labels(block))
    return ext.union(Box(-TICK_GAP - tw, -r - 8, tw, 16))


# ---------------------------------------------------------------- layout


def _swatch(theme: Theme, colour: kit.Colour, focal: bool) -> str:
    return kit.box_style(
        theme,
        fill=colour,
        stroke=colour,
        stroke_width=1.5,
        radius=0,
        extra=[("fillOpacity", str(FILL_OPACITY))],
    )


def _keys(page: Page) -> tuple[list[LegendEntry], str]:
    theme = kit.theme_of(page)
    series = _series(page.spec)
    colours = series_colours(series)
    order = sorted(range(len(series)), key=lambda i: not series[i].get("focal"))
    keys = [
        LegendEntry(
            "focal" if series[i].get("focal") else f"series-{i}",
            series[i]["label"],
            [LegendSwatch(_swatch(theme, colours[i], bool(series[i].get("focal"))), 16, 8)],
        )
        for i in order
    ]
    return keys, str(_block(page.spec).get("note", ""))


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    names = _axes(spec)
    series = _series(spec)
    n = len(names)
    px = int(ramp["node"])
    content_bottom = area.bottom
    avail = Box(area.x, area.y, area.w, content_bottom - area.y)

    r = R_FIT
    ext = _extent(names, block, r, px)
    if not fit:
        r = R_MAX
        while r >= R_MIN:
            ext = _extent(names, block, r, px)
            if ext.w <= avail.w and ext.h <= avail.h:
                break
            r -= 4
        if r < R_MIN:
            raise kit.over_capacity(
                f"the radar needs a radius of at least {R_MIN}px plus its axis labels; the content "
                f"area is {avail.w:.0f}×{avail.h:.0f}px",
                "use a larger preset or fit, shorter axis labels, or drop the subtitle/legend note",
                pointer="/radar/axes",
            )
    if fit:
        cx, cy = kit.ceil4(area.x - ext.x), kit.ceil4(area.y - ext.y)
    else:
        cx = kit.round4(avail.x + (avail.w - ext.w) / 2 - ext.x)
        cy = kit.round4(avail.y + (avail.h - ext.h) / 2 - ext.y)
    top = scale_max(block)

    def at(i: int, frac: float) -> tuple[float, float]:
        ux, uy = _unit(i, n)
        return (round(cx + frac * r * ux, 2), round(cy + frac * r * uy, 2))

    # Grid rings (closed polygons) and spokes: hairlines behind everything.
    for k, f in enumerate(RINGS):
        pts = [at(i, f) for i in range(n)]
        outer = k == len(RINGS) - 1
        page.extras.append(
            ExtraCell(
                f"ring-{k + 1}",
                "gridline",
                Box(0, 0, 0, 0),
                style=kit.polyline_style(theme, ("ink", 0.20 if outer else 0.10), 1.0 if outer else 0.8),
                points=[*pts, pts[0]],
                z="back",
            )
        )
    for i in range(n):
        page.extras.append(
            ExtraCell(
                f"spoke-{i + 1}",
                "spoke",
                Box(0, 0, 0, 0),
                style=kit.polyline_style(theme, ("ink", 0.20), 0.8),
                points=[(float(cx), float(cy)), at(i, 1.0)],
                z="back",
            )
        )

    # Series: non-focal smallest area first, then the focal one on top.
    colours = series_colours(series)

    def area_of(s: dict[str, Any]) -> float:
        pts = [at(i, v / top) for i, v in enumerate(s["values"])]
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1], strict=True))) / 2

    order = sorted(range(len(series)), key=lambda i: (bool(series[i].get("focal")), area_of(series[i])))
    for i in order:
        s = series[i]
        focal = bool(s.get("focal"))
        pts = [at(j, v / top) for j, v in enumerate(s["values"])]
        cell = stencil_cell(
            f"series-{s['id']}",
            "series",
            [Path.polygon(pts)],
            theme,
            fill=colours[i],
            stroke=colours[i],
            stroke_width=1.8 if focal else 1.5,
            extra=[("fillOpacity", str(FILL_OPACITY))],
        )
        cell.user = {
            "dd-series": s["label"],
            "dd-values": ",".join(axes.data_attr(v) for v in s["values"]),
            **({"dd-focal-series": "1"} if focal else {}),
        }
        page.extras.append(cell)
    for i in order:
        s = series[i]
        if not s.get("focal"):
            continue
        for j, v in enumerate(s["values"]):
            x, y = at(j, v / top)
            page.extras.append(
                ExtraCell(
                    f"dot-{s['id']}-{j + 1}",
                    "dot",
                    Box(x - DOT_R, y - DOT_R, 2 * DOT_R, 2 * DOT_R),
                    style=kit.ellipse_style(theme, fill="accent", stroke="none"),
                    mark=True,
                    user={"dd-series": s["label"], "dd-value": axes.data_attr(v), "dd-category": names[j]},
                )
            )

    # Axis labels (the nodes) and scale ticks on the top axis only.
    for i, b in enumerate(_label_boxes(names, r, px)):
        pn = page.nodes[axis_id(i)]
        pn.box = b.moved(cx, cy)
        ux, _uy = _unit(i, n)
        align = "center" if abs(ux) < 0.2 else ("left" if ux > 0 else "right")
        pn.style = kit.text_style(theme, family="sans", size=px, color="ink", bold=True, align=align)
        pn.label = kit.esc(names[i])
    ticks = _tick_labels(block)
    tw = max(axes.text_w(t, 8) for t in ticks)
    for k, (f, t) in enumerate(zip(RINGS, ticks, strict=True)):
        y = cy - f * r
        page.extras.append(
            axes.text(
                theme,
                f"tick-{k + 1}",
                t,
                Box(kit.round4(cx - TICK_GAP - tw), kit.round4(y - 6), tw, 12),
                align="right",
            )
        )


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    """Re-check on the emitted file: ≤ 5 series polygons, at most one focal series, and vertex dots
    only on that series (one per axis)."""
    out: list[Finding] = []
    polys = [c for c in page.cells.values() if c.role == "series"]
    budget = registry.type_budget("radar", ctx.detail).get("series", 5)
    if len(polys) > budget:
        out.append(Finding("LR-Y-radar-005", f"{len(polys)} series; at most {budget}", cell=polys[-1].id))
    focal = [c for c in polys if c.attrs.get("dd-focal-series") == "1"]
    if len(focal) > 1:
        out.append(Finding("LR-Y-radar-001", f"{len(focal)} focal series; exactly one", cell=focal[1].id))
    dots = [c for c in page.cells.values() if c.role == "dot"]
    names = {c.attrs.get("dd-series", "") for c in dots}
    n_axes = sum(
        1 for c in page.cells.values() if c.role == "axis" and c.vertex and c.attrs.get("dd-deco") != "1"
    )
    if dots and (
        len(names) != 1 or not focal or names != {focal[0].attrs.get("dd-series", "")} or len(dots) != n_axes
    ):
        out.append(
            Finding(
                "LR-Y-radar-007",
                "vertex dots belong on the focal series only, one per axis",
                cell=dots[0].id,
                severity="warn",
            )
        )
    return out
