"""User journey: one persona's actions and feelings across stages (PRD §12.4 #27).

Spec block `journey.stages[]`. Each stage's sentiment dot is a node (`dd-role=sentiment`, the
trough is focal), so callouts can point at a feeling. The sentiment curve is a decoration polyline
(a smooth monotone curve sampled through the dots, exempt from the orthogonal rule); headers,
level hairlines, row text and pain markers are decoration cells.
"""

from __future__ import annotations

from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, Page, PNode, Point
from ddraw.layout import kit
from ddraw.layout.types import _stagegrid as sg
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec

BLOCK = "journey"
SLUG = "journey"
LEVELS = ("high", "med-high", "neutral", "med-low", "low")
ALWAYS = ("high", "neutral", "low")  # hairlines drawn even when no stage sits on them
MAX_STAGES = 6
MAX_PAIN = 2
COL_CAP = 200
GUTTER = 24
HEAD_H = 36
HEAD_GAP = 24
STEP = 36  # between sentiment levels
DOT = 12
ROW_PAD = 12
TEXT_H = 20
PAIN_H = 16
PAIN_GAP = 4
SMALL_ROW = 36
SAMPLES = 16  # polyline points per curve segment
_FIX = "shorten the text or use doc-wide or fit"


def _block(spec: Spec) -> dict[str, Any]:
    return sg.block(spec, BLOCK)


def _stages(spec: Spec) -> list[dict[str, Any]]:
    return list(_block(spec)["stages"])


def _level(stage: dict[str, Any]) -> int:
    return LEVELS.index(stage["sentiment"])


def trough_index(stages: list[dict[str, Any]]) -> int | None:
    """The trough stage: the one marked `trough`, else the unique lowest sentiment."""
    marked = [i for i, s in enumerate(stages) if s.get("trough")]
    if marked:
        return marked[0]
    low = max(_level(s) for s in stages)
    lows = [i for i, s in enumerate(stages) if _level(s) == low]
    return lows[0] if len(lows) == 1 else None


def prepare(spec: Spec) -> None:
    stages = _stages(spec)
    t = trough_index(stages)
    spec.nodes = [
        Node(
            id=s["id"],
            label=f"{s['label']}: {s['sentiment'].replace('-', ' ')}",
            role="sentiment",
            focal=i == t,
            meta={"stage": s["id"], "sentiment": s["sentiment"]},
            index=i,
        )
        for i, s in enumerate(stages)
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    stages = _stages(spec)
    ptr = f"/{BLOCK}/stages"
    if len(stages) > MAX_STAGES:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-007",
                f"{len(stages)} stages; a journey holds at most {MAX_STAGES}",
                pointer=ptr,
                fix="split it into two journeys (e.g. acquisition and retention)",
            )
        )
    marked = [i for i, s in enumerate(stages) if s.get("trough")]
    low = max(_level(s) for s in stages)
    lows = [i for i, s in enumerate(stages) if _level(s) == low]
    if len(marked) > 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-001",
                f"{len(marked)} stages marked trough; there is one",
                pointer=f"{ptr}/{marked[1]}/trough",
            )
        )
    elif marked and marked[0] not in lows:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-001",
                f"stage {stages[marked[0]]['id']!r} is marked trough but is not at the lowest sentiment",
                pointer=f"{ptr}/{marked[0]}/trough",
                fix="the trough is the stage that feels worst; move trough: true there",
            )
        )
    elif not marked and len(lows) > 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-001",
                f"{len(lows)} stages share the lowest sentiment; mark the trough",
                pointer=f"{ptr}/{lows[1]}",
                fix="set trough: true on the one stage the figure exists to show",
            )
        )
    if len({s["sentiment"] for s in stages}) == 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-004",
                "every stage has the same sentiment; there is no curve to read",
                pointer=ptr,
                severity="warn",
                fix="if nothing changes how the person feels, draw a process or timeline instead",
            )
        )
    t = trough_index(stages)
    pains = 0
    for i, s in enumerate(stages):
        if s.get("pain") and i != t:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-002",
                    f"pain markers on {s['id']!r}; they belong on the trough stage only",
                    pointer=f"{ptr}/{i}/pain",
                    fix="tagging every dip erases the signal; keep the friction on the trough",
                )
            )
        pains += len(s.get("pain", []))
    if pains > MAX_PAIN:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-003",
                f"{pains} pain markers; at most {MAX_PAIN}",
                pointer=ptr,
            )
        )
    note_row = _block(spec).get("noteRow", "")
    notes = [i for i, s in enumerate(stages) if "note" in s]
    if notes and not note_row:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-005",
                "stages carry notes but the third row has no label",
                pointer=f"/{BLOCK}",
                fix='name the row with noteRow, e.g. "Owner" or "Metric"',
            )
        )
    for key in ("touchpoint", "note"):
        have = [i for i, s in enumerate(stages) if key in s]
        if have and len(have) < len(stages):
            miss = next(i for i in range(len(stages)) if i not in have)
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-008",
                    f"the {key} row is filled for {len(have)} of {len(stages)} stages",
                    pointer=f"{ptr}/{miss}",
                    severity="warn",
                    fix=f'give every stage a {key} ("—" when there is none)',
                )
            )
    if spec.edges or spec.raw.get("nodes"):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-006",
                "a journey has no arrows or free nodes; the sentiment curve is the only line",
                pointer="/edges" if spec.edges else "/nodes",
                fix="put every stage in journey.stages",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(
            node=n, box=Box(0, 0, DOT, DOT), shape="ellipse", treatment="focal" if n.focal else "backend"
        )
        for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    return sg.page_legend(page, _legend(page))


