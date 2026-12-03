"""DP integration: sources → data platform → consumers (PRD §12.4 #37, reference type-dp-integration.md).

Spec block `dpIntegration`: `sources[]` (left column), `rows[]` inside the platform zone (`bar` strips
and `row`s of components, top to bottom), `consumers[]` (right column), `footer[]` (layer-wide
services below the zone) and `flows[]`. Every wire carries its protocol label. Edge style is bound
to topology, never chosen: a flow touching a focal component is primary (accent), a flow out of a
bar is an orchestration trigger (dashed, unlabelled, dropped straight onto the component below),
`federated` flows are dashed link blue, the rest muted. Footer services connect to the zone's
bottom edge with one dashed AUTH line each, never to a single component.

Budget exception (upstream §10): 14–20 nodes is the point of the diagram.
"""

from __future__ import annotations

from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PEdge, PNode, Port, PZone
from ddraw.layout import kit
from ddraw.layout.types import _platform as plat
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.route import router
from ddraw.spec.model import Edge, Node, Spec, Zone

BLOCK = "dpIntegration"
ZONE_ID = "platform"
SIDE_MIN_W = 160
SIDE_H = 64
SIDE_GAP = 16
COL_GAP = 112  # side column ↔ zone (protocol labels and fan-out trunks sit here)
ZONE_PAD_X = 24
ZONE_TOP = 40
ZONE_BOTTOM = 32
ROW_GAP = 40
ROW_GAP_MAX = 80
NODE_GAP = 72  # room for a protocol label between row components
NODE_MIN_W = 160
ROW_H = 72
BAR_H = 44
BAR_H_FOCAL = 56
FOOTER_H = 52
FOOTER_GAP = 8
AUTH_GAP = 56  # zone bottom → first footer (AUTH lines and their labels)
AUTH_STRIDE = 48


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _list(spec: Spec, key: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = _block(spec).get(key, [])
    return items


def _platform_items(spec: Spec) -> list[tuple[dict[str, Any], str]]:
    """(item, pointer) for every bar and row component, top to bottom."""
    out: list[tuple[dict[str, Any], str]] = []
    for i, r in enumerate(_list(spec, "rows")):
        if r["kind"] == "bar":
            if "id" in r and "label" in r:
                out.append((r, f"/{BLOCK}/rows/{i}"))
        else:
            out += [(n, f"/{BLOCK}/rows/{i}/nodes/{j}") for j, n in enumerate(r.get("nodes", []))]
    return out


def _items(spec: Spec) -> dict[str, tuple[str, dict[str, Any], str]]:
    """id → (part, item, pointer); part is source | bar | node | consumer | footer."""
    out: dict[str, tuple[str, dict[str, Any], str]] = {}
    for j, s in enumerate(_list(spec, "sources")):
        out[s["id"]] = ("source", s, f"/{BLOCK}/sources/{j}")
    for it, ptr in _platform_items(spec):
        out[it["id"]] = ("bar" if it.get("kind") == "bar" else "node", it, ptr)
    for j, c in enumerate(_list(spec, "consumers")):
        out[c["id"]] = ("consumer", c, f"/{BLOCK}/consumers/{j}")
    for j, f in enumerate(_list(spec, "footer")):
        out[f["id"]] = ("footer", f, f"/{BLOCK}/footer/{j}")
    return out


def _flow_kind(f: dict[str, Any], items: dict[str, tuple[str, dict[str, Any], str]]) -> str:
    src, dst = items.get(f["from"]), items.get(f["to"])
    if src is None or dst is None:
        return "default"
    if src[0] == "bar":
        return "async"  # trigger
    if f.get("style") == "federated":
        return "link"
    if src[1].get("focal") or dst[1].get("focal"):
        return "accent"  # primary
    return "default"


def prepare(spec: Spec) -> None:
    items = _items(spec)
    role = {"source": "input", "consumer": "input", "bar": "backend", "node": "backend", "footer": "backend"}
    nodes: list[Node] = []
    for nid, (part, it, _ptr) in items.items():
        nodes.append(
            Node(
                id=nid,
                label=it["label"],
                sublabel=it.get("sublabel", ""),
                role=role[part],
                tag=it.get("tag", "").upper(),
                focal=bool(it.get("focal", False)),
                icon=it.get("icon", ""),
                zone=ZONE_ID if part in ("bar", "node") else "",
                index=len(nodes),
            )
        )
    edges = [
        Edge(
            id=f"f{i + 1}",
            src=f["from"],
            dst=f["to"],
            label="" if _flow_kind(f, items) == "async" else f.get("label", ""),
            kind=_flow_kind(f, items),
            index=i,
        )
        for i, f in enumerate(_list(spec, "flows"))
    ]
    # A wire to a component that another component screens from its column enters from below.
    inner: set[str] = set()
    for r in _list(spec, "rows"):
        ids = [n["id"] for n in r.get("nodes", [])]
        inner |= set(ids[1:-1])
        if len(ids) > 1:
            inner.add(f"<{ids[-1]}")  # screened from the left
            inner.add(f">{ids[0]}")  # screened from the right
    for e in edges:
        src, dst = items.get(e.src), items.get(e.dst)
        if src and dst and src[0] == "source" and (e.dst in inner or f"<{e.dst}" in inner):
            e.to_side = "bottom"
        if src and dst and dst[0] == "consumer" and (e.src in inner or f">{e.src}" in inner):
            e.from_side = "bottom"
    spec.zones = [Zone(id=ZONE_ID, label=_block(spec).get("label", "Data platform"))]
    spec.nodes, spec.edges = nodes, edges


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-dp-integration-005",
                    f"dp-integration diagrams take their parts from the dpIntegration block, not /{key}",
                    pointer=f"/{key}",
                    fix="move them into dpIntegration.sources / rows / consumers / footer / flows",
                )
            )
    for i, r in enumerate(_list(spec, "rows")):
        bad = (
            ("nodes" in r or "id" not in r or "label" not in r)
            if r["kind"] == "bar"
            else (
                "nodes" not in r or any(k in r for k in ("id", "label", "sublabel", "focal", "tint", "tag"))
            )
        )
        if bad:
            out.append(
                Finding(
                    "LR-Y-dp-integration-009",
                    f"row {i} is malformed: a bar has id and label and no nodes; a row has only nodes",
                    pointer=f"/{BLOCK}/rows/{i}",
                    fix='{"kind": "bar", "id": "airflow", "label": "Airflow"} or '
                    '{"kind": "row", "nodes": [...]}',
                )
            )
    if not any(r["kind"] == "row" for r in _list(spec, "rows")):
        out.append(
            Finding(
                "LR-Y-dp-integration-009",
                "the platform has no row of components",
                pointer=f"/{BLOCK}/rows",
                fix='add {"kind": "row", "nodes": [...]} with the platform\'s components',
            )
        )
    items = _items(spec)
    focal = [nid for nid, (_p, it, _ptr) in items.items() if it.get("focal")]
    if len(focal) != 2:
        out.append(
            Finding(
                "LR-Y-dp-integration-001",
                f"{len(focal)} focal components; a data platform has exactly 2 "
                "(the storage hub and the query / federation engine)",
                pointer=f"/{BLOCK}/rows",
                fix='mark exactly the two surfaces that make it a platform with "focal": true',
            )
        )
    for nid, (part, it, ptr) in items.items():
        if it.get("focal") and part not in ("bar", "node"):
            out.append(
                Finding(
                    "LR-Y-dp-integration-001",
                    f"{nid!r} is focal but sits outside the platform zone",
                    pointer=f"{ptr}/focal",
                    fix="focal marks platform components only",
                )
            )
        if it.get("focal") and it.get("tint"):
            out.append(
                Finding(
                    "LR-Y-dp-integration-006",
                    f"{nid!r} is focal and tinted; the accent wins, the tint is ignored",
                    pointer=f"{ptr}/tint",
                    severity="warn",
                    fix="remove the tint",
                )
            )
    tinted = [nid for nid, (_p, it, _ptr) in items.items() if it.get("tint") and not it.get("focal")]
    if len(tinted) > 2:
        out.append(
            Finding(
                "LR-Y-dp-integration-006",
                f"{len(tinted)} tinted components; at most 2 besides the focal pair",
                pointer=f"{items[tinted[2]][2]}/tint",
                fix="keep tints for cross-cutting concerns (security, observability)",
            )
        )
    for i, f in enumerate(_list(spec, "flows")):
        src, dst = items.get(f["from"]), items.get(f["to"])
        if src is None or dst is None:
            continue  # SPEC-023
        ptr = f"/{BLOCK}/flows/{i}"
        if "footer" in (src[0], dst[0]):
            out.append(
                Finding(
                    "LR-Y-dp-integration-002",
                    f"flow {f['from']} → {f['to']} wires a footer service to one component",
                    pointer=ptr,
                    fix="remove it: footer services connect to the whole platform layer "
                    "(the AUTH line is drawn)",
                )
            )
        elif dst[0] == "source" or src[0] == "consumer" or (src[0], dst[0]) == ("source", "consumer"):
            out.append(
                Finding(
                    "LR-Y-dp-integration-007",
                    f"flow {f['from']} → {f['to']} bypasses the platform or runs backwards",
                    pointer=ptr,
                    fix="sources plug into the platform, consumers plug out of it",
                )
            )
        elif src[0] == "bar" and f.get("label"):
            out.append(
                Finding(
                    "LR-Y-dp-integration-004",
                    f"trigger {f['from']} → {f['to']} has a label; orchestration triggers are unlabelled",
                    pointer=f"{ptr}/label",
                    severity="warn",
                    fix="drop the label",
                )
            )
        elif src[0] != "bar" and not f.get("label"):
            out.append(
                Finding(
                    "LR-Y-dp-integration-003",
                    f"flow {f['from']} → {f['to']} has no protocol label",
                    pointer=f"{ptr}/label",
                    severity="warn",
                    fix="label every wire with its protocol: JDBC, SFTP, REST, ODBC, HTTPS",
                )
            )
    budget = registry.type_budget(spec.type, spec.detail)
    if len(items) < 8:
        out.append(
            Finding(
                "LR-Y-dp-integration-008",
                f"{len(items)} parts; dp-integration makes its claim with many surfaces "
                f"(typically 14–{budget['nodes']})",
                pointer=f"/{BLOCK}",
                severity="warn",
                fix='for a small platform use "type": "architecture" or "high-level"',
            )
        )
    return out


