"""Quadrant (PRD §12.4 #18, reference type-quadrant.md): a 2×2 of positioned items, or (variant
`consultant`) four named scenario cells across two double-ended drivers.

Standard: one node per item, a transparent box on the 4px grid holding the item's dot (a data
mark at its exact position, `dd-x` / `dd-y`) and its label, so callouts and the accent budget see
the item. Consultant: one node per scenario cell. The axis cross, arrowheads, tip words, quadrant
names and the focal-quadrant tint are decoration.
"""

from __future__ import annotations

import re
from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import axes, kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "quadrant"
CORNERS = ("tl", "tr", "bl", "br")
AXIS_GAP = 3  # an item this close to 50 (in axis units) reads as sitting on the cross
MODIFIERS = {"HIGH", "LOW", "MORE", "LESS", "HI", "LO"}
WORD_PX = 9  # tip words and quadrant names: eyebrow role, tracked 0.18em
LABEL_GAP = 8  # dot edge → label


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def is_consultant(spec: Spec) -> bool:
    return spec.raw.get("variant") == "consultant"


def ends(word: str | list[str]) -> tuple[str, str]:
    """`"Effort"` → ("", "EFFORT") (single-ended); `["Human", "AI"]` → ("HUMAN", "AI")."""
    if isinstance(word, list):
        return word[0].upper(), word[1].upper()
    return "", word.upper()


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    block = _block(spec)
    if not block:
        return
    if is_consultant(spec):
        spec.nodes = [
            Node(id=c["id"], label=c["title"], role="scenario", focal=bool(c.get("focal")), index=i)
            for i, c in enumerate(block.get("cells", []))
        ]
    else:
        spec.nodes = [
            Node(id=it["id"], label=it["label"], role="item", focal=bool(it.get("focal")), index=i)
            for i, it in enumerate(block.get("items", []))
        ]


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                "LR-Y-quadrant-000",
                'quadrant diagrams need a "quadrant" block with x, y and items (or cells)',
                pointer="/quadrant",
                fix="see references/type-quadrant.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-quadrant-006",
                "quadrants are drawn from the quadrant block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="move items into quadrant.items and remove nodes/edges",
            )
        )
    for axis in ("x", "y"):
        for word in ends(block[axis]):
            if word in MODIFIERS:
                out.append(
                    Finding(
                        "LR-Y-quadrant-005",
                        f"axis word {word!r} is a modifier, not a name",
                        pointer=f"/quadrant/{axis}",
                        severity="warn",
                        fix="name the dimension in one word (EFFORT, IMPACT), no HIGH / LOW",
                    )
                )
    return out + (_check_consultant(spec, block) if is_consultant(spec) else _check_standard(spec, block))


def _check_standard(spec: Spec, block: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    if "cells" in block:
        out.append(
            Finding(
                "LR-Y-quadrant-007",
                "scenario cells belong to the consultant variant",
                pointer="/quadrant/cells",
                fix='set "variant": "consultant", or use items for positioned dots',
            )
        )
    items: list[dict[str, Any]] = block.get("items", [])
    budget = registry.type_budget("quadrant", spec.detail)
    if not items and "cells" not in block:
        out.append(Finding("LR-Y-quadrant-002", "no items to place", pointer="/quadrant", fix="add items"))
    if len(items) > budget.get("items", 12):
        out.append(
            Finding(
                "LR-Y-quadrant-002",
                f"{len(items)} items; at most {budget.get('items', 12)} stay legible",
                pointer="/quadrant/items",
                fix="cluster related items, or split into two quadrants",
            )
        )
    for i, it in enumerate(items):
        for axis in ("x", "y"):
            if abs(float(it[axis]) - 50) < AXIS_GAP:
                out.append(
                    Finding(
                        "LR-Y-quadrant-003",
                        f"{it['id']!r} sits on the {axis} = 50 axis line; its quadrant is ambiguous",
                        pointer=f"/quadrant/items/{i}/{axis}",
                        fix=f"move it at least {AXIS_GAP} units off 50, into the quadrant you mean",
                    )
                )
    focal = [i for i, it in enumerate(items) if it.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-quadrant-001",
                f"{len(focal)} focal items; accent goes on the one 'do first' item",
                pointer=f"/quadrant/items/{focal[1]}/focal",
            )
        )
    elif not focal and not block.get("focalQuadrant"):
        out.append(
            Finding(
                "LR-Y-quadrant-001",
                "nothing is accented; mark the 'do first' item focal or set focalQuadrant",
                pointer="/quadrant",
                severity="warn",
            )
        )
    return out


