"""Data flow: a role-scoped data pipeline with typed payloads (PRD §12.4 #25, type-data-flow.md).

Spec block `dataFlow.lanes[]` (roles, top to bottom, ≤ 4), `dataFlow.steps[]` (pipeline stages,
left to right, ≤ 6), `dataFlow.nodes[]` (one card per (lane, step) cell that has work) and
`dataFlow.flows[]`. Each card shows the role chip (the lane key), title, `sub` and `tool` lines and
the payload chips: input bottom-left, output bottom-right. Exactly one flow is the focal cross-role
handoff: accent and the only labelled arrow. Flows are routed here: exit right, one bend, enter the
top or bottom of a card in another lane (or its left side in the same lane); a flow between two
lanes in the same step drops straight down (or up).

Semantic patterns drawn by this type (spec `pattern`):

* `fan-in-queue`: one card carries `capacity` and a `queue` (slots + depth): slot marks in its top
  row, the capacity under it; ≥ 2 sources flow in, an admitted and a `defer` outcome flow out.
* `unstructured-to-artifact`: a source card carries `excerpt` lines (statements and `Q:`
  clarifying questions), the artifact card carries `fields` (name / value, missing = unknown) with
  provenance markers (`from` = excerpt line), and the focal card is the one transformation.

The lane grid, step header, lane labels and the chip hint are decoration cells.
"""

from __future__ import annotations

from typing import Any

from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PEdge, PNode, Point, Port
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.route import router
from ddraw.spec.model import Edge, Node, Spec

BLOCK = "dataFlow"
NODE_H = 84
NODE_W_MIN = 136
LANE_PAD = 12  # lane edge → card
HEADER_H = 48  # step chip + step label above the lanes
CHIP_W, CHIP_H = 40, 20  # step number pill
GAP_MIN, GAP_MAX = 24, 56  # between step columns
GUTTER = 16  # label column → first step, last step → right edge
LABEL_COL_MIN = 112
HINT_H = 20  # chip hint line under the lane grid
SUB_PX = 9
QUOTE_PX = 12
ROW = 16  # excerpt / field row pitch
SLOT_W, SLOT_PITCH = 8, 12  # queue slot marks
# Payload chips: format of the data entering (left) and leaving (right) a card, on the theme's
# categorical series (same codes and colours as process).
DATA = {
    "LS": (0, "LS · STREAM"),
    "DB": (1, "DB · DATASET"),
    "TB": (2, "TB · TABLE"),
    "FL": (3, "FL · FILE / REPORT"),
    "WB": (4, "WB · WEB / PUBLIC"),
}
KIND = {"handoff": "default", "trigger": "async", "publish": "link", "defer": "return"}
EDGE_LABELS = {
    "accent": "FOCAL HANDOFF",
    "default": "HANDOFF",
    "link": "PUBLISHED",
    "async": "TRIGGER",
    "return": "DEFERRED",
}
PATTERNS = ("fan-in-queue", "unstructured-to-artifact")


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _index(items: list[dict[str, Any]]) -> dict[str, int]:
    return {x["id"]: i for i, x in enumerate(items)}


def prepare(spec: Spec) -> None:
    b = _block(spec)
    spec.nodes = [
        Node(
            id=x["id"],
            label=x["title"],
            sublabel=x.get("sub", ""),
            role="step",
            focal=bool(x.get("focal", False)),
            index=i,
        )
        for i, x in enumerate(b["nodes"])
    ]
    spec.edges = [
        Edge(
            id=f"flow-{i + 1}",
            src=f["from"],
            dst=f["to"],
            label=f.get("label", ""),
            kind="accent" if f.get("focal") else KIND[f.get("kind", "handoff")],
            index=i,
        )
        for i, f in enumerate(b.get("flows", []))
    ]


def _cell(b: dict[str, Any]) -> dict[str, tuple[int, int]]:
    """Node id → (lane index, step index), for nodes whose lane and step exist."""
    lanes, steps = _index(b["lanes"]), _index(b["steps"])
    return {
        x["id"]: (lanes[x["lane"]], steps[x["step"]])
        for x in b["nodes"]
        if x["lane"] in lanes and x["step"] in steps
    }


