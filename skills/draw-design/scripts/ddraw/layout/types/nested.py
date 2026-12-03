"""Nested containment: hierarchy as concentric boxes (PRD §12.4 #10, reference type-nested.md).

Spec block `nested.levels[]`, outermost first. Each level is a rounded box inset 32px horizontally and
36px vertically inside its parent (child cells, so moving a level in draw.io moves everything inside
it). Strokes step from faint at the outside to accent at the focal level (default: the innermost);
fills step up by depth. Level labels are tracked mono eyebrows on a paper tab over the top border.
The innermost level's optional `title` / `note` is the one node (callouts may target it).
"""

from __future__ import annotations

from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec

BLOCK = "nested"
IX = 32  # horizontal inset between levels
IY = 36  # vertical inset between levels (32 when the preset is tight)
IY_TIGHT = 32
TAB_H = 16  # label tab, centred on the top border
TAB_X = 16
FILL = (0.02, 0.03, 0.04, 0.05, 0.08, 0.10, 0.12, 0.12)
GLYPH_W, GLYPH_H = 16, 20
CORE_PAD = 24
INNER_MIN_W = 280
INNER_MAX_H = 200  # non-fit presets stretch the innermost level up to this height


def _levels(spec: Spec) -> list[dict[str, Any]]:
    levels: list[dict[str, Any]] = spec.raw[BLOCK]["levels"]
    return levels


def focal_index(levels: list[dict[str, Any]]) -> int:
    marked = [i for i, lv in enumerate(levels) if lv.get("focal")]
    return marked[0] if marked else len(levels) - 1


def prepare(spec: Spec) -> None:
    levels = _levels(spec)
    inner = levels[-1]
    spec.nodes = []
    if inner.get("title"):
        spec.nodes = [
            Node(
                id=inner["id"],
                label=inner["title"],
                sublabel=inner.get("note", ""),
                role="scope",
                focal=focal_index(levels) == len(levels) - 1,
                index=0,
            )
        ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    levels = _levels(spec)
    budget = registry.type_budget(spec.type, spec.detail)
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-nested-005",
                    f"nested diagrams draw levels from nested.levels, not /{key}",
                    pointer=f"/{key}",
                    fix="describe each scope as a level, outermost first; content outside the hierarchy "
                    "belongs in a sibling diagram",
                )
            )
    focal = [i for i, lv in enumerate(levels) if lv.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-nested-001",
                f"{len(focal)} focal levels; accent goes on exactly one level",
                pointer=f"/{BLOCK}/levels/{focal[1]}/focal",
                fix="keep focal on the one scope the figure is about (default: the innermost)",
            )
        )
    limit = budget.get("levels", 6)
    if len(levels) > limit:
        out.append(
            Finding(
                "LR-Y-nested-002",
                f"{len(levels)} levels; at most {limit} (information disappears inward)",
                pointer=f"/{BLOCK}/levels",
                fix="merge adjacent scopes, or split the outer levels into their own diagram",
            )
        )
    elif len(levels) < 3:
        out.append(
            Finding(
                "LR-Y-nested-003",
                f"{len(levels)} levels; nesting reads from 3 levels up",
                pointer=f"/{BLOCK}/levels",
                severity="warn",
                fix="add the enclosing scope, or show the pair as a simpler architecture zone",
            )
        )
    for i, lv in enumerate(levels[:-1]):
        if lv.get("title"):
            out.append(
                Finding(
                    "LR-Y-nested-004",
                    f"level {lv['id']!r} has a title; only the innermost level holds content",
                    pointer=f"/{BLOCK}/levels/{i}/title",
                    fix="move the title to the innermost level, or use note for a short aside",
                )
            )
    ids = [lv["id"] for lv in levels]
    for i, lid in enumerate(ids):
        if lid in ids[:i]:
            out.append(Finding("SPEC-020", f"duplicate id {lid!r}", pointer=f"/{BLOCK}/levels/{i}/id"))
    return out


