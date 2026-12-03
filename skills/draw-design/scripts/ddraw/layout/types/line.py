"""Line chart (PRD §12.4 #39, reference type-line.md): 1–5 series over 4–12 ordered x positions.

Spec block `line` → one node per series: its direct end label right of the plot (a sans name on
the 4px grid), so `focal`, callouts and the accent budget see the series. The series itself is a
decoration polyline through its points (`ExtraCell.points`, straight segments, never smoothed;
a `null` value breaks the line into separate runs). The focal series is accent at 1.8px with a
dot on every vertex; the others are theme series colours at 1.2px with no dots. Dots carry
`dd-value`, `dd-series` and `dd-category`, polylines `dd-values`; the lint hook re-reads both to
prove every vertex still sits on one value scale. An optional area fill under the focal series is
an S3 stencil at 8% opacity.
"""

from __future__ import annotations

from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode, Point
from ddraw.layout import axes, kit
from ddraw.layout.stencil import Path, stencil_cell
from ddraw.layout.types import _xy
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "line"
X_ZONE = 24  # baseline → bottom of the x labels
TOP_ROOM = 8  # above the top tick: half a tick label
FIT_H = 320
FIT_STEP = 96
MIN_H = 120
DOT_R = 4
LABEL_GAP = 12  # last vertex → end label


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def _series(spec: Spec) -> list[dict[str, Any]]:
    series: list[dict[str, Any]] = _block(spec).get("series", [])
    return series


def series_id(s: dict[str, Any], i: int) -> str:
    return str(s.get("id") or f"series-{i + 1}")


def values_of(s: dict[str, Any]) -> list[float | None]:
    return [None if v is None else float(v) for v in s.get("values", [])]


