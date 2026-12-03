"""Dependency graph: fan-in and one cycle a tree cannot show (PRD §12.4 #12, type-dependency.md).

Generic `nodes` / `edges`; there is no type block. Nodes sit in ranked rows 120px apart (rank 0 =
entry points nothing depends on). Every node carries a fan-in badge (`4 IN`), a child cell of the
node. At most one edge is `kind: "accent"`: the cycle's back-edge. Forward edges go through the
orthogonal router; the back-edge is drawn here, dashed, around the outside of the node stack and
labelled CYCLE.
"""

from __future__ import annotations

import itertools
import re
from typing import Any

from ddraw import registry
from ddraw.errors import DDError, Finding
from ddraw.ir import Box, ExtraCell, Page, PEdge, PNode, Point, Port
from ddraw.layout import kit, sizing
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.route import router
from ddraw.spec.model import Edge, Spec

BLOCK = "dependency"  # no block: the type uses the generic nodes / edges
PITCH = 120  # rank row pitch
MIN_W = 160
GAP_X = 48  # between nodes in a row
LABEL_W = 64  # rank label column
GUTTER = 144  # rank labels + room for connectors routed around the left of the stack
ROOM = 48  # extra space above / below the stack when the cycle runs past the first / last row
PARALLEL = 12
BADGE_H = 12


# ---------------------------------------------------------------- graph helpers


def _split(edges: list[Edge]) -> tuple[list[Edge], list[Edge]]:
    """(forward edges, accent back-edges)."""
    return [e for e in edges if e.kind != "accent"], [e for e in edges if e.kind == "accent"]


def _reaches(edges: list[Edge], a: str, b: str) -> bool:
    succ: dict[str, list[str]] = {}
    for e in edges:
        succ.setdefault(e.src, []).append(e.dst)
    seen, stack = {a}, [a]
    while stack:
        cur = stack.pop()
        if cur == b:
            return True
        for nxt in succ.get(cur, []):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return False


