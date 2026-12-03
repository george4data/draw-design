"""Heatmap (PRD §12.4 #23, reference type-heatmap.md): a row × column cross-tab, one focal cell.

Spec block `heatmap` → one node per cell (id `<row>-<col>`, slugged), laid out on the cell grid
(`layout/grid.py`), so callouts can target any cell and the focal cell counts against the accent
budget. Cell fills are one ink ramp, `("ink", alpha)` with alpha proportional to the value and
rounded to 0.05 steps inside [0.05, 0.70]; the focal cell is accent and is left out of the ramp's
scale. Each cell's value text is a child cell carrying `dd-value`, `dd-row` and `dd-col`, which
the lint hook re-reads to prove the ramp is monotone.
"""

from __future__ import annotations

import itertools
import re
from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import axes, kit
from ddraw.layout.grid import CellGrid, fit_cells
from ddraw.lint.model import Cell, DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec

BLOCK = "heatmap"
LO_ALPHA, HI_ALPHA = 0.05, 0.70
FLIP = 0.40  # text turns paper on fills at or above this alpha
FOCAL_ALPHA = 0.85
RAMP_KEY = (0.05, 0.15, 0.25, 0.35, 0.40, 0.50, 0.60, 0.70)
ID = re.compile(r"^[a-z][a-z0-9-]{0,47}$")


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def cell_id(row: str, col: str) -> str:
    """`payments` × `S4` → `payments-s4` (prefixed `c-` when the slug would not start with a letter)."""
    cid = f"{slug(row)}-{slug(col)}".strip("-")
    if not ID.match(cid):
        cid = f"c-{cid}"[:48].rstrip("-")
    return cid


def ramp_alpha(value: float, hi: float) -> float:
    """Ink alpha for a non-focal value: proportional to value / hi, 0.05 steps, within 0.05–0.70."""
    if hi <= 0:
        return LO_ALPHA
    a = round(value / hi * HI_ALPHA * 20) / 20
    return min(HI_ALPHA, max(LO_ALPHA, a))


def _focal_rc(block: dict[str, Any]) -> tuple[int, int] | None:
    f = block.get("focal")
    if not f:
        return None
    rows, cols = block.get("rows", []), block.get("cols", [])
    if f["row"] in rows and f["col"] in cols:
        return rows.index(f["row"]), cols.index(f["col"])
    return None


def _shape_ok(block: dict[str, Any]) -> bool:
    rows, cols, values = block.get("rows", []), block.get("cols", []), block.get("values", [])
    return len(values) == len(rows) and all(len(r) == len(cols) for r in values)


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    block = _block(spec)
    if not block or not _shape_ok(block):
        return
    focal = _focal_rc(block)
    nodes = []
    for r, row in enumerate(block["rows"]):
        for c, col in enumerate(block["cols"]):
            nodes.append(
                Node(
                    id=cell_id(row, col),
                    label=f"{row} · {col}",
                    role="cell",
                    focal=focal == (r, c),
                    index=r * len(block["cols"]) + c,
                )
            )
    spec.nodes = nodes


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                "LR-Y-heatmap-000",
                'heatmap diagrams need a "heatmap" block with rows, cols and values',
                pointer="/heatmap",
                fix="see references/type-heatmap.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    rows, cols, values = block["rows"], block["cols"], block["values"]
    budget = registry.type_budget("heatmap", spec.detail)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-heatmap-006",
                "heatmaps are drawn from the heatmap block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="remove nodes/edges",
            )
        )
    for key, items, most in (("rows", rows, budget.get("rows", 7)), ("cols", cols, budget.get("cols", 8))):
        if len(items) > most:
            out.append(
                Finding(
                    "LR-Y-heatmap-002",
                    f"{len(items)} {key}; at most {most} stay readable",
                    pointer=f"/heatmap/{key}",
                    fix="split the matrix or aggregate (weeks into months, services into groups)",
                )
            )
        elif len(items) < 3:
            out.append(
                Finding(
                    "LR-Y-heatmap-002",
                    f"{len(items)} {key}; a table says a matrix this small with less ink (3 or more)",
                    pointer=f"/heatmap/{key}",
                    severity="warn",
                )
            )
        slugs = [slug(x) for x in items]
        dupes = sorted({x for x in items if slugs.count(slug(x)) > 1})
        if dupes:
            out.append(
                Finding(
                    "LR-Y-heatmap-004",
                    f"{key} labels collide: {', '.join(dupes)}",
                    pointer=f"/heatmap/{key}",
                    fix="name every row and column distinctly (cell ids are <row>-<col>)",
                )
            )
    if len(values) != len(rows):
        out.append(
            Finding(
                "LR-Y-heatmap-003",
                f"values has {len(values)} rows; rows names {len(rows)}",
                pointer="/heatmap/values",
                fix="one array of values per row, in row order",
            )
        )
    for i, r in enumerate(values):
        if len(r) != len(cols):
            out.append(
                Finding(
                    "LR-Y-heatmap-003",
                    f"row {i + 1} has {len(r)} values; cols names {len(cols)}",
                    pointer=f"/heatmap/values/{i}",
                    fix="every row lists one value per column (drop nothing silently)",
                )
            )
    f = block.get("focal")
    if not f:
        out.append(
            Finding(
                "LR-Y-heatmap-001",
                "no focal cell; a heatmap accents the one cell the title is about",
                pointer="/heatmap",
                severity="warn",
                fix='add "focal": {"row": .., "col": ..}',
            )
        )
    else:
        for key, items in (("row", rows), ("col", cols)):
            if f[key] not in items:
                out.append(
                    Finding(
                        "LR-Y-heatmap-001",
                        f"focal {key} {f[key]!r} is not one of the {key}s",
                        pointer=f"/heatmap/focal/{key}",
                        fix=f"use a label from heatmap.{key}s exactly",
                    )
                )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, 8, 8), treatment="focal" if n.focal else "mark") for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    """LOW ▮▮▮ HIGH: the ink ramp, then the focal cell (left out of the scale) and the scale note."""
    theme = kit.theme_of(page)
    block = _block(page.spec)
    unit = str(block.get("unit", ""))
    focal = _focal_rc(block)
    lo, hi = _scale(block)
    ramp_style = [kit.box_style(theme, fill=("ink", a), stroke="none", radius=0) for a in RAMP_KEY]
    keys = [LegendEntry("ramp", "High", [LegendSwatch(s) for s in ramp_style], prefix="Low")]
    if focal is not None:
        f = block["focal"]
        fv = block["values"][focal[0]][focal[1]]
        default_key = f"{f['row']} · {f['col']} · {axes.fmt_value(fv, unit)}"
        keys.append(LegendEntry("focal", f.get("key", default_key), [LegendSwatch(_focal_style(theme))]))
    scale_note = f"Non-focal scale {axes.fmt_value(lo, unit)}–{axes.fmt_value(hi, unit)}"
    return Legend(keys, " · ".join(x for x in (scale_note, str(block.get("note", ""))) if x))


