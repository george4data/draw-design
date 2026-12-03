"""Architecture delta: two synchronized topology snapshots and a change ledger (PRD §12.4 #34,
reference type-architecture-delta.md).

Spec block `architectureDelta`: `components[]` and `relations[]`, each with a stable id and a
status. Three panels read left to right: Before · Changes · After. Both topology panels share one
grid (`at: [col, row]`, After reuses Before coordinates unless `atAfter` moves a component), so the
mental map stays put. Every component present in a snapshot is a node (`before-<id>`,
`after-<id>`); every relation present in a snapshot is an edge routed inside its panel. Statuses are
encoded by text plus a shape or line treatment, never by colour alone: removed = dashed outline,
added = double outline, changed = inset rule, moved = dotted outline, rewired = dotted connector.
The ledger is generated from the statuses (one entry per change) and the status key is drawn below
the panels. The accent is reserved for the one `focal` component.

Iff-rules (upstream verifier): moved ⇔ the position differs; changed ⇔ the signature (label,
sublabel / relation label) differs; rewired ⇔ the ordered endpoints differ.
"""

from __future__ import annotations

from typing import Any

from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec

BLOCK = "architectureDelta"
SNAPS = ("before", "after")
NODE_MIN_W = 160
NODE_H = 72
GX = 48  # column gap inside a panel
GY = 48  # row gap inside a panel (room for a relation label beside a vertical connector)
PANEL_HEAD = 72  # panel title + note + gap
PANEL_GAP = 64  # between panels (a hairline divider runs down the middle)
LEDGER_MIN_W = 288
ENTRY_LINE = 20
KEY_H = 48
GLYPH = {"unchanged": "=", "added": "+", "removed": "−", "changed": "~", "moved": "↔", "rewired": "⇢"}
WORDS = {
    "unchanged": "UNCHANGED",
    "added": "ADDED",
    "removed": "REMOVED",
    "changed": "CHANGED",
    "moved": "MOVED",
    "changed-moved": "CHANGED · MOVED",
    "rewired": "REWIRED",
    "changed-rewired": "CHANGED · REWIRED",
}
COMPONENT_DASH = {"removed": "4 4", "moved": "1 3", "changed-moved": "1 3"}
RELATION_DASH = {"removed": "6 4", "rewired": "1 3", "changed-rewired": "1 3"}


# ---------------------------------------------------------------- spec access


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _components(spec: Spec) -> list[dict[str, Any]]:
    comps: list[dict[str, Any]] = _block(spec)["components"]
    return comps


def _relations(spec: Spec) -> list[dict[str, Any]]:
    rels: list[dict[str, Any]] = _block(spec).get("relations", [])
    return rels


def _in(snap: str, status: str) -> bool:
    return not (snap == "before" and status == "added") and not (snap == "after" and status == "removed")


def _pos(c: dict[str, Any], snap: str) -> tuple[int, int]:
    at = c.get("atAfter", c["at"]) if snap == "after" else c["at"]
    return int(at[0]), int(at[1])


def _sig(c: dict[str, Any], snap: str) -> tuple[str, str]:
    if snap == "after":
        return c.get("labelAfter", c["label"]), c.get("sublabelAfter", c.get("sublabel", ""))
    return c["label"], c.get("sublabel", "")


def _ends(r: dict[str, Any], snap: str) -> tuple[str, str]:
    if snap == "after":
        return r.get("fromAfter", r["from"]), r.get("toAfter", r["to"])
    return r["from"], r["to"]


def _rel_label(r: dict[str, Any], snap: str) -> str:
    return str(r.get("labelAfter", r.get("label", "")) if snap == "after" else r.get("label", ""))