def ranks(spec: Spec) -> dict[str, int] | None:
    """Longest-path ranks over the forward edges (`place.rank` wins); None if they contain a cycle."""
    forward, _ = _split(spec.edges)
    ids = [n.id for n in spec.nodes]
    given = {n.id: int(n.place["rank"]) for n in spec.nodes if "rank" in n.place}
    preds: dict[str, list[str]] = {i: [] for i in ids}
    indeg = dict.fromkeys(ids, 0)
    succ: dict[str, list[str]] = {i: [] for i in ids}
    for e in forward:
        if e.src == e.dst or e.src not in indeg or e.dst not in indeg:
            continue
        preds[e.dst].append(e.src)
        succ[e.src].append(e.dst)
        indeg[e.dst] += 1
    queue = [i for i in ids if indeg[i] == 0]
    order: list[str] = []
    while queue:
        cur = queue.pop(0)
        order.append(cur)
        for nxt in succ[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if len(order) != len(ids):
        return None
    rank: dict[str, int] = {}
    for i in order:
        rank[i] = given[i] if i in given else max((rank[p] + 1 for p in preds[i]), default=0)
    used = sorted(set(rank.values()))
    remap = {old: new for new, old in enumerate(used)}
    return {k: remap[v] for k, v in rank.items()}


def fan_in(spec: Spec) -> dict[str, int]:
    out = {n.id: 0 for n in spec.nodes}
    for e in spec.edges:
        if e.dst in out:
            out[e.dst] += 1
    return out


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    for e in spec.edges:
        if e.kind == "accent" and not e.label:
            e.label = "CYCLE"


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    forward, accent = _split(spec.edges)
    budget = registry.type_budget(spec.type, spec.detail)
    if len(accent) > 1:
        out.append(
            Finding(
                "LR-Y-dependency-001",
                f"{len(accent)} accent edges; a dependency graph highlights one cycle",
                pointer=f"/edges/{accent[1].index}/kind",
                fix="keep kind accent on the one back-edge that matters editorially",
            )
        )
    rank = ranks(spec)
    if rank is None:
        out.append(
            Finding(
                "LR-Y-dependency-002",
                "the edges contain a cycle that is not marked",
                pointer="/edges",
                fix='mark the back-edge that closes the cycle with "kind": "accent" (one cycle per diagram)',
            )
        )
    node_ids = {n.id for n in spec.nodes}
    for e in accent:
        if e.src in node_ids and e.dst in node_ids and not _reaches(forward, e.dst, e.src):
            out.append(
                Finding(
                    "LR-Y-dependency-003",
                    f"accent edge {e.src} → {e.dst} closes no cycle; accent is reserved for the back-edge",
                    pointer=f"/edges/{e.index}/kind",
                    fix="drop kind accent, or reverse the edge if it is the dependency that points back",
                )
            )
    for n in spec.nodes:
        if n.focal:
            out.append(
                Finding(
                    "LR-Y-dependency-004",
                    f"node {n.id!r} is focal; in a dependency graph the accent is the cycle",
                    pointer=f"/nodes/{n.index}/focal",
                    fix="remove focal; the highest fan-in badge already marks the structural story",
                )
            )
    parents: dict[str, int] = {}
    for e in forward:
        parents[e.dst] = parents.get(e.dst, 0) + 1
    if spec.nodes and not accent and rank is not None and all(v <= 1 for v in parents.values()):
        out.append(
            Finding(
                "LR-Y-dependency-005",
                "every node has at most one parent and nothing points back: this is a tree",
                pointer="/edges",
                severity="warn",
                fix='use "type": "tree"; a dependency graph exists to show fan-in or a cycle',
            )
        )
    if rank is not None:
        n_ranks = max(rank.values(), default=-1) + 1
        if n_ranks > budget.get("ranks", 4):
            out.append(
                Finding(
                    "LR-Y-dependency-006",
                    f"{n_ranks} rank rows; at most {budget.get('ranks', 4)}",
                    pointer="/nodes",
                    fix="collapse a leaf cluster into one aggregate node (e.g. '+6 leaves'), "
                    "or set place.rank so a shallow dependency shares its dependent's row",
                )
            )
        for e in forward:
            if e.src in rank and e.dst in rank and rank[e.src] > rank[e.dst]:
                out.append(
                    Finding(
                        "LR-Y-dependency-007",
                        f"edge {e.src} → {e.dst} points upward but is not the marked cycle",
                        pointer=f"/edges/{e.index}",
                        fix="fix place.rank so dependencies sit below their dependents",
                    )
                )
    for n in spec.nodes:
        if n.role == "external" and not n.sublabel:
            out.append(
                Finding(
                    "LR-Y-dependency-008",
                    f"external dependency {n.id!r} has no version or registry",
                    pointer=f"/nodes/{n.index}/sublabel",
                    severity="warn",
                    fix='put version and registry in the sublabel, e.g. "v3.23 · npm"',
                )
            )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    out = sizing.size_nodes(spec.nodes, ramp)
    w = max(max((pn.box.w for pn in out.values()), default=MIN_W), MIN_W)
    has_out = {e.src for e in spec.edges}
    for pn in out.values():
        pn.box = Box(0, 0, w, pn.box.h)
        if pn.node.role == "external":
            pn.treatment = "external"
        elif pn.id not in has_out:
            pn.treatment = "store"  # leaf: ink 0.05 fill, muted stroke
        else:
            pn.treatment = "backend"
    return out


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    labels = {"backend": "INTERNAL", "store": "LEAF (NO OUTGOING)", "external": "EXTERNAL"}
    used = {pn.treatment for pn in page.nodes.values()}
    nodes = [(k, v) for k, v in labels.items() if k in used]
    kinds = {pe.edge.kind for pe in page.edges}
    edge_labels = {
        "default": "DEPENDS ON",
        "accent": "CYCLE (BACK-EDGE)",
        "link": "HTTP / API",
        "async": "ASYNC",
        "return": "RETURN",
    }
    edges = [(k, v) for k, v in edge_labels.items() if k in kinds]
    if len(nodes) <= 1 and len(edges) <= 1:
        return [], []
    if len(nodes) <= 1:
        nodes = []
    if len(edges) <= 1:
        edges = []
    return nodes, edges


# ---------------------------------------------------------------- placement


def _layers(spec: Spec, rank: dict[str, int], forward: list[Edge]) -> list[list[str]]:
    n_ranks = max(rank.values(), default=-1) + 1
    layers: list[list[str]] = [[] for _ in range(n_ranks)]
    index = {n.id: n.index for n in spec.nodes}
    given = {n.id: int(n.place["order"]) for n in spec.nodes if "order" in n.place}
    for n in spec.nodes:
        layers[rank[n.id]].append(n.id)
    up: dict[str, list[str]] = {n.id: [] for n in spec.nodes}
    down: dict[str, list[str]] = {n.id: [] for n in spec.nodes}
    for e in forward:
        if rank[e.src] < rank[e.dst]:
            down[e.src].append(e.dst)
            up[e.dst].append(e.src)
    for layer in layers:
        layer.sort(key=lambda i: (given.get(i, 999), index[i]))

    def sweep(r: int, nbr: dict[str, list[str]]) -> None:
        pos = {i: k for layer in layers for k, i in enumerate(layer)}

        def bary(i: str) -> float:
            ps = [pos[j] for j in nbr[i]]
            return sum(ps) / len(ps) if ps else float(pos[i])

        layers[r].sort(key=lambda i: (given.get(i, 999), bary(i), index[i]))

    for _ in range(4):
        for r in range(1, n_ranks):
            sweep(r, up)
        for r in range(n_ranks - 2, -1, -1):
            sweep(r, down)
    return layers


def _pack(desired: list[float], sep: float) -> list[float]:
    n = len(desired)
    fwd = list(desired)
    for i in range(1, n):
        fwd[i] = max(desired[i], fwd[i - 1] + sep)
    bwd = list(desired)
    for i in range(n - 2, -1, -1):
        bwd[i] = min(desired[i], bwd[i + 1] - sep)
    return [(a + b) / 2 for a, b in zip(fwd, bwd, strict=True)]


def _centres(
    layers: list[list[str]], forward: list[Edge], rank: dict[str, int], sep: int
) -> dict[str, float]:
    """x centres: each row packed at `sep`, nodes pulled under / over their neighbours."""
    up: dict[str, list[str]] = {i: [] for layer in layers for i in layer}
    down: dict[str, list[str]] = {i: [] for layer in layers for i in layer}
    for e in forward:
        if rank[e.src] < rank[e.dst]:
            down[e.src].append(e.dst)
            up[e.dst].append(e.src)
    x: dict[str, float] = {}
    for layer in layers:
        for k, i in enumerate(layer):
            x[i] = (k - (len(layer) - 1) / 2) * sep

    def settle(layer: list[str], nbr: dict[str, list[str]]) -> None:
        desired = [sum(x[j] for j in nbr[i]) / len(nbr[i]) if nbr[i] else x[i] for i in layer]
        for i, c in zip(layer, _pack(desired, sep), strict=True):
            x[i] = c

    for _ in range(3):
        for layer in layers[1:]:
            settle(layer, up)
        for layer in reversed(layers[:-1]):
            settle(layer, down)
    for layer in layers[1:]:
        settle(layer, up)
    for layer in layers:
        prev: float | None = None
        for i in layer:
            c = float(kit.round4(x[i]))
            if prev is not None:
                c = max(c, prev + sep)
            x[i] = c
            prev = c
    return x


def layout(page: Page, area: Box, fit: bool) -> None:
    spec = page.spec
    theme = kit.theme_of(page)
    rank = ranks(spec)
    assert rank is not None, "check() refuses unmarked cycles"
    forward, accent = _split(spec.edges)
    layers = _layers(spec, rank, forward)
    n_ranks = len(layers)
    w = max(pn.box.w for pn in page.nodes.values())
    h = max(pn.box.h for pn in page.nodes.values())
    sep = int(w) + GAP_X
    cx = _centres(layers, forward, rank, sep)

    cyc = accent[0] if accent else None
    side, s_out, d_out = _cycle_side(cyc, rank, layers)
    reserve_top = reserve_bottom = right_room = 0
    if cyc is not None:
        same = rank[cyc.src] == rank[cyc.dst]
        if (same or not s_out) and rank[cyc.src] == n_ranks - 1:
            reserve_bottom = ROOM
        if not same and not d_out and rank[cyc.dst] == 0:
            reserve_top = ROOM
        if side == "right":
            right_room = ROOM + 24
    lo = min(cx.values()) - w / 2
    hi = max(cx.values()) + w / 2
    stack_w = hi - lo
    stack_h = (n_ranks - 1) * PITCH + h
    total_w = GUTTER + stack_w + right_room
    total_h = reserve_top + stack_h + reserve_bottom
    if not fit and (total_w > area.w + 0.5 or total_h > area.h + 0.5):
        raise kit.over_capacity(
            f"the dependency graph needs {total_w:.0f}×{total_h:.0f}px; the content area is "
            f"{area.w:.0f}×{area.h:.0f}",
            "use doc-wide or fit, collapse leaves into an aggregate node, or share a row via place.rank",
        )
    x0 = kit.round4(area.x + GUTTER + (0 if fit else (area.w - total_w) / 2))
    y0 = kit.round4(area.y + reserve_top + (0 if fit else (area.h - total_h) / 2))
    for r, layer in enumerate(layers):
        for i in layer:
            page.nodes[i].box = Box(x0 + cx[i] - lo - w / 2, y0 + r * PITCH, w, page.nodes[i].box.h)
        if layer:
            row = page.nodes[layer[0]].box
            page.extras.append(
                ExtraCell(
                    f"rank-{r}",
                    "rank-label",
                    Box(x0 - GUTTER, row.y + (h - 16) // 2 // 4 * 4, LABEL_W, 16),
                    label=kit.tracked(f"RANK {r}", 0.18),
                    html=True,
                    style=kit.text_style(theme, family="mono", size=8, color="soft", align="left"),
                )
            )
    _badges(page)
    lowest = y0 + stack_h + reserve_bottom
    safe = int(page.preset["safe"])
    frame = (
        page.frame.inflate(-8)
        if not fit
        else Box(8, 8, kit.ceil4(x0 + stack_w + safe) - 16, kit.ceil4(lowest + 24) - 8)
    )
    others = [pe for pe in page.edges if cyc is None or pe.edge is not cyc]
    router.route(others, page.nodes, frame, "TB", page.ramp)
    if cyc is not None:
        pe = next(p for p in page.edges if p.edge is cyc)
        limit = x0 - GUTTER + LABEL_W + 8 if side == "left" else (area.right if not fit else 1e9)
        _route_cycle(pe, page, rank, layers, others, side, (s_out, d_out), limit)
        pe.style_overrides = [
            ("dashed", "1"),
            ("dashPattern", "5 4"),
            ("fontColor", theme.c("accent")),
        ]
        if fit:
            # The cycle runs outside the node stack: keep it (and its label) inside the fitted frame.
            pts = pe.path + ([(pe.label_box.right, pe.label_box.bottom)] if pe.label_box else [])
            far_x, far_y = max(p[0] for p in pts) + 8, max(p[1] for p in pts) + 8
            page.extras.append(
                ExtraCell(
                    "cycle-room",
                    "spacer",
                    Box(kit.ceil4(far_x) - 4, kit.ceil4(far_y) - 4, 4, 4),
                    style=kit.text_style(theme, extra=[("locked", "1")]),
                    z="back",
                )
            )
    page.prerouted = True


def _cycle_side(cyc: Edge | None, rank: dict[str, int], layers: list[list[str]]) -> tuple[str, bool, bool]:
    """The side the cycle runs on, and whether its source / target is the outermost node of its row
    on that side (then it leaves / enters sideways instead of through the bottom / top)."""
    if cyc is None or rank[cyc.src] == rank[cyc.dst]:
        return "left", False, False

    def outer(nid: str, side: str) -> bool:
        row = layers[rank[nid]]
        return (row[0] if side == "left" else row[-1]) == nid

    score = {s: outer(cyc.src, s) + outer(cyc.dst, s) for s in ("left", "right")}
    side = "right" if score["right"] > score["left"] else "left"
    return side, outer(cyc.src, side), outer(cyc.dst, side)


def _badges(page: Page) -> None:
    theme = kit.theme_of(page)
    counts = fan_in(page.spec)
    top = max(counts.values(), default=0)
    for nid, pn in page.nodes.items():
        n = counts[nid]
        text = f"{n} IN"
        bw = max(28, kit.ceil4(kit.width(text, 7, "mono", 0.08) + 10))
        strong = n == top and n > 1
        page.extras.append(
            ExtraCell(
                f"{nid}-fan-in",
                "fan-in",
                Box(pn.box.w - 8 - bw, 8, bw, BADGE_H),
                label=kit.tracked(text, 0.08),
                html=True,
                parent=nid,
                style=kit.box_style(
                    theme,
                    fill="none",
                    stroke="ink" if strong else ("ink", 0.40),
                    stroke_width=0.8,
                    radius=2,
                    extra=[
                        ("fontFamily", theme.font("mono")),
                        ("fontSize", "7"),
                        ("fontColor", theme.c("ink") if strong else theme.c("ink", 0.80)),
                        ("fontStyle", "1" if strong else "0"),
                        ("align", "center"),
                        ("verticalAlign", "middle"),
                        ("spacing", "0"),
                        ("movable", "0"),
                        ("resizable", "0"),
                    ],
                ),
                user={"dd-fan-in": str(n)},
            )
        )


# ---------------------------------------------------------------- the cycle


def _segs(path: list[Point]) -> list[tuple[Point, Point]]:
    return [(a, b) for a, b in itertools.pairwise(path) if a != b]


def _parallel_clash(a: Point, b: Point, c: Point, d: Point) -> bool:
    if a[1] == b[1] and c[1] == d[1] and abs(a[1] - c[1]) < PARALLEL:
        return min(max(a[0], b[0]), max(c[0], d[0])) - max(min(a[0], b[0]), min(c[0], d[0])) > 1
    if a[0] == b[0] and c[0] == d[0] and abs(a[0] - c[0]) < PARALLEL:
        return min(max(a[1], b[1]), max(c[1], d[1])) - max(min(a[1], b[1]), min(c[1], d[1])) > 1
    return False


def _hits(a: Point, b: Point, box: Box) -> bool:
    return (
        min(a[0], b[0]) < box.right
        and max(a[0], b[0]) > box.x
        and min(a[1], b[1]) < box.bottom
        and max(a[1], b[1]) > box.y
    )


def _clear(
    pts: list[Point], boxes: list[Box], routed: list[tuple[Point, Point]], ends: tuple[Box, Box]
) -> bool:
    for a, b in _segs(pts):
        for box in boxes:
            # Endpoint boxes are only touched at their ports; everything else is kept 10px away.
            pad = -1 if box in ends else 10
            if _hits(a, b, box.inflate(pad)):
                return False
        if any(_parallel_clash(a, b, c, d) for c, d in routed):
            return False
    return True


def _side_ports(others: list[PEdge], nid: str, side: str) -> list[float]:
    out: list[float] = []
    for pe in others:
        for port, end in ((pe.src_port, pe.edge.src), (pe.dst_port, pe.edge.dst)):
            if port is not None and end == nid and port.side == side:
                out.append(port.x if side in ("top", "bottom") else port.y)
    return out


def _port_xs(box: Box, taken: list[float], side: str) -> list[float]:
    """Free attach points on a top / bottom side, outermost first (toward `side`)."""
    xs = [float(x) for x in range(int(box.x) + 16, int(box.right) - 15, 4)]
    if side == "right":
        xs.reverse()
    return [x for x in xs if all(abs(x - t) >= PARALLEL for t in taken)]


def _route_cycle(
    pe: PEdge,
    page: Page,
    rank: dict[str, int],
    layers: list[list[str]],
    others: list[PEdge],
    side: str,
    outer: tuple[bool, bool],
    limit: float,
) -> None:
    e = pe.edge
    s_box, d_box = page.nodes[e.src].box, page.nodes[e.dst].box
    boxes = [pn.box for pn in page.nodes.values()]
    routed = [s for o in others for s in _segs(o.path)]
    ends = (s_box, d_box)
    same = rank[e.src] == rank[e.dst]
    s_out, d_out = outer
    xs = [b.x for b in boxes] + [b.right for b in boxes] + [p[0] for o in others for p in o.path]
    step = -PARALLEL if side == "left" else PARALLEL
    s_bottom = _port_xs(s_box, _side_ports(others, e.src, "bottom"), side)
    d_top = _port_xs(d_box, _side_ports(others, e.dst, "top"), side)
    d_bottom = _port_xs(d_box, _side_ports(others, e.dst, "bottom"), side)
    drops = [24, 28, 20, 32, 36, 40, 44]

    def side_port(box: Box) -> Port:
        if side == "left":
            return Port("left", box.x, box.cy, 0.0, 0.5)
        return Port("right", box.right, box.cy, 1.0, 0.5)

    def start(x_out: float) -> tuple[Port, list[Point]] | None:
        if s_out:
            port = side_port(s_box)
            pts: list[Point] = [(port.x, port.y), (x_out, port.y)]
            return (port, pts) if _clear(pts, boxes, routed, ends) else None
        for d in drops:
            yb = s_box.bottom + d
            for px in s_bottom:
                pts = [(px, s_box.bottom), (px, yb), (x_out, yb)]
                if _clear(pts, boxes, routed, ends):
                    return Port("bottom", px, s_box.bottom, (px - s_box.x) / s_box.w, 1.0), pts
        return None

    def finish(x_out: float) -> tuple[Port, list[Point]] | None:
        if d_out:
            port = side_port(d_box)
            pts: list[Point] = [(x_out, port.y), (port.x, port.y)]
            return (port, pts) if _clear(pts, boxes, routed, ends) else None
        for d in drops:
            yt = d_box.y - d
            for px in d_top:
                pts = [(x_out, yt), (px, yt), (px, d_box.y)]
                if _clear(pts, boxes, routed, ends):
                    return Port("top", px, d_box.y, (px - d_box.x) / d_box.w, 0.0), pts
        return None

    path: list[Point] | None = None
    if same:
        # Both ends in one row: a run under the row, from the source's bottom to the target's.
        for d in drops:
            yb = s_box.bottom + d
            for px, qx in itertools.product(s_bottom, d_bottom):
                pts = [(px, s_box.bottom), (px, yb), (qx, yb), (qx, d_box.bottom)]
                if abs(px - qx) >= PARALLEL and _clear(pts, boxes, routed, ends):
                    pe.src_port = Port("bottom", px, s_box.bottom, (px - s_box.x) / s_box.w, 1.0)
                    pe.dst_port = Port("bottom", qx, d_box.bottom, (qx - d_box.x) / d_box.w, 1.0)
                    path = pts
                    break
            if path:
                break
    else:
        x_out = float(kit.round4(min(xs) - 24) if side == "left" else kit.round4(max(xs) + 24))
        while path is None and (x_out >= limit if side == "left" else x_out <= limit):
            a, b = start(x_out), finish(x_out)
            if a and b:
                pts = [*a[1], *b[1]]
                if _clear(pts, boxes, routed, ends):
                    pe.src_port, pe.dst_port = a[0], b[0]
                    path = pts
            x_out += step
    if path is None:
        raise DDError(
            [
                Finding(
                    "ROUTE-001",
                    f"no route around the stack for the cycle {e.src} → {e.dst}",
                    pointer=f"/edges/{e.index}",
                    fix="use doc-wide or fit, or move the cycle's nodes to the outer end of their rows "
                    "with place.order",
                )
            ]
        )
    pe.path = _simplify(path)
    _label(pe, page, others, side)


def _simplify(points: list[Point]) -> list[Point]:
    out: list[Point] = []
    for p in points:
        if out and p == out[-1]:
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            if (a[0] == b[0] == p[0]) or (a[1] == b[1] == p[1]):
                out[-1] = p
                continue
        out.append(p)
    return out


def _label(pe: PEdge, page: Page, others: list[PEdge], side: str) -> None:
    text = pe.edge.label
    if not text:
        return
    ramp = page.ramp
    lw = round(kit.width(text, ramp["arrow"], "mono", 0.06) + 8)
    lh = max(12, int(ramp["arrow"]) + 4)
    segs = list(itertools.pairwise(pe.path))
    total = sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in segs)
    boxes = [pn.box for pn in page.nodes.values()]
    placed = [o.label_box for o in others if o.label_box is not None]
    routed = [s for o in others for s in _segs(o.path)]
    order = sorted(
        range(len(segs)),
        key=lambda i: (
            segs[i][0][1] != segs[i][1][1],  # horizontal runs first
            -(abs(segs[i][1][0] - segs[i][0][0]) + abs(segs[i][1][1] - segs[i][0][1])),
            -i,  # then the one nearest the visible end (the source)
        ),
    )
    for i in order:
        a, b = segs[i]
        horizontal = a[1] == b[1]
        length = abs(b[0] - a[0]) + abs(b[1] - a[1])
        if length < (lw + 8 if horizontal else lh + 8):
            continue
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        gap = 8
        options = (
            [(0.0, gap + lh / 2), (0.0, -(gap + lh / 2))]
            if horizontal
            else [(-(gap + lw / 2), 0.0), (gap + lw / 2, 0.0)][:: 1 if side == "left" else -1]
        )
        for ox, oy in options:
            box = Box(mx + ox - lw / 2, my + oy - lh / 2, lw, lh)
            if any(box.intersects(nb.inflate(2)) for nb in boxes):
                continue
            if any(box.intersects(lb) for lb in placed):
                continue
            if any(_hits(c, d, box.inflate(2)) for c, d in routed):
                continue
            if any(_hits(p, q, box.inflate(5)) for j, (p, q) in enumerate(segs) if j != i):
                continue
            before = sum(abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in segs[:i])
            dist = before + abs(mx - a[0]) + abs(my - a[1])
            pe.label_param = round(2 * dist / total - 1, 4) if total else 0.0
            pe.label_offset = (ox, oy)
            pe.label_box = box
            return
    raise DDError(
        [
            Finding(
                "ROUTE-002",
                f"no room for label {text!r} on the cycle edge {pe.edge.id}",
                pointer=f"/edges/{pe.edge.index}/label",
                fix="use a larger size preset",
            )
        ]
    )


# ---------------------------------------------------------------- lint


_INT = re.compile(r"\d+")


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    edges = [c for c in page.cells.values() if c.edge]
    accent = [c for c in edges if c.attrs.get("dd-kind") == "accent"]
    if len(accent) > 1:
        out.append(
            Finding(
                "LR-Y-dependency-001",
                f"{len(accent)} accent edges; a dependency graph highlights one cycle",
                cell=accent[1].id,
            )
        )
    for c in page.cells.values():
        if c.attrs.get("dd-focal") == "1" and c.attrs.get("dd-deco") != "1":
            out.append(
                Finding(
                    "LR-Y-dependency-004",
                    "focal node in a dependency graph; the accent is the cycle",
                    cell=c.id,
                )
            )
    for c in page.cells.values():
        if c.role != "fan-in":
            continue
        m = _INT.search(c.text)
        incoming = sum(1 for x in edges if x.target == c.parent)
        if m and int(m.group()) != incoming:
            out.append(
                Finding(
                    "LR-Y-dependency-009",
                    f"fan-in badge says {m.group()} but the node has {incoming} incoming edges",
                    cell=c.id,
                    severity="warn",
                    fix="rebuild from the spec, or correct the badge",
                )
            )
    return out
