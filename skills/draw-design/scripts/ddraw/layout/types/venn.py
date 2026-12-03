"""Venn: two or three overlapping sets with one focal intersection (PRD §12.4 #20, type-venn.md).

Spec block `venn.sets[]` + `venn.intersections[]`. Circles are decoration (they overlap by
design, so they cannot be nodes); the nodes are the set labels, placed outside their circle, and
the intersection labels, placed inside their region. The focal intersection is marked with an
accent label stroke. The clipped accent tint of the reference needs a computed stencil (S3) and is
not drawn.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "venn"
R_MAX = 160
R_MIN = 88
R_FIT = 144
SEP3 = 0.5  # three sets: centre distance from the centroid, in radii
SEP2 = 0.45  # two sets: centre distance from the middle, in radii
LABEL_GAP = 16  # circle → set label
NAME_H, SUB_H = 18, 14
PAD_X, PAD_Y = 10, 6  # focal label box padding
EDGE_CLEAR = 6  # intersection label → circle stroke
STROKES = ("ink", "muted", "soft")
FILL_ALPHA = (0.05, 0.06, 0.06)


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def prepare(spec: Spec) -> None:
    b = _block(spec)
    nodes = [
        Node(id=s["id"], label=s["label"], sublabel=s.get("sublabel", ""), role="set", index=i)
        for i, s in enumerate(b["sets"])
    ]
    k = len(nodes)
    nodes += [
        Node(
            id=x["id"],
            label=x["label"],
            sublabel=x.get("sublabel", ""),
            role="intersection",
            focal=bool(x.get("focal", False)),
            index=k + i,
        )
        for i, x in enumerate(b["intersections"])
    ]
    spec.nodes = nodes


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    b = _block(spec)
    set_ids = [s["id"] for s in b["sets"]]
    focal = [x for x in b["intersections"] if x.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-venn-001",
                f"{len(focal)} focal intersections; a venn has exactly one sweet spot",
                pointer=f"/{BLOCK}/intersections",
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the one intersection the figure exists to show with focal: true",
            )
        )
    seen: dict[frozenset[str], int] = {}
    for i, x in enumerate(b["intersections"]):
        ptr = f"/{BLOCK}/intersections/{i}/sets"
        bad = [s for s in x["sets"] if s not in set_ids]
        if bad:
            out.append(Finding("LR-Y-venn-002", f"intersection names unknown set {bad[0]!r}", pointer=ptr))
            continue
        key = frozenset(x["sets"])
        if len(key) != len(x["sets"]):
            out.append(Finding("LR-Y-venn-002", "an intersection names the same set twice", pointer=ptr))
        elif key in seen:
            out.append(
                Finding(
                    "LR-Y-venn-003",
                    f"intersection {x['id']!r} labels the same region as intersection {seen[key]}",
                    pointer=ptr,
                    fix="one label per region",
                )
            )
        seen[key] = i
    for i, s in enumerate(b["sets"]):
        if "weight" in s and s["weight"] <= 0:
            out.append(
                Finding(
                    "LR-Y-venn-004", "weight must be greater than zero", pointer=f"/{BLOCK}/sets/{i}/weight"
                )
            )
    for top_key in ("nodes", "edges", "zones"):
        if spec.raw.get(top_key):
            out.append(
                Finding(
                    "LR-Y-venn-005",
                    f"venn draws from venn.sets and venn.intersections; {top_key} is not used",
                    pointer=f"/{top_key}",
                    fix=f"remove {top_key}",
                )
            )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {n.id: PNode(node=n, box=Box(0, 0, 120, 32), treatment="backend") for n in spec.nodes}


@dataclass
class _Circle:
    cx: float
    cy: float
    r: float

    def dist(self, x: float, y: float) -> float:
        return math.hypot(x - self.cx, y - self.cy)


def _label_size(n: Node, ramp: dict[str, Any]) -> tuple[float, float]:
    w = max(
        kit.width(n.label, int(ramp["node"]), "sans") * 1.06,
        kit.width(n.sublabel.upper(), 8, "mono", 0.14),
    )
    return float(kit.ceil4(w + 8)), float(kit.ceil4(NAME_H + (SUB_H if n.sublabel else 0)))


def _geometry(sets: list[dict[str, Any]], big: float) -> list[_Circle]:
    """Circle centres relative to the figure centre for a largest radius `big`."""
    top_w = max(float(s.get("weight", 1.0)) for s in sets)
    radii = [big * math.sqrt(float(s.get("weight", 1.0)) / top_w) for s in sets]
    if len(sets) == 2:
        return [_Circle(-SEP2 * radii[0], 0, radii[0]), _Circle(SEP2 * radii[1], 0, radii[1])]
    angles = (-90.0, 150.0, 30.0)  # top, bottom-left, bottom-right
    return [
        _Circle(SEP3 * r * math.cos(math.radians(a)), SEP3 * r * math.sin(math.radians(a)), r)
        for r, a in zip(radii, angles, strict=True)
    ]


def _set_label_boxes(circles: list[_Circle], sizes: list[tuple[float, float]]) -> list[Box]:
    """Set labels sit outside their circle: beside it (left / right) or above the top circle."""
    out = []
    sides = ("left", "right") if len(circles) == 2 else ("top", "left", "right")
    for c, (w, h), side in zip(circles, sizes, sides, strict=True):
        if side == "top":
            out.append(Box(c.cx - w / 2, c.cy - c.r - LABEL_GAP - h, w, h))
        elif side == "left":
            out.append(Box(c.cx - c.r - LABEL_GAP - w, c.cy - h / 2, w, h))
        else:
            out.append(Box(c.cx + c.r + LABEL_GAP, c.cy - h / 2, w, h))
    return out


def _extent(circles: list[_Circle], labels: list[Box]) -> Box:
    box = Box(circles[0].cx - circles[0].r, circles[0].cy - circles[0].r, 2 * circles[0].r, 2 * circles[0].r)
    for c in circles[1:]:
        box = box.union(Box(c.cx - c.r, c.cy - c.r, 2 * c.r, 2 * c.r))
    for lb in labels:
        box = box.union(lb)
    return box


def _in_region(x: float, y: float, circles: list[_Circle], members: set[int], clear: float) -> bool:
    for i, c in enumerate(circles):
        d = c.dist(x, y)
        if i in members:
            if d > c.r - clear:
                return False
        elif d < c.r + clear:
            return False
    return True


def _region_points(circles: list[_Circle], members: set[int]) -> list[tuple[float, float]]:
    lo_x = min(c.cx - c.r for c in circles)
    hi_x = max(c.cx + c.r for c in circles)
    lo_y = min(c.cy - c.r for c in circles)
    hi_y = max(c.cy + c.r for c in circles)
    return [
        (float(x), float(y))
        for x in range(int(lo_x) // 4 * 4, int(hi_x) + 4, 4)
        for y in range(int(lo_y) // 4 * 4, int(hi_y) + 4, 4)
        if _in_region(x, y, circles, members, 0)
    ]


def _place_in_region(
    circles: list[_Circle], members: set[int], pts: list[tuple[float, float]], w: float, h: float
) -> Box | None:
    """The 4px-grid box of w × h nearest the region's centroid that lies wholly inside the region."""
    gx = sum(p[0] for p in pts) / len(pts)
    gy = sum(p[1] for p in pts) / len(pts)

    def fits(b: Box) -> bool:
        probes = [(b.x + fx * b.w, b.y + fy * b.h) for fx in (0, 0.25, 0.5, 0.75, 1) for fy in (0, 0.5, 1)]
        return all(_in_region(px, py, circles, members, EDGE_CLEAR) for px, py in probes)

    for px, py in sorted(pts, key=lambda p: (math.hypot(p[0] - gx, p[1] - gy), p)):
        b = Box(kit.round4(px - w / 2), kit.round4(py - h / 2), w, h)
        if fits(b):
            return b
    return None