def _check_consultant(spec: Spec, block: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    for axis in ("x", "y"):
        if not isinstance(block[axis], list):
            out.append(
                Finding(
                    "LR-Y-quadrant-004",
                    "the consultant variant has double-ended axes: one word at each end",
                    pointer=f"/quadrant/{axis}",
                    fix=f'use "{axis}": ["<low-end word>", "<high-end word>"]',
                )
            )
    for key in ("items", "quadrants"):
        if key in block:
            out.append(
                Finding(
                    "LR-Y-quadrant-007",
                    f"the consultant variant names four scenario cells; {key} belong to the standard one",
                    pointer=f"/quadrant/{key}",
                    fix="use cells, or drop the consultant variant",
                )
            )
    cells: list[dict[str, Any]] = block.get("cells", [])
    if len(cells) != 4:
        out.append(
            Finding(
                "LR-Y-quadrant-007",
                "the consultant variant needs four cells, one per quadrant",
                pointer="/quadrant/cells" if cells else "/quadrant",
                fix="add cells with quadrant tl, tr, bl and br",
            )
        )
        return out
    corners = [c["quadrant"] for c in cells]
    if sorted(corners) != sorted(CORNERS):
        out.append(
            Finding(
                "LR-Y-quadrant-007",
                f"cells cover {', '.join(corners)}; each quadrant needs exactly one",
                pointer="/quadrant/cells",
            )
        )
    focal = [i for i, c in enumerate(cells) if c.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-quadrant-001",
                f"{len(focal)} focal cells; the consultant 2×2 carries exactly one headline bet",
                pointer="/quadrant/cells",
                severity="error" if len(focal) > 1 else "warn",
            )
        )
    for i, c in enumerate(cells):
        if re.match(r"^(scenario|option|quadrant)\s*\d+$", c["title"].strip(), re.I):
            out.append(
                Finding(
                    "LR-Y-quadrant-008",
                    f"cell {c['title']!r} is unnamed",
                    pointer=f"/quadrant/cells/{i}/title",
                    severity="warn",
                    fix="name the future (Agent teams, Office classic), not its number",
                )
            )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, 8, 8), treatment="focal" if n.focal else "mark") for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    theme = kit.theme_of(page)
    block = _block(page.spec)
    labels: dict[str, str] = block.get("keys", {})
    note = str(block.get("note", ""))
    if is_consultant(page.spec):
        return Legend(
            [
                LegendEntry(
                    "focal", labels.get("focal", "Headline bet"), [LegendSwatch(_cell_style(theme, True))]
                ),
                LegendEntry(
                    "other",
                    labels.get("other", "Candidate future"),
                    [LegendSwatch(_cell_style(theme, False))],
                ),
            ],
            note,
        )
    items: list[dict[str, Any]] = block.get("items", [])
    focal_item = next((it for it in items if it.get("focal")), None)
    keys: list[LegendEntry] = []
    if focal_item is not None:
        keys = [
            LegendEntry(
                "focal",
                labels.get("focal", focal_item["label"]),
                [LegendSwatch(_dot_style(theme, True), 12, 12)],
            ),
            LegendEntry(
                "other", labels.get("other", "Candidate"), [LegendSwatch(_dot_style(theme, False), 8, 8)]
            ),
        ]
    return Legend(keys, note)


