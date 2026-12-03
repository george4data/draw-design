"""Gantt: tasks and phases on a date scale (PRD §12.4 #16, reference type-gantt.md).

Spec block `gantt.tasks[]` → one node per task (the bar, so callouts and the accent budget work);
`gantt.phases[]` → zones drawn behind their rows. The task-name column, axis labels, gridlines and
the optional "today" line are decoration. Dates map to x through `layout.timescale` (one
px-per-day, no breaks: a bar must never cross hidden time).
"""

from __future__ import annotations

import itertools
import re
from datetime import date, timedelta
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

BLOCK = "gantt"
ROW = 40
BAR = 24
HEADER = 32  # axis label band above the rows
PHASE_HEAD = 24  # phase eyebrow band at the top of each phase zone
PHASE_PAD = 4  # below the last row of a phase
PHASE_GAP = 12
COL_MIN, COL_MAX = 120, 240
PAD_X = 16  # zone inner padding left / right
MAX_PARALLEL = 5
MONTH_WORDS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
DATE_LIKE = re.compile(rf"\d{{1,4}}[-/.]\d{{1,2}}|\b({MONTH_WORDS})\b|\bQ[1-4]\b", re.I)


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _tasks(spec: Spec) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = _block(spec)["tasks"]
    return tasks


def _phases(spec: Spec) -> list[dict[str, Any]]:
    phases: list[dict[str, Any]] = _block(spec).get("phases", [])
    return phases


def prepare(spec: Spec) -> None:
    spec.nodes = [
        Node(
            id=t["id"],
            label=t["label"],
            role="task",
            focal=bool(t.get("focal", False)),
            meta={"start": t["start"], "end": t["end"], **({"phase": t["phase"]} if "phase" in t else {})},
            index=i,
        )
        for i, t in enumerate(_tasks(spec))
    ]


def _date(out: list[Finding], text: str, pointer: str) -> date | None:
    try:
        return ts.parse_date(text)
    except ValueError:
        out.append(
            Finding(
                "LR-Y-gantt-003",
                f"{text!r} is not a calendar date",
                pointer=pointer,
                fix="use YYYY-MM-DD (or YYYY-MM for the first of the month)",
            )
        )
        return None


