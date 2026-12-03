"""Fishbone / Ishikawa: causes of one observed effect (PRD §12.4 #32, reference type-fishbone.md).

Spec block `fishbone.effect` + `fishbone.bones[]` → one node for the effect box at the head and
one node per category tag. The spine, the 60° bones and the sub-cause ticks are decoration
polylines (`ExtraCell.points`): they are the type's grammar, exempt from the orthogonal rule
(PRD §12.6), and they never connect to anything a reader would re-route. Sub-cause labels are
decoration text. bones[0] attaches nearest the head; the rest step left, alternating above and
below the spine.

Accent: the effect box and the one confirmed root-cause bone (line + tag) are the full 2-accent
budget. The legend keys (bone, root cause, sub-cause, effect) are custom `LegendEntry` swatches
returned by `legend_items`, because they are line marks, not node treatments; the page legend
draws them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "fishbone"
TAN60 = math.tan(math.radians(60))
L_NATURAL = 168  # bone rise above / below the spine (reference geometry)
L_MIN = 104
P_NATURAL = 160  # attach pitch along the spine (reference geometry)
P_MIN = 96
HEAD_GAP = 48  # effect box → first bone's attach point
TAG_H = 24
TAG_GAP = 8  # bone end → tag box
TICK = 32  # sub-cause tick length
TICK_TEXT = 4  # tick end → label
CAUSE_H = 16
EFFECT_MIN_W = 200
EFFECT_LINE = 18
LABEL_CLEAR = 8  # sub-cause label ↔ the next same-side bone


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _bones(spec: Spec) -> list[dict[str, Any]]:
    bones: list[dict[str, Any]] = _block(spec)["bones"]
    return bones


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    b = _block(spec)
    effect = b["effect"]
    spec.nodes = [
        Node(id=effect["id"], label=effect["label"], role="effect", focal=True, index=0),
        *(
            Node(
                id=x["id"], label=x["label"], role="category", focal=bool(x.get("focal", False)), index=i + 1
            )
            for i, x in enumerate(_bones(spec))
        ),
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    bones = _bones(spec)
    focal = [i for i, x in enumerate(bones) if x.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-fishbone-001",
                f"{len(focal)} confirmed root causes; a fishbone accents exactly one bone",
                pointer=f"/{BLOCK}/bones" + (f"/{focal[1]}/focal" if len(focal) > 1 else ""),
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the confirmed root-cause category with focal: true; two confirmed causes "
                "are two diagrams (or one merged cause)",
            )
        )
    for i, x in enumerate(bones):
        causes = x["causes"]
        if not causes:
            out.append(
                Finding(
                    "LR-Y-fishbone-002",
                    f"bone {x['label']!r} has no sub-causes; an empty category is a placeholder",
                    pointer=f"/{BLOCK}/bones/{i}/causes",
                    fix="add what was found under it, or drop the bone until there is something",
                )
            )
        cat = x["label"].strip().lower()
        for j, c in enumerate(causes):
            if cat and cat in c.lower():
                out.append(
                    Finding(
                        "LR-Y-fishbone-003",
                        f"sub-cause {c!r} restates its category {x['label']!r}",
                        pointer=f"/{BLOCK}/bones/{i}/causes/{j}",
                        severity="warn",
                        fix="name the specific finding (what, where, how much)",
                    )
                )
    for top_key in ("nodes", "edges", "zones"):
        if spec.raw.get(top_key):
            out.append(
                Finding(
                    "LR-Y-fishbone-004",
                    f"fishbone draws from fishbone.effect and fishbone.bones; {top_key} is not used",
                    pointer=f"/{top_key}",
                    fix=f"remove {top_key}",
                )
            )
    return out


def _effect_px(ramp: dict[str, Any]) -> int:
    return int(ramp["node"]) + 2


def _wrap(text: str, px: int, w: float) -> list[str]:
    lines: list[str] = []
    cur = ""
    for word in text.split():
        cand = f"{cur} {word}".strip()
        if cur and kit.width(cand, px, "sans") * 1.06 > w:
            lines.append(cur)
            cur = word
        else:
            cur = cand
    return [*lines, cur] if cur else lines


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    out: dict[str, PNode] = {}
    name_px = int(ramp["node"])
    for n in spec.nodes:
        if n.role == "effect":
            px = _effect_px(ramp)
            w = EFFECT_MIN_W
            lines = _wrap(n.label, px, w - 48)
            while len(lines) > 2 and w < 320:
                w += 40
                lines = _wrap(n.label, px, w - 48)
            h = -(-(16 + 8 + len(lines) * EFFECT_LINE + 24) // 8) * 8
            out[n.id] = PNode(node=n, box=Box(0, 0, w, max(h, 88)), treatment="focal")
        else:
            w = kit.ceil4(kit.width(n.label.upper(), name_px, "sans", 0.04) * 1.06 + 32)
            out[n.id] = PNode(node=n, box=Box(0, 0, w, TAG_H), treatment="focal" if n.focal else "category")
    return out


def legend_items(page: Page) -> Legend:
    b = _block(page.spec)
    return Legend(_keys(kit.theme_of(page), b), str(b.get("note", "")))


# ---------------------------------------------------------------- geometry


@dataclass
class _Cause:
    text: str
    width: int
    rise: int  # height above / below the spine, on the 4px grid


def _causes(bone: dict[str, Any], rise: int, sub_px: int, above: bool) -> list[_Cause]:
    """Ticks at (j+1)/(n+1) of the bone, listed top to bottom (outermost first above the spine,
    innermost first below it)."""
    texts: list[str] = bone["causes"]
    n = len(texts)
    out = []
    for j, t in enumerate(texts):
        k = (n - j) if above else (j + 1)
        out.append(_Cause(t, kit.ceil4(kit.width(t, sub_px, "mono") + 4), round(rise * k / (n + 1) / 4) * 4))
    return out


def _keys(theme: Theme, b: dict[str, Any]) -> list[LegendEntry]:
    labels: dict[str, str] = b.get("keys", {})
    return [
        LegendEntry(
            "bone", labels.get("bone", "Category (bone)"), [LegendSwatch(kit.line_style(theme, "ink", 1.2))]
        ),
        LegendEntry(
            "root",
            labels.get("root", "Confirmed root cause"),
            [LegendSwatch(kit.line_style(theme, "accent", 1.2))],
        ),
        LegendEntry(
            "cause", labels.get("cause", "Sub-cause"), [LegendSwatch(kit.line_style(theme, "muted", 1.0))]
        ),
        LegendEntry(
            "focal",
            labels.get("effect", "Observed effect"),
            [LegendSwatch(kit.box_style(theme, fill=("accent", 0.08), stroke="accent", radius=2), 20, 12)],
        ),
    ]


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    b = _block(spec)
    bones = _bones(spec)
    n = len(bones)
    sub_px = int(ramp["sublabel"])
    effect_id = b["effect"]["id"]
    eff = page.nodes[effect_id].box
    content_bottom = area.bottom
    avail_h = content_bottom - area.y

    # Bone rise L: as tall as the area allows, up to the reference 168px.
    tag_room = TAG_GAP + TAG_H
    rise = L_NATURAL if fit else min(L_NATURAL, int((avail_h - 2 * tag_room) / 2 // 4 * 4))
    if rise < L_MIN:
        raise kit.over_capacity(
            f"the bones need {2 * (L_MIN + tag_room)}px of height; the content area has {avail_h:.0f}px",
            "use a taller preset (doc-wide, slide-16x9) or fit",
        )
    run = rise / TAN60  # horizontal run of a 60° bone
    plans = [_causes(x, rise, sub_px, i % 2 == 0) for i, x in enumerate(bones)]
    widest = max((c.width for cs in plans for c in cs), default=0)
    tag_w = max(page.nodes[x["id"]].box.w for x in bones)
    # Same-side bones are two pitches apart: a sub-cause label must clear the next bone out.
    p_min = max(
        P_MIN, kit.ceil4((widest + TICK + TICK_TEXT + LABEL_CLEAR + 8) / 2), kit.ceil4((tag_w + 16) / 2)
    )

    def left_reach(i: int, attach: float) -> float:
        """Leftmost x of bone i's tag, sub-cause labels and the spine tail."""
        xs = [attach - run - page.nodes[bones[i]["id"]].box.w / 2, attach - run]
        for c in plans[i]:
            xs.append(attach - c.rise / TAN60 - TICK - TICK_TEXT - 4 - c.width)  # 4: grid snap
        return min(xs)

    # Content width as a function of the pitch p (head at x = 0): bone i reaches off_i left of
    # its attach point, which sits HEAD_GAP + i·p left of the head.
    offs = [left_reach(i, 0.0) for i in range(n)]
    if fit:
        pitch = max(P_NATURAL, p_min)
    else:
        room = area.w - eff.w - HEAD_GAP
        caps = [int((room + offs[i]) / i // 4 * 4) for i in range(1, n)]
        pitch = min([P_NATURAL, *caps]) if room + offs[0] >= 0 else 0
    if pitch < p_min:
        raise kit.over_capacity(
            f"{n} bones need a {p_min}px pitch for their tags and sub-cause labels; the content area "
            f"allows {pitch}px",
            "use doc-wide or fit, fewer bones, or shorter sub-causes",
            pointer=f"/{BLOCK}/bones",
        )
    attaches = [-HEAD_GAP - i * pitch for i in range(n)]
    left = min(left_reach(i, a) for i, a in enumerate(attaches))
    width_total = eff.w - left
    height_total = 2 * (rise + tag_room)
    if fit:
        ox = area.x - left
        cy = area.y + rise + tag_room
    else:
        ox = area.x + (area.w - width_total) / 2 - left
        cy = area.y + (avail_h - height_total) / 2 + rise + tag_room
    ox, cy = float(kit.round4(ox)), float(kit.round4(cy))

    # Effect box (head) and its eyebrow chip.
    pn = page.nodes[effect_id]
    pn.box = Box(ox, cy - eff.h / 2, eff.w, eff.h)
    px = _effect_px(ramp)
    lines = _wrap(pn.node.label, px, eff.w - 48)
    pn.style = kit.box_style(
        theme,
        fill=("accent", 0.08),
        stroke="accent",
        stroke_width=1.2,
        extra=[("align", "center"), ("verticalAlign", "middle"), ("spacingTop", "16")],
    )
    pn.label = (
        f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{px}px;'
        f'line-height:{EFFECT_LINE}px;color:{theme.c("ink")}">'
        + "<br>".join(kit.esc(x) for x in lines)
        + "</div>"
    )
    chip = str(b["effect"].get("eyebrow", "Effect")).upper()
    chip_w = kit.ceil4(kit.width(chip, 7, "mono", 0.14) + 16)
    page.extras.append(
        ExtraCell(
            "effect-chip",
            "effect-eyebrow",
            Box(8, 8, chip_w, 16),
            label=kit.tracked(chip, 0.14),
            html=True,
            parent=effect_id,
            style=kit.box_style(
                theme,
                fill="paper",
                stroke="accent",
                stroke_width=0.8,
                radius=2,
                extra=[
                    ("fontFamily", theme.font("mono")),
                    ("fontSize", "7"),
                    ("fontColor", theme.c("accent")),
                    ("align", "center"),
                    ("verticalAlign", "middle"),
                ],
            ),
        )
    )

    # Spine: from the last bone's far end to the effect box, arrow into the head.
    tail = ox + attaches[-1] - run
    page.extras.append(
        ExtraCell(
            "spine",
            "spine",
            Box(0, 0, 0, 0),
            style=kit.polyline_style(theme, "ink", 1.2, end_arrow="block"),
            points=[(kit.round4(tail), cy), (ox, cy)],
            z="back",
        )
    )

    name_px = int(ramp["node"])
    for i, (bone, causes) in enumerate(zip(bones, plans, strict=True)):
        above = i % 2 == 0
        sign = -1 if above else 1
        focal = bool(bone.get("focal"))
        ax = ox + attaches[i]
        fx, fy = ax - run, cy + sign * rise
        stroke = "accent" if focal else "ink"
        page.extras.append(
            ExtraCell(
                f"bone-{bone['id']}",
                "bone",
                Box(0, 0, 0, 0),
                style=kit.polyline_style(theme, stroke, 1.2),
                points=[(ax, cy), (round(fx, 2), fy)],
                z="back",
                user={"dd-bone": bone["id"]},
            )
        )
        tag = page.nodes[bone["id"]]
        tw = tag.box.w
        ty = fy - TAG_GAP - TAG_H if above else fy + TAG_GAP
        tag.box = Box(kit.round4(fx - tw / 2), ty, tw, TAG_H)
        tag.style = kit.box_style(
            theme,
            fill=("accent", 0.08) if focal else "paper",
            stroke=stroke,
            stroke_width=1.0,
            radius=4,
            extra=[
                ("fontFamily", theme.font("sans")),
                ("fontSize", str(name_px)),
                ("fontStyle", "1"),
                ("fontColor", theme.c("accent" if focal else "ink")),
                ("align", "center"),
                ("verticalAlign", "middle"),
            ],
        )
        tag.label = kit.tracked(bone["label"].upper(), 0.04)
        for j, c in enumerate(causes):
            yy = cy + sign * c.rise
            bx = ax - c.rise / TAN60
            page.extras.append(
                ExtraCell(
                    f"tick-{bone['id']}-{j + 1}",
                    "cause-tick",
                    Box(0, 0, 0, 0),
                    style=kit.polyline_style(theme, "muted", 1.0),
                    points=[(round(bx, 2), yy), (round(bx - TICK, 2), yy)],
                    z="back",
                )
            )
            right = math.floor((bx - TICK - TICK_TEXT) / 4) * 4
            page.extras.append(
                ExtraCell(
                    f"cause-{bone['id']}-{j + 1}",
                    "cause",
                    Box(right - c.width, yy - CAUSE_H if above else yy, c.width, CAUSE_H),
                    label=c.text,
                    style=kit.text_style(theme, family="mono", size=sub_px, color="muted", align="right"),
                )
            )


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    tags = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-role") == "category" and c.attrs.get("dd-deco") != "1"
    ]
    focal = [c for c in tags if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        return [Finding("LR-Y-fishbone-001", f"{len(focal)} root-cause bones; exactly one", cell=focal[1].id)]
    return []