def _colour(series: list[dict[str, Any]], i: int) -> kit.Colour:
    """Focal = accent; the others take series:0, series:1, … in order, skipping none."""
    if series[i].get("focal"):
        return "accent"
    k = sum(1 for s in series[:i] if not s.get("focal"))
    return f"series:{k}"


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    if BLOCK not in spec.raw:
        return
    spec.nodes = [
        Node(id=series_id(s, i), label=s["name"], role="series", focal=bool(s.get("focal")), index=i)
        for i, s in enumerate(_series(spec))
    ]


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                "LR-Y-line-000",
                'line charts need a "line" block with x and series',
                pointer="/line",
                fix="see references/type-line.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    xs: list[str] = block.get("x", [])
    series = _series(spec)
    budget = registry.type_budget("line", spec.detail)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-line-006",
                "line charts are drawn from the line block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="move the data into line.series and remove nodes/edges",
            )
        )
    n_pts = len(xs)
    if n_pts > budget.get("points", 12):
        out.append(
            Finding(
                "LR-Y-line-002",
                f"{n_pts} x positions; at most {budget.get('points', 12)} stay legible",
                pointer="/line/x",
                fix="aggregate into periods (weeks → months)",
            )
        )
    elif n_pts < 4:
        out.append(
            Finding(
                "LR-Y-line-002",
                f"{n_pts} x positions; a line needs 4–12 points (fewer: say it in a sentence or a bar chart)",
                pointer="/line/x",
                severity="warn",
            )
        )
    if len(series) > budget.get("series", 5):
        out.append(
            Finding(
                "LR-Y-line-002",
                f"{len(series)} series; at most {budget.get('series', 5)} before the lines turn to mush",
                pointer="/line/series",
                fix="drop or merge series, or split into small multiples",
            )
        )
    for i, s in enumerate(series):
        vals = values_of(s)
        if len(vals) != n_pts:
            out.append(
                Finding(
                    "LR-Y-line-003",
                    f"series {s['name']!r} has {len(vals)} values for {n_pts} x positions",
                    pointer=f"/line/series/{i}/values",
                    fix="one value per x position, null for a gap",
                )
            )
        if sum(1 for v in vals if v is not None) < 2:
            out.append(
                Finding(
                    "LR-Y-line-003",
                    f"series {s['name']!r} has fewer than two values; there is no line to draw",
                    pointer=f"/line/series/{i}/values",
                )
            )
    focal = [i for i, s in enumerate(series) if s.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-line-001",
                f"{len(focal)} focal series; accent marks exactly one",
                pointer=f"/line/series/{focal[1]}/focal",
                fix="keep focal on the series the title is about",
            )
        )
    elif not focal and len(series) > 1:
        out.append(
            Finding(
                "LR-Y-line-001",
                "no focal series; mark the one the title is about",
                pointer="/line/series",
                severity="warn",
            )
        )
    if block.get("area"):
        if not focal:
            out.append(
                Finding(
                    "LR-Y-line-005",
                    "area fill shades the focal series; there is none",
                    pointer="/line/area",
                    fix="mark one series focal, or drop area",
                )
            )
        elif any(v is not None and v < 0 for v in values_of(series[focal[0]])):
            out.append(
                Finding(
                    "LR-Y-line-005",
                    "area fill closes to the zero baseline; the focal series goes negative",
                    pointer="/line/area",
                    fix="drop area for signed data",
                )
            )
        elif any(v is None for v in values_of(series[focal[0]])):
            out.append(
                Finding(
                    "LR-Y-line-005",
                    "area fill would bridge a gap in the focal series",
                    pointer="/line/area",
                    fix="drop area, or fill the gap with real data",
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


def line_width(focal: bool) -> float:
    return 1.8 if focal else 1.2


def dot_style(theme: Theme) -> str:
    return kit.ellipse_style(theme, fill="accent", stroke="none")


def _keys(page: Page) -> tuple[list[LegendEntry], str]:
    theme = kit.theme_of(page)
    block = _block(page.spec)
    series = _series(page.spec)
    labels: dict[str, str] = block.get("keys", {})
    keys: list[LegendEntry] = []
    for i, s in enumerate(series):
        focal = bool(s.get("focal"))
        sw = [LegendSwatch(kit.line_style(theme, _colour(series, i), line_width(focal)), 24, 8)]
        if focal:
            sw.insert(0, LegendSwatch(dot_style(theme), 8, 8))
        key = "focal" if focal else f"series-{i}"
        keys.append(LegendEntry(key, labels.get(series_id(s, i), s["name"]), sw))
    return keys, str(block.get("note", ""))


# ---------------------------------------------------------------- layout


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    xs: list[str] = block["x"]
    series = _series(spec)
    unit = str(block.get("unit", ""))
    title = str(block.get("axis", ""))
    name_px, arrow_px = int(ramp["node"]), int(ramp["arrow"])
    n = len(xs)
    allv = [v for s in series for v in values_of(s) if v is not None]
    ticks = axes.nice_ticks(min(allv), max(allv))
    content_bottom = area.bottom

    label_w = max(axes.text_w(s["name"], name_px, "sans") for s in series)
    x_need = max(axes.text_w(x, arrow_px) for x in xs) + 8
    plot_x = kit.ceil4(area.x + _xy.y_gutter(ticks, unit, title, arrow_px))
    right_room = LABEL_GAP + label_w
    if fit:
        step = max(FIT_STEP, kit.ceil4(x_need))
    else:
        step = int((area.right - right_room - plot_x) / max(1, n - 1) // 4) * 4
        if step < x_need:
            raise kit.over_capacity(
                f"{n} x positions leave {step}px each; the longest x label needs {x_need}px",
                "use doc-wide or fit, fewer points, or shorter x labels",
                pointer="/line/x",
            )
    plot_r = plot_x + step * (n - 1)
    k_int = ticks.intervals
    if fit:
        span = axes.grid_span(FIT_H, k_int)
        baseline = area.y + TOP_ROOM + span
    else:
        baseline = int((content_bottom - X_ZONE) // 4) * 4
        span = axes.grid_span(baseline - (area.y + TOP_ROOM), k_int)
        if span < MIN_H:
            raise kit.over_capacity(
                f"the plot is {span}px tall; a line chart needs at least {MIN_H}px",
                "use a taller preset or fit, or drop the legend/subtitle",
            )
    top = baseline - span
    step_px = span // k_int
    yscale = axes.LinearScale(ticks.lo, ticks.hi, baseline, top)
    zero_y = yscale(0.0) if ticks.lo < 0 < ticks.hi else None
    _xy.y_axis(page, theme, ticks, plot_x, plot_r, baseline, step_px, unit, title, arrow_px, zero_y=zero_y)

    for i, x in enumerate(xs):
        cx = plot_x + i * step
        w = max(32, axes.text_w(x, arrow_px))
        page.extras.append(
            axes.text(theme, f"x-{i + 1}", x, Box(kit.round4(cx - w / 2), baseline + 8, w, 12), size=arrow_px)
        )

    order = sorted(range(len(series)), key=lambda i: bool(series[i].get("focal")))  # focal paints last
    focal_i = next((i for i, s in enumerate(series) if s.get("focal")), None)
    if block.get("area") and focal_i is not None:
        vals = values_of(series[focal_i])
        pts = [(plot_x + j * step, yscale(v)) for j, v in enumerate(vals) if v is not None]
        poly = Path.polygon([(pts[0][0], baseline), *pts, (pts[-1][0], baseline)])
        page.extras.append(
            stencil_cell(
                f"{series_id(series[focal_i], focal_i)}-area",
                "area",
                [poly],
                theme,
                fill="accent",
                extra=[("fillOpacity", "8")],
            )
        )
    for i in order:
        s = series[i]
        sid = series_id(s, i)
        focal = bool(s.get("focal"))
        vals = values_of(s)
        stroke = _colour(series, i)
        runs: list[list[tuple[int, float]]] = [[]]
        for j, v in enumerate(vals):
            if v is None:
                if runs[-1]:
                    runs.append([])
            else:
                runs[-1].append((j, v))
        runs = [r for r in runs if r]
        for r_i, run in enumerate(runs):
            pts2: list[Point] = [(plot_x + j * step, round(yscale(v), 2)) for j, v in run]
            if len(pts2) == 1:  # an isolated value between gaps: a short tick keeps it visible
                (px, py) = pts2[0]
                pts2 = [(px - 3, py), (px + 3, py)]
            page.extras.append(
                ExtraCell(
                    f"{sid}-line" + (f"-{r_i + 1}" if len(runs) > 1 else ""),
                    "series-line",
                    Box(0, 0, 0, 0),
                    style=kit.polyline_style(theme, stroke, line_width(focal)),
                    points=pts2,
                    z="back",
                    mark=True,
                    user={
                        "dd-series": s["name"],
                        "dd-values": ",".join(axes.data_attr(v) for _j, v in run),
                        "dd-index": ",".join(str(j) for j, _v in run),
                    },
                )
            )
        if focal:
            for j, v in enumerate(vals):
                if v is None:
                    continue
                cx, cy = plot_x + j * step, yscale(v)
                page.extras.append(
                    ExtraCell(
                        f"{sid}-dot-{j + 1}",
                        "dot",
                        Box(cx - DOT_R, round(cy - DOT_R, 2), 2 * DOT_R, 2 * DOT_R),
                        style=dot_style(theme),
                        z="back",
                        mark=True,
                        user={"dd-value": axes.data_attr(v), "dd-series": s["name"], "dd-category": xs[j]},
                    )
                )

    # End labels (the series nodes): at the last value's height, pushed apart, never overlapping.
    ends: list[tuple[float, int]] = []
    for i, s in enumerate(series):
        last = [v for v in values_of(s) if v is not None][-1]
        ends.append((yscale(last), i))
    ends.sort()
    lx = kit.ceil4(plot_r + LABEL_GAP)
    tops: list[float] = []
    for cy, _i in ends:
        t = float(kit.round4(cy - 8))
        if tops and t < tops[-1] + 16:
            t = tops[-1] + 16
        tops.append(t)
    overflow = tops[-1] + 16 - (baseline + 8) if tops else 0
    if overflow > 0:
        tops = [t - overflow for t in tops]
        for k in range(len(tops) - 2, -1, -1):
            tops[k] = min(tops[k], tops[k + 1] - 16)
    if tops and tops[0] < area.y:
        raise kit.over_capacity(
            "the series end labels do not fit beside the plot",
            "use a taller preset or fit, or fewer series",
            pointer="/line/series",
        )
    for (_cy, i), ty in zip(ends, tops, strict=True):
        s = series[i]
        pn = page.nodes[series_id(s, i)]
        pn.box = Box(lx, ty, axes.text_w(s["name"], name_px, "sans"), 16)
        pn.style = kit.text_style(
            theme, family="sans", size=name_px, color=_colour(series, i), align="left", bold=True
        )
        pn.label = kit.esc(s["name"])


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    pts: list[tuple[float, float, Any]] = []
    for c in page.cells.values():
        if c.attrs.get("dd-deco") != "1":
            continue
        if c.role == "dot" and c.abs_box is not None and (v := _xy.num(c, "dd-value")) is not None:
            pts.append((v, c.abs_box.cy, c))
        elif c.role == "series-line" and "dd-values" in c.attrs:
            vals = [float(x) for x in c.attrs["dd-values"].split(",")]
            # The lint model reads a free edge's waypoints but not its sourcePoint / targetPoint:
            # check the interior vertices then (the focal dots cover the end values).
            if len(c.path) == len(vals) - 2:
                vals = vals[1:-1]
            if not vals:
                continue
            if len(vals) == 1 and len(c.path) != 1:
                continue
            if len(vals) != len(c.path):
                out.append(
                    Finding(
                        "LR-Y-line-010",
                        f"series line has {len(c.path)} vertices for {len(vals)} values",
                        cell=c.id,
                        fix="rebuild from the spec; one vertex per value",
                    )
                )
                continue
            pts += [(v, p[1], c) for v, p in zip(vals, c.path, strict=True)]
    seen: set[str] = set()
    for c, got, want in _xy.misfits(pts):
        if c.id in seen:
            continue
        seen.add(c.id)
        out.append(
            Finding(
                "LR-Y-line-010",
                f"a vertex sits at y={got:.1f}; its value maps to y={want:.1f}",
                cell=c.id,
                fix="rebuild from the spec; every series shares one value scale",
            )
        )
    return out
