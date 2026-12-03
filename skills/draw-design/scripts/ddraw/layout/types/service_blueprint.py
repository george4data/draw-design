"""Service blueprint: what the customer does and sees vs the hidden work (PRD §12.4 #26).

Spec block `serviceBlueprint.stages[]`, one object per stage with one cell per layer. Every cell
is a node (`dd-role` = layer, `dd-meta-stage` / `dd-meta-layer` carry the census), so callouts and
the focal budget work. Stage headers, layer labels and the three lines (interaction, visibility,
internal interaction) are decoration. No arrows: stage order is the sequence.
"""

from __future__ import annotations

from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, Legend, Page, PNode
from ddraw.layout import kit
from ddraw.layout.types import _stagegrid as sg
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec

BLOCK = "serviceBlueprint"
SLUG = "service-blueprint"
LAYERS = ("evidence", "customer", "frontstage", "backstage", "support")
REQUIRED = ("customer", "frontstage", "backstage")
LABELS = {
    "evidence": "EVIDENCE",
    "customer": "CUSTOMER",
    "frontstage": "FRONTSTAGE",
    "backstage": "BACKSTAGE",
    "support": "SUPPORT",
}
HEIGHT = {"evidence": 40, "customer": 56, "frontstage": 56, "backstage": 56, "support": 40}
HIDDEN = ("backstage", "support")
EMPTY = {"—", "-", "–", "not applicable", "n/a"}
MAX_STAGES = 6
COL_CAP = 208
GUTTER = 16
HEAD_H = 40  # eyebrow 12 + 4 + name 20 + 4
HEAD_GAP = 16
LINE_GAP = 16  # gap that carries a line
TIGHT_GAP = 8  # evidence → customer (no line)
PAD = 12
_FIX = "shorten the text (one short action per cell) or use doc-wide or fit"


def _stages(spec: Spec) -> list[dict[str, Any]]:
    return list(sg.block(spec, BLOCK)["stages"])


def _cell(stage: dict[str, Any], layer: str) -> dict[str, Any] | None:
    v = stage.get(layer)
    if v is None:
        return None
    return {"label": v} if isinstance(v, str) else dict(v)


def _layers(spec: Spec) -> list[str]:
    """Layers drawn, in order: required ones always, optional ones when any stage uses them."""
    stages = _stages(spec)
    return [ly for ly in LAYERS if ly in REQUIRED or any(ly in s for s in stages)]


def _cell_id(stage: dict[str, Any], layer: str, cell: dict[str, Any]) -> str:
    return str(cell.get("id") or f"{stage['id']}-{layer}")


def is_empty(label: str) -> bool:
    return label.strip().lower() in EMPTY


