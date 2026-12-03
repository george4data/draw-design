"""IT current-state: the legacy landscape before a platform (PRD §12.4 #35, reference type-it-state.md).

Spec block `itState.zones[].components[]` plus `itState.connectors[]` and optional `itState.footer[]`.
Zones (phases or departments) sit side by side (`LR`, default) or stacked (`TB`); components stack
inside their zone on one shared row pitch, so hand-offs between neighbouring rows run straight.
Zones are containers: moving one in draw.io moves its components. Connectors go through the
orthogonal router and carry the hand-off medium (CSV, EMAIL, COPY) as their label. Footer bars are
layer-wide concerns (identity, observability) and take no connectors.
"""

from __future__ import annotations

from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, Page, PNode, PZone
from ddraw.layout import kit
from ddraw.layout.types import _platform as plat
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec, Zone

BLOCK = "itState"
MIN_W = 176
ZONE_PAD_X = 24
ZONE_TOP = 44  # zone label band
ZONE_BOTTOM = 28
ZONE_GAP = 48
ZONE_GAP_MAX = 96
ROW_GAP = 48  # between stacked components (room for a label beside a vertical hand-off)
ROW_GAP_MAX = 80  # fixed presets stretch the row pitch up to this to use the height
COL_GAP = 64  # between components in a TB zone
FOOTER_H = 52
FOOTER_GAP = 8
FOOTER_TOP = 24


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _zones(spec: Spec) -> list[dict[str, Any]]:
    zones: list[dict[str, Any]] = _block(spec)["zones"]
    return zones


def _components(spec: Spec) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for z in _zones(spec) for c in z["components"]}


def _connectors(spec: Spec) -> list[dict[str, Any]]:
    conns: list[dict[str, Any]] = _block(spec).get("connectors", [])
    return conns


def _footer(spec: Spec) -> list[dict[str, Any]]:
    footer: list[dict[str, Any]] = _block(spec).get("footer", [])
    return footer


def _subs(c: dict[str, Any]) -> list[str]:
    return [s for s in (c.get("sublabel", ""), c.get("note", "")) if s]


def prepare(spec: Spec) -> None:
    zones: list[Zone] = []
    nodes: list[Node] = []
    for i, z in enumerate(_zones(spec)):
        zones.append(Zone(id=z["id"], label=z["label"], index=i))
        for c in z["components"]:
            nodes.append(
                Node(
                    id=c["id"],
                    label=c["label"],
                    sublabel=c.get("sublabel", ""),
                    role=c.get("role", "backend"),
                    focal=bool(c.get("focal", False)),
                    icon=c.get("icon", ""),
                    zone=z["id"],
                    index=len(nodes),
                )
            )
    edges = [
        Edge(
            id=f"c{i + 1}",
            src=c["from"],
            dst=c["to"],
            label=c.get("label", ""),
            kind=plat.EDGE_STYLE[c.get("style", "link")],
            index=i,
        )
        for i, c in enumerate(_connectors(spec))
    ]
    spec.zones, spec.nodes, spec.edges = zones, nodes, edges


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-it-state-005",
                    f"it-state diagrams take zones, components and connectors from the itState block, "
                    f"not /{key}",
                    pointer=f"/{key}",
                    fix="move them into itState.zones[].components[] and itState.connectors[]",
                )
            )
    ptr = {
        c["id"]: f"/{BLOCK}/zones/{i}/components/{j}"
        for i, z in enumerate(_zones(spec))
        for j, c in enumerate(z["components"])
    }
    comps = _components(spec)
    focal = [cid for cid, c in comps.items() if c.get("focal")]
    if len(focal) > 2:
        out.append(
            Finding(
                "LR-Y-it-state-001",
                f"{len(focal)} focal components; at most 2 headline pain points",
                pointer=f"{ptr[focal[2]]}/focal",
                fix='split the story into two diagrams, or tint the lesser pain point ("tint": "rust")',
            )
        )
    tinted = [cid for cid, c in comps.items() if c.get("tint") and not c.get("focal")]
    if len(tinted) > 3:
        out.append(
            Finding(
                "LR-Y-it-state-002",
                f"{len(tinted)} tinted components; at most 3 (the signal fragments)",
                pointer=f"{ptr[tinted[3]]}/tint",
                fix="keep tints for the survivor system and the one or two flagged concerns",
            )
        )
    for cid in comps:
        if comps[cid].get("tint") and comps[cid].get("focal"):
            out.append(
                Finding(
                    "LR-Y-it-state-002",
                    f"component {cid!r} is focal and tinted; accent wins, the tint is ignored",
                    pointer=f"{ptr[cid]}/tint",
                    severity="warn",
                    fix="remove the tint",
                )
            )
    zone_of = {c["id"]: i for i, z in enumerate(_zones(spec)) for c in z["components"]}
    for i, c in enumerate(_connectors(spec)):
        a, b = zone_of.get(c["from"]), zone_of.get(c["to"])
        if a is None or b is None:
            continue  # SPEC-023 reports the unknown endpoint
        if b < a:
            external = any(comps[x].get("role") == "external" for x in (c["from"], c["to"]))
            if not external or not c.get("dashed"):
                out.append(
                    Finding(
                        "LR-Y-it-state-003",
                        f"connector {c['from']} → {c['to']} runs backwards against the zone order",
                        pointer=f"/{BLOCK}/connectors/{i}",
                        fix="backward references are only for external systems and are dashed: "
                        'set "dashed": true and make one endpoint "role": "external", or reorder the zones',
                    )
                )
        if not c.get("label"):
            out.append(
                Finding(
                    "LR-Y-it-state-004",
                    f"connector {c['from']} → {c['to']} has no hand-off label",
                    pointer=f"/{BLOCK}/connectors/{i}/label",
                    severity="warn",
                    fix="name the medium: CSV, EXCEL, EMAIL, COPY, LOAD",
                )
            )
    return out


