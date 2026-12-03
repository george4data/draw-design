"""Polar chart: one series over 4–8 cyclic categories (PRD §12.4 #44, reference type-polar.md).

Spec block `polar.categories[]` → one node per category: its name, set horizontally outside the
outer ring (so callouts and the accent budget see it). Everything quantitative is decoration:
five grid rings at 20 % steps, one faint spoke per category, and the value encoding itself, a
ray from the centre whose length is exactly `R · value / max`, capped by a constant-size marker
(a lollipop). There are no wedges or fills: radius is the only encoding. Rays and markers sit at
exact data positions (`mark=True`) and carry `dd-value` / `dd-max` / `dd-r`, which the lint hook
re-reads (marker centre to ring centre) to prove ray length still encodes the data.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode, Point
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec

BLOCK = "polar"
R_MAX = 160  # outer ring radius; multiples of 20 keep every ring (R/5 steps) on the 4px grid
R_MIN = 100
R_STEP = 20
RINGS = 5
LABEL_GAP = 16  # outer ring → nearest corner of a category label block
NAME_H = 16
VALUE_H = 12
EYEBROW_H = 16  # unit line above the chart
NOTE_H = 20
VERTICAL = math.sin(math.radians(15))  # within 15° of vertical: centred label


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _cats(spec: Spec) -> list[dict[str, Any]]:
    cats: list[dict[str, Any]] = _block(spec)["categories"]
    return cats


def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    spec.nodes = [
        Node(id=c["id"], label=c["label"], role="category", focal=bool(c.get("focal", False)), index=i)
        for i, c in enumerate(_cats(spec))
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    b = _block(spec)
    scale = b["scale"]
    if float(scale.get("min", 0)) != 0:
        out.append(
            Finding(
                "LR-Y-polar-001",
                f"scale.min is {_num(scale['min'])}; a polar chart's radius starts at zero",
                pointer=f"/{BLOCK}/scale/min",
                fix="set scale.min to 0 (truncated radial scales lie about magnitude) or use a bar chart",
            )
        )
    top = float(scale["max"])
    if not math.isfinite(top) or top <= 0:
        out.append(
            Finding(
                "LR-Y-polar-002",
                "scale.max must be a finite number greater than 0",
                pointer=f"/{BLOCK}/scale/max",
            )
        )
        top = math.inf
    seen: dict[str, int] = {}
    for i, c in enumerate(_cats(spec)):
        v = float(c["value"])
        if not math.isfinite(v) or v < 0 or v > top:
            out.append(
                Finding(
                    "LR-Y-polar-002",
                    f"value {_num(v)} of {c['label']!r} is outside 0–{_num(top)}",
                    pointer=f"/{BLOCK}/categories/{i}/value",
                    fix="raise scale.max or correct the value; negative values need another chart",
                )
            )
        key = c["label"].strip().lower()
        if key in seen:
            out.append(
                Finding(
                    "LR-Y-polar-003",
                    f"category label {c['label']!r} repeats category {seen[key]}",
                    pointer=f"/{BLOCK}/categories/{i}/label",
                    fix="each category is one position on the circle; merge or rename",
                )
            )
        seen.setdefault(key, i)
    focal = [i for i, c in enumerate(_cats(spec)) if c.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-polar-004",
                f"{len(focal)} focal categories; a polar chart accents at most one",
                pointer=f"/{BLOCK}/categories/{focal[1]}/focal",
                fix="keep focal on the one category the reader must see first",
            )
        )
    for top_key in ("nodes", "edges", "zones"):
        if spec.raw.get(top_key):
            out.append(
                Finding(
                    "LR-Y-polar-005",
                    f"polar draws from polar.categories; {top_key} is not used",
                    pointer=f"/{top_key}",
                    fix=f"remove {top_key}",
                )
            )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, 40, NAME_H), treatment="focal" if n.focal else "mark")
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    return [], []  # accent marks the one category; position and numbers carry the data


# ---------------------------------------------------------------- geometry


@dataclass
class _Label:
    name: Box
    value: Box
    align: str


def _angle(i: int, n: int, start: float, clockwise: bool) -> float:
    return math.radians(start) + (1 if clockwise else -1) * 2 * math.pi * i / n


def _labels(
    cats: list[dict[str, Any]], r: float, start: float, cw: bool, ramp: dict[str, Any]
) -> list[_Label]:
    """Name + value label blocks around a circle of radius r centred on the origin."""
    out: list[_Label] = []
    n = len(cats)
    name_px, val_px = int(ramp["node"]), int(ramp["arrow"])
    for i, c in enumerate(cats):
        th = _angle(i, n, start, cw)
        ux, uy = math.cos(th), math.sin(th)
        name_w = kit.ceil4(kit.width(c["label"], name_px, "sans") * 1.06 + 8)
        val_w = kit.ceil4(kit.width(_num(float(c["value"])), val_px, "mono") + 8)
        w, h = max(name_w, val_w), NAME_H + VALUE_H
        px, py = (r + LABEL_GAP) * ux, (r + LABEL_GAP) * uy
        if abs(ux) < VERTICAL:
            x, align = px - w / 2, "center"
        elif ux > 0:
            x, align = px, "left"
        else:
            x, align = px - w, "right"
        if abs(uy) < VERTICAL:
            y = py - h / 2
        elif uy > 0:
            y = py
        else:
            y = py - h
        x, y = float(kit.round4(x)), float(kit.round4(y))
        value_first = uy < -VERTICAL  # upper half: the number sits farther out, above the name
        if value_first:
            value, name = Box(x, y, w, VALUE_H), Box(x, y + VALUE_H, w, NAME_H)
        else:
            name, value = Box(x, y, w, NAME_H), Box(x, y + NAME_H, w, VALUE_H)
        out.append(_Label(name, value, align))
    return out


def _extent(r: float, labels: list[_Label]) -> Box:
    box = Box(-r, -r, 2 * r, 2 * r)
    for lb in labels:
        box = box.union(lb.name).union(lb.value)
    return box


def _rays_ok(labels: list[_Label]) -> bool:
    boxes = [lb.name.union(lb.value) for lb in labels]
    return not any(a.inflate(4).intersects(b) for i, a in enumerate(boxes) for b in boxes[i + 1 :])


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    b = _block(spec)
    cats = _cats(spec)
    n = len(cats)
    start = float(b.get("startAngle", -90))
    cw = bool(b.get("clockwise", True))
    top = float(b["scale"]["max"])
    unit = str(b.get("unit", ""))
    note = str(b.get("note", ""))
    head = EYEBROW_H + 16 if unit else 0
    foot = 24 + NOTE_H if note else 0

    unit_text = f"{unit} · 0–{_num(top)}".upper() if unit else ""
    unit_w = kit.ceil4(kit.width(unit_text, 8, "mono", 0.14) + 8) if unit else 0
    note_w = kit.ceil4(kit.width(note, 13, "serif") + 16) if note else 0

    def beside(ext: Box, w: float) -> bool:
        """A text of width w fits in the margin left of a centred chart: no row reserved for it."""
        return not fit and (area.w - ext.w) / 2 >= w + 16

    def too_big(ext: Box) -> bool:
        extra = (0 if beside(ext, unit_w) else head) + (0 if beside(ext, note_w) else foot)
        return ext.w > area.w or ext.h + extra > area.h

    r = float(R_MAX)
    labels = _labels(cats, r, start, cw, ramp)
    ext = _extent(r, labels)
    while not fit and (too_big(ext) or not _rays_ok(labels)):
        r -= R_STEP
        if r < R_MIN:
            raise kit.over_capacity(
                f"the polar chart needs a radius of at least {R_MIN}px with its labels; the content "
                f"area is {area.w:.0f}×{area.h:.0f}",
                "use a taller preset (doc-wide, social-square) or fit, or shorten category labels",
                pointer=f"/{BLOCK}/categories",
            )
        labels = _labels(cats, r, start, cw, ramp)
        ext = _extent(r, labels)
    if not _rays_ok(labels):
        raise kit.over_capacity(
            "category labels overlap each other around the circle",
            "shorten category labels",
            pointer=f"/{BLOCK}/categories",
        )
    unit_side, note_side = beside(ext, unit_w), beside(ext, note_w)
    head = 0 if unit_side else head
    foot = 0 if note_side else foot
    if fit:
        cx, cy = area.x - ext.x, area.y + head - ext.y
    else:
        cx = area.x + (area.w - ext.w) / 2 - ext.x
        cy = area.y + head + (area.h - head - foot - ext.h) / 2 - ext.y
    cx, cy = float(kit.round4(cx)), float(kit.round4(cy))

    # Grid rings (20 % … 100 %), spokes and scale labels on the first axis.
    for k in range(1, RINGS + 1):
        rr = r * k / RINGS
        page.extras.append(
            ExtraCell(
                f"ring-{k}",
                "polar-ring",
                Box(cx - rr, cy - rr, 2 * rr, 2 * rr),
                style=kit.ellipse_style(
                    theme, fill="none", stroke="ruleSolid" if k == RINGS else "rule", stroke_width=0.8
                ),
                z="back",
            )
        )
    for i in range(n):
        th = _angle(i, n, start, cw)
        page.extras.append(
            ExtraCell(
                f"spoke-{i + 1}",
                "polar-spoke",
                Box(cx, cy, 0, 0),
                style=kit.polyline_style(theme, "rule", 0.8),
                points=[(cx, cy), (cx + r * math.cos(th), cy + r * math.sin(th))],
                z="back",
            )
        )
    arrow_px = int(ramp["arrow"])
    th0 = _angle(0, n, start, cw)
    for k in range(1, RINGS + 1):
        rr = r * k / RINGS
        text = _num(top * k / RINGS)
        tw = kit.ceil4(kit.width(text, arrow_px, "mono") + 4)
        # Beside the first spoke, on its counter-clockwise side, centred on the ring.
        px, py = cx + rr * math.cos(th0), cy + rr * math.sin(th0)
        box = Box(kit.round4(px - 8 - tw), kit.round4(py - VALUE_H / 2), tw, VALUE_H)
        page.extras.append(
            ExtraCell(
                f"scale-{k}",
                "polar-scale",
                box,
                label=text,
                style=kit.text_style(theme, family="mono", size=arrow_px, color="soft", align="right"),
            )
        )

    # Value rays and endpoint markers: non-focal first, the focal ray last (drawn on top).
    order = sorted(range(n), key=lambda i: bool(cats[i].get("focal")))
    for i in order:
        c = cats[i]
        v = float(c["value"])
        if v <= 0:
            continue  # zero: no ray, no marker; the spoke and the "0" value label remain
        focal = bool(c.get("focal"))
        th = _angle(i, n, start, cw)
        rv = r * v / top
        end: Point = (cx + rv * math.cos(th), cy + rv * math.sin(th))
        data = {"dd-value": _num(v), "dd-max": _num(top), "dd-r": _num(r)}
        page.extras.append(
            ExtraCell(
                f"ray-{c['id']}",
                "polar-ray",
                Box(cx, cy, 0, 0),
                style=kit.polyline_style(theme, "accent" if focal else "muted", 2.4 if focal else 2.0),
                points=[(cx, cy), end],
                mark=True,
                user=data,
            )
        )
        mr = 5 if focal else 4
        page.extras.append(
            ExtraCell(
                f"marker-{c['id']}",
                "polar-marker",
                Box(end[0] - mr, end[1] - mr, 2 * mr, 2 * mr),
                style=kit.ellipse_style(
                    theme, fill="paper", stroke="accent" if focal else "muted", stroke_width=1.2
                ),
                mark=True,
                user=data,
            )
        )

    name_px = int(ramp["node"])
    for c, lb in zip(cats, labels, strict=True):
        focal = bool(c.get("focal"))
        pn = page.nodes[c["id"]]
        pn.box = lb.name.moved(cx, cy)
        pn.style = kit.text_style(
            theme,
            family="sans",
            size=name_px,
            color="accent" if focal else "ink",
            align=lb.align,
            bold=True,
        )
        pn.label = kit.esc(c["label"])
        page.extras.append(
            ExtraCell(
                f"value-{c['id']}",
                "polar-value",
                lb.value.moved(cx, cy),
                label=_num(float(c["value"])),
                style=kit.text_style(
                    theme, family="mono", size=arrow_px, color="accent" if focal else "muted", align=lb.align
                ),
            )
        )

    chart = ext.moved(cx, cy)
    if unit:
        page.extras.append(
            ExtraCell(
                "unit",
                "polar-unit",
                Box(
                    area.x if not fit else chart.x,
                    area.y if unit_side else kit.round4(chart.y - head),
                    unit_w,
                    EYEBROW_H,
                ),
                label=kit.tracked(unit_text, 0.14),
                html=True,
                style=kit.text_style(theme, family="mono", size=8, color="muted", align="left"),
            )
        )
    if note:
        page.extras.append(
            ExtraCell(
                "note",
                "note",
                Box(
                    area.x if not fit else chart.x,
                    kit.round4(area.bottom - NOTE_H) if note_side else kit.ceil4(chart.bottom + 24),
                    note_w,
                    NOTE_H,
                ),
                label=note,
                style=kit.text_style(
                    theme, family="callout", size=13, color="muted", italic=True, align="left"
                ),
            )
        )


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    focal = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-role") == "category" and c.attrs.get("dd-focal") == "1"
    ]
    if len(focal) > 1:
        out.append(Finding("LR-Y-polar-004", f"{len(focal)} focal categories; at most one", cell=focal[1].id))
    # The lint model keeps only waypoints of free edges (not their source / target points), so
    # the encoding is re-read from the markers: each sits at the end of its ray.
    rings = [c.abs_box for c in page.cells.values() if c.attrs.get("dd-role") == "polar-ring" and c.abs_box]
    if not rings:
        return out
    outer = max(rings, key=lambda b: b.w)
    for c in page.cells.values():
        if c.attrs.get("dd-role") != "polar-marker" or c.abs_box is None:
            continue
        try:
            v, top, r = (float(c.attrs[k]) for k in ("dd-value", "dd-max", "dd-r"))
        except (KeyError, ValueError):
            continue
        got = math.hypot(c.abs_box.cx - outer.cx, c.abs_box.cy - outer.cy)
        want = r * v / top
        if abs(got - want) > min(0.75, 0.05 * r):
            out.append(
                Finding(
                    "LR-Y-polar-006",
                    f"ray is {got:.1f}px long; value {v:g} of {top:g} needs {want:.1f}px",
                    cell=c.id,
                    fix="rebuild from the spec; ray length is the encoding",
                )
            )
    return out