def prepare(spec: Spec) -> None:
    nodes: list[Node] = []
    for s in _stages(spec):
        for layer in LAYERS:
            cell = _cell(s, layer)
            if cell is None:
                continue
            nodes.append(
                Node(
                    id=_cell_id(s, layer, cell),
                    label=cell["label"],
                    sublabel=cell.get("detail", ""),
                    role=layer,
                    focal=bool(cell.get("focal", False)),
                    meta={"stage": s["id"], "layer": layer},
                    index=len(nodes),
                )
            )
    spec.nodes = nodes


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    stages = _stages(spec)
    if len(stages) > MAX_STAGES:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-005",
                f"{len(stages)} stages; a blueprint holds at most {MAX_STAGES}",
                pointer=f"/{BLOCK}/stages",
                fix="merge stages that share the same backstage work, or split the service in two",
            )
        )
    for i, s in enumerate(stages):
        for layer in REQUIRED:
            if layer not in s:
                out.append(
                    Finding(
                        f"LR-Y-{SLUG}-001",
                        f"stage {s['id']!r} has no {layer} cell; required layers are complete",
                        pointer=f"/{BLOCK}/stages/{i}",
                        fix=f'write "—" or "Not applicable" as the {layer} cell instead of leaving it out',
                    )
                )
    for layer in LAYERS:
        if layer in REQUIRED:
            continue
        have = [i for i, s in enumerate(stages) if layer in s]
        if have and len(have) < len(stages):
            miss = next(i for i in range(len(stages)) if i not in have)
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-002",
                    f"the {layer} layer is used by {len(have)} of {len(stages)} stages",
                    pointer=f"/{BLOCK}/stages/{miss}",
                    fix=f'give every stage a {layer} cell ("—" when empty) or drop the layer',
                )
            )
    focal = [(i, ly) for i, s in enumerate(stages) for ly in LAYERS if (c := _cell(s, ly)) and c.get("focal")]
    if len(focal) > 1:
        i, ly = focal[1]
        out.append(
            Finding(
                f"LR-Y-{SLUG}-003",
                f"{len(focal)} focal cells; a blueprint has at most one",
                pointer=f"/{BLOCK}/stages/{i}/{ly}",
                fix="keep focal on the one failure, wait or handoff the figure exists to show",
            )
        )
    for i, ly in focal:
        c = _cell(stages[i], ly)
        if c and is_empty(c["label"]):
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-006",
                    "an empty cell cannot be the focal cell",
                    pointer=f"/{BLOCK}/stages/{i}/{ly}",
                )
            )
    if spec.edges or spec.raw.get("nodes"):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-004",
                "a service blueprint has no arrows or free nodes; stage order is the sequence",
                pointer="/edges" if spec.edges else "/nodes",
                fix="put every action in serviceBlueprint.stages; for handoffs use swimlane",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(
            node=n,
            box=Box(0, 0, COL_CAP, HEIGHT[n.role]),
            treatment="focal" if n.focal else ("store" if n.role in HIDDEN else "backend"),
        )
        for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    return sg.page_legend(page, _legend(page))


def _legend(page: Page) -> list[sg.LegendEntry]:
    if not page.spec.legend:
        return []
    used = {pn.treatment for pn in page.nodes.values()}
    out = [sg.LegendEntry("LINE OF VISIBILITY", "head:visibility")]
    out.append(sg.LegendEntry("VISIBLE ACTION", "head:visible", "backend"))
    out.append(sg.LegendEntry("BACKSTAGE / SUPPORT", "head:hidden", "store"))
    if "focal" in used:
        out.append(sg.LegendEntry("FOCAL CELL", "head:focal", "focal"))
    return out