def _legend(page: Page) -> list[sg.LegendEntry]:
    if not page.spec.legend:
        return []
    stages = _stages(page.spec)
    out = [sg.LegendEntry("SENTIMENT CURVE", "head:curve", "backend")]
    if trough_index(stages) is not None:
        out.append(sg.LegendEntry("TROUGH STAGE", "head:trough", "focal"))
    if any(s.get("pain") for s in stages):
        out.append(sg.LegendEntry("PAIN MARKER", "head:pain"))
    return out


def monotone(points: list[Point], samples: int = SAMPLES) -> list[list[Point]]:
    """Monotone cubic (Fritsch–Carlson) through the points, one sampled list per segment.

    Passes exactly through every point and never overshoots a level between two dots, so the
    curve never claims a feeling the data does not hold."""
    n = len(points)
    if n < 2:
        return []
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
    m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0.0
            continue
        a, b = m[i] / d[i], m[i + 1] / d[i]
        s = a * a + b * b
        if s > 9:
            k = 3 / s**0.5
            m[i], m[i + 1] = k * a * d[i], k * b * d[i]
    segs: list[list[Point]] = []
    for i in range(n - 1):
        h = xs[i + 1] - xs[i]
        seg: list[Point] = []
        for j in range(samples + 1):
            t = j / samples
            h00 = 2 * t**3 - 3 * t**2 + 1
            h10 = t**3 - 2 * t**2 + t
            h01 = -2 * t**3 + 3 * t**2
            h11 = t**3 - t**2
            y = h00 * ys[i] + h10 * h * m[i] + h01 * ys[i + 1] + h11 * h * m[i + 1]
            seg.append((round(xs[i] + t * h, 1), round(y, 1)))
        segs.append(seg)
    return segs


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec = page.spec
    blk = _block(spec)
    stages = _stages(spec)
    n = len(stages)
    x0, col_w, xs = sg.columns(area, n, COL_CAP, GUTTER, fit)
    if col_w % 8 == 0:  # dot centres land on x ≡ 2 (mod 4) so the 12px dots sit on the 4px grid
        x0, col_w, xs = sg.columns(area, n, col_w - 4, GUTTER, fit)
    if col_w < 112:
        raise kit.over_capacity(
            f"{n} stages leave {col_w:.0f}px per column; a stage needs at least 112px",
            "use doc-wide or fit, or fewer stages",
            pointer=f"/{BLOCK}/stages",
        )
    note_row = str(blk.get("noteRow", ""))
    sub_px = int(page.ramp["sublabel"])
    for i, s in enumerate(stages):
        p = f"/{BLOCK}/stages/{i}"
        sg.need(col_w, sg.name_w(page, s["label"]), f"stage label {s['label']!r}", _FIX, p)
        sg.need(
            col_w - 8,
            sg.name_w(page, s["action"], bold=False),
            f"action {s['action']!r}",
            _FIX,
            f"{p}/action",
        )
        for key in ("touchpoint", "note"):
            if key in s:
                sg.need(col_w - 8, kit.width(s[key], sub_px, "mono"), f"{key} {s[key]!r}", _FIX, f"{p}/{key}")
        for j, pain in enumerate(s.get("pain", [])):
            sg.need(col_w, _pain_w(pain), f"pain marker {pain!r}", _FIX, f"{p}/pain/{j}")
    if note_row:
        sg.need(sg.MARGIN - 16, sg.label_w(note_row), f"row label {note_row!r}", _FIX, f"/{BLOCK}/noteRow")

    # Vertical rhythm.
    band_top = area.y + HEAD_H + HEAD_GAP
    level_y = [band_top + DOT / 2 + k * STEP for k in range(len(LEVELS))]
    band_bottom = band_top + DOT + (len(LEVELS) - 1) * STEP
    max_pain = max(len(s.get("pain", [])) for s in stages)
    action_h = ROW_PAD + TEXT_H + (8 + max_pain * (PAIN_H + PAIN_GAP) - PAIN_GAP if max_pain else 0) + ROW_PAD
    rows: list[tuple[str, str, float]] = [("actions", "ACTIONS", action_h)]
    if any("touchpoint" in s for s in stages):
        rows.append(("touchpoints", "TOUCHPOINTS", SMALL_ROW))
    if note_row:
        rows.append(("notes", note_row, SMALL_ROW))
    y = band_bottom + 16
    tops: dict[str, float] = {}
    for key, _label, h in rows:
        tops[key] = y
        y += h
    bottom = y
    if not fit and bottom > area.bottom:
        raise kit.over_capacity(
            f"the journey needs {bottom - area.y:.0f}px; the content area is {area.h:.0f}px tall",
            "use a taller preset (doc-wide, slide-16x9) or fit, or drop the notes row",
        )
    grid_x1 = xs[-1] + col_w

    # Stage headers.
    for i, s in enumerate(stages):
        sg.text(
            page,
            f"stage-{i + 1}-eyebrow",
            "stage-eyebrow",
            Box(xs[i], area.y, col_w, 12),
            f"STAGE {i + 1}",
            family="mono",
            size=8,
            color="muted",
            track=0.18,
            user={"dd-stage": s["id"]},
        )
        sg.text(
            page,
            f"stage-{i + 1}",
            "stage",
            Box(xs[i], area.y + 16, col_w, 20),
            s["label"],
            size=int(page.ramp["node"]),
            bold=True,
            user={"dd-stage": s["id"]},
        )

    # Sentiment band: level hairlines and labels.
    used = {s["sentiment"] for s in stages}
    for k, lv in enumerate(LEVELS):
        if lv not in ALWAYS and lv not in used:
            continue
        ly = level_y[k]
        sg.hline(page, f"level-{lv}", "level", xs[0], grid_x1, ly, ("ink", 0.10), 0.8, h=12)
        sg.text(
            page,
            f"level-{lv}-label",
            "level-label",
            Box(x0, ly - 6, sg.MARGIN - 16, 12),
            lv,
            family="mono",
            size=8,
            color="muted",
            align="right",
            track=0.14,
        )

    # Curve and dots.
    t = trough_index(stages)
    centres = [(xs[i] + col_w / 2, level_y[_level(s)]) for i, s in enumerate(stages)]
    segs = monotone(centres)
    if segs:
        whole = [p for j, seg in enumerate(segs) for p in (seg if j == 0 else seg[1:])]
        page.extras.append(
            ExtraCell(
                "curve",
                "sentiment-curve",
                Box(0, 0, 0, 0),
                style=kit.polyline_style(theme, "muted", 1.5),
                points=whole,
                z="back",
            )
        )
        if t is not None and t > 0:
            page.extras.append(
                ExtraCell(
                    "curve-trough",
                    "sentiment-curve",
                    Box(0, 0, 0, 0),
                    style=kit.polyline_style(theme, "accent", 1.5),
                    points=segs[t - 1],
                    z="back",
                    user={"dd-accent": "1"},
                )
            )
    for i, s in enumerate(stages):
        pn = page.nodes[s["id"]]
        cx, cy = centres[i]
        pn.box = Box(cx - DOT / 2, cy - DOT / 2, DOT, DOT)
        pn.style = kit.ellipse_style(
            theme, fill="accent" if i == t else "muted", stroke="paper", stroke_width=1.5
        )
        pn.label = ""

    # Rows: separators, labels and per-stage text.
    for key, label, h in rows:
        top = tops[key]
        sg.hline(page, f"row-{key}-rule", "row-rule", x0, grid_x1, top, ("ink", 0.12), 0.8)
        sg.row_label(page, f"row-{key}", label, x0, top, h)
    for i, s in enumerate(stages):
        cx = xs[i] + col_w / 2
        top = tops["actions"]
        sg.text(
            page,
            f"action-{i + 1}",
            "action",
            Box(xs[i], top + ROW_PAD, col_w, TEXT_H),
            s["action"],
            size=int(page.ramp["node"]),
        )
        py = top + ROW_PAD + TEXT_H + 8
        for j, pain in enumerate(s.get("pain", [])):
            w = _pain_w(pain)
            page.extras.append(
                ExtraCell(
                    f"pain-{i + 1}-{j + 1}",
                    "pain-marker",
                    Box(cx - w / 2, py, w, PAIN_H),
                    label=kit.tracked(pain.upper(), 0.08),
                    html=True,
                    style=kit.box_style(
                        theme,
                        fill=("accent", 0.05),
                        stroke=("accent", 0.50),
                        radius=2,
                        dashed="3 3",
                        extra=[
                            ("fontFamily", theme.font("mono")),
                            ("fontSize", "8"),
                            ("fontColor", theme.c("accent")),
                        ],
                    ),
                    user={"dd-stage": s["id"], "dd-accent": "1"},
                )
            )
            py += PAIN_H + PAIN_GAP
        for key, field in (("touchpoints", "touchpoint"), ("notes", "note")):
            if key in tops and field in s:
                sg.text(
                    page,
                    f"{field}-{i + 1}",
                    field,
                    Box(xs[i], tops[key], col_w, SMALL_ROW),
                    s[field],
                    family="mono",
                    size=sub_px,
                    color="muted",
                )


