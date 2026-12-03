"""Pyramid / funnel: a ranked hierarchy or a conversion funnel (PRD §12.4 #19, type-pyramid.md).

Spec block `pyramid.levels[]` (listed top to bottom as drawn) → one node per level, drawn as a
draw.io `trapezoid` whose `size` makes the silhouette taper linearly. A pyramid points up (the
apex is a triangle); a funnel is the same shape flipped (`flipV`), with honest widths when the
levels carry `value`. Notes, the axis and the caption are decoration cells.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "pyramid"
H_MAX, H_MIN = 72, 56  # level height range
W_MAX = 640  # silhouette width at the widest level
LABEL_PAD = 20  # clear space between the label and the slanted edge, each side
NAME_H, SUB_H = 18, 14
NOTE_GAP = 24  # slanted edge → note
NOTE_H = 16
AXIS_COL = 56  # room left of the silhouette for the axis arrow and its label
FUNNEL_TIP = 0.3  # a funnel without values narrows to 30% of its top width


def _levels(spec: Spec) -> list[dict[str, Any]]:
    levels: list[dict[str, Any]] = spec.raw[BLOCK]["levels"]
    return levels


def _funnel(spec: Spec) -> bool:
    return bool(spec.raw[BLOCK].get("orientation", "pyramid") == "funnel")


def prepare(spec: Spec) -> None:
    levels = _levels(spec)
    n = len(levels)
    # The focal level paints last so its accent outline is not covered by a neighbour's hairline.
    spec.nodes = [
        Node(
            id=lv["id"],
            label=lv["label"],
            sublabel=lv.get("sublabel", ""),
            role="level",
            focal=bool(lv.get("focal", False)),
            index=i + (n if lv.get("focal") else 0),
        )
        for i, lv in enumerate(levels)
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    levels = _levels(spec)
    funnel = _funnel(spec)
    ptr = f"/{BLOCK}/levels"
    focal = [i for i, lv in enumerate(levels) if lv.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-pyramid-001",
                f"{len(focal)} focal levels; a {'funnel' if funnel else 'pyramid'} has exactly one",
                pointer=ptr,
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the apex, the conversion stage or the bottleneck with focal: true",
            )
        )
    base = 0 if funnel else len(levels) - 1
    if base in focal:
        out.append(
            Finding(
                "LR-Y-pyramid-002",
                "the accent is on the widest level; it dilutes the 'narrow = rare' signal",
                pointer=f"{ptr}/{base}/focal",
                fix="put the accent on the apex, the conversion stage or the bottleneck",
            )
        )
    valued = [i for i, lv in enumerate(levels) if "value" in lv]
    if valued:
        if not funnel:
            out.append(
                Finding(
                    "LR-Y-pyramid-003",
                    "values set widths only in a funnel; a pyramid tapers linearly",
                    pointer=f"{ptr}/{valued[0]}/value",
                    fix='set "orientation": "funnel" or remove the values (use note for the figures)',
                )
            )
        elif len(valued) != len(levels):
            missing = next(i for i in range(len(levels)) if i not in valued)
            out.append(
                Finding(
                    "LR-Y-pyramid-003",
                    "some levels have a value and some do not; widths would be dishonest",
                    pointer=f"{ptr}/{missing}",
                    fix="give every level a value, or none",
                )
            )
        else:
            for i, lv in enumerate(levels):
                if lv["value"] <= 0:
                    out.append(
                        Finding(
                            "LR-Y-pyramid-003",
                            "a funnel value must be greater than zero",
                            pointer=f"{ptr}/{i}/value",
                        )
                    )
                elif i and lv["value"] > levels[i - 1]["value"]:
                    out.append(
                        Finding(
                            "LR-Y-pyramid-004",
                            f"level {lv['id']!r} is larger than the level above it; a funnel only narrows",
                            pointer=f"{ptr}/{i}/value",
                            fix="order the levels from the largest to the smallest, or use a bar chart",
                        )
                    )
    if len(levels) < 4:
        out.append(
            Finding(
                "LR-Y-pyramid-005",
                f"{len(levels)} levels; a pyramid reads best with 4–6",
                pointer=ptr,
                severity="warn",
                fix="split a level, or use steps or a simple list",
            )
        )
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-pyramid-006",
                    f"pyramid draws its levels from pyramid.levels; {key} is not used",
                    pointer=f"/{key}",
                    fix=f"remove {key}",
                )
            )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, W_MAX, H_MAX), treatment="focal" if n.focal else "store")
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    if not any(n.focal for n in page.spec.nodes):
        return [], []
    funnel = _funnel(page.spec)
    return [
        ("focal", "FOCAL STAGE" if funnel else "APEX / FOCAL"),
        ("store", "STAGE" if funnel else "LEVEL"),
    ], []


@dataclass
class _Band:
    y: float  # top, relative to the silhouette top
    h: float
    top: float  # width of the top edge
    bottom: float  # width of the bottom edge
    label_y: float  # top of the label block, relative to the band top
    label_h: float

    def width_at(self, dy: float) -> float:
        """Silhouette width dy below the band top."""
        return self.top + (self.bottom - self.top) * dy / self.h


def _label_h(lv: dict[str, Any]) -> float:
    return NAME_H + (SUB_H if lv.get("sublabel") else 0)


def _snap8(v: float) -> float:
    return float(max(8, round(v / 8) * 8))


def _bands(levels: list[dict[str, Any]], funnel: bool, w: float, h: float, apex_h: float) -> list[_Band]:
    n = len(levels)
    out: list[_Band] = []
    if funnel:
        if "value" in levels[0]:
            top_v = max(float(lv["value"]) for lv in levels)
            tops = [_snap8(w * float(lv["value"]) / top_v) for lv in levels]
            tops.append(_snap8(tops[-1] * 0.8))
        else:
            tops = [_snap8(w * (1 - (1 - FUNNEL_TIP) * i / n)) for i in range(n + 1)]
        for i, lv in enumerate(levels):
            lh = _label_h(lv)
            out.append(_Band(i * h, h, tops[i], tops[i + 1], kit.round4((h - lh) / 2), lh))
        return out
    total = apex_h + (n - 1) * h
    y = 0.0
    prev = 0.0
    for i, lv in enumerate(levels):
        bh = apex_h if i == 0 else h
        bottom = w if i == n - 1 else _snap8(w * (y + bh) / total)
        lh = _label_h(lv)
        # The apex label sits in the lower, wider part of the triangle.
        ly = bh - h + (h - lh) / 2 if i == 0 else (h - lh) / 2
        out.append(_Band(y, bh, prev, bottom, kit.round4(ly), lh))
        prev = bottom
        y += bh
    return out


def _misfit(levels: list[dict[str, Any]], bands: list[_Band], need: list[float]) -> int:
    """Index of the first level whose label does not clear the slanted edges, or -1."""
    for i, b in enumerate(bands):
        room = min(b.width_at(b.label_y), b.width_at(b.label_y + b.label_h))
        if room < need[i] + 2 * LABEL_PAD:
            return i
    return -1


def _label_html(theme: Theme, lv: dict[str, Any], ramp: dict[str, Any], focal: bool) -> str:
    name = (
        f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{ramp["node"]}px;'
        f'line-height:{NAME_H}px;color:{theme.c("accent" if focal else "ink")}">{kit.esc(lv["label"])}</div>'
    )
    if not lv.get("sublabel"):
        return name
    sub = (
        f'<div style="font-family:{theme.font("mono")};font-size:{ramp["sublabel"]}px;'
        f'line-height:{SUB_H}px;color:{theme.c("muted")}">{kit.esc(lv["sublabel"])}</div>'
    )
    return name + sub


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    levels = _levels(spec)
    funnel = _funnel(spec)
    n = len(levels)
    block = spec.raw[BLOCK]
    name_px, sub_px = int(ramp["node"]), int(ramp["sublabel"])
    need = [
        max(kit.width(lv["label"], name_px, "sans") * 1.06, kit.width(lv.get("sublabel", ""), sub_px, "mono"))
        for lv in levels
    ]
    note_w = max((kit.width(lv.get("note", ""), sub_px, "mono") for lv in levels), default=0.0)
    side = max(NOTE_GAP + kit.ceil4(note_w) + 8 if note_w else 16, AXIS_COL if block.get("axis") else 16)
    w = float(W_MAX) if fit else float(min(W_MAX, int((area.w - 2 * side) // 16) * 16))
    caption = 44 if block.get("note") else 0
    avail = float("inf") if fit else area.h - caption

    chosen: tuple[float, float, list[_Band]] | None = None
    worst = -1
    for hi in range(H_MAX, H_MIN - 1, -4):
        apexes = [float(hi)] if funnel else [float(a) for a in range(hi, 2 * hi + 1, 4)]
        for apex_h in apexes:
            if apex_h + (n - 1) * hi > avail:
                break
            bands = _bands(levels, funnel, w, hi, apex_h)
            bad = _misfit(levels, bands, need)
            if bad < 0:
                chosen = (float(hi), apex_h, bands)
                break
            worst = bad
        if chosen:
            break
    if chosen is None:
        if worst >= 0:
            raise kit.over_capacity(
                f"the label of level {levels[worst]['id']!r} does not fit inside its "
                f"{'stage' if funnel else 'level'} at {w:.0f}px wide",
                "use doc-wide or fit, shorten the label, or (funnel) use a bar chart for steep drops",
                pointer=f"/{BLOCK}/levels/{worst}/label",
            )
        raise kit.over_capacity(
            f"{n} levels need {(n + 1) * H_MIN + caption}px; the content area is {area.h:.0f}px tall",
            "use a taller preset or fewer levels",
        )
    _h, _apex_h, bands = chosen
    total = bands[-1].y + bands[-1].h
    cx = kit.round4(area.x + side + w / 2) if fit else kit.round4(area.x + area.w / 2)
    top = kit.round4(area.y + (0 if fit else (avail - total) / 2))

    for i, (lv, b) in enumerate(zip(levels, bands, strict=True)):
        focal = bool(lv.get("focal"))
        wide = max(b.top, b.bottom)
        narrow = min(b.top, b.bottom)
        pn = page.nodes[lv["id"]]
        pn.box = Box(cx - wide / 2, top + b.y, wide, b.h)
        extra: list[tuple[str, str]] = [("size", styles.fmt((wide - narrow) / 2 / wide))]
        if funnel:
            extra.append(("flipV", "1"))
        extra += [
            ("align", "center"),
            ("verticalAlign", "top"),
            ("spacing", "0"),
            ("spacingTop", str(int(b.label_y))),
            ("fontColor", theme.c("ink")),
        ]
        pn.style = kit.box_style(
            theme,
            fill=("accent", 0.08) if focal else ("ink", 0.05),
            stroke="accent" if focal else ("ink", 0.20),
            stroke_width=1.2 if focal else 1.0,
            radius=0,
            shape="trapezoid",
            extra=extra,
        )
        pn.label = _label_html(theme, lv, ramp, focal)
        note = lv.get("note", "")
        if note:
            mid = b.label_y + b.label_h / 2
            nx = kit.ceil4(cx + b.width_at(mid) / 2 + NOTE_GAP)
            page.extras.append(
                ExtraCell(
                    f"note-{i + 1}",
                    "level-note",
                    Box(
                        nx,
                        kit.round4(top + b.y + mid - NOTE_H / 2),
                        kit.ceil4(kit.width(note, sub_px, "mono") + 8),
                        NOTE_H,
                    ),
                    label=note,
                    style=kit.text_style(
                        theme, family="mono", size=sub_px, color="accent" if focal else "muted", align="left"
                    ),
                )
            )

    axis = block.get("axis", "")
    if axis:
        ax = cx - w / 2 - 40
        page.extras.append(
            ExtraCell(
                "axis",
                "axis",
                Box(ax - 4, top + (0 if funnel else 8), 8, total - 8),
                style=styles.render(
                    "line",
                    [
                        ("html", "1"),
                        ("strokeColor", theme.c("ink", 0.30)),
                        ("strokeWidth", "1"),
                        ("direction", "south"),
                    ],
                ),
            )
        )
        head = Box(ax - 4, top if not funnel else top + total - 8, 8, 8)
        page.extras.append(
            ExtraCell(
                "axis-head",
                "axis",
                head,
                style=kit.box_style(
                    theme,
                    fill=("ink", 0.30),
                    stroke="none",
                    radius=0,
                    shape="triangle",
                    extra=[("direction", "south" if funnel else "north")],
                ),
            )
        )
        tw = kit.ceil4(kit.width(axis.upper(), 8, "mono", 0.18) + 8)
        page.extras.append(
            ExtraCell(
                "axis-label",
                "axis-label",
                Box(ax - 24, kit.round4(top + (total - tw) / 2), 12, tw),
                label=kit.tracked(axis.upper(), 0.18),
                html=True,
                style=kit.text_style(theme, family="mono", size=8, color="soft", extra=[("horizontal", "0")]),
            )
        )

    caption_text = block.get("note", "")
    if caption_text:
        cw = kit.ceil4(kit.width(caption_text, 13, "serif") + 16)
        page.extras.append(
            ExtraCell(
                "caption",
                "note",
                Box(kit.round4(cx - cw / 2), top + total + 24, cw, 20),
                label=caption_text,
                style=kit.text_style(theme, family="callout", size=13, color="muted", italic=True),
            )
        )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    levels = [
        c for c in page.cells.values() if c.attrs.get("dd-role") == "level" and c.attrs.get("dd-deco") != "1"
    ]
    out: list[Finding] = []
    focal = [c for c in levels if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(Finding("LR-Y-pyramid-001", f"{len(focal)} focal levels; exactly one", cell=focal[1].id))
    if focal and levels:
        widest = max(levels, key=lambda c: c.abs_box.w if c.abs_box else 0.0)
        if widest.attrs.get("dd-focal") == "1" and len(levels) > 1:
            out.append(Finding("LR-Y-pyramid-002", "the accent is on the widest level", cell=widest.id))
    return out
