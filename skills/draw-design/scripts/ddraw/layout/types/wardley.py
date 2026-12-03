"""Wardley map (PRD §12.4 #33, reference type-wardley.md): a value chain against evolution.

Spec block `wardley` → one node per component: a transparent box on the 4px grid holding the
component's dot (r = 6, a data mark at its band position) and its name. List order is the value
chain: the first component is the most visible to the user, the last the least. `needs` become
spec edges, drawn straight from dot centre to dot centre with no arrowhead (the documented
exemption from the orthogonal rule, PRD §12.6: they are emitted with `curved=1` and only two
points, which draw.io renders straight and which LR-C001 exempts). A component with `movesTo`
is focal: accent ring plus a dashed accent arrow toward the later stage (≤ 2 of them).
"""

from __future__ import annotations

import math
from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode, Point, Port
from ddraw.layout import axes, kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec
from ddraw.theme.model import Theme

BLOCK = "wardley"
STAGES = ("genesis", "custom", "product", "commodity")
STAGE_NAMES = ("Genesis", "Custom-built", "Product", "Commodity")
R = 6
AXIS_PX = 9  # value-chain anchor words
STAGE_PX = 8
FIT_W, FIT_PITCH = 800, 48
MIN_PITCH = 32
TOP_PAD = 28  # plot top → first row: room for a label above the dot
BOTTOM_PAD = 16
LABEL_GAP = 4


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def _components(spec: Spec) -> list[dict[str, Any]]:
    comps: list[dict[str, Any]] = _block(spec).get("components", [])
    return comps


def stage_index(name: str) -> int:
    return STAGES.index(name) if name in STAGES else -1


def position(c: dict[str, Any], key: str = "stage", at_key: str = "at") -> float:
    """Evolution as 0–4: band index + the fraction inside the band (default its middle)."""
    return stage_index(str(c[key])) + float(c.get(at_key, 0.5))