def layout(page: Page, area: Box, fit: bool) -> None:
    if is_consultant(page.spec):
        _consultant(page, area, fit)
    else:
        _standard(page, area, fit)


# ---------------------------------------------------------------- shared drawing


def _word(theme: Theme, cid: str, word: str, box: Box, align: str, colour: kit.Colour = "ink") -> ExtraCell:
    return axes.text(
        theme, cid, word, box, role="axis-word", size=WORD_PX, color=colour, align=align, tracking=0.18
    )


def _word_w(word: str) -> int:
    return axes.text_w(word, WORD_PX, "mono", 0.18)


def _cross(
    page: Page,
    theme: Theme,
    cx: float,
    cy: float,
    xs: tuple[float, float],
    ys: tuple[float, float],
    xw: tuple[str, str],
    yw: tuple[str, str],
    stroke: kit.Colour,
    stroke_width: float,
) -> None:
    """Axis lines through (cx, cy) spanning xs / ys, arrowheads at the named ends, tip words."""
    page.extras.append(
        axes.hline(theme, "axis-x", xs[0], xs[1], cy, stroke=stroke, stroke_width=stroke_width, role="axis")
    )
    page.extras.append(
        axes.vline(theme, "axis-y", cx, ys[0], ys[1], stroke=stroke, stroke_width=stroke_width, role="axis")
    )
    head = stroke
    if xw[1]:
        page.extras.append(axes.arrowhead(theme, "arrow-x-high", (xs[1], cy), "east", head))
        w = _word_w(xw[1])
        page.extras.append(_word(theme, "word-x-high", xw[1], Box(xs[1] + 12, cy - 8, w, 16), "left"))
    if xw[0]:
        page.extras.append(axes.arrowhead(theme, "arrow-x-low", (xs[0], cy), "west", head))
        w = _word_w(xw[0])
        page.extras.append(_word(theme, "word-x-low", xw[0], Box(xs[0] - 12 - w, cy - 8, w, 16), "right"))
    if yw[1]:
        page.extras.append(axes.arrowhead(theme, "arrow-y-high", (cx, ys[0]), "north", head))
        w = _word_w(yw[1])
        page.extras.append(
            _word(theme, "word-y-high", yw[1], Box(kit.round4(cx - w / 2), ys[0] - 12 - 16, w, 16), "center")
        )
    if yw[0]:
        page.extras.append(axes.arrowhead(theme, "arrow-y-low", (cx, ys[1]), "south", head))
        w = _word_w(yw[0])
        page.extras.append(
            _word(theme, "word-y-low", yw[0], Box(kit.round4(cx - w / 2), ys[1] + 12, w, 16), "center")
        )


def _dot_style(theme: Theme, focal: bool) -> str:
    return kit.ellipse_style(theme, fill="accent" if focal else "ink", stroke="none")


def _cell_style(theme: Theme, focal: bool) -> str:
    if focal:
        return kit.box_style(theme, fill="accentTint", stroke="accent", stroke_width=1.2)
    return kit.box_style(theme, fill=("ink", 0.04), stroke=("muted", 0.30))


# ---------------------------------------------------------------- standard


