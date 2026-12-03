"""Process: a multi-actor process with data in/out per step (PRD §12.4 #24, type-process.md).

Spec block `process.lanes[]` (actors, top to bottom), `process.steps[]` (columns, left to right),
`process.nodes[]` (one per (lane, step) cell that has work) and `process.flows[]`. Each node is a
step card with a role chip (the lane key), title, `in → out` line, tool line and IN / OUT data
chips (child cells). Flows are routed here, not by the router: exit right, one bend, enter the top
or bottom of the target (or its left side in the same lane). The lane grid, step header and lane
labels are decoration cells.
"""

from __future__ import annotations

from typing import Any

from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PEdge, PNode, Point, Port
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec

BLOCK = "process"
NODE_H = 84
NODE_W_MIN = 120
LANE_PAD = 12  # lane edge → node
HEADER_H = 48  # step chip + step label above the lanes
CHIP = 24  # step number chip
GAP_MIN, GAP_MAX = 24, 64  # between step columns
GUTTER = 16  # label column → first step, last step → right edge
LABEL_COL_MIN = 112
SUB_PX = 9
# Data-type chips: payload format, mapped onto the theme's categorical series.
DATA = {
    "LS": (0, "LS · LIST / TASK"),
    "DB": (1, "DB · RECORDS"),
    "TB": (2, "TB · TABLE"),
    "FL": (3, "FL · DOCUMENT"),
    "WB": (4, "WB · WEB / PUBLIC"),
}


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _index(items: list[dict[str, Any]]) -> dict[str, int]:
    return {x["id"]: i for i, x in enumerate(items)}


def prepare(spec: Spec) -> None:
    b = _block(spec)
    nodes = b["nodes"]
    spec.nodes = [
        Node(
            id=x["id"],
            label=x["title"],
            sublabel=x.get("flow", ""),
            role="step",
            focal=bool(x.get("focal", False)),
            index=i,
        )
        for i, x in enumerate(nodes)
    ]
    focal = {x["id"] for x in nodes if x.get("focal")}
    edges = []
    for i, f in enumerate(b.get("flows", [])):
        kind = "async" if f.get("trigger") else ("accent" if focal & {f["from"], f["to"]} else "default")
        edges.append(Edge(id=f"flow-{i + 1}", src=f["from"], dst=f["to"], kind=kind, index=i))
    spec.edges = edges


