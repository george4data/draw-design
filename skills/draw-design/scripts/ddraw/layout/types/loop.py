"""Loop / flywheel: stations on a ring around one hub of shared state (PRD §12.4 #45, type-loop.md).

Spec block `loop.hub` + `loop.stations[]` (clockwise from twelve o'clock) → one node per station
and one hub node. Two edge families, both semantic connectors between real cells:

* ring flow, station k → k+1 (the last returns to the first): solid `muted`, drawn as a
  pre-routed spline through waypoints sampled on the station circle, so every segment reads as
  one piece of the same circle (draw.io has no native circular arc connector);
* write-back spokes, station → hub: dashed `soft` (edge kind `return`), straight true radii.

Both are documented exemptions from the orthogonal rule (PRD §12.6). The registry's
`orthogonalExempt` field is not wired into lint yet, so the edges carry `curved=1`, which LR-C001
already treats as exempt (a two-point curved edge is still a straight line).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PEdge, PNode, Point, Port
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec
from ddraw.theme.model import Theme

BLOCK = "loop"
R_NATURAL = 240  # station ring radius at natural size (reference geometry)
R_FLOOR = 120
STATION_MIN_W = 144
HUB_MIN_W = 176
HUB_H = 96
CLEAR = 16  # between neighbouring stations
HUB_CLEAR = 24  # station ↔ hub: room for a visible write-back spoke and its arrowhead
MIN_ARC = 32  # shortest visible ring segment between two stations
ARC_STEP = math.radians(6)  # waypoint spacing on the ring
CORNER = 10  # keep attach points this far from a box corner (LR-C004)
LABEL_GAP = 8  # spoke label ↔ spoke
NOTE_H = 20


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _stations(spec: Spec) -> list[dict[str, Any]]:
    stations: list[dict[str, Any]] = _block(spec)["stations"]
    return stations


def _writes_back(s: dict[str, Any]) -> bool:
    return bool(s.get("writeBack", True))


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    b = _block(spec)
    hub = b["hub"]
    stations = _stations(spec)
    spec.nodes = [
        Node(
            id=s["id"],
            label=s["label"],
            sublabel=s.get("sublabel", ""),
            role="station",
            focal=bool(s.get("focal", False)),
            index=i,
        )
        for i, s in enumerate(stations)
    ]
    spec.nodes.append(
        Node(
            id=hub["id"],
            label=hub["label"],
            sublabel=hub.get("sublabel", ""),
            role="hub",
            index=len(stations),
        )
    )
    n = len(stations)
    edges = [
        Edge(id=f"{s['id']}-next", src=s["id"], dst=stations[(k + 1) % n]["id"], index=k)
        for k, s in enumerate(stations)
    ]
    for k, s in enumerate(stations):
        if _writes_back(s):
            edges.append(
                Edge(
                    id=f"{s['id']}-writeback",
                    src=s["id"],
                    dst=hub["id"],
                    label=s.get("spokeLabel", ""),
                    kind="return",
                    index=n + k,
                )
            )
    spec.edges = edges


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    stations = _stations(spec)
    focal = [i for i, s in enumerate(stations) if s.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-loop-001",
                f"{len(focal)} focal stations; a loop accents at most one editorial gate",
                pointer=f"/{BLOCK}/stations/{focal[1]}/focal",
                fix="keep focal on the one station the reader must see first",
            )
        )
    if not any(_writes_back(s) for s in stations):
        out.append(
            Finding(
                "LR-Y-loop-002",
                "no station writes back to the hub; without spokes this is only a circular process",
                pointer=f"/{BLOCK}/stations",
                fix="let the stations that update the shared state write back, or use a cycle / flowchart",
            )
        )
    for i, s in enumerate(stations):
        if s.get("spokeLabel") and not _writes_back(s):
            out.append(
                Finding(
                    "LR-Y-loop-003",
                    f"station {s['id']!r} has a spokeLabel but writeBack is false",
                    pointer=f"/{BLOCK}/stations/{i}/spokeLabel",
                    fix="drop the label or the writeBack: false",
                )
            )
    labelled = [i for i, s in enumerate(stations) if s.get("spokeLabel")]
    if len(labelled) > len(stations) // 2:
        out.append(
            Finding(
                "LR-Y-loop-004",
                f"{len(labelled)} labelled spokes crowd the hub halo",
                pointer=f"/{BLOCK}/stations/{labelled[-1]}/spokeLabel",
                severity="warn",
                fix="label a curated subset; the station sublabel already names most write-backs",
            )
        )
    for top_key in ("nodes", "edges", "zones"):
        if spec.raw.get(top_key):
            out.append(
                Finding(
                    "LR-Y-loop-005",
                    f"loop draws from loop.hub and loop.stations; {top_key} is not used",
                    pointer=f"/{top_key}",
                    fix=f"remove {top_key}",
                )
            )
    return out


def _name_px(n: Node, ramp: dict[str, Any]) -> int:
    return int(ramp["node"]) + (4 if n.role == "hub" else 2)


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    sub_px = int(ramp["sublabel"])
    out: dict[str, PNode] = {}
    stations = [n for n in spec.nodes if n.role == "station"]

    def need(n: Node) -> float:
        name = kit.width(n.label, _name_px(n, ramp), "sans") * 1.06
        sub = kit.width(n.sublabel, sub_px, "mono") if n.sublabel else 0.0
        return max(name, sub)

    st_w = max(STATION_MIN_W, -(-int(max(need(n) for n in stations) + 32) // 8) * 8)
    st_h = -(-(_name_px(stations[0], ramp) + sub_px + 40) // 8) * 8
    for n in spec.nodes:
        if n.role == "hub":
            w = max(HUB_MIN_W, -(-int(need(n) + 48) // 8) * 8)
            out[n.id] = PNode(node=n, box=Box(0, 0, w, HUB_H), treatment="hub")
        else:
            out[n.id] = PNode(node=n, box=Box(0, 0, st_w, st_h), treatment="focal" if n.focal else "station")
    return out


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    kinds = {pe.edge.kind for pe in page.edges}
    edges = [(k, v) for k, v in (("default", "FLOW"), ("return", "WRITE-BACK")) if k in kinds]
    return [], edges if len(edges) > 1 else []


# ---------------------------------------------------------------- geometry


@dataclass
class _Plan:
    r: float
    stations: list[Box]
    hub: Box
    arcs: list[tuple[float, float]]  # (exit angle of k, entry angle of k+1)
    bbox: Box = field(default_factory=lambda: Box(0, 0, 0, 0))


def _inside(b: Box, x: float, y: float) -> bool:
    return b.x < x < b.right and b.y < y < b.bottom


def _boundary_angle(b: Box, r: float, start: float, step: float) -> float | None:
    """Angle where the circle of radius r (centre at the origin) leaves box b, walking from
    `start` (inside the box) in direction `step`."""
    a = start
    if not _inside(b, r * math.cos(a), r * math.sin(a)):
        return None
    for _ in range(int(math.pi / abs(step))):
        nxt = a + step
        if not _inside(b, r * math.cos(nxt), r * math.sin(nxt)):
            lo, hi = a, nxt
            for _ in range(40):
                mid = (lo + hi) / 2
                if _inside(b, r * math.cos(mid), r * math.sin(mid)):
                    lo = mid
                else:
                    hi = mid
            return hi
        a = nxt
    return None


def _plan(n: int, st_w: float, st_h: float, hub_w: float, r: float) -> _Plan | None:
    thetas = [-math.pi / 2 + 2 * math.pi * k / n for k in range(n)]
    boxes = [
        Box(
            float(kit.round4(r * math.cos(t) - st_w / 2)),
            float(kit.round4(r * math.sin(t) - st_h / 2)),
            st_w,
            st_h,
        )
        for t in thetas
    ]
    hub = Box(float(kit.round4(-hub_w / 2)), float(kit.round4(-HUB_H / 2)), hub_w, HUB_H)
    if math.hypot(hub_w / 2, HUB_H / 2) > r - 24:
        return None
    for k, a in enumerate(boxes):
        if a.inflate(HUB_CLEAR).intersects(hub):
            return None
        for bx in boxes[k + 1 :]:
            if a.inflate(CLEAR).intersects(bx):
                return None
    arcs: list[tuple[float, float]] = []
    step = math.radians(0.5)
    for k in range(n):
        j = (k + 1) % n
        t_j = thetas[j] + (2 * math.pi if j == 0 else 0)
        out_a = _boundary_angle(boxes[k], r, thetas[k], step)
        in_a = _boundary_angle(boxes[j], r, t_j, -step)
        if out_a is None or in_a is None or (in_a - out_a) * r < MIN_ARC:
            return None
        arcs.append((out_a, in_a))
    bbox = Box(-r, -r, 2 * r, 2 * r)
    for bx in boxes:
        bbox = bbox.union(bx)
    return _Plan(r, boxes, hub, arcs, bbox)


def _port(b: Box, x: float, y: float) -> Port:
    """Snap a point on (or within a hair of) box b's outline to an exact side port."""
    d = {"left": abs(x - b.x), "right": abs(x - b.right), "top": abs(y - b.y), "bottom": abs(y - b.bottom)}
    side = min(d, key=lambda s: d[s])
    if side in ("left", "right"):
        y = min(max(y, b.y + CORNER), b.bottom - CORNER)
        x = b.x if side == "left" else b.right
        return Port(side, x, y, 0.0 if side == "left" else 1.0, round((y - b.y) / b.h, 4))
    x = min(max(x, b.x + CORNER), b.right - CORNER)
    y = b.y if side == "top" else b.bottom
    return Port(side, x, y, round((x - b.x) / b.w, 4), 0.0 if side == "top" else 1.0)