def _kind(n: Node) -> str:
    if n.focal:
        return "focal"
    return {"external": "external", "store": "store"}.get(n.role, "standard")


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    comps = _components(spec)
    lines = max(len(_subs(c)) for c in comps.values())
    h = plat.card_height(ramp, lines, floor=56)
    vertical = spec.direction == "TB"
    widths: dict[str, int] = {}
    for z in _zones(spec):
        need = max(
            plat.card_need(ramp, c["label"], _subs(c), icon=bool(c.get("icon"))) for c in z["components"]
        )
        widths[z["id"]] = max(MIN_W, -(-int(need) // 8) * 8)
    if vertical:
        w_all = max(widths.values())
        widths = dict.fromkeys(widths, w_all)
    out: dict[str, PNode] = {}
    for n in spec.nodes:
        treatment = {"focal": "focal", "external": "external", "store": "store"}.get(_kind(n), "backend")
        out[n.id] = PNode(node=n, box=Box(0, 0, widths[n.zone], h), treatment=treatment)
    return out


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    node_labels = {
        "focal": "BOTTLENECK",
        "backend": "SYSTEM",
        "store": "DATA STORE",
        "external": "EXTERNAL",
    }
    edge_labels = {"link": "DATA FLOW", "accent": "PAIN POINT", "default": "HAND-OFF"}
    used = {pn.treatment for pn in page.nodes.values()}
    kinds = {pe.edge.kind for pe in page.edges}
    nodes = [(k, v) for k, v in node_labels.items() if k in used]
    edges = [(k, v) for k, v in edge_labels.items() if k in kinds]
    if len(nodes) <= 1 and len(edges) <= 1:
        return [], []
    return (nodes if len(nodes) > 1 else []), (edges if len(edges) > 1 else [])


def layout(page: Page, area: Box, fit: bool) -> None:
    spec = page.spec
    theme = kit.theme_of(page)
    zones = _zones(spec)
    vertical = page.direction == "TB"
    h = next(iter(page.nodes.values())).box.h
    footer = _footer(spec)
    foot_h = (FOOTER_TOP + len(footer) * (FOOTER_H + FOOTER_GAP) - FOOTER_GAP) if footer else 0
    zone_w: list[float] = []
    zone_h: list[float] = []
    for z in zones:
        w = page.nodes[z["components"][0]["id"]].box.w
        k = len(z["components"])
        if vertical:
            zone_w.append(2 * ZONE_PAD_X + k * w + (k - 1) * COL_GAP)
            zone_h.append(ZONE_TOP + h + ZONE_BOTTOM)
        else:
            zone_w.append(w + 2 * ZONE_PAD_X)
    n = len(zones)
    gap = float(ZONE_GAP)
    row_gap = float(ROW_GAP)
    if vertical:
        span_w = max(zone_w)
        zone_w = [span_w] * n
        total_w = span_w
        total_h = sum(zone_h) + (n - 1) * gap + foot_h
    else:
        rows = max(len(z["components"]) for z in zones)
        if rows > 1 and not fit:
            spare = area.h - foot_h - ZONE_TOP - ZONE_BOTTOM - rows * h
            row_gap = max(row_gap, min(ROW_GAP_MAX, spare / (rows - 1) // 4 * 4))
        span_h = ZONE_TOP + rows * h + (rows - 1) * row_gap + ZONE_BOTTOM
        zone_h = [span_h] * n
        if n > 1 and not fit:
            gap = max(gap, min(ZONE_GAP_MAX, (area.w - sum(zone_w)) / (n - 1) // 4 * 4))
        total_w = sum(zone_w) + (n - 1) * gap
        total_h = span_h + foot_h
    if not fit and (total_w > area.w + 0.5 or total_h > area.h + 0.5):
        raise kit.over_capacity(
            f"the landscape needs {total_w:.0f}×{total_h:.0f}px; "
            f"the content area is {area.w:.0f}×{area.h:.0f}",
            "use doc-wide or fit, fewer components per zone, shorter sublabels, or the other direction",
            pointer=f"/{BLOCK}/zones",
        )
    x0 = kit.round4(area.x + (0 if fit else (area.w - total_w) / 2))
    y0 = kit.round4(area.y + (0 if fit else (area.h - total_h) / 2))
    pitch = h + (row_gap if not vertical else ROW_GAP)
    by_id = {z.id: z for z in spec.zones}
    x, y = float(x0), float(y0)
    for i, z in enumerate(zones):
        zb = Box(x, y, zone_w[i], zone_h[i])
        page.zones[z["id"]] = PZone(by_id[z["id"]], zb, 0)
        for k, c in enumerate(z["components"]):
            pn = page.nodes[c["id"]]
            if vertical:
                pn.box = Box(zb.x + ZONE_PAD_X + k * (pn.box.w + COL_GAP), zb.y + ZONE_TOP, pn.box.w, h)
            else:
                pn.box = Box(zb.x + ZONE_PAD_X, zb.y + ZONE_TOP + k * pitch, pn.box.w, h)
            _dress(page, pn, c)
        if vertical:
            y += zone_h[i] + gap
        else:
            x += zone_w[i] + gap
    for pe, c in zip(sorted(page.edges, key=lambda e: e.edge.index), _connectors(spec), strict=True):
        plat.dress_edge(pe, theme, dashed=bool(c.get("dashed")))
    if footer:
        fy = y0 + (total_h - foot_h) + FOOTER_TOP
        for k, f in enumerate(footer):
            page.extras.append(
                plat.bar_cell(
                    page,
                    f"footer-{k + 1}",
                    "footer",
                    Box(x0, fy + k * (FOOTER_H + FOOTER_GAP), total_w, FOOTER_H),
                    f["label"],
                    f.get("sublabel", ""),
                    tint=f.get("tint", ""),
                )
            )


def _dress(page: Page, pn: PNode, c: dict[str, Any]) -> None:
    theme = kit.theme_of(page)
    kind = _kind(pn.node)
    tint = "" if pn.node.focal else c.get("tint", "")
    pn.style = plat.card_style(theme, kind, tint=tint, align="left", icon=bool(pn.node.icon))
    subs = _subs(c)
    name_c = plat.tint_hex(theme, tint) if tint else ""
    sub_c = [theme.c("accent")] if pn.node.focal else []
    pn.label = plat.card_label(theme, page.ramp, pn.node.label, subs, name_colour=name_c, sub_colours=sub_c)


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    focal = [
        c for c in page.cells.values() if c.attrs.get("dd-focal") == "1" and c.attrs.get("dd-deco") != "1"
    ]
    if len(focal) > 2:
        return [Finding("LR-Y-it-state-001", f"{len(focal)} focal components; at most 2", cell=focal[2].id)]
    return []
