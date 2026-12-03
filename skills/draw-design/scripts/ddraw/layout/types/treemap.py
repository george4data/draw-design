"""Treemap (PRD §12.4 #42, reference type-treemap.md): part-of-whole where relative size is the story.

Spec block `treemap.items[]` (4–8 parts) → one node per part (id = slugged label), laid out by
the squarified algorithm (Bruls, Huizing & van Wijk 2000): sort descending, lay each row against
the shorter side of the remaining rectangle. Cell edges snap to the 4px grid with a 4px gutter;
because snapping moves area, every interior edge is tried at both neighbouring grid lines and the
combination with the smallest worst-case *relative* area error wins (deterministic). Each cell
carries `dd-meta-share` (its true percentage), which the lint hook re-checks against the drawn
geometry. Fills are one rank-ordered ink ramp; one optional accent cell. Labels sit inside the
cell in tiers by size; a part too small to label gets an info disc (when it fits) and a legend
entry, never a dropped cell.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import axes, kit
from ddraw.layout import page as page_mod
from ddraw.layout.types import _gridcells as gc
from ddraw.lint.model import Cell, DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "treemap"
SLUG = "treemap"
GUTTER = 4
PAD = 16  # label inset from the cell edge
RAMP = (0.15, 0.12, 0.10, 0.08, 0.05, 0.04, 0.03, 0.02)  # non-focal ink alpha by rank (largest first)
FOCAL_ALPHA = 0.15
DISC = 12  # info disc diameter
MAX_ERR = 0.10  # lint: worst relative area error a drawn cell may have
FIT_PLOT = (880, 400)
MAX_COMBOS = 4096
SLACK = (0, 4, 8, 12, 16)  # px the plot may give up per axis to lower the worst area error


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def _items(spec: Spec) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = _block(spec).get("items", [])
    return items


def item_id(label: str) -> str:
    return gc.node_id(label, prefix="t")


# ---------------------------------------------------------------- squarified layout


def _worst(row: list[float], short: float) -> float:
    s = sum(row)
    return max(max(row) * short * short / (s * s), s * s / (short * short * min(row)))


Rect = tuple[float, float, float, float]  # x0, y0, x1, y1


def squarify(areas: list[float], x0: float, y0: float, x1: float, y1: float) -> list[Rect]:
    """Squarified rectangles for `areas` (sorted descending, summing to the rectangle's area), in
    input order. Shared edges are the same float, so snapping treats them as one boundary."""
    out: list[Rect] = []
    i, n = 0, len(areas)
    while i < n:
        w, h = x1 - x0, y1 - y0
        short = min(w, h)
        row = [areas[i]]
        i += 1
        while i < n and _worst([*row, areas[i]], short) <= _worst(row, short):
            row.append(areas[i])
            i += 1
        s = sum(row)
        last = i == n
        if w >= h:  # a column against the left edge (the short side is the height)
            t = s / h
            xe = x1 if last else x0 + t
            y = y0
            for k, a in enumerate(row):
                ye = y1 if k == len(row) - 1 else y + a / t
                out.append((x0, y, xe, ye))
                y = ye
            x0 = xe
        else:  # a row against the top edge
            t = s / w
            ye = y1 if last else y0 + t
            x = x0
            for k, a in enumerate(row):
                xe = x1 if k == len(row) - 1 else x + a / t
                out.append((x, y0, xe, ye))
                x = xe
            y0 = ye
    return out


def _errors(boxes: list[Box], shares: list[float]) -> list[float]:
    areas = [b.w * b.h for b in boxes]
    total = sum(areas)
    return [abs(a / total - s) / s for a, s in zip(areas, shares, strict=True)]


def snap(rects: list[Rect], shares: list[float]) -> list[Box] | None:
    """Cell boxes on the 4px grid with a 4px gutter (each slot loses 4px on its right and bottom).
    Every interior edge is tried on both neighbouring grid lines; the combination with the smallest
    worst relative area error wins. None when some part cannot keep a cell (merge it into Other)."""
    xs = sorted({v for r in rects for v in (r[0], r[2])})
    ys = sorted({v for r in rects for v in (r[1], r[3])})

    def options(v: float) -> list[float]:
        lo, hi = math.floor(v / 4) * 4, math.ceil(v / 4) * 4
        return [float(lo)] if lo == hi else [float(lo), float(hi)]

    free = [("x", v) for v in xs if v not in (xs[0], xs[-1])] + [
        ("y", v) for v in ys if v not in (ys[0], ys[-1])
    ]
    choices = [options(v) for _, v in free]
    if math.prod(len(c) for c in choices) > MAX_COMBOS:
        choices = [[float(round(v / 4) * 4)] for _, v in free]
    best: tuple[float, float, list[Box]] | None = None
    for combo in itertools.product(*choices):
        mx = {xs[0]: xs[0], xs[-1]: xs[-1]}
        my = {ys[0]: ys[0], ys[-1]: ys[-1]}
        for (axis, v), s in zip(free, combo, strict=True):
            (mx if axis == "x" else my)[v] = s
        boxes = []
        for x0, y0, x1, y1 in rects:
            bx0, by0, bx1, by1 = mx[x0], my[y0], mx[x1], my[y1]
            boxes.append(Box(bx0, by0, bx1 - bx0 - GUTTER, by1 - by0 - GUTTER))
        if any(b.w < 4 or b.h < 4 for b in boxes):
            continue
        errs = _errors(boxes, shares)
        key = (max(errs), sum(errs))
        if best is None or key < best[:2]:
            best = (key[0], key[1], boxes)
    return best[2] if best else None


def plot_boxes(px: float, py: float, pw: int, ph: int, shares: list[float]) -> list[Box] | None:
    """Squarified, snapped cells inside a plot of at most `pw` × `ph` at (px, py). The plot may give
    up to 16px on either side when that lowers the worst relative area error (the grid moves area,
    and a slightly different extent often moves it less)."""
    best: tuple[float, list[Box]] | None = None
    for dw, dh in itertools.product(SLACK, SLACK):
        w, h = pw - dw + GUTTER, ph - dh + GUTTER
        rects = squarify([s * w * h for s in shares], px, py, px + w, py + h)
        boxes = snap(rects, shares)
        if boxes is None:
            continue
        err = max(_errors(boxes, shares))
        if best is None or err < best[0] - 1e-9:
            best = (err, boxes)
    return best[1] if best else None


# ---------------------------------------------------------------- labels


@dataclass
class Part:
    item: dict[str, Any]
    index: int  # declaration order
    value: float
    share: float  # 0–1
    rank: int  # 0 = largest non-focal


def _fmt_value(block: dict[str, Any], v: float) -> str:
    return f"{block.get('prefix', '')}{axes.fmt_number(v)}{block.get('suffix', '')}"


def fmt_share(share: float) -> str:
    pct = share * 100
    return f"{axes.fmt_number(round(pct, 1))}%" if pct < 1 else f"{round(pct):d}%"


def _parts(block: dict[str, Any]) -> list[Part]:
    items = block["items"]
    total = sum(float(i["value"]) for i in items)
    order = sorted(range(len(items)), key=lambda k: (-float(items[k]["value"]), k))
    parts = [Part(items[k], k, float(items[k]["value"]), float(items[k]["value"]) / total, 0) for k in order]
    rank, prev = -1, None
    for p in parts:
        if p.item.get("focal"):
            continue
        if p.value != prev:
            rank += 1
            prev = p.value
        p.rank = rank
    return parts


def ramp_alpha(rank: int) -> float:
    return RAMP[min(rank, len(RAMP) - 1)]


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    block = _block(spec)
    if not block or any(float(i["value"]) <= 0 for i in block["items"]):
        return
    total = sum(float(i["value"]) for i in block["items"])
    spec.nodes = [
        Node(
            id=item_id(it["label"]),
            label=it["label"],
            role="part",
            focal=bool(it.get("focal")),
            meta={
                "share": f"{float(it['value']) / total * 100:.4f}",
                "value": axes.data_attr(float(it["value"])),
            },
            index=i,
        )
        for i, it in enumerate(block["items"])
    ]


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                f"LR-Y-{SLUG}-000",
                'treemap diagrams need a "treemap" block with items',
                pointer=f"/{BLOCK}",
                fix=f"see references/type-{SLUG}.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    items = block["items"]
    most = registry.type_budget(SLUG, spec.detail).get("cells", 8)
    if len(items) > most:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-002",
                f"{len(items)} parts; past {most} the tail becomes unlabelable slivers",
                pointer=f"/{BLOCK}/items",
                fix='group the tail into one "Other" part and name what it holds in the note',
            )
        )
    elif len(items) < 4:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-002",
                f"{len(items)} parts; a treemap needs 4–8 (a sentence or a bar says fewer)",
                pointer=f"/{BLOCK}/items",
                severity="warn",
            )
        )
    focal = [i for i, it in enumerate(items) if it.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-001",
                f"{len(focal)} focal parts; a treemap accents one",
                pointer=f"/{BLOCK}/items/{focal[1]}/focal",
                fix="keep the accent on the part the title is about",
            )
        )
    for i, it in enumerate(items):
        if float(it["value"]) <= 0:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-006",
                    f"{it['label']!r} has value {it['value']}; area cannot show zero",
                    pointer=f"/{BLOCK}/items/{i}/value",
                    fix="drop a part that is truly absent and say so in the note, or merge into Other",
                )
            )
    slugs = [item_id(it["label"]) for it in items]
    dupes = sorted({it["label"] for it in items if slugs.count(item_id(it["label"])) > 1})
    if dupes:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-004",
                f"part labels collide: {', '.join(dupes)}",
                pointer=f"/{BLOCK}/items",
                fix="name every part distinctly (node ids are the slugged labels)",
            )
        )
    if "total" in block and not any(f.severity == "error" for f in out):
        stated, parts = float(block["total"]), sum(float(it["value"]) for it in items)
        if abs(stated - parts) > _tolerance(items):
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-003",
                    f"the parts sum to {axes.fmt_number(parts)}; "
                    f"the stated total is {axes.fmt_number(stated)}",
                    pointer=f"/{BLOCK}/total",
                    fix="a treemap shows a whole: add the missing part (or Other), or fix the total",
                )
            )
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-005",
                "treemaps are drawn from the treemap block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="remove nodes/edges",
            )
        )
    return out


def _decimals(v: float) -> int:
    s = axes.fmt_number(v).replace(",", "")
    return len(s.split(".")[1]) if "." in s else 0


def _tolerance(items: list[dict[str, Any]]) -> float:
    """Display rounding: each part may be off by half its last printed digit."""
    return float(sum(0.5 / 10 ** _decimals(float(it["value"])) for it in items)) + 1e-9


def _rounded_note(block: dict[str, Any], parts: list[Part]) -> bool:
    """True when the printed parts do not reconcile exactly (shares or the stated total)."""
    shares = sum(float(fmt_share(p.share)[:-1]) for p in parts)
    if abs(shares - 100) > 1e-6:
        return True
    return "total" in block and abs(float(block["total"]) - sum(p.value for p in parts)) > 1e-9


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, 8, 8), treatment="focal" if n.focal else "mark") for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    # The keys list the parts too small to label, which depends on the layout: `layout` sets
    # `page.layout_legend` and reserves the strip's room itself.
    return Legend()


def _cell_style(theme: Theme, part: Part) -> str:
    if part.item.get("focal"):
        return kit.box_style(theme, fill=("accent", FOCAL_ALPHA), stroke="accent", stroke_width=1.5, radius=2)
    return kit.box_style(
        theme, fill=("ink", ramp_alpha(part.rank)), stroke=("ink", 0.30), stroke_width=1.0, radius=2
    )


def _disc_style(theme: Theme) -> str:
    return kit.ellipse_style(
        theme,
        fill="ink",
        stroke="none",
        extra=[
            ("fontFamily", theme.font("mono")),
            ("fontSize", "8"),
            ("fontStyle", "1"),
            ("fontColor", theme.c("paper")),
        ],
    )


def _note(block: dict[str, Any], parts: list[Part]) -> str:
    bits = []
    if block.get("encoding"):
        bits.append(f"Area = {block['encoding']}")
    if block.get("note"):
        bits.append(str(block["note"]))
    if "total" in block:
        bits.append(f"{_fmt_value(block, float(block['total']))} total")
    if _rounded_note(block, parts):
        bits.append("parts rounded, may not sum")
    return " · ".join(bits)


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    block = _block(page.spec)
    parts = _parts(block)
    focal = next((p for p in parts if p.item.get("focal")), None)
    note = _note(block, parts)

    def keys_for(unlabelled: set[int], discs: set[int]) -> Legend:
        return Legend(_keys(theme, block, parts, focal, unlabelled, discs), note)

    # The legend lists the parts too small to label, which depends on the plot, which depends on
    # the legend: the module sets `page.layout_legend` and keeps the room for it itself.
    if fit:  # fixed plot height; the plot widens to the strip, so iterate until the keys settle
        unlabelled: set[int] = set()
        discs: set[int] = set()
        for _ in range(4):
            lg = keys_for(unlabelled, discs)
            cells, got_unlabelled, got_discs = _arrange(
                page, area, fit, area.bottom, _fit_w(page, lg), parts, focal
            )
            if (got_unlabelled, got_discs) == (unlabelled, discs):
                break
            unlabelled, discs = got_unlabelled, got_discs
        else:
            lg = keys_for(unlabelled, discs)
    else:
        cells, lg = _settle(page, area, parts, focal, keys_for)
    page.extras.extend(cells)
    page.layout_legend = lg


def _settle(
    page: Page,
    area: Box,
    parts: list[Part],
    focal: Part | None,
    keys_for: Callable[[set[int], set[int]], Legend],
) -> tuple[list[ExtraCell], Legend]:
    """Plot height at a fixed page size. Walk the plot's bottom up from the room the shortest
    legend leaves, in 4px steps; a height is honest when the legend it needs (its too-small
    parts) fits under it. Take the tallest honest height, or one up to 16px shorter when that
    labels more parts (the snapped squarify is not monotone in the height)."""
    top = area.bottom - page_mod.legend_reserve(page, keys_for(set(), set()))
    best: tuple[int, float] | None = None  # unlabelled parts, plot bottom
    cb = top
    while cb > area.y and (best is None or (best[0] and cb >= best[1] - SLACK[-1])):
        _, unlabelled, discs = _arrange(page, area, False, cb, 0, parts, focal)
        honest = page_mod.legend_reserve(page, keys_for(unlabelled, discs)) <= area.bottom - cb
        if honest and (best is None or len(unlabelled) < best[0]):
            best = (len(unlabelled), cb)
        cb -= 4
    if best is None:
        raise kit.over_capacity(
            "the parts too small to label leave no room for the treemap and its legend",
            "use a taller preset or fit, or merge the smallest parts into one named Other",
            pointer=f"/{BLOCK}/items",
        )
    cells, unlabelled, discs = _arrange(page, area, False, best[1], 0, parts, focal)
    return cells, keys_for(unlabelled, discs)


def _fit_w(page: Page, lg: Legend) -> int:
    """At size fit: the legend strip's natural width (capped like the pipeline caps the frame at
    1280px), so the plot can widen to it and the plot and the strip share edges."""
    if not page.spec.legend or not lg.entries:
        return 0
    return kit.ceil4(min(page_mod.legend_natural_width(lg), 1280 - 2 * int(page.preset["safe"])))


def _arrange(
    page: Page,
    area: Box,
    fit: bool,
    content_bottom: float,
    fit_w: int,
    parts: list[Part],
    focal: Part | None,
) -> tuple[list[ExtraCell], set[int], set[int]]:
    """Place the cells and their labels; return the label cells, the parts without a full label
    and the parts carrying an info disc."""
    theme = kit.theme_of(page)
    block = _block(page.spec)
    ramp = page.ramp
    # Name tiers (reference: node-name 12–14px): large cells take node + 2, medium cells node.
    tiers, val_px = (int(ramp["node"]) + 2, int(ramp["node"])), int(ramp["sublabel"])
    whole = str(block.get("whole", ""))
    headline = focal or parts[0]
    if fit:  # natural size, widened to the legend strip so the plot and the strip share edges
        pw, ph = max(FIT_PLOT[0], fit_w), FIT_PLOT[1]
    else:
        pw, ph = int(area.w) // 4 * 4, int(content_bottom - area.y) // 4 * 4
    boxes = plot_boxes(float(area.x), float(area.y), pw, ph, [p.share for p in parts])
    if boxes is None:
        raise kit.over_capacity(
            "the smallest part is too small to draw a cell on the 4px grid",
            'merge the smallest parts into one named "Other", or use a bar chart',
            pointer=f"/{BLOCK}/items",
        )
    cells: list[ExtraCell] = []
    unlabelled: set[int] = set()
    discs: set[int] = set()
    for p, box in zip(parts, boxes, strict=True):
        cid = item_id(p.item["label"])
        pn = page.nodes[cid]
        pn.box = box
        pn.label = ""
        pn.style = _cell_style(theme, p)
        name = str(p.item["label"])
        value = _fmt_value(block, p.value)
        share = fmt_share(p.share)
        full = f"{value} · {share}" + (f" of {whole}" if p is headline and whole else "")
        room = box.w - PAD - 8
        name_px = next((px for px in tiers if gc.tw(name, px, "sans") <= room), 0)
        if box.h >= 56 and name_px:
            line = next(
                (t for t in (full, f"{value} · {share}", value) if gc.tw(t, val_px, "mono", 0.04) <= room), ""
            )
            cells.append(
                gc.text_in(
                    theme,
                    f"{cid}-name",
                    cid,
                    Box(PAD, 12, room, 20),
                    name,
                    family="sans",
                    size=name_px,
                    color="ink",
                    bold=True,
                    role="part-name",
                )
            )
            if line:
                cells.append(
                    gc.text_in(
                        theme,
                        f"{cid}-value",
                        cid,
                        Box(PAD, 36, room, 12),
                        line,
                        size=val_px,
                        color="muted",
                        tracking=0.04,
                        role="part-value",
                    )
                )
            else:
                unlabelled.add(p.index)
            continue
        unlabelled.add(p.index)
        abbr = str(p.item.get("abbr", ""))
        if abbr and box.w >= gc.tw(abbr, val_px, "mono", 0.08) + 16 and box.h >= 28:
            cells.append(
                gc.text_in(
                    theme,
                    f"{cid}-abbr",
                    cid,
                    Box(0, 0, box.w, box.h),
                    abbr.upper(),
                    size=val_px,
                    color="ink",
                    align="center",
                    bold=True,
                    tracking=0.08,
                    role="part-abbr",
                )
            )
        elif box.w >= DISC + 4 and box.h >= DISC + 4:
            dy = 12 if box.h >= DISC + 24 else (box.h - DISC) / 2
            cells.append(
                ExtraCell(
                    f"{cid}-info",
                    "info-mark",
                    Box((box.w - DISC) / 2, dy, DISC, DISC),
                    label="i",
                    style=_disc_style(theme),
                    parent=cid,
                    mark=True,
                )
            )
            discs.add(p.index)
    return cells, unlabelled, discs


def _keys(
    theme: Theme,
    block: dict[str, Any],
    parts: list[Part],
    focal: Part | None,
    unlabelled: set[int],
    discs: set[int],
) -> list[LegendEntry]:
    keys: list[LegendEntry] = []
    if focal is not None:
        text = str(block.get("focalKey", f"{focal.item['label']} · the focal share"))
        keys.append(LegendEntry("focal", text, [gc.swatch(theme, ("accent", FOCAL_ALPHA), "accent", 1.5)]))
    others = [p for p in parts if p is not focal]
    if len(others) > 1:
        what = str(block.get("rampKey", "Other parts" if focal else "Parts"))
        keys.append(
            LegendEntry(
                "ramp",
                f"{what} · stronger contrast is larger",
                [gc.swatch(theme, ("ink", 0.12), ("ink", 0.30))],
            )
        )
    for p in parts:
        if p.index not in unlabelled:
            continue
        text = f"{p.item['label']} · {_fmt_value(block, p.value)}, {fmt_share(p.share)} — too small to label"
        if p.index in discs:
            sw = LegendSwatch(_disc_style(theme), DISC, DISC)
        else:
            sw = gc.swatch(theme, ("ink", ramp_alpha(p.rank)), ("ink", 0.30))
        keys.append(LegendEntry(f"part-{p.index}", text, [sw]))
    return keys


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    if ctx.theme is None:
        return []
    theme = ctx.theme
    accent = {theme.c("accent", k / 20).lower() for k in range(1, 21)} | {theme.c("accent").lower()}
    ink = {theme.c("ink", a).lower(): a for a in sorted(set(RAMP))}
    cells = [
        c
        for c in page.cells.values()
        if "dd-meta-share" in c.attrs and c.attrs.get("dd-deco") != "1" and c.abs_box is not None
    ]
    out: list[Finding] = []
    if not cells:
        return out
    boxes = [_box(c) for c in cells]
    shares = [float(c.attrs["dd-meta-share"]) / 100 for c in cells]
    if all(s > 0 for s in shares) and all(b.w > 0 and b.h > 0 for b in boxes):
        for c, err in zip(cells, _errors(boxes, shares), strict=True):
            if err > MAX_ERR:
                out.append(
                    Finding(
                        f"LR-Y-{SLUG}-010",
                        f"drawn area is off its {float(c.attrs['dd-meta-share']):.2f}% share by "
                        f"{err * 100:.1f}% (relative); at most {MAX_ERR * 100:.0f}%",
                        cell=c.id,
                        fix="area is the only encoding: rebuild from the spec, never resize a cell by hand",
                    )
                )
    focal = [c for c in cells if c.style.get("fillColor", "").lower() in accent]
    if len(focal) > 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-011",
                f"{len(focal)} accent cells; a treemap accents one part",
                cell=focal[1].id,
                fix="keep the accent on the editorially focal part",
            )
        )
    ramp = sorted(
        (
            (float(c.attrs["dd-meta-share"]), ink.get(c.style.get("fillColor", "").lower(), -1.0), c)
            for c in cells
            if c not in focal
        ),
        key=lambda t: t[0],
    )
    for (s0, a0, _), (s1, a1, c1) in itertools.pairwise(ramp):
        if a0 < 0 or a1 < 0 or (s1 > s0 + 1e-9 and a1 < a0 - 1e-9):
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-012",
                    "the ink ramp is off: a larger part must never be lighter than a smaller one",
                    cell=c1.id,
                    fix="rebuild from the spec; non-focal fills are one rank-ordered ink ramp",
                )
            )
            break
    for c in page.cells.values():
        if c.role == "info-mark" and c.parent in page.cells:
            parent = page.cells[c.parent]
            if (
                parent.abs_box is not None
                and c.abs_box is not None
                and not parent.abs_box.contains(c.abs_box)
            ):
                out.append(
                    Finding(
                        f"LR-Y-{SLUG}-013",
                        "the info disc crosses its cell's boundary",
                        cell=c.id,
                        fix="drop the disc; the legend names the part",
                    )
                )
    return out


def _box(c: Cell) -> Box:
    assert c.abs_box is not None
    return c.abs_box