def _title_px(ramp: dict[str, Any]) -> int:
    return int(ramp["node"]) + 4


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    out: dict[str, PNode] = {}
    for n in spec.nodes:
        tp, sp = _title_px(ramp), int(ramp["sublabel"])
        w = max(kit.width(n.label, tp, "sans"), kit.width(n.sublabel, sp, "mono", 0.08)) + 32
        h = kit.ceil4(tp * 1.3) + (8 + kit.ceil4(sp * 1.6) if n.sublabel else 0) + 8
        out[n.id] = PNode(
            node=n,
            box=Box(0, 0, -(-int(w) // 8) * 8, kit.ceil4(h)),
            treatment="focal" if n.focal else "backend",
        )
    return out


def _stroke(k: int, f: int) -> kit.Colour:
    if k == f:
        return "accent"
    if k > f:
        return ("ink", 0.30)
    steps: dict[int, kit.Colour] = {1: "muted", 2: ("ink", 0.50), 3: ("ink", 0.40)}
    return steps.get(f - k, ("ink", 0.30))


def _label_w(lv: dict[str, Any], px: int) -> float:
    return kit.ceil4(kit.width(lv["label"], px, "mono", 0.14) + 16)


def _note_w(lv: dict[str, Any], px: int) -> float:
    return kit.ceil4(kit.width(lv.get("note", ""), px, "mono", 0.08) + 4) if lv.get("note") else 0


def _file_w(lv: dict[str, Any], px: int) -> float:
    return kit.ceil4(kit.width(lv["file"], px, "mono", 0.08) + 4) if lv.get("file") else 0


def layout(page: Page, area: Box, fit: bool) -> None:
    spec, ramp = page.spec, page.ramp
    theme = kit.theme_of(page)
    levels = _levels(spec)
    n = len(levels)
    f = focal_index(levels)
    lab_px = int(ramp["sublabel"])
    small = 8
    core = page.nodes.get(levels[-1]["id"]) if spec.nodes else None
    inner = levels[-1]
    caption = spec.raw[BLOCK].get("caption", "")
    cap_room = 36 if caption else 0

    # Width: every level's label tab + note must fit; the innermost holds the core text.
    need_w = float(INNER_MIN_W + 2 * IX * (n - 1))
    for k, lv in enumerate(levels):
        row = TAB_X + _label_w(lv, lab_px) + 24 + (_note_w(lv, small) + IX if lv.get("note") else 0)
        if lv.get("file"):
            row = max(row, _file_w(lv, small) + GLYPH_W + 8 + IX + 16)
        need_w = max(need_w, row + 2 * IX * k)
    if core is not None:
        need_w = max(need_w, core.box.w + 2 * CORE_PAD + 2 * IX * (n - 1))
    inner_need_h = (core.box.h + 2 * CORE_PAD) if core is not None else 64
    if inner.get("file"):
        inner_need_h += GLYPH_H + 8
    inner_need_h = kit.ceil4(max(inner_need_h, 64))
    avail_h = area.h - TAB_H // 2 - cap_room
    iy = IY if fit or inner_need_h + 2 * IY * (n - 1) <= avail_h else IY_TIGHT
    rings_h = 2 * iy * (n - 1)
    if not fit and (need_w > area.w + 0.5 or inner_need_h + rings_h > avail_h + 0.5):
        raise kit.over_capacity(
            f"{n} levels need {need_w:.0f}×{inner_need_h + rings_h + TAB_H // 2 + cap_room:.0f}px; "
            f"the content area is {area.w:.0f}×{area.h:.0f}",
            "use a taller preset or fit, fewer levels, or shorter labels",
            pointer=f"/{BLOCK}/levels",
        )
    outer_w = kit.ceil4(need_w) if fit else int(area.w) // 8 * 8
    inner_h = inner_need_h if fit else max(inner_need_h, min(INNER_MAX_H, int(avail_h - rings_h) // 4 * 4))
    outer_h = inner_h + rings_h
    block_h = TAB_H // 2 + outer_h + cap_room
    x0 = kit.round4(area.x + (0 if fit else (area.w - outer_w) / 2))
    y0 = kit.round4(area.y + TAB_H // 2 + (0 if fit else (area.h - block_h) / 2))

    abs_box = Box(x0, y0, outer_w, outer_h)
    parent = ""
    for k, lv in enumerate(levels):
        w, h = outer_w - 2 * IX * k, outer_h - 2 * iy * k
        if k:
            abs_box = Box(abs_box.x + IX, abs_box.y + iy, w, h)
        rel = Box(IX, iy, w, h) if k else abs_box
        is_focal = k == f
        stroke = _stroke(k, f)
        rid = f"level-{lv['id']}"
        page.extras.append(
            ExtraCell(
                rid,
                "level",
                rel,
                parent=parent,
                style=kit.box_style(
                    theme,
                    fill=("accent", 0.08) if is_focal else ("ink", FILL[k]),
                    stroke=stroke,
                    stroke_width=1.2 if is_focal else 1.0,
                    radius=int(theme.raw["radius"]["lg"]),
                    extra=[("container", "1"), ("collapsible", "0")],
                ),
                z="back",
                user={"dd-id": lv["id"], "dd-level": str(k + 1), **({"dd-focal": "1"} if is_focal else {})},
            )
        )
        _decorate(page, lv, k, n, rid, w, h, stroke, is_focal, lab_px, iy)
        parent = rid
    if core is not None:
        core.box = Box(
            kit.round4(abs_box.x + (abs_box.w - core.box.w) / 2),
            kit.round4(abs_box.y + (abs_box.h - core.box.h) / 2),
            core.box.w,
            core.box.h,
        )
        tp, sp = _title_px(ramp), int(ramp["sublabel"])
        core.style = kit.text_style(theme, family="sans", size=tp, color="ink", bold=True, wrap=True)
        body = (
            f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{tp}px;'
            f'line-height:1.3">{kit.esc(core.node.label)}</div>'
        )
        if core.node.sublabel:
            body += (
                f'<div style="font-family:{theme.font("mono")};font-weight:400;font-size:{sp}px;'
                f'margin-top:8px;letter-spacing:0.08em;color:{theme.c("soft")}">'
                f"{kit.esc(core.node.sublabel)}</div>"
            )
        core.label = body
    if caption:
        page.extras.append(
            ExtraCell(
                "caption",
                "caption",
                Box(x0, y0 + outer_h + 12, outer_w, 20),
                label=caption,
                style=kit.text_style(
                    theme, family="callout", size=13, color="muted", italic=True, align="left"
                ),
            )
        )


def _decorate(
    page: Page,
    lv: dict[str, Any],
    k: int,
    n: int,
    rid: str,
    w: float,
    h: float,
    stroke: kit.Colour,
    focal: bool,
    lab_px: int,
    iy: int,
) -> None:
    """Label tab on the top border, optional note (top-right) and file glyph (bottom-right)."""
    theme = kit.theme_of(page)
    small = 8
    colour: kit.Colour = "accent" if focal else ("muted" if stroke == "muted" else "soft")
    tab_w = _label_w(lv, lab_px)
    page.extras.append(
        ExtraCell(
            f"{rid}-label",
            "level-label",
            Box(TAB_X, -TAB_H // 2, tab_w, TAB_H),
            label=kit.tracked(lv["label"], 0.14),
            html=True,
            parent=rid,
            style=kit.box_style(
                theme,
                fill="paper",
                stroke="none",
                radius=0,
                extra=[
                    ("fontFamily", theme.font("mono")),
                    ("fontSize", str(lab_px)),
                    ("fontColor", kit.colour(theme, colour)),
                    ("fontStyle", "1" if focal else "0"),
                    ("align", "left"),
                    ("verticalAlign", "middle"),
                    ("spacing", "0"),
                    ("spacingLeft", "8"),
                    ("whiteSpace", "nowrap"),
                ],
            ),
        )
    )
    innermost = k == n - 1
    if lv.get("note") and not (innermost and lv.get("title")):
        nw = _note_w(lv, small)
        page.extras.append(
            ExtraCell(
                f"{rid}-note",
                "level-note",
                Box(w - IX - nw, 12, nw, 16),
                label=kit.tracked(lv["note"], 0.08),
                html=True,
                parent=rid,
                style=kit.text_style(theme, family="mono", size=small, color="soft", align="right"),
            )
        )
    if lv.get("file"):
        gx = w - IX - GLYPH_W if not innermost else w - 16 - GLYPH_W
        gy = h - iy + (iy - GLYPH_H) // 2 // 4 * 4 if not innermost else h - 12 - GLYPH_H
        page.extras.append(
            ExtraCell(
                f"{rid}-file",
                "file-glyph",
                Box(gx, gy, GLYPH_W, GLYPH_H),
                parent=rid,
                style=kit.box_style(
                    theme,
                    fill="paper",
                    stroke=stroke,
                    stroke_width=0.8,
                    radius=0,
                    shape="note",
                    extra=[("size", "6")],
                ),
                user={"dd-file": lv["file"]},
            )
        )
        fw = _file_w(lv, small)
        page.extras.append(
            ExtraCell(
                f"{rid}-file-name",
                "file-name",
                Box(gx - 8 - fw, gy, fw, GLYPH_H),
                label=kit.tracked(lv["file"], 0.08),
                html=True,
                parent=rid,
                style=kit.text_style(theme, family="mono", size=small, color="soft", align="right"),
            )
        )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    rings = [c for c in page.cells.values() if c.role == "level" and c.abs_box is not None]
    focal = [c for c in rings if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-nested-001",
                f"{len(focal)} focal levels; accent goes on exactly one level",
                cell=focal[1].id,
            )
        )
    by_id = {c.id: c for c in rings}
    horizontal: set[float] = set()
    vertical: set[float] = set()
    for c in rings:
        p = by_id.get(c.parent)
        if p is None or p.abs_box is None or c.abs_box is None:
            continue
        a, b = p.abs_box, c.abs_box
        horizontal |= {round(b.x - a.x), round(a.right - b.right)}
        vertical |= {round(b.y - a.y), round(a.bottom - b.bottom)}
    if len(horizontal) > 1 or len(vertical) > 1:
        out.append(
            Finding(
                "LR-Y-nested-006",
                "levels are inset unevenly; irregular padding reads as accidental nesting",
                severity="warn",
                fix=f"inset every level {IX}px horizontally and {IY}px vertically (rebuild from the spec)",
                cell=rings[0].id if rings else None,
            )
        )
    return out