def _pain_w(text: str) -> int:
    """Pain tag width: tracked mono 8 + padding, ≡ 4 (mod 8) so a centred tag sits on the grid."""
    w = kit.ceil4(kit.width(text.upper(), 8, "mono", 0.08) + 16)
    return w + 4 if w % 8 == 0 else w


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    dots = [c for c in page.cells.values() if c.role == "sentiment" and c.attrs.get("dd-deco") != "1"]
    focal = [c for c in dots if c.attrs.get("dd-focal") == "1"]
    out: list[Finding] = []
    if len(focal) > 1:
        out.append(Finding(f"LR-Y-{SLUG}-001", f"{len(focal)} trough dots; there is one", cell=focal[1].id))
    levels = {c.attrs.get("dd-meta-sentiment", "") for c in dots}
    if levels - set(LEVELS):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-009",
                f"sentiment outside the five named levels: {', '.join(sorted(levels - set(LEVELS)))}",
                cell=dots[0].id,
                fix="sentiment is ordinal: high, med-high, neutral, med-low or low",
            )
        )
    pains = [c for c in page.cells.values() if c.role == "pain-marker"]
    if len(pains) > MAX_PAIN:
        out.append(
            Finding(f"LR-Y-{SLUG}-003", f"{len(pains)} pain markers; at most {MAX_PAIN}", cell=pains[0].id)
        )
    return out
