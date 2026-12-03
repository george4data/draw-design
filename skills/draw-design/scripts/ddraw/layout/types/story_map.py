"""Story map: a narrative backbone sliced into releases (PRD §12.4 #28, Jeff Patton's map).

Spec block `storyMap`: `activities[]` (the backbone, left to right, each with up to two user
steps), `slices[]` (release bands, top to bottom) and `stories[]` placed by activity × slice.
Story cards are the nodes (one risky card may be focal). Backbone cards, step cards, slice
bands, column separators and the release cut line are decoration.
"""

from __future__ import annotations

from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, Page, PNode
from ddraw.layout import kit
from ddraw.layout.types import _stagegrid as sg
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec

BLOCK = "storyMap"
SLUG = "story-map"
MAX_ACTIVITIES = 5
MAX_SLICES = 3
MAX_CARDS = 12
MAX_PER_SLICE = 4
COL_CAP = 224
GUTTER = 24
INSET = 16  # step and story cards sit inside the activity column
ACT_H = 56
STEP_H = 32
STEP_GAP = 8
BAND_PAD = 12
CARD_H = 48
GAP = 16
CHIP_W = 40
CHIP_H = 12  # the RISK tag sits on the sublabel line, clear of the title
_FIX = "shorten the text or use doc-wide or fit"


def _block(spec: Spec) -> dict[str, Any]:
    return sg.block(spec, BLOCK)


def _sub(story: dict[str, Any]) -> str:
    return " · ".join(x for x in (story.get("ticket", ""), story.get("estimate", "")) if x)


def cut_index(blk: dict[str, Any]) -> int:
    """Index of the slice the release cut sits under (default: the first slice)."""
    ids = [s["id"] for s in blk["slices"]]
    cut = blk.get("cut", ids[0])
    return ids.index(cut) if cut in ids else 0


def prepare(spec: Spec) -> None:
    spec.nodes = [
        Node(
            id=s["id"],
            label=s["title"],
            sublabel=_sub(s),
            role="story",
            focal=bool(s.get("risk", False)),
            meta={"activity": s["activity"], "slice": s["slice"]},
            index=i,
        )
        for i, s in enumerate(_block(spec)["stories"])
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    blk = _block(spec)
    acts = [a["id"] for a in blk["activities"]]
    slices = [s["id"] for s in blk["slices"]]
    stories: list[dict[str, Any]] = blk["stories"]
    if len(acts) > MAX_ACTIVITIES:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-001",
                f"{len(acts)} activities; the backbone holds at most {MAX_ACTIVITIES}",
                pointer=f"/{BLOCK}/activities",
                fix="split into one map per activity group",
            )
        )
    if len(slices) > MAX_SLICES:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-002",
                f"{len(slices)} release slices; at most {MAX_SLICES} (MVP, next, later)",
                pointer=f"/{BLOCK}/slices",
                fix="collapse the tail into one 'Later' slice",
            )
        )
    if len(stories) > MAX_CARDS:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-003",
                f"{len(stories)} story cards; at most {MAX_CARDS}",
                pointer=f"/{BLOCK}/stories",
                fix="collapse a slice into a count card or split the map by activity",
            )
        )
    seen: dict[tuple[str, str], int] = {}
    per_slice: dict[str, int] = {}
    for i, s in enumerate(stories):
        p = f"/{BLOCK}/stories/{i}"
        if s["activity"] not in acts:
            out.append(
                Finding(f"LR-Y-{SLUG}-004", f"unknown activity {s['activity']!r}", pointer=f"{p}/activity")
            )
        if s["slice"] not in slices:
            out.append(Finding(f"LR-Y-{SLUG}-004", f"unknown slice {s['slice']!r}", pointer=f"{p}/slice"))
        key = (s["activity"], s["slice"])
        if key in seen:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-005",
                    f"{s['id']!r} and {stories[seen[key]]['id']!r} share activity {key[0]!r} "
                    f"in slice {key[1]!r}",
                    pointer=p,
                    fix="one story per activity per slice; merge them or move one to the next slice",
                )
            )
        seen.setdefault(key, i)
        per_slice[s["slice"]] = per_slice.get(s["slice"], 0) + 1
    for j, sid in enumerate(slices):
        if per_slice.get(sid, 0) > MAX_PER_SLICE:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-003",
                    f"slice {sid!r} holds {per_slice[sid]} cards; at most {MAX_PER_SLICE}",
                    pointer=f"/{BLOCK}/slices/{j}",
                )
            )
    if "cut" in blk and blk["cut"] not in slices:
        out.append(
            Finding(f"LR-Y-{SLUG}-006", f"cut {blk['cut']!r} is not a slice id", pointer=f"/{BLOCK}/cut")
        )
    elif slices and cut_index(blk) == len(slices) - 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-006",
                "the release cut sits under the last slice, so it cuts nothing",
                pointer=f"/{BLOCK}/cut",
                fix="cut under the slice that ships first (usually MVP); a map without a cut is a backlog",
            )
        )
    risky = [i for i, s in enumerate(stories) if s.get("risk")]
    if len(risky) > 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-007",
                f"{len(risky)} risky stories; flag only the single riskiest one",
                pointer=f"/{BLOCK}/stories/{risky[1]}/risk",
                fix="the cut line and one risky card are the map's two accents",
            )
        )
    if spec.edges or spec.raw.get("nodes"):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-008",
                "a story map has no arrows or free nodes; columns are narrative order, rows are releases",
                pointer="/edges" if spec.edges else "/nodes",
                fix="put every card in storyMap.stories",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(
            node=n, box=Box(0, 0, COL_CAP - 2 * INSET, CARD_H), treatment="focal" if n.focal else "backend"
        )
        for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    return sg.page_legend(page, _legend(page))