def _range(task: dict[str, Any]) -> tuple[date, date]:
    """Inclusive first and last day of a task (a `YYYY-MM` end means the end of that month)."""
    start = ts.parse_date(task["start"])
    end = ts.parse_date(task["end"])
    if ts.precision(task["end"]) == "month":
        end = ts.month_end(end)
    return start, end


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    block, tasks, phases = _block(spec), _tasks(spec), _phases(spec)
    focal = [t for t in tasks if t.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-gantt-001",
                f"{len(focal)} focal tasks; a gantt has exactly one accent bar",
                pointer=f"/{BLOCK}/tasks",
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the key deliverable or critical-path task with focal: true",
            )
        )
    ranges: list[tuple[int, date, date]] = []
    for i, t in enumerate(tasks):
        a = _date(out, t["start"], f"/{BLOCK}/tasks/{i}/start")
        b = _date(out, t["end"], f"/{BLOCK}/tasks/{i}/end")
        if a is None or b is None:
            continue
        a, b = _range(t)
        if b < a:
            out.append(
                Finding(
                    "LR-Y-gantt-002",
                    f"task {t['id']!r} ends ({t['end']}) before it starts ({t['start']})",
                    pointer=f"/{BLOCK}/tasks/{i}/end",
                    fix="swap or correct the dates",
                )
            )
            continue
        ranges.append((i, a, b))
    bounds = {k: _date(out, block[k], f"/{BLOCK}/{k}") for k in ("start", "end", "today") if k in block}
    if ranges:
        first = min(a for _, a, _ in ranges)
        last = max(b for _, _, b in ranges)
        lo = bounds.get("start") or first
        hi = bounds.get("end") or last
        if bounds.get("start") and lo > first:
            out.append(
                Finding(
                    "LR-Y-gantt-007",
                    f"start {block['start']} is after the first task starts",
                    pointer=f"/{BLOCK}/start",
                    fix="move start earlier or drop it",
                )
            )
        if bounds.get("end") and hi < last:
            out.append(
                Finding(
                    "LR-Y-gantt-007",
                    f"end {block['end']} is before the last task ends",
                    pointer=f"/{BLOCK}/end",
                    fix="move end later or drop it",
                )
            )
        today = bounds.get("today")
        if today is not None and not (min(lo, first) <= today <= max(hi, last)):
            out.append(
                Finding(
                    "LR-Y-gantt-007",
                    f"today {block['today']} is outside the plotted dates",
                    pointer=f"/{BLOCK}/today",
                    fix="drop today or widen start / end",
                )
            )
    # Phases: known, every task in one when phases are used, each phase's rows contiguous.
    pids = [p["id"] for p in phases]
    seen: list[str] = []
    for i, t in enumerate(tasks):
        ph = t.get("phase", "")
        if phases and not ph:
            out.append(
                Finding(
                    "LR-Y-gantt-004",
                    f"task {t['id']!r} has no phase; with phases, every task belongs to one",
                    pointer=f"/{BLOCK}/tasks/{i}",
                    fix="add phase, or drop phases altogether",
                )
            )
            continue
        if ph and ph not in pids:
            out.append(
                Finding(
                    "LR-Y-gantt-004",
                    f"phase {ph!r} is not in gantt.phases",
                    pointer=f"/{BLOCK}/tasks/{i}/phase",
                    fix=f"use one of: {', '.join(pids) or '(define phases first)'}",
                )
            )
            continue
        if ph and seen and seen[-1] != ph and ph in seen:
            out.append(
                Finding(
                    "LR-Y-gantt-004",
                    f"task {t['id']!r} returns to phase {ph!r} after another phase",
                    pointer=f"/{BLOCK}/tasks/{i}/phase",
                    fix="list each phase's tasks together, in phase order",
                )
            )
        if ph and (not seen or seen[-1] != ph):
            seen.append(ph)
    for i, p in enumerate(phases):
        if not any(t.get("phase") == p["id"] for t in tasks):
            out.append(
                Finding(
                    "LR-Y-gantt-004",
                    f"phase {p['id']!r} has no tasks",
                    pointer=f"/{BLOCK}/phases/{i}",
                    fix="remove the empty phase",
                )
            )
    # Parallel tracks per phase.
    for p in phases or [{"id": ""}]:
        rs = [(a, b) for i, a, b in ranges if tasks[i].get("phase", "") == p["id"]]
        peak = max((sum(1 for a, b in rs if a <= d <= b) for d, _ in rs), default=0)
        if peak > MAX_PARALLEL:
            out.append(
                Finding(
                    "LR-Y-gantt-006",
                    f"{peak} tasks run in parallel{' in phase ' + repr(p['id']) if p['id'] else ''}; "
                    f"more than {MAX_PARALLEL} is illegible",
                    pointer=f"/{BLOCK}/tasks",
                    severity="warn",
                    fix="collapse parallel work into one bar per track",
                )
            )
    for i, t in enumerate(tasks):
        if DATE_LIKE.search(t.get("tag", "")):
            out.append(
                Finding(
                    "LR-Y-gantt-008",
                    f"bar tag {t['tag']!r} repeats a date; the axis already says when",
                    pointer=f"/{BLOCK}/tasks/{i}/tag",
                    severity="warn",
                    fix="use a role word such as GATE or LAUNCH, or drop the tag",
                )
            )
    if spec.edges or spec.raw.get("nodes"):
        out.append(
            Finding(
                "LR-Y-gantt-005",
                "no dependency arrows or free nodes in a gantt (v1)",
                pointer="/edges" if spec.edges else "/nodes",
                fix="put every task in gantt.tasks; order and overlap already show sequencing",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, 8, BAR), treatment="focal" if n.focal else "store")
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    focal = [pn for pn in page.nodes.values() if pn.node.focal]
    if not focal or len(focal) == len(page.nodes):
        return [], []
    return [("focal", focal[0].node.label.upper()), ("store", "TASK")], []


def _vline(theme: Theme, stroke: kit.Colour, width: float = 0.8, dashed: str = "") -> str:
    pairs: styles.Style = [
        ("html", "1"),
        ("strokeColor", kit.colour(theme, stroke)),
        ("strokeWidth", styles.fmt(float(width))),
        ("direction", "south"),
    ]
    if dashed:
        pairs += [("dashed", "1"), ("dashPattern", dashed)]
    return styles.render("line", pairs)


