"""Procedure chart: people and paperwork through an administrative procedure (OQ-14,
reference type-procedure-chart.md; AFMAN 38-102 §11.3, Figure 11.4 symbols).

Spec block `procedureChart`: element `columns[]` (one per office; the personnel column is implicit
and leftmost), `artifacts[]` (the documents) and `steps[]` (rows, top to bottom). A step holds at
most one `personnel` activity and any number of `paperwork` activities. Every activity is a node
(its Figure 11.4 symbol: native shapes where draw.io has them, inline stencils otherwise), with its
comment and meta line as child text cells. Each artifact keeps one sub-lane per column it visits.

Connectors are pre-routed edges: plain flow lines join consecutive symbols of one line in one
column; a document changes column only at a `move`, through an arrowed, labelled handoff; an
information take-off arrows to the receiving artifact. Column bands, row numbers, the header
fields, the artifact key and the symbol key are decoration.

The symbol key stays in the layout instead of the page legend (ADR 0015): it is part of the
AFMAN 38-102 form (a seven-column grid of 24px symbols with their sans names, under the
standard's own caption and the "diamond = inspection" note), and the lint hook checks it
(LR-Y-procedure-chart-012).
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Any

from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PEdge, PNode, Port
from ddraw.layout import kit
from ddraw.layout.stencil import Path, stencil_style, stencil_xml
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec
from ddraw.theme.model import Theme

BLOCK = "procedureChart"
PERSONNEL = "personnel"
S_PERS, S_PAPER = 24, 16  # symbol boxes (personnel / paperwork track)
ROW = 72
GUTTER = 48  # step numbers
HEAD_H = 48  # column labels
LANE_PAD = 24  # column edge → first symbol
TEXT_GAP = 12  # symbol → comment
TEXT_PX = 12
META_PX = 9
PERSONNEL_SYMBOLS = ("operation", "inspection", "move")
NAMES = {
    "origination": "Origination",
    "operation": "Operation",
    "move": "Move",
    "delay": "Delay",
    "file": "File",
    "inspection": "Inspection",
    "information-take-off": "Information take-off",
    "destroy": "Destroy",
    "gap": "Gap",
    "item-change": "Item change",
}
DISPOSITION_WORD = {"file": "filed", "destroy": "destroyed", "move": "moved out"}


@dataclass
class Act:
    """One activity, flattened from the steps."""

    id: str
    row: int
    track: str  # personnel | paperwork
    symbol: str
    column: str
    text: str
    artifact: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    pointer: str = ""


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def activities(block: dict[str, Any]) -> list[Act]:
    out: list[Act] = []
    for r, step in enumerate(block["steps"]):
        p = step.get("personnel")
        if p:
            out.append(
                Act(
                    p["id"],
                    r,
                    PERSONNEL,
                    p["symbol"],
                    PERSONNEL,
                    p["text"],
                    raw=p,
                    pointer=f"/{BLOCK}/steps/{r}/personnel",
                )
            )
        for j, w in enumerate(step.get("paperwork", [])):
            out.append(
                Act(
                    w["id"],
                    r,
                    "paperwork",
                    w["symbol"],
                    w["column"],
                    w["text"],
                    artifact=w["artifact"],
                    raw=w,
                    pointer=f"/{BLOCK}/steps/{r}/paperwork/{j}",
                )
            )
    return out


def lines(acts: list[Act]) -> dict[str, list[Act]]:
    """Each artifact's activities top to bottom (plus the personnel line under `personnel`)."""
    out: dict[str, list[Act]] = {}
    for a in acts:
        out.setdefault(a.artifact or PERSONNEL, []).append(a)
    return out


def minutes_text(m: int) -> str:
    d, rest = divmod(m, 1440)
    h, mins = divmod(rest, 60)
    parts = [f"{d} d"] if d else []
    if h:
        parts.append(f"{h} h")
    if mins or not parts:
        parts.append(f"{mins} min")
    return " ".join(parts)