def _excerpt_lines(b: dict[str, Any]) -> list[str]:
    """Every excerpt line, numbered across cards in node order (provenance `from` is 1-based)."""
    return [line for x in b["nodes"] for line in x.get("excerpt", [])]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    b = _block(spec)
    nodes = b["nodes"]
    by_id = {x["id"]: x for x in nodes}
    focal = [i for i, x in enumerate(nodes) if x.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-data-flow-001",
                f"{len(focal)} focal nodes; a data flow has exactly one",
                pointer=f"/{BLOCK}/nodes",
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the node that receives the focal cross-role handoff with focal: true",
            )
        )
    focal_steps = [i for i, s in enumerate(b["steps"]) if s.get("focal")]
    if len(focal_steps) > 1:
        out.append(
            Finding(
                "LR-Y-data-flow-002",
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
                        "LR-Y-data-flow-003",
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
                        "LR-Y-data-flow-003",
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
                    "LR-Y-data-flow-004",
                    f"{x['id']!r} and {taken[c]!r} share lane {x['lane']!r} at step {x['step']!r}",
                    pointer=f"/{BLOCK}/nodes/{i}/step",
                    fix="one card per role and step; move one to another step",
                )
            )
        taken[c] = x["id"]
    for k, lane in enumerate(b["lanes"]):
        if not any(c[0] == k for c in cell.values()):
            out.append(
                Finding(
                    "LR-Y-data-flow-009",
                    f"lane {lane['id']!r} has no node",
                    pointer=f"/{BLOCK}/lanes/{k}",
                    severity="warn",
                    fix="remove the role or give it its step",
                )
            )
    out += _check_flows(b, cell, by_id, spec.pattern)
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-data-flow-008",
                    f"data-flow draws from dataFlow.lanes / steps / nodes / flows; top-level {key} "
                    "is not used",
                    pointer=f"/{key}",
                    fix=f"remove {key}",
                )
            )
    out += _check_cards(b)
    if spec.pattern:
        out += _check_pattern(spec.pattern, b)
    return out


def _check_flows(
    b: dict[str, Any], cell: dict[str, tuple[int, int]], by_id: dict[str, dict[str, Any]], pattern: str
) -> list[Finding]:
    out: list[Finding] = []
    flows = b.get("flows", [])
    occupied = {c: nid for nid, c in cell.items()}
    focal_flows = [i for i, f in enumerate(flows) if f.get("focal")]
    gated = pattern == "fan-in-queue"  # the bottleneck carries the accent; its sources are peers
    if len(focal_flows) > 1 or (not focal_flows and not gated):
        out.append(
            Finding(
                "LR-Y-data-flow-007",
                f"{len(focal_flows)} focal flows; a data flow has exactly one focal handoff",
                pointer=f"/{BLOCK}/flows",
                severity="error" if len(focal_flows) > 1 else "warn",
                fix="mark the cross-role handoff into the focal node with focal: true and a short "
                "payload label",
            )
        )
    focal_node = next((x["id"] for x in b["nodes"] if x.get("focal")), "")
    for i, f in enumerate(flows):
        ptr = f"/{BLOCK}/flows/{i}"
        if f.get("focal"):
            if not f.get("label"):
                out.append(
                    Finding(
                        "LR-Y-data-flow-007",
                        f"focal flow {f['from']} → {f['to']} has no label",
                        pointer=ptr,
                        fix="label the focal handoff with its payload (e.g. raw table)",
                    )
                )
            if focal_node and f["to"] != focal_node:
                out.append(
                    Finding(
                        "LR-Y-data-flow-007",
                        f"focal flow {f['from']} → {f['to']} does not enter the focal node {focal_node!r}",
                        pointer=f"{ptr}/to",
                        fix="the focal handoff is the flow into the focal node",
                    )
                )
            if f.get("kind", "handoff") != "handoff":
                out.append(
                    Finding(
                        "LR-Y-data-flow-007",
                        f"focal flow {f['from']} → {f['to']} is a {f['kind']}; the focal handoff "
                        "carries data",
                        pointer=f"{ptr}/kind",
                        fix="remove kind (or use handoff) on the focal flow",
                    )
                )
        elif f.get("label"):
            out.append(
                Finding(
                    "LR-Y-data-flow-007",
                    f"flow {f['from']} → {f['to']} is labelled; only the focal handoff is",
                    pointer=f"{ptr}/label",
                    fix="remove the label; the payload chips already say what moves",
                )
            )
        src, dst = cell.get(f["from"]), cell.get(f["to"])
        if src is None or dst is None:
            continue  # unknown endpoints are SPEC-023 (edges are built from flows)
        (ls, ss), (ld, sd) = src, dst
        if f.get("focal") and ls == ld:
            out.append(
                Finding(
                    "LR-Y-data-flow-007",
                    f"focal flow {f['from']} → {f['to']} stays in one lane",
                    pointer=ptr,
                    severity="warn",
                    fix="the focal handoff crosses roles; pick the flow where the data changes hands",
                )
            )
        if sd < ss or (sd == ss and ls == ld):
            out.append(
                Finding(
                    "LR-Y-data-flow-005",
                    f"flow {f['from']} → {f['to']} does not move to a later step",
                    pointer=ptr,
                    fix="flows run left to right (or straight down / up within one step); "
                    "put the target in a later step",
                )
            )
            continue
        lo, hi = sorted((ls, ld))
        if sd == ss:
            blocked = [occupied[(k, sd)] for k in range(lo + 1, hi) if (k, sd) in occupied]
        elif ls == ld:
            blocked = [occupied[(ls, s)] for s in range(ss + 1, sd) if (ls, s) in occupied]
        else:
            blocked = [occupied[(ls, s)] for s in range(ss + 1, sd + 1) if (ls, s) in occupied]
            blocked += [occupied[(k, sd)] for k in range(lo + 1, hi) if (k, sd) in occupied]
        if blocked:
            out.append(
                Finding(
                    "LR-Y-data-flow-006",
                    f"flow {f['from']} → {f['to']} would run through {blocked[0]!r}",
                    pointer=ptr,
                    fix="swap step assignments so the single-bend route is clear, or split the diagram",
                )
            )
        kind = "focal" if f.get("focal") else f.get("kind", "handoff")
        a, z = by_id.get(f["from"], {}), by_id.get(f["to"], {})
        if kind != "trigger" and "out" in a and "in" in z and a["out"] != z["in"]:
            out.append(
                Finding(
                    "LR-Y-data-flow-010",
                    f"{f['from']} emits {a['out']} but {f['to']} receives {z['in']}",
                    pointer=ptr,
                    severity="warn",
                    fix="a handoff carries one payload: make the chips agree, or mark a governance "
                    "flow kind: trigger",
                )
            )
    return out


