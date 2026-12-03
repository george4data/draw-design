"""High-level: an end-to-end data stack on an orchestrator (PRD §12.4 #36, reference type-high-level.md).

Spec block `highLevel`: a phase chevron banner across the top (`phases[]`, native `shape=step`
cells), external `sources[]` in a dashed zone under the first phase, a cluster boundary holding the
optional orchestration `bar` and the component `nodes[]` (each centred under its phase chevron,
stacked when a phase has several), `crosscuts[]` (identity, observability) spanning the body below
the cluster, and an optional right strip of vertical chevrons (`concerns[]`) that pair 1:1 with the
bar and the cross-cutting rows. Edge style is bound to topology: a flow touching the focal node is
primary (accent), a flow out of the bar is a dashed trigger dropped straight onto its node,
`query` flows are dashed read-backs, the rest muted.
"""

from __future__ import annotations

from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PEdge, PNode, PZone
from ddraw.layout import kit
from ddraw.layout.types import _platform as plat
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec, Zone

BLOCK = "highLevel"
SOURCES_ID = "sources"
CLUSTER_ID = "cluster"
BANNER_H = 28
BANNER_GAP = 12
NOTCH = 12  # chevron point depth
NODE_MIN_W = 152
NODE_H = 80
NODE_GAP = 40
UNIT_MIN = 192
SRC_H = 64
SRC_GAP = 16
ZONE_TOP = 36  # source zone label band
CLUSTER_PAD = 12
BAR_H = 48
BAR_GAP = 40
CLUSTER_BOTTOM = 40  # cluster label band
CROSS_H = 48
CROSS_GAP = 8
STRIP_W = 28
STRIP_GAP = 8


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _list(spec: Spec, key: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = _block(spec).get(key, [])
    return items


def _bar(spec: Spec) -> dict[str, Any] | None:
    bar: dict[str, Any] | None = _block(spec).get("bar")
    return bar


def _phase_index(spec: Spec) -> dict[str, int]:
    return {p["label"]: i for i, p in enumerate(_list(spec, "phases"))}


def _parts(spec: Spec) -> dict[str, tuple[str, dict[str, Any], str]]:
    """id → (part, item, pointer); part is source | bar | node | crosscut."""
    out: dict[str, tuple[str, dict[str, Any], str]] = {}
    for j, s in enumerate(_list(spec, "sources")):
        out[s["id"]] = ("source", s, f"/{BLOCK}/sources/{j}")
    bar = _bar(spec)
    if bar:
        out[bar["id"]] = ("bar", bar, f"/{BLOCK}/bar")
    for j, n in enumerate(_list(spec, "nodes")):
        out[n["id"]] = ("node", n, f"/{BLOCK}/nodes/{j}")
    for j, c in enumerate(_list(spec, "crosscuts")):
        out[c["id"]] = ("crosscut", c, f"/{BLOCK}/crosscuts/{j}")
    return out


def _kind(f: dict[str, Any], parts: dict[str, tuple[str, dict[str, Any], str]]) -> str:
    src, dst = parts.get(f["from"]), parts.get(f["to"])
    if src is None or dst is None:
        return "default"
    if src[0] == "bar":
        return "async"  # trigger
    if f.get("style") == "query":
        return "return"  # read-back, even when it touches the focal hub
    if src[1].get("focal") or dst[1].get("focal"):
        return "accent"  # primary
    return "default"


def prepare(spec: Spec) -> None:
    parts = _parts(spec)
    role = {"source": "external", "bar": "backend", "node": "backend", "crosscut": "backend"}
    nodes = [
        Node(
            id=nid,
            label=it["label"],
            sublabel=it.get("sublabel", ""),
            role=role[part],
            tag=it.get("tag", "").upper(),
            focal=bool(it.get("focal", False)),
            icon=it.get("icon", ""),
            zone={"source": SOURCES_ID, "bar": CLUSTER_ID, "node": CLUSTER_ID}.get(part, ""),
            index=i,
        )
        for i, (nid, (part, it, _p)) in enumerate(parts.items())
    ]
    edges = []
    for i, f in enumerate(_list(spec, "connections")):
        kind = _kind(f, parts)
        e = Edge(
            id=f"h{i + 1}",
            src=f["from"],
            dst=f["to"],
            label="" if kind in ("async", "return") else f.get("label", ""),
            kind=kind,
            index=i,
        )
        edges.append(e)
    zones = []
    if _list(spec, "sources"):
        zones.append(Zone(id=SOURCES_ID, label=_block(spec).get("sourcesLabel", "Sources"), index=0))
    zones.append(Zone(id=CLUSTER_ID, label=_block(spec).get("cluster", "Cluster"), index=1))
    spec.zones, spec.nodes, spec.edges = zones, nodes, edges


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-high-level-007",
                    f"high-level diagrams take their parts from the highLevel block, not /{key}",
                    pointer=f"/{key}",
                    fix="move them into highLevel.sources / nodes / bar / crosscuts / connections",
                )
            )
    parts = _parts(spec)
    focal = [nid for nid, (_p, it, _ptr) in parts.items() if it.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-high-level-001",
                f"{len(focal)} focal nodes; a high-level stack has exactly one hub (usually storage)",
                pointer=f"/{BLOCK}/nodes",
                severity="error" if len(focal) > 1 else "warn",
                fix='mark the storage hub with "focal": true',
            )
        )
    for nid in focal:
        part, _it, ptr = parts[nid]
        if part != "node":
            out.append(
                Finding(
                    "LR-Y-high-level-001",
                    f"{nid!r} is focal but is not a cluster node",
                    pointer=f"{ptr}/focal",
                    fix="focal marks one component node",
                )
            )
    tinted = [nid for nid, (p, it, _ptr) in parts.items() if it.get("tint") and not it.get("focal")]
    if len(tinted) > 2:
        out.append(
            Finding(
                "LR-Y-high-level-002",
                f"{len(tinted)} tinted components; at most 2 besides the focal node",
                pointer=f"{parts[tinted[2]][2]}/tint",
                fix="keep tints for cross-cutting concerns such as security (rust) or observability (slate)",
            )
        )
    for nid in tinted:
        if parts[nid][0] == "source":
            out.append(
                Finding(
                    "LR-Y-high-level-002",
                    f"source {nid!r} is tinted; sources stay neutral",
                    pointer=f"{parts[nid][2]}/tint",
                    fix="remove the tint",
                )
            )
    phases = _phase_index(spec)
    for j, n in enumerate(_list(spec, "nodes")):
        p = phases.get(n["phase"])
        if p is None:
            out.append(
                Finding(
                    "LR-Y-high-level-003",
                    f"node {n['id']!r} names phase {n['phase']!r}, which is not in phases[]",
                    pointer=f"/{BLOCK}/nodes/{j}/phase",
                    fix=f"use one of: {', '.join(phases)}",
                )
            )
        elif p == 0 and _list(spec, "sources"):
            out.append(
                Finding(
                    "LR-Y-high-level-003",
                    f"node {n['id']!r} sits in the first phase, which holds the external sources",
                    pointer=f"/{BLOCK}/nodes/{j}/phase",
                    fix="assign it to a later phase, or make it a source",
                )
            )
    out_degree: dict[str, int] = {}
    for i, f in enumerate(_list(spec, "connections")):
        src, dst = parts.get(f["from"]), parts.get(f["to"])
        if src is None or dst is None:
            continue  # SPEC-023
        if "crosscut" in (src[0], dst[0]):
            out.append(
                Finding(
                    "LR-Y-high-level-004",
                    f"connection {f['from']} → {f['to']} wires a cross-cutting bar",
                    pointer=f"/{BLOCK}/connections/{i}",
                    fix="remove it: cross-cutting bars apply to every component and emit no edges",
                )
            )
        if dst[0] in ("source", "bar"):
            out.append(
                Finding(
                    "LR-Y-high-level-004",
                    f"connection {f['from']} → {f['to']} flows into a {dst[0]}",
                    pointer=f"/{BLOCK}/connections/{i}",
                    fix="sources only emit; the orchestration bar only triggers",
                )
            )
        if src[0] in ("source", "node"):
            out_degree[f["from"]] = out_degree.get(f["from"], 0) + 1
    for nid, k in out_degree.items():
        if k > 3 and not parts[nid][1].get("focal"):
            out.append(
                Finding(
                    "LR-Y-high-level-006",
                    f"{nid!r} fans out to {k} components; at most 3 unless it is the focal hub",
                    pointer=parts[nid][2],
                    severity="warn",
                    fix="make the hub explicit (focal), or route through it",
                )
            )
    concerns = _list(spec, "concerns")
    paired = (1 if _bar(spec) else 0) + len(_list(spec, "crosscuts"))
    if concerns and len(concerns) != paired:
        out.append(
            Finding(
                "LR-Y-high-level-005",
                f"{len(concerns)} vertical concerns but {paired} bar / cross-cutting rows; they pair 1:1",
                pointer=f"/{BLOCK}/concerns",
                fix="one concern per orchestration bar and per cross-cutting row, "
                "bar first, then rows in order",
            )
        )
    return out