def changes(spec: Spec) -> list[tuple[str, str, str]]:
    """Ledger rows (WORD, target id, explanation), components first, in declaration order."""
    comps = {c["id"]: c for c in _components(spec)}

    def name(cid: str, snap: str) -> str:
        c = comps.get(cid)
        return _sig(c, snap)[0] if c else cid

    out: list[tuple[str, str, str]] = []
    for c in _components(spec):
        st, cid = c["status"], c["id"]
        override = c.get("change", "")
        if st == "added":
            out.append(("ADDED", cid, override or f"Introduce {name(cid, 'after')}"))
        elif st == "removed":
            out.append(("REMOVED", cid, override or f"Retire {name(cid, 'before')}"))
        if st in ("changed", "changed-moved"):
            (l0, s0), (l1, s1) = _sig(c, "before"), _sig(c, "after")
            text = f"{l0} → {l1}" if l0 != l1 else f"{l0}: {s0} → {s1}"
            out.append(("CHANGED", cid, override or text))
        if st in ("moved", "changed-moved"):
            (c0, r0), (c1, r1) = _pos(c, "before"), _pos(c, "after")
            way = []
            if c1 != c0:
                way.append("right" if c1 > c0 else "left")
            if r1 != r0:
                way.append("down" if r1 > r0 else "up")
            text = f"{name(cid, 'after')} moves {' and '.join(way) or 'in place'}"
            out.append(("MOVED", cid, text if st == "changed-moved" or not override else override))
    for r in _relations(spec):
        st, rid = r["status"], r["id"]
        override = r.get("change", "")
        (f0, t0), (f1, t1) = _ends(r, "before"), _ends(r, "after")
        if st == "added":
            out.append(("ADDED", rid, override or f"{name(f1, 'after')} → {name(t1, 'after')}"))
        elif st == "removed":
            out.append(("REMOVED", rid, override or f"{name(f0, 'before')} → {name(t0, 'before')}"))
        if st in ("changed", "changed-rewired"):
            text = f"{rid}: {_rel_label(r, 'before') or '—'} → {_rel_label(r, 'after') or '—'}"
            out.append(("CHANGED", rid, override or text))
        if st in ("rewired", "changed-rewired"):
            if f0 == f1:
                text = f"{name(f0, 'before')}: {name(t0, 'before')} → {name(t1, 'after')}"
            elif t0 == t1:
                text = f"{name(f0, 'before')} → {name(f1, 'after')} into {name(t0, 'before')}"
            else:
                old = f"{name(f0, 'before')} → {name(t0, 'before')}"
                new = f"{name(f1, 'after')} → {name(t1, 'after')}"
                text = f"{old} becomes {new}"
            out.append(("REWIRED", rid, text if st == "changed-rewired" or not override else override))
    return out


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    comps = _components(spec)
    present = {snap: {c["id"] for c in comps if _in(snap, c["status"])} for snap in SNAPS}
    nodes: list[Node] = []
    edges: list[Edge] = []
    for snap in SNAPS:
        for c in comps:
            if not _in(snap, c["status"]):
                continue
            label, sub = _sig(c, snap)
            nodes.append(
                Node(
                    id=f"{snap}-{c['id']}",
                    label=label,
                    sublabel=sub,
                    role="backend",
                    focal=bool(c.get("focal", False)),
                    index=len(nodes),
                    meta={"snapshot": snap, "object": c["id"], "status": c["status"]},
                )
            )
        for r in _relations(spec):
            if not _in(snap, r["status"]):
                continue
            a, b = _ends(r, snap)
            if a not in present[snap] or b not in present[snap]:
                continue  # LR-Y-architecture-delta-004 reports it
            label = _rel_label(r, snap)
            word = WORDS[r["status"]] if r["status"] != "unchanged" else ""
            text = f"{r['id']} · {word or label}" if (word or label) else r["id"]
            edges.append(
                Edge(
                    id=f"{snap}-{r['id']}", src=f"{snap}-{a}", dst=f"{snap}-{b}", label=text, index=len(edges)
                )
            )
    spec.nodes, spec.edges = nodes, edges


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-architecture-delta-010",
                    f"architecture-delta takes components and relations from its block, not /{key}",
                    pointer=f"/{key}",
                    fix="move them into architectureDelta.components[] and relations[]",
                )
            )
    comps = _components(spec)
    by_id = {c["id"]: c for c in comps}
    present = {snap: {c["id"] for c in comps if _in(snap, c["status"])} for snap in SNAPS}
    base = f"/{BLOCK}/components"
    for i, c in enumerate(comps):
        st, ptr = c["status"], f"{base}/{i}"
        if st in ("added", "removed"):
            for key in ("atAfter", "labelAfter", "sublabelAfter"):
                if key in c:
                    out.append(
                        Finding(
                            "LR-Y-architecture-delta-001",
                            f"{c['id']!r} is {st}; it exists in one snapshot only, so {key} has no meaning",
                            pointer=f"{ptr}/{key}",
                            fix=f"remove {key} (`at` is its position in the snapshot it lives in)",
                        )
                    )
            continue
        moved = _pos(c, "before") != _pos(c, "after")
        if moved != (st in ("moved", "changed-moved")):
            out.append(
                Finding(
                    "LR-Y-architecture-delta-001",
                    f"{c['id']!r} is {st} but its position "
                    + ("changes" if moved else "is the same in both snapshots"),
                    pointer=f"{ptr}/status",
                    fix="moved ⇔ atAfter differs from at: fix the status or the coordinates",
                )
            )
        changed = _sig(c, "before") != _sig(c, "after")
        if changed != (st in ("changed", "changed-moved")):
            out.append(
                Finding(
                    "LR-Y-architecture-delta-002",
                    f"{c['id']!r} is {st} but its signature (label, sublabel) "
                    + ("differs" if changed else "is identical in both snapshots"),
                    pointer=f"{ptr}/status",
                    fix="changed ⇔ labelAfter / sublabelAfter differ: fix the status or the attributes",
                )
            )
    ids = [c["id"] for c in comps]
    for i, r in enumerate(_relations(spec)):
        st, ptr = r["status"], f"/{BLOCK}/relations/{i}"
        if r["id"] in ids or r["id"] in [x["id"] for x in _relations(spec)[:i]]:
            out.append(
                Finding(
                    "LR-Y-architecture-delta-009",
                    f"relation id {r['id']!r} is already used; ids are stable and unique across kinds",
                    pointer=f"{ptr}/id",
                    fix="give the relation its own id (r1, r2 …)",
                )
            )
        for snap in SNAPS:
            if not _in(snap, st):
                continue
            for end in _ends(r, snap):
                if end not in by_id:
                    out.append(
                        Finding(
                            "LR-Y-architecture-delta-004",
                            f"relation {r['id']!r} names unknown component {end!r}",
                            pointer=ptr,
                            fix="use a component id",
                        )
                    )
                elif end not in present[snap]:
                    out.append(
                        Finding(
                            "LR-Y-architecture-delta-004",
                            f"relation {r['id']!r} is in the {snap} snapshot but {end!r} is not",
                            pointer=f"{ptr}/status",
                            fix=f"a relation to a {by_id[end]['status']} component is removed, added or "
                            "rewired",
                        )
                    )
        if st in ("added", "removed"):
            for key in ("fromAfter", "toAfter", "labelAfter"):
                if key in r:
                    out.append(
                        Finding(
                            "LR-Y-architecture-delta-003",
                            f"relation {r['id']!r} is {st}; {key} has no meaning",
                            pointer=f"{ptr}/{key}",
                            fix=f"remove {key}",
                        )
                    )
            continue
        rewired = _ends(r, "before") != _ends(r, "after")
        if rewired != (st in ("rewired", "changed-rewired")):
            out.append(
                Finding(
                    "LR-Y-architecture-delta-003",
                    f"relation {r['id']!r} is {st} but its endpoints "
                    + ("change" if rewired else "are the same in both snapshots"),
                    pointer=f"{ptr}/status",
                    fix="rewired ⇔ fromAfter / toAfter differ: fix the status or the endpoints",
                )
            )
        changed = _rel_label(r, "before") != _rel_label(r, "after")
        if changed != (st in ("changed", "changed-rewired")):
            out.append(
                Finding(
                    "LR-Y-architecture-delta-002",
                    f"relation {r['id']!r} is {st} but its label "
                    + ("differs" if changed else "is identical in both snapshots"),
                    pointer=f"{ptr}/status",
                    fix="changed ⇔ labelAfter differs: fix the status or the label",
                )
            )
    rows = changes(spec)
    if len(rows) > 8:
        out.append(
            Finding(
                "LR-Y-architecture-delta-005",
                f"{len(rows)} ledger entries; at most 8",
                pointer=f"/{BLOCK}",
                fix="split the migration into named subsystems or phases; never drop changes to fit",
            )
        )
    if not rows:
        out.append(
            Finding(
                "LR-Y-architecture-delta-007",
                "nothing changes between the snapshots",
                pointer=f"/{BLOCK}",
                severity="warn",
                fix='one snapshot is an "architecture" diagram',
            )
        )
    for snap in SNAPS:
        seen: dict[tuple[int, int], str] = {}
        for i, c in enumerate(comps):
            if not _in(snap, c["status"]):
                continue
            p = _pos(c, snap)
            if p in seen:
                out.append(
                    Finding(
                        "LR-Y-architecture-delta-006",
                        f"{c['id']!r} and {seen[p]!r} share cell {list(p)} in the {snap} snapshot",
                        pointer=f"{base}/{i}/{'atAfter' if snap == 'after' and 'atAfter' in c else 'at'}",
                        fix="give each component its own grid cell",
                    )
                )
            seen[p] = c["id"]
    focal = [i for i, c in enumerate(comps) if c.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-architecture-delta-008",
                f"{len(focal)} focal components; the accent marks the one editorial focus",
                pointer=f"{base}/{focal[1]}/focal",
                fix="keep focal on the one component the migration is about",
            )
        )
    return out


