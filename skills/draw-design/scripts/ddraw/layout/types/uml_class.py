"""UML class: classes with up to three compartments and the six relation kinds (PRD §12.4 #13,
reference type-uml-class.md).

Spec block `umlClass.classes[]` → one node per class (a draw.io swimlane: the name compartment
is the header, attributes and operations are child rows under hairline dividers);
`umlClass.relations[]` → one edge per relationship, with the UML arrowheads as edge style keys and
multiplicities written beside the line ends. The legend always shows all six relation kinds.
"""

from __future__ import annotations

import re
from typing import Any

from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, Legend, LegendSwatch, Page, PNode
from ddraw.layout import kit
from ddraw.layout.types import _tables as tb
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec
from ddraw.theme.model import Theme

BLOCK = "umlClass"
HEAD = 40
HEAD_STEREO = 52
ROW = 20  # 24 on the presentation ramp, see _row()
PAD = 16
MIN_W = 160
MAX_MEMBERS = 5
KINDS = ("inheritance", "realization", "composition", "aggregation", "association", "dependency")
LABELS = {
    "inheritance": "INHERITANCE",
    "realization": "REALIZATION",
    "composition": "COMPOSITION · OWNS",
    "aggregation": "AGGREGATION · HAS",
    "association": "ASSOCIATION",
    "dependency": "DEPENDENCY · USES",
}
# Relation kind → edge style keys. Diamonds sit at the source end (the whole / owner).
MARKERS: dict[str, list[tuple[str, str]]] = {
    "inheritance": [("startArrow", "none"), ("endArrow", "block"), ("endFill", "0"), ("endSize", "12")],
    "realization": [
        ("startArrow", "none"),
        ("endArrow", "block"),
        ("endFill", "0"),
        ("endSize", "12"),
        ("dashed", "1"),
        ("dashPattern", "5 4"),
    ],
    "composition": [
        ("startArrow", "diamondThin"),
        ("startFill", "1"),
        ("startSize", "14"),
        ("endArrow", "none"),
    ],
    "aggregation": [
        ("startArrow", "diamondThin"),
        ("startFill", "0"),
        ("startSize", "14"),
        ("endArrow", "none"),
    ],
    "association": [("startArrow", "none"), ("endArrow", "open"), ("endFill", "0"), ("endSize", "8")],
    "dependency": [
        ("startArrow", "none"),
        ("endArrow", "open"),
        ("endFill", "0"),
        ("endSize", "8"),
        ("dashed", "1"),
        ("dashPattern", "4 3"),
    ],
}
GAP_SRC = {"composition": 18, "aggregation": 18}  # room for the diamond before a multiplicity
GAP_DST = {"inheritance": 16, "realization": 16, "association": 12, "dependency": 12}
GENERALIZATION = ("inheritance", "realization")
ACCESSOR = re.compile(r"^[+\-#~]?\s*(get|set|is)[A-Z]\w*\s*\(")


def _row(ramp: dict[str, Any]) -> int:
    """Row pitch: 20px for 9px rows, 24px once the ramp's sublabel is larger (slides)."""
    return ROW if int(ramp["sublabel"]) <= 10 else ROW + 4


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _classes(spec: Spec) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = _block(spec)["classes"]
    return out


def _relations(spec: Spec) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = _block(spec).get("relations", [])
    return out


def _mult(r: dict[str, Any]) -> tuple[str, str]:
    a, _, b = str(r.get("multiplicity", "")).partition(":")
    return a, b


