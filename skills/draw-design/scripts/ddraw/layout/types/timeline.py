"""Timeline: events positioned in time on one hairline axis (PRD §12.4 #15, reference type-timeline.md).

Spec block `timeline.events[]` → one node per event (a 16px hit box holding the visible dot, so
callouts and the accent budget work). The axis, ticks, break marks, stems and labels are decoration.
Spacing is honest (`layout.timescale`): one px-per-day everywhere, with a visible axis break when a
long empty gap would otherwise crowd the events.
"""

from __future__ import annotations

import itertools
from datetime import date
from typing import Any

from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode
from ddraw.layout import kit
from ddraw.layout import timescale as ts
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "timeline"
HIT = 16  # node box: the dot's hit area
R_EVENT, R_FOCAL = 4, 6
DATE_H, TITLE_H, SUB_H = 12, 20, 16
STEM0 = 40  # tier-0 stem length (axis → label block)
TIER_GAP = 12
LABEL_GAP = 12  # min horizontal gap between labels on one tier
MIN_GAP = 48  # PRD §11.2: break the axis when events sit closer than one label per 48px
INSET = 24  # axis end caps sit this far inside the content area
PAD = 40  # honest axis before the first and after the last event (no explicit start / end)
TICK_LABEL_Y = 12  # below the axis


def _events(spec: Spec) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = spec.raw[BLOCK]["events"]
    return events