def _scale(block: dict[str, Any]) -> tuple[float, float]:
    focal = _focal_rc(block)
    vals = [float(v) for r, row in enumerate(block["values"]) for c, v in enumerate(row) if (r, c) != focal]
    return (min(vals), max(vals)) if vals else (0.0, 0.0)


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    rows: list[str] = block["rows"]
    cols: list[str] = block["cols"]
    values: list[list[float]] = block["values"]
    unit = str(block.get("unit", ""))
    show = bool(block.get("showValues", True))
    focal = _focal_rc(block)
    f = block.get("focal") or {}
    _, hi = _scale(block)
    sub_px, arrow_px = int(ramp["sublabel"]), int(ramp["arrow"])
    content_bottom = area.bottom

    row_axis, col_axis = str(block.get("rowAxis", "")), str(block.get("colAxis", ""))
    label_w = max(axes.text_w(r, sub_px) for r in rows)
    gutter = (24 if row_axis else 0) + label_w + 12
    head = (20 if col_axis else 0) + 16 + 8  # column title, column labels, gap
    if fit:
        cw, ch = 116, 56
    else:
        avail_w = area.right - kit.ceil4(area.x + gutter)
        fitted = fit_cells(avail_w, content_bottom - area.y - head, len(rows), len(cols))
        if fitted is None:
            raise kit.over_capacity(
                f"a {len(rows)} × {len(cols)} grid does not fit {avail_w:.0f} × "
                f"{content_bottom - area.y - head:.0f}px at the minimum 80 × 40px cell",
                "use doc-wide or fit, or fewer rows/columns",
                pointer="/heatmap",
            )
        cw, ch = fitted
    col_need = max(axes.text_w(c, sub_px, "mono", 0.08) for c in cols)
    if col_need > cw:
        raise kit.over_capacity(
            f"column labels need {col_need}px; cells are {cw}px wide",
            "shorten the column labels or use a wider preset",
            pointer="/heatmap/cols",
        )
    grid_w = len(cols) * cw + (len(cols) - 1) * 4
    x0 = kit.ceil4(area.x + gutter)
    if not fit:
        x0 += int((area.right - (x0 + grid_w)) / 2 // 4) * 4  # centre block in the content width
    grid = CellGrid(x0, area.y + head, len(rows), len(cols), cw, ch)
    left = x0 - gutter

    if col_axis:
        tw = axes.text_w(col_axis.upper(), 8, "mono", 0.14)
        page.extras.append(
            axes.text(
                theme,
                "axis-col-title",
                col_axis.upper(),
                Box(kit.round4(grid.x + grid.w / 2 - tw / 2), area.y, tw, 12),
                role="axis-title",
                tracking=0.14,
            )
        )
    for c, col in enumerate(cols):
        page.extras.append(
            axes.text(
                theme,
                f"col-{c + 1}",
                col,
                Box(grid.x + c * (cw + 4), grid.y - 24, cw, 16),
                role="col-label",
                size=sub_px,
                color="ink",
                tracking=0.08,
            )
        )
    for r, row in enumerate(rows):
        page.extras.append(
            axes.text(
                theme,
                f"row-{r + 1}",
                row,
                Box(grid.x - 12 - label_w, grid.y + r * (ch + 4), label_w, ch),
                role="row-label",
                size=sub_px,
                color="ink",
                align="right",
            )
        )
    if row_axis:
        page.extras.append(
            axes.text(
                theme,
                "axis-row-title",
                row_axis.upper(),
                Box(left, grid.y, 16, grid.h),
                role="axis-title",
                tracking=0.14,
                vertical=True,
            )
        )

    for r, row in enumerate(rows):
        for c, col in enumerate(cols):
            v = float(values[r][c])
            cid = cell_id(row, col)
            pn = page.nodes[cid]
            pn.box = grid.cell(r, c)
            pn.label = ""
            is_focal = focal == (r, c)
            data = {"dd-value": axes.data_attr(v), "dd-row": row, "dd-col": col}
            txt = axes.fmt_value(v, unit) if show else ""
            if is_focal:
                pn.style = _focal_style(theme)
                note_txt = str(f.get("label", ""))
                html = f'<b style="font-size:{sub_px + 4}px">{kit.esc(txt)}</b>' if txt else ""
                if note_txt:
                    html += ("<br>" if html else "") + kit.tracked(note_txt.upper(), 0.14)
                page.extras.append(
                    _value_cell(theme, cid, html, pn.box, "inkStrong", arrow_px, data, html=True)
                )
                continue
            a = ramp_alpha(v, hi)
            pn.style = kit.box_style(theme, fill=("ink", a), stroke="none", radius=0)
            page.extras.append(
                _value_cell(theme, cid, kit.esc(txt), pn.box, "paper" if a >= FLIP else "ink", sub_px, data)
            )


def _focal_style(theme: Any) -> str:
    return kit.box_style(theme, fill=("accent", FOCAL_ALPHA), stroke="accent", stroke_width=1.2, radius=0)


def _value_cell(
    theme: Any,
    cid: str,
    label: str,
    box: Box,
    color: str,
    px: int,
    data: dict[str, str],
    *,
    html: bool = True,
) -> Any:
    cell = axes.text(
        theme,
        f"{cid}-value",
        "",
        Box(0, 0, box.w, box.h),
        role="cell-value",
        size=px,
        color=color,
        parent=cid,
        user=data,
    )
    cell.label = label
    cell.html = html
    return cell


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    if ctx.theme is None:
        return []
    theme = ctx.theme
    ink = {theme.c("ink", k / 20).lower(): k / 20 for k in range(1, 15)}
    accent = {theme.c("accent", k / 20).lower() for k in range(1, 21)} | {theme.c("accent").lower()}
    out: list[Finding] = []
    cells: list[tuple[float, float, Cell, Cell]] = []  # (value, alpha, cell, value cell)
    focal: list[Cell] = []
    for vc in page.cells.values():
        if vc.role != "cell-value" or "dd-value" not in vc.attrs:
            continue
        cell = page.cells.get(vc.parent)
        if cell is None:
            continue
        fill = cell.style.get("fillColor", "").lower()
        if cell.attrs.get("dd-focal") == "1" or fill in accent:
            focal.append(cell)
            continue
        alpha = ink.get(fill)
        if alpha is None or not LO_ALPHA - 1e-9 <= alpha <= HI_ALPHA + 1e-9:
            out.append(
                Finding(
                    "LR-Y-heatmap-010",
                    f"cell fill {fill or 'none'} is not on the single ink ramp (alpha 0.05–0.70)",
                    cell=cell.id,
                    fix="rebuild from the spec; non-focal cells use one ink ramp",
                )
            )
            continue
        cells.append((float(vc.attrs["dd-value"]), alpha, cell, vc))
        want = theme.c("paper" if alpha >= FLIP - 1e-9 else "ink").lower()
        if vc.style.get("fontColor", "").lower() != want:
            out.append(
                Finding(
                    "LR-Y-heatmap-013",
                    f"value text on a {alpha:.2f} fill should be {'paper' if alpha >= FLIP else 'ink'}",
                    cell=vc.id,
                    severity="warn",
                    fix=f"text flips to paper at alpha ≥ {FLIP}",
                )
            )
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-heatmap-012",
                f"{len(focal)} accent cells; a heatmap has one focal cell",
                cell=focal[1].id,
                fix="keep the accent on the cell the title is about",
            )
        )
    # Monotone: no cell may be lighter than any cell with a smaller value.
    cells.sort(key=lambda t: (t[0], t[1]))
    darkest: tuple[float, float] | None = None  # (value, alpha) of the darkest smaller value
    for _, group in itertools.groupby(cells, key=lambda t: t[0]):
        members = list(group)
        if darkest is not None:
            for v, a, c, _vc in members:
                if a < darkest[1] - 1e-9:
                    out.append(
                        Finding(
                            "LR-Y-heatmap-011",
                            f"ramp is not monotone: value {v:g} ({a:.2f}) is lighter than "
                            f"value {darkest[0]:g} ({darkest[1]:.2f})",
                            cell=c.id,
                            fix="opacity must never decrease as the value grows",
                        )
                    )
        top = max(members, key=lambda t: t[1])
        if darkest is None or top[1] > darkest[1]:
            darkest = (top[0], top[1])
    return out