def _legend(page: Page) -> list[sg.LegendEntry]:
    if not page.spec.legend:
        return []
    out = [sg.LegendEntry("STORY CARD", "box:backend", "backend")]
    if any(pn.node.focal for pn in page.nodes.values()):
        out.append(sg.LegendEntry("HIGHEST RISK", "head:risk", "focal"))
    out.append(sg.LegendEntry("RELEASE CUT", "head:cut"))
    return out


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec = page.spec
    blk = _block(spec)
    acts: list[dict[str, Any]] = blk["activities"]
    slices: list[dict[str, Any]] = blk["slices"]
    stories: list[dict[str, Any]] = blk["stories"]
    n = len(acts)
    x0, col_w, xs = sg.columns(area, n, COL_CAP, GUTTER, fit)
    card_w = col_w - 2 * INSET
    if card_w < 120:
        raise kit.over_capacity(
            f"{n} activities leave {card_w:.0f}px per card; a card needs at least 120px",
            "use doc-wide or fit, or fewer activities",
            pointer=f"/{BLOCK}/activities",
        )
    for i, a in enumerate(acts):
        p = f"/{BLOCK}/activities/{i}"
        sg.need(col_w - 24, sg.name_w(page, a["label"]), f"activity {a['label']!r}", _FIX, f"{p}/label")
        for j, st in enumerate(a.get("steps", [])):
            sg.need(card_w - 24, sg.name_w(page, st, bold=False), f"step {st!r}", _FIX, f"{p}/steps/{j}")
    for i, s in enumerate(stories):
        chip = CHIP_W + 8 if s.get("risk") else 0
        want = max(sg.name_w(page, s["title"]), sg.sub_w(page, _sub(s)) + chip)
        sg.need(card_w - 24, want, f"story {s['title']!r}", _FIX, f"/{BLOCK}/stories/{i}/title")
    for j, sl in enumerate(slices):
        sg.need(
            sg.MARGIN - 24,
            sg.label_w(sl["label"]),
            f"slice label {sl['label']!r}",
            _FIX,
            f"/{BLOCK}/slices/{j}",
        )

    # Vertical rhythm.
    top = area.y
    steps_top = top + ACT_H + GAP
    max_steps = max((len(a.get("steps", [])) for a in acts), default=0)
    steps_h = 2 * STEP_H + STEP_GAP if max_steps > 1 else (STEP_H if max_steps else 0)
    band_h = CARD_H + 2 * BAND_PAD
    bands_top = steps_top + (steps_h + GAP + 8 if steps_h else 0)
    bottom = bands_top + len(slices) * band_h
    if not fit and bottom > area.bottom:
        raise kit.over_capacity(
            f"the story map needs {bottom - area.y:.0f}px; the content area is {area.h:.0f}px tall",
            "use a taller preset (doc-wide, slide-16x9) or fit, or fewer slices",
        )
    grid_x1 = xs[-1] + col_w

    # Slice bands (behind), labels in the margin.
    for j, sl in enumerate(slices):
        by = bands_top + j * band_h
        if j % 2 == 0:
            page.extras.append(
                ExtraCell(
                    f"slice-{sl['id']}",
                    "slice",
                    Box(x0, by, grid_x1 - x0, band_h),
                    style=kit.box_style(theme, fill=("ink", 0.02), stroke="none", radius=0),
                    z="back",
                    user={"dd-slice": sl["id"]},
                )
            )
        sg.text(
            page,
            f"slice-{sl['id']}-label",
            "slice-label",
            Box(x0 + 16, by, sg.MARGIN - 24, band_h),
            sl["label"],
            family="mono",
            size=8,
            color="muted",
            align="left",
            track=0.14,
            user={"dd-slice": sl["id"]},
        )

    # Column separators when the grid has gaps (drawn before the cards).
    filled = {(s["activity"], s["slice"]) for s in stories}
    if any((a["id"], sl["id"]) not in filled for a in acts for sl in slices):
        for i in range(n + 1):
            x = xs[0] - GUTTER / 2 + i * (col_w + GUTTER)
            sg.vline(
                page,
                f"col-sep-{i}",
                "column-separator",
                x,
                steps_top,
                bottom,
                ("ink", 0.10),
                0.8,
                dashed="4 4",
            )

    # Backbone and walking skeleton.
    for i, a in enumerate(acts):
        page.extras.append(
            ExtraCell(
                f"activity-{a['id']}",
                "activity",
                Box(xs[i], top, col_w, ACT_H),
                label=sg.card_html(page, a["label"], f"ACTIVITY {i + 1}", eyebrow=True),
                html=True,
                style=sg.card_style(page, fill=("ink", 0.05), stroke="muted", radius=6),
                user={"dd-activity": a["id"]},
            )
        )
        for j, st in enumerate(a.get("steps", [])):
            page.extras.append(
                ExtraCell(
                    f"step-{a['id']}-{j + 1}",
                    "step",
                    Box(xs[i] + INSET, steps_top + j * (STEP_H + STEP_GAP), card_w, STEP_H),
                    label=sg.card_html(page, st, bold=False),
                    html=True,
                    style=sg.card_style(page, fill="nodeFill", stroke="ink", align="left", pad=12),
                    user={"dd-activity": a["id"]},
                )
            )

    # Story cards.
    col_of = {a["id"]: i for i, a in enumerate(acts)}
    row_of = {sl["id"]: j for j, sl in enumerate(slices)}
    for s in stories:
        pn = page.nodes[s["id"]]
        i, j = col_of.get(s["activity"], 0), row_of.get(s["slice"], 0)
        pn.box = Box(xs[i] + INSET, bands_top + j * band_h + BAND_PAD, card_w, CARD_H)
        risk = bool(s.get("risk"))
        pn.style = sg.card_style(
            page,
            fill=("accent", 0.05) if risk else "nodeFill",
            stroke="accent" if risk else "ink",
            dashed="4 4" if risk else "",
            align="left",
            pad=12,
        )
        pn.label = sg.card_html(page, s["title"], _sub(s))
        if risk:
            page.extras.append(
                ExtraCell(
                    f"{s['id']}-risk",
                    "risk-tag",
                    Box(card_w - 12 - CHIP_W, CARD_H - 8 - CHIP_H, CHIP_W, CHIP_H),
                    parent=s["id"],
                    label=kit.tracked("RISK", 0.14),
                    html=True,
                    style=kit.box_style(
                        theme,
                        fill="none",
                        stroke="accent",
                        radius=2,
                        extra=[
                            ("fontFamily", theme.font("mono")),
                            ("fontSize", "8"),
                            ("fontColor", theme.c("accent")),
                        ],
                    ),
                )
            )

    # Release cut: accent rule under the cut slice with a masked label at its right end.
    ci = cut_index(blk)
    cut_y = bands_top + (ci + 1) * band_h
    sg.hline(
        page,
        "release-cut",
        "release-cut",
        x0,
        grid_x1,
        cut_y,
        "accent",
        1.5,
        z="front",
        user={"dd-accent": "1"},
    )
    lw = kit.ceil4(sg.label_w("RELEASE CUT") + 16)
    page.extras.append(
        ExtraCell(
            "release-cut-label",
            "release-cut-label",
            Box(grid_x1 - lw - 16, cut_y - 8, lw, 16),
            label=kit.tracked("RELEASE CUT", 0.14),
            html=True,
            style=kit.box_style(
                theme,
                fill="paper",
                stroke="none",
                radius=0,
                extra=[
                    ("fontFamily", theme.font("mono")),
                    ("fontSize", "8"),
                    ("fontColor", theme.c("accent")),
                ],
            ),
        )
    )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    if not any(c.role == "release-cut" for c in page.cells.values()):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-006",
                "no release cut line; a map without a cut is a backlog in a grid",
                fix="rebuild from the spec",
            )
        )
    risky = [c for c in page.cells.values() if c.role == "story" and c.attrs.get("dd-focal") == "1"]
    if len(risky) > 1:
        out.append(Finding(f"LR-Y-{SLUG}-007", f"{len(risky)} risky stories; at most one", cell=risky[1].id))
    return out