def prepare(spec: Spec) -> None:
    spec.nodes = [
        Node(
            id=e["id"],
            label=e["title"],
            sublabel=e.get("sublabel", ""),
            role="event",
            focal=bool(e.get("focal", False)),
            meta={"date": e["date"]},
            index=i,
        )
        for i, e in enumerate(_events(spec))
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    block = spec.raw[BLOCK]
    events = _events(spec)
    focal = [e for e in events if e.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-timeline-001",
                f"{len(focal)} focal events; a timeline has exactly one milestone in accent",
                pointer=f"/{BLOCK}/events",
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the one milestone the reader must see first with focal: true",
            )
        )
    days: list[date | None] = []
    for i, e in enumerate(events):
        try:
            days.append(ts.parse_date(e["date"]))
        except ValueError:
            days.append(None)
            out.append(
                Finding(
                    "LR-Y-timeline-003",
                    f"{e['date']!r} is not a calendar date",
                    pointer=f"/{BLOCK}/events/{i}/date",
                    fix="use YYYY-MM-DD or YYYY-MM",
                )
            )
    bounds: dict[str, date] = {}
    for key in ("start", "end"):
        if key in block:
            try:
                bounds[key] = ts.parse_date(block[key])
            except ValueError:
                out.append(
                    Finding(
                        "LR-Y-timeline-003",
                        f"{block[key]!r} is not a calendar date",
                        pointer=f"/{BLOCK}/{key}",
                        fix="use YYYY-MM-DD or YYYY-MM",
                    )
                )
    known = [(i, d) for i, d in enumerate(days) if d is not None]
    for (_, a), (j, b) in itertools.pairwise(known):
        if b < a:
            out.append(
                Finding(
                    "LR-Y-timeline-002",
                    f"event {events[j]['id']!r} ({events[j]['date']}) is listed after a later event",
                    pointer=f"/{BLOCK}/events/{j}/date",
                    fix="list events oldest first; the axis reads left to right",
                )
            )
        elif b == a:
            out.append(
                Finding(
                    "LR-Y-timeline-004",
                    f"event {events[j]['id']!r} shares its date with the previous event",
                    pointer=f"/{BLOCK}/events/{j}",
                    fix="merge same-day events into one, with the detail in its sublabel",
                )
            )
    if known:
        first, last = min(d for _, d in known), max(d for _, d in known)
        if "start" in bounds and bounds["start"] > first:
            out.append(
                Finding(
                    "LR-Y-timeline-005",
                    f"start {block['start']} is after the first event",
                    pointer=f"/{BLOCK}/start",
                    fix="move start before the first event or drop it",
                )
            )
        if "end" in bounds and bounds["end"] < last:
            out.append(
                Finding(
                    "LR-Y-timeline-005",
                    f"end {block['end']} is before the last event",
                    pointer=f"/{BLOCK}/end",
                    fix="move end after the last event or drop it",
                )
            )
    if spec.edges or spec.raw.get("nodes"):
        out.append(
            Finding(
                "LR-Y-timeline-006",
                "a timeline has no arrows or free nodes; position is the claim",
                pointer="/edges" if spec.edges else "/nodes",
                fix="put every event in timeline.events and remove nodes / edges",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(
            node=n, box=Box(0, 0, HIT, HIT), shape="ellipse", treatment="focal" if n.focal else "backend"
        )
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    keys = {pn.treatment for pn in page.nodes.values()}
    if len(keys) < 2:
        return [], []
    return [("backend", "EVENT"), ("focal", "MILESTONE")], []


def _vline(theme: Theme, stroke: kit.Colour, width: float = 1.0, dashed: str = "") -> str:
    pairs: styles.Style = [
        ("html", "1"),
        ("strokeColor", kit.colour(theme, stroke)),
        ("strokeWidth", styles.fmt(float(width))),
        ("direction", "south"),
    ]
    if dashed:
        pairs += [("dashed", "1"), ("dashPattern", dashed)]
    return styles.render("line", pairs)


def _slash(theme: Theme) -> str:
    pairs: styles.Style = [
        ("html", "1"),
        ("strokeColor", theme.c("muted")),
        ("strokeWidth", "1"),
        ("direction", "south"),
        ("rotation", "25"),
    ]
    return styles.render("line", pairs)


class _Label:
    def __init__(self, ev: dict[str, Any], day: date, ramp: dict[str, Any]) -> None:
        self.ev = ev
        self.day = day
        self.date_text = ev.get("dateLabel") or ts.fmt_date(day, ts.precision(ev["date"]))
        self.title = ev["title"]
        self.sub = ev.get("sublabel", "")
        name_px, sub_px = int(ramp["node"]), int(ramp["sublabel"])
        need = max(
            kit.width(self.date_text.upper(), 8, "mono", 0.14),
            kit.width(self.title, name_px, "sans"),
            kit.width(self.sub, sub_px, "mono"),
        )
        self.w = kit.ceil4(need + 12)
        self.h = DATE_H + TITLE_H + (SUB_H if self.sub else 0)


def _scale(days: list[date], block: dict[str, Any], ax0: float, axis_w: float, breaks: int) -> ts.Scale:
    """Domain = start..end when given, else first..last event with PAD px of honest axis each side."""
    explicit = "start" in block or "end" in block
    start = ts.parse_date(block["start"]) if "start" in block else days[0]
    end = ts.parse_date(block["end"]) if "end" in block else days[-1]
    pad = 0 if explicit else PAD
    scale = ts.build_scale(
        start,
        end,
        ax0 + pad,
        axis_w - 2 * pad,
        marks=days if breaks else None,
        min_gap=1e9 if breaks else 0.0,
        max_breaks=breaks,
    )
    return scale.extended(pad) if pad else scale


def _place(
    labels: list[_Label], scale: ts.Scale, lo: float, hi: float
) -> tuple[list[int], list[tuple[int, int]] | None]:
    xs = [kit.round4(scale.x(lb.day) + scale.k / 2) for lb in labels]
    spans = [(ts.clamp_span(x, lb.w, lo, hi), float(lb.w)) for x, lb in zip(xs, labels, strict=True)]
    return xs, ts.assign_tiers(spans, gap=LABEL_GAP)


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = spec.raw[BLOCK]
    events = _events(spec)
    days = [ts.parse_date(e["date"]) for e in events]
    labels = [_Label(e, d, ramp) for e, d in zip(events, days, strict=True)]
    if fit:
        widest = max(lb.w for lb in labels)
        axis_w = float(max(640, kit.ceil4(len(labels) * (widest + LABEL_GAP) / 2)))
    else:
        axis_w = float(kit.round4(area.w - 2 * INSET))
    ax0 = float(kit.round4(area.x + INSET))
    lo, hi = area.x, area.x + axis_w + 2 * INSET

    # Honest scale first; a visible break only when events crowd and a long gap wastes the width.
    scale = _scale(days, block, ax0, axis_w, 0)
    xs, tiers = _place(labels, scale, lo, hi)
    crowded = min((b - a for a, b in itertools.pairwise(xs)), default=MIN_GAP) < MIN_GAP
    if tiers is None or crowded:
        for n_breaks in (1, 2):
            trial = _scale(days, block, ax0, axis_w, n_breaks)
            if not trial.breaks:
                break
            t_xs, t_tiers = _place(labels, trial, lo, hi)
            if t_tiers is not None:
                scale, xs, tiers = trial, t_xs, t_tiers
                break
    if tiers is None:
        raise kit.over_capacity(
            f"{len(labels)} event labels do not fit on {axis_w:.0f}px of axis without overlapping",
            "use doc-wide or fit, fewer events, or shorter titles and sublabels",
            pointer=f"/{BLOCK}/events",
        )
    if min((b - a for a, b in itertools.pairwise(xs)), default=HIT) < HIT:
        raise kit.over_capacity(
            f"two events sit closer than {HIT}px at this scale",
            "use a wider size or merge events that are this close in time",
            pointer=f"/{BLOCK}/events",
        )

    tallest = max(lb.h for lb in labels)
    stems = [STEM0, STEM0 + tallest + TIER_GAP + 4]
    above = [stems[t] + 4 + lb.h for lb, (s, t) in zip(labels, tiers, strict=True) if s == 0]
    below = [stems[t] + 4 + lb.h for lb, (s, t) in zip(labels, tiers, strict=True) if s == 1]
    need_up = kit.ceil4(max(above, default=24))
    need_down = kit.ceil4(max(max(below, default=0), TICK_LABEL_Y + 16))
    total = need_up + need_down
    if not fit and total > area.h:
        raise kit.over_capacity(
            f"the timeline needs {total}px; the content area is {area.h:.0f}px tall",
            "use a taller preset or fewer events",
        )
    y_axis = kit.round4(area.y + need_up + (0 if fit else (area.h - total) / 2))

    # Axis: one hairline per segment, end caps, break marks.
    ink_rule = ("ink", 0.30)
    for i, seg in enumerate(scale.segments):
        sx0 = kit.round4(seg.x0)
        sx1 = kit.round4(seg.x1(scale.k))
        page.extras.append(
            ExtraCell(
                f"axis-{i + 1}",
                "axis",
                Box(sx0, y_axis - 4, sx1 - sx0, 8),
                style=kit.line_style(theme, ink_rule, 1.0),
                z="back",
            )
        )
    for name, x in (("start", kit.round4(scale.x0)), ("end", kit.round4(scale.x1))):
        page.extras.append(
            ExtraCell(
                f"axis-cap-{name}",
                "axis-cap",
                Box(x - 4, y_axis - 8, 8, 16),
                style=_vline(theme, ink_rule),
                z="back",
            )
        )
    for i, (bl, br) in enumerate(scale.breaks):
        mid = (bl + br) / 2
        for j, dx in enumerate((-3, 3)):
            page.extras.append(
                ExtraCell(
                    f"axis-break-{i + 1}-{j + 1}",
                    "axis-break",
                    Box(mid + dx - 4, y_axis - 8, 8, 16),
                    style=_slash(theme),
                    z="back",
                    mark=True,
                )
            )

    # Ticks: unit boundaries; labels thinned so they never touch each other or a stem below.
    span = (scale.end - scale.start).days + 1 - sum(br - bl for bl, br in scale.breaks) / scale.k
    unit = ts.pick_unit(span, scale.k, 64)
    ticks = [t for t in scale.ticks(unit, edge_clear=8) if scale.x0 + 8 < t.x < scale.x1 - 8]
    below_x = [x for x, (s, _) in zip(xs, tiers, strict=True) if s == 1]
    spans = [(float(kit.round4(t.x)), kit.width(t.label + " '00", 8, "mono", 0.14) + 8) for t in ticks]
    keep = ts.thin_labels(spans, gap=8)
    shown = [
        t
        for t, (tx, tw), k in zip(ticks, spans, keep, strict=True)
        if k and not any(abs(bx - tx) < tw / 2 + 4 for bx in below_x)
    ]
    labels_by_day = {t.day: t.label for t in ts.relabel(shown, unit)}
    for i, t in enumerate(ticks):
        tx_i = kit.round4(t.x)
        page.extras.append(
            ExtraCell(
                f"tick-{i + 1}",
                "tick",
                Box(tx_i - 4, y_axis - 4, 8, 8),
                style=_vline(theme, ink_rule),
                z="back",
            )
        )
        if t.day not in labels_by_day:
            continue
        text = labels_by_day[t.day]
        lw = kit.ceil4(kit.width(text, 8, "mono", 0.14) + 8)
        page.extras.append(
            ExtraCell(
                f"tick-label-{i + 1}",
                "tick-label",
                Box(tx_i - lw // 8 * 4, y_axis + TICK_LABEL_Y, lw, 12),
                label=kit.tracked(text, 0.14),
                html=True,
                style=kit.text_style(theme, family="mono", size=8, color="muted"),
            )
        )

    # Events: node (hit box) + dot, stem and the label block.
    name_px, sub_px = int(ramp["node"]), int(ramp["sublabel"])
    for lb, x, (side, tier) in zip(labels, xs, tiers, strict=True):
        ev = lb.ev
        focal = bool(ev.get("focal"))
        pn = page.nodes[ev["id"]]
        pn.box = Box(x - HIT // 2, y_axis - HIT // 2, HIT, HIT)
        pn.label = ""
        pn.style = kit.ellipse_style(theme, fill="none", stroke="none")
        r = R_FOCAL if focal else R_EVENT
        off = HIT // 2 - r
        page.extras.append(
            ExtraCell(
                f"{ev['id']}-dot",
                "event-dot",
                Box(off, off, 2 * r, 2 * r),
                parent=ev["id"],
                style=kit.ellipse_style(
                    theme,
                    fill="accent" if focal else "ink",
                    stroke="accent" if focal else "ink",
                    extra=[("movable", "0"), ("resizable", "0")],
                ),
                mark=off % 4 != 0,
            )
        )
        stem = stems[tier]
        stem_y = y_axis - stem if side == 0 else y_axis
        page.extras.append(
            ExtraCell(
                f"{ev['id']}-stem",
                "stem",
                Box(x - 4, stem_y, 8, stem),
                style=_vline(theme, "accent" if focal else ("ink", 0.30)),
                z="back",
            )
        )
        bx = min(max(kit.round4(ts.clamp_span(x, lb.w, lo, hi)), kit.ceil4(lo)), int(hi - lb.w) // 4 * 4)
        top = y_axis - stem - 4 - lb.h if side == 0 else y_axis + stem + 4
        page.extras.append(
            ExtraCell(
                f"{ev['id']}-date",
                "event-date",
                Box(bx, top, lb.w, DATE_H),
                label=kit.tracked(lb.date_text.upper(), 0.14),
                html=True,
                style=kit.text_style(theme, family="mono", size=8, color="accent" if focal else "muted"),
            )
        )
        page.extras.append(
            ExtraCell(
                f"{ev['id']}-title",
                "event-title",
                Box(bx, top + DATE_H, lb.w, TITLE_H),
                label=lb.title,
                style=kit.text_style(theme, family="sans", size=name_px, color="ink", bold=True),
            )
        )
        if lb.sub:
            page.extras.append(
                ExtraCell(
                    f"{ev['id']}-sub",
                    "event-sublabel",
                    Box(bx, top + DATE_H + TITLE_H, lb.w, SUB_H),
                    label=lb.sub,
                    style=kit.text_style(theme, family="mono", size=sub_px, color="muted"),
                )
            )

    note = block.get("note", "")
    if note:
        nw = kit.ceil4(kit.width(note, 13, "serif") + 16)
        page.extras.append(
            ExtraCell(
                "note",
                "note",
                Box(kit.round4(scale.x0), y_axis + need_down + 12, nw, 20),
                label=note,
                style=kit.text_style(
                    theme, family="callout", size=13, color="muted", italic=True, align="left"
                ),
            )
        )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    events = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-role") == "event" and c.attrs.get("dd-deco") != "1" and c.abs_box is not None
    ]
    focal = [c for c in events if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-timeline-001",
                f"{len(focal)} focal events; a timeline has exactly one",
                cell=focal[1].id,
            )
        )
    dated = []
    for c in events:
        try:
            dated.append((ts.parse_date(c.attrs.get("dd-meta-date", "")), c))
        except ValueError:
            continue
    dated.sort(key=lambda t: t[0])
    for (_, a), (_, b) in itertools.pairwise(dated):
        assert a.abs_box is not None and b.abs_box is not None
        if b.abs_box.cx < a.abs_box.cx:
            out.append(
                Finding(
                    "LR-Y-timeline-002",
                    f"event is left of an earlier event {a.id}; spacing must follow time",
                    cell=b.id,
                    fix="rebuild from the spec instead of moving event dots by hand",
                )
            )
    return out