def _subs(it: dict[str, Any]) -> list[str]:
    return [it["sublabel"]] if it.get("sublabel") else []


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    parts = _parts(spec)
    need = max(
        [NODE_MIN_W]
        + [
            plat.card_need(ramp, it["label"], _subs(it), icon=bool(it.get("icon")))
            for part, it, _p in parts.values()
            if part in ("node", "source")
        ]
    )
    w = -(-int(need) // 8) * 8
    out: dict[str, PNode] = {}
    for n in spec.nodes:
        part = parts[n.id][0]
        if part == "node":
            box, treatment = Box(0, 0, w, NODE_H), "focal" if n.focal else "backend"
        elif part == "source":
            box, treatment = Box(0, 0, w, SRC_H), "external"
        else:
            box, treatment = Box(0, 0, w, BAR_H if part == "bar" else CROSS_H), "store"
        out[n.id] = PNode(node=n, box=box, treatment=treatment)
    return out


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    node_labels = {
        "focal": "FOCAL COMPONENT",
        "backend": "CLUSTER COMPONENT",
        "external": "EXTERNAL SOURCE",
        "store": "CROSS-CUTTING SERVICE",
    }
    edge_labels = {
        "accent": "PRIMARY DATA PATH",
        "default": "DATA FLOW",
        "return": "QUERY / READ-BACK",
        "async": "ORCHESTRATION TRIGGER",
    }
    used = {pn.treatment for pn in page.nodes.values()}
    kinds = {pe.edge.kind for pe in page.edges}
    nodes = [(k, v) for k, v in node_labels.items() if k in used]
    edges = [(k, v) for k, v in edge_labels.items() if k in kinds]
    return (nodes if len(nodes) > 1 else []), (edges if len(edges) > 1 else [])


def _chevron_style(theme: Any, fill: str, *, vertical: bool = False) -> str:
    extra = [
        ("fixedSize", "1"),
        ("size", str(NOTCH)),
        ("perimeter", "stepPerimeter"),
        ("fontFamily", theme.font("mono")),
        ("fontSize", "8"),
        ("fontColor", theme.c("paper")),
        ("align", "center"),
        ("verticalAlign", "middle"),
        ("spacing", "0"),
        ("spacingLeft", "12" if not vertical else "0"),
        ("whiteSpace", "nowrap"),
    ]
    if vertical:
        extra += [("direction", "south"), ("horizontal", "0")]
    return kit.box_style(theme, fill=fill, stroke="none", stroke_width=0, radius=0, shape="step", extra=extra)


def layout(page: Page, area: Box, fit: bool) -> None:
    spec = page.spec
    theme = kit.theme_of(page)
    nodes = page.nodes
    phases = _list(spec, "phases")
    sources = _list(spec, "sources")
    concerns = _list(spec, "concerns")
    crosscuts = _list(spec, "crosscuts")
    bar = _bar(spec)
    node_w = max((nodes[n["id"]].box.w for n in _list(spec, "nodes")), default=float(NODE_MIN_W))
    cols = [int(p.get("columns", 1)) for p in phases]
    strip = STRIP_W + STRIP_GAP if concerns else 0
    unit = float(max(UNIT_MIN, kit.ceil4(node_w + 32)))
    if fit:
        # No stretch in fit: leave a gutter for the widest wire label beside the fan-in trunks.
        label_w = max(
            (kit.width(pe.edge.label, int(page.ramp["arrow"]), "mono") for pe in page.edges), default=0
        )
        unit = max(unit, kit.ceil4(node_w + label_w + 64))
    if not fit:
        unit = max(unit, (area.w - strip) / sum(cols) // 4 * 4)
    body_w = unit * sum(cols)
    total_w = body_w + strip

    # Vertical extent: tallest phase stack (or the sources) + bar + label band; crosscuts below.
    phase_of = _phase_index(spec)
    stacks: dict[int, list[dict[str, Any]]] = {}
    for n in _list(spec, "nodes"):
        stacks.setdefault(phase_of[n["phase"]], []).append(n)
    tallest = max(len(v) for v in stacks.values())
    nodes_h = tallest * NODE_H + (tallest - 1) * NODE_GAP
    top_pad = CLUSTER_PAD + (BAR_H + BAR_GAP if bar else 2 * CLUSTER_PAD)
    src_h = ZONE_TOP + len(sources) * SRC_H + (len(sources) - 1) * SRC_GAP + CLUSTER_PAD if sources else 0
    cluster_h = float(max(top_pad + nodes_h + CLUSTER_BOTTOM, src_h))
    cross_h = len(crosscuts) * (CROSS_H + CROSS_GAP)
    total_h = BANNER_H + BANNER_GAP + cluster_h + cross_h
    if not fit and (total_w > area.w + 0.5 or total_h > area.h + 0.5):
        raise kit.over_capacity(
            f"the stack needs {total_w:.0f}×{total_h:.0f}px; the content area is {area.w:.0f}×{area.h:.0f}",
            "use doc-wide or fit, fewer nodes per phase, or fewer phases",
            pointer=f"/{BLOCK}",
        )
    x0 = kit.round4(area.x + (0 if fit else (area.w - total_w) / 2))
    y0 = kit.round4(area.y + (0 if fit else (area.h - total_h) / 2))

    # Banner.
    edges_x = [x0 + unit * sum(cols[:i]) for i in range(len(phases) + 1)]
    for i, p in enumerate(phases):
        fill = (
            plat.tint_hex(theme, p["tint"]) if p.get("tint") else theme.c("ink", None if i % 2 == 0 else 0.85)
        )
        box = Box(edges_x[i], y0, edges_x[i + 1] - edges_x[i], BANNER_H)
        page.extras.append(
            ExtraCell(
                f"phase-{i + 1}",
                "phase",
                box,
                label=kit.tracked(p["label"].upper(), 0.14),
                html=True,
                style=_chevron_style(theme, fill),
                z="back",
                user={"dd-phase": p["label"]},
            )
        )
    body_y = y0 + BANNER_H + BANNER_GAP
    # Sources zone (dashed) under the first phase; the cluster takes the rest of the body.
    if sources:
        sz = Box(edges_x[0] + 4, body_y, edges_x[1] - edges_x[0] - 8, cluster_h)
        pz = PZone(spec.zones[0], sz, 0)
        pz.style = _zone_style(theme, dashed=True)
        page.zones[SOURCES_ID] = pz
        for k, s in enumerate(sources):
            pn = nodes[s["id"]]
            pn.box = Box(
                kit.round4(sz.cx - pn.box.w / 2), sz.y + ZONE_TOP + k * (SRC_H + SRC_GAP), pn.box.w, SRC_H
            )
            _dress(page, pn, s, "quiet")
    cx0 = edges_x[1] + 4 if sources else edges_x[0]
    cluster = Box(cx0, body_y, x0 + body_w - cx0, cluster_h)
    cz = PZone(spec.zones[-1], cluster, 0)
    cz.style = _zone_style(theme, dashed=False)
    page.zones[CLUSTER_ID] = cz
    ny = cluster.y + CLUSTER_PAD
    if bar:
        pn = nodes[bar["id"]]
        pn.box = Box(cluster.x + CLUSTER_PAD, ny, cluster.w - 2 * CLUSTER_PAD, BAR_H)
        _dress(page, pn, bar, "bar")
        ny += BAR_H + BAR_GAP
    else:
        ny += CLUSTER_PAD
    for pi, stack in stacks.items():
        cx = (edges_x[pi] + edges_x[pi + 1]) / 2
        for k, n in enumerate(stack):
            pn = nodes[n["id"]]
            pn.box = Box(kit.round4(cx - pn.box.w / 2), ny + k * (NODE_H + NODE_GAP), pn.box.w, NODE_H)
            _dress(page, pn, n, "focal" if pn.node.focal else "quiet")
    # Cross-cutting rows.
    cy = cluster.bottom + CROSS_GAP + 4
    for k, c in enumerate(crosscuts):
        pn = nodes[c["id"]]
        pn.box = Box(edges_x[0], cy + k * (CROSS_H + CROSS_GAP), body_w, CROSS_H)
        _dress(page, pn, c, "bar")
    # Right strip of vertical chevrons, from the cluster top to the last row.
    if concerns:
        sx = x0 + body_w + STRIP_GAP
        top = cluster.y
        bottom = (cy + len(crosscuts) * (CROSS_H + CROSS_GAP) - CROSS_GAP) if crosscuts else cluster.bottom
        each = (bottom - top) / len(concerns) // 4 * 4
        for i, c in enumerate(concerns):
            h = each if i < len(concerns) - 1 else bottom - top - each * (len(concerns) - 1)
            fill = (
                plat.tint_hex(theme, c["tint"])
                if c.get("tint")
                else theme.c("ink", None if i % 2 == 0 else 0.85)
            )
            page.extras.append(
                ExtraCell(
                    f"concern-{i + 1}",
                    "concern",
                    Box(sx, top + i * each, STRIP_W, h),
                    label=kit.tracked(c["label"].upper(), 0.14),
                    html=True,
                    style=_chevron_style(theme, fill, vertical=True),
                    z="back",
                    user={"dd-concern": c["label"]},
                )
            )
    for pe in page.edges:
        plat.dress_edge(pe, theme)
    fixed: list[PEdge] = []
    for pe in page.edges:
        if pe.edge.kind == "async" and plat.drop(pe, page):
            fixed.append(pe)
    # Sources fan into their targets on trunks just left of the target (labels on the long run).
    source_ids = {s["id"] for s in sources}
    by_dst: dict[str, list[PEdge]] = {}
    for pe in page.edges:
        if pe.edge.src in source_ids:
            by_dst.setdefault(pe.edge.dst, []).append(pe)
    for group in by_dst.values():
        if all(nodes[pe.edge.src].box.right + 64 < nodes[pe.edge.dst].box.x for pe in group):
            plat.fan_in(group, page)
            fixed += group
    plat.finish_routing(page, fixed)


def _zone_style(theme: Any, *, dashed: bool) -> str:
    extra = [
        ("container", "1"),
        ("collapsible", "0"),
        ("pointerEvents", "0"),
        ("fontFamily", theme.font("mono")),
        ("fontSize", "8"),
        ("fontColor", theme.c("soft")),
        ("align", "center" if dashed else "left"),
        ("verticalAlign", "top" if dashed else "bottom"),
        ("spacingTop", "12"),
        ("spacingLeft", "16"),
        ("spacingBottom", "14"),
        ("whiteSpace", "nowrap"),
    ]
    return kit.box_style(
        theme,
        fill=("ink", 0.02),
        stroke=("ink", 0.20),
        stroke_width=0.8 if dashed else 1.2,
        radius=int(theme.raw["radius"]["lg"]),
        dashed="6 3" if dashed else "",
        extra=extra,
    )


def _dress(page: Page, pn: PNode, it: dict[str, Any], kind: str) -> None:
    theme = kit.theme_of(page)
    tint = "" if pn.node.focal else it.get("tint", "")
    pn.style = plat.card_style(
        theme,
        kind,
        tint=tint,
        icon=bool(pn.node.icon),
        tag=bool(pn.node.tag) and kind != "bar",
    )
    name_c = theme.c("accent") if pn.node.focal else (plat.tint_hex(theme, tint) if tint else "")
    pn.label = plat.card_label(theme, page.ramp, pn.node.label, _subs(it), name_colour=name_c)


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    focal = [
        c for c in page.cells.values() if c.attrs.get("dd-focal") == "1" and c.attrs.get("dd-deco") != "1"
    ]
    if len(focal) > 1:
        return [
            Finding("LR-Y-high-level-001", f"{len(focal)} focal nodes; exactly one hub", cell=focal[1].id)
        ]
    return []