@dataclass
class _Plan:
    circles: list[_Circle]
    set_boxes: list[Box]
    boxes: dict[str, Box]  # intersection id → label box
    leaders: dict[str, tuple[float, float, str]]  # intersection id → (anchor x, anchor y, side)
    bbox: Box


def _plan(
    sets: list[dict[str, Any]],
    inters: list[dict[str, Any]],
    sizes: list[tuple[float, float]],
    isizes: dict[str, tuple[float, float]],
    big: float,
) -> _Plan | str:
    """Place everything around the origin for a largest radius `big`; an id string on failure."""
    circles = [_Circle(kit.round4(c.cx), kit.round4(c.cy), kit.round4(c.r)) for c in _geometry(sets, big)]
    set_boxes = [Box(kit.round4(b.x), kit.round4(b.y), b.w, b.h) for b in _set_label_boxes(circles, sizes)]
    index = {s["id"]: i for i, s in enumerate(sets)}
    taken = list(set_boxes)
    boxes: dict[str, Box] = {}
    leaders: dict[str, tuple[float, float, str]] = {}
    left = min(c.cx - c.r for c in circles)
    right = max(c.cx + c.r for c in circles)
    top = min(c.cy - c.r for c in circles)
    bottom = max(c.cy + c.r for c in circles)
    fcx = (left + right) / 2
    # Labels that fit inside their region first, so leader labels can avoid them.
    pending: list[tuple[dict[str, Any], list[tuple[float, float]]]] = []
    for x in inters:
        members = {index[s] for s in x["sets"]}
        pts = _region_points(circles, members)
        if not pts:
            return str(x["id"])
        w, h = isizes[x["id"]]
        spot = _place_in_region(circles, members, pts, w, h)
        if spot is None:
            pending.append((x, pts))
        else:
            boxes[x["id"]] = spot
            taken.append(spot)
    # A region too small for its label: a hairline leader out to clear space beside the figure.
    for x, pts in pending:
        w, h = isizes[x["id"]]
        gx = kit.round4(sum(p[0] for p in pts) / len(pts))
        gy = kit.round4(sum(p[1] for p in pts) / len(pts))
        if abs(gx - fcx) < 0.2 * big:
            side = "bottom" if gy >= (top + bottom) / 2 else "top"
            y = bottom + 24 if side == "bottom" else top - 24 - h
            spot = Box(kit.round4(gx - w / 2), kit.round4(y), w, h)
        else:
            side = "right" if gx > fcx else "left"
            x0 = right + 24 if side == "right" else left - 24 - w
            spot = Box(kit.round4(x0), kit.round4(gy - h / 2), w, h)
        if any(spot.inflate(8).intersects(t) for t in taken):
            return str(x["id"])
        boxes[x["id"]] = spot
        leaders[x["id"]] = (gx, gy, side)
        taken.append(spot)
    bbox = _extent(circles, taken)
    return _Plan(circles, set_boxes, boxes, leaders, bbox)