def _cell(b: dict[str, Any]) -> dict[str, tuple[int, int]]:
    """Node id → (lane index, step index), for nodes whose lane and step exist."""
    lanes, steps = _index(b["lanes"]), _index(b["steps"])
    return {
        x["id"]: (lanes[x["lane"]], steps[x["step"]])
        for x in b["nodes"]
        if x["lane"] in lanes and x["step"] in steps
    }


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    b = _block(spec)
    nodes, flows = b["nodes"], b.get("flows", [])
    focal = [i for i, x in enumerate(nodes) if x.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-process-001",
                f"{len(focal)} focal nodes; a process has exactly one",
                pointer=f"/{BLOCK}/nodes",
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the node that receives the critical handoff with focal: true",
            )
        )
    focal_steps = [i for i, s in enumerate(b["steps"]) if s.get("focal")]
    if len(focal_steps) > 1:
        out.append(
            Finding(
                "LR-Y-process-002",
                f"{len(focal_steps)} focal steps; at most one (default: the focal node's step)",
                pointer=f"/{BLOCK}/steps/{focal_steps[1]}/focal",
            )
        )
    for kind in ("lanes", "steps"):
        seen: set[str] = set()
        for i, x in enumerate(b[kind]):
            if x["id"] in seen:
                out.append(
                    Finding(
                        "LR-Y-process-003",
                        f"duplicate {kind[:-1]} id {x['id']!r}",
                        pointer=f"/{BLOCK}/{kind}/{i}/id",
                    )
                )
            seen.add(x["id"])
    lanes, steps = _index(b["lanes"]), _index(b["steps"])
    for i, x in enumerate(nodes):
        for key, known in (("lane", lanes), ("step", steps)):
            if x[key] not in known:
                out.append(
                    Finding(
                        "LR-Y-process-003",
                        f"node {x['id']!r} names unknown {key} {x[key]!r}",
                        pointer=f"/{BLOCK}/nodes/{i}/{key}",
                    )
                )
    cell = _cell(b)
    taken: dict[tuple[int, int], str] = {}
    for i, x in enumerate(nodes):
        c = cell.get(x["id"])
        if c is None:
            continue
        if c in taken:
            out.append(
                Finding(
                    "LR-Y-process-004",
                    f"{x['id']!r} and {taken[c]!r} share lane {x['lane']!r} at step {x['step']!r}",
                    pointer=f"/{BLOCK}/nodes/{i}/step",
                    fix="one node per lane and step; move one to another step",
                )
            )
        taken[c] = x["id"]
        if c[1] == 0 and "in" in x:
            out.append(
                Finding(
                    "LR-Y-process-007",
                    f"{x['id']!r} is in the first step; it has no upstream, so no IN chip",
                    pointer=f"/{BLOCK}/nodes/{i}/in",
                    severity="warn",
                    fix="remove in",
                )
            )
        if c[1] == len(b["steps"]) - 1 and "out" in x:
            out.append(
                Finding(
                    "LR-Y-process-007",
                    f"{x['id']!r} is in the last step; it has no downstream, so no OUT chip",
                    pointer=f"/{BLOCK}/nodes/{i}/out",
                    severity="warn",
                    fix="remove out",
                )
            )
    for k, lane in enumerate(b["lanes"]):
        if not any(c[0] == k for c in cell.values()):
            out.append(
                Finding(
                    "LR-Y-process-009",
                    f"lane {lane['id']!r} has no node",
                    pointer=f"/{BLOCK}/lanes/{k}",
                    severity="warn",
                    fix="remove the lane or give it its step",
                )
            )
    occupied = {c: nid for nid, c in cell.items()}
    for i, f in enumerate(flows):
        ptr = f"/{BLOCK}/flows/{i}"
        src, dst = cell.get(f["from"]), cell.get(f["to"])
        if src is None or dst is None:
            continue  # unknown endpoints are SPEC-023 (edges are built from flows)
        (ls, ss), (ld, sd) = src, dst
        if sd <= ss:
            out.append(
                Finding(
                    "LR-Y-process-005",
                    f"flow {f['from']} → {f['to']} does not move to a later step",
                    pointer=ptr,
                    fix="flows run left to right: exit right, enter top, bottom or left; "
                    "put the target in a later step (loops back belong in a flowchart)",
                )
            )
            continue
        if ls == ld:
            blocked = [occupied[(ls, s)] for s in range(ss + 1, sd) if (ls, s) in occupied]
        else:
            blocked = [occupied[(ls, s)] for s in range(ss + 1, sd + 1) if (ls, s) in occupied]
            lo, hi = sorted((ls, ld))
            blocked += [occupied[(k, sd)] for k in range(lo + 1, hi) if (k, sd) in occupied]
        if blocked:
            out.append(
                Finding(
                    "LR-Y-process-006",
                    f"flow {f['from']} → {f['to']} would run through {blocked[0]!r}",
                    pointer=ptr,
                    fix="swap step assignments so the single-bend route is clear, or split the diagram",
                )
            )
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-process-008",
                    f"process draws from process.lanes / steps / nodes / flows; top-level {key} is not used",
                    pointer=f"/{key}",
                    fix=f"remove {key}",
                )
            )
    return out


