"""Unit grid (PRD §12.4 #43, reference type-unit-grid.md): one bounded whole as 100 equal units.

Spec block `unitGrid`: `filled` of 100 units, filled in reading order (left to right, top to
bottom) on a 10 × 10 grid of 20px cells with 4px gutters. Every cell is a node `unit-<index>`
(0–99) carrying `dd-meta-unit` (filled | empty), so a callout can target any unit and the lint
hook can recount the grid. At most one completed cell is accent (editorial emphasis, never a
bigger unit). The exact percentage and the count are printed beside the grid; both carry
`dd-unit-filled` so the lint hook can check them against the cells.
"""

from __future__ import annotations

import itertools
from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import axes, kit
from ddraw.layout.types import _gridcells as gc
from ddraw.lint.model import Cell, DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "unitGrid"
SLUG = "unit-grid"
SIDE = 10  # 10 × 10
TOTAL = SIDE * SIDE
CELL = 20
GUTTER = 4
GRID = SIDE * CELL + (SIDE - 1) * GUTTER  # 236
STAT_GAP = 48  # stat block → grid (at least)


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def unit_id(i: int) -> str:
    return f"unit-{i}"


def _focal(block: dict[str, Any]) -> int | None:
    f = block.get("focal")
    return int(f) if f is not None and int(f) < int(block.get("filled", 0)) else None


def count_text(filled: int) -> str:
    return f"{filled} complete · {TOTAL - filled} remaining"


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    block = _block(spec)
    if not block:
        return
    filled = int(block["filled"])
    focal = _focal(block)
    spec.nodes = [
        Node(
            id=unit_id(i),
            label=f"{block['unit']} {i + 1}",
            role="unit",
            focal=i == focal,
            meta={"unit": "filled" if i < filled else "empty", "index": str(i)},
            index=i,
        )
        for i in range(TOTAL)
    ]


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                f"LR-Y-{SLUG}-000",
                'unit-grid diagrams need a "unitGrid" block with filled and unit',
                pointer=f"/{BLOCK}",
                fix=f"see references/type-{SLUG}.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    f = block.get("focal")
    if f is not None and int(f) >= int(block["filled"]):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-001",
                f"focal unit {f} is not a completed unit "
                f"(filled is {block['filled']}, indices 0–{TOTAL - 1})",
                pointer=f"/{BLOCK}/focal",
                fix=f"pick an index below {block['filled']}, or drop focal",
            )
        )
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-002",
                "a unit grid is drawn from the unitGrid block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="remove nodes/edges",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, CELL, CELL), treatment="focal" if n.focal else "mark")
        for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    """Completed / remaining / focal keys, and the `1 cell = one <unit>` note."""
    block = _block(page.spec)
    filled = int(block["filled"])
    unit = str(block["unit"])
    focal = _focal(block)
    styles = _styles(kit.theme_of(page))
    sw = (16, 12)
    keys: list[LegendEntry] = []
    if filled > (1 if focal is not None else 0):
        keys.append(LegendEntry("filled", f"Completed {unit}", [LegendSwatch(styles["filled"], *sw)]))
    if filled < TOTAL:
        keys.append(LegendEntry("empty", f"Remaining {unit}", [LegendSwatch(styles["empty"], *sw)]))
    if focal is not None:
        keys.append(
            LegendEntry(
                "focal",
                str(block.get("focalKey", "Editorial focal cell")),
                [LegendSwatch(styles["focal"], *sw)],
            )
        )
    note = " · ".join(x for x in (f"1 cell = one {unit}", str(block.get("note", ""))) if x)
    return Legend(keys, note)