def moves(c: dict[str, Any]) -> bool:
    return "movesTo" in c


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    if BLOCK not in spec.raw:
        return
    comps = _components(spec)
    ids = {c["id"] for c in comps}
    spec.nodes = [
        Node(id=c["id"], label=c["label"], role="component", focal=moves(c), index=i)
        for i, c in enumerate(comps)
    ]
    edges: list[Edge] = []
    for c in comps:
        for dst in c.get("needs", []):
            if dst in ids and dst != c["id"]:
                edges.append(Edge(id=f"{c['id']}--{dst}", src=c["id"], dst=dst, index=len(edges)))
    spec.edges = edges


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                "LR-Y-wardley-000",
                'Wardley maps need a "wardley" block with components',
                pointer="/wardley",
                fix="see references/type-wardley.md",
            )
        ]
    out: list[Finding] = []
    comps = _components(spec)
    budget = registry.type_budget("wardley", spec.detail)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-wardley-006",
                "Wardley maps are drawn from the wardley block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="list components with stage and needs instead",
            )
        )
    if len(comps) > budget.get("nodes", 9):
        out.append(
            Finding(
                "LR-Y-wardley-002",
                f"{len(comps)} components; at most {budget.get('nodes', 9)} stay readable",
                pointer="/wardley/components",
                fix="merge commodity components, or map one user need at a time",
            )
        )
    index = {c["id"]: i for i, c in enumerate(comps)}
    linked: set[str] = set()
    n_links = 0
    for i, c in enumerate(comps):
        for j, dst in enumerate(c.get("needs", [])):
            ptr = f"/wardley/components/{i}/needs/{j}"
            if dst not in index:
                out.append(
                    Finding(
                        "LR-Y-wardley-003",
                        f"{c['id']!r} needs {dst!r}, which is not a component",
                        pointer=ptr,
                        fix="add the component, or fix the id",
                    )
                )
                continue
            if dst == c["id"]:
                out.append(Finding("LR-Y-wardley-003", f"{c['id']!r} needs itself", pointer=ptr))
                continue
            n_links += 1
            linked |= {c["id"], dst}
            if index[dst] < i:
                out.append(
                    Finding(
                        "LR-Y-wardley-007",
                        f"{c['id']!r} needs {dst!r}, which sits higher in the value chain",
                        pointer=ptr,
                        severity="warn",
                        fix="list components from most to least visible; a need sits below what needs it",
                    )
                )
    if n_links > budget.get("edges", 12):
        out.append(
            Finding(
                "LR-Y-wardley-002",
                f"{n_links} dependency links; at most {budget.get('edges', 12)} stay readable",
                pointer="/wardley/components",
            )
        )
    for i, c in enumerate(comps):
        if len(comps) > 1 and c["id"] not in linked:
            out.append(
                Finding(
                    "LR-Y-wardley-005",
                    f"{c['id']!r} has no dependency link; it is not part of the value chain",
                    pointer=f"/wardley/components/{i}",
                    severity="warn",
                    fix="wire it in with needs, or delete it",
                )
            )
        if moves(c):
            here = position(c)
            there = (
                position(c, "movesTo", "movesToAt") if "movesToAt" in c else stage_index(c["movesTo"]) + 0.5
            )
            if there <= here:
                out.append(
                    Finding(
                        "LR-Y-wardley-004",
                        f"{c['id']!r} moves from {c['stage']} to {c['movesTo']}; evolution only moves "
                        "toward commodity",
                        pointer=f"/wardley/components/{i}/movesTo",
                        fix="point the movement at a later stage (to the right)",
                    )
                )
    moving = [i for i, c in enumerate(comps) if moves(c)]
    cap = budget.get("movements", 2)
    if len(moving) > cap:
        out.append(
            Finding(
                "LR-Y-wardley-001",
                f"{len(moving)} movement arrows; at most {cap} before the map turns into a forecast",
                pointer=f"/wardley/components/{moving[cap]}/movesTo",
                fix="keep the one or two movements the map is about",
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
        return kit.ellipse_style(theme, fill=("accent", 0.08), stroke="accent", stroke_width=1.5)
    return kit.ellipse_style(theme, fill="paper", stroke="ink", stroke_width=1.0)


def arrow_style(theme: Theme) -> str:
    return kit.polyline_style(theme, "accent", 1.5, dashed="5 4", end_arrow="block")


def _keys(page: Page) -> tuple[list[LegendEntry], str]:
    theme = kit.theme_of(page)
    block = _block(page.spec)
    labels: dict[str, str] = block.get("keys", {})
    keys = [
        LegendEntry(
            "component", labels.get("component", "Component"), [LegendSwatch(dot_style(theme, False), 12, 12)]
        ),
        LegendEntry(
            "dependency",
            labels.get("dependency", "Dependency"),
            [LegendSwatch(kit.line_style(theme, "muted", 0.8), 24, 8)],
        ),
    ]
    if any(moves(c) for c in _components(page.spec)):
        keys.append(
            LegendEntry(
                "focal",
                labels.get("evolving", "Evolving"),
                [
                    LegendSwatch(dot_style(theme, True), 12, 12),
                    LegendSwatch(kit.line_style(theme, "accent", 1.5, dashed="5 4"), 24, 8),
                ],
            )
        )
    return keys, str(block.get("note", ""))


# ---------------------------------------------------------------- layout


def _word_w(word: str) -> int:
    return axes.text_w(word, AXIS_PX, "mono", 0.14)


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    comps = _components(spec)
    names: list[str] = block.get("stages", list(STAGE_NAMES))
    name_px = int(ramp["node"])
    n = len(comps)
    content_bottom = area.bottom

    top_words = ["VISIBLE TO", "THE USER"]
    gutter = max(_word_w(w) for w in [*top_words, "INVISIBLE"]) + 12
    plot_x = kit.ceil4(area.x + gutter)
    below = 8 + 12  # stage labels
    if fit:
        band_w = FIT_W // 16 * 4
        pitch = float(FIT_PITCH)
    else:
        band_w = int((area.right - plot_x) / 4 // 4) * 4
        avail = content_bottom - below - area.y - TOP_PAD - BOTTOM_PAD
        # Rows share the whole height: dots are data marks (off the 4px grid is fine) and labels
        # snap themselves, so only the plot edge is snapped. Rounding the pitch down to 4px per
        # row instead would waste up to 4px × n at the bottom of the map.
        pitch = min(64.0, avail / max(1, n))
        if pitch < MIN_PITCH or band_w < 96:
            raise kit.over_capacity(
                f"{n} components leave {pitch:.0f}px per row and {band_w}px per stage; a map needs "
                f"{MIN_PITCH}px rows and 96px stages",
                "use a taller preset or fit, or fewer components",
                pointer="/wardley/components",
            )
    plot_r = plot_x + 4 * band_w
    top = area.y
    plot_b = top + TOP_PAD + int(n * pitch // 4) * 4 + BOTTOM_PAD

    # Axes, band separators, stage names, value-chain anchor words.
    axis_stroke: kit.Colour = ("ink", 0.20)
    page.extras.append(
        axes.vline(theme, "axis-y", plot_x, top, plot_b, stroke=axis_stroke, stroke_width=1.0, role="axis")
    )
    page.extras.append(
        axes.hline(theme, "axis-x", plot_x, plot_r, plot_b, stroke=axis_stroke, stroke_width=1.0, role="axis")
    )
    for k in range(1, 4):
        x = plot_x + k * band_w
        page.extras.append(
            ExtraCell(
                f"band-{k}",
                "band-divider",
                Box(x - 4, top, 8, plot_b - top),
                style=_dashed_vline(theme),
                z="back",
            )
        )
    for k, name in enumerate(names):
        txt = name.upper()
        w = min(band_w, axes.text_w(txt, STAGE_PX, "mono", 0.18))
        cx = plot_x + k * band_w + band_w / 2
        page.extras.append(
            axes.text(
                theme,
                f"stage-{k + 1}",
                txt,
                Box(kit.round4(cx - w / 2), plot_b + 8, w, 12),
                role="stage-label",
                size=STAGE_PX,
                tracking=0.18,
            )
        )
    for j, word in enumerate(top_words):
        w = _word_w(word)
        page.extras.append(
            axes.text(
                theme,
                f"chain-top-{j + 1}",
                word,
                Box(plot_x - 12 - w, top + j * 12, w, 12),
                role="axis-word",
                size=AXIS_PX,
                color="ink",
                align="right",
                tracking=0.14,
            )
        )
    w = _word_w("INVISIBLE")
    page.extras.append(
        axes.text(
            theme,
            "chain-bottom",
            "INVISIBLE",
            Box(plot_x - 12 - w, plot_b - 8, w, 16),
            role="axis-word",
            size=AXIS_PX,
            color="ink",
            align="right",
            tracking=0.14,
        )
    )

    def ex(c: dict[str, Any], key: str = "stage", at_key: str = "at") -> float:
        return plot_x + position(c, key, at_key) * band_w

    centres: dict[str, Point] = {}
    for i, c in enumerate(comps):
        centres[c["id"]] = (ex(c), top + TOP_PAD + i * pitch + pitch / 2)

    # Everything a label must keep clear of: dependency lines, movement arrows, other dots.
    segs: list[tuple[Point, Point]] = []
    for e in spec.edges:
        segs.append((centres[e.src], centres[e.dst]))
    for c in comps:
        if not moves(c):
            continue
        cx, cy = centres[c["id"]]
        tx = (
            ex(c, "movesTo", "movesToAt")
            if "movesToAt" in c
            else plot_x + (stage_index(c["movesTo"]) + 0.5) * band_w
        )
        pts: list[Point] = [(round(cx + R + 2, 2), round(cy, 2)), (round(tx, 2), round(cy, 2))]
        segs.append((pts[0], pts[1]))
        page.extras.append(
            ExtraCell(
                f"{c['id']}-movement",
                "movement",
                Box(0, 0, 0, 0),
                style=arrow_style(theme),
                points=pts,
                mark=True,
                user={"dd-from": c["stage"], "dd-to": c["movesTo"]},
            )
        )
    dots = {cid: Box(x - R, y - R, 2 * R, 2 * R) for cid, (x, y) in centres.items()}

    blocked: list[Box] = []
    for i, c in enumerate(comps):
        cid = c["id"]
        focal = moves(c)
        dot = dots[cid]
        tw = axes.text_w(c["label"], name_px, "sans")
        cx, cy = centres[cid]
        tries = [
            Box(kit.round4(cx - tw / 2), int((dot.y - LABEL_GAP) // 4) * 4 - 16, tw, 16),  # above
            Box(kit.ceil4(dot.right + 8), kit.round4(cy - 8), tw, 16),  # right
            Box(int((dot.x - 8) // 4) * 4 - tw, kit.round4(cy - 8), tw, 16),  # left
            Box(kit.round4(cx - tw / 2), kit.ceil4(dot.bottom + LABEL_GAP), tw, 16),  # below
            Box(kit.ceil4(dot.right), int((dot.y - 2) // 4) * 4 - 16, tw, 16),  # above right
            Box(int(dot.x // 4) * 4 - tw, int((dot.y - 2) // 4) * 4 - 16, tw, 16),  # above left
            Box(kit.ceil4(dot.right), kit.ceil4(dot.bottom + 2), tw, 16),  # below right
            Box(int(dot.x // 4) * 4 - tw, kit.ceil4(dot.bottom + 2), tw, 16),  # below left
        ]
        bounds = Box(
            plot_x + 4, area.y, (area.right if not fit else plot_r + 240) - plot_x - 4, plot_b - 4 - area.y
        )
        placed: tuple[Box, Box] | None = None
        for lb in tries:
            node = _snap(dot.union(lb))
            if (
                bounds.contains(lb)
                and not any(lb.intersects(d.inflate(2)) for k, d in dots.items() if k != cid)
                and not any(_seg_hits(s, lb.inflate(1)) for s in segs)
                and not any(node.intersects(b) for b in blocked)
                and not any(node.intersects(d) for k, d in dots.items() if k != cid)
            ):
                placed = (lb, node)
                break
        if placed is None:
            raise kit.over_capacity(
                f"no room for the label of {cid!r} without crossing a dependency, an arrow or a component",
                "shorten the label, move the component within its stage (at), or use a larger preset",
                pointer=f"/wardley/components/{i}",
            )
        lb, node = placed
        blocked.append(node)
        pn = page.nodes[cid]
        pn.box = node
        pn.style = kit.box_style(theme, fill="none", stroke="none", radius=0)
        pn.label = ""
        page.extras.append(
            ExtraCell(
                f"{cid}-dot",
                "dot",
                dot.moved(-node.x, -node.y),
                style=dot_style(theme, focal),
                parent=cid,
                mark=True,
                user={
                    "dd-stage": c["stage"],
                    "dd-at": axes.data_attr(float(c.get("at", 0.5))),
                    "dd-row": str(i),
                },
            )
        )
        align = "right" if lb.right <= dot.x else "left" if lb.x >= dot.right else "center"
        page.extras.append(
            axes.text(
                theme,
                f"{cid}-label",
                c["label"],
                lb.moved(-node.x, -node.y),
                role="component-label",
                family="sans",
                size=name_px,
                color="ink",
                bold=True,
                align=align,
                parent=cid,
            )
        )

    # Dependencies: straight, dot centre to dot centre, no arrowhead.
    for pe in page.edges:
        s, d = page.nodes[pe.edge.src], page.nodes[pe.edge.dst]
        (sx, sy), (dx, dy) = centres[pe.edge.src], centres[pe.edge.dst]
        pe.src_port = Port("center", sx, sy, _frac(sx, s.box.x, s.box.w), _frac(sy, s.box.y, s.box.h))
        pe.dst_port = Port("center", dx, dy, _frac(dx, d.box.x, d.box.w), _frac(dy, d.box.y, d.box.h))
        pe.path = [(sx, sy), (dx, dy)]
        pe.style_overrides = [
            ("curved", "1"),
            ("rounded", "0"),
            ("endArrow", "none"),
            ("endFill", "0"),
            ("startArrow", "none"),
            ("startFill", "0"),
            ("strokeColor", theme.c("muted")),
            ("strokeWidth", "0.8"),
            ("jumpStyle", "none"),
        ]
    page.prerouted = True


def _frac(v: float, origin: float, length: float) -> float:
    return round((v - origin) / length, 4) if length else 0.5


def _dashed_vline(theme: Theme) -> str:
    from ddraw.emit import styles

    return styles.render(
        "line",
        [
            ("html", "1"),
            ("strokeColor", kit.colour(theme, ("ink", 0.10))),
            ("strokeWidth", "0.8"),
            ("dashed", "1"),
            ("dashPattern", "4 4"),
            ("direction", "south"),
        ],
    )


def _snap(b: Box) -> Box:
    x, y = int(b.x // 4) * 4, int(b.y // 4) * 4
    return Box(x, y, kit.ceil4(b.right) - x, kit.ceil4(b.bottom) - y)


def _seg_hits(seg: tuple[Point, Point], box: Box) -> bool:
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
    for c in page.cells.values():
        if c.role != "movement":
            continue
        # The lint model keeps a free edge's waypoints but not its end points, so the arrow's
        # direction is re-checked from the stages it declares.
        src, dst = stage_index(c.attrs.get("dd-from", "")), stage_index(c.attrs.get("dd-to", ""))
        if src >= 0 and dst >= 0 and dst <= src:
            out.append(
                Finding(
                    "LR-Y-wardley-010",
                    f"movement arrow runs from {c.attrs['dd-from']} back to {c.attrs['dd-to']}; "
                    "evolution only moves toward commodity",
                    cell=c.id,
                    fix="rebuild from the spec; movesTo names a later stage",
                )
            )
    # Every dot stays inside the band its stage names.
    dividers = sorted(
        c.abs_box.cx for c in page.cells.values() if c.role == "band-divider" and c.abs_box is not None
    )
    ax = page.cells.get("dd-axis-y")
    if len(dividers) == 3 and ax is not None and ax.abs_box is not None:
        edges = [ax.abs_box.cx, *dividers, dividers[-1] + (dividers[-1] - dividers[-2])]
        for c in page.cells.values():
            stage = c.attrs.get("dd-stage")
            if c.role != "dot" or c.abs_box is None or stage not in STAGES:
                continue
            k = STAGES.index(stage)
            if not edges[k] <= c.abs_box.cx <= edges[k + 1]:
                out.append(
                    Finding(
                        "LR-Y-wardley-011",
                        f"component sits outside its {stage} band",
                        cell=c.id,
                        fix="rebuild from the spec, or change its stage; position on this axis is the data",
                    )
                )
    return out
