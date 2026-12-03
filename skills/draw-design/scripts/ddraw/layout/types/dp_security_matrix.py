"""DP security matrix (PRD §12.4 #31, reference type-dp-security-matrix.md).

Spec block `dpSecurityMatrix`: roles (columns, ink banners) × platform components (rows, label
cells). Each component lists one access level per role from the closed vocabulary
`full | rw | read | none`; the level drives the cell's fill, stroke and text, `value` (or the
level's label) is the printed text. Every intersection is a node, id `<component>-<role>`
slugged, carrying `dd-meta-level`, so callouts can target a cell and the lint hook can re-check
the level styling. At most one focal cell (accent). No connectors anywhere.
"""

from __future__ import annotations

from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, Page, PNode
from ddraw.layout import axes, kit
from ddraw.layout.types import _gridcells as gc
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "dpSecurityMatrix"
SLUG = "dp-security-matrix"
LEVELS = ("full", "rw", "read", "none")
LABELS = {"full": "Full", "rw": "R/W", "read": "Read", "none": "No access"}
CORNER = ("Component", "vs. AD group")
GAP = 12  # component column → first role, and between roles
GAP_MIN = 8  # gutters shrink to this before the matrix is over capacity
ROW_GAP = 4
HEAD_GAP = 16  # header row → first data row
COMP_PREF, COMP_MIN = 208, 160
ROLE_PREF, ROLE_MIN = 148, 96

# level → (fill, stroke, stroke width, text colour, bold)
STYLE: dict[str, tuple[kit.Colour, kit.Colour, float, str, bool]] = {
    "full": (("ink", 0.08), ("ink", 0.12), 0.6, "ink", True),
    "rw": ("nodeFill", ("ink", 0.12), 0.6, "ink", False),
    "read": (("muted", 0.08), ("ink", 0.12), 0.6, "muted", False),
    "none": ("paper", ("ink", 0.12), 0.6, "soft", False),
    "focal": (("accent", 0.08), "accent", 1.2, "accent", True),
}


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def cell_id(component: str, role: str) -> str:
    return gc.node_id(component, role)


def _labels(block: dict[str, Any]) -> dict[str, str]:
    return {**LABELS, **block.get("labels", {})}


