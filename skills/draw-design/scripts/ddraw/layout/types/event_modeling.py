"""Event modeling: commands → events → read models across ordered stages (PRD §12.4 #29).

Spec block `eventModeling.stages[]`: each stage has exactly one command, one event and one read
model, placed in three fixed lanes. Each element is a node (`dd-role` = command | event |
read-model, `dd-meta-stage` / `dd-meta-ref` carry the contract). The `emits` (command → event)
and `projects` (event → read model) links are real edges, routed straight down the column; a link
the source does not establish is drawn as a labelled gap, never as a line.
"""

from __future__ import annotations

import re
from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, Legend, Page, PNode
from ddraw.layout import kit
from ddraw.layout.types import _stagegrid as sg
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec

BLOCK = "eventModeling"
SLUG = "event-modeling"
KINDS = ("command", "event", "readModel")
ROLE = {"command": "command", "event": "event", "readModel": "read-model"}
LANE = {"command": "COMMAND", "event": "EVENT", "readModel": "READ MODEL"}
REF = {"command": "CMD", "event": "EVT", "readModel": "VIEW"}
TREATMENT = {"command": "input", "event": "backend", "readModel": "store"}
LINKS = (("emits", "command", "event"), ("projects", "event", "readModel"))
STROKE: dict[str, kit.Colour] = {"command": "link", "event": "ink", "readModel": ("ink", 0.30)}
REF_COLOUR: dict[str, kit.Colour] = {"command": "link", "event": "muted", "readModel": "muted"}
MAX_STAGES = 6
COL_CAP = 288
GUTTER = 24
HEAD_H = 32  # header text 20 + rule
LANE_TOP = 48
CARD_H = 64
LANE_GAP = 48
PAD = 16
_FIX = "shorten the text or use doc-wide or fit"
PAST = {
    "done", "sent", "paid", "made", "built", "held", "set", "put", "won", "lost", "read", "run",
    "begun", "began", "sold", "bought", "left", "met", "kept", "found", "told", "spent", "cut",
    "shut", "quit", "split", "upheld", "withdrawn", "drawn", "chosen", "frozen", "broken",
}  # fmt: skip


def _stages(spec: Spec) -> list[dict[str, Any]]:
    return list(sg.block(spec, BLOCK)["stages"])


def _el(stage: dict[str, Any], kind: str) -> dict[str, Any]:
    el: dict[str, Any] = stage[kind]
    return el


def el_id(stage: dict[str, Any], kind: str) -> str:
    return str(_el(stage, kind).get("id") or f"{stage['id']}-{ROLE[kind]}")


def _ref(stage: dict[str, Any], kind: str, i: int) -> str:
    return str(_el(stage, kind).get("ref") or f"{REF[kind]}-{i + 1:02d}")


