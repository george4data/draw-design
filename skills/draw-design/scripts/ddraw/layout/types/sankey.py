"""Sankey: a quantity splitting and merging across exactly three stages (PRD §12.4 #48, type-sankey.md).

Spec block `sankey` → one node per stage node: a 12px ink bar whose height is its quantity times
one px-per-unit constant `k` for the whole diagram (the node carries `dd-meta-column` and
`dd-meta-value`, which the lint hook re-reads). Name and quantity labels are child text cells, so
a bar and its labels move together. Each flow is one filled S3 stencil ribbon (`layout/stencil.py`):
cubic Béziers whose two control points both sit on the mid x between the columns, so every band
leaves and arrives horizontally. No arrowheads (PRD §12.6). Ordinary ribbons are muted at 18%,
the one focal path accent at 28%, painted last among ribbons.

Scale: when the data allow it, `k` is chosen so every flow is a whole number of 4px steps (the
drawn area is then exactly the printed number); otherwise thicknesses are rounded to 4px and each
middle node is reconciled so its in- and out-going ribbons still sum to its bar.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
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

BLOCK = "sankey"
COLUMNS = 3
BAR_W = 12
LABEL_GAP = 16  # bar → outside label (columns 1 and 3)
GUTTER = 44  # between middle-column bars: the centred name + quantity label sits in it
OUTER_GAP = 8  # smallest gap between bars of the outer columns
HEAD_H = 12  # column header eyebrow
FIT_PX = 320  # natural bar height of a column at size fit
MAX_PX = 480  # never taller, even if the page has room
FIT_SPAN = 360  # column pitch at size fit
MIN_SPAN = 160  # shortest ribbon run between two columns
FLOW_ALPHA = 18
FOCAL_ALPHA = 28


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def _nodes(spec: Spec) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = _block(spec).get("nodes", [])
    return nodes


def _flows(spec: Spec) -> list[dict[str, Any]]:
    flows: list[dict[str, Any]] = _block(spec).get("flows", [])
    return flows


def totals(nodes: list[dict[str, Any]], flows: list[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    """(inflow, outflow) per node id."""
    out = {n["id"]: (0.0, 0.0) for n in nodes}
    for f in flows:
        v = float(f["value"])
        if f["from"] in out:
            i, o = out[f["from"]]
            out[f["from"]] = (i, o + v)
        if f["to"] in out:
            i, o = out[f["to"]]
            out[f["to"]] = (i + v, o)
    return out


def quantity(n: dict[str, Any], flow_totals: dict[str, tuple[float, float]]) -> float:
    """What passes through a node: its outflow in column 1, its inflow elsewhere."""
    i, o = flow_totals[n["id"]]
    return o if int(n["column"]) == 0 else (i or o)


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    if BLOCK not in spec.raw:
        return
    nodes = _nodes(spec)
    ft = totals(nodes, _flows(spec))
    spec.nodes = [
        Node(
            id=n["id"],
            label=n["label"],
            role="stage",
            index=i,
            meta={"column": str(int(n["column"])), "value": axes.data_attr(quantity(n, ft))},
        )
        for i, n in enumerate(nodes)
    ]


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                "LR-Y-sankey-000",
                'sankey diagrams need a "sankey" block with columns, nodes and flows',
                pointer="/sankey",
                fix="see references/type-sankey.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    nodes = _nodes(spec)
    flows = _flows(spec)
    budget = registry.type_budget("sankey", spec.detail)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-sankey-008",
                "sankey diagrams are drawn from the sankey block; top-level nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="move stages into sankey.nodes and quantities into sankey.flows",
            )
        )
    cols = block.get("columns", [])
    if len(cols) != COLUMNS:
        out.append(
            Finding(
                "LR-Y-sankey-001",
                f"{len(cols)} columns; a sankey has exactly three stages",
                pointer="/sankey/columns",
                fix="above three stages, split into two linked sankeys; below, use a bar or pyramid",
            )
        )
    for i, n in enumerate(nodes):
        if int(n["column"]) >= COLUMNS:
            out.append(
                Finding(
                    "LR-Y-sankey-001",
                    f"node {n['id']!r} is in column {n['column']}; columns are 0, 1 and 2",
                    pointer=f"/sankey/nodes/{i}/column",
                )
            )
    for i in range(COLUMNS):
        if not any(int(n["column"]) == i for n in nodes):
            out.append(Finding("LR-Y-sankey-001", f"column {i} has no nodes", pointer="/sankey/nodes"))
    if len(nodes) > budget.get("nodes", 8):
        out.append(
            Finding(
                "LR-Y-sankey-004",
                f"{len(nodes)} nodes; at most {budget.get('nodes', 8)}",
                pointer="/sankey/nodes",
                fix="merge small nodes into an 'other' node, or split into overview + detail sankeys",
            )
        )
    if len(flows) > budget.get("flows", 12):
        out.append(
            Finding(
                "LR-Y-sankey-004",
                f"{len(flows)} flows; at most {budget.get('flows', 12)}",
                pointer="/sankey/flows",
                fix="fold thin flows into an 'other' band, or split the diagram",
            )
        )
    col = {n["id"]: int(n["column"]) for n in nodes}
    pairs: set[tuple[str, str]] = set()
    flows_ok = True
    for k, f in enumerate(flows):
        ptr = f"/sankey/flows/{k}"
        v = f["value"]
        if not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0):
            flows_ok = False
            out.append(
                Finding(
                    "LR-Y-sankey-005",
                    f"flow value {v} is not a positive finite number",
                    pointer=f"{ptr}/value",
                    fix="a ribbon's thickness is its quantity: use a positive number",
                )
            )
        a, b = col.get(f["from"]), col.get(f["to"])
        if a is None or b is None:
            flows_ok = False
            missing = f["from"] if a is None else f["to"]
            out.append(
                Finding("LR-Y-sankey-003", f"flow endpoint {missing!r} is not a sankey node", pointer=ptr)
            )
        elif b != a + 1:
            flows_ok = False
            out.append(
                Finding(
                    "LR-Y-sankey-003",
                    f"flow {f['from']} → {f['to']} does not run from one column to the next",
                    pointer=ptr,
                    fix="flows go column 1 → 2 → 3, left to right, one step at a time",
                )
            )
        if (f["from"], f["to"]) in pairs:
            out.append(
                Finding(
                    "LR-Y-sankey-007",
                    f"two flows from {f['from']} to {f['to']}",
                    pointer=ptr,
                    fix="add them up into one flow",
                )
            )
        pairs.add((f["from"], f["to"]))
    if flows_ok:
        out += _conservation(nodes, flows)
    out += _focal(flows)
    return out


def _conservation(nodes: list[dict[str, Any]], flows: list[dict[str, Any]]) -> list[Finding]:
    out: list[Finding] = []
    ft = totals(nodes, flows)
    for i, n in enumerate(nodes):
        c = int(n["column"])
        fin, fout = ft[n["id"]]
        ptr = f"/sankey/nodes/{i}"
        if (c > 0 and fin <= 0) or (c < COLUMNS - 1 and fout <= 0):
            out.append(
                Finding(
                    "LR-Y-sankey-002",
                    f"node {n['id']!r} has no {'inflow' if c > 0 and fin <= 0 else 'outflow'}",
                    pointer=ptr,
                    fix="every quantity enters from the previous column and leaves to the next",
                )
            )
        elif c == 1 and not _close(fin, fout):
            out.append(
                Finding(
                    "LR-Y-sankey-002",
                    f"node {n['id']!r} takes in {axes.fmt_number(fin)} but sends out {axes.fmt_number(fout)}",
                    pointer=ptr,
                    fix="a sankey conserves its quantity: what enters a stage leaves it",
                )
            )
        if "value" in n and not _close(float(n["value"]), quantity(n, ft)):
            out.append(
                Finding(
                    "LR-Y-sankey-002",
                    f"node {n['id']!r} says {axes.fmt_number(n['value'])} but its flows add up to "
                    f"{axes.fmt_number(quantity(n, ft))}",
                    pointer=f"{ptr}/value",
                    fix="fix the flows or the value (or drop value: it is computed from the flows)",
                )
            )
    col_totals = [sum(quantity(n, ft) for n in nodes if int(n["column"]) == c) for c in range(COLUMNS)]
    if not out and not all(_close(t, col_totals[0]) for t in col_totals):
        out.append(
            Finding(
                "LR-Y-sankey-002",
                "column totals differ: " + " / ".join(axes.fmt_number(t) for t in col_totals),
                pointer="/sankey/flows",
                fix="total in must equal total out in every column",
            )
        )
    return out


def _focal(flows: list[dict[str, Any]]) -> list[Finding]:
    focal = [f for f in flows if f.get("focal")]
    if not focal:
        return [
            Finding(
                "LR-Y-sankey-006",
                "no focal flow; a sankey accents the one path that carries the editorial point",
                pointer="/sankey/flows",
                severity="warn",
                fix="mark the ribbon(s) of that path focal: true",
            )
        ]
    # The focal ribbons must form one path: connected through shared nodes.
    groups: list[set[str]] = []
    for f in focal:
        ends = {f["from"], f["to"]}
        touching = [g for g in groups if g & ends]
        merged = ends.union(*touching) if touching else ends
        groups = [g for g in groups if g not in touching] + [merged]
    if len(groups) > 1:
        return [
            Finding(
                "LR-Y-sankey-006",
                f"the focal ribbons form {len(groups)} separate paths; accent exactly one",
                pointer="/sankey/flows",
                fix="keep focal on the ribbons of one connected path",
            )
        ]
    return []


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {n.id: PNode(node=n, box=Box(0, 0, BAR_W, 8), treatment="mark") for n in spec.nodes}


def legend_items(page: Page) -> Legend:
    keys, note = _keys(page)
    return Legend(keys, note)


# ---------------------------------------------------------------- scale


@dataclass
class _Scale:
    k: float  # px per unit
    thick: list[int]  # px per flow
    heights: dict[str, int]  # px per node
    exact: bool
    gaps: dict[int, list[int]] = field(default_factory=dict)  # per column, between bars

    def column_px(self, members: list[str], c: int) -> int:
        return sum(self.heights[m] for m in members) + sum(self.gaps.get(c, []))


def _scaled_ints(values: list[float]) -> tuple[list[int], int] | None:
    for d in range(4):
        f = 10**d
        if all(abs(v * f - round(v * f)) < 1e-6 for v in values):
            return [round(v * f) for v in values], f
    return None


def _outer_gaps(hs: list[int]) -> list[int]:
    """Gaps between outer-column bars, so their centred name + quantity labels (28px) never touch."""
    out = []
    for a, b in itertools.pairwise(hs):
        need = 32 - (a + b) / 2
        out.append(max(OUTER_GAP, kit.ceil4(need)))
    return out


def _scale_with(k: float, exact: bool, flows: list[dict[str, Any]], cols: list[list[str]]) -> _Scale | str:
    thick: list[int] = []
    for f in flows:
        px = float(f["value"]) * k
        t = 4 * round(px / 4)
        if t < 4:
            return f"flow {f['from']} → {f['to']} would be {px:.1f}px thick; the thinnest ribbon is 4px"
        thick.append(t)
    if not exact:  # reconcile each middle node: its outflows sum to its (rounded) inflows
        for mid in cols[1]:
            tin = sum(t for t, f in zip(thick, flows, strict=True) if f["to"] == mid)
            outs = [j for j, f in enumerate(flows) if f["from"] == mid]
            diff = tin - sum(thick[j] for j in outs)
            if outs and diff:
                big = max(outs, key=lambda j: thick[j])
                if thick[big] + diff < 4:
                    return f"rounding cannot balance node {mid!r} at {k:.4f}px per unit"
                thick[big] += diff
    heights: dict[str, int] = {}
    for c, members in enumerate(cols):
        for m in members:
            side = "from" if c == 0 else "to"
            heights[m] = sum(t for t, f in zip(thick, flows, strict=True) if f[side] == m)
    gaps = {
        0: _outer_gaps([heights[m] for m in cols[0]]),
        1: [GUTTER] * max(0, len(cols[1]) - 1),
        2: _outer_gaps([heights[m] for m in cols[2]]),
    }
    return _Scale(k, thick, heights, exact, gaps)


def choose_scale(
    flows: list[dict[str, Any]], cols: list[list[str]], col_of: dict[str, int], room: float, cap: float
) -> _Scale | str:
    """The largest scale whose tallest column fits `room` px and whose bars stay ≤ `cap` px.

    Exact first: k = 4·m / g (g = gcd of the flow values), so every flow is m·v/g 4px steps.
    Falls back to rounding to 4px when even m = 1 does not fit."""
    values = [float(f["value"]) for f in flows]
    total = sum(v for v, f in zip(values, flows, strict=True) if col_of[f["from"]] == 0)
    scaled = _scaled_ints(values)

    def fits(s: _Scale) -> bool:
        tallest = max(s.column_px(members, c) for c, members in enumerate(cols))
        bars = max(sum(s.heights[m] for m in members) for members in cols)
        return tallest <= room and bars <= cap

    if scaled is not None:
        ints, f = scaled
        g = math.gcd(*ints)
        step = g / f  # the data's own quantum: one 4px step per multiple of it
        m = max(1, int(cap * step / (4 * total)))  # cap on the bar total
        while m >= 1:
            s = _scale_with(4 * m / step, True, flows, cols)
            if isinstance(s, _Scale) and fits(s):
                return s
            m -= 1
    k = min(room, cap) / total
    last: _Scale | str = "no scale fits"
    while k * total >= 16:
        s = _scale_with(k, False, flows, cols)
        if isinstance(s, str):
            return s
        if fits(s):
            return s
        last = s
        k *= 0.96
    return last if isinstance(last, str) else "the columns do not fit at any honest scale"


# ---------------------------------------------------------------- layout


def _keys(page: Page) -> tuple[list[LegendEntry], str]:
    theme = kit.theme_of(page)
    block = _block(page.spec)
    labels: dict[str, str] = block.get("keys", {})
    keys = [
        LegendEntry("flow", labels.get("flow", "Flow"), [LegendSwatch(_ribbon_swatch(theme, False), 16, 8)]),
    ]
    if any(f.get("focal") for f in _flows(page.spec)):
        keys.append(
            LegendEntry(
                "focal", labels.get("focal", "Focal path"), [LegendSwatch(_ribbon_swatch(theme, True), 16, 8)]
            )
        )
    keys.append(
        LegendEntry(
            "node",
            labels.get("node", "Node · stage total"),
            [LegendSwatch(kit.box_style(theme, fill="ink", stroke="none", radius=0), 16, 8)],
        )
    )
    return keys, str(block.get("note", ""))


def _ribbon_swatch(theme: Theme, focal: bool) -> str:
    c = "accent" if focal else "muted"
    return kit.box_style(
        theme,
        fill=c,
        stroke=c,
        radius=0,
        extra=[("fillOpacity", str(FOCAL_ALPHA if focal else FLOW_ALPHA))],
    )


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    nodes = _nodes(spec)
    flows = _flows(spec)
    unit = str(block.get("unit", ""))
    name_px, qty_px = int(ramp["node"]), int(ramp["sublabel"])
    name_h, qty_h = kit.ceil4(name_px * 1.34), kit.ceil4(qty_px * 1.34)
    label_h = name_h + qty_h
    content_bottom = area.bottom

    cols: list[list[str]] = [[n["id"] for n in nodes if int(n["column"]) == c] for c in range(COLUMNS)]
    col_of = {n["id"]: int(n["column"]) for n in nodes}
    by_id = {n["id"]: n for n in nodes}
    ft = totals(nodes, flows)
    qty = {n["id"]: axes.fmt_value(quantity(n, ft), unit) for n in nodes}

    # Horizontal: outside labels left of column 1 and right of column 3.
    def label_w(nid: str) -> int:
        return max(
            axes.text_w(by_id[nid]["label"], name_px, "sans") + 4, axes.text_w(qty[nid], qty_px, "mono")
        )

    lw = max(label_w(m) for m in cols[0])
    rw = max(label_w(m) for m in cols[2])
    bx0 = kit.ceil4(area.x + lw + LABEL_GAP)
    bx2 = bx0 + 2 * FIT_SPAN if fit else int((area.right - rw - LABEL_GAP - BAR_W) // 4) * 4
    bx1 = kit.round4((bx0 + bx2) / 2)
    span = bx1 - (bx0 + BAR_W)
    mid_w = max(label_w(m) for m in cols[1])
    if span < MIN_SPAN or mid_w > 2 * span:
        raise kit.over_capacity(
            f"the columns are {span}px apart; ribbons need {MIN_SPAN}px and the middle labels {mid_w}px",
            "use doc-wide or fit, or shorter node labels",
            pointer="/sankey/nodes",
        )
    xs = (bx0, bx1, bx2)

    # Vertical: column headers, the first middle label, then the bars.
    y0 = kit.ceil4(area.y + HEAD_H + 16 + label_h + 8)
    room = (FIT_PX + 4 * 44) if fit else content_bottom - y0 - 12
    cap = FIT_PX if fit else MAX_PX
    sc = choose_scale(flows, cols, col_of, room, cap)
    if isinstance(sc, str):
        raise kit.over_capacity(
            f"{sc} (content area {area.w:.0f}×{area.h:.0f}px)",
            "use a taller preset or fit, fold thin flows into an 'other' band, or split the sankey",
            pointer="/sankey/flows",
        )

    # Bars (the nodes) top-down in spec order.
    tops: dict[str, int] = {}
    for c, members in enumerate(cols):
        y = y0
        for j, m in enumerate(members):
            tops[m] = y
            pn = page.nodes[m]
            pn.box = Box(xs[c], y, BAR_W, sc.heights[m])
            pn.style = kit.box_style(theme, fill="ink", stroke="none", radius=0)
            pn.label = ""
            if j < len(members) - 1:
                y += sc.heights[m] + sc.gaps[c][j]

    # Ribbons: each node stacks its outflows in target order and its inflows in source order.
    order = {m: j for members in cols for j, m in enumerate(members)}
    out_at: dict[int, float] = {}
    in_at: dict[int, float] = {}
    for m in order:
        offs = float(tops[m])
        for j in sorted(
            (j for j, f in enumerate(flows) if f["from"] == m), key=lambda j: order[flows[j]["to"]]
        ):
            out_at[j] = offs
            offs += sc.thick[j]
        offs = float(tops[m])
        for j in sorted(
            (j for j, f in enumerate(flows) if f["to"] == m), key=lambda j: order[flows[j]["from"]]
        ):
            in_at[j] = offs
            offs += sc.thick[j]
    paint = sorted(range(len(flows)), key=lambda j: bool(flows[j].get("focal")))
    for j in paint:
        f = flows[j]
        focal = bool(f.get("focal"))
        sx = xs[col_of[f["from"]]] + BAR_W
        tx = xs[col_of[f["to"]]]
        mx = (sx + tx) / 2
        s0, t0, t = out_at[j], in_at[j], sc.thick[j]
        path = (
            Path()
            .move(sx, s0)
            .curve(mx, s0, mx, t0, tx, t0)
            .line(tx, t0 + t)
            .curve(mx, t0 + t, mx, s0 + t, sx, s0 + t)
            .close()
        )
        cell = stencil_cell(
            f"flow-{j + 1}",
            "ribbon",
            [path],
            theme,
            fill="accent" if focal else "muted",
            stroke="none",
            extra=[("fillOpacity", str(FOCAL_ALPHA if focal else FLOW_ALPHA))],
        )
        cell.user = {
            "dd-from": f["from"],
            "dd-to": f["to"],
            "dd-value": axes.data_attr(float(f["value"])),
            "dd-thickness": str(t),
            **({"dd-focal-flow": "1"} if focal else {}),
        }
        page.extras.append(cell)

    # Labels: outside on columns 1 and 3, centred in the gutter above the bar in column 2.
    lowest = 0.0
    for c, members in enumerate(cols):
        for m in members:
            b = page.nodes[m].box
            lx: float
            ly: float
            if c == 1:
                w = label_w(m)
                lx, ly, align = kit.round4(b.cx - w / 2), b.y - 8 - label_h, "center"
            else:
                w = lw if c == 0 else rw
                lx = b.x - LABEL_GAP - w if c == 0 else b.right + LABEL_GAP
                ly = kit.round4(b.cy - label_h / 2)
                align = "right" if c == 0 else "left"
            lowest = max(lowest, ly + label_h, b.bottom)
            for suffix, text, box, family, size, colour, bold in (
                ("name", by_id[m]["label"], Box(lx, ly, w, name_h), "sans", name_px, "ink", True),
                ("value", qty[m], Box(lx, ly + name_h, w, qty_h), "mono", qty_px, "muted", False),
            ):
                page.extras.append(
                    ExtraCell(
                        f"{m}-{suffix}",
                        "node-label" if suffix == "name" else "value-label",
                        Box(box.x - b.x, box.y - b.y, box.w, box.h),
                        label=text,
                        parent=m,
                        style=kit.text_style(
                            theme, family=family, size=size, color=colour, bold=bold, align=align
                        ),
                    )
                )

    # Column headers: eyebrows centred over each column, kept inside the content area.
    names: list[str] = block.get("columns", [])
    for c, name in enumerate(names[:COLUMNS]):
        text = name.upper()
        w = axes.text_w(text, 8, "mono", 0.14)
        x = min(max(kit.round4(xs[c] + BAR_W / 2 - w / 2), int(area.x)), int(area.right - w))
        page.extras.append(
            axes.text(
                theme, f"column-{c + 1}", text, Box(x, area.y, w, HEAD_H), role="column-header", tracking=0.14
            )
        )

    left = bx0 - LABEL_GAP - lw
    content = Box(left, area.y, bx2 + BAR_W + LABEL_GAP + rw - left, lowest - area.y)
    if not fit and content.bottom > content_bottom:
        raise kit.over_capacity(
            f"the sankey needs {content.bottom - area.y:.0f}px; {content_bottom - area.y:.0f}px are free",
            "use a taller preset or fit",
            pointer="/sankey",
        )


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    """Re-check on the emitted file: three columns, equal column totals (conservation), one
    px-per-unit scale (each bar within one 4px step of value × k) and no ribbon under 4px."""
    out: list[Finding] = []
    bars = [c for c in page.cells.values() if c.role == "stage" and c.abs_box is not None]
    if not bars:
        return out
    cols: dict[str, list[tuple[float, float]]] = {}
    for c in bars:
        assert c.abs_box is not None
        try:
            v = float(c.attrs.get("dd-meta-value", "nan"))
        except ValueError:
            v = math.nan
        cols.setdefault(c.attrs.get("dd-meta-column", "?"), []).append((v, c.abs_box.h))
    if len(cols) != COLUMNS:
        out.append(Finding("LR-Y-sankey-001", f"{len(cols)} columns; a sankey has exactly three"))
        return out
    sums = [sum(v for v, _h in members) for _c, members in sorted(cols.items())]
    if any(math.isnan(s) for s in sums) or not all(math.isclose(s, sums[0], rel_tol=1e-6) for s in sums):
        out.append(
            Finding(
                "LR-Y-sankey-002",
                "column totals differ: " + " / ".join(axes.fmt_number(s) for s in sums if not math.isnan(s)),
            )
        )
        return out
    px = sum(h for _v, h in cols[sorted(cols)[0]])
    k = px / sums[0] if sums[0] else 0.0
    for c in bars:
        assert c.abs_box is not None
        v = float(c.attrs.get("dd-meta-value", "0"))
        if abs(c.abs_box.h - v * k) > 4 + 1e-6:
            out.append(
                Finding(
                    "LR-Y-sankey-009",
                    f"bar is {c.abs_box.h:.0f}px; at one scale its value needs {v * k:.1f}px",
                    cell=c.id,
                    fix="use one px-per-unit constant; round by at most one 4px step",
                )
            )
    for c in page.cells.values():
        if c.role == "ribbon" and float(c.attrs.get("dd-thickness", "4")) < 4:
            out.append(Finding("LR-Y-sankey-005", "ribbon thinner than 4px", cell=c.id))
    return out