def _styles(theme: Theme) -> dict[str, str]:
    return {
        "filled": kit.box_style(theme, fill="ink", stroke="none", radius=4),
        "empty": kit.box_style(theme, fill="paper", stroke="ruleSolid", stroke_width=1.0, radius=4),
        "focal": kit.box_style(theme, fill="accent", stroke="none", radius=4),
    }


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    filled = int(block["filled"])
    focal = _focal(block)
    styles = _styles(theme)
    content_bottom = area.bottom

    pct_px = kit.ceil4(ramp["title"] * 1.7)
    pct_h = kit.ceil4(pct_px * 1.2)
    name_px = int(ramp["node"])
    pct, count = f"{filled}%", count_text(filled)
    stat_w = max(gc.tw(pct, pct_px, "sans"), gc.tw(count, name_px, "sans"))
    stat_h = pct_h + 4 + 20

    avail_h = content_bottom - area.y
    if not fit and max(GRID, stat_h) > avail_h:
        raise kit.over_capacity(
            f"the 10 × 10 grid needs {GRID}px; the content area is {avail_h:.0f}px tall",
            "use a taller preset or fit",
        )
    sx, sy = float(area.x), float(area.y)
    if fit:
        gx, gy = float(kit.ceil4(sx + stat_w + 64)), sy
    else:
        gx = float(max(area.x + int((area.w - GRID) / 8) * 4, kit.ceil4(sx + stat_w + STAT_GAP)))
        gy = area.y + int((avail_h - GRID) / 8) * 4
        if gx + GRID > area.right:
            raise kit.over_capacity(
                f"the stat block and the grid need {gx + GRID - area.x:.0f}px; "
                f"the area is {area.w:.0f}px wide",
                "use a wider preset or fit",
            )

    data = {"dd-unit-filled": str(filled), "dd-unit-total": str(TOTAL)}
    page.extras.append(
        axes.text(
            theme,
            "unit-percent",
            pct,
            Box(sx, sy, stat_w, pct_h),
            role="unit-percent",
            family="sans",
            size=pct_px,
            color="ink",
            align="left",
            bold=True,
            user=data,
        )
    )
    page.extras.append(
        axes.text(
            theme,
            "unit-count",
            count,
            Box(sx, sy + pct_h + 4, stat_w, 20),
            role="unit-count",
            family="sans",
            size=name_px,
            color="muted",
            align="left",
            user=data,
        )
    )

    for i in range(TOTAL):
        r, c = divmod(i, SIDE)
        pn = page.nodes[unit_id(i)]
        pn.box = Box(gx + c * (CELL + GUTTER), gy + r * (CELL + GUTTER), CELL, CELL)
        pn.label = ""
        pn.style = styles["focal" if i == focal else "filled" if i < filled else "empty"]


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    if ctx.theme is None:
        return []
    theme = ctx.theme
    ink, accent = theme.c("ink").lower(), theme.c("accent").lower()
    cells = [
        c
        for c in page.cells.values()
        if "dd-meta-unit" in c.attrs and c.attrs.get("dd-deco") != "1" and c.abs_box is not None
    ]
    out: list[Finding] = []
    if not cells:
        return out
    sizes = {(round(_box(c).w), round(_box(c).h)) for c in cells}
    if len(cells) != TOTAL or len(sizes) != 1 or any(w != h for w, h in sizes):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-012",
                f"{len(cells)} unit cells in {len(sizes)} size(s); a unit grid is exactly 100 equal squares",
                cell=cells[0].id,
                fix="never merge, scale or drop a unit; rebuild from the spec",
            )
        )
    order = sorted(cells, key=lambda c: (round(_box(c).y), round(_box(c).x)))
    painted = [c.style.get("fillColor", "").lower() in (ink, accent) for c in order]
    n_filled = sum(painted)
    if any(not a and b for a, b in itertools.pairwise(painted)):
        first = next(i for i in range(1, len(painted)) if painted[i] and not painted[i - 1])
        out.append(
            Finding(
                f"LR-Y-{SLUG}-013",
                "completed units are not in reading order (a filled cell follows an empty one)",
                cell=order[first].id,
                fix="fill left to right, top to bottom",
            )
        )
    focal = [c for c in order if c.style.get("fillColor", "").lower() == accent]
    if len(focal) > 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-011",
                f"{len(focal)} accent units; at most one completed unit is focal",
                cell=focal[1].id,
                fix="keep the accent on one unit",
            )
        )
    for c in page.cells.values():
        if c.role in ("unit-percent", "unit-count") and "dd-unit-filled" in c.attrs:
            declared = int(c.attrs["dd-unit-filled"])
            want = f"{declared}%" if c.role == "unit-percent" else count_text(declared)
            if declared != n_filled or c.text.strip() != want:
                out.append(
                    Finding(
                        f"LR-Y-{SLUG}-010",
                        f"the grid shows {n_filled} completed units; the label reads {c.text.strip()!r} "
                        f"(declared {declared})",
                        cell=c.id,
                        fix="the printed count, the declared count and the filled cells must agree",
                    )
                )
    return out


def _box(c: Cell) -> Box:
    assert c.abs_box is not None
    return c.abs_box