def handoffs(block: dict[str, Any], acts: list[Act]) -> list[tuple[str, Act, Act]]:
    """(handoff id, move activity, next activity in another column) per column change."""
    out: list[tuple[str, Act, Act]] = []
    proc = block["procedure"]
    for art, seq in lines(acts).items():
        if art == PERSONNEL:
            continue
        for a, b in itertools.pairwise(seq):
            if a.column != b.column:
                hid = a.raw.get("handoff") or f"{proc}-h{len(out) + 1}"
                out.append((hid, a, b))
    return out


def _meta(block: dict[str, Any], a: Act, labels: dict[str, str]) -> list[str]:
    bits: list[str] = []
    if a.track == PERSONNEL:
        bits.append(labels.get(a.raw.get("role", ""), a.raw.get("role", "")).lower())
    bits.append(a.id.upper())
    if "minutes" in a.raw:
        bits.append(minutes_text(int(a.raw["minutes"])))
    if "distance" in a.raw:
        bits.append(f"{a.raw['distance']} m")
    out = [" · ".join(bits)]
    if a.raw.get("target"):
        out.append(f"To {a.raw['target'].upper()}")
    return out


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    block = _block(spec)
    acts = activities(block)
    spec.nodes = [
        Node(
            id=a.id,
            label=a.text,
            role=a.track,
            focal=bool(a.raw.get("focal", False)),
            meta={
                "symbol": a.symbol,
                "column": a.column,
                "step": str(a.row + 1),
                **({"artifact": a.artifact} if a.artifact else {}),
            },
            index=i,
        )
        for i, a in enumerate(acts)
    ]
    ids = {a.id for a in acts}
    edges: list[Edge] = []
    for seq in lines(acts).values():
        for a, b in itertools.pairwise(seq):
            if a.column == b.column:
                edges.append(
                    Edge(id=f"flow-{a.id}-{b.id}", src=a.id, dst=b.id, kind="default", index=len(edges))
                )
    for hid, a, b in handoffs(block, acts):
        edges.append(Edge(id=f"handoff-{hid}", src=a.id, dst=b.id, index=len(edges)))
    by_art = lines(acts)
    for a in acts:
        tgt = _takeoff_target(a, by_art)
        if tgt is not None and tgt.id in ids:
            edges.append(Edge(id=f"takeoff-{a.id}-{tgt.id}", src=a.id, dst=tgt.id, index=len(edges)))
    spec.edges = edges


