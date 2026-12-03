"""Waterfall (PRD §12.4 #41, reference type-waterfall.md): start total → signed bridges → end total.

Spec block `waterfall` → one node per bar: a transparent column on the 4px grid holding the bar
mark, its value label and its name (as in the bar chart). Totals (and at most one subtotal) stand
on the zero baseline; each bridge spans exactly the running total before and after it. A carry
line transports the running total across every gap at its own level. Sign is encoded by fill
weight (increase tinted, decrease hollow) and by the printed sign, never by hue; the accent goes
on at most one bridge. The declared totals must conserve exactly (decimal arithmetic). Marks carry
`dd-value`, `dd-from`, `dd-to`; carries carry `dd-carry`; the lint hook re-reads them to prove the
geometry and the arithmetic still agree.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import axes, kit
from ddraw.layout.types import _xy
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "waterfall"
VALUE_H = 12
CAT_ZONE = 24  # baseline → bottom of the category labels
TOP_ROOM = 20
FIT_H = 320
MIN_H = 120
MINUS = "−"


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def _bars(spec: Spec) -> list[dict[str, Any]]:
    bars: list[dict[str, Any]] = _block(spec).get("bars", [])
    return bars


def bar_id(b: dict[str, Any], i: int) -> str:
    return str(b.get("id") or f"bar-{i + 1}")


def kind_of(b: dict[str, Any], i: int) -> str:
    """`total` (anchored on the baseline), `subtotal`, or `delta` (a signed bridge)."""
    return str(b.get("kind") or ("total" if i == 0 else "delta"))


def anchored(kind: str) -> bool:
    return kind in ("total", "subtotal")


def levels(bars: list[dict[str, Any]]) -> list[tuple[Decimal, Decimal]]:
    """(from, to) per bar in exact decimals: anchored bars run 0 → value, bridges run the
    running total → running total + value."""
    out: list[tuple[Decimal, Decimal]] = []
    run = Decimal(0)
    for i, b in enumerate(bars):
        v = Decimal(str(b["value"]))
        if anchored(kind_of(b, i)):
            out.append((Decimal(0), v))
            run = v
        else:
            out.append((run, run + v))
            run += v
    return out


def fmt_signed(v: float, unit: str, plus: bool = True) -> str:
    """`+64` / `−38` (a true minus sign); totals pass `plus=False` and print unsigned."""
    body = axes.fmt_value(abs(v), unit)
    return ("+" if v > 0 and plus else MINUS if v < 0 else "") + body


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    if BLOCK not in spec.raw:
        return
    spec.nodes = [
        Node(id=bar_id(b, i), label=b["label"], role=kind_of(b, i), focal=bool(b.get("focal")), index=i)
        for i, b in enumerate(_bars(spec))
    ]


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                "LR-Y-waterfall-000",
                'waterfalls need a "waterfall" block with bars',
                pointer="/waterfall",
                fix="see references/type-waterfall.md",
            )
        ]
    out: list[Finding] = []
    bars = _bars(spec)
    budget = registry.type_budget("waterfall", spec.detail)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-waterfall-006",
                "waterfalls are drawn from the waterfall block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="move the data into waterfall.bars and remove nodes/edges",
            )
        )
    cap = budget.get("bars", 8)
    if not 3 <= len(bars) <= cap:
        out.append(
            Finding(
                "LR-Y-waterfall-002",
                f"{len(bars)} bars; a waterfall has 3–{cap} including both totals",
                pointer="/waterfall/bars",
                fix="merge the tail into one named 'Other' bridge, or split the walk",
            )
        )
    if not bars:
        return out
    kinds = [kind_of(b, i) for i, b in enumerate(bars)]
    if kinds[0] != "total":
        out.append(
            Finding(
                "LR-Y-waterfall-003",
                "the walk starts from a total",
                pointer="/waterfall/bars/0/kind",
                fix='make the first bar "kind": "total"',
            )
        )
    if len(bars) > 1 and kinds[-1] != "total":
        out.append(
            Finding(
                "LR-Y-waterfall-003",
                "the walk ends on a total",
                pointer=f"/waterfall/bars/{len(bars) - 1}",
                fix='make the last bar "kind": "total"',
            )
        )
    middle_totals = [i for i, k in enumerate(kinds[1:-1], start=1) if k == "total"]
    for i in middle_totals:
        out.append(
            Finding(
                "LR-Y-waterfall-003",
                "a resting point inside the walk is a subtotal",
                pointer=f"/waterfall/bars/{i}/kind",
                fix='use "kind": "subtotal"',
            )
        )
    subs = [i for i, k in enumerate(kinds) if k == "subtotal"]
    if len(subs) > 1:
        out.append(
            Finding(
                "LR-Y-waterfall-003",
                f"{len(subs)} subtotals; a walk that needs several resting points is two walks",
                pointer=f"/waterfall/bars/{subs[1]}",
                fix="keep one subtotal, or split into two charts",
            )
        )
    start = Decimal(str(bars[0]["value"]))
    if kinds[0] == "total" and start <= 0:
        out.append(
            Finding(
                "LR-Y-waterfall-007",
                "the start total is zero or negative; the walk has no anchor to scale from",
                pointer="/waterfall/bars/0/value",
                fix="start from a positive total",
            )
        )
    run = Decimal(0)
    for i, (b, k) in enumerate(zip(bars, kinds, strict=True)):
        v = Decimal(str(b["value"]))
        ptr = f"/waterfall/bars/{i}"
        if k == "delta":
            if v == 0:
                out.append(
                    Finding(
                        "LR-Y-waterfall-005",
                        f"bridge {b['label']!r} is zero; zero bridges are dropped, never drawn",
                        pointer=f"{ptr}/value",
                        fix="remove it and say so in the note",
                    )
                )
            run += v
        else:
            if i and v != run:
                out.append(
                    Finding(
                        "LR-Y-waterfall-004",
                        f"{k} {b['label']!r} declares {v} but the walk reaches {run}",
                        pointer=f"{ptr}/value",
                        fix=f"set it to {run}, or correct the bridges; a waterfall must add up exactly",
                    )
                )
            if k == "total" and i and v < 0:
                out.append(
                    Finding(
                        "LR-Y-waterfall-007",
                        f"total {b['label']!r} is negative",
                        pointer=f"{ptr}/value",
                    )
                )
            run = v
    focal = [i for i, b in enumerate(bars) if b.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-waterfall-001",
                f"{len(focal)} focal bars; the accent marks at most one bridge",
                pointer=f"/waterfall/bars/{focal[1]}/focal",
            )
        )
    for i in focal:
        if kinds[i] != "delta":
            out.append(
                Finding(
                    "LR-Y-waterfall-001",
                    "the accent marks a bridge, not a total; the totals already anchor the eye",
                    pointer=f"/waterfall/bars/{i}/focal",
                    fix="move focal to the contribution the chart exists to show",
                )
            )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, 8, 8), treatment="focal" if n.focal else "mark") for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    keys, note = _keys(page)
    return Legend(keys, note)


# ---------------------------------------------------------------- styles


def treatment(kind: str, value: float, focal: bool) -> str:
    if focal:
        return "focal"
    if anchored(kind):
        return kind
    return "increase" if value > 0 else "decrease"


def mark_style(theme: Theme, treat: str) -> str:
    paint: dict[str, tuple[kit.Colour, kit.Colour]] = {
        "total": (("ink", 0.08), "ink"),
        "subtotal": (("ink", 0.04), "ink"),
        "increase": (("muted", 0.15), "muted"),
        "decrease": ("paper", "muted"),
        "focal": (("accent", 0.12), "accent"),
    }
    fill, stroke = paint[treat]
    return kit.box_style(theme, fill=fill, stroke=stroke, stroke_width=1.0, radius=0)


def _keys(page: Page) -> tuple[list[LegendEntry], str]:
    theme = kit.theme_of(page)
    block = _block(page.spec)
    bars = _bars(page.spec)
    labels: dict[str, str] = block.get("keys", {})
    used = {treatment(kind_of(b, i), float(b["value"]), bool(b.get("focal"))) for i, b in enumerate(bars)}
    names = {
        "total": "Total",
        "subtotal": "Subtotal",
        "increase": "Increase",
        "decrease": "Decrease",
        "focal": next((b["label"] for b in bars if b.get("focal")), "Focal"),
    }
    keys = [
        LegendEntry(t, labels.get(t, names[t]), [LegendSwatch(mark_style(theme, t), 20, 12)])
        for t in ("total", "subtotal", "increase", "decrease", "focal")
        if t in used
    ]
    return keys, str(block.get("note", ""))


# ---------------------------------------------------------------- layout


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    bars = _bars(spec)
    unit = str(block.get("unit", ""))
    title = str(block.get("axis", ""))
    name_px, arrow_px = int(ramp["node"]), int(ramp["arrow"])
    n = len(bars)
    lv = [(float(a), float(b)) for a, b in levels(bars)]
    ticks = axes.nice_ticks(min(min(a, b) for a, b in lv), max(max(a, b) for a, b in lv))
    # A bar that falls to the domain floor prints its value under the floor: make room for it
    # above the category names.
    falls = [min(a, z) for (a, z), b in zip(lv, bars, strict=True) if float(b["value"]) < 0]
    under = VALUE_H + 4 if falls and min(falls) - ticks.lo < ticks.step / 2 else 0
    cat_zone = CAT_ZONE + under
    content_bottom = area.bottom

    ratio, cap, natural = 0.64, 176, 128
    cat_need = max(axes.text_w(b["label"], name_px, "sans") for b in bars) + 8
    plot_x = kit.ceil4(area.x + _xy.y_gutter(ticks, unit, title, arrow_px))
    if fit:
        pitch = max(natural, -(-cat_need // 8) * 8)
        bands = axes.band_layout(plot_x, n * pitch, n, ratio=ratio, cap=pitch)
    else:
        bands = axes.band_layout(plot_x, area.right - plot_x, n, ratio=ratio, cap=cap)
        pitch = int(bands[0].pitch)
        if cat_need > pitch:
            raise kit.over_capacity(
                f"{n} bars leave {pitch}px per bar; the longest label needs {cat_need}px",
                "use doc-wide or fit, fewer bars, or shorter labels",
                pointer="/waterfall/bars",
            )
    plot_r = plot_x + n * pitch
    k_int = ticks.intervals
    if fit:
        span = axes.grid_span(FIT_H, k_int)
        baseline = area.y + TOP_ROOM + span
    else:
        baseline = int((content_bottom - cat_zone) // 4) * 4
        span = axes.grid_span(baseline - (area.y + TOP_ROOM), k_int)
        if span < MIN_H:
            raise kit.over_capacity(
                f"the plot is {span}px tall; a waterfall needs at least {MIN_H}px",
                "use a taller preset or fit, or drop the legend/subtitle",
            )
    top = baseline - span
    scale = axes.LinearScale(ticks.lo, ticks.hi, baseline, top)
    zero_y = scale(0.0)
    _xy.y_axis(
        page,
        theme,
        ticks,
        plot_x,
        plot_r,
        baseline,
        span // k_int,
        unit,
        title,
        arrow_px,
        zero_y=zero_y if ticks.lo < 0 else None,
    )

    rects: list[tuple[float, float, int, int]] = []  # (mark_x, mark_w, top, bottom) in page px
    for i, band in enumerate(bands):
        a, z = lv[i]
        rects.append((band.mark_x, band.mark_w, round(scale(max(a, z))), round(scale(min(a, z)))))

    # Carries: the running total after bar i, from its right edge to the next bar's left edge.
    for i in range(n - 1):
        level = lv[i][1]
        y = scale(level)
        mx, mw, _t, _b = rects[i]
        nx = rects[i + 1][0]
        page.extras.append(
            ExtraCell(
                f"carry-{i + 1}",
                "carry",
                Box(mx + mw, round(y - 4, 2), nx - (mx + mw), 8),
                style=kit.line_style(theme, ("ink", 0.55), 1.0),
                z="back",
                mark=True,
                user={"dd-carry": axes.data_attr(level)},
            )
        )

    for i, (b, band) in enumerate(zip(bars, bands, strict=True)):
        kind = kind_of(b, i)
        v = float(b["value"])
        focal = bool(b.get("focal"))
        treat = treatment(kind, v, focal)
        mx, mw, t, bot = rects[i]
        below = v < 0
        txt = fmt_signed(v, unit, plus=kind == "delta")
        lw = max(kit.ceil4(mw), axes.text_w(txt, arrow_px))
        ly = kit.ceil4(bot + 4) if below else int((t - 4) // 4) * 4 - VALUE_H
        cy = min(ly, int(t // 4) * 4)
        nid = bar_id(b, i)
        pn = page.nodes[nid]
        pn.box = Box(band.x, cy, band.pitch, baseline + cat_zone - cy)
        pn.style = kit.box_style(theme, fill="none", stroke="none", radius=0)
        pn.label = ""
        page.extras.append(
            ExtraCell(
                f"{nid}-bar",
                "bar",
                Box(mx - band.x, t - cy, mw, max(bot - t, 0)),
                style=mark_style(theme, treat),
                parent=nid,
                mark=True,
                user={
                    "dd-value": axes.data_attr(v),
                    "dd-kind": kind,
                    "dd-from": axes.data_attr(lv[i][0]),
                    "dd-to": axes.data_attr(lv[i][1]),
                    "dd-category": b["label"],
                },
            )
        )
        page.extras.append(
            axes.text(
                theme,
                f"{nid}-value",
                txt,
                Box(kit.round4(mx + mw / 2 - lw / 2) - band.x, ly - cy, lw, VALUE_H),
                role="value-label",
                size=arrow_px,
                color="accent" if focal else "muted",
                bold=focal,
                parent=nid,
            )
        )
        page.extras.append(
            axes.text(
                theme,
                f"{nid}-name",
                b["label"],
                Box(0, baseline + 8 + under - cy, band.pitch, 16),
                role="category-label",
                family="sans",
                size=name_px,
                color="ink",
                bold=True,
                parent=nid,
            )
        )


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    marks = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-deco") == "1"
        and c.role == "bar"
        and c.abs_box is not None
        and "dd-from" in c.attrs
    ]
    carries = [c for c in page.cells.values() if c.role == "carry" and c.abs_box is not None]
    if not marks:
        return out
    # One value scale: every bar edge and every carry sits where its level maps.
    pts: list[tuple[float, float, Any]] = []
    for c in marks:
        assert c.abs_box is not None
        a, z = _xy.num(c, "dd-from"), _xy.num(c, "dd-to")
        if a is None or z is None:
            continue
        pts += [(max(a, z), c.abs_box.y, c), (min(a, z), c.abs_box.bottom, c)]
    seen: set[str] = set()
    for c, got, want in _xy.misfits(pts):
        if c.id not in seen:
            seen.add(c.id)
            out.append(
                Finding(
                    "LR-Y-waterfall-010",
                    f"bar edge at y={got:.1f}; its running total maps to y={want:.1f}",
                    cell=c.id,
                    fix="rebuild from the spec; a bridge spans exactly its two running totals",
                )
            )
    bar_pts = [p for p in pts if p[2].id not in seen]
    for c in carries:
        assert c.abs_box is not None
        lvl = _xy.num(c, "dd-carry")
        if lvl is None:
            continue
        for cc, got, want in _xy.misfits([*bar_pts, (lvl, c.abs_box.cy, c)]):
            if cc is c:
                out.append(
                    Finding(
                        "LR-Y-waterfall-011",
                        f"carry at y={got:.1f}; the running total {c.attrs['dd-carry']} sits at y={want:.1f}",
                        cell=c.id,
                        fix="rebuild from the spec; a carry transports the total at its own level",
                    )
                )
    # Conservation, re-read from the file.
    ordered = sorted(marks, key=lambda c: c.abs_box.x if c.abs_box else 0.0)
    run: Decimal | None = None
    for c in ordered:
        v = Decimal(c.attrs.get("dd-value", "0"))
        if c.attrs.get("dd-kind") == "delta":
            run = (run or Decimal(0)) + v
        else:
            if run is not None and v != run:
                out.append(
                    Finding(
                        "LR-Y-waterfall-012",
                        f"total {c.attrs.get('dd-category', c.id)!r} says {v}; the walk reaches {run}",
                        cell=c.id,
                        fix="a waterfall must add up exactly",
                    )
                )
            run = v
    return out