def _overrides(block: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return {(c["component"], c["role"]): c for c in block.get("cells", [])}


def _shape_ok(block: dict[str, Any]) -> bool:
    n = len(block.get("roles", []))
    return all(len(c["access"]) == n for c in block.get("components", []))


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    block = _block(spec)
    if not block or not _shape_ok(block):
        return
    over = _overrides(block)
    labels = _labels(block)
    nodes: list[Node] = []
    for comp in block["components"]:
        for role, level in zip(block["roles"], comp["access"], strict=True):
            o = over.get((comp["name"], role["name"]), {})
            nodes.append(
                Node(
                    id=cell_id(comp["name"], role["name"]),
                    label=str(o.get("value", labels[level])),
                    role="cell",
                    focal=bool(o.get("focal")),
                    meta={"level": level, "component": comp["name"], "group": role["name"]},
                    index=len(nodes),
                )
            )
    spec.nodes = nodes


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                f"LR-Y-{SLUG}-000",
                'dp-security-matrix diagrams need a "dpSecurityMatrix" block with roles and components',
                pointer=f"/{BLOCK}",
                fix=f"see references/type-{SLUG}.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    roles, comps = block["roles"], block["components"]
    budget = registry.type_budget(SLUG, spec.detail)
    for key, items, most, fix in (
        (
            "roles",
            roles,
            budget.get("roles", 6),
            "split into two matrices (e.g. human roles vs service accounts)",
        ),
        ("components", comps, budget.get("components", 14), "split by domain (storage, compute, governance)"),
    ):
        if len(items) > most:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-002",
                    f"{len(items)} {key}; at most {most} stay readable",
                    pointer=f"/{BLOCK}/{key}",
                    fix=fix,
                )
            )
        slugs = [gc.slug(x["name"]) for x in items]
        dupes = sorted({x["name"] for x in items if slugs.count(gc.slug(x["name"])) > 1})
        if dupes:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-004",
                    f"{key} names collide: {', '.join(dupes)}",
                    pointer=f"/{BLOCK}/{key}",
                    fix="name every role and component distinctly (cell ids are <component>-<role>)",
                )
            )
    for i, c in enumerate(comps):
        if len(c["access"]) != len(roles):
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-003",
                    f"{c['name']!r} lists {len(c['access'])} access levels; there are {len(roles)} roles",
                    pointer=f"/{BLOCK}/components/{i}/access",
                    fix="one level per role, in role order (use none for no access, never leave a gap)",
                )
            )
    role_names = {r["name"] for r in roles}
    comp_names = {c["name"] for c in comps}
    seen: set[tuple[str, str]] = set()
    focal = 0
    for i, c in enumerate(block.get("cells", [])):
        for key, names in (("component", comp_names), ("role", role_names)):
            if c[key] not in names:
                out.append(
                    Finding(
                        f"LR-Y-{SLUG}-005",
                        f"cell {key} {c[key]!r} is not one of the {key}s",
                        pointer=f"/{BLOCK}/cells/{i}/{key}",
                        fix=f"use a {key} name exactly as listed",
                    )
                )
        pos = (c["component"], c["role"])
        if pos in seen:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-005",
                    f"cell {c['component']} × {c['role']} is described twice",
                    pointer=f"/{BLOCK}/cells/{i}",
                    fix="merge the two entries",
                )
            )
        seen.add(pos)
        if c.get("focal"):
            focal += 1
            if focal == 2:
                out.append(
                    Finding(
                        f"LR-Y-{SLUG}-001",
                        "more than one focal cell; the matrix flags one critical access rule",
                        pointer=f"/{BLOCK}/cells/{i}/focal",
                        fix="keep focal on the one rule that distinguishes this platform",
                    )
                )
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-006",
                "a security matrix is drawn from the dpSecurityMatrix block; it has no nodes or connectors",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="remove nodes/edges; who talks to whom is a dp-integration diagram",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, 8, 8), treatment="focal" if n.focal else "mark") for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    block = _block(page.spec)
    return Legend(_keys(page, block), str(block.get("note", "")))


def cell_style(theme: Theme, level: str, name_px: int) -> str:
    fill, stroke, sw, colour, bold = STYLE[level]
    return kit.box_style(
        theme,
        fill=fill,
        stroke=stroke,
        stroke_width=sw,
        radius=4,
        extra=[
            ("fontFamily", theme.font("sans")),
            ("fontSize", str(name_px)),
            ("fontColor", kit.colour(theme, colour)),
            ("fontStyle", "1" if bold else "0"),
            ("align", "center"),
            ("verticalAlign", "middle"),
        ],
    )