def _ray_exit(b: Box, ux: float, uy: float) -> Point:
    """Where the ray from b's centre along (ux, uy) leaves b."""
    ts = []
    if abs(ux) > 1e-9:
        ts.append(b.w / 2 / abs(ux))
    if abs(uy) > 1e-9:
        ts.append(b.h / 2 / abs(uy))
    t = min(ts)
    return b.cx + t * ux, b.cy + t * uy


def _station_html(theme: Theme, n: Node, ramp: dict[str, Any], name: str, sub: str) -> str:
    out = (
        f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{_name_px(n, ramp)}px;'
        f'line-height:1.25;color:{theme.c(name)}">{kit.esc(n.label)}</div>'
    )
    if n.sublabel:
        out += (
            f'<div style="font-family:{theme.font("mono")};font-size:{ramp["sublabel"]}px;'
            f'line-height:1.3;margin-top:6px;color:{theme.c(sub)}">{kit.esc(n.sublabel)}</div>'
        )
    return out


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    b = _block(spec)
    stations = _stations(spec)
    hub_id = b["hub"]["id"]
    n = len(stations)
    st = page.nodes[stations[0]["id"]].box
    hub_w = page.nodes[hub_id].box.w
    note = str(b.get("note", ""))
    foot = 24 + NOTE_H if note else 0

    plan: _Plan | None = None
    if fit:
        r = float(R_NATURAL)
        while plan is None and r <= 2 * R_NATURAL:
            plan = _plan(n, st.w, st.h, hub_w, r)
            r += 4
    else:
        r = float(R_NATURAL)
        while r >= R_FLOOR:
            cand = _plan(n, st.w, st.h, hub_w, r)
            if cand is not None and cand.bbox.w <= area.w and cand.bbox.h + foot <= area.h:
                plan = cand
                break
            r -= 4
    if plan is None:
        raise kit.over_capacity(
            f"{n} stations of {st.w:.0f}×{st.h:.0f}px around a {hub_w:.0f}px hub do not fit a "
            f"{area.w:.0f}×{area.h:.0f} content area without overlapping",
            "use a taller preset (doc-wide, slide-16x9, social-square) or fit, fewer stations, "
            "or shorter station labels",
            pointer=f"/{BLOCK}/stations",
        )
    ext = plan.bbox
    if fit:
        ox, oy = area.x - ext.x, area.y - ext.y
    else:
        ox = area.x + (area.w - ext.w) / 2 - ext.x
        oy = area.y + (area.h - foot - ext.h) / 2 - ext.y
    ox, oy = float(kit.round4(ox)), float(kit.round4(oy))
    r = plan.r

    # Nodes.
    for s, box in zip(stations, plan.stations, strict=True):
        pn = page.nodes[s["id"]]
        pn.box = box.moved(ox, oy)
        focal = bool(s.get("focal"))
        pn.style = kit.box_style(
            theme,
            fill=("accent", 0.08) if focal else "paper",
            stroke="accent" if focal else "ink",
            stroke_width=1.2 if focal else 1.0,
            extra=[("align", "center"), ("verticalAlign", "middle")],
        )
        pn.label = _station_html(theme, pn.node, ramp, "accent" if focal else "ink", "muted")
    hub = page.nodes[hub_id]
    hub.box = plan.hub.moved(ox, oy)
    hub.style = kit.box_style(
        theme, fill="ink", stroke="ink", extra=[("align", "center"), ("verticalAlign", "middle")]
    )
    hub.label = _station_html(theme, hub.node, ramp, "paper", "paper")

    # Edges: ring arcs and spokes, drawn here (page.prerouted).
    page.prerouted = True
    cx, cy = ox, oy
    by_id = {pe.edge.id: pe for pe in page.edges}
    for k, s in enumerate(stations):
        j = (k + 1) % n
        pe = by_id[f"{s['id']}-next"]
        a0, a1 = plan.arcs[k]
        src_b = page.nodes[s["id"]].box
        dst_b = page.nodes[stations[j]["id"]].box
        sp = _port(src_b, cx + r * math.cos(a0), cy + r * math.sin(a0))
        dp = _port(dst_b, cx + r * math.cos(a1), cy + r * math.sin(a1))
        steps = max(2, math.ceil((a1 - a0) / ARC_STEP))
        mids = [
            (
                round(cx + r * math.cos(a0 + (a1 - a0) * i / steps), 2),
                round(cy + r * math.sin(a0 + (a1 - a0) * i / steps), 2),
            )
            for i in range(1, steps)
        ]
        pe.src_port, pe.dst_port = sp, dp
        pe.path = [(sp.x, sp.y), *mids, (dp.x, dp.y)]
        pe.style_overrides = [("edgeStyle", "none"), ("curved", "1"), ("jumpStyle", "none")]
    for k, s in enumerate(stations):
        if not _writes_back(s):
            continue
        pe = by_id[f"{s['id']}-writeback"]
        src_b = page.nodes[s["id"]].box
        dx, dy = hub.box.cx - src_b.cx, hub.box.cy - src_b.cy
        dist = math.hypot(dx, dy)
        ux, uy = dx / dist, dy / dist
        sx, sy = _ray_exit(src_b, ux, uy)
        hx, hy = _ray_exit(hub.box, -ux, -uy)
        sp, dp = _port(src_b, sx, sy), _port(hub.box, hx, hy)
        pe.src_port, pe.dst_port = sp, dp
        pe.path = [(sp.x, sp.y), (dp.x, dp.y)]
        pe.style_overrides = [("curved", "1"), ("jumpStyle", "none")]
        if pe.edge.label:
            _spoke_label(pe.edge.label, pe.path, -math.pi / 2 + 2 * math.pi * k / n, ramp, pe)

    if note:
        nw = kit.ceil4(kit.width(note, 13, "serif") + 16)
        page.extras.append(
            ExtraCell(
                "note",
                "note",
                Box(kit.round4(ext.cx + ox - nw / 2), kit.ceil4(ext.bottom + oy + 24), nw, NOTE_H),
                label=note,
                style=kit.text_style(theme, family="callout", size=13, color="muted", italic=True),
            )
        )