def _node_w(b: dict[str, Any], ramp: dict[str, Any]) -> float:
    need = 0.0
    for x in b["nodes"]:
        need = max(
            need,
            kit.width(x["title"], int(ramp["node"]), "sans") * 1.06,
            kit.width(x.get("flow", ""), SUB_PX, "mono"),
            kit.width(x.get("tool", ""), SUB_PX, "mono"),
        )
    return float(max(NODE_W_MIN, int((need + 24 + 7) // 8 * 8)))


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    w = _node_w(_block(spec), ramp)
    return {
        n.id: PNode(node=n, box=Box(0, 0, w, NODE_H), treatment="focal" if n.focal else "backend")
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    b = _block(page.spec)
    nodes: list[tuple[str, str]] = []
    if any(x.get("focal") for x in b["nodes"]):
        nodes.append(("focal", "FOCAL STEP"))
    if any(not x.get("focal") for x in b["nodes"]):
        nodes.append(("backend", "STEP"))
    used = {x[k] for x in b["nodes"] for k in ("in", "out") if k in x}
    nodes += [(f"series-{DATA[c][0]}", DATA[c][1]) for c in DATA if c in used]
    kinds = {pe.edge.kind for pe in page.edges}
    labels = {"accent": "CRITICAL HANDOFF", "default": "HANDOFF", "async": "TRIGGER"}
    edges: list[tuple[str, str]] = [(k, labels[k]) for k in ("accent", "default", "async") if k in kinds]
    return nodes, edges


def _text(theme: Any, size: int, colour: kit.Colour, *, family: str = "mono", bold: bool = False) -> str:
    return kit.text_style(theme, family=family, size=size, color=colour, bold=bold)


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    b = _block(spec)
    lanes, steps, nodes = b["lanes"], b["steps"], b["nodes"]
    cell = _cell(b)
    n_steps, n_lanes = len(steps), len(lanes)
    node_w = _node_w(b, ramp)
    lane_h = NODE_H + 2 * LANE_PAD
    label_col = max(
        LABEL_COL_MIN,
        kit.ceil4(max(kit.width(x["label"].upper(), 8, "mono", 0.14) for x in lanes) + 32) // 8 * 8 + 8,
    )
    base_w = label_col + 2 * GUTTER + n_steps * node_w
    gap = float(GAP_MIN)
    if not fit and n_steps > 1:
        gap = max(gap, min(float(GAP_MAX), float(int((area.w - base_w) / (n_steps - 1)) // 8 * 8)))
    pitch = node_w + gap
    total_w = base_w + (n_steps - 1) * gap
    total_h = HEADER_H + n_lanes * lane_h
    if not fit and (total_w > area.w + 0.5 or total_h > area.h + 0.5):
        raise kit.over_capacity(
            f"process needs {total_w:.0f}×{total_h:.0f}px; the {spec.size} content area is "
            f"{area.w:.0f}×{area.h:.0f}",
            "use doc-wide, a slide preset or fit, fewer steps or lanes, or split into overview + detail",
        )
    step_label_px = max(kit.width(s["label"].upper(), 8, "mono", 0.12) for s in steps)
    if step_label_px + 8 > pitch:
        raise kit.over_capacity(
            f"a step label needs {step_label_px + 8:.0f}px; step columns are {pitch:.0f}px apart",
            "abbreviate step labels (≤ 9 characters reads best)",
            pointer=f"/{BLOCK}/steps",
        )
    x0 = float(kit.round4(area.x + (0 if fit else (area.w - total_w) / 2)))
    y0 = float(kit.round4(area.y + (0 if fit else (area.h - total_h) / 2)))
    lanes_top = y0 + HEADER_H

    def step_x(j: int) -> float:
        return x0 + label_col + GUTTER + j * pitch

    # Lane grid: alternate tints, hairline dividers, label column border, lane labels.
    for k, lane in enumerate(lanes):
        ly = lanes_top + k * lane_h
        if k % 2 == 0:
            page.extras.append(
                ExtraCell(
                    f"lane-{k + 1}-tint",
                    "lane",
                    Box(x0 + label_col, ly, total_w - label_col, lane_h),
                    style=kit.box_style(theme, fill=("ink", 0.03), stroke="none", radius=0),
                    z="back",
                )
            )
        page.extras.append(
            ExtraCell(
                f"lane-{k + 1}-label",
                "lane-label",
                Box(x0 + 8, ly + kit.round4(lane_h / 2 - 10), label_col - 16, 20),
                label=kit.tracked(lane["label"].upper(), 0.14),
                html=True,
                style=_text(theme, 8, "muted"),
            )
        )
    for k in range(n_lanes + 1):
        page.extras.append(
            ExtraCell(
                f"lane-rule-{k + 1}",
                "lane-rule",
                Box(x0, lanes_top + k * lane_h - 4, total_w, 8),
                style=kit.line_style(theme, ("ink", 0.12), 0.8),
                z="back",
            )
        )
    page.extras.append(
        ExtraCell(
            "label-col-rule",
            "lane-rule",
            Box(x0 + label_col - 4, lanes_top, 8, n_lanes * lane_h),
            style=styles.render(
                "line",
                [
                    ("html", "1"),
                    ("strokeColor", theme.c("ink", 0.20)),
                    ("strokeWidth", "1"),
                    ("direction", "south"),
                ],
            ),
            z="back",
        )
    )

    # Step header: numbered chip + label per column; the focal step turns accent.
    focal_step = next((j for j, s in enumerate(steps) if s.get("focal")), -1)
    if focal_step < 0:
        focal_step = next((cell[x["id"]][1] for x in nodes if x.get("focal") and x["id"] in cell), -1)
    for j, s in enumerate(steps):
        cx = step_x(j) + node_w / 2
        focal = j == focal_step
        page.extras.append(
            ExtraCell(
                f"step-{j + 1}-chip",
                "step-chip",
                Box(cx - CHIP / 2, y0, CHIP, CHIP),
                label=str(j + 1),
                style=kit.ellipse_style(
                    theme,
                    fill=("accent", 0.20) if focal else ("ink", 0.12),
                    stroke="none",
                    extra=[
                        ("fontFamily", theme.font("mono")),
                        ("fontSize", "9"),
                        ("fontStyle", "1"),
                        ("fontColor", theme.c("accent" if focal else "ink")),
                    ],
                ),
            )
        )
        page.extras.append(
            ExtraCell(
                f"step-{j + 1}-label",
                "step-label",
                Box(cx - pitch / 2 + 4, y0 + CHIP + 4, pitch - 8, 12),
                label=kit.tracked(s["label"].upper(), 0.12),
                html=True,
                style=_text(theme, 8, "accent" if focal else "muted"),
            )
        )

    # Step cards.
    lane_key = {x["id"]: x["key"] for x in lanes}
    for x in nodes:
        pn = page.nodes[x["id"]]
        k, j = cell[x["id"]]
        focal = bool(x.get("focal"))
        pn.box = Box(step_x(j), lanes_top + k * lane_h + LANE_PAD, node_w, NODE_H)
        pn.style = kit.box_style(
            theme,
            fill=("accent", 0.08) if focal else "nodeFill",
            stroke="accent" if focal else ("ink", 0.25),
            stroke_width=1.2 if focal else 1.0,
            extra=[
                ("align", "center"),
                ("verticalAlign", "top"),
                ("spacing", "0"),
                ("spacingTop", "20"),
                ("fontFamily", theme.font("sans")),
                ("fontSize", str(int(ramp["node"]))),
                ("fontStyle", "1"),
                ("fontColor", theme.c("ink")),
            ],
        )
        pn.label = kit.esc(x["title"])
        nid = x["id"]
        page.extras.append(
            ExtraCell(
                f"{nid}-chip-role",
                "role-chip",
                Box(8, 8, 28, 12),
                label=lane_key[x["lane"]],
                parent=nid,
                style=kit.box_style(
                    theme,
                    fill=("accent", 0.20) if focal else ("ink", 0.10),
                    stroke="none",
                    radius=2,
                    extra=[
                        ("fontFamily", theme.font("mono")),
                        ("fontSize", "7"),
                        ("fontStyle", "1"),
                        ("fontColor", theme.c("accent" if focal else "ink")),
                        ("spacing", "0"),
                    ],
                ),
            )
        )
        for key, row, colour in (("flow", 44, "muted"), ("tool", 56, "soft")):
            if x.get(key):
                page.extras.append(
                    ExtraCell(
                        f"{nid}-{key}",
                        f"step-{key}",
                        Box(4, row, node_w - 8, 12),
                        label=x[key],
                        parent=nid,
                        style=_text(theme, SUB_PX, colour),
                    )
                )
        for key, cx in (("in", 8.0), ("out", node_w - 28)):
            if key in x:
                series, _label = DATA[x[key]]
                page.extras.append(
                    ExtraCell(
                        f"{nid}-chip-{key}",
                        "data-chip",
                        Box(cx, NODE_H - 16, 20, 12),
                        label=x[key],
                        parent=nid,
                        style=kit.box_style(
                            theme,
                            fill=f"series:{series}",
                            stroke="none",
                            radius=2,
                            extra=[
                                ("fontFamily", theme.font("mono")),
                                ("fontSize", "7"),
                                ("fontStyle", "1"),
                                ("fontColor", "#ffffff"),
                                ("spacing", "0"),
                            ],
                        ),
                        user={"dd-data": x[key], "dd-chip": key},
                    )
                )
    _route(page)


def _spread(n: int) -> list[float]:
    return [(i + 1) / (n + 1) for i in range(n)]


def _route(page: Page) -> None:
    """Single-bend routes: exit right, enter top / bottom (other lane) or left (same lane)."""
    nodes = page.nodes
    outs: dict[str, list[PEdge]] = {}
    ins: dict[tuple[str, str], list[PEdge]] = {}

    def entry_side(pe: PEdge) -> str:
        s, d = nodes[pe.edge.src].box, nodes[pe.edge.dst].box
        if s.y == d.y:
            return "left"
        return "top" if d.y > s.y else "bottom"

    for pe in page.edges:
        outs.setdefault(pe.edge.src, []).append(pe)
        ins.setdefault((pe.edge.dst, entry_side(pe)), []).append(pe)
    exit_fy: dict[str, float] = {}

    def exit_order(pe: PEdge) -> tuple[int, float, int]:
        # Top to bottom: upward flows nearest target first, then the same-lane flow, then downward
        # flows farthest target first, so no two routes from one card cross.
        s, d = nodes[pe.edge.src].box, nodes[pe.edge.dst].box
        if d.y < s.y:
            return (0, d.x, pe.edge.index)
        if d.y == s.y:
            return (1, d.x, pe.edge.index)
        return (2, -d.x, pe.edge.index)

    for _src, group in outs.items():
        group.sort(key=exit_order)
        for pe, fy in zip(group, _spread(len(group)), strict=True):
            exit_fy[pe.edge.id] = fy
    entry_fx: dict[str, float] = {}
    for (_dst, side), group in ins.items():
        if side == "left":
            continue
        # Nearest source lane enters leftmost, so its horizontal run ends before the others descend.
        group.sort(key=lambda pe: (abs(nodes[pe.edge.src].box.y - nodes[pe.edge.dst].box.y), pe.edge.index))
        for pe, fx in zip(group, _spread(len(group)), strict=True):
            entry_fx[pe.edge.id] = fx
    for pe in page.edges:
        s, d = nodes[pe.edge.src].box, nodes[pe.edge.dst].box
        fy = exit_fy[pe.edge.id]
        sy = float(kit.round4(s.y + fy * s.h))
        fy = (sy - s.y) / s.h
        pe.src_port = Port("right", s.right, sy, 1.0, fy)
        side = entry_side(pe)
        path: list[Point]
        if side == "left":
            pe.dst_port = Port("left", d.x, sy, 0.0, (sy - d.y) / d.h)
            path = [(s.right, sy), (d.x, sy)]
        else:
            vx = float(kit.round4(d.x + entry_fx[pe.edge.id] * d.w))
            ey = d.y if side == "top" else d.bottom
            pe.dst_port = Port(side, vx, ey, (vx - d.x) / d.w, 0.0 if side == "top" else 1.0)
            path = [(s.right, sy), (vx, sy), (vx, ey)]
        pe.path = path
    page.prerouted = True


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    steps = [
        c for c in page.cells.values() if c.attrs.get("dd-role") == "step" and c.attrs.get("dd-deco") != "1"
    ]
    focal = [c for c in steps if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(Finding("LR-Y-process-001", f"{len(focal)} focal nodes; exactly one", cell=focal[1].id))
    for c in page.cells.values():
        if not c.edge or c.attrs.get("dd-role") != "edge":
            continue
        pts = c.path
        if len(pts) > 3:
            out.append(
                Finding(
                    "LR-Y-process-010",
                    f"flow has {len(pts) - 2} bends; process flows have one",
                    cell=c.id,
                    severity="warn",
                    fix="exit right, enter top or bottom",
                )
            )
    return out
