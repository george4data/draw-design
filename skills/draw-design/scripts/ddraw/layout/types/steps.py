"""Steps: a short ordered method on one contiguous rail (PRD §12.4 #21, reference type-steps.md).

Spec block `steps.stages[]` → one node per stage (the numbered medallion, so callouts and the
accent budget work). Rail segments, titles and descriptions are decoration cells.
"""

from __future__ import annotations

from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec

BLOCK = "steps"
R = 36  # medallion radius
RAIL_H = 48
STAGE_MAX = 224
TITLE_H = 20
DESC_LINE = 16
GAP_TITLE = 24  # medallion bottom → title
GAP_DESC = 8  # title → description


def _stages(spec: Spec) -> list[dict[str, Any]]:
    stages: list[dict[str, Any]] = spec.raw[BLOCK]["stages"]
    return stages


def prepare(spec: Spec) -> None:
    spec.nodes = [
        Node(id=s["id"], label=s["title"], role="step", focal=bool(s.get("focal", False)), index=i)
        for i, s in enumerate(_stages(spec))
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    focal = [s for s in _stages(spec) if s.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-steps-001",
                f"{len(focal)} focal stages; steps has exactly one",
                pointer=f"/{BLOCK}/stages",
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the one stage the figure exists to emphasise with focal: true",
            )
        )
    for i, s in enumerate(_stages(spec)):
        for j, line in enumerate(s.get("description", [])):
            if len(line) > 26:
                out.append(
                    Finding(
                        "LR-Y-steps-002",
                        f"description line {line!r} is longer than 26 characters",
                        pointer=f"/{BLOCK}/stages/{i}/description/{j}",
                        fix="rewrite it shorter; the type ramp never shrinks",
                    )
                )
    if spec.edges:
        out.append(
            Finding(
                "LR-Y-steps-003",
                "steps has no arrows; the rail already says the order",
                pointer="/edges",
                fix="remove the edges",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(
            node=n, box=Box(0, 0, 2 * R, 2 * R), shape="ellipse", treatment="focal" if n.focal else "backend"
        )
        for n in spec.nodes
    }


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    stages = _stages(spec)
    n = len(stages)
    stage_w = STAGE_MAX if fit else kit.rhythm(area.w, n, STAGE_MAX) // 8 * 8
    name_px, sub_px = int(ramp["node"]), int(ramp["sublabel"])
    need = max(
        max(kit.width(s["title"], name_px, "sans") for s in stages),
        max((kit.width(x, sub_px, "mono") for s in stages for x in s.get("description", [])), default=0),
    )
    if need + 24 > stage_w:
        raise kit.over_capacity(
            f"{n} stages are {stage_w:.0f}px wide; the longest title or description needs {need + 24:.0f}px",
            "use doc-wide or fit, fewer stages, or shorter copy",
            pointer=f"/{BLOCK}/stages",
        )
    lines = max((len(s.get("description", [])) for s in stages), default=0)
    block_h = 2 * R + GAP_TITLE + TITLE_H + (GAP_DESC + lines * DESC_LINE if lines else 0)
    if not fit and block_h > area.h:
        raise kit.over_capacity(
            f"steps need {block_h}px; the content area is {area.h:.0f}px tall", "use a taller preset"
        )
    x0 = kit.round4(area.x + (0 if fit else (area.w - n * stage_w) / 2)) // 8 * 8
    top = kit.round4(area.y + (0 if fit else (area.h - block_h) / 2))
    cy = top + R

    for i, s in enumerate(stages):
        focal = bool(s.get("focal"))
        sx = x0 + i * stage_w
        cx = sx + stage_w / 2
        # Rail segment: alternating ink tints; the focal one is accent tint with accent rules.
        seg = Box(sx, cy - RAIL_H / 2, stage_w, RAIL_H)
        if focal:
            seg_style = kit.box_style(theme, fill=("accent", 0.08), stroke="none", radius=0, base="")
        else:
            seg_style = kit.box_style(
                theme, fill=("ink", 0.05 if i % 2 == 0 else 0.10), stroke="none", radius=0
            )
        page.extras.append(ExtraCell(f"rail-{i + 1}", "rail", seg, style=seg_style, z="back"))
        if focal:
            for edge, y in (("top", seg.y), ("bottom", seg.bottom)):
                page.extras.append(
                    ExtraCell(
                        f"rail-{i + 1}-{edge}",
                        "rule",
                        Box(sx, y - 4, stage_w, 8),
                        style=kit.line_style(theme, "accent", 1.0),
                        z="back",
                    )
                )
        # Medallion (the node): number inside.
        pn = page.nodes[s["id"]]
        pn.box = Box(cx - R, cy - R, 2 * R, 2 * R)
        number = s.get("number") or f"{i + 1:02d}"
        pn.style = kit.ellipse_style(
            theme,
            fill=("accent", 0.08) if focal else "paper",
            stroke="accent" if focal else "ink",
            stroke_width=1.2 if focal else 1.0,
            extra=[
                ("fontFamily", theme.font("mono")),
                ("fontSize", "12"),
                ("fontStyle", "1"),
                ("fontColor", theme.c("accent" if focal else "muted")),
            ],
        )
        pn.label = kit.tracked(number, 0.14)
        # Title and description under the medallion.
        ty = cy + R + GAP_TITLE
        page.extras.append(
            ExtraCell(
                f"title-{i + 1}",
                "stage-title",
                Box(sx + 8, ty, stage_w - 16, TITLE_H),
                label=s["title"],
                style=kit.text_style(
                    theme, family="sans", size=name_px, color="accent" if focal else "ink", bold=True
                ),
            )
        )
        desc = s.get("description", [])
        if desc:
            page.extras.append(
                ExtraCell(
                    f"desc-{i + 1}",
                    "stage-description",
                    Box(sx + 8, ty + TITLE_H + GAP_DESC, stage_w - 16, len(desc) * DESC_LINE),
                    label=kit.text_html(desc, line_height=1.5),
                    html=True,
                    style=kit.text_style(theme, family="mono", size=sub_px, color="muted"),
                )
            )
    note = spec.raw[BLOCK].get("note", "")
    if note:
        ny = top + block_h + 24
        page.extras.append(
            ExtraCell(
                "note",
                "note",
                Box(x0, ny, n * stage_w, 20),
                label=note,
                style=kit.text_style(theme, family="callout", size=13, color="muted", italic=True),
            )
        )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    focal = [
        c for c in page.cells.values() if c.attrs.get("dd-focal") == "1" and c.attrs.get("dd-deco") != "1"
    ]
    if len(focal) > 1:
        return [
            Finding("LR-Y-steps-001", f"{len(focal)} focal stages; steps has exactly one", cell=focal[1].id)
        ]
    return []
