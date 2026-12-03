"""Deployment: where software runs (PRD §12.4 #11, reference type-deployment.md).

Spec block `deployment.zones[].nodes[].artifacts[]` plus `deployment.paths[]`. Zones (environment or
network boundaries) sit side by side, dashed 4,4; infrastructure nodes stack inside them with a type
tag and an optional replica badge (`x3`); artifact chips (24px, name left, version right) are child
cells of their node, which grows with its chip count. Paths go through the orthogonal router:
cross-zone paths are link blue, in-zone paths muted, async / replication paths dashed.
"""

from __future__ import annotations

import re
from typing import Any

from ddraw import registry
from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec

BLOCK = "deployment"
MIN_W = 200
CHIP_H = 24
CHIP_GAP = 8
CHIP_Y = 52  # first chip, below the tag row and the node name
CHIP_X = 12  # chip inset inside the node
PAD_BOTTOM = 12
ZONE_PAD_X = 24
ZONE_TOP = 44  # zone label band
ZONE_BOTTOM = 32
ZONE_GAP = 56
ZONE_GAP_MAX = 128
NODE_GAP = 56  # between stacked nodes in a zone (room for a protocol:port label)


def _zones(spec: Spec) -> list[dict[str, Any]]:
    zones: list[dict[str, Any]] = spec.raw[BLOCK]["zones"]
    return zones


def _paths(spec: Spec) -> list[dict[str, Any]]:
    paths: list[dict[str, Any]] = spec.raw[BLOCK].get("paths", [])
    return paths


def _hosts(spec: Spec) -> dict[str, dict[str, Any]]:
    return {n["id"]: n for z in _zones(spec) for n in z["nodes"]}


def _pointers(spec: Spec) -> dict[str, str]:
    return {
        n["id"]: f"/{BLOCK}/zones/{i}/nodes/{j}"
        for i, z in enumerate(_zones(spec))
        for j, n in enumerate(z["nodes"])
    }


