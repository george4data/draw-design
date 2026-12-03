"""Scatter plot (PRD §12.4 #40, reference type-scatter.md): 5–30 points on two linear axes.

Spec block `scatter`. Every point is a dot at its exact data position (`mark=True`, `dd-x` /
`dd-y`); unlabelled points are decoration. The focal point and at most two annotated points are
nodes: a transparent box on the 4px grid holding the dot and its printed label, so `focal`,
callouts and the accent budget see them. Labels are placed beside their dot where they cross no
other dot, axis, trend line or label (`LAYOUT-001` when no side is free). An optional least-squares
trend line (dashed) is refused when the correlation is weak. The lint hook re-reads `dd-x` / `dd-y`
to prove every dot still sits on the two scales.
"""

from __future__ import annotations

import math
from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import axes, kit
from ddraw.layout.types import _xy
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "scatter"
TOP_ROOM = 8
RIGHT_ROOM = 16  # half of the last x tick label
FIT_W = 640
FIT_H = 320
MIN_W, MIN_H = 240, 160
R, R_FOCAL = 5, 6
LABEL_GAP = 6
MIN_R = 0.5  # |Pearson r| below which a trend line is refused
CORNERS = ("tl", "tr", "bl", "br")


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def _points(spec: Spec) -> list[dict[str, Any]]:
    pts: list[dict[str, Any]] = _block(spec).get("points", [])
    return pts


def point_id(p: dict[str, Any], i: int) -> str:
    return str(p.get("id") or f"point-{i + 1}")


def printed(p: dict[str, Any]) -> bool:
    return bool(p.get("focal") or p.get("annotate"))


def padded_ticks(vals: list[float], zero: bool) -> axes.Ticks:
    """Nice ticks whose domain keeps a dot off the plot edge: a value exactly on the end tick
    would be half outside the plot, so the domain is cut 2% past the data on its open sides."""
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.02 or abs(hi) * 0.02 or 0.5
    return axes.nice_ticks(lo if zero and lo >= 0 else lo - pad, hi + pad, zero=zero)


def pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 3:
        return 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return 0.0
    return sxy / math.sqrt(sxx * syy)