def _standard(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    items: list[dict[str, Any]] = block.get("items", [])
    names: dict[str, str] = block.get("quadrants", {})
    fq = str(block.get("focalQuadrant", ""))
    name_px = int(ramp["node"])
    content_bottom = area.bottom

    xw, yw = ends(block["x"]), ends(block["y"])
    m_left = _word_w(xw[0]) + 24 if xw[0] else 0
    m_right = _word_w(xw[1]) + 24 if xw[1] else 0
    m_top = 32 if yw[1] else 0
    m_bottom = 32 if yw[0] else 0
    if fit:
        pw, ph = 768, 448
    else:
        pw = int((area.w - m_left - m_right) // 8) * 8
        ph = int((content_bottom - area.y - m_top - m_bottom) // 8) * 8
        if pw < 320 or ph < 224:
            raise kit.over_capacity(
                f"the quadrant plot is {pw} × {ph}px; it needs at least 320 × 224px",
                "use a larger preset or fit",
            )
    plot = Box(kit.ceil4(area.x + m_left), area.y + m_top, pw, ph)
    cx, cy = plot.cx, plot.cy

    if fq:
        qb = {
            "tl": Box(plot.x, plot.y, pw / 2, ph / 2),
            "tr": Box(cx, plot.y, pw / 2, ph / 2),
            "bl": Box(plot.x, cy, pw / 2, ph / 2),
            "br": Box(cx, cy, pw / 2, ph / 2),
        }[fq]
        page.extras.append(
            ExtraCell(
                "focal-quadrant",
                "quadrant-tint",
                qb,
                style=kit.box_style(theme, fill=("accent", 0.04), stroke="none", radius=0),
                z="back",
            )
        )
    _cross(page, theme, cx, cy, (plot.x, plot.right), (plot.y, plot.bottom), xw, yw, ("ink", 0.45), 1.0)

    blocked: list[Box] = [x.box for x in page.extras if x.role == "axis-word"]
    for corner in CORNERS:
        name = names.get(corner, "")
        if not name:
            continue
        txt = name.upper()
        w = _word_w(txt)
        left = corner in ("tl", "bl")
        x = plot.x + 24 if left else plot.right - 24 - w
        y = plot.y + 24 if corner in ("tl", "tr") else plot.bottom - 24 - 12
        box = Box(x, y, w, 12)
        blocked.append(box)
        focal = corner == fq
        page.extras.append(
            axes.text(
                theme,
                f"quadrant-{corner}",
                txt,
                box,
                role="quadrant-name",
                size=WORD_PX,
                color="accent" if focal else "muted",
                bold=focal,
                align="left" if left else "right",
                tracking=0.18,
            )
        )
    v_axis = Box(cx - 1, plot.y, 2, ph)
    h_axis = Box(plot.x, cy - 1, pw, 2)

    for i, it in enumerate(items):
        focal = bool(it.get("focal"))
        r = 6 if focal else 4
        dx = plot.x + float(it["x"]) / 100 * pw
        dy = plot.bottom - float(it["y"]) / 100 * ph
        tw = axes.text_w(it["label"], name_px, "sans")
        dot = Box(dx - r, dy - r, 2 * r, 2 * r)
        ly = kit.round4(dy - 8)
        tries = [
            Box(kit.ceil4(dx + r + LABEL_GAP), ly, tw, 16),
            Box(int((dx - r - LABEL_GAP) // 4) * 4 - tw, ly, tw, 16),
            Box(kit.round4(dx - tw / 2), int((dy - r - 4) // 4) * 4 - 16, tw, 16),
            Box(kit.round4(dx - tw / 2), kit.ceil4(dy + r + 4), tw, 16),
        ]
        placed: tuple[Box, Box] | None = None
        for lb in tries:
            node = _snap(dot.union(lb))
            if (
                area.contains(lb)
                and not lb.intersects(v_axis)
                and not lb.intersects(h_axis)
                and not any(node.intersects(b) for b in blocked)
            ):
                placed = (lb, node)
                break
        if placed is None:
            raise kit.over_capacity(
                f"no room for the label of {it['id']!r} without crossing an axis or another item",
                "move the item, shorten its label, or use a larger preset",
                pointer=f"/quadrant/items/{i}",
            )
        lb, node = placed
        blocked.append(node)
        align = "right" if lb.right <= dx else "left" if lb.x >= dx else "center"
        pn = page.nodes[it["id"]]
        pn.box = node
        pn.style = kit.box_style(theme, fill="none", stroke="none", radius=0)
        pn.label = ""
        page.extras.append(
            ExtraCell(
                f"{it['id']}-dot",
                "dot",
                dot.moved(-node.x, -node.y),
                style=_dot_style(theme, focal),
                parent=it["id"],
                mark=True,
                user={"dd-x": axes.data_attr(float(it["x"])), "dd-y": axes.data_attr(float(it["y"]))},
            )
        )
        page.extras.append(
            axes.text(
                theme,
                f"{it['id']}-label",
                it["label"],
                lb.moved(-node.x, -node.y),
                role="item-label",
                family="sans",
                size=name_px,
                color="ink" if focal else "muted",
                bold=focal,
                align=align,
                parent=it["id"],
            )
        )


def _snap(b: Box) -> Box:
    x, y = int(b.x // 4) * 4, int(b.y // 4) * 4
    return Box(x, y, kit.ceil4(b.right) - x, kit.ceil4(b.bottom) - y)


# ---------------------------------------------------------------- consultant


def _consultant(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    cells: dict[str, dict[str, Any]] = {c["quadrant"]: c for c in block["cells"]}
    xw, yw = ends(block["x"]), ends(block["y"])
    title_px = int(ramp["node"]) + 4
    desc_px = int(ramp["node"]) - 1
    content_bottom = area.bottom

    gap, vgap, tip = 40, 32, 28  # cell edge ↔ cross (x, y), outer cell edge → arrow tip
    lines = max(len(c.get("description", [])) for c in cells.values())
    need_h = 20 + 12 + 12 + kit.ceil4(title_px * 1.3) + (8 + lines * 16 if lines else 0) + 20
    need_w = 48 + max(
        max(axes.text_w(c["title"], title_px, "sans") for c in cells.values()),
        max(
            (axes.text_w(d, desc_px, "sans") for c in cells.values() for d in c.get("description", [])),
            default=0,
        ),
        max(_word_w(_tag(i, k, xw, yw)) for i, k in enumerate(CORNERS)),
    )
    side_l = _word_w(xw[0]) + 12 + tip
    side_r = _word_w(xw[1]) + 12 + tip
    if fit:
        cw, ch = max(280, kit.ceil4(need_w)), max(160, kit.ceil4(need_h))
    else:
        cw = min(320, int((area.w - side_l - side_r - 2 * gap) / 2 // 4) * 4)
        ch = min(200, int((content_bottom - area.y - 2 * (28 + tip) - 2 * vgap) / 2 // 4) * 4)
        if cw < need_w or ch < need_h:
            raise kit.over_capacity(
                f"scenario cells get {cw} × {ch}px; their copy needs {need_w} × {need_h}px",
                "use a larger preset or fit, or shorter titles and descriptions",
                pointer="/quadrant/cells",
            )
    block_w = side_l + 2 * cw + 2 * gap + side_r
    x0 = area.x if fit else area.x + int((area.w - block_w) / 2 // 4) * 4
    cx = x0 + side_l + cw + gap
    cy = area.y + 28 + tip + ch + vgap
    boxes = {
        "tl": Box(cx - gap - cw, cy - vgap - ch, cw, ch),
        "tr": Box(cx + gap, cy - vgap - ch, cw, ch),
        "bl": Box(cx - gap - cw, cy + vgap, cw, ch),
        "br": Box(cx + gap, cy + vgap, cw, ch),
    }
    xs = (cx - gap - cw - tip, cx + gap + cw + tip)
    ys = (cy - vgap - ch - tip, cy + vgap + ch + tip)
    focal_corner = next((k for k, c in cells.items() if c.get("focal")), "")
    if focal_corner:
        qx = xs[0] if focal_corner in ("tl", "bl") else cx
        qy = ys[0] if focal_corner in ("tl", "tr") else cy
        page.extras.append(
            ExtraCell(
                "focal-quadrant",
                "quadrant-tint",
                Box(qx, qy, cx - xs[0], cy - ys[0]),
                style=kit.box_style(theme, fill=("accent", 0.04), stroke="none", radius=0),
                z="back",
            )
        )
    _cross(page, theme, cx, cy, xs, ys, xw, yw, "ink", 1.2)
    for i, corner in enumerate(CORNERS):
        c = cells[corner]
        focal = bool(c.get("focal"))
        pn = page.nodes[c["id"]]
        pn.box = boxes[corner]
        pn.style = _cell_style(theme, focal)
        pn.label = ""
        w = cw - 48
        page.extras.append(
            axes.text(
                theme,
                f"{c['id']}-tag",
                _tag(i, corner, xw, yw),
                Box(24, 20, w, 12),
                role="corner-tag",
                color="accent" if focal else "muted",
                bold=focal,
                align="left",
                tracking=0.18,
                parent=c["id"],
            )
        )
        th = kit.ceil4(title_px * 1.3)
        page.extras.append(
            axes.text(
                theme,
                f"{c['id']}-title",
                c["title"],
                Box(24, 44, w, th),
                role="cell-title",
                family="sans",
                size=title_px,
                color="ink",
                bold=True,
                align="left",
                parent=c["id"],
            )
        )
        desc: list[str] = c.get("description", [])
        if desc:
            page.extras.append(
                ExtraCell(
                    f"{c['id']}-desc",
                    "cell-description",
                    Box(24, 44 + th + 8, w, len(desc) * 16),
                    label=kit.text_html(desc, line_height=1.45),
                    html=True,
                    style=kit.text_style(
                        theme, family="sans", size=desc_px, color="muted", align="left", valign="top"
                    ),
                    parent=c["id"],
                )
            )


def _tag(i: int, corner: str, xw: tuple[str, str], yw: tuple[str, str]) -> str:
    """`01 · REMOTE / HUMAN`: number, then the y-end word and the x-end word of the quadrant."""
    y = yw[1] if corner in ("tl", "tr") else yw[0]
    x = xw[0] if corner in ("tl", "bl") else xw[1]
    return f"{i + 1:02d} · {y} / {x}"


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    ax = page.cells.get("dd-axis-x")
    ay = page.cells.get("dd-axis-y")
    if ax is None or ay is None or ax.abs_box is None or ay.abs_box is None:
        return out
    cy, cx = ax.abs_box.cy, ay.abs_box.cx
    for c in page.cells.values():
        if c.abs_box is None or c.attrs.get("dd-deco") != "1":
            continue
        b = c.abs_box
        if c.role == "dot" and (abs(b.cx - cx) <= b.w / 2 or abs(b.cy - cy) <= b.h / 2):
            out.append(
                Finding(
                    "LR-Y-quadrant-010",
                    "item dot touches an axis line; its quadrant is ambiguous",
                    cell=c.id,
                    fix="move the item off the cross",
                )
            )
        crosses_v = b.x < cx < b.right and b.y < ay.abs_box.bottom and b.bottom > ay.abs_box.y
        crosses_h = b.y < cy < b.bottom and b.x < ax.abs_box.right and b.right > ax.abs_box.x
        if c.role == "item-label" and (crosses_v or crosses_h):
            out.append(
                Finding(
                    "LR-Y-quadrant-011",
                    "item label crosses an axis line",
                    cell=c.id,
                    fix="labels flank their dot inside one quadrant",
                )
            )
    dots = [c for c in page.cells.values() if c.role == "dot" and "dd-x" in c.attrs and c.abs_box]
    for key in ("dd-x", "dd-y"):
        pts = [
            (float(c.attrs[key]), c.abs_box.cx if key == "dd-x" else c.abs_box.cy, c)
            for c in dots
            if c.abs_box is not None
        ]
        if len(pts) < 2:
            continue
        lo, hi = min(pts, key=lambda p: p[0]), max(pts, key=lambda p: p[0])
        if hi[0] == lo[0]:
            continue
        k = (hi[1] - lo[1]) / (hi[0] - lo[0])
        for v, p, c in pts:
            if abs(p - (lo[1] + (v - lo[0]) * k)) > 1.0:
                out.append(
                    Finding(
                        "LR-Y-quadrant-012",
                        f"dot position does not match its {key[3:]} value {c.attrs[key]}",
                        cell=c.id,
                        fix="rebuild from the spec; every dot shares one scale per axis",
                    )
                )
    return out