def prepare(spec: Spec) -> None:
    # Zones are drawn as decoration (dashed 4,4), so nodes keep no zone membership: the emitter would
    # otherwise nest them in standard (solid) zone containers.
    nodes: list[Node] = []
    zone_of: dict[str, str] = {}
    for z in _zones(spec):
        for n in z["nodes"]:
            zone_of[n["id"]] = z["id"]
            nodes.append(
                Node(
                    id=n["id"],
                    label=n["label"],
                    role=n.get("role", "backend"),
                    tag=n.get("kind", "").upper(),
                    focal=bool(n.get("focal", False)),
                    index=len(nodes),
                )
            )
    edges = []
    for i, p in enumerate(_paths(spec)):
        if p.get("focal"):
            kind = "accent"
        elif p.get("async"):
            kind = "async"
        elif zone_of.get(p["from"]) != zone_of.get(p["to"]):
            kind = "link"
        else:
            kind = "default"
        edges.append(
            Edge(id=f"p{i + 1}", src=p["from"], dst=p["to"], label=p.get("label", ""), kind=kind, index=i)
        )
    spec.nodes, spec.edges = nodes, edges


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-deployment-006",
                    f"deployment diagrams take zones, nodes and paths from the deployment block, not /{key}",
                    pointer=f"/{key}",
                    fix="move them into deployment.zones[].nodes[] and deployment.paths[]",
                )
            )
    budget = registry.type_budget(spec.type, spec.detail)
    zones = _zones(spec)
    if len(zones) > budget.get("zones", 3):
        out.append(
            Finding(
                "LR-B005",
                f"{len(zones)} zones; at most {budget.get('zones', 3)} for deployment",
                pointer=f"/{BLOCK}/zones",
                fix="split into one deployment diagram per environment",
            )
        )
    ids = [z["id"] for z in zones]
    for i, zid in enumerate(ids):
        if zid in ids[:i] or zid in _hosts(spec):
            out.append(Finding("SPEC-020", f"duplicate id {zid!r}", pointer=f"/{BLOCK}/zones/{i}/id"))
    ptr = _pointers(spec)
    chips = 0
    for nid, n in _hosts(spec).items():
        for k, a in enumerate(n.get("artifacts", [])):
            chips += 1
            if not a.get("version"):
                out.append(
                    Finding(
                        "LR-Y-deployment-001",
                        f"artifact {a['name']!r} on {nid!r} has no version",
                        pointer=f"{ptr[nid]}/artifacts/{k}/version",
                        severity="warn",
                        fix="add the deployed version (v2.4.1, 16.2); the version is why the chip exists",
                    )
                )
    for i, p in enumerate(_paths(spec)):
        if not p.get("label"):
            out.append(
                Finding(
                    "LR-Y-deployment-002",
                    f"network path {p['from']} → {p['to']} has no protocol:port label",
                    pointer=f"/{BLOCK}/paths/{i}/label",
                    severity="warn",
                    fix="label it with protocol and port, e.g. HTTPS:443 or TLS:5432",
                )
            )
    if chips > 9:
        out.append(
            Finding(
                "LR-Y-deployment-003",
                f"{chips} artifact chips; at most 9",
                pointer=f"/{BLOCK}/zones",
                fix="split into one deployment diagram per environment",
            )
        )
    stem = re.compile(r"^(.*?)[-_ ]?\d+$")
    for i, z in enumerate(_zones(spec)):
        seen: dict[str, int] = {}
        for n in z["nodes"]:
            m = stem.match(n["label"])
            if m and m.group(1):
                seen[m.group(1)] = seen.get(m.group(1), 0) + 1
        for name, count in seen.items():
            if count > 1:
                out.append(
                    Finding(
                        "LR-Y-deployment-004",
                        f"{count} nodes named {name!r} + number in zone {z['id']!r}: one node per replica",
                        pointer=f"/{BLOCK}/zones/{i}/nodes",
                        severity="warn",
                        fix=f'draw one {name!r} node with "replicas": {count}',
                    )
                )
    hosts = _hosts(spec).values()
    if len(_zones(spec)) == 1 and not any(n.get("replicas", 1) > 1 for n in hosts):
        out.append(
            Finding(
                "LR-Y-deployment-005",
                "one zone and no replica counts: no placement decision is visible",
                pointer=f"/{BLOCK}/zones",
                severity="warn",
                fix='show the environment or network boundaries and replicas, or use "type": "architecture"',
            )
        )
    return out