def _spoke_label(text: str, path: list[Point], theta: float, ramp: dict[str, Any], pe: PEdge) -> None:
    """Centre the label beside the spoke, on the side the ring flows toward, 8px off the stroke."""
    (x0, y0), (x1, y1) = path
    length = math.hypot(x1 - x0, y1 - y0)
    vx, vy = (x1 - x0) / length, (y1 - y0) / length
    nx, ny = -vy, vx
    tx, ty = -math.sin(theta), math.cos(theta)  # clockwise tangent at the station
    if nx * tx + ny * ty < 0:
        nx, ny = -nx, -ny
    w = kit.width(text, int(ramp["arrow"]), "mono", 0.06) + 8
    h = 12.0
    d = LABEL_GAP + abs(nx) * w / 2 + abs(ny) * h / 2
    pe.label_param = 0.0
    pe.label_offset = (float(round(nx * d)), float(round(ny * d)))


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    nodes = [c for c in page.cells.values() if c.attrs.get("dd-deco") != "1" and c.vertex]
    focal = [c for c in nodes if c.attrs.get("dd-role") == "station" and c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(Finding("LR-Y-loop-001", f"{len(focal)} focal stations; at most one", cell=focal[1].id))
    hubs = [c for c in nodes if c.attrs.get("dd-role") == "hub"]
    if len(hubs) > 1:
        out.append(
            Finding(
                "LR-Y-loop-006",
                f"{len(hubs)} hubs; a loop has exactly one (two hubs are two diagrams)",
                cell=hubs[1].id,
            )
        )
    return out