def _takeoff_target(a: Act, by_art: dict[str, list[Act]]) -> Act | None:
    if a.symbol != "information-take-off" or not a.raw.get("target"):
        return None
    return next((b for b in by_art.get(a.raw["target"], []) if b.row in (a.row, a.row + 1)), None)


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    block = _block(spec)
    acts = activities(block)
    cols = {c["id"] for c in block["columns"]}
    arts = {x["id"]: x for x in block["artifacts"]}
    focal = [a for a in acts if a.raw.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-procedure-chart-001",
                f"{len(focal)} focal activities; a procedure chart has one (usually the longest delay)",
                pointer=focal[1].pointer + "/focal",
                fix="keep focal on the step the figure exists to show",
            )
        )
    for i, x in enumerate(block["artifacts"]):
        if x["source"] not in cols:
            out.append(
                Finding(
                    "LR-Y-procedure-chart-002",
                    f"artifact {x['id']!r} has source {x['source']!r}, which is not a column",
                    pointer=f"/{BLOCK}/artifacts/{i}/source",
                    fix=f"use one of: {', '.join(sorted(cols))}",
                )
            )
    for a in acts:
        if a.track == PERSONNEL:
            if a.raw["role"] not in cols:
                out.append(
                    Finding(
                        "LR-Y-procedure-chart-002",
                        f"personnel role {a.raw['role']!r} is not an element column",
                        pointer=a.pointer + "/role",
                        fix=f"use one of: {', '.join(sorted(cols))}",
                    )
                )
            if a.symbol not in PERSONNEL_SYMBOLS:
                out.append(
                    Finding(
                        "LR-Y-procedure-chart-003",
                        f"{a.symbol!r} is not a personnel symbol; Figure 11.4 defines operation, "
                        "inspection and move only",
                        pointer=a.pointer + "/symbol",
                        fix="record what the person does as an operation, inspection or move",
                    )
                )
            continue
        if a.column not in cols:
            out.append(
                Finding(
                    "LR-Y-procedure-chart-002",
                    f"activity {a.id!r} is in unknown column {a.column!r}",
                    pointer=a.pointer + "/column",
                    fix=f"use one of: {', '.join(sorted(cols))}",
                )
            )
        if a.artifact not in arts:
            out.append(
                Finding(
                    "LR-Y-procedure-chart-002",
                    f"activity {a.id!r} names unknown artifact {a.artifact!r}",
                    pointer=a.pointer + "/artifact",
                    fix=f"use one of: {', '.join(arts)}",
                )
            )
    for a in acts:
        if "distance" in a.raw and a.symbol != "move":
            out.append(
                Finding(
                    "LR-Y-procedure-chart-011",
                    f"{a.id!r} records a distance but is not a move",
                    pointer=a.pointer + "/distance",
                    fix="distance goes with a move symbol",
                )
            )
        if "handoff" in a.raw and a.symbol != "move":
            out.append(
                Finding(
                    "LR-Y-procedure-chart-004",
                    f"{a.id!r} names a handoff but is not a move",
                    pointer=a.pointer + "/handoff",
                    fix="a document changes column only at a move symbol",
                )
            )
        if ("target" in a.raw) != (a.symbol == "information-take-off"):
            out.append(
                Finding(
                    "LR-Y-procedure-chart-008",
                    f"{a.id!r}: an information take-off (and only a take-off) names a target artifact",
                    pointer=a.pointer + ("/target" if "target" in a.raw else ""),
                    fix="set target on the take-off to the artifact receiving the data",
                )
            )
    if any(f.severity == "error" for f in out):
        return out
    by_art = lines(acts)
    for art, seq in by_art.items():
        if art == PERSONNEL:
            continue
        x = arts[art]
        rows = [a.row for a in seq]
        if len(set(rows)) != len(rows):
            out.append(
                Finding(
                    "LR-Y-procedure-chart-009",
                    f"artifact {art!r} has two symbols on one step",
                    pointer=seq[0].pointer,
                    fix="one symbol per document line per step; split the activity over two steps",
                )
            )
        origins = [a for a in seq if a.symbol == "origination"]
        if origins and (origins[0] is not seq[0] or len(origins) > 1):
            out.append(
                Finding(
                    "LR-Y-procedure-chart-007",
                    f"artifact {art!r}: origination is shown but is not its only first activity",
                    pointer=origins[-1].pointer + "/symbol",
                    fix="an artifact is originated once, as its first activity",
                )
            )
        if origins and origins[0].column != x["source"]:
            out.append(
                Finding(
                    "LR-Y-procedure-chart-007",
                    f"artifact {art!r} is originated in {origins[0].column!r} "
                    f"but its source is {x['source']!r}",
                    pointer=origins[0].pointer + "/column",
                    fix="originate it in its source column, or fix the source",
                )
            )
        if seq[-1].symbol != x["disposition"]:
            out.append(
                Finding(
                    "LR-Y-procedure-chart-007",
                    f"artifact {art!r} ends with {seq[-1].symbol!r} "
                    f"but its disposition is {x['disposition']!r}",
                    pointer=seq[-1].pointer + "/symbol",
                    fix="the last symbol on a document line is its disposition (file, destroy or move)",
                )
            )
        for a in seq[:-1]:
            if a.symbol == "destroy":
                out.append(
                    Finding(
                        "LR-Y-procedure-chart-007",
                        f"artifact {art!r} continues after it is destroyed",
                        pointer=a.pointer + "/symbol",
                        fix="destroy ends the document line",
                    )
                )
        for a, b in itertools.pairwise(seq):
            if a.column != b.column and a.symbol != "move":
                out.append(
                    Finding(
                        "LR-Y-procedure-chart-004",
                        f"artifact {art!r} jumps from {a.column!r} to {b.column!r} without a move",
                        pointer=a.pointer + "/symbol",
                        fix="end the activity in the sending column with a move symbol",
                    )
                )
    personnel_by_row = {a.row: a for a in acts if a.track == PERSONNEL}
    for _hid, a, _b in handoffs(block, acts):
        p = personnel_by_row.get(a.row)
        if p is None or p.symbol != "move":
            out.append(
                Finding(
                    "LR-Y-procedure-chart-005",
                    f"the handoff from {a.id!r} has no personnel move on step {a.row + 1}",
                    pointer=f"/{BLOCK}/steps/{a.row}",
                    fix="add the person carrying it, e.g. a personnel move 'Takes claim to approver'",
                )
            )
    for r, step in enumerate(block["steps"]):
        p, papers = step.get("personnel"), step.get("paperwork", [])
        if p and papers and p["role"] not in {w["column"] for w in papers}:
            out.append(
                Finding(
                    "LR-Y-procedure-chart-006",
                    f"step {r + 1}: personnel role {p['role']!r} holds none of the paperwork on that step",
                    pointer=f"/{BLOCK}/steps/{r}/personnel/role",
                    fix="the role doing the work is the column holding the document",
                )
            )
    for a in acts:
        if a.symbol != "information-take-off":
            continue
        tgt = _takeoff_target(a, by_art)
        if tgt is None:
            out.append(
                Finding(
                    "LR-Y-procedure-chart-008",
                    f"take-off {a.id!r}: artifact {a.raw['target']!r} has no activity "
                    "on this or the next step",
                    pointer=a.pointer + "/target",
                    fix="put the receiving document's activity (often its origination) "
                    "on the same or next step",
                )
            )
            continue
        prev = [b for b in by_art[tgt.artifact] if b.row < tgt.row and b.column == tgt.column]
        if prev:
            out.append(
                Finding(
                    "LR-Y-procedure-chart-008",
                    f"take-off {a.id!r} would enter {tgt.id!r} on top of its flow line",
                    pointer=a.pointer + "/target",
                    fix="point the take-off at the receiving artifact's first activity in that column",
                )
            )
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-procedure-chart-010",
                "free nodes or edges in a procedure chart",
                pointer="/edges" if spec.raw.get("edges") else "/nodes",
                fix="declare activities in procedureChart.steps; lines and handoffs follow from them",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    # One treatment: shape carries meaning, accent is the symbol's own stroke (no auto legend).
    return {
        n.id: PNode(node=n, box=Box(0, 0, S_PERS if n.role == PERSONNEL else S_PAPER, 0), treatment="backend")
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    return [], []  # the Figure 11.4 symbol key is drawn by layout


# ---------------------------------------------------------------- symbols


def symbol_style(theme: Theme, symbol: str, s: int, focal: bool) -> str:
    stroke: kit.Colour = "accent" if focal else "muted"
    fill: kit.Colour = ("accent", 0.08) if focal else "nodeFill"
    w = 1.2
    if symbol == "origination":
        return kit.box_style(theme, fill=fill, stroke=stroke, stroke_width=w, radius=0)
    if symbol == "operation":
        return kit.ellipse_style(theme, fill=fill, stroke=stroke, stroke_width=w)
    if symbol == "inspection":
        return kit.box_style(theme, fill=fill, stroke=stroke, stroke_width=w, radius=0, shape="rhombus")
    if symbol == "delay":
        return kit.box_style(theme, fill=fill, stroke=stroke, stroke_width=w, radius=0, shape="delay")
    paths: list[Path]
    closed = True
    if symbol == "move":
        paths = [
            Path.polygon(
                [
                    (0.3 * s, 0),
                    (0.7 * s, 0),
                    (0.7 * s, 0.5 * s),
                    (s, 0.5 * s),
                    (0.5 * s, s),
                    (0, 0.5 * s),
                    (0.3 * s, 0.5 * s),
                ]
            )
        ]
    elif symbol == "file":  # inverted triangle; a stencil, not `direction=south`, so ports stay put
        paths = [Path.polygon([(0, 0), (s, 0), (0.5 * s, s)])]
    elif symbol == "gap":
        paths = [Path.polygon([(0, 0), (s, 0), (0, s), (s, s)])]
    elif symbol == "information-take-off":
        closed = False
        paths = [Path().move(0.15 * s, 0).line(0.85 * s, 0.5 * s).line(0.15 * s, s)]
    elif symbol == "destroy":
        closed = False
        paths = [Path().move(0, 0).line(s, s), Path().move(s, 0).line(0, s)]
    else:  # item-change: two bars across the line
        closed = False
        paths = [Path().move(0, 0.3 * s).line(s, 0.3 * s), Path().move(0, 0.7 * s).line(s, 0.7 * s)]
    xml = stencil_xml(paths, Box(0, 0, s, s), fill=closed, stroke=True)
    return stencil_style(theme, xml, fill=fill if closed else "none", stroke=stroke, stroke_width=w)


def _edge_overrides(theme: Theme, arrow: bool) -> list[tuple[str, str]]:
    return [
        ("strokeColor", theme.c("muted")),
        ("strokeWidth", "1.2"),
        ("rounded", "1" if arrow else "0"),
        ("endArrow", "block" if arrow else "none"),
        ("endFill", "1" if arrow else "0"),
        ("endSize", "6"),
    ]


def _text(theme: Theme, size: int, colour: kit.Colour, family: str = "mono", align: str = "left") -> str:
    return kit.text_style(theme, family=family, size=size, color=colour, align=align)


# ---------------------------------------------------------------- layout


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec = page.spec
    block = _block(spec)
    acts = activities(block)
    columns = [{"id": PERSONNEL, "label": "Personnel"}, *block["columns"]]
    labels = {c["id"]: c["label"] for c in block["columns"]}
    meta = {a.id: _meta(block, a, labels) for a in acts}

    # Lanes: one per line visiting a column, in order of first appearance.
    lanes: dict[str, list[str]] = {c["id"]: [] for c in columns}
    for a in acts:
        key = a.artifact or PERSONNEL
        if key not in lanes[a.column]:
            lanes[a.column].append(key)
    lane_w: dict[tuple[str, str], int] = {}
    for col, keys in lanes.items():
        for key in keys:
            mine = [a for a in acts if a.column == col and (a.artifact or PERSONNEL) == key]
            s = S_PERS if key == PERSONNEL else S_PAPER
            text_w = max(
                max(kit.width(a.text, TEXT_PX, "sans") for a in mine),
                max(kit.width(m, META_PX, "mono") for a in mine for m in meta[a.id]),
            )
            lane_w[(col, key)] = kit.ceil4(s + TEXT_GAP + text_w + 24)
    col_w: dict[str, int] = {}
    for c in columns:
        head = kit.ceil4(kit.width(c["label"].upper(), 8, "mono", 0.14) + 2 * LANE_PAD)
        col_w[c["id"]] = max(head, 160, LANE_PAD + sum(lane_w[(c["id"], k)] for k in lanes[c["id"]]))
    total_w = GUTTER + sum(col_w.values())
    n_rows = len(block["steps"])
    used = [s for s in NAMES if any(a.symbol == s for a in acts)]
    key_rows = 1 + len(block["artifacts"])
    legend_h = 24 + 28 * -(-len(used) // 7)
    total_h = 24 + HEAD_H + n_rows * ROW + 24 + key_rows * 20 + 24 + legend_h
    if not fit and (total_w > area.w or total_h > area.h):
        raise kit.over_capacity(
            f"{n_rows} steps in {len(columns)} columns need {total_w}×{total_h}px; the content area is "
            f"{area.w:.0f}×{area.h:.0f}px",
            "use fit or print-a3-landscape, shorter comments, or split the procedure by phase",
            pointer=f"/{BLOCK}/steps",
        )
    x0 = kit.round4(area.x + (0 if fit else (area.w - total_w) / 2))
    top = kit.round4(area.y)
    col_x: dict[str, int] = {}
    x = x0 + GUTTER
    for c in columns:
        col_x[c["id"]] = x
        x += col_w[c["id"]]
    right = x
    rows_top = top + 24 + HEAD_H
    rows_bottom = rows_top + n_rows * ROW

    # Header fields (procedure, date, analyst, charted time).
    fields = [block["procedure"].upper()]
    if block.get("charted"):
        fields.append(f"charted {block['charted']}")
    if block.get("analyst"):
        fields.append(f"analyst {block['analyst']}")
    timed = [int(a.raw["minutes"]) for a in acts if "minutes" in a.raw]
    if timed:
        fields.append(f"charted time {minutes_text(sum(timed))}")
    header = " · ".join(fields)
    hw = kit.ceil4(kit.width(header, META_PX, "mono") + 8)
    page.extras.append(
        ExtraCell(
            "header-fields",
            "header",
            Box(right - hw, top, hw, 16),
            label=header,
            style=_text(theme, META_PX, "muted", align="right"),
            user={"dd-proc-header": "1"},
        )
    )

    # Column bands, labels, header rule, step numbers.
    for i, c in enumerate(columns):
        cx0 = col_x[c["id"]]
        band = Box(cx0, top + 24, col_w[c["id"]], HEAD_H + n_rows * ROW)
        page.extras.append(
            ExtraCell(
                f"col-{c['id']}",
                "column",
                band,
                style=kit.box_style(
                    theme,
                    fill=("ink", 0.03) if i % 2 == 0 else "none",
                    stroke="none",
                    radius=0,
                ),
                z="back",
                user={
                    "dd-proc-column": "personnel" if c["id"] == PERSONNEL else "element",
                    "dd-proc-column-id": c["id"],
                },
            )
        )
        if i:
            page.extras.append(
                ExtraCell(
                    f"col-{c['id']}-rule",
                    "column-rule",
                    Box(cx0 - 4, top + 24, 8, HEAD_H + n_rows * ROW),
                    style=styles.render(
                        "line",
                        [
                            ("html", "1"),
                            ("strokeColor", theme.c("ink", 0.12)),
                            ("strokeWidth", "0.8"),
                            ("direction", "south"),
                        ],
                    ),
                    z="back",
                )
            )
        page.extras.append(
            ExtraCell(
                f"col-{c['id']}-label",
                "column-label",
                Box(cx0 + LANE_PAD, top + 24 + 16, col_w[c["id"]] - LANE_PAD - 8, 16),
                label=kit.tracked(c["label"].upper(), 0.14),
                html=True,
                style=_text(theme, 8, "muted"),
            )
        )
    page.extras.append(
        ExtraCell(
            "header-rule",
            "rule",
            Box(x0, rows_top - 4, right - x0, 8),
            style=kit.line_style(theme, ("ink", 0.12), 0.8),
            z="back",
        )
    )
    for r in range(n_rows):
        page.extras.append(
            ExtraCell(
                f"step-{r + 1}",
                "step-number",
                Box(x0, rows_top + r * ROW + 28, GUTTER - 16, 16),
                label=f"{r + 1:02d}",
                style=_text(theme, META_PX, "muted"),
            )
        )

    # Symbols with their comment and meta.
    lane_x: dict[tuple[str, str], int] = {}
    for col, keys in lanes.items():
        lx = col_x[col] + LANE_PAD
        for key in keys:
            lane_x[(col, key)] = lx
            lx += lane_w[(col, key)]
    for a in acts:
        s = S_PERS if a.track == PERSONNEL else S_PAPER
        cy = rows_top + a.row * ROW + ROW // 2
        lx = lane_x[(a.column, a.artifact or PERSONNEL)]
        pn = page.nodes[a.id]
        pn.box = Box(lx, cy - s // 2, s, s)
        focal = bool(a.raw.get("focal"))
        pn.style = symbol_style(theme, a.symbol, s, focal)
        pn.label = ""
        tw = lane_w[(a.column, a.artifact or PERSONNEL)] - s - TEXT_GAP - 8
        page.extras.append(
            ExtraCell(
                f"{a.id}-comment",
                "comment",
                Box(s + TEXT_GAP, s // 2 - 16, tw, 16),
                label=a.text,
                parent=a.id,
                style=_text(theme, TEXT_PX, "ink", family="sans"),
                user={"dd-proc-label": "comment"},
            )
        )
        m = meta[a.id]
        page.extras.append(
            ExtraCell(
                f"{a.id}-meta",
                "meta",
                Box(s + TEXT_GAP, s // 2, tw, 16 if len(m) == 1 else 28),
                label=m[0] if len(m) == 1 else kit.text_html(m, line_height=1.4),
                html=len(m) > 1,
                parent=a.id,
                style=kit.text_style(
                    theme,
                    family="mono",
                    size=META_PX,
                    color="accent" if focal else "muted",
                    align="left",
                    valign="top",
                ),
                user={"dd-proc-label": "meta"},
            )
        )

    # Connectors.
    nodes = page.nodes
    hand = {(a.id, b.id): hid for hid, a, b in handoffs(block, acts)}
    for pe in page.edges:
        s_box, d_box = nodes[pe.edge.src].box, nodes[pe.edge.dst].box
        eid = pe.edge.id
        if eid.startswith("flow-"):
            _route_v(pe, s_box, d_box)
            pe.style_overrides = _edge_overrides(theme, False)
        elif eid.startswith("handoff-"):
            yh = float(rows_top + (_row(s_box, rows_top) + 1) * ROW)
            pe.src_port = Port("bottom", s_box.cx, s_box.bottom, 0.5, 1.0)
            pe.dst_port = Port("top", d_box.cx, d_box.y, 0.5, 0.0)
            pe.path = [(s_box.cx, s_box.bottom), (s_box.cx, yh), (d_box.cx, yh), (d_box.cx, d_box.y)]
            pe.style_overrides = _edge_overrides(theme, True)
            hid = hand[(pe.edge.src, pe.edge.dst)]
            src_col = nodes[pe.edge.src].node.meta["column"]
            dst_col = nodes[pe.edge.dst].node.meta["column"]
            hlabel = f"{hid.upper()} {labels[src_col]} → {labels[dst_col]}"
            lw = kit.ceil4(kit.width(hlabel, META_PX, "mono") + 8)
            span = abs(d_box.cx - s_box.cx)
            if lw + 24 > span:
                raise kit.over_capacity(
                    f"handoff label {hlabel!r} needs {lw + 24}px; the handoff spans {span:.0f}px",
                    "use shorter column labels or handoff ids",
                    pointer=f"/{BLOCK}/columns",
                )
            lx = kit.round4(d_box.cx - 12 - lw) if d_box.cx > s_box.cx else kit.round4(d_box.cx + 12)
            page.extras.append(
                ExtraCell(
                    f"{eid}-label",
                    "handoff-label",
                    Box(lx, yh - 20, lw, 12),
                    label=hlabel,
                    style=kit.text_style(
                        theme,
                        family="mono",
                        size=META_PX,
                        color="muted",
                        extra=[("labelBackgroundColor", theme.c("paper"))],
                    ),
                    user={"dd-proc-label-for": f"handoff-{hid}"},
                )
            )
        else:  # take-off: right tip, up above the row's text, across, down into the target
            ty = float(rows_top + _row(s_box, rows_top) * ROW + 12)
            stub = s_box.right + 6
            pe.src_port = Port("right", s_box.right, s_box.cy, 1.0, 0.5)
            pe.dst_port = Port("top", d_box.cx, d_box.y, 0.5, 0.0)
            pe.path = [
                (s_box.right, s_box.cy),
                (stub, s_box.cy),
                (stub, ty),
                (d_box.cx, ty),
                (d_box.cx, d_box.y),
            ]
            pe.style_overrides = _edge_overrides(theme, True)
    page.prerouted = True

    # Artifact key.
    y = rows_bottom + 24
    page.extras.append(
        ExtraCell(
            "artifacts-title",
            "eyebrow",
            Box(x0, y, 240, 12),
            label=kit.tracked("ARTIFACTS", 0.14),
            html=True,
            style=_text(theme, 8, "muted"),
        )
    )
    for i, x_ in enumerate(block["artifacts"]):
        copies = int(x_.get("copies", 1))
        line = (
            f"{x_['id'].upper()} {x_['title']} · {copies} cop{'y' if copies == 1 else 'ies'} · "
            f"source {labels.get(x_['source'], x_['source']).lower()} · {DISPOSITION_WORD[x_['disposition']]}"
        )
        page.extras.append(
            ExtraCell(
                f"artifact-{x_['id']}",
                "artifact-key",
                Box(x0, y + 16 + i * 20, max(240, kit.ceil4(kit.width(line, 11, "mono") + 8)), 16),
                label=line,
                style=_text(theme, 11, "ink"),
                user={"dd-proc-kind": "artifact", "dd-block-id": x_["id"]},
            )
        )

    # Symbol key (every symbol used; a diamond is an inspection, never a decision).
    y = rows_bottom + 24 + key_rows * 20 + 16
    page.extras.append(
        ExtraCell(
            "legend-rule",
            "rule",
            Box(x0, y - 4, right - x0, 8),
            style=kit.line_style(theme, ("ink", 0.12), 0.8),
            z="back",
        )
    )
    page.extras.append(
        ExtraCell(
            "symbol-key-title",
            "eyebrow",
            Box(x0, y + 8, 320, 12),
            label=kit.tracked("LEGEND · AFMAN 38-102 FIG. 11.4", 0.14),
            html=True,
            style=_text(theme, 8, "muted"),
        )
    )
    note = "diamond = inspection, never a decision"
    nw = kit.ceil4(kit.width(note, META_PX, "mono") + 8)
    page.extras.append(
        ExtraCell(
            "symbol-key-note",
            "note",
            Box(right - nw, y + 8, nw, 12),
            label=note,
            style=_text(theme, META_PX, "muted", align="right"),
        )
    )
    pitch = max(160, (right - x0) // 7 // 4 * 4)
    for i, sym in enumerate(used):
        kx = x0 + (i % 7) * pitch
        ky = y + 32 + (i // 7) * 28
        page.extras.append(
            ExtraCell(
                f"key-{sym}",
                "symbol-key",
                Box(kx, ky, S_PAPER, S_PAPER),
                style=symbol_style(theme, sym, S_PAPER, False),
                user={"dd-proc-legend": sym},
            )
        )
        page.extras.append(
            ExtraCell(
                f"key-{sym}-label",
                "symbol-key-label",
                Box(kx + S_PAPER + 12, ky, pitch - S_PAPER - 20, 16),
                label=NAMES[sym],
                style=_text(theme, TEXT_PX, "ink", family="sans"),
            )
        )


def _row(b: Box, rows_top: int) -> int:
    return int((b.cy - rows_top) // ROW)


def _route_v(pe: PEdge, s: Box, d: Box) -> None:
    pe.src_port = Port("bottom", s.cx, s.bottom, 0.5, 1.0)
    pe.dst_port = Port("top", d.cx, d.y, 0.5, 0.0)
    pe.path = [(s.cx, s.bottom), (d.cx, d.y)]


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    acts = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-role") in (PERSONNEL, "paperwork") and c.attrs.get("dd-deco") != "1"
    ]
    focal = [c for c in acts if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(
            Finding("LR-Y-procedure-chart-001", f"{len(focal)} focal activities; one", cell=focal[1].id)
        )
    for c in page.cells.values():
        if c.attrs.get("dd-proc-legend") and "decision" in c.attrs["dd-proc-legend"]:
            out.append(Finding("LR-Y-procedure-chart-012", "the symbol key names a decision", cell=c.id))
    return out
