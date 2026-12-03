"""SBGN process description: a bipartite species / process graph (PRD §12.4 #46, type-sbgn.md).

Spec block `sbgn.species[]` (macromolecules and source / sink glyphs), `sbgn.processes[]`,
`sbgn.arcs[]` (consumption, production, reversible, modulation) and an optional
`sbgn.compartment` → nodes, edges and one zone. Every arc joins a species and a process, never
two of a kind (the bipartite rule, LR-Y-sbgn-001), and its direction must match its role.

Layout is the shared layered engine (left → right: substrates, processes, products) and the
orthogonal router; this module only sizes the glyphs (32 × 32 process squares, rounded
macromolecules, 24px empty-set circles), styles them, and sets the arc markers: filled arrow for
consumption / production, two heads for reversible, an open circle for modulation. The legend
keys are glyphs and markers, so `legend_items` returns them as custom `LegendEntry` swatches for
the page legend.
"""

from __future__ import annotations

from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import kit, layered
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec, Zone
from ddraw.theme.model import Theme

BLOCK = "sbgn"
PROCESS = 40  # reference glyph is 32px; 40 keeps two arcs on one side 13px apart (LR-C003)
SINK = 24
SPECIES_MIN_W = 128
SPECIES_H = 56
SPECIES_R = 16
ARC_ROLES = {
    # kind: (from role, to role)
    "consumption": ("species", "process"),
    "production": ("process", "species"),
    "reversible": ("species", "process"),
    "modulation": ("species", "process"),
}


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _kind(s: dict[str, Any]) -> str:
    return str(s.get("kind", "macromolecule"))