def _words(label: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", label)]


def looks_past(label: str) -> bool:
    """Heuristic: an event names a fact, so some word reads as past tense (Placed, Sent, Taken)."""
    return any(w.endswith(("ed", "en", "wn")) or w in PAST for w in _words(label))


def prepare(spec: Spec) -> None:
    nodes: list[Node] = []
    edges: list[Edge] = []
    for i, s in enumerate(_stages(spec)):
        for kind in KINDS:
            nodes.append(
                Node(
                    id=el_id(s, kind),
                    label=_el(s, kind)["label"],
                    sublabel=_ref(s, kind, i),
                    role=ROLE[kind],
                    focal=kind == "event" and bool(s.get("focal")),
                    meta={"stage": s["id"], "ref": _ref(s, kind, i), "order": str(i + 1)},
                    index=len(nodes),
                )
            )
        for rel, a, b in LINKS:
            if s.get(rel, True) is True:
                edges.append(
                    Edge(
                        id=f"{s['id']}-{rel}",
                        src=el_id(s, a),
                        dst=el_id(s, b),
                        label=rel.upper(),
                        from_side="bottom",
                        to_side="top",
                        index=len(edges),
                    )
                )
    spec.nodes, spec.edges = nodes, edges


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    stages = _stages(spec)
    ptr = f"/{BLOCK}/stages"
    if len(stages) > MAX_STAGES:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-001",
                f"{len(stages)} stages; an overview holds at most {MAX_STAGES}",
                pointer=ptr,
                fix="split the scenario into an overview and detail views",
            )
        )
    focal = [i for i, s in enumerate(stages) if s.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-002",
                f"{len(focal)} focal stages; at most one",
                pointer=f"{ptr}/{focal[1]}/focal",
                fix="keep accent on the one stage the figure exists to show",
            )
        )
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-003",
                "event modeling draws its nodes and links from eventModeling.stages; "
                "free nodes and edges are refused",
                pointer="/edges" if spec.raw.get("edges") else "/nodes",
                fix="set emits / projects on the stage; use false for a link the source does not establish",
            )
        )
    for i, s in enumerate(stages):
        ev = _el(s, "event")["label"]
        if not looks_past(ev):
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-004",
                    f"event {ev!r} does not read as a past-tense fact",
                    pointer=f"{ptr}/{i}/event/label",
                    severity="warn",
                    fix="name events as facts that happened (OrderPlaced), commands as imperatives",
                )
            )
        if _el(s, "readModel")["label"].strip().lower() == ev.strip().lower():
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-005",
                    f"read model {ev!r} repeats the event; a read model is a view, not another event",
                    pointer=f"{ptr}/{i}/readModel/label",
                    severity="warn",
                )
            )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    kind_of = {v: k for k, v in ROLE.items()}
    return {
        n.id: PNode(
            node=n,
            box=Box(0, 0, COL_CAP, CARD_H),
            treatment="focal" if n.focal else TREATMENT[kind_of[n.role]],
        )
        for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    return sg.page_legend(page, _legend(page))


def _legend(page: Page) -> list[sg.LegendEntry]:
    if not page.spec.legend:
        return []
    out = [
        sg.LegendEntry("COMMAND (INTENT)", "head:command", "input"),
        sg.LegendEntry("EVENT (FACT)", "head:event", "backend"),
        sg.LegendEntry("READ MODEL (VIEW)", "head:read-model", "store"),
    ]
    if any(pn.node.focal for pn in page.nodes.values()):
        out.append(sg.LegendEntry("FOCAL EVENT", "head:focal-event", "focal"))
    return out


def layout(page: Page, area: Box, fit: bool) -> None:
    spec = page.spec
    blk = sg.block(spec, BLOCK)
    stages = _stages(spec)
    n = len(stages)
    x0, col_w, xs = sg.columns(area, n, COL_CAP, GUTTER, fit)
    if col_w < 136:
        raise kit.over_capacity(
            f"{n} stages leave {col_w:.0f}px per column; a stage needs at least 136px",
            "use doc-wide or fit, or fewer stages",
            pointer=f"/{BLOCK}/stages",
        )
    sub_px = int(page.ramp["sublabel"])
    for i, s in enumerate(stages):
        p = f"/{BLOCK}/stages/{i}"
        head = f"{i + 1:02d} {s['label'].upper()}"
        sg.need(col_w, sg.name_w(page, head), f"stage label {s['label']!r}", _FIX, f"{p}/label")
        for kind in KINDS:
            el = _el(s, kind)
            want = max(sg.name_w(page, el["label"]), kit.width(_ref(s, kind, i), sub_px, "mono"))
            sg.need(col_w - 2 * PAD, want, f"{ROLE[kind]} {el['label']!r}", _FIX, f"{p}/{kind}/label")

    top = area.y
    lane_y = {kind: top + LANE_TOP + k * (CARD_H + LANE_GAP) for k, kind in enumerate(KINDS)}
    bottom = lane_y["readModel"] + CARD_H
    note = str(blk.get("note", ""))
    note_y = bottom + 24
    if note:
        bottom = note_y + 16
    if not fit and bottom > area.bottom:
        raise kit.over_capacity(
            f"the model needs {bottom - area.y:.0f}px; the content area is {area.h:.0f}px tall",
            "use a taller preset (doc-wide, slide-16x9) or fit",
        )
    grid_x1 = xs[-1] + col_w

    for kind in KINDS:
        sg.row_label(page, f"lane-{ROLE[kind]}", LANE[kind], x0, lane_y[kind], CARD_H)

    for i, s in enumerate(stages):
        focal = bool(s.get("focal"))
        sg.text(
            page,
            f"stage-{i + 1}",
            "stage",
            Box(xs[i], top, col_w, 20),
            f"{i + 1:02d} {s['label'].upper()}",
            size=int(page.ramp["node"]),
            color="accent" if focal else "muted",
            align="left",
            bold=True,
            user={"dd-stage": s["id"], "dd-stage-order": str(i + 1)},
        )
        sg.hline(
            page,
            f"stage-{i + 1}-rule",
            "stage-rule",
            xs[i],
            xs[i] + col_w,
            top + 28,
            "accent" if focal else ("ink", 0.20),
            2.0,
            user={"dd-stage": s["id"], **({"dd-accent": "1"} if focal else {})},
        )
        for kind in KINDS:
            el = _el(s, kind)
            pn = page.nodes[el_id(s, kind)]
            pn.box = Box(xs[i], lane_y[kind], col_w, CARD_H)
            stroke, ref_colour = STROKE[kind], REF_COLOUR[kind]
            if pn.node.focal:
                stroke = ref_colour = "accent"
            pn.style = sg.card_style(
                page, fill="nodeFill", stroke=stroke, stroke_width=1.2, align="left", pad=PAD
            )
            pn.label = sg.card_html(page, el["label"], _ref(s, kind, i), sub_color=ref_colour, sub_first=True)
        for rel, a, _b in LINKS:
            if s.get(rel, True) is True:
                continue
            gap_top = lane_y[a] + CARD_H
            sg.text(
                page,
                f"{s['id']}-{rel}-unknown",
                "unknown-link",
                Box(xs[i], gap_top + (LANE_GAP - 16) / 2, col_w, 16),
                f"{rel}: link unknown",
                family="mono",
                size=8,
                color="muted",
                track=0.14,
                user={"dd-event-rel": rel, "dd-stage": s["id"]},
            )

    if note:
        sg.hline(page, "note-rule", "note-rule", x0, grid_x1, note_y - 12, ("ink", 0.12), 0.8)
        sg.text(
            page,
            "note",
            "note",
            Box(x0, note_y, grid_x1 - x0, 16),
            note,
            family="mono",
            size=8,
            color="muted",
            align="left",
            track=0.14,
        )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    """Each link joins two elements of the same stage, command → event or event → read model."""
    out: list[Finding] = []
    nodes = {c.id: c for c in page.cells.values() if c.attrs.get("dd-meta-stage") and c.vertex}
    allowed = {("command", "event"), ("event", "read-model")}
    for c in page.cells.values():
        if not c.edge or c.attrs.get("dd-deco") == "1":
            continue
        a, b = nodes.get(c.source), nodes.get(c.target)
        if a is None or b is None:
            continue
        if (a.role, b.role) not in allowed or a.attrs.get("dd-meta-stage") != b.attrs.get("dd-meta-stage"):
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-006",
                    f"link {a.role} → {b.role} across stages or roles; links are emits (command → event) "
                    "or projects (event → read model) within one stage",
                    cell=c.id,
                    fix="rebuild from the spec",
                )
            )
    focal = [c for c in nodes.values() if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(Finding(f"LR-Y-{SLUG}-002", f"{len(focal)} focal events; at most one", cell=focal[1].id))
    return out