def _chip_need(ramp: dict[str, Any], a: dict[str, Any]) -> float:
    name = kit.width(a["name"], int(ramp["node"]), "sans")
    version = kit.width(a.get("version", ""), int(ramp["sublabel"]), "mono")
    return name + version + 8 + 8 + 16


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    hosts = _hosts(spec)
    need = 0.0
    for n in spec.nodes:
        host = hosts[n.id]
        tag_w = max(28, len(n.tag) * 7 * 0.62 + 10) if n.tag else 0
        badge_w = 28 if host.get("replicas", 1) > 1 else 0
        name = kit.width(n.label, int(ramp["node"]), "sans") + 2 * (max(tag_w, badge_w) + 16)
        chips = max((_chip_need(ramp, a) for a in host.get("artifacts", [])), default=0) + 2 * CHIP_X
        need = max(need, name, chips)
    w = max(MIN_W, -(-int(need) // 8) * 8)  # multiple of 8
    out: dict[str, PNode] = {}
    for n in spec.nodes:
        k = len(hosts[n.id].get("artifacts", []))
        h: float = CHIP_Y + k * CHIP_H + (k - 1) * CHIP_GAP + PAD_BOTTOM if k else 56
        treatment = "focal" if n.focal else {"store": "store", "external": "external"}.get(n.role, "backend")
        out[n.id] = PNode(node=n, box=Box(0, 0, w, h), treatment=treatment)
    return out


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    node_labels = {
        "focal": "FOCAL / PRIMARY",
        "backend": "INFRA NODE",
        "store": "STORE / STANDBY",
        "external": "MANAGED / CDN",
    }
    edge_labels = {
        "accent": "FOCAL PATH",
        "link": "CROSS-ZONE",
        "default": "IN-ZONE CALL",
        "async": "ASYNC / REPLICATION",
    }
    used = {pn.treatment for pn in page.nodes.values()}
    kinds = {pe.edge.kind for pe in page.edges}
    nodes = [(k, v) for k, v in node_labels.items() if k in used]
    edges = [(k, v) for k, v in edge_labels.items() if k in kinds]
    if len(nodes) <= 1 and len(edges) <= 1:
        return [], []
    return (nodes if len(nodes) > 1 else []), (edges if len(edges) > 1 else [])


def layout(page: Page, area: Box, fit: bool) -> None:
    spec, ramp = page.spec, page.ramp
    theme = kit.theme_of(page)
    zones = _zones(spec)
    hosts = _hosts(spec)
    w = max(pn.box.w for pn in page.nodes.values())
    zone_w = w + 2 * ZONE_PAD_X
    stacks = [
        sum(page.nodes[n["id"]].box.h for n in z["nodes"]) + NODE_GAP * (len(z["nodes"]) - 1) for z in zones
    ]
    zone_h = ZONE_TOP + max(stacks) + ZONE_BOTTOM
    n = len(zones)
    gap = float(ZONE_GAP)
    if n > 1 and not fit:
        gap = max(gap, min(ZONE_GAP_MAX, (area.w - n * zone_w) / (n - 1) // 4 * 4))
    total_w = n * zone_w + (n - 1) * gap
    if not fit and (total_w > area.w + 0.5 or zone_h > area.h + 0.5):
        raise kit.over_capacity(
            f"the deployment needs {total_w:.0f}×{zone_h:.0f}px; "
            f"the content area is {area.w:.0f}×{area.h:.0f}",
            "use doc-wide or fit, fewer artifact chips per node, or one diagram per environment",
        )
    x0 = kit.round4(area.x + (0 if fit else (area.w - total_w) / 2))
    y0 = kit.round4(area.y + (0 if fit else (area.h - zone_h) / 2))
    name_px = int(ramp["node"])
    for i, z in enumerate(zones):
        zx = x0 + i * (zone_w + gap)
        page.extras.append(
            ExtraCell(
                f"zone-{z['id']}",
                "zone",
                Box(zx, y0, zone_w, zone_h),
                label=kit.tracked(z["label"].upper(), 0.14),
                html=True,
                style=kit.box_style(
                    theme,
                    fill=("ink", 0.02),
                    stroke=("ink", 0.20),
                    stroke_width=0.8,
                    radius=int(theme.raw["radius"]["lg"]),
                    dashed="4 4",
                    extra=[
                        ("align", "left"),
                        ("verticalAlign", "top"),
                        ("spacingLeft", "16"),
                        ("spacingTop", "12"),
                        ("fontFamily", theme.font("mono")),
                        ("fontSize", "8"),
                        ("fontColor", theme.c("soft")),
                        ("pointerEvents", "0"),
                    ],
                ),
                z="back",
                user={"dd-id": z["id"]},
            )
        )
        y: float = y0 + ZONE_TOP + kit.round4((max(stacks) - stacks[i]) / 2)
        for host in z["nodes"]:
            pn = page.nodes[host["id"]]
            pn.box = Box(zx + ZONE_PAD_X, y, w, pn.box.h)
            _host(page, pn, hosts[pn.id], name_px)
            y += pn.box.h + NODE_GAP
    for pe, p in zip(sorted(page.edges, key=lambda e: e.edge.index), _paths(spec), strict=True):
        colour = {"link": "link", "accent": "accent"}.get(pe.edge.kind)
        if colour:
            pe.style_overrides.append(("fontColor", theme.c(colour)))
        if pe.edge.kind == "accent" and p.get("async"):
            pe.style_overrides += [("dashed", "1"), ("dashPattern", "5 4")]


def _host(page: Page, pn: PNode, host: dict[str, Any], name_px: int) -> None:
    theme = kit.theme_of(page)
    focal = pn.treatment == "focal"
    pn.style = styles.render(
        "",
        [
            *styles.treatment(theme, pn.treatment, page.spec.sketch),
            ("align", "center"),
            ("verticalAlign", "top"),
            ("spacing", "4"),
            ("spacingTop", "20"),
        ],
    )
    pn.label = (
        f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{name_px}px;'
        f'line-height:1.25">{kit.esc(pn.node.label)}</div>'
    )
    replicas = int(host.get("replicas", 1))
    if replicas > 1:
        text = f"x{replicas}"
        bw = max(28, kit.ceil4(kit.width(text, 7, "mono", 0.08) + 10))
        stroke = "accent" if focal else "ink"
        page.extras.append(
            ExtraCell(
                f"{pn.id}-replicas",
                "replicas",
                Box(pn.box.w - 8 - bw, 8, bw, 12),
                label=kit.tracked(text, 0.08),
                html=True,
                parent=pn.id,
                style=kit.box_style(
                    theme,
                    fill="none",
                    stroke=(stroke, 0.40),
                    stroke_width=0.8,
                    radius=2,
                    extra=[
                        ("fontFamily", theme.font("mono")),
                        ("fontSize", "7"),
                        ("fontColor", theme.c(stroke, 0.80)),
                        ("align", "center"),
                        ("verticalAlign", "middle"),
                        ("spacing", "0"),
                        ("movable", "0"),
                        ("resizable", "0"),
                    ],
                ),
                user={"dd-replicas": str(replicas)},
            )
        )
    sub_px = int(page.ramp["sublabel"])
    chip_w = pn.box.w - 2 * CHIP_X
    for k, a in enumerate(host.get("artifacts", [])):
        cid = f"{pn.id}-artifact-{k + 1}"
        page.extras.append(
            ExtraCell(
                cid,
                "artifact",
                Box(CHIP_X, CHIP_Y + k * (CHIP_H + CHIP_GAP), chip_w, CHIP_H),
                label=a["name"],
                parent=pn.id,
                style=kit.box_style(
                    theme,
                    fill=("ink", 0.05),
                    stroke="muted",
                    stroke_width=0.8,
                    radius=4,
                    extra=[
                        ("fontFamily", theme.font("sans")),
                        ("fontSize", str(name_px)),
                        ("fontColor", theme.c("ink")),
                        ("align", "left"),
                        ("verticalAlign", "middle"),
                        ("spacing", "0"),
                        ("spacingLeft", "8"),
                        ("whiteSpace", "nowrap"),
                    ],
                ),
                user={"dd-artifact": a["name"]},
            )
        )
        version = a.get("version", "")
        if version:
            vw = float(kit.ceil4(kit.width(version, sub_px, "mono") + 4))
            page.extras.append(
                ExtraCell(
                    f"{cid}-version",
                    "artifact-version",
                    Box(chip_w - 8 - vw, 0, vw, CHIP_H),
                    label=version,
                    parent=cid,
                    style=kit.text_style(theme, family="mono", size=sub_px, color="muted", align="right"),
                )
            )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    chips = [c for c in page.cells.values() if c.role == "artifact"]
    if len(chips) > 9:
        out.append(
            Finding("LR-Y-deployment-003", f"{len(chips)} artifact chips; at most 9", cell=chips[9].id)
        )
    versioned = {c.parent for c in page.cells.values() if c.role == "artifact-version" and c.text.strip()}
    for c in chips:
        if c.id not in versioned:
            out.append(
                Finding(
                    "LR-Y-deployment-001",
                    f"artifact chip {c.text.strip()!r} has no version",
                    cell=c.id,
                    severity="warn",
                )
            )
    return out