def _check_cards(b: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    lines = len(_excerpt_lines(b))
    for i, x in enumerate(b["nodes"]):
        q = x.get("queue")
        if q and q["depth"] > q["slots"]:
            out.append(
                Finding(
                    "LR-Y-data-flow-014",
                    f"queue depth {q['depth']} exceeds its {q['slots']} slots",
                    pointer=f"/{BLOCK}/nodes/{i}/queue/depth",
                    fix="depth counts filled slots: 0 … slots",
                )
            )
        for j, fld in enumerate(x.get("fields", [])):
            if "from" in fld and fld["from"] > lines:
                out.append(
                    Finding(
                        "LR-Y-data-flow-015",
                        f"field {fld['name']!r} cites excerpt line {fld['from']}; there are {lines}",
                        pointer=f"/{BLOCK}/nodes/{i}/fields/{j}/from",
                        fix="from is the 1-based number of an excerpt line (counted across cards)",
                    )
                )
        if "excerpt" in x and "fields" in x:
            out.append(
                Finding(
                    "LR-Y-data-flow-015",
                    f"{x['id']!r} has both excerpt and fields; the source and the artifact are two cards",
                    pointer=f"/{BLOCK}/nodes/{i}",
                    fix="put the excerpt on the source card and the fields on the artifact card",
                )
            )
    return out


def _pattern_finding(code: str, message: str, pointer: str, fix: str) -> Finding:
    return Finding(code, message, pointer=pointer, fix=fix)


def _check_pattern(pattern: str, b: dict[str, Any]) -> list[Finding]:
    if pattern not in PATTERNS:
        return [
            Finding(
                "LR-Y-data-flow-011",
                f"pattern {pattern!r} is not drawn by data-flow",
                pointer="/pattern",
                fix=f"data-flow draws {' and '.join(PATTERNS)}; use the pattern's nearest type",
            )
        ]
    nodes, flows = b["nodes"], b.get("flows", [])
    if pattern == "fan-in-queue":
        return _check_fan_in(nodes, flows)
    return _check_artifact(b, nodes, flows)


def _check_fan_in(nodes: list[dict[str, Any]], flows: list[dict[str, Any]]) -> list[Finding]:
    code = "LR-Y-data-flow-012"
    out: list[Finding] = []
    if len(nodes) > 9:
        out.append(
            _pattern_finding(
                code,
                f"{len(nodes)} nodes; fan-in-queue allows 9",
                f"/{BLOCK}/nodes",
                "aggregate excess sources as one named cohort",
            )
        )
    gates = [(i, x) for i, x in enumerate(nodes) if "capacity" in x]
    if len(gates) != 1:
        out.append(
            _pattern_finding(
                code,
                f"{len(gates)} nodes with capacity; fan-in-queue has exactly one bottleneck",
                f"/{BLOCK}/nodes",
                "give the one constrained service a capacity (e.g. 8/hour) and a queue",
            )
        )
        return out
    i, gate = gates[0]
    gid = gate["id"]
    if "queue" not in gate:
        out.append(
            _pattern_finding(
                code,
                f"bottleneck {gid!r} has no queue",
                f"/{BLOCK}/nodes/{i}",
                'add queue: {"slots": 5, "depth": 3} (visible slots and count)',
            )
        )
    sources = {f["from"] for f in flows if f["to"] == gid}
    if not 2 <= len(sources) <= 5:
        out.append(
            _pattern_finding(
                code,
                f"{len(sources)} sources flow into {gid!r}; fan-in-queue needs 2–5",
                f"/{BLOCK}/flows",
                "draw each producer's flow into the bottleneck; aggregate beyond five",
            )
        )
    outs = [f for f in flows if f["from"] == gid]
    deferred = [f for f in outs if f.get("kind") == "defer"]
    admitted = [f for f in outs if f.get("kind") != "defer"]
    if len(deferred) != 1 or len(admitted) != 1:
        out.append(
            _pattern_finding(
                code,
                f"{gid!r} has {len(admitted)} admitted and {len(deferred)} deferred outcomes; "
                "fan-in-queue has one of each",
                f"/{BLOCK}/flows",
                "one flow out to the admitted path and one with kind: defer",
            )
        )
    return out


def _check_artifact(
    b: dict[str, Any], nodes: list[dict[str, Any]], flows: list[dict[str, Any]]
) -> list[Finding]:
    code = "LR-Y-data-flow-013"
    out: list[Finding] = []
    lines = _excerpt_lines(b)
    sources = [x["id"] for x in nodes if x.get("excerpt")]
    artifacts = [x for x in nodes if x.get("fields")]
    if not sources:
        out.append(
            _pattern_finding(
                code,
                "no source excerpt",
                f"/{BLOCK}/nodes",
                "give the source card excerpt lines: a statement or two and a Q: clarifying question",
            )
        )
    elif len(lines) > 4:
        out.append(
            _pattern_finding(
                code,
                f"{len(lines)} excerpt lines; unstructured-to-artifact shows at most 4 exchanges",
                f"/{BLOCK}/nodes",
                "show representative content, not a transcript",
            )
        )
    elif not any(line.startswith("Q:") for line in lines):
        out.append(
            _pattern_finding(
                code,
                "no clarifying question in the excerpt",
                f"/{BLOCK}/nodes",
                "add an excerpt line starting with Q:",
            )
        )
    if len(artifacts) != 1:
        out.append(
            _pattern_finding(
                code,
                f"{len(artifacts)} artifact cards; unstructured-to-artifact writes one",
                f"/{BLOCK}/nodes",
                "give the durable artifact (brief, ticket, record) its fields",
            )
        )
        return out
    fields = artifacts[0]["fields"]
    cited = [f for f in fields if "from" in f]
    if not 1 <= len(cited) <= 3:
        out.append(
            _pattern_finding(
                code,
                f"{len(cited)} provenance links; unstructured-to-artifact shows 1–3",
                f"/{BLOCK}/nodes",
                "cite the excerpt line a field came from with from: <line number>",
            )
        )
    if all("value" in f for f in fields):
        out.append(
            _pattern_finding(
                code,
                "every field has a value; show the missing / unknown state",
                f"/{BLOCK}/nodes",
                "leave the value out of a field the conversation did not settle",
            )
        )
    focal = next((x["id"] for x in nodes if x.get("focal")), "")
    art = artifacts[0]["id"]
    ins = {f["from"] for f in flows if f["to"] == focal}
    outs = {f["to"] for f in flows if f["from"] == focal}
    if not focal or focal in sources or focal == art or not ins or art not in outs:
        out.append(
            _pattern_finding(
                code,
                "the focal node is not the one transformation between the source and the artifact",
                f"/{BLOCK}/nodes",
                "make the focal node the named transformation: source → focal → artifact",
            )
        )
    return out


# ---------------------------------------------------------------- geometry


def _quote(line: str) -> tuple[bool, str]:
    """(is a clarifying question, display text)."""
    if line.startswith("Q:"):
        return True, "Q  " + line[2:].strip()
    return False, f"“{line}”"


def _row_px(line: str) -> float:
    q, text = _quote(line)
    return kit.width(text, SUB_PX, "mono") if q else kit.width(text, QUOTE_PX, "serif")


def _unknown_w() -> int:
    return kit.ceil4(kit.width("UNKNOWN", 7, "mono", 0.1) + 12)


def _node_w(b: dict[str, Any], ramp: dict[str, Any]) -> float:
    need = 0.0
    for x in b["nodes"]:
        need = max(
            need,
            kit.width(x["title"], int(ramp["node"]), "sans") * 1.06 + 24,
            kit.width(x.get("sub", ""), SUB_PX, "mono") + 16,
            kit.width(x.get("tool", ""), SUB_PX, "mono") + 16,
        )
        for line in x.get("excerpt", []):
            need = max(need, 24 + _row_px(line) + 12)
        for f in x.get("fields", []):
            value = kit.width(f["value"], SUB_PX, "mono") if "value" in f else _unknown_w()
            need = max(need, 24 + kit.width(f["name"], SUB_PX, "mono") + 16 + value + 12)
        if "queue" in x:
            need = max(need, 44 + 28 + x["queue"]["slots"] * SLOT_PITCH + 8)
        if "capacity" in x:
            need = max(need, 2 * 32 + kit.width(_cap(x), 7, "mono", 0.1) + 8)
    return float(max(NODE_W_MIN, int((need + 7) // 8 * 8)))


def _cap(x: dict[str, Any]) -> str:
    return f"CAP {x['capacity'].upper()}"


def _rows_top(x: dict[str, Any]) -> float:
    """Y (relative to the card) where excerpt / field rows start."""
    lines = ("sub" in x) + ("tool" in x)
    return 44.0 + 12 * lines + (8 if lines else 0)


def _card_h(x: dict[str, Any]) -> float:
    rows = len(x.get("excerpt", [])) + len(x.get("fields", []))
    if not rows:
        return float(NODE_H)
    return float(max(NODE_H, kit.ceil4(_rows_top(x) + rows * ROW + 4 + 20)))


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    b = _block(spec)
    w = _node_w(b, ramp)
    heights = {x["id"]: _card_h(x) for x in b["nodes"]}
    return {
        n.id: PNode(node=n, box=Box(0, 0, w, heights[n.id]), treatment="focal" if n.focal else "backend")
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    b = _block(page.spec)
    nodes: list[tuple[str, str]] = []
    if any(x.get("focal") for x in b["nodes"]):
        nodes.append(("focal", "FOCAL TASK"))
    if any(not x.get("focal") for x in b["nodes"]):
        nodes.append(("backend", "TASK"))
    used = {x[k] for x in b["nodes"] for k in ("in", "out") if k in x}
    nodes += [(f"series-{DATA[c][0]}", DATA[c][1]) for c in DATA if c in used]
    kinds = {pe.edge.kind for pe in page.edges}
    order = ("accent", "default", "link", "async", "return")
    edges: list[tuple[str, str]] = [(k, EDGE_LABELS[k]) for k in order if k in kinds]
    return nodes, edges


def _text(
    theme: Any,
    size: int,
    colour: kit.Colour,
    *,
    family: str = "mono",
    bold: bool = False,
    italic: bool = False,
    align: str = "center",
) -> str:
    return kit.text_style(
        theme, family=family, size=size, color=colour, bold=bold, italic=italic, align=align
    )


def _chip_style(theme: Any, fill: kit.Colour, font: kit.Colour, *, size: int = 7, radius: int = 2) -> str:
    return kit.box_style(
        theme,
        fill=fill,
        stroke="none",
        radius=radius,
        extra=[
            ("fontFamily", theme.font("mono")),
            ("fontSize", str(size)),
            ("fontStyle", "1"),
            ("fontColor", kit.colour(theme, font)),
            ("spacing", "0"),
        ],
    )


def _lane_lines(label: str) -> list[str]:
    """Upper-case lane label on one line, or two balanced lines for multi-word labels."""
    words = label.upper().split()
    if len(words) < 2:
        return [label.upper()]
    best = min(
        range(1, len(words)),
        key=lambda i: max(
            kit.width(" ".join(words[:i]), 8, "mono", 0.14), kit.width(" ".join(words[i:]), 8, "mono", 0.14)
        ),
    )
    return [" ".join(words[:best]), " ".join(words[best:])]


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    b = _block(spec)
    lanes, steps, nodes = b["lanes"], b["steps"], b["nodes"]
    cell = _cell(b)
    n_steps, n_lanes = len(steps), len(lanes)
    node_w = _node_w(b, ramp)
    lane_h = [
        max([float(NODE_H)] + [page.nodes[x["id"]].box.h for x in nodes if cell[x["id"]][0] == k])
        + 2 * LANE_PAD
        for k in range(n_lanes)
    ]
    lane_lines = {x["id"]: _lane_lines(x["label"]) for x in lanes}
    label_col = max(
        LABEL_COL_MIN,
        kit.ceil4(max(kit.width(line, 8, "mono", 0.14) for ls in lane_lines.values() for line in ls) + 32)
        // 8
        * 8
        + 8,
    )
    chips_used = any("in" in x or "out" in x for x in nodes)
    base_w = label_col + 2 * GUTTER + n_steps * node_w
    gap = float(GAP_MIN)
    if not fit and n_steps > 1:
        gap = max(gap, min(float(GAP_MAX), float(int((area.w - base_w) / (n_steps - 1)) // 8 * 8)))
    pitch = node_w + gap
    total_w = base_w + (n_steps - 1) * gap
    grid_h = HEADER_H + sum(lane_h)
    total_h = grid_h + (HINT_H if chips_used else 0)
    if not fit and (total_w > area.w + 0.5 or total_h > area.h + 0.5):
        raise kit.over_capacity(
            f"data-flow needs {total_w:.0f}×{total_h:.0f}px; the {spec.size} content area is "
            f"{area.w:.0f}×{area.h:.0f}",
            "use doc-wide, a print preset or fit, fewer steps or roles, or split the pipeline in two",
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
    lane_y = [lanes_top + sum(lane_h[:k]) for k in range(n_lanes + 1)]

    def step_x(j: int) -> float:
        return x0 + label_col + GUTTER + j * pitch

    _grid(page, theme, lanes, lane_lines, lane_y, x0, total_w, label_col)
    _header(page, theme, b, cell, x0 + label_col + GUTTER, y0, node_w, pitch)
    if chips_used:
        page.extras.append(
            ExtraCell(
                "chip-hint",
                "chip-hint",
                Box(x0 + label_col, lane_y[-1] + 8, total_w - label_col, 12),
                label=kit.tracked("LEFT CHIP = INPUT  ·  RIGHT CHIP = OUTPUT", 0.12),
                html=True,
                style=_text(theme, 8, "muted", align="right"),
            )
        )

    lane_key = {x["id"]: x["key"] for x in lanes}
    line_no = 0
    for x in nodes:
        pn = page.nodes[x["id"]]
        k, j = cell[x["id"]]
        h = pn.box.h
        top = kit.round4(lane_y[k] + (lane_h[k] - h) / 2)
        pn.box = Box(step_x(j), float(top), node_w, h)
        _card(page, theme, ramp, x, lane_key[x["lane"]], node_w, h, line_no)
        line_no += len(x.get("excerpt", []))
    _route(page, cell)


def _grid(
    page: Page,
    theme: Any,
    lanes: list[dict[str, Any]],
    lane_lines: dict[str, list[str]],
    lane_y: list[float],
    x0: float,
    total_w: float,
    label_col: float,
) -> None:
    """Lane tints, hairline dividers, label column border, two-line lane labels."""
    for k, lane in enumerate(lanes):
        ly, lh = lane_y[k], lane_y[k + 1] - lane_y[k]
        if k % 2 == 0:
            page.extras.append(
                ExtraCell(
                    f"lane-{k + 1}-tint",
                    "lane",
                    Box(x0, ly, total_w, lh),
                    style=kit.box_style(theme, fill=("ink", 0.03), stroke="none", radius=0),
                    z="back",
                )
            )
        lines = lane_lines[lane["id"]]
        th = 28 if len(lines) > 1 else 16
        body = "<br>".join(kit.tracked(line, 0.14) for line in lines)
        page.extras.append(
            ExtraCell(
                f"lane-{k + 1}-label",
                "lane-label",
                Box(x0 + 8, ly + kit.round4(lh / 2 - th / 2), label_col - 16, th),
                label=f'<div style="line-height:1.6">{body}</div>',
                html=True,
                style=_text(theme, 8, "muted"),
            )
        )
    for k, y in enumerate(lane_y):
        page.extras.append(
            ExtraCell(
                f"lane-rule-{k + 1}",
                "lane-rule",
                Box(x0, y - 4, total_w, 8),
                style=kit.line_style(theme, ("ink", 0.12), 0.8),
                z="back",
            )
        )
    page.extras.append(
        ExtraCell(
            "label-col-rule",
            "lane-rule",
            Box(x0 + label_col - 4, lane_y[0], 8, lane_y[-1] - lane_y[0]),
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


def _header(
    page: Page,
    theme: Any,
    b: dict[str, Any],
    cell: dict[str, tuple[int, int]],
    first_x: float,
    y0: float,
    node_w: float,
    pitch: float,
) -> None:
    """Step header: numbered pill + label per column; the focal step turns accent."""
    steps = b["steps"]
    focal_step = next((j for j, s in enumerate(steps) if s.get("focal")), -1)
    if focal_step < 0:
        focal_step = next((cell[x["id"]][1] for x in b["nodes"] if x.get("focal") and x["id"] in cell), -1)
    for j, s in enumerate(steps):
        cx = first_x + j * pitch + node_w / 2
        focal = j == focal_step
        page.extras.append(
            ExtraCell(
                f"step-{j + 1}-chip",
                "step-chip",
                Box(cx - CHIP_W / 2, y0, CHIP_W, CHIP_H),
                label=f"{j + 1:02d}",
                style=_chip_style(
                    theme,
                    ("accent", 0.20) if focal else ("ink", 0.10),
                    "accent" if focal else "ink",
                    size=9,
                    radius=CHIP_H,
                ),
            )
        )
        page.extras.append(
            ExtraCell(
                f"step-{j + 1}-label",
                "step-label",
                Box(cx - pitch / 2 + 4, y0 + CHIP_H + 4, pitch - 8, 12),
                label=kit.tracked(s["label"].upper(), 0.12),
                html=True,
                style=_text(theme, 8, "accent" if focal else "muted", bold=focal),
            )
        )


def _card(
    page: Page,
    theme: Any,
    ramp: dict[str, Any],
    x: dict[str, Any],
    key: str,
    w: float,
    h: float,
    line_no: int,
) -> None:
    """Card style plus its child cells: role chip, sub / tool lines, rows, queue, payload chips."""
    pn = page.nodes[x["id"]]
    focal = bool(x.get("focal"))
    artifact = bool(x.get("fields"))
    pn.style = kit.box_style(
        theme,
        fill=("accent", 0.08) if focal else "nodeFill",
        stroke="accent" if focal else ("muted" if artifact else ("ink", 0.25)),
        stroke_width=1.2 if focal or artifact else 1.0,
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

    def child(suffix: str, role: str, box: Box, **kw: Any) -> None:
        page.extras.append(ExtraCell(f"{nid}-{suffix}", role, box, parent=nid, **kw))

    child(
        "chip-role",
        "role-chip",
        Box(8, 8, 28, 12),
        label=key,
        style=_chip_style(
            theme, ("accent", 0.20) if focal else ("ink", 0.10), "accent" if focal else "ink", radius=6
        ),
    )
    y = 44.0
    for field, colour in (("sub", "muted"), ("tool", "soft")):
        if x.get(field):
            child(
                field,
                f"step-{field}",
                Box(4, y, w - 8, 12),
                label=x[field],
                style=_text(theme, SUB_PX, colour),
            )
            y += 12
    y = _rows_top(x)
    cited = {f["from"] for n in page.spec.raw[BLOCK]["nodes"] for f in n.get("fields", []) if "from" in f}
    for i, line in enumerate(x.get("excerpt", [])):
        number = line_no + i + 1
        q, text = _quote(line)
        if number in cited:
            child(
                f"ref-{i + 1}",
                "provenance",
                Box(8, y + 2, 12, 12),
                label=str(number),
                style=_ref_style(theme),
                mark=True,
            )
        child(
            f"excerpt-{i + 1}",
            "excerpt",
            Box(24, y, w - 32, ROW),
            label=text,
            style=_text(theme, SUB_PX, "muted", align="left")
            if q
            else _text(theme, QUOTE_PX, "ink", family="callout", italic=True, align="left"),
        )
        y += ROW
    if artifact:
        child(
            "rows-band",
            "artifact-rows",
            Box(4, y - 4, w - 8, len(x["fields"]) * ROW + 8),
            style=kit.box_style(theme, fill=("ink", 0.04), stroke="none", radius=2),
        )
        for i, f in enumerate(x["fields"]):
            if "from" in f:
                child(
                    f"ref-{i + 1}",
                    "provenance",
                    Box(8, y + 2, 12, 12),
                    label=str(f["from"]),
                    style=_ref_style(theme),
                    mark=True,
                )
            child(
                f"field-{i + 1}-name",
                "field-name",
                Box(24, y, w / 2 - 24, ROW),
                label=f["name"],
                style=_text(theme, SUB_PX, "muted", align="left"),
            )
            if "value" in f:
                child(
                    f"field-{i + 1}-value",
                    "field-value",
                    Box(w / 2, y, w / 2 - 12, ROW),
                    label=f["value"],
                    style=_text(theme, SUB_PX, "ink", bold=True, align="right"),
                )
            else:
                uw = _unknown_w()
                child(
                    f"field-{i + 1}-unknown",
                    "field-unknown",
                    Box(w - 12 - uw, y + 2, uw, 12),
                    label=kit.tracked("UNKNOWN", 0.1),
                    html=True,
                    mark=True,  # centred on its text row, like the provenance markers
                    style=kit.box_style(
                        theme,
                        fill="none",
                        stroke="soft",
                        radius=2,
                        dashed="2 2",
                        extra=[
                            ("fontFamily", theme.font("mono")),
                            ("fontSize", "7"),
                            ("fontColor", theme.c("soft")),
                            ("spacing", "0"),
                        ],
                    ),
                )
            y += ROW
    if "queue" in x:
        q = x["queue"]
        n = int(q["slots"])
        start = w - 8 - n * SLOT_PITCH + (SLOT_PITCH - SLOT_W)
        for i in range(n):
            filled = i >= n - int(q["depth"])
            child(
                f"slot-{i + 1}",
                "queue-slot",
                Box(start + i * SLOT_PITCH, 8, SLOT_W, 12),
                style=kit.box_style(
                    theme,
                    fill=("accent" if focal else "muted") if filled else "nodeFill",
                    stroke="none" if filled else ("ink", 0.30),
                    radius=1,
                ),
                user={"dd-queue": "filled" if filled else "empty"},
            )
        child(
            "queue-count",
            "queue-count",
            Box(start - 4 - 28, 8, 28, 12),
            label=f"{q['depth']}/{n}",
            style=_text(theme, 8, "accent" if focal else "muted", bold=True, align="right"),
        )
    if "capacity" in x:
        child(
            "capacity",
            "capacity",
            Box(32, h - 16, w - 64, 12),
            label=kit.tracked(_cap(x), 0.1),
            html=True,
            style=_text(theme, 7, "accent" if focal else "muted", bold=True),
        )
    for side, cx in (("in", 8.0), ("out", w - 28)):
        if side in x:
            series, _label = DATA[x[side]]
            child(
                f"chip-{side}",
                "data-chip",
                Box(cx, h - 16, 20, 12),
                label=x[side],
                style=_chip_style(theme, f"series:{series}", "#ffffff", radius=8),
                user={"dd-data": x[side], "dd-chip": side},
            )


def _ref_style(theme: Any) -> str:
    return kit.ellipse_style(
        theme,
        fill=("link", 0.12),
        stroke="none",
        extra=[
            ("fontFamily", theme.font("mono")),
            ("fontSize", "7"),
            ("fontStyle", "1"),
            ("fontColor", theme.c("link")),
            ("spacing", "0"),
        ],
    )


# ---------------------------------------------------------------- routing


def _spread(n: int) -> list[float]:
    return [(i + 1) / (n + 1) for i in range(n)]


def _route(page: Page, cell: dict[str, tuple[int, int]]) -> None:
    """Single-bend routes: exit right, enter top / bottom (other lane) or left (same lane); a flow
    within one step drops straight down (or up) between the two cards."""
    nodes = page.nodes
    theme = kit.theme_of(page)

    def vertical(pe: PEdge) -> bool:
        return cell[pe.edge.src][1] == cell[pe.edge.dst][1]

    def entry_side(pe: PEdge) -> str:
        (ls, _), (ld, _) = cell[pe.edge.src], cell[pe.edge.dst]
        if ls == ld:
            return "left"
        return "top" if ld > ls else "bottom"

    outs: dict[str, list[PEdge]] = {}
    ins: dict[tuple[str, str], list[PEdge]] = {}
    for pe in page.edges:
        if not vertical(pe):
            outs.setdefault(pe.edge.src, []).append(pe)
        ins.setdefault((pe.edge.dst, entry_side(pe)), []).append(pe)

    def exit_order(pe: PEdge) -> tuple[int, float, int]:
        # Top to bottom: upward flows nearest target first, then the same-lane flow, then downward
        # flows farthest target first, so no two routes from one card cross.
        s, d = cell[pe.edge.src], cell[pe.edge.dst]
        dx = nodes[pe.edge.dst].box.x
        if d[0] < s[0]:
            return (0, dx, pe.edge.index)
        if d[0] == s[0]:
            return (1, dx, pe.edge.index)
        return (2, -dx, pe.edge.index)

    exit_fy: dict[str, float] = {}
    for group in outs.values():
        group.sort(key=exit_order)
        for pe, fy in zip(group, _spread(len(group)), strict=True):
            exit_fy[pe.edge.id] = fy
    entry_fx: dict[str, float] = {}
    for (_dst, side), group in ins.items():
        if side == "left":
            continue
        # Nearest source lane enters leftmost, so its horizontal run ends before the others descend.
        group.sort(key=lambda pe: (abs(cell[pe.edge.src][0] - cell[pe.edge.dst][0]), pe.edge.index))
        for pe, fx in zip(group, _spread(len(group)), strict=True):
            entry_fx[pe.edge.id] = fx
    for pe in page.edges:
        s, d = nodes[pe.edge.src].box, nodes[pe.edge.dst].box
        side = entry_side(pe)
        path: list[Point]
        if vertical(pe):
            vx = float(kit.round4(d.x + entry_fx[pe.edge.id] * d.w))
            fx = (vx - d.x) / d.w
            down = side == "top"
            sy, ey = (s.bottom, d.y) if down else (s.y, d.bottom)
            pe.src_port = Port("bottom" if down else "top", vx, sy, fx, 1.0 if down else 0.0)
            pe.dst_port = Port(side, vx, ey, fx, 0.0 if down else 1.0)
            path = [(vx, sy), (vx, ey)]
        else:
            sy = float(kit.round4(s.y + exit_fy[pe.edge.id] * s.h))
            if side == "left":
                sy = min(max(sy, d.y + 12), d.bottom - 12)
            pe.src_port = Port("right", s.right, sy, 1.0, (sy - s.y) / s.h)
            if side == "left":
                pe.dst_port = Port("left", d.x, sy, 0.0, (sy - d.y) / d.h)
                path = [(s.right, sy), (d.x, sy)]
            else:
                vx = float(kit.round4(d.x + entry_fx[pe.edge.id] * d.w))
                ey = d.y if side == "top" else d.bottom
                pe.dst_port = Port(side, vx, ey, (vx - d.x) / d.w, 0.0 if side == "top" else 1.0)
                path = [(s.right, sy), (vx, sy), (vx, ey)]
        pe.path = path
        if pe.edge.kind == "accent":
            pe.style_overrides = [("fontColor", theme.c("accent")), ("fontStyle", "1")]
    if any(pe.edge.label for pe in page.edges):
        router.place_labels(page.edges, nodes, page.ramp)
    page.prerouted = True


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    cards = [
        c for c in page.cells.values() if c.attrs.get("dd-role") == "step" and c.attrs.get("dd-deco") != "1"
    ]
    focal = [c for c in cards if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(Finding("LR-Y-data-flow-001", f"{len(focal)} focal nodes; exactly one", cell=focal[1].id))
    flows = [c for c in page.cells.values() if c.edge and c.attrs.get("dd-role") == "edge"]
    labelled = [c for c in flows if c.text.strip()]
    for c in labelled:
        if c.attrs.get("dd-kind") != "accent":
            out.append(
                Finding(
                    "LR-Y-data-flow-007",
                    "a non-focal flow is labelled; only the focal handoff is",
                    cell=c.id,
                    fix="remove the label",
                )
            )
    for c in flows:
        if len(c.path) > 3:
            out.append(
                Finding(
                    "LR-Y-data-flow-016",
                    f"flow has {len(c.path) - 2} bends; data-flow flows have one",
                    cell=c.id,
                    severity="warn",
                    fix="exit right, enter top or bottom",
                )
            )
    return out