def layout(page: Page, area: Box, fit: bool) -> None:
    spec = page.spec
    stages = _stages(spec)
    layers = _layers(spec)
    n = len(stages)
    x0, col_w, xs = sg.columns(area, n, COL_CAP, GUTTER, fit)
    if col_w < 120:
        raise kit.over_capacity(
            f"{n} stages leave {col_w:.0f}px per column; a cell needs at least 120px",
            "use doc-wide or fit, or fewer stages",
            pointer=f"/{BLOCK}/stages",
        )
    for i, s in enumerate(stages):
        sg.need(
            col_w, sg.name_w(page, s["label"]), f"stage label {s['label']!r}", _FIX, f"/{BLOCK}/stages/{i}"
        )
        for ly in layers:
            c = _cell(s, ly)
            if c is None:
                continue
            want = max(
                sg.name_w(page, c["label"], bold=bool(c.get("focal"))), sg.sub_w(page, c.get("detail", ""))
            )
            sg.need(col_w, want + 2 * PAD, f"{ly} cell {c['label']!r}", _FIX, f"/{BLOCK}/stages/{i}/{ly}")

    # Vertical rhythm: header, then the layers with their gaps (and the lines in them).
    rows: list[tuple[str, float]] = []  # (layer, top)
    lines: list[tuple[str, float]] = []  # (role, y)
    y = area.y + HEAD_H + HEAD_GAP
    prev = ""
    for ly in layers:
        if prev:
            gap = TIGHT_GAP if (prev, ly) == ("evidence", "customer") else LINE_GAP
            role = {
                ("customer", "frontstage"): "interaction",
                ("frontstage", "backstage"): "visibility",
                ("backstage", "support"): "internal-interaction",
            }.get((prev, ly), "")
            if role:
                lines.append((role, y + gap / 2))
            y += gap
        rows.append((ly, y))
        y += HEIGHT[ly]
        prev = ly
    bottom = y
    if not fit and bottom > area.bottom:
        raise kit.over_capacity(
            f"the blueprint needs {bottom - area.y:.0f}px; the content area is {area.h:.0f}px tall",
            "use a taller preset (doc-wide, slide-16x9) or fit, or drop the optional layers",
        )

    # Stage headers.
    for i, s in enumerate(stages):
        sg.text(
            page,
            f"stage-{i + 1}-eyebrow",
            "stage-eyebrow",
            Box(xs[i], area.y, col_w, 12),
            f"STAGE {i + 1}",
            family="mono",
            size=8,
            color="muted",
            track=0.18,
            user={"dd-stage": s["id"]},
        )
        sg.text(
            page,
            f"stage-{i + 1}",
            "stage",
            Box(xs[i], area.y + 16, col_w, 20),
            s["label"],
            size=int(page.ramp["node"]),
            bold=True,
            user={"dd-stage": s["id"]},
        )

    # Layer labels in the margin and the lines between layers.
    grid_x1 = xs[-1] + col_w
    for ly, top in rows:
        sg.row_label(page, f"layer-{ly}", LABELS[ly], x0, top, HEIGHT[ly])
    for role, ly_y in lines:
        if role == "visibility":
            sg.hline(page, "line-visibility", role, xs[0], grid_x1, ly_y, ("ink", 0.55), 2.0)
        else:
            sg.hline(page, f"line-{role}", role, xs[0], grid_x1, ly_y, "rule", 1.0)

    # Cells.
    tops = dict(rows)
    for i, s in enumerate(stages):
        for ly in layers:
            c = _cell(s, ly)
            if c is None:
                continue
            pn = page.nodes[_cell_id(s, ly, c)]
            pn.box = Box(xs[i], tops[ly], col_w, HEIGHT[ly])
            focal = bool(c.get("focal"))
            empty = is_empty(c["label"])
            if focal:
                fill: kit.Colour = ("accent", 0.10)
                stroke: kit.Colour = "accent"
            elif ly in HIDDEN:
                fill, stroke = ("ink", 0.05), "muted"
            else:
                fill, stroke = "nodeFill", "ink"
            pn.style = sg.card_style(page, fill=fill, stroke=stroke, pad=PAD)
            pn.label = sg.card_html(
                page,
                c["label"],
                c.get("detail", ""),
                bold=focal,
                color="accent" if focal else ("muted" if empty else "ink"),
            )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    cells = [c for c in page.cells.values() if c.attrs.get("dd-meta-layer") and c.attrs.get("dd-deco") != "1"]
    focal = [c for c in cells if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-003", f"{len(focal)} focal cells; a blueprint has at most one", cell=focal[1].id
            )
        )
    front = [c.abs_box for c in cells if c.attrs.get("dd-meta-layer") == "frontstage" and c.abs_box]
    back = [c.abs_box for c in cells if c.attrs.get("dd-meta-layer") == "backstage" and c.abs_box]
    vis = [c for c in page.cells.values() if c.role == "visibility" and c.abs_box]
    if front and back:
        lo, hi = max(b.bottom for b in front), min(b.y for b in back)
        ok = [c for c in vis if c.abs_box and lo <= c.abs_box.cy <= hi]
        if not ok:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-007",
                    "no line of visibility between the frontstage and backstage layers",
                    cell=vis[0].id if vis else None,
                    fix="rebuild from the spec; the visibility line is the load-bearing element",
                )
            )
    return out