def _eyebrow(c: dict[str, Any]) -> str:
    st = c["status"]
    glyph = GLYPH.get(st.split("-")[-1] if st != "changed-moved" else "changed", "=")
    return f"{glyph} {c['id']} · {WORDS[st]}"


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    need = float(NODE_MIN_W)
    for c in _components(spec):
        for snap in SNAPS:
            label, sub = _sig(c, snap)
            need = max(
                need,
                kit.width(label, int(ramp["node"]), "sans") + 32,
                kit.width(sub, int(ramp["sublabel"]), "mono") + 32,
                kit.width(_eyebrow(c), 8, "mono", 0.08) + 32,
            )
    w = -(-int(need) // 8) * 8
    # One treatment for every component: status, not treatment, is the visual variable here, and the
    # bespoke status key replaces the auto legend.
    return {n.id: PNode(node=n, box=Box(0, 0, w, NODE_H), treatment="backend") for n in spec.nodes}


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    return [], []


def layout(page: Page, area: Box, fit: bool) -> None:
    spec, ramp = page.spec, page.ramp
    theme = kit.theme_of(page)
    comps = _components(spec)
    block = _block(spec)
    w = next(iter(page.nodes.values())).box.w
    cols = 1 + max(_pos(c, s)[0] for c in comps for s in SNAPS if _in(s, c["status"]))
    rows = 1 + max(_pos(c, s)[1] for c in comps for s in SNAPS if _in(s, c["status"]))
    panel_w = cols * w + (cols - 1) * GX
    grid_h = rows * NODE_H + (rows - 1) * GY
    entries = changes(spec)
    text_px = int(ramp["node"])
    led_w = float(
        kit.ceil4(
            max([LEDGER_MIN_W] + [min(360, kit.width(t, text_px, "sans") + 48) for _w, _i, t in entries])
        )
    )
    text_w = led_w - 48
    lines = [1 if kit.width(t, text_px, "sans") <= text_w else 2 for _w, _i, t in entries]
    entry_h = [16 + 8 + n * ENTRY_LINE + 16 for n in lines]
    unchanged = [_sig(c, "before")[0] for c in comps if c["status"] == "unchanged"]
    unchanged += [r["id"] for r in _relations(spec) if r["status"] == "unchanged"]
    preserved = " · ".join(unchanged)
    pres_lines = 1 if kit.width(preserved, text_px, "sans") <= led_w else 2
    ledger_h = sum(entry_h) + (24 + 16 + pres_lines * ENTRY_LINE if preserved else 0)
    body_h = float(max(grid_h, ledger_h))
    total_w = 2 * panel_w + led_w + 2 * PANEL_GAP
    total_h = PANEL_HEAD + body_h + 24 + KEY_H
    if not fit and (total_w > area.w + 0.5 or total_h > area.h + 0.5):
        raise kit.over_capacity(
            f"the comparison needs {total_w:.0f}×{total_h:.0f}px; "
            f"the content area is {area.w:.0f}×{area.h:.0f}",
            "use fit or a print preset, fewer grid rows / columns, or split the migration by subsystem",
            pointer=f"/{BLOCK}",
        )
    x0 = kit.round4(area.x + (0 if fit else (area.w - total_w) / 2))
    y0 = kit.round4(area.y + (0 if fit else (area.h - total_h) / 2))
    px = {"before": x0, "ledger": x0 + panel_w + PANEL_GAP, "after": x0 + panel_w + 2 * PANEL_GAP + led_w}
    gy = y0 + PANEL_HEAD

    # Panel headers and dividers.
    n_comp = sum(1 for c in comps if c["status"] != "unchanged")
    n_rel = sum(1 for r in _relations(spec) if r["status"] != "unchanged")
    heads = {
        "before": (block.get("before", {}).get("label", "Before"), block.get("before", {}).get("note", "")),
        "ledger": ("Changes", f"{n_comp} components · {n_rel} relationships"),
        "after": (block.get("after", {}).get("label", "After"), block.get("after", {}).get("note", "")),
    }
    for key, (title, note) in heads.items():
        pw = led_w if key == "ledger" else panel_w
        page.extras.append(
            ExtraCell(
                f"{key}-title",
                "panel-title",
                Box(px[key], y0, pw, 24),
                label=title,
                style=kit.text_style(theme, family="sans", size=16, color="ink", bold=True, align="left"),
            )
        )
        if note:
            page.extras.append(
                ExtraCell(
                    f"{key}-note",
                    "panel-note",
                    Box(px[key], y0 + 28, pw, 20),
                    label=note,
                    style=kit.text_style(theme, family="sans", size=12, color="muted", align="left"),
                )
            )
    for k, x in enumerate((px["ledger"] - PANEL_GAP / 2, px["after"] - PANEL_GAP / 2)):
        page.extras.append(
            ExtraCell(
                f"divider-{k + 1}",
                "divider",
                Box(x - 4, y0, 8, PANEL_HEAD + body_h),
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

    # Components in both snapshots, on the shared grid.
    for snap in SNAPS:
        for c in comps:
            if not _in(snap, c["status"]):
                continue
            col, row = _pos(c, snap)
            pn = page.nodes[f"{snap}-{c['id']}"]
            pn.box = Box(px[snap] + col * (w + GX), gy + row * (NODE_H + GY), w, NODE_H)
            _dress(page, pn, c)
    for pe in page.edges:
        status = next(r["status"] for r in _relations(spec) if pe.edge.id.split("-", 1)[1] == r["id"])
        if status in RELATION_DASH:
            pe.style_overrides += [("dashed", "1"), ("dashPattern", RELATION_DASH[status])]
        if status == "added":
            pe.style_overrides += [("strokeColor", theme.c("ink")), ("strokeWidth", "1.4")]
        if status == "removed":
            pe.style_overrides.append(("strokeColor", theme.c("soft")))

    # Ledger.
    ly = gy
    lx = px["ledger"]
    for k, (word, target, text) in enumerate(entries):
        eh = entry_h[k]
        page.extras.append(
            ExtraCell(
                f"ledger-{k + 1}-number",
                "ledger-number",
                Box(lx, ly + 12, 32, 16),
                label=f"{k + 1:02d}",
                style=kit.text_style(theme, family="mono", size=11, color="soft", align="left"),
            )
        )
        page.extras.append(
            ExtraCell(
                f"ledger-{k + 1}-change",
                "ledger-change",
                Box(lx + 48, ly + 12, text_w, 12),
                label=kit.tracked(f"{word} · {target}", 0.08),
                html=True,
                style=kit.text_style(theme, family="mono", size=8, color="soft", align="left"),
                user={"dd-change": word, "dd-target": target},
            )
        )
        page.extras.append(
            ExtraCell(
                f"ledger-{k + 1}-text",
                "ledger-text",
                Box(lx + 48, ly + 32, text_w, lines[k] * ENTRY_LINE),
                label=text,
                style=kit.text_style(
                    theme, family="sans", size=text_px, color="ink", align="left", valign="top", wrap=True
                ),
            )
        )
        if k < len(entries) - 1:
            page.extras.append(
                ExtraCell(
                    f"ledger-{k + 1}-rule",
                    "ledger-rule",
                    Box(lx + 48, ly + eh - 4, text_w, 8),
                    style=kit.line_style(theme, ("ink", 0.12), 0.8),
                    z="back",
                )
            )
        ly += eh
    if preserved:
        page.extras.append(
            ExtraCell(
                "ledger-preserved-label",
                "ledger-preserved",
                Box(lx, ly + 24, led_w, 12),
                label=kit.tracked("PRESERVED", 0.14),
                html=True,
                style=kit.text_style(theme, family="mono", size=8, color="soft", align="left"),
            )
        )
        page.extras.append(
            ExtraCell(
                "ledger-preserved-text",
                "ledger-preserved",
                Box(lx, ly + 40, led_w, pres_lines * ENTRY_LINE),
                label=preserved,
                style=kit.text_style(
                    theme, family="sans", size=text_px, color="muted", align="left", valign="top", wrap=True
                ),
            )
        )

    # Status key (replaces the legend strip: statuses are not node treatments).
    ky = gy + body_h + 24
    page.extras.append(
        ExtraCell(
            "key-rule",
            "key",
            Box(x0, ky - 4, total_w, 8),
            style=kit.line_style(theme, ("ink", 0.12), 0.8),
            z="back",
        )
    )
    used = {"unchanged"} | {s for c in comps for s in c["status"].split("-")}
    used |= {s for r in _relations(spec) for s in r["status"].split("-")}
    kx = float(x0)
    for st in ("unchanged", "added", "removed", "changed", "moved", "rewired"):
        if st not in used:
            continue
        sw = Box(kx, ky + 20, 28, 16)
        if st == "rewired":
            page.extras.append(
                ExtraCell(
                    "key-rewired",
                    "key-swatch",
                    sw,
                    style=kit.polyline_style(
                        theme, "muted", 1.0, dashed=RELATION_DASH["rewired"], end_arrow="block"
                    ),
                    points=[(sw.x, sw.cy), (sw.right, sw.cy)],
                )
            )
        else:
            page.extras.append(
                ExtraCell(
                    f"key-{st}",
                    "key-swatch",
                    sw,
                    style=kit.box_style(
                        theme,
                        fill="nodeFill",
                        stroke="ink",
                        stroke_width=1.0,
                        radius=4,
                        dashed=COMPONENT_DASH.get(st, ""),
                    ),
                )
            )
            if st == "added":
                page.extras.append(
                    ExtraCell(
                        "key-added-inner",
                        "key-swatch",
                        Box(4, 4, 20, 8),
                        parent="key-added",
                        style=kit.box_style(theme, fill="none", stroke="ink", stroke_width=0.8, radius=2),
                    )
                )
            if st == "changed":
                page.extras.append(
                    ExtraCell(
                        "key-changed-rule",
                        "key-swatch",
                        Box(0, 0, 4, 16),
                        parent="key-changed",
                        style=kit.box_style(theme, fill="ink", stroke="none", radius=0),
                    )
                )
        label = f"{GLYPH[st]} {st.capitalize()}"
        lw = kit.ceil4(kit.width(label, 12, "sans") + 8)
        page.extras.append(
            ExtraCell(
                f"key-{st}-label",
                "key-label",
                Box(kx + 36, ky + 20, lw, 16),
                label=label,
                style=kit.text_style(theme, family="sans", size=12, color="muted", align="left"),
            )
        )
        kx += 36 + lw + 32
    stats = f"{len(comps)} components · {len(_relations(spec))} relationships · {len(entries)} changes"
    sw_ = kit.ceil4(kit.width(stats, 9, "mono", 0.04) + 8)
    if x0 + total_w - sw_ >= kx:
        page.extras.append(
            ExtraCell(
                "key-stats",
                "key-stats",
                Box(x0 + total_w - sw_, ky + 20, sw_, 16),
                label=stats,
                style=kit.text_style(theme, family="mono", size=9, color="soft", align="right"),
            )
        )


def _dress(page: Page, pn: PNode, c: dict[str, Any]) -> None:
    theme = kit.theme_of(page)
    st = c["status"]
    focal = pn.node.focal
    pn.style = kit.box_style(
        theme,
        fill=("accent", 0.08) if focal else "nodeFill",
        stroke="accent" if focal else "ink",
        stroke_width=1.2 if focal else 1.0,
        dashed=COMPONENT_DASH.get(st, ""),
        extra=[
            ("align", "left"),
            ("verticalAlign", "middle"),
            ("spacing", "4"),
            ("spacingLeft", "12"),
            ("fontColor", theme.c("ink")),
        ],
    )
    eb = theme.c("accent") if focal else theme.c("soft")
    sp = int(page.ramp["sublabel"])
    pn.label = (
        f'<div style="font-family:{theme.font("mono")};font-size:8px;letter-spacing:0.08em;'
        f'line-height:1.4;color:{eb}">{kit.esc(_eyebrow(c))}</div>'
        f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{int(page.ramp["node"])}px;'
        f'line-height:1.3;margin-top:4px;color:{theme.c("ink")}">{kit.esc(pn.node.label)}</div>'
    )
    if pn.node.sublabel:
        pn.label += (
            f'<div style="font-family:{theme.font("mono")};font-size:{sp}px;line-height:1.5;'
            f'margin-top:2px;color:{theme.c("muted")}">{kit.esc(pn.node.sublabel)}</div>'
        )
    if st in ("changed", "changed-moved"):
        page.extras.append(
            ExtraCell(
                f"{pn.id}-changed",
                "changed-rule",
                Box(0, 4, 4, NODE_H - 8),
                parent=pn.id,
                style=kit.box_style(theme, fill="accent" if focal else "ink", stroke="none", radius=0),
                user={"dd-status": "changed"},
            )
        )
    if st == "added":
        page.extras.append(
            ExtraCell(
                f"{pn.id}-added",
                "added-outline",
                Box(4, 4, pn.box.w - 8, NODE_H - 8),
                parent=pn.id,
                style=kit.box_style(theme, fill="none", stroke="ink", stroke_width=0.8, radius=4),
                user={"dd-status": "added"},
            )
        )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    """Both panels must keep the mental map: an object in both snapshots that is not `moved` sits at
    the same panel-relative position."""
    out: list[Finding] = []
    nodes = {
        c.attrs.get("dd-id", ""): c
        for c in page.cells.values()
        if c.attrs.get("dd-meta-snapshot") and c.abs_box is not None
    }
    before = [c for k, c in nodes.items() if k.startswith("before-")]
    origin = {}
    for snap in SNAPS:
        title = page.cells.get(f"dd-{snap}-title")
        if title is None or title.abs_box is None:
            return out
        origin[snap] = (title.abs_box.x, title.abs_box.y)
    (bx, by), (ax, ay) = origin["before"], origin["after"]
    for c in before:
        oid = c.attrs.get("dd-meta-object", "")
        twin = nodes.get(f"after-{oid}")
        status = c.attrs.get("dd-meta-status", "")
        if twin is None or c.abs_box is None or twin.abs_box is None or "moved" in status:
            continue
        if (round(c.abs_box.x - bx), round(c.abs_box.y - by)) != (
            round(twin.abs_box.x - ax),
            round(twin.abs_box.y - ay),
        ):
            out.append(
                Finding(
                    "LR-Y-architecture-delta-001",
                    f"{oid!r} sits at a different place in After but is not marked moved",
                    cell=twin.id,
                    severity="warn",
                    fix="put it back on its Before coordinates, or mark it moved",
                )
            )
    return out