def _keys(page: Page, block: dict[str, Any]) -> list[LegendEntry]:
    theme = kit.theme_of(page)
    labels = _labels(block)
    used: set[str] = set()
    focal: Node | None = None
    for n in page.spec.nodes:
        if n.focal:
            focal = n
        else:
            used.add(n.meta["level"])
    keys: list[LegendEntry] = []
    for lv in LEVELS:
        if lv in used:
            fill, stroke, sw, _, _ = STYLE[lv]
            keys.append(LegendEntry(lv, labels[lv], [gc.swatch(theme, fill, stroke, sw)]))
    if focal is not None:
        o = _overrides(block).get((focal.meta["component"], focal.meta["group"]), {})
        text = str(o.get("key", f"{focal.meta['component']} · {focal.meta['group']}"))
        fill, stroke, sw, _, _ = STYLE["focal"]
        keys.append(LegendEntry("focal", text, [gc.swatch(theme, fill, stroke, sw)]))
    return keys


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    roles: list[dict[str, Any]] = block["roles"]
    comps: list[dict[str, Any]] = block["components"]
    over = _overrides(block)
    name_px, sub_px = int(ramp["node"]), int(ramp["sublabel"])
    corner = block.get("corner", {})
    c_title, c_sub = str(corner.get("title", CORNER[0])), str(corner.get("sub", CORNER[1]))

    content_bottom = area.bottom

    row_h = max(36, kit.ceil4(name_px * 1.3 + 12 + 8))
    head_h = max(52, kit.ceil4(name_px * 1.3 + sub_px * 1.4 + 24))
    n_r, n_c = len(roles), len(comps)
    need_h = head_h + HEAD_GAP + n_c * row_h + (n_c - 1) * ROW_GAP
    if not fit and need_h > content_bottom - area.y:
        raise kit.over_capacity(
            f"{n_c} components need {need_h}px; the content area is {content_bottom - area.y:.0f}px tall",
            "use doc-wide, a print preset or fit, or split the matrix by domain",
            pointer=f"/{BLOCK}/components",
        )

    comp_need = max(
        gc.tw(c_title, name_px, "sans"),
        gc.tw(c_sub, sub_px, "mono"),
        *(
            gc.tw(c["name"], name_px, "sans") + (gc.tw(c["hint"], sub_px, "mono") + 8 if c.get("hint") else 0)
            for c in comps
        ),
    )
    comp_need = max(COMP_MIN, kit.ceil4(comp_need + 24))
    value_w = [gc.tw(n.label, name_px, "sans") for n in spec.nodes]
    sub_w = [gc.tw(str(o["sub"]), 8, "mono") for o in over.values() if o.get("sub")]
    role_need = max(
        *(gc.tw(r["name"], name_px, "sans") for r in roles),
        *(gc.tw(r.get("code", ""), sub_px, "mono", 0.04) for r in roles),
        *value_w,
        *sub_w,
    )
    role_need = max(ROLE_MIN, kit.ceil4(role_need + 16))
    comp_w, role_w = max(COMP_PREF, comp_need), max(ROLE_PREF, role_need)

    gap = GAP

    def total(cw: int, rw: int) -> int:
        return cw + gap + n_r * rw + (n_r - 1) * gap

    if not fit and total(comp_w, role_w) > area.w:
        for gap in (GAP, GAP_MIN):  # shrink columns towards their need first, then the gutters
            role_w = max(role_need, int((area.w - comp_w - gap - (n_r - 1) * gap) / n_r) // 4 * 4)
            if total(comp_w, role_w) > area.w:
                comp_w = max(comp_need, int(area.w - total(0, role_w)) // 4 * 4)
            if total(comp_w, role_w) <= area.w:
                break
        if total(comp_w, role_w) > area.w:
            raise kit.over_capacity(
                f"{n_r} roles need {total(comp_need, role_need)}px; the content area is {area.w:.0f}px wide",
                "use doc-wide or fit, shorten role names, or split the matrix",
                pointer=f"/{BLOCK}/roles",
            )

    x0 = float(area.x)
    y0 = float(area.y)
    rx = [x0 + comp_w + gap + j * (role_w + gap) for j in range(n_r)]
    hair = ("ink", 0.12)

    # Header: corner cell + one ink banner per role.
    page.extras.append(
        ExtraCell(
            "corner",
            "header",
            Box(x0, y0, comp_w, head_h),
            style=kit.box_style(theme, fill="nodeFill", stroke=hair, stroke_width=0.8, radius=6),
            z="back",
        )
    )
    two = y0 + (head_h - 32) // 8 * 4  # top of a two-line label (16 + 4 + 12), on the grid
    one = y0 + (head_h - 16) // 8 * 4
    page.extras.append(
        _text(theme, "corner-title", c_title, Box(x0, two, comp_w, 16), "sans", name_px, "ink")
    )
    page.extras.append(
        _text(theme, "corner-sub", c_sub, Box(x0, two + 20, comp_w, 12), "mono", sub_px, "muted", bold=False)
    )
    for j, role in enumerate(roles):
        page.extras.append(
            ExtraCell(
                f"role-{j + 1}",
                "header",
                Box(rx[j], y0, role_w, head_h),
                style=kit.box_style(theme, fill="ink", stroke="none", radius=6),
                z="back",
            )
        )
        code = str(role.get("code", ""))
        ny = two if code else one
        page.extras.append(
            _text(
                theme,
                f"role-{j + 1}-name",
                role["name"],
                Box(rx[j], ny, role_w, 16),
                "sans",
                name_px,
                "nodeFill",
            )
        )
        if code:
            page.extras.append(
                _text(
                    theme,
                    f"role-{j + 1}-code",
                    code,
                    Box(rx[j], two + 20, role_w, 12),
                    "mono",
                    sub_px,
                    "ruleSolid",
                    bold=False,
                )
            )

    # Rows: component label cell + one node per role.
    top = y0 + head_h + HEAD_GAP
    for i, comp in enumerate(comps):
        y = top + i * (row_h + ROW_GAP)
        page.extras.append(
            ExtraCell(
                f"comp-{i + 1}",
                "row-label",
                Box(x0, y, comp_w, row_h),
                style=kit.box_style(theme, fill="nodeFill", stroke=hair, stroke_width=0.8, radius=4),
                z="back",
            )
        )
        hint = str(comp.get("hint", ""))
        hw = gc.tw(hint, sub_px, "mono") if hint else 0
        page.extras.append(
            _text(
                theme,
                f"comp-{i + 1}-name",
                comp["name"],
                Box(x0 + 12, y, comp_w - 24 - (hw + 8 if hint else 0), row_h),
                "sans",
                name_px,
                "ink",
                align="left",
            )
        )
        if hint:
            page.extras.append(
                _text(
                    theme,
                    f"comp-{i + 1}-hint",
                    hint,
                    Box(x0 + comp_w - 12 - hw, y, hw, row_h),
                    "mono",
                    sub_px,
                    "muted",
                    align="right",
                    bold=False,
                )
            )
        for j, role in enumerate(roles):
            cid = cell_id(comp["name"], role["name"])
            pn = page.nodes[cid]
            pn.box = Box(rx[j], y, role_w, row_h)
            level = "focal" if pn.node.focal else str(pn.node.meta["level"])
            pn.style = cell_style(theme, level, name_px)
            o = over.get((comp["name"], role["name"]), {})
            label = kit.esc(pn.node.label)
            if o.get("sub"):
                label += (
                    f'<div style="font-family:{theme.font("mono")};font-size:8px;font-weight:normal;'
                    f'line-height:1.3">{kit.esc(str(o["sub"]))}</div>'
                )
            pn.label = label


def _text(
    theme: Theme,
    cid: str,
    text: str,
    box: Box,
    family: str,
    px: int,
    colour: kit.Colour,
    *,
    align: str = "center",
    bold: bool = True,
) -> ExtraCell:
    return axes.text(
        theme,
        cid,
        text,
        box,
        role="header-text",
        family=family,
        size=px,
        color=colour,
        align=align,
        bold=bold,
    )


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    if ctx.theme is None:
        return []
    theme = ctx.theme
    want = {lv: kit.colour(theme, STYLE[lv][0]).lower() for lv in (*LEVELS, "focal")}
    accent = {theme.c("accent", k / 20).lower() for k in range(1, 21)} | {theme.c("accent").lower()}
    accent.add(want["focal"])
    out: list[Finding] = []
    focal = []
    for c in page.cells.values():
        if c.edge and c.attrs.get("dd-deco") != "1":
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-012",
                    "a security matrix has no connectors",
                    cell=c.id,
                    fix="remove the edge; access lives in the cells",
                )
            )
            continue
        level = c.attrs.get("dd-meta-level")
        if level is None or c.attrs.get("dd-deco") == "1":
            continue
        fill = c.style.get("fillColor", "").lower()
        if c.attrs.get("dd-focal") == "1" or (fill in accent and fill != want.get(level)):
            focal.append(c)
            continue
        if fill != want.get(level, ""):
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-010",
                    f"cell fill {fill or 'none'} does not match its {level!r} level",
                    cell=c.id,
                    fix="the level drives the styling; change dd-meta-level or rebuild from the spec",
                )
            )
    if len(focal) > 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-011",
                f"{len(focal)} accent cells; the matrix flags one critical access rule",
                cell=focal[1].id,
                fix="keep the accent on one cell",
            )
        )
    return out