def least_squares(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """Least squares `y = a + b·x` as (a, b)."""
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / sxx if sxx else 0.0
    return my - b * mx, b


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    if BLOCK not in spec.raw:
        return
    spec.nodes = [
        Node(id=point_id(p, i), label=p["label"], role="point", focal=bool(p.get("focal")), index=i)
        for i, p in enumerate(_points(spec))
        if printed(p)
    ]


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                "LR-Y-scatter-000",
                'scatter plots need a "scatter" block with x, y and points',
                pointer="/scatter",
                fix="see references/type-scatter.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    pts = _points(spec)
    budget = registry.type_budget("scatter", spec.detail)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-scatter-006",
                "scatter plots are drawn from the scatter block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="move the data into scatter.points and remove nodes/edges",
            )
        )
    cap = budget.get("points", 30)
    if len(pts) > cap:
        out.append(
            Finding(
                "LR-Y-scatter-002",
                f"{len(pts)} points; at most {cap} before the plot turns to mush",
                pointer="/scatter/points",
                fix="bin into a density view, or show the crowd as a beeswarm",
            )
        )
    elif len(pts) < 5:
        out.append(
            Finding(
                "LR-Y-scatter-002",
                f"{len(pts)} points; describe the relationship in a sentence instead (5–30 points)",
                pointer="/scatter/points",
                severity="warn",
            )
        )
    focal = [i for i, p in enumerate(pts) if p.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-scatter-001",
                f"{len(focal)} focal points; accent marks exactly one",
                pointer=f"/scatter/points/{focal[1]}/focal",
                fix="keep focal on the point the title is about",
            )
        )
    elif not focal:
        out.append(
            Finding(
                "LR-Y-scatter-001",
                "no focal point; mark the one point the title is about",
                pointer="/scatter/points",
                severity="warn",
            )
        )
    labelled = [i for i, p in enumerate(pts) if printed(p)]
    cap_l = budget.get("labels", 3)
    if len(labelled) > cap_l:
        out.append(
            Finding(
                "LR-Y-scatter-003",
                f"{len(labelled)} printed labels; label the focal point and at most two outliers",
                pointer=f"/scatter/points/{labelled[cap_l]}",
                fix="drop annotate from the least notable points",
            )
        )
    if block.get("trend") and len(pts) >= 3:
        r = pearson([float(p["x"]) for p in pts], [float(p["y"]) for p in pts])
        if abs(r) < MIN_R:
            out.append(
                Finding(
                    "LR-Y-scatter-004",
                    f"the correlation is weak (r = {r:.2f}); a trend line would force a fit the data lacks",
                    pointer="/scatter/trend",
                    fix=f"drop trend (it needs |r| ≥ {MIN_R})",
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


# ---------------------------------------------------------------- styles


def dot_style(theme: Theme, focal: bool) -> str:
    if focal:
        return kit.ellipse_style(theme, fill=("accent", 0.15), stroke="accent", stroke_width=1.2)
    return kit.ellipse_style(theme, fill=("muted", 0.20), stroke="muted", stroke_width=1.0)


def trend_style(theme: Theme) -> str:
    return kit.polyline_style(theme, ("ink", 0.3), 1.0, dashed="4 3")


def _keys(page: Page) -> tuple[list[LegendEntry], str]:
    theme = kit.theme_of(page)
    block = _block(page.spec)
    pts = _points(page.spec)
    labels: dict[str, str] = block.get("keys", {})
    keys: list[LegendEntry] = []
    focal = next((p for p in pts if p.get("focal")), None)
    if focal is not None:
        keys.append(
            LegendEntry(
                "focal", labels.get("focal", focal["label"]), [LegendSwatch(dot_style(theme, True), 12, 12)]
            )
        )
    keys.append(
        LegendEntry("other", labels.get("other", "Other"), [LegendSwatch(dot_style(theme, False), 12, 12)])
    )
    if block.get("trend"):
        keys.append(
            LegendEntry(
                "trend",
                labels.get("trend", "Trend"),
                [LegendSwatch(kit.line_style(theme, ("ink", 0.3), 1.0, dashed="4 3"), 24, 8)],
            )
        )
    return keys, str(block.get("note", ""))


# ---------------------------------------------------------------- layout


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    pts = _points(spec)
    zero = bool(block.get("zero", True))
    xu, yu = str(block.get("xUnit", "")), str(block.get("yUnit", ""))
    x_title, y_title = str(block["x"]), str(block["y"])
    arrow_px = int(ramp["arrow"])
    xs = [float(p["x"]) for p in pts]
    ys = [float(p["y"]) for p in pts]
    tx, ty = padded_ticks(xs, zero), padded_ticks(ys, zero)
    content_bottom = area.bottom

    plot_x = kit.ceil4(area.x + _xy.y_gutter(ty, yu, y_title, arrow_px))
    below = 8 + 12 + 8 + 12  # tick labels, gap, axis title
    if fit:
        span_x = axes.grid_span(FIT_W, tx.intervals)
        span_y = axes.grid_span(FIT_H, ty.intervals)
        baseline = area.y + TOP_ROOM + span_y
    else:
        span_x = axes.grid_span(area.right - RIGHT_ROOM - plot_x, tx.intervals)
        baseline = int((content_bottom - below) // 4) * 4
        span_y = axes.grid_span(baseline - (area.y + TOP_ROOM), ty.intervals)
        if span_x < MIN_W or span_y < MIN_H:
            raise kit.over_capacity(
                f"the plot is {span_x} × {span_y}px; a scatter plot needs at least {MIN_W} × {MIN_H}px",
                "use a larger preset or fit, or drop the legend/subtitle",
            )
    plot_r = plot_x + span_x
    top = baseline - span_y
    sx = axes.LinearScale(tx.lo, tx.hi, plot_x, plot_r)
    sy = axes.LinearScale(ty.lo, ty.hi, baseline, top)
    _xy.y_axis(page, theme, ty, plot_x, plot_r, baseline, span_y // ty.intervals, yu, y_title, arrow_px)

    step_x = span_x // tx.intervals
    for k, v in enumerate(tx.values):
        x = plot_x + k * step_x
        if k:
            page.extras.append(axes.vline(theme, f"grid-x-{k}", x, top, baseline))
        lab = tx.label(v, xu)
        tw = max(32, axes.text_w(lab, arrow_px))
        page.extras.append(
            axes.text(
                theme, f"tick-x-{k}", lab, Box(kit.round4(x - tw / 2), baseline + 8, tw, 12), size=arrow_px
            )
        )
    aw = axes.text_w(x_title.upper(), 8, "mono", 0.14)
    page.extras.append(
        axes.text(
            theme,
            "axis-title-x",
            x_title.upper(),
            Box(kit.round4(plot_x + span_x / 2 - aw / 2), baseline + 28, aw, 12),
            role="axis-title",
            tracking=0.14,
        )
    )

    plot = Box(plot_x, top, span_x, span_y)
    blocked: list[Box] = []
    corners: dict[str, str] = block.get("corners", {})
    for corner in CORNERS:
        txt = corners.get(corner, "").upper()
        if not txt:
            continue
        w = axes.text_w(txt, arrow_px, "mono", 0.06)
        lft = corner in ("tl", "bl")
        bx = Box(
            plot_x + 8 if lft else plot_r - 8 - w, top + 8 if corner[0] == "t" else baseline - 8 - 12, w, 12
        )
        blocked.append(bx)
        page.extras.append(
            axes.text(
                theme,
                f"corner-{corner}",
                txt,
                bx,
                role="corner-label",
                size=arrow_px,
                color="soft",
                align="left" if lft else "right",
                tracking=0.06,
            )
        )

    trend: tuple[tuple[float, float], tuple[float, float]] | None = None
    if block.get("trend"):
        a, b = least_squares(xs, ys)
        x0, x9 = min(xs), max(xs)
        # Clip the fitted segment to the plot's value range.
        lo_y, hi_y = ty.lo, ty.hi
        segs = [(x0, a + b * x0), (x9, a + b * x9)]
        if b:
            clipped = []
            for xv, yv in segs:
                if yv < lo_y:
                    xv, yv = (lo_y - a) / b, lo_y
                elif yv > hi_y:
                    xv, yv = (hi_y - a) / b, hi_y
                clipped.append((xv, yv))
            segs = clipped
        (ax_, ay_), (bx_, by_) = segs
        trend = ((sx(ax_), sy(ay_)), (sx(bx_), sy(by_)))
        page.extras.append(
            ExtraCell(
                "trend",
                "trend",
                Box(0, 0, 0, 0),
                style=trend_style(theme),
                points=[
                    (round(trend[0][0], 2), round(trend[0][1], 2)),
                    (round(trend[1][0], 2), round(trend[1][1], 2)),
                ],
                z="back",
                mark=True,
                user={"dd-intercept": axes.data_attr(round(a, 6)), "dd-slope": axes.data_attr(round(b, 6))},
            )
        )

    dots: list[tuple[int, Box]] = []
    for i, p in enumerate(pts):
        r = R_FOCAL if p.get("focal") else R
        cx, cy = sx(float(p["x"])), sy(float(p["y"]))
        dots.append((i, Box(round(cx - r, 2), round(cy - r, 2), 2 * r, 2 * r)))
    # Unlabelled points first (decoration), then the printed ones (nodes) on top.
    for i, dot in dots:
        p = pts[i]
        if printed(p):
            continue
        page.extras.append(
            ExtraCell(
                f"{point_id(p, i)}-dot",
                "dot",
                dot,
                style=dot_style(theme, False),
                mark=True,
                user=_data(p),
            )
        )
    axis_boxes = [Box(plot_x - 1, top, 2, span_y), Box(plot_x, baseline - 1, span_x, 2)]
    order = sorted((i for i, _d in dots if printed(pts[i])), key=lambda i: not pts[i].get("focal"))
    for i in order:
        p = pts[i]
        dot = dots[i][1]
        focal = bool(p.get("focal"))
        txt = p["label"].upper()
        tw = axes.text_w(txt, arrow_px, "mono", 0.06)
        g = LABEL_GAP
        cy = dot.cy
        tries = [
            Box(kit.ceil4(dot.right + g), kit.round4(cy - 6), tw, 12),  # right
            Box(int((dot.x - g) // 4) * 4 - tw, kit.round4(cy - 6), tw, 12),  # left
            Box(kit.round4(dot.cx - tw / 2), int((dot.y - 4) // 4) * 4 - 12, tw, 12),  # above
            Box(kit.round4(dot.cx - tw / 2), kit.ceil4(dot.bottom + 4), tw, 12),  # below
            Box(kit.ceil4(dot.right + 2), int((dot.y - 2) // 4) * 4 - 12, tw, 12),  # above right
            Box(int((dot.x - 2) // 4) * 4 - tw, int((dot.y - 2) // 4) * 4 - 12, tw, 12),  # above left
            Box(kit.ceil4(dot.right + 2), kit.ceil4(dot.bottom + 2), tw, 12),  # below right
            Box(int((dot.x - 2) // 4) * 4 - tw, kit.ceil4(dot.bottom + 2), tw, 12),  # below left
        ]
        others = [d.inflate(2) for j, d in dots if j != i]
        placed: tuple[Box, Box] | None = None
        for lb in tries:
            node = _snap(dot.union(lb))
            if (
                plot.contains(lb)
                and not any(lb.intersects(o) for o in others)
                and not any(lb.intersects(o) for o in axis_boxes)
                and not any(node.intersects(o) for o in blocked)
                and not (trend and _seg_hits(trend, lb.inflate(2)))
            ):
                placed = (lb, node)
                break
        if placed is None:
            raise kit.over_capacity(
                f"no room for the label of {point_id(p, i)!r} without covering a point, the trend or a label",
                "shorten the label, drop annotate, or use a larger preset",
                pointer=f"/scatter/points/{i}",
            )
        lb, node = placed
        blocked.append(node)
        nid = point_id(p, i)
        pn = page.nodes[nid]
        pn.box = node
        pn.style = kit.box_style(theme, fill="none", stroke="none", radius=0)
        pn.label = ""
        page.extras.append(
            ExtraCell(
                f"{nid}-dot",
                "dot",
                dot.moved(-node.x, -node.y),
                style=dot_style(theme, focal),
                parent=nid,
                mark=True,
                user=_data(p),
            )
        )
        align = "right" if lb.right <= dot.x else "left" if lb.x >= dot.right else "center"
        page.extras.append(
            axes.text(
                theme,
                f"{nid}-label",
                txt,
                lb.moved(-node.x, -node.y),
                role="point-label",
                size=arrow_px,
                color="accent" if focal else "muted",
                bold=focal,
                align=align,
                tracking=0.06,
                parent=nid,
            )
        )


def _data(p: dict[str, Any]) -> dict[str, str]:
    return {
        "dd-x": axes.data_attr(float(p["x"])),
        "dd-y": axes.data_attr(float(p["y"])),
        "dd-category": p["label"],
        "tooltip": p["label"],
    }


def _snap(b: Box) -> Box:
    x, y = int(b.x // 4) * 4, int(b.y // 4) * 4
    return Box(x, y, kit.ceil4(b.right) - x, kit.ceil4(b.bottom) - y)


def _seg_hits(seg: tuple[tuple[float, float], tuple[float, float]], box: Box) -> bool:
    """Does the segment cross the box? (sampled every 2px: labels are small)."""
    (x0, y0), (x1, y1) = seg
    n = max(2, int(math.hypot(x1 - x0, y1 - y0) / 2))
    for k in range(n + 1):
        t = k / n
        x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        if box.x <= x <= box.right and box.y <= y <= box.bottom:
            return True
    return False


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    dots = [c for c in page.cells.values() if c.role == "dot" and c.abs_box is not None and "dd-x" in c.attrs]
    seen: set[str] = set()
    for key in ("dd-x", "dd-y"):
        pts = [
            (v, c.abs_box.cx if key == "dd-x" else c.abs_box.cy, c)
            for c in dots
            if c.abs_box is not None and (v := _xy.num(c, key)) is not None
        ]
        for c, got, want in _xy.misfits(pts):
            if c.id in seen:
                continue
            seen.add(c.id)
            axis = key[3:]
            out.append(
                Finding(
                    "LR-Y-scatter-010",
                    f"dot sits at {axis}={got:.1f}; its {axis} value {c.attrs[key]} maps to {want:.1f}",
                    cell=c.id,
                    fix="rebuild from the spec; every dot shares one scale per axis",
                )
            )
    if ctx.theme is not None:
        accent = ctx.theme.c("accent").lower()
        hot = [c for c in dots if c.style.get("strokeColor", "").lower() == accent]
        if len(hot) > 1:
            out.append(
                Finding(
                    "LR-Y-scatter-011",
                    f"{len(hot)} accent points; accent marks exactly one",
                    cell=hot[1].id,
                    fix="keep focal on one point",
                )
            )
    return out
