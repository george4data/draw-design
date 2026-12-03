"""Shared helpers for the table-like types (er, uml-class, db-schema).

Not a diagram type (no slug starts with `_`). It holds what the three types draw the same way:

* the box: a native draw.io `swimlane` (rounded header band + body), rows as child text cells;
* placement: the layered engine, with edges optionally reversed for ranking only;
* routing inside `layout` (so end labels such as cardinality can be placed on the final path),
  with either the router's own ports or fixed ports (db-schema rows);
* end labels on the path, masked by the paper colour;
* a legend drawn as decoration cells, so relation glyphs (triangles, diamonds, chips) can be shown.
"""

from __future__ import annotations

import dataclasses
import itertools
from collections.abc import Callable
from dataclasses import dataclass

from ddraw import ir, registry
from ddraw.emit import styles
from ddraw.errors import DDError, Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendSwatch, Page, PEdge, PNode, Point, Port
from ddraw.layout import kit, layered
from ddraw.route import router
from ddraw.theme.model import Theme

Colour = kit.Colour


def ceil8(v: float) -> int:
    return int(-(-v // 8) * 8)


# ---------------------------------------------------------------- boxes and text


def table_style(
    theme: Theme,
    *,
    header: Colour,
    body: Colour,
    stroke: Colour,
    start: int,
    stroke_width: float = 1.0,
    dashed: str = "",
    align: str = "left",
) -> str:
    """A rounded swimlane: header band of height `start`, body below. No built-in divider line
    (the divider is drawn as a hairline cell so it matches the compartment rules)."""
    r = theme.raw["radius"]["md"]
    pairs: styles.Style = [
        ("rounded", "1"),
        ("arcSize", str(r)),
        ("absoluteArcSize", "1"),
        ("html", "1"),
        ("whiteSpace", "wrap"),
        ("startSize", str(start)),
        ("horizontal", "1"),
        ("container", "1"),
        ("collapsible", "0"),
        ("swimlaneLine", "0"),
        ("fillColor", kit.colour(theme, header)),
        ("swimlaneFillColor", kit.colour(theme, body)),
        ("strokeColor", kit.colour(theme, stroke)),
        ("strokeWidth", styles.fmt(float(stroke_width))),
        ("fontColor", theme.c("ink")),
        ("align", align),
        ("verticalAlign", "middle"),
        ("fontStyle", "0"),
        ("spacing", "0"),
        ("spacingLeft", "16" if align == "left" else "8"),
        ("spacingRight", "8"),
        ("shadow", "0"),
    ]
    if dashed:
        pairs += [("dashed", "1"), ("dashPattern", dashed)]
    return styles.render("swimlane", pairs)


def eyebrow_html(theme: Theme, text: str, colour: Colour, em: float = 0.14) -> str:
    return (
        f'<div style="font-family:{theme.font("mono")};font-size:8px;line-height:1.5;'
        f'color:{kit.colour(theme, colour)}">{kit.tracked(text, em)}</div>'
    )


def name_html(theme: Theme, text: str, size: int, colour: Colour = "ink", italic: bool = False) -> str:
    style = "font-style:italic;" if italic else ""
    return (
        f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{size}px;'
        f'line-height:1.25;{style}color:{kit.colour(theme, colour)}">{kit.esc(text)}</div>'
    )


def rule(theme: Theme, cid: str, parent: str, y: float, w: float, colour: Colour) -> ExtraCell:
    """A full-width hairline inside a box at relative y (a compartment divider)."""
    return ExtraCell(
        cid, "divider", Box(0, y - 4, w, 8), parent=parent, style=kit.line_style(theme, colour, 0.8)
    )


def text_cell(
    theme: Theme,
    cid: str,
    parent: str,
    box: Box,
    text: str,
    *,
    family: str = "mono",
    size: int = 9,
    colour: Colour = "ink",
    align: str = "left",
    bold: bool = False,
    html: str = "",
    role: str = "row",
) -> ExtraCell:
    return ExtraCell(
        cid,
        role,
        box,
        label=html or text,
        html=bool(html),
        parent=parent,
        style=kit.text_style(theme, family=family, size=size, color=colour, align=align, bold=bold),
    )


def chip(theme: Theme, cid: str, parent: str, box: Box, text: str, colour: Colour = "ink") -> ExtraCell:
    """A small rectangular tag (rx=2): TABLE, PK, FK, UQ, NN."""
    base = colour[0] if isinstance(colour, tuple) else colour
    return ExtraCell(
        cid,
        "chip",
        box,
        label=kit.tracked(text, 0.08),
        html=True,
        parent=parent,
        style=kit.box_style(
            theme,
            fill="none",
            stroke=(base, 0.40),
            stroke_width=0.8,
            radius=2,
            extra=[
                ("fontFamily", theme.font("mono")),
                ("fontSize", "7"),
                ("fontColor", theme.c(base, 0.80)),
                ("align", "center"),
                ("verticalAlign", "middle"),
                ("spacing", "0"),
            ],
        ),
    )


# ---------------------------------------------------------------- placement and routing


def place(page: Page, region: Box, fit: bool, reverse: set[str] | None = None) -> None:
    """Layered placement of the boxes in `region`. Edges whose id is in `reverse` are flipped for
    ranking only (so a parent class or a referenced table sits first); the drawn edge keeps its
    source and target. Tries the other allowed direction once when the preset is too small."""
    spec = page.spec
    saved = spec.edges
    flipped = [
        dataclasses.replace(e, src=e.dst, dst=e.src) if e.id in (reverse or set()) else e for e in saved
    ]
    info = registry.types()[spec.type]
    directions = [page.direction]
    if not spec.direction:
        directions += [d for d in info.directions if d != page.direction][:1]
    spec.edges = flipped
    try:
        for k, direction in enumerate(directions):
            try:
                page.zones = layered.layout(spec, page.nodes, region, direction, page.ramp, fit=fit)
                page.direction = direction
                return
            except DDError as exc:
                last = k == len(directions) - 1
                if last or not any(f.code == "LAYOUT-001" for f in exc.findings):
                    if len(directions) > 1 and last:
                        exc.findings[0].message += f" (also tried {directions[0]})"
                    raise
    finally:
        spec.edges = saved


def drawing_box(page: Page) -> Box:
    boxes = [pn.box for pn in page.nodes.values()] + [z.box for z in page.zones.values()]
    b = boxes[0]
    for o in boxes[1:]:
        b = b.union(o)
    return b


def route_bounds(page: Page, region: Box, fit: bool) -> Box:
    """Where connectors may run: the node region (plus a margin), never under the header."""
    if fit:
        b = drawing_box(page)
        return Box(b.x - 32, max(b.y - 16, region.y - 16), b.w + 64, b.h + 48)
    f = page.frame.inflate(-8)
    top = max(f.y, region.y - 16)
    return Box(f.x, top, f.w, region.bottom + 8 - top)


def route(page: Page, bounds: Box, ports: Callable[[list[PEdge]], None] | None = None) -> None:
    """Route every edge now (the pipeline will not route again: `page.prerouted = True`)."""
    if ports is None:
        router.route(page.edges, page.nodes, bounds, page.direction, page.ramp)
        if straighten(page):
            router.place_labels(page.edges, page.nodes, page.ramp)
    else:
        ports(page.edges)
        _route_fixed(page.edges, page.nodes, bounds, page.ramp)
    for pe in page.edges:  # fractions that match the (rounded) port coordinates exactly
        for port, nid in ((pe.src_port, pe.edge.src), (pe.dst_port, pe.edge.dst)):
            if port is not None:
                b = page.nodes[nid].box
                if port.side in ("top", "bottom"):
                    port.fx = round((port.x - b.x) / b.w, 4)
                else:
                    port.fy = round((port.y - b.y) / b.h, 4)
    page.prerouted = True


def straighten(page: Page) -> bool:
    """Remove small jogs: when two facing ports are offset (fanned ports, different box widths),
    slide one port along its side so the connector is one straight line, if the side has room
    (8px from corners, 12px from the other ports) and the line clears every other box and route."""
    changed = False
    boxes = {nid: pn.box for nid, pn in page.nodes.items()}
    for pe in page.edges:
        sp, dp = pe.src_port, pe.dst_port
        if sp is None or dp is None or len(pe.path) <= 2:
            continue
        sn, dn = router.NORMAL[sp.side], router.NORMAL[dp.side]
        if (sn[0] + dn[0], sn[1] + dn[1]) != (0, 0):
            continue  # not facing sides
        along_x = sp.side in ("top", "bottom")
        if (dp.y - sp.y if along_x else dp.x - sp.x) * (sn[1] if along_x else sn[0]) <= 0:
            continue  # the target is behind the source side
        others = [
            router.Seg(a[0], a[1], b[0], b[1], o.edge.id)
            for o in page.edges
            if o is not pe
            for a, b in itertools.pairwise(o.path)
        ]
        for move_dst in (True, False):
            nid = pe.edge.dst if move_dst else pe.edge.src
            moving, fixed = (dp, sp) if move_dst else (sp, dp)
            box = boxes[nid]
            c = fixed.x if along_x else fixed.y
            lo, hi = (box.x, box.right) if along_x else (box.y, box.bottom)
            if not lo + 8 <= c <= hi - 8:
                continue
            same_side = [
                (o.src_port if o.edge.src == nid else o.dst_port)
                for o in page.edges
                if o is not pe and nid in (o.edge.src, o.edge.dst)
            ]
            if any(
                p is not None and p.side == moving.side and abs((p.x if along_x else p.y) - c) < 12
                for p in same_side
            ):
                continue
            a, b = (fixed.x, fixed.y), (c, moving.y) if along_x else (moving.x, c)
            ends = (boxes[pe.edge.src], boxes[pe.edge.dst])
            if any(
                router.seg_hits_box(a[0], a[1], b[0], b[1], bx.inflate(router.CLEAR))
                for bx in boxes.values()
                if bx not in ends
            ):
                continue
            if any(router.overlaps(sg, a[0], a[1], b[0], b[1]) for sg in others):
                continue
            frac = (c - lo) / (hi - lo)
            new = Port(
                moving.side,
                b[0],
                b[1],
                frac if along_x else moving.fx,
                moving.fy if along_x else frac,
            )
            if move_dst:
                pe.dst_port = new
                pe.path = [(sp.x, sp.y), (new.x, new.y)]
            else:
                pe.src_port = new
                pe.path = [(new.x, new.y), (dp.x, dp.y)]
            changed = True
            break
    return changed


def _route_fixed(edges: list[PEdge], nodes: dict[str, PNode], frame: Box, ramp: dict[str, int]) -> None:
    """The router's A* with ports chosen by the type (src_port / dst_port already set)."""
    order = sorted(
        edges,
        key=lambda pe: (
            router.KIND_RANK.get(pe.edge.kind, 9),
            -(
                abs(nodes[pe.edge.src].box.cx - nodes[pe.edge.dst].box.cx)
                + abs(nodes[pe.edge.src].box.cy - nodes[pe.edge.dst].box.cy)
            ),
            pe.edge.index,
        ),
    )
    boxes = [pn.box for pn in nodes.values()]
    failed: PEdge | None = None
    for _attempt in range(len(order) + 1):
        routed: list[router.Seg] = []
        failed = None
        for pe in order:
            path = router.route_one(pe, nodes, boxes, frame, routed)
            if path is None:
                failed = pe
                break
            pe.path = path
            routed += [router.Seg(a[0], a[1], b[0], b[1], pe.edge.id) for a, b in itertools.pairwise(path)]
        if failed is None or order[0] is failed:
            break
        order.remove(failed)
        order.insert(0, failed)
    if failed is not None:
        done = {s.edge for s in routed}
        for pe in order:
            if pe.edge.id in done:
                continue
            path = router.route_one(pe, nodes, boxes, frame, routed) or router.route_one(
                pe, nodes, boxes, frame, []
            )
            if path is None:
                raise DDError(
                    [
                        Finding(
                            "ROUTE-001",
                            f"no orthogonal route for {pe.edge.id} ({pe.edge.src} → {pe.edge.dst})",
                            pointer="/size",
                            fix="use a larger size preset or fewer relationships",
                        )
                    ]
                )
            pe.path = path
            routed += [router.Seg(a[0], a[1], b[0], b[1], pe.edge.id) for a, b in itertools.pairwise(path)]
    place_labels(edges, nodes, ramp)


def place_labels(edges: list[PEdge], nodes: dict[str, PNode], ramp: dict[str, int]) -> None:
    """Edge labels, like the router's, but trying every position along every segment (from the
    middle outwards, 8px steps) on both sides, so long labels (ON DELETE RESTRICT) find room in
    a busy channel. Same geometry contract: label_param along the path + perpendicular offset."""
    segs_all = [
        router.Seg(a[0], a[1], b[0], b[1], pe.edge.id) for pe in edges for a, b in itertools.pairwise(pe.path)
    ]
    node_boxes = [pn.box.inflate(2) for pn in nodes.values()]
    placed: list[Box] = []
    findings: list[Finding] = []
    for pe in sorted(edges, key=lambda e: (router.KIND_RANK.get(e.edge.kind, 9), e.edge.index)):
        if not pe.edge.label:
            continue
        lw = round(kit.width(pe.edge.label, ramp["arrow"], "mono", 0.06) + 8)
        lh = max(router.LABEL_H, ramp["arrow"] + 4)
        gap = router.LABEL_GAP
        segs = list(itertools.pairwise(pe.path))
        total = router.path_length(pe.path)
        others = [sg for sg in segs_all if sg.edge != pe.edge.id]
        order = sorted(
            range(len(segs)),
            key=lambda i: (
                segs[i][0][1] != segs[i][1][1],
                -(abs(segs[i][1][0] - segs[i][0][0]) + abs(segs[i][1][1] - segs[i][0][1])),
            ),
        )
        done = False
        for i in order:
            a, b = segs[i]
            horizontal = a[1] == b[1]
            seg_len = abs(b[0] - a[0]) + abs(b[1] - a[1])
            half = (lw if horizontal else lh) / 2 + 4
            if seg_len < 2 * half:
                continue
            steps = [0.0]
            k = 8.0
            while k <= seg_len / 2 - half:
                steps += [k, -k]
                k += 8
            for t in steps:
                r = 0.5 + t / seg_len
                mx, my = a[0] + (b[0] - a[0]) * r, a[1] + (b[1] - a[1]) * r
                options = (
                    [(0.0, -(gap + lh / 2)), (0.0, gap + lh / 2)]
                    if horizontal
                    else [(gap + lw / 2, 0.0), (-(gap + lw / 2), 0.0)]
                )
                for ox, oy in options:
                    box = Box(mx + ox - lw / 2, my + oy - lh / 2, lw, lh)
                    if any(box.intersects(nb) for nb in node_boxes):
                        continue
                    if any(box.intersects(lb) for lb in placed):
                        continue
                    if any(router.seg_hits_box(sg.x1, sg.y1, sg.x2, sg.y2, box.inflate(2)) for sg in others):
                        continue
                    own = [sg for j, sg in enumerate(segs) if j != i]
                    if any(router.seg_hits_box(p[0], p[1], q[0], q[1], box.inflate(5)) for p, q in own):
                        continue
                    before = sum(abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in segs[:i])
                    d = before + abs(mx - a[0]) + abs(my - a[1])
                    pe.label_param = round(2 * d / total - 1, 4) if total else 0.0
                    pe.label_offset = (ox, oy)
                    pe.label_box = box
                    placed.append(box)
                    done = True
                    break
                if done:
                    break
            if done:
                break
        if not done:
            findings.append(
                Finding(
                    "ROUTE-002",
                    f"no room for label {pe.edge.label!r} on edge {pe.edge.id}",
                    pointer="/size",
                    fix="use a larger size preset (doc-wide, fit) or fewer foreign keys",
                )
            )
    if findings:
        raise DDError(findings)


def path_bottom(page: Page) -> float:
    return max((p[1] for pe in page.edges for p in pe.path), default=0.0)


def path_right(page: Page) -> float:
    return max((p[0] for pe in page.edges for p in pe.path), default=0.0)


# ---------------------------------------------------------------- end labels (cardinality)


def _point_at(path: list[Point], s: float) -> tuple[Point, bool]:
    """Point at arc length s along path, and whether that segment is horizontal."""
    acc = 0.0
    for a, b in itertools.pairwise(path):
        seg = abs(b[0] - a[0]) + abs(b[1] - a[1])
        if seg and acc + seg >= s:
            r = (s - acc) / seg
            return (a[0] + (b[0] - a[0]) * r, a[1] + (b[1] - a[1]) * r), a[1] == b[1]
        acc += seg
    a, b = path[-2], path[-1]
    return b, a[1] == b[1]


def end_label(
    page: Page,
    pe: PEdge,
    at_src: bool,
    text: str,
    gap: float,
    taken: list[Box],
    colour: Colour = "ink",
) -> ExtraCell:
    """Cardinality / multiplicity text beside the line near one end (above a horizontal run,
    right of a vertical one; the other side when that is taken).

    `gap` is the distance from the box edge to the start of the text (room for the arrowhead).
    Moves further along the line when both sides collide with a label, a box or another line."""
    theme = kit.theme_of(page)
    size = int(page.ramp["arrow"])
    tw = kit.width(text, size, "mono", 0.06)
    w, h = tw + 4, float(size + 4)
    path = pe.path if at_src else list(reversed(pe.path))
    total = router.path_length(path)
    nodes = [pn.box.inflate(2) for pn in page.nodes.values()]
    lines = [(a, b) for other in page.edges for a, b in itertools.pairwise(other.path)]
    s = gap + w / 2
    choice: Box | None = None
    first: Box | None = None
    while choice is None and s <= max(total / 2, gap + w / 2):
        (px, py), horizontal = _point_at(path, s)
        if horizontal:
            cands = [Box(px - w / 2, py - 3 - h, w, h), Box(px - w / 2, py + 3, w, h)]
        else:
            cands = [Box(px + 4, py - h / 2, w, h), Box(px - 4 - w, py - h / 2, w, h)]
        for c in cands:
            first = first or c
            if any(c.intersects(t.inflate(2)) for t in taken) or any(c.intersects(nb) for nb in nodes):
                continue
            if any(router.seg_hits_box(a[0], a[1], b[0], b[1], c.inflate(1)) for a, b in lines):
                continue
            choice = c
            break
        s += 8
    box = choice or first or Box(0, 0, w, h)
    box = Box(round(box.x, 1), round(box.y, 1), w, h)
    taken.append(box)
    end = "src" if at_src else "dst"
    return ExtraCell(
        f"{pe.edge.id}-{end}-card",
        "cardinality",
        box,
        label=kit.tracked(text, 0.06),
        html=True,
        mark=True,
        style=kit.text_style(theme, family="mono", size=size, color=colour),
    )


# ---------------------------------------------------------------- legend


@dataclass
class LegendEntry:
    label: str
    glyph: str  # box:<kind> | line:<kind> | text:<chars> | chip:<text> | zone | <type glyph>
    key: str = ""  # dd-legend-key: a treatment or edge kind it covers (LR-L001); default: from label


GLYPH_W = {"box": 20, "head": 20, "line": 20, "rel": 32, "chip": 24, "zone": 20}

SwatchFn = Callable[[Theme, LegendEntry], list[LegendSwatch]]


def _glyph_w(e: LegendEntry) -> int:
    kind, _, arg = e.glyph.partition(":")
    if kind == "text":
        return kit.ceil4(kit.width(arg, 12, "mono"))
    return GLYPH_W[kind]


def legend_key(e: LegendEntry) -> str:
    """The entry's `dd-legend-key`: its treatment / edge kind, else a slug of its label."""
    return e.key or "-".join("".join(c if c.isalnum() else " " for c in e.label.lower()).split())


def page_legend(page: Page, entries: list[LegendEntry], glyphs: SwatchFn | None = None) -> Legend:
    """The entries as page legend keys (ADR 0015): `glyphs` draws the type's own glyphs; the
    shared ones (box, zone, line, text, chip) are drawn here."""
    theme = kit.theme_of(page)
    out: list[ir.LegendEntry] = []
    for e in entries:
        swatches = _swatches(theme, e) or (glyphs(theme, e) if glyphs is not None else [])
        out.append(ir.LegendEntry(legend_key(e), e.label, swatches))
    return Legend(out)


def _swatches(theme: Theme, e: LegendEntry) -> list[LegendSwatch]:
    kind, _, arg = e.glyph.partition(":")
    if kind == "box":
        boxes: dict[str, tuple[Colour, Colour, float, str]] = {
            "focal": (("accent", 0.08), "accent", 1.2, ""),
            "backend": ("nodeFill", "ink", 1.0, ""),
            "join": (("ink", 0.03), "ink", 1.0, "3 2"),
        }
        fill, stroke, sw, dash = boxes[arg]
        return [
            LegendSwatch(
                kit.box_style(theme, fill=fill, stroke=stroke, stroke_width=sw, radius=2, dashed=dash)
            )
        ]
    if kind == "zone":
        style = kit.box_style(
            theme, fill=("ink", 0.02), stroke=("ink", 0.20), stroke_width=0.8, radius=2, dashed="3 2"
        )
        return [LegendSwatch(style)]
    if kind == "line":
        colour: Colour = "accent" if arg == "accent" else "muted"
        return [LegendSwatch(kit.line_style(theme, colour, 1.2 if arg == "accent" else 1.0))]
    if kind == "text":
        style = kit.text_style(theme, family="mono", size=12, color="ink", align="left")
        return [LegendSwatch(style, _glyph_w(e), 16, label=kit.esc(arg))]
    if kind == "chip":
        c = chip(theme, "", "", Box(0, 0, 24, 16), arg)
        return [LegendSwatch(c.style, 24, 16, label=c.label)]
    return []