def prepare(spec: Spec) -> None:
    spec.nodes = [
        Node(
            id=c["id"],
            label=c["name"],
            role="backend",
            focal=bool(c.get("focal", False)),
            place=dict(c.get("place", {})),
            index=i,
        )
        for i, c in enumerate(_classes(spec))
    ]
    spec.edges = [
        Edge(
            id=r.get("id") or f"rel-{i + 1}",
            src=r["from"],
            dst=r["to"],
            label=r.get("label", ""),
            index=i,
        )
        for i, r in enumerate(_relations(spec))
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-uml-class-007",
                "UML class diagrams take umlClass.classes and umlClass.relations, not nodes / edges",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="move the boxes into umlClass.classes and the lines into umlClass.relations",
            )
        )
    classes = _classes(spec)
    by_id = {c["id"]: c for c in classes}
    focal = [i for i, c in enumerate(classes) if c.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-uml-class-005",
                f"{len(focal)} focal classes; accent marks the one type being implemented or extended",
                pointer=f"/{BLOCK}/classes/{focal[1]}/focal",
            )
        )
    any_ops = False
    for i, c in enumerate(classes):
        for comp in ("attributes", "operations"):
            members = c.get(comp, [])
            if len(members) > MAX_MEMBERS:
                out.append(
                    Finding(
                        "LR-Y-uml-class-001",
                        f"{c['id']!r} lists {len(members)} {comp}; {MAX_MEMBERS} are shown, then …",
                        pointer=f"/{BLOCK}/classes/{i}/{comp}",
                        severity="warn",
                        fix="keep the members that carry the argument; a class diagram is not a header file",
                    )
                )
        for j, op in enumerate(c.get("operations", [])):
            any_ops = True
            if ACCESSOR.match(op):
                out.append(
                    Finding(
                        "LR-Y-uml-class-003",
                        f"operation {op!r} is a getter or setter",
                        pointer=f"/{BLOCK}/classes/{i}/operations/{j}",
                        severity="warn",
                        fix="drop accessors; show the behaviour that matters",
                    )
                )
    kinds = [r.get("kind", "association") for r in _relations(spec)]
    for i, r in enumerate(_relations(spec)):
        kind = r.get("kind", "association")
        a, b = _mult(r)
        if kind == "association" and not (a and b):
            out.append(
                Finding(
                    "LR-Y-uml-class-002",
                    f"association {r['from']} → {r['to']} has no multiplicity at both ends",
                    pointer=f"/{BLOCK}/relations/{i}/multiplicity",
                    severity="warn",
                    fix='add "multiplicity": "0..*:1" (from end : to end)',
                )
            )
        target = by_id.get(r["to"], {})
        is_iface = target.get("stereotype") == "interface"
        if kind == "inheritance" and is_iface:
            out.append(
                Finding(
                    "LR-Y-uml-class-006",
                    f"{r['from']} extends interface {r['to']}; a class implements an interface",
                    pointer=f"/{BLOCK}/relations/{i}/kind",
                    severity="warn",
                    fix='use "kind": "realization"',
                )
            )
        if kind == "realization" and target and not is_iface:
            out.append(
                Finding(
                    "LR-Y-uml-class-006",
                    f"{r['from']} realizes {r['to']}, which is not an interface",
                    pointer=f"/{BLOCK}/relations/{i}/kind",
                    severity="warn",
                    fix='use "kind": "inheritance", or give the target "stereotype": "interface"',
                )
            )
    if not any_ops and not any(k in GENERALIZATION for k in kinds):
        out.append(
            Finding(
                "LR-Y-uml-class-004",
                "no operations and no inheritance: this is an ER diagram",
                pointer=f"/{BLOCK}",
                severity="warn",
                fix='use "type": "er" when the story is entities and cardinality',
            )
        )
    return out


def _stereo(c: dict[str, Any]) -> str:
    s = c.get("stereotype", "")
    return f"«{s}»" if s in ("interface", "enumeration") else ""


def _compartments(c: dict[str, Any]) -> list[list[str]]:
    out = []
    for comp in ("attributes", "operations"):
        members = list(c.get(comp, []))
        if len(members) > MAX_MEMBERS:
            members = [*members[:MAX_MEMBERS], "…"]
        if members:
            out.append(members)
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    name_px, row_px = int(ramp["node"]), int(ramp["sublabel"])
    out: dict[str, PNode] = {}
    for n, c in zip(spec.nodes, _classes(spec), strict=True):
        comps = _compartments(c)
        need = max(
            kit.width(c["name"], name_px, "sans"),
            kit.width(_stereo(c), 8, "mono", 0.06),
            max((kit.width(m, row_px, "mono") for comp in comps for m in comp), default=0),
        )
        w = max(MIN_W, tb.ceil8(need + 2 * PAD))
        head = HEAD_STEREO if _stereo(c) else HEAD
        h = tb.ceil8(head + sum(12 + _row(ramp) * len(comp) for comp in comps))
        out[n.id] = PNode(node=n, box=Box(0, 0, w, h), treatment="focal" if c.get("focal") else "backend")
    return out


def _legend_entries(page: Page) -> list[tb.LegendEntry]:
    out: list[tb.LegendEntry] = []
    if any(c.get("focal") for c in _classes(page.spec)):
        out.append(tb.LegendEntry("FOCAL TYPE", "box:focal", "focal"))
    out.append(tb.LegendEntry("CLASS", "box:backend", "backend"))
    out += [tb.LegendEntry(LABELS[k], f"rel:{k}") for k in KINDS]
    return out


def legend_items(page: Page) -> Legend:
    return tb.page_legend(page, _legend_entries(page), _glyph)