def _subs(it: dict[str, Any]) -> list[str]:
    return [it["sublabel"]] if it.get("sublabel") else []


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    items = _items(spec)
    side_need = max(
        [SIDE_MIN_W]
        + [
            plat.card_need(ramp, it["label"], _subs(it), icon=bool(it.get("icon")))
            for part, it, _p in items.values()
            if part in ("source", "consumer")
        ]
    )
    node_need = max(
        [NODE_MIN_W]
        + [
            plat.card_need(ramp, it["label"], _subs(it), icon=bool(it.get("icon")))
            for part, it, _p in items.values()
            if part == "node"
        ]
    )
    side_w = -(-int(side_need) // 8) * 8
    node_w = -(-int(node_need) // 8) * 8
    out: dict[str, PNode] = {}
    for n in spec.nodes:
        part, it, _p = items[n.id]
        if part in ("source", "consumer"):
            box, treatment = Box(0, 0, side_w, SIDE_H), "input"
        elif part == "node":
            box, treatment = Box(0, 0, node_w, ROW_H), "focal" if n.focal else "backend"
        elif part == "bar":
            need = plat.card_need(ramp, it["label"], _subs(it)) + 2 * 48
            h = max(BAR_H_FOCAL if n.focal else BAR_H, plat.card_height(ramp, len(_subs(it)), floor=0) - 12)
            box, treatment = Box(0, 0, -(-int(need) // 8) * 8, h), "focal" if n.focal else "external"
        else:
            need = plat.card_need(ramp, it["label"], _subs(it))
            box, treatment = Box(0, 0, -(-int(need) // 8) * 8, FOOTER_H), "external"
        out[n.id] = PNode(node=n, box=box, treatment=treatment)
    return out


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    node_labels = {
        "focal": "FOCAL PLATFORM SURFACE",
        "backend": "PLATFORM COMPONENT",
        "external": "SHARED SERVICE",
        "input": "SOURCE / CONSUMER",
    }
    edge_labels = {
        "accent": "PRIMARY DATA PATH",
        "default": "DATA FLOW",
        "link": "FEDERATED QUERY",
        "async": "ORCHESTRATION TRIGGER",
    }
    used = {pn.treatment for pn in page.nodes.values()}
    kinds = {pe.edge.kind for pe in page.edges}
    nodes = [(k, v) for k, v in node_labels.items() if k in used]
    edges = [(k, v) for k, v in edge_labels.items() if k in kinds]
    return (nodes if len(nodes) > 1 else []), (edges if len(edges) > 1 else [])


def layout(page: Page, area: Box, fit: bool) -> None:
    spec, ramp = page.spec, page.ramp
    theme = kit.theme_of(page)
    sources, consumers = _list(spec, "sources"), _list(spec, "consumers")
    rows, footer = _list(spec, "rows"), _list(spec, "footer")
    nodes = page.nodes
    side_w = next((nodes[s["id"]].box.w for s in sources + consumers), float(SIDE_MIN_W))
    node_w = next((nodes[n["id"]].box.w for r in rows if r["kind"] == "row" for n in r["nodes"]), 0.0)

    # Zone width: the widest row or bar; fixed presets stretch it (and its row components) to fill.
    def row_w(r: dict[str, Any], w: float) -> float:
        if r["kind"] == "bar":
            return nodes[r["id"]].box.w
        k = len(r["nodes"])
        return k * w + (k - 1) * NODE_GAP

    inner = max(row_w(r, node_w) for r in rows)
    left_w = side_w + COL_GAP if sources else 0
    right_w = side_w + COL_GAP if consumers else 0
    zone_w = float(kit.ceil4(inner + 2 * ZONE_PAD_X))
    if not fit:
        zone_w = max(zone_w, float(int(area.w - left_w - right_w) // 8 * 8))
        widest = max(len(r["nodes"]) for r in rows if r["kind"] == "row") if node_w else 0
        if widest:
            node_w = max(node_w, (zone_w - 2 * ZONE_PAD_X - (widest - 1) * NODE_GAP) / widest // 8 * 8)
    content_h = sum((nodes[r["id"]].box.h if r["kind"] == "bar" else ROW_H) for r in rows) + ROW_GAP * (
        len(rows) - 1
    )
    n_side = max(len(sources), len(consumers))
    side_h = n_side * SIDE_H + (n_side - 1) * SIDE_GAP if n_side else 0
    zone_h = float(kit.ceil4(max(ZONE_TOP + content_h + ZONE_BOTTOM, side_h + 2 * 24)))
    foot_h = (AUTH_GAP + len(footer) * (FOOTER_H + FOOTER_GAP) - FOOTER_GAP) if footer else 0
    total_w = left_w + zone_w + right_w
    total_h = zone_h + foot_h
    if not fit and (total_w > area.w + 0.5 or total_h > area.h + 0.5):
        raise kit.over_capacity(
            f"the integration map needs {total_w:.0f}×{total_h:.0f}px; "
            f"the content area is {area.w:.0f}×{area.h:.0f}",
            "use fit or a print preset, merge identical source rows (4 × MariaDB → one node), "
            "or split the identity / observability plane into its own diagram",
            pointer=f"/{BLOCK}",
        )
    x0 = kit.round4(area.x + (0 if fit else (area.w - total_w) / 2))
    y0 = kit.round4(area.y + (0 if fit else (area.h - total_h) / 2))
    zone = Box(x0 + left_w, y0, zone_w, zone_h)
    page.zones[ZONE_ID] = PZone(spec.zones[0], zone, 0)

    # Side columns, vertically centred on the zone.
    sy = zone.y + kit.round4((zone_h - side_h) / 2)
    for col, x in ((sources, x0), (consumers, zone.right + COL_GAP)):
        for k, it in enumerate(col):
            pn = nodes[it["id"]]
            pn.box = Box(x, sy + k * (SIDE_H + SIDE_GAP), side_w, SIDE_H)
            _dress(page, pn, it, "source")

    # Platform rows below the label band: spare height opens the gaps (up to ROW_GAP_MAX), the rest
    # centres the stack.
    spare = zone_h - ZONE_TOP - ZONE_BOTTOM - content_h
    gap = float(ROW_GAP)
    if len(rows) > 1:
        gap = min(ROW_GAP_MAX, ROW_GAP + spare / (len(rows) - 1) // 4 * 4)
        spare -= (gap - ROW_GAP) * (len(rows) - 1)
    y = zone.y + ZONE_TOP + kit.round4(spare / 2)
    for r in rows:
        if r["kind"] == "bar":
            pn = nodes[r["id"]]
            pn.box = Box(zone.x + ZONE_PAD_X, y, zone_w - 2 * ZONE_PAD_X, pn.box.h)
            _dress(page, pn, r, "focal" if pn.node.focal else "bar", tag=False)
            y += pn.box.h + gap
            continue
        k = len(r["nodes"])
        span = k * node_w + (k - 1) * NODE_GAP
        rx = zone.x + kit.round4((zone_w - span) / 2)
        for j, it in enumerate(r["nodes"]):
            pn = nodes[it["id"]]
            pn.box = Box(rx + j * (node_w + NODE_GAP), y, node_w, ROW_H)
            _dress(page, pn, it, "focal" if pn.node.focal else "standard")
        y += ROW_H + gap

    # Footer services and their AUTH lines to the zone's bottom edge.
    fy = zone.bottom + AUTH_GAP
    n_f = len(footer)
    for k, f in enumerate(footer):
        pn = nodes[f["id"]]
        pn.box = Box(x0, fy + k * (FOOTER_H + FOOTER_GAP), total_w, FOOTER_H)
        _dress(page, pn, f, "bar", align="left")
        ax = kit.round4(zone.cx + (k - (n_f - 1) / 2) * AUTH_STRIDE)
        page.extras.append(
            ExtraCell(
                f"auth-{k + 1}",
                "auth-line",
                Box(0, 0, 0, 0),
                style=kit.polyline_style(theme, "accent", 1.2, dashed="5 4", end_arrow="block"),
                points=[(ax, pn.box.y), (ax, zone.bottom)],
                z="back",
                user={"dd-from": f["id"], "dd-to": ZONE_ID},
            )
        )
        lw = kit.ceil4(kit.width("AUTH", int(ramp["arrow"]), "mono", 0.06) + 8)
        right = k >= (n_f - 1) / 2
        page.extras.append(
            ExtraCell(
                f"auth-{k + 1}-label",
                "auth-label",
                Box(ax + 8 if right else ax - 8 - lw, zone.bottom + 8, lw, 16),
                label=kit.tracked("AUTH", 0.06),
                html=True,
                style=kit.text_style(
                    theme,
                    family="mono",
                    size=int(ramp["arrow"]),
                    color="accent",
                    align="left" if right else "right",
                ),
            )
        )

    for pe in page.edges:
        plat.dress_edge(pe, theme, dashed=pe.edge.kind == "link")
    fixed: list[PEdge] = []
    for pe in page.edges:
        if pe.edge.kind == "async" and plat.drop(pe, page):
            fixed.append(pe)
    # Wires screened by another component run under the row and turn up into the target's bottom.
    for pe in page.edges:
        if pe.edge.to_side == "bottom" and pe not in fixed and _elbow_up(pe, page):
            fixed.append(pe)
    # Serve flows: each platform component's wires to consumers fan out on staggered trunks.
    consumer_ids = {c["id"] for c in consumers}
    by_src: dict[str, list[PEdge]] = {}
    for pe in page.edges:
        if pe.edge.dst in consumer_ids and not pe.edge.from_side:
            by_src.setdefault(pe.edge.src, []).append(pe)
    for group in by_src.values():
        plat.fan_out(group, page)
        fixed += group
    plat.finish_routing(page, fixed)


def _elbow_up(pe: PEdge, page: Page) -> bool:
    """Source on the left, below the target: right along the source's centre line, then up into the
    target's bottom centre. False when the run would cross a box (the router takes over)."""
    a, b = page.nodes[pe.edge.src].box, page.nodes[pe.edge.dst].box
    y, x = round(a.cy), b.cx
    if y < b.bottom + 16 or x <= a.right + 24:
        return False
    others = [pn.box for pn in page.nodes.values() if pn.box is not a and pn.box is not b]
    if any(router.seg_hits_box(a.right, y, x, y, o.inflate(router.CLEAR)) for o in others):
        return False
    if any(router.seg_hits_box(x, y, x, b.bottom, o.inflate(router.CLEAR)) for o in others):
        return False
    pe.src_port = Port("right", a.right, y, 1.0, round((y - a.y) / a.h, 4))
    pe.dst_port = Port("bottom", x, b.bottom, 0.5, 1.0)
    pe.path = [(a.right, y), (x, y), (x, b.bottom)]
    return True


def _dress(
    page: Page, pn: PNode, it: dict[str, Any], kind: str, align: str = "center", *, tag: bool = True
) -> None:
    theme = kit.theme_of(page)
    tint = "" if pn.node.focal else it.get("tint", "")
    pn.style = plat.card_style(
        theme, kind, tint=tint, align=align, icon=bool(pn.node.icon), tag=tag and bool(pn.node.tag)
    )
    name_c = plat.tint_hex(theme, tint) if tint else ""
    pn.label = plat.card_label(theme, page.ramp, pn.node.label, _subs(it), name_colour=name_c)


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    focal = [
        c for c in page.cells.values() if c.attrs.get("dd-focal") == "1" and c.attrs.get("dd-deco") != "1"
    ]
    if len(focal) != 2:
        out.append(
            Finding(
                "LR-Y-dp-integration-001",
                f"{len(focal)} focal components; exactly 2",
                cell=focal[0].id if focal else None,
            )
        )
    return out