def _label_html(theme: Theme, n: Node, ramp: dict[str, Any], colour: str) -> str:
    name = (
        f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{ramp["node"]}px;'
        f'line-height:{NAME_H}px;color:{theme.c(colour)}">{kit.esc(n.label)}</div>'
    )
    if not n.sublabel:
        return name
    sub = (
        f'<div style="font-family:{theme.font("mono")};font-size:8px;line-height:{SUB_H}px;'
        f'letter-spacing:0.14em;color:{theme.c("muted")}">{kit.esc(n.sublabel.upper())}</div>'
    )
    return name + sub


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    b = _block(spec)
    sets: list[dict[str, Any]] = b["sets"]
    inters: list[dict[str, Any]] = b["intersections"]
    set_nodes = [page.nodes[s["id"]].node for s in sets]
    sizes = [_label_size(n, ramp) for n in set_nodes]
    isizes: dict[str, tuple[float, float]] = {}
    for x in inters:
        w, h = _label_size(page.nodes[x["id"]].node, ramp)
        isizes[x["id"]] = (w + 2 * PAD_X - 8, h + 2 * PAD_Y) if x.get("focal") else (w, h)
    caption = 44 if b.get("note") else 0

    # Circles and set labels scale linearly with the radius, the labels do not: solve for the
    # largest radius that fits, then step down until the intersection labels fit as well.
    def extent(big: float) -> Box:
        cs = _geometry(sets, big)
        return _extent(cs, _set_label_boxes(cs, sizes))

    if fit:
        start = float(R_FIT)
    else:
        e1, e2 = extent(100.0), extent(200.0)
        aw, bw = (e2.w - e1.w) / 100, e1.w - (e2.w - e1.w)
        ah, bh = (e2.h - e1.h) / 100, e1.h - (e2.h - e1.h)
        start = min(float(R_MAX), (area.w - bw) / aw, (area.h - caption - bh) / ah)
        start = float(int(start) // 4 * 4)
    plan: _Plan | str = "circles"
    big = start
    while big >= R_MIN:
        plan = _plan(sets, inters, sizes, isizes, big)
        if isinstance(plan, _Plan) and (fit or (plan.bbox.w <= area.w and plan.bbox.h + caption <= area.h)):
            break
        big -= 4
    if not isinstance(plan, _Plan) or big < R_MIN:
        what = (
            "the circles"
            if plan == "circles" or isinstance(plan, _Plan)
            else f"the label of intersection {plan!r}"
        )
        raise kit.over_capacity(
            f"{what} cannot be placed at a radius of at least {R_MIN}px in a "
            f"{area.w:.0f}×{area.h:.0f} content area",
            "use a larger preset or fit, shorten labels or drop sublabels",
            pointer=f"/{BLOCK}",
        )
    ext = plan.bbox
    if fit:
        ox, oy = area.x - ext.x, area.y - ext.y
    else:
        ox = area.x + (area.w - ext.w) / 2 - ext.x
        oy = area.y + (area.h - caption - ext.h) / 2 - ext.y
    ox, oy = float(kit.round4(ox)), float(kit.round4(oy))

    for i, c in enumerate(plan.circles):
        role = STROKES[i]
        page.extras.append(
            ExtraCell(
                f"circle-{i + 1}",
                "set-circle",
                Box(c.cx - c.r + ox, c.cy - c.r + oy, 2 * c.r, 2 * c.r),
                style=kit.ellipse_style(
                    theme,
                    fill=role,
                    stroke=role,
                    stroke_width=1.0,
                    extra=[("fillOpacity", styles.fmt(FILL_ALPHA[i] * 100))],
                ),
                z="back",
            )
        )
    for i, (n, lb) in enumerate(zip(set_nodes, plan.set_boxes, strict=True)):
        pn = page.nodes[n.id]
        pn.box = lb.moved(ox, oy)
        c = plan.circles[i]
        align = "center" if lb.x < c.cx < lb.right else ("right" if lb.cx < c.cx else "left")
        pn.style = kit.text_style(
            theme, family="sans", size=int(ramp["node"]), color="ink", align=align, wrap=True
        )
        pn.label = _label_html(theme, n, ramp, "ink")

    for x in inters:
        pn = page.nodes[x["id"]]
        n = pn.node
        pn.box = plan.boxes[x["id"]].moved(ox, oy)
        pn.label = _label_html(theme, n, ramp, "accent" if n.focal else "ink")
        if n.focal:
            pn.style = kit.box_style(
                theme,
                fill="paper",
                stroke="accent",
                stroke_width=1.2,
                radius=4,
                extra=[("align", "center"), ("verticalAlign", "middle"), ("spacing", "0")],
            )
        else:
            side = plan.leaders.get(x["id"], (0.0, 0.0, ""))[2]
            align = {"left": "right", "right": "left"}.get(side, "center")
            pn.style = kit.text_style(
                theme, family="sans", size=int(ramp["node"]), color="ink", align=align, wrap=True
            )
        if x["id"] in plan.leaders:
            _leader(page, theme, x["id"], plan.leaders[x["id"]], pn.box, ox, oy, n.focal)

    note = b.get("note", "")
    if note:
        cw = kit.ceil4(kit.width(note, 13, "serif") + 16)
        page.extras.append(
            ExtraCell(
                "caption",
                "note",
                Box(kit.round4(ext.cx + ox - cw / 2), kit.ceil4(ext.bottom + oy + 24), cw, 20),
                label=note,
                style=kit.text_style(theme, family="callout", size=13, color="muted", italic=True),
            )
        )


def _leader(
    page: Page,
    theme: Theme,
    xid: str,
    anchor: tuple[float, float, str],
    label: Box,
    ox: float,
    oy: float,
    focal: bool,
) -> None:
    ax, ay, side = anchor[0] + ox, anchor[1] + oy, anchor[2]
    stroke = "accent" if focal else "muted"
    if side in ("left", "right"):
        x0, x1 = (ax, label.x - 4) if side == "right" else (label.right + 4, ax)
        line = Box(x0, ay - 4, x1 - x0, 8)
        style = kit.line_style(theme, stroke, 0.8)
    else:
        y0, y1 = (ay, label.y - 4) if side == "bottom" else (label.bottom + 4, ay)
        line = Box(ax - 4, y0, 8, y1 - y0)
        style = styles.render(
            "line",
            [
                ("html", "1"),
                ("strokeColor", theme.c(stroke)),
                ("strokeWidth", "0.8"),
                ("direction", "south"),
            ],
        )
    page.extras.append(ExtraCell(f"{xid}-leader", "leader", line, style=style, z="back"))
    page.extras.append(
        ExtraCell(
            f"{xid}-anchor",
            "leader",
            Box(ax - 2, ay - 2, 4, 4),
            style=kit.ellipse_style(theme, fill=stroke, stroke="none"),
            mark=True,
        )
    )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    focal = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-role") == "intersection" and c.attrs.get("dd-focal") == "1"
    ]
    if len(focal) > 1:
        return [Finding("LR-Y-venn-001", f"{len(focal)} focal intersections; exactly one", cell=focal[1].id)]
    circles = [c for c in page.cells.values() if c.attrs.get("dd-role") == "set-circle"]
    if len(circles) > 3:
        return [Finding("LR-Y-venn-006", f"{len(circles)} circles; a venn has at most 3", cell=circles[3].id)]
    return []