def _domain(tasks: list[dict[str, Any]], block: dict[str, Any]) -> tuple[date, date, str, str]:
    ranges = [_range(t) for t in tasks]
    first, last = min(a for a, _ in ranges), max(b for _, b in ranges)
    minor = ts.unit_for_span((last - first).days + 1)
    major = ts.coarser(minor)
    start = ts.parse_date(block["start"]) if "start" in block else ts.floor_unit(first, major)
    if "end" in block:
        end = ts.parse_date(block["end"])
        if ts.precision(block["end"]) == "month":
            end = ts.month_end(end)
    else:
        end = ts.ceil_unit(last + timedelta(days=1), major) - timedelta(days=1)
    return start, end, minor, major


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block, tasks, phases = _block(spec), _tasks(spec), _phases(spec)
    name_px = int(ramp["node"])
    widest = max(kit.width(t["label"], name_px, "sans") for t in tasks) + 32
    col_w = min(COL_MAX, max(COL_MIN, kit.ceil4(widest)))
    if widest > COL_MAX:
        raise kit.over_capacity(
            f"a task name needs more than the {COL_MAX}px label column",
            "shorten the task names",
            pointer=f"/{BLOCK}/tasks",
        )
    start, end, minor, major = _domain(tasks, block)
    days = (end - start).days + 1
    plot_x0 = kit.round4(area.x + col_w)
    plot_w = float(max(640, kit.ceil4(days * 8))) if fit else float(kit.round4(area.right - PAD_X - plot_x0))
    scale = ts.build_scale(start, end, plot_x0, plot_w)
    minor = ts.pick_unit(days, scale.k, 16)
    if ts.UNITS.index(major) <= ts.UNITS.index(minor):
        major = ts.coarser(minor)
    zone_right = kit.round4(plot_x0 + plot_w + PAD_X)

    # Vertical budget.
    groups: list[tuple[str, list[dict[str, Any]]]] = []
    for t in tasks:
        ph = t.get("phase", "")
        if not groups or groups[-1][0] != ph:
            groups.append((ph, []))
        groups[-1][1].append(t)
    body = sum(
        (PHASE_HEAD + len(g) * ROW + PHASE_PAD) if ph else len(g) * ROW for ph, g in groups
    ) + PHASE_GAP * (len(groups) - 1)
    total = HEADER + 8 + body + (24 if "today" in block else 0)
    if not fit and total > area.h:
        raise kit.over_capacity(
            f"{len(tasks)} tasks need {total}px; the content area is {area.h:.0f}px tall",
            "use doc-wide, slide-16x9 or fit, fewer tasks, or drop phases",
            pointer=f"/{BLOCK}/tasks",
        )
    top = kit.round4(area.y + (0 if fit else (area.h - total) / 2))
    plot_top = top + HEADER
    y = plot_top + 8

    # Rows: phase zones, task names and bars.
    name_x = kit.round4(area.x + PAD_X)
    phase_label = {p["id"]: p["label"] for p in phases}
    band_style = kit.box_style(
        theme,
        fill=("ink", 0.02),
        stroke=("ink", 0.10),
        stroke_width=0.8,
        radius=int(theme.raw["radius"]["lg"]),
        extra=[
            ("align", "left"),
            ("verticalAlign", "top"),
            ("spacingLeft", "12"),
            ("spacingTop", "6"),
            ("fontFamily", theme.font("mono")),
            ("fontSize", "8"),
            ("fontColor", theme.c("soft")),
        ],
    )
    for ph, group in groups:
        if ph:
            zh = PHASE_HEAD + len(group) * ROW + PHASE_PAD
            page.extras.append(
                ExtraCell(
                    f"phase-{ph}",
                    "phase",
                    Box(kit.round4(area.x), y, zone_right - kit.round4(area.x), zh),
                    label=kit.tracked(phase_label[ph].upper(), 0.14),
                    html=True,
                    style=band_style,
                    z="back",
                    user={"dd-phase": ph},
                )
            )
            ry = y + PHASE_HEAD
        else:
            zh = len(group) * ROW
            ry = y
        for t in group:
            focal = bool(t.get("focal"))
            a, b = _range(t)
            x0 = kit.round4(scale.x(a))
            x1 = max(x0 + 8, kit.round4(scale.x_end(b)))
            pn = page.nodes[t["id"]]
            pn.box = Box(x0, ry + (ROW - BAR) // 2, x1 - x0, BAR)
            tag = t.get("tag", "")
            tag_w = kit.ceil4(kit.width(tag.upper(), 8, "mono", 0.14) + 12) if tag else 0
            inside = bool(tag) and tag_w <= x1 - x0
            pn.label = kit.tracked(tag.upper(), 0.14) if inside else ""
            pn.style = kit.box_style(
                theme,
                fill=("accent", 0.12) if focal else ("muted", 0.15),
                stroke="accent" if focal else "muted",
                radius=4,
                extra=[
                    ("fontFamily", theme.font("mono")),
                    ("fontSize", "8"),
                    ("fontColor", theme.c("accent" if focal else "ink")),
                ],
            )
            if tag and not inside:
                page.extras.append(
                    ExtraCell(
                        f"{t['id']}-tag",
                        "bar-tag",
                        Box(x1 + 8, pn.box.y, tag_w, BAR),
                        label=kit.tracked(tag.upper(), 0.14),
                        html=True,
                        style=kit.text_style(
                            theme, family="mono", size=8, color="accent" if focal else "muted", align="left"
                        ),
                    )
                )
            page.extras.append(
                ExtraCell(
                    f"{t['id']}-name",
                    "task-name",
                    Box(name_x, ry + 8, col_w - PAD_X - 8, BAR),
                    label=t["label"],
                    style=kit.text_style(
                        theme,
                        family="sans",
                        size=name_px,
                        color="accent" if focal else "ink",
                        bold=True,
                        align="left",
                    ),
                )
            )
            ry += ROW
        y += zh + PHASE_GAP
    plot_bottom = y - PHASE_GAP + 8

    # Axis: major labels centred in their span, gridlines, plot edge.
    page.extras.append(
        ExtraCell(
            "axis-rule",
            "axis",
            Box(plot_x0, plot_top - 4, kit.round4(plot_w), 8),
            style=kit.line_style(theme, ("ink", 0.20), 0.8),
            z="back",
        )
    )
    page.extras.append(
        ExtraCell(
            "plot-edge",
            "axis",
            Box(plot_x0 - 4, top, 8, plot_bottom - top),
            style=_vline(theme, ("ink", 0.20)),
            z="back",
        )
    )
    majors = [tk for tk in scale.ticks(major) if tk.day > start]
    major_days = {tk.day for tk in majors}
    for i, tk in enumerate(scale.ticks(minor)):
        if tk.day in major_days or tk.day <= start:
            continue
        x = kit.round4(tk.x)
        page.extras.append(
            ExtraCell(
                f"grid-minor-{i + 1}",
                "gridline",
                Box(x - 4, plot_top, 8, plot_bottom - plot_top),
                style=_vline(theme, ("ink", 0.05)),
                z="back",
            )
        )
    for i, tk in enumerate(majors):
        x = kit.round4(tk.x)
        page.extras.append(
            ExtraCell(
                f"grid-major-{i + 1}",
                "gridline",
                Box(x - 4, top + 8, 8, plot_bottom - top - 8),
                style=_vline(theme, ("ink", 0.12), dashed="4 4"),
                z="back",
            )
        )
    edges = [start, *[tk.day for tk in majors], date.fromordinal(end.toordinal() + 1)]
    spans = []
    for a, b in itertools.pairwise(edges):
        xa, xb = scale.x(a), scale.x(b)
        spans.append((a, (xa + xb) / 2, xb - xa))
    labels = ts.relabel([ts.Tick(a, cx, "") for a, cx, _ in spans], major)
    for i, ((_, cx, w), lab) in enumerate(zip(spans, labels, strict=True)):
        lw = kit.ceil4(kit.width(lab.label, 8, "mono", 0.14) + 8)
        if lw > w - 8:
            continue  # a partial span too narrow to name
        page.extras.append(
            ExtraCell(
                f"axis-label-{i + 1}",
                "axis-label",
                Box(kit.round4(cx - lw / 2), top + 8, lw, 16),
                label=kit.tracked(lab.label, 0.14),
                html=True,
                style=kit.text_style(theme, family="mono", size=8, color="muted"),
            )
        )

    if "today" in block:
        today = ts.parse_date(block["today"])
        x = kit.round4(scale.x(today) + scale.k / 2)
        page.extras.append(
            ExtraCell(
                "today",
                "today",
                Box(x - 4, plot_top, 8, plot_bottom - plot_top + 4),
                style=_vline(theme, "muted", 1.0, dashed="4 3"),
                z="back",
            )
        )
        page.extras.append(
            ExtraCell(
                "today-label",
                "today-label",
                Box(x - 32, plot_bottom + 8, 64, 12),
                label=kit.tracked("TODAY", 0.14),
                html=True,
                style=kit.text_style(theme, family="mono", size=8, color="muted"),
            )
        )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    focal = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-role") == "task"
        and c.attrs.get("dd-focal") == "1"
        and c.attrs.get("dd-deco") != "1"
    ]
    if len(focal) > 1:
        msg = f"{len(focal)} focal bars; a gantt has exactly one"
        return [Finding("LR-Y-gantt-001", msg, cell=focal[1].id)]
    return []