def _arc_kinds(spec: Spec) -> list[str]:
    return [str(a["kind"]) for a in _block(spec)["arcs"]]


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    b = _block(spec)
    comp = b.get("compartment")
    zone = comp["id"] if comp else ""
    nodes: list[Node] = []
    for s in b["species"]:
        sink = _kind(s) == "source-sink"
        nodes.append(
            Node(
                id=s["id"],
                label="∅" if sink else s.get("label", s["id"]),
                sublabel="" if sink else s.get("sublabel", ""),
                role="source-sink" if sink else "macromolecule",
                focal=bool(s.get("focal", False)),
                zone=zone,
                index=len(nodes),
            )
        )
    for p in b["processes"]:
        nodes.append(
            Node(
                id=p["id"],
                label=p.get("label", p["id"] if len(p["id"]) <= 3 else ""),
                role="process",
                focal=bool(p.get("focal", False)),
                zone=zone,
                index=len(nodes),
            )
        )
    spec.nodes = nodes
    spec.edges = [
        Edge(
            id=f"arc-{i + 1}",
            src=a["from"],
            dst=a["to"],
            bidirectional=a["kind"] == "reversible",
            index=i,
        )
        for i, a in enumerate(b["arcs"])
    ]
    spec.zones = [Zone(id=comp["id"], label=comp["label"].upper())] if comp else []


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    b = _block(spec)
    role: dict[str, str] = {}
    for s in b["species"]:
        role[s["id"]] = "sink" if _kind(s) == "source-sink" else "species"
    for p in b["processes"]:
        role[p["id"]] = "process"
    side = {"species": "species", "sink": "species", "process": "process"}
    for i, a in enumerate(b["arcs"]):
        ptr = f"/{BLOCK}/arcs/{i}"
        src, dst = role.get(a["from"]), role.get(a["to"])
        if src is None or dst is None:
            missing = a["from"] if src is None else a["to"]
            out.append(
                Finding(
                    "LR-Y-sbgn-002",
                    f"arc endpoint {missing!r} is neither a species nor a process",
                    pointer=f"{ptr}/{'from' if src is None else 'to'}",
                )
            )
            continue
        if side[src] == side[dst]:
            what = "two processes" if src == "process" else "two species"
            out.append(
                Finding(
                    "LR-Y-sbgn-001",
                    f"arc {a['from']} → {a['to']} joins {what}; SBGN is bipartite",
                    pointer=ptr,
                    fix="put a process node between two species (the reaction), or a species "
                    "between two processes",
                )
            )
            continue
        want = ARC_ROLES[a["kind"]]
        if (side[src], side[dst]) != want:
            out.append(
                Finding(
                    "LR-Y-sbgn-003",
                    f"{a['kind']} runs {want[0]} → {want[1]}; this arc runs {side[src]} → {side[dst]}",
                    pointer=f"{ptr}/kind",
                    fix="swap from and to, or use the matching kind (consumption in, production out)",
                )
            )
        elif a["kind"] in ("modulation", "reversible") and src == "sink":
            out.append(
                Finding(
                    "LR-Y-sbgn-004",
                    f"a source / sink cannot take part in {a['kind']}",
                    pointer=f"{ptr}/kind",
                    fix="source / sink glyphs only feed (consumption) or absorb (production)",
                )
            )
    for p in b["processes"]:
        kinds = [a["kind"] for a in b["arcs"] if p["id"] in (a["from"], a["to"])]
        has_in = any(k in ("consumption", "reversible") for k in kinds)
        has_out = any(k in ("production", "reversible") for k in kinds)
        if not (has_in and has_out):
            out.append(
                Finding(
                    "LR-Y-sbgn-005",
                    f"process {p['id']!r} has no {'input' if not has_in else 'output'}",
                    pointer=f"/{BLOCK}/processes/{[x['id'] for x in b['processes']].index(p['id'])}",
                    severity="warn",
                    fix="a process consumes at least one species and produces at least one "
                    "(use a source / sink glyph for creation from or degradation to nothing)",
                )
            )
    budget = registry.type_budget(spec.type, spec.detail)
    counts = {
        "macromolecules": sum(1 for s in b["species"] if _kind(s) == "macromolecule"),
        "processes": len(b["processes"]),
        "sinks": sum(1 for s in b["species"] if _kind(s) == "source-sink"),
    }
    for key, count in counts.items():
        limit = budget.get(key, 99)
        if count > limit:
            out.append(
                Finding(
                    "LR-Y-sbgn-006",
                    f"{count} {key}; at most {limit}",
                    pointer=f"/{BLOCK}/{'processes' if key == 'processes' else 'species'}",
                    fix="split the map: an overview of the pools, then one reaction family",
                )
            )
    for top_key in ("nodes", "edges", "zones"):
        if spec.raw.get(top_key):
            out.append(
                Finding(
                    "LR-Y-sbgn-007",
                    f"sbgn draws from sbgn.species, processes and arcs; {top_key} is not used",
                    pointer=f"/{top_key}",
                    fix=f"remove {top_key}",
                )
            )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    name_px, sub_px = int(ramp["node"]) + 2, int(ramp["sublabel"])
    species = [n for n in spec.nodes if n.role == "macromolecule"]
    need = max(
        (
            max(kit.width(n.label, name_px, "sans") * 1.06, kit.width(n.sublabel, sub_px, "mono"))
            for n in species
        ),
        default=0.0,
    )
    w = max(SPECIES_MIN_W, -(-int(need + 40) // 8) * 8)
    out: dict[str, PNode] = {}
    for n in spec.nodes:
        treatment = "focal" if n.focal else n.role
        if n.role == "process":
            out[n.id] = PNode(node=n, box=Box(0, 0, PROCESS, PROCESS), treatment=treatment)
        elif n.role == "source-sink":
            out[n.id] = PNode(node=n, box=Box(0, 0, SINK, SINK), shape="ellipse", treatment=treatment)
        else:
            out[n.id] = PNode(node=n, box=Box(0, 0, w, SPECIES_H), treatment=treatment)
    return out


def legend_items(page: Page) -> Legend:
    return Legend(_keys(kit.theme_of(page), page), str(_block(page.spec).get("note", "")))


# ---------------------------------------------------------------- styles


def _species_style(theme: Theme, focal: bool) -> str:
    return kit.box_style(
        theme,
        fill=("accent", 0.08) if focal else "nodeFill",
        stroke="accent" if focal else "ink",
        stroke_width=1.2 if focal else 1.0,
        radius=SPECIES_R,
        extra=[("align", "center"), ("verticalAlign", "middle")],
    )


def _process_style(theme: Theme, focal: bool, ramp: dict[str, Any]) -> str:
    return kit.box_style(
        theme,
        fill="nodeFill",
        stroke="accent" if focal else "ink",
        stroke_width=1.2 if focal else 1.0,
        radius=2,
        extra=[
            ("fontFamily", theme.font("mono")),
            ("fontSize", str(ramp["sublabel"])),
            ("fontColor", theme.c("accent" if focal else "ink")),
            ("align", "center"),
            ("verticalAlign", "middle"),
        ],
    )


def _sink_style(theme: Theme) -> str:
    return kit.ellipse_style(theme, fill="nodeFill", stroke="ink", stroke_width=1.0)


def _keys(theme: Theme, page: Page) -> list[LegendEntry]:
    roles = {pn.node.role for pn in page.nodes.values()}
    kinds = set(_arc_kinds(page.spec))
    line = kit.line_style(theme, "muted", 1.2)
    keys = [
        LegendEntry("macromolecule", "Macromolecule", [LegendSwatch(_species_style(theme, False), 24, 12)])
    ]
    keys.append(
        LegendEntry(
            "process",
            "Process",
            [LegendSwatch(kit.box_style(theme, fill="nodeFill", stroke="ink", radius=2), 12, 12)],
        )
    )
    if "source-sink" in roles:
        keys.append(LegendEntry("source-sink", "Source / sink", [LegendSwatch(_sink_style(theme), 12, 12)]))
    if kinds & {"consumption", "production"}:
        keys.append(LegendEntry("conversion", "Consumption / production", [LegendSwatch(line)]))
    if "reversible" in kinds:
        keys.append(LegendEntry("reversible", "Reversible (two heads)", [LegendSwatch(line)]))
    if "modulation" in kinds:
        keys.append(
            LegendEntry(
                "modulation",
                "Modulation",
                [
                    LegendSwatch(line, 16),
                    LegendSwatch(
                        kit.ellipse_style(theme, fill="paper", stroke="muted", stroke_width=1.2), 8, 8
                    ),
                ],
            )
        )
    if page.spec.zones:
        keys.append(
            LegendEntry(
                "compartment",
                "Compartment",
                [
                    LegendSwatch(
                        kit.box_style(theme, fill=("ink", 0.03), stroke=("ink", 0.20), radius=4), 24, 12
                    )
                ],
            )
        )
    return keys


# ---------------------------------------------------------------- layout


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    page.zones = layered.layout(spec, page.nodes, area, "LR", ramp, fit=fit)
    _align_processes(page)
    _assign_sides(page)

    name_px, sub_px = int(ramp["node"]) + 2, int(ramp["sublabel"])
    for pn in page.nodes.values():
        n = pn.node
        if n.role == "process":
            pn.style = _process_style(theme, n.focal, ramp)
            pn.label = kit.esc(n.label)
        elif n.role == "source-sink":
            pn.style = _sink_style(theme)
            pn.label = ""
            b = pn.box
            # The empty-set bar: a diagonal through the circle, a little past its outline.
            page.extras.append(
                ExtraCell(
                    f"{n.id}-bar",
                    "source-sink-bar",
                    Box(0, 0, 0, 0),
                    style=kit.polyline_style(theme, "ink", 1.0),
                    points=[(-2.0, b.h + 2), (b.w + 2, -2.0)],
                    parent=n.id,  # moves with its circle
                )
            )
        else:
            pn.style = _species_style(theme, n.focal)
            colour = theme.c("accent" if n.focal else "ink")
            html = (
                f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{name_px}px;'
                f'line-height:1.25;color:{colour}">{kit.esc(n.label)}</div>'
            )
            if n.sublabel:
                html += (
                    f'<div style="font-family:{theme.font("mono")};font-size:{sub_px}px;line-height:1.3;'
                    f'margin-top:4px;color:{theme.c("muted")}">{kit.esc(n.sublabel)}</div>'
                )
            pn.label = html

    kinds = _arc_kinds(spec)
    for pe in page.edges:
        kind = kinds[pe.edge.index]
        over: list[tuple[str, str]] = [("strokeWidth", "1.2")]
        if kind == "modulation":
            over += [("endArrow", "oval"), ("endFill", "0"), ("endSize", "8")]
        pe.style_overrides = over


def _align_processes(page: Page) -> None:
    """Put each process on the axis of its first substrate (a straight consumption arc) when that
    keeps the column clear; the layered engine centres it between inputs and outputs instead."""
    spec = page.spec
    kinds = _arc_kinds(spec)
    gap = max(32, int(page.ramp["minGap"]))
    moved = False
    for pn in sorted(page.nodes.values(), key=lambda p: p.box.x):
        if pn.node.role != "process":
            continue
        first = next(
            (e.src for e in spec.edges if e.dst == pn.id and kinds[e.index] in ("consumption", "reversible")),
            None,
        )
        if first is None:
            continue
        want = page.nodes[first].box.cy
        box = Box(pn.box.x, kit.round4(want - pn.box.h / 2), pn.box.w, pn.box.h)
        others = [o.box for o in page.nodes.values() if o is not pn]
        if box.y != pn.box.y and not any(box.inflate(gap / 2).intersects(o) for o in others):
            pn.box = box
            moved = True
    if moved and page.zones:
        rebuilt = layered.build_zones(spec, page.nodes, True)
        for zid, pz in rebuilt.items():
            page.zones[zid].box = pz.box


def _assign_sides(page: Page) -> None:
    """Modulation enters a process through its top or bottom, toward the modulator (SBGN keeps
    the flow axis for consumption and production). A process with several products sends a
    product whose level path is blocked by a glyph out of the top or bottom, whichever detour is
    shorter, so the router does not cross it over its sibling."""
    spec = page.spec
    kinds = _arc_kinds(spec)
    for e in spec.edges:
        if kinds[e.index] != "modulation":
            continue
        b, other = page.nodes[e.dst].box, page.nodes[e.src].box
        e.to_side = "top" if other.cy < b.cy else "bottom"
    for pn in page.nodes.values():
        if pn.node.role != "process":
            continue
        outs = [e for e in spec.edges if e.src == pn.id]
        if len(outs) < 2:
            continue
        p = pn.box
        used: set[str] = set()
        for e in outs:
            t = page.nodes[e.dst].box
            blockers = [
                o.box
                for o in page.nodes.values()
                if o.id not in (pn.id, e.dst)
                and o.box.x > p.right
                and o.box.right < t.x
                and o.box.y - 8 < p.cy < o.box.bottom + 8
            ]
            if not blockers:
                continue
            up = p.cy - min(b.y for b in blockers)
            down = max(b.bottom for b in blockers) - p.cy
            side = "top" if up <= down else "bottom"
            if side not in used:
                e.from_side = side
                used.add(side)


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    """Re-check the bipartite rule on the emitted file: no arc may join two cells of one kind."""
    out: list[Finding] = []
    kind = {
        c.id: ("process" if c.attrs.get("dd-role") == "process" else "species")
        for c in page.cells.values()
        if c.attrs.get("dd-role") in ("process", "macromolecule", "source-sink")
    }
    for c in page.cells.values():
        if not c.edge or c.attrs.get("dd-deco") == "1":
            continue
        if c.source in kind and c.target in kind and kind[c.source] == kind[c.target]:
            out.append(
                Finding(
                    "LR-Y-sbgn-001",
                    f"arc joins two {kind[c.source]} glyphs; SBGN is bipartite",
                    cell=c.id,
                    fix="put a process between two species (or a species between two processes)",
                )
            )
    return out