def _glyph(theme: Theme, e: tb.LegendEntry) -> list[LegendSwatch]:
    """Relation glyphs in a 32 × 12 slot: the stroke and its end marker as overlay cells."""
    kind = e.glyph.partition(":")[2]
    ink = "muted"
    dashed = {"realization": "5 4", "dependency": "4 3"}.get(kind, "")

    def line(x0: float, w: float) -> tuple[Box, str]:
        return Box(x0, 2, w, 8), kit.line_style(theme, ink, 1.0, dashed)

    if kind in GENERALIZATION:
        head = styles.render(
            "triangle",
            [
                ("direction", "east"),
                ("html", "1"),
                ("fillColor", theme.c("paper")),
                ("strokeColor", theme.c(ink)),
                ("strokeWidth", "1"),
            ],
        )
        parts = [line(0, 20), (Box(20, 0, 12, 12), head)]
    elif kind in ("composition", "aggregation"):
        diamond = styles.render(
            "rhombus",
            [
                ("html", "1"),
                ("fillColor", theme.c(ink) if kind == "composition" else theme.c("paper")),
                ("strokeColor", theme.c(ink)),
                ("strokeWidth", "1"),
            ],
        )
        parts = [(Box(0, 2, 16, 8), diamond), line(16, 16)]
    else:
        arrow = styles.render(
            "",
            [
                ("shape", "partialRectangle"),
                ("top", "1"),
                ("right", "1"),
                ("bottom", "0"),
                ("left", "0"),
                ("rotation", "45"),
                ("html", "1"),
                ("fillColor", "none"),
                ("strokeColor", theme.c(ink)),
                ("strokeWidth", "1"),
            ],
        )
        parts = [line(0, 28), (Box(20, 2, 8, 8), arrow)]
    return [LegendSwatch("", 32, 12, overlay=parts)]


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    region = area
    rels = _relations(spec)
    # Generalizations point at the parent; rank the parent first (above in TB).
    reverse = {pe.edge.id for pe, r in zip(page.edges, rels, strict=True) if r.get("kind") in GENERALIZATION}
    tb.place(page, region, fit, reverse)

    name_px, row_px = int(ramp["node"]), int(ramp["sublabel"])
    for c in _classes(spec):
        pn = page.nodes[c["id"]]
        nid, w = c["id"], pn.box.w
        focal = bool(c.get("focal"))
        stereo = _stereo(c)
        head = HEAD_STEREO if stereo else HEAD
        if focal:
            pn.style = tb.table_style(
                theme,
                header=("accent", 0.10),
                body=("accent", 0.05),
                stroke="accent",
                stroke_width=1.2,
                start=head,
                align="center",
            )
        else:
            pn.style = tb.table_style(
                theme, header="nodeFill", body="nodeFill", stroke="ink", start=head, align="center"
            )
        label = tb.name_html(theme, c["name"], name_px, italic=c.get("stereotype") == "abstract")
        if stereo:
            label = (
                f'<div style="font-family:{theme.font("mono")};font-size:8px;line-height:1.6;'
                f'color:{theme.c("accent" if focal else "soft")}">{kit.esc(stereo)}</div>' + label
            )
        pn.label = label
        y = float(head)
        rule_colour: tb.Colour = ("accent", 0.30) if focal else ("ink", 0.20)
        for k, members in enumerate(_compartments(c)):
            page.extras.append(tb.rule(theme, f"{nid}-divider-{k + 1}", nid, y, w, rule_colour))
            for j, m in enumerate(members):
                page.extras.append(
                    tb.text_cell(
                        theme,
                        f"{nid}-c{k + 1}-m{j + 1}",
                        nid,
                        Box(PAD, y + 8 + j * _row(ramp), w - 2 * PAD, _row(ramp)),
                        m,
                        size=row_px,
                        colour="muted" if m == "…" else "ink",
                    )
                )
            y += 12 + _row(ramp) * len(members)

    focal_ids = {c["id"] for c in _classes(spec) if c.get("focal")}
    for pe, r in zip(page.edges, rels, strict=True):
        kind = r.get("kind", "association")
        pe.style_overrides = list(MARKERS[kind])
        if kind in GENERALIZATION and r["to"] in focal_ids:
            pe.style_overrides.append(("strokeColor", theme.c("accent")))
    tb.route(page, tb.route_bounds(page, region, fit))

    taken = [pe.label_box for pe in page.edges if pe.label_box is not None]
    for pe, r in zip(page.edges, rels, strict=True):
        kind = r.get("kind", "association")
        a, b = _mult(r)
        if a:
            page.extras.append(tb.end_label(page, pe, True, a, GAP_SRC.get(kind, 6), taken))
        if b:
            page.extras.append(tb.end_label(page, pe, False, b, GAP_DST.get(kind, 6), taken))


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    focal = [
        c for c in page.cells.values() if c.attrs.get("dd-focal") == "1" and c.attrs.get("dd-deco") != "1"
    ]
    if len(focal) > 1:
        return [
            Finding(
                "LR-Y-uml-class-005",
                f"{len(focal)} focal classes; accent marks the one type being implemented or extended",
                cell=focal[1].id,
            )
        ]
    return []
