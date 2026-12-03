"""Exploded axonometric: one object's parts pulled apart along z (PRD §12.4 #49, type-exploded.md).

Spec block `exploded.parts[]` (listed bottom to top) → one node per part: its label in the right
label column, so callouts and the accent budget work. Every part is a rounded prism in the 2:1
dimetric projection (`_iso`), painted as S3 stencil faces back to front: lower levels first and,
inside a level, the topological back-to-front order. Leaders (horizontal polylines) and dots are
decoration; the dashed trace lines paint before every part.

Gap (one between every pair of levels): `max(k · top-face height, 3 · thickest solid part)`,
rounded up to 4 and raised in steps of 4 until no leader crosses a part and labels sit at least
one label block apart. The object is scaled as a whole (never the text) to fit the preset.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import kit
from ddraw.layout.stencil import stencil_cell
from ddraw.layout.types import _iso
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "exploded"
SLUG = "exploded"
SPREAD = {"normal": 0.5, "wide": 0.75}
DOT_GAP = 6  # dot → leader start
LEADER = 40  # shortest leader (the rightmost part's)
COL_GAP = 12  # leader end → label column
MIN_SCALE = 0.5
MAX_SCALE = 1.5  # non-fit presets scale the whole figure (never the text) to fill the area
FLOOR = 4  # housing floor thickness (model units)
INSET_MARGIN = 4  # insets stay this far inside the top face


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


@dataclass
class _Part:
    i: int
    raw: dict[str, Any]
    rect: _iso.Rect
    t: float
    level: int
    housing: bool
    focal: bool
    z: float = 0.0

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def top(self) -> float:
        return self.z + self.t


def _parts(spec: Spec) -> list[_Part]:
    out: list[_Part] = []
    prev = -1
    for i, p in enumerate(_block(spec)["parts"]):
        level = int(p.get("level", prev + 1))
        prev = level
        out.append(
            _Part(
                i,
                p,
                _iso.Rect.of(p["rect"], float(p.get("r", 8))),
                float(p.get("t", 16)),
                level,
                p.get("kind", "solid") == "housing",
                bool(p.get("focal", False)),
            )
        )
    return out


def _levels(parts: list[_Part]) -> list[list[_Part]]:
    n = max(p.level for p in parts) + 1
    return [[p for p in parts if p.level == lv] for lv in range(n)]


def prepare(spec: Spec) -> None:
    spec.nodes = [
        Node(
            id=p["id"],
            label=p["label"],
            sublabel=p.get("sublabel", ""),
            role="part",
            focal=bool(p.get("focal", False)),
            index=i,
        )
        for i, p in enumerate(_block(spec)["parts"])
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    raw: list[dict[str, Any]] = _block(spec)["parts"]
    ptr = f"/{BLOCK}/parts"
    focal = [i for i, p in enumerate(raw) if p.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-exploded-001",
                f"{len(focal)} focal parts; at most one part wears the accent",
                pointer=f"{ptr}/{focal[1]}/focal",
                fix="keep focal: true on the one part the figure is about",
            )
        )
    parts = _parts(spec)
    prev = 0
    for p in parts:
        if p.level < prev or p.level > prev + 1 or (p.i == 0 and p.level != 0):
            out.append(
                Finding(
                    "LR-Y-exploded-002",
                    f"part {p.id!r} is on level {p.level} after level {prev}; levels run 0, 1, 2 … "
                    "bottom to top with no gaps",
                    pointer=f"{ptr}/{p.i}/level",
                    fix="list parts bottom to top; parts side by side share a level",
                )
            )
            break
        prev = p.level
    else:
        for level in _levels(parts):
            for a_i, a in enumerate(level):
                for b in level[a_i + 1 :]:
                    if a.rect.overlaps(b.rect):
                        out.append(
                            Finding(
                                "LR-Y-exploded-003",
                                f"parts {a.id!r} and {b.id!r} share level {a.level} and overlap in plan",
                                pointer=f"{ptr}/{b.i}/rect",
                                fix="move one of them in plan, or put it on its own level",
                            )
                        )
    for p in parts:
        for j, inset in enumerate(p.raw.get("insets", [])):
            r = _iso.Rect.of(inset["rect"], float(inset.get("r", 0)))
            if not p.rect.contains(r, INSET_MARGIN):
                out.append(
                    Finding(
                        "LR-Y-exploded-004",
                        f"an inset of part {p.id!r} reaches within {INSET_MARGIN} units of its top-face edge",
                        pointer=f"{ptr}/{p.i}/insets/{j}/rect",
                        fix=f"keep insets {INSET_MARGIN} units or more inside the part's rect",
                    )
                )
        if p.housing:
            wall = float(p.raw.get("wall", 6))
            if 2 * wall >= min(p.rect.w, p.rect.d) or p.t < FLOOR + 4:
                out.append(
                    Finding(
                        "LR-Y-exploded-006",
                        f"housing {p.id!r} has no cavity (wall {wall:g}, thickness {p.t:g})",
                        pointer=f"{ptr}/{p.i}",
                        fix=f"use a thinner wall, or a thickness of at least {FLOOR + 4}",
                    )
                )
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-exploded-005",
                    f"an exploded view draws its parts from exploded.parts; {key} is not used "
                    "(position along the axis is the only relationship)",
                    pointer=f"/{key}",
                    fix=f"remove {key}",
                )
            )
    return out


# ---------------------------------------------------------------- sizing


def _type(ramp: dict[str, Any]) -> tuple[int, int, int, int, int]:
    """(name px, sublabel px, name line, sublabel line, block height)."""
    name_px, sub_px = int(ramp["node"]) + 4, int(ramp["sublabel"]) + 1
    name_h, sub_h = math.ceil(name_px * 1.25), math.ceil(sub_px * 1.4)
    return name_px, sub_px, name_h, sub_h, kit.ceil4(name_h + sub_h)


def _label_w(p: dict[str, Any], name_px: int, sub_px: int) -> int:
    name = kit.width(p["label"], name_px, "sans") * 1.06
    sub = kit.width(p.get("sublabel", ""), sub_px, "mono", 0.08)
    return kit.ceil4(max(name, sub) + 8)


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    name_px, sub_px, _, _, block_h = _type(ramp)
    raw = {p["id"]: p for p in _block(spec)["parts"]}
    return {
        n.id: PNode(
            node=n,
            box=Box(0, 0, _label_w(raw[n.id], name_px, sub_px), block_h),
            treatment="focal" if n.focal else "part",
        )
        for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    """The focal-part key and the note. Without a focal part there is no key, and the layout shows
    the note as a caption under the drawing instead (so it is not repeated here)."""
    block = _block(page.spec)
    keys = _keys(kit.theme_of(page), block, _parts(page.spec))
    return Legend(keys, str(block.get("note", "")) if keys else "")


# ---------------------------------------------------------------- geometry


def _stack(parts: list[_Part], gap: float) -> None:
    z = 0.0
    for level in _levels(parts):
        for p in level:
            p.z = z
        z += max(p.t for p in level) + gap


def _base_gap(parts: list[_Part], k: float) -> float:
    face = max((p.rect.w + p.rect.d) / 2 for p in parts)
    solid = max((p.t for p in parts if not p.housing), default=0.0)
    return float(kit.ceil4(max(k * face, 3 * solid)))


def _dot(p: _Part, proj: _iso.Projection) -> tuple[float, float]:
    return proj(*p.rect.extreme("right"), p.z + p.t / 2)


def _clash(parts: list[_Part], proj: _iso.Projection, pitch: float) -> tuple[str, _Part, _Part] | None:
    """The first leader that crosses a part, or labels closer than `pitch`: (kind, a, b)."""
    dots = {p.id: _dot(p, proj) for p in parts}
    hulls = {p.id: _iso.hull(p.rect, p.z, p.top, proj) for p in parts}
    for p in parts:
        x, y = dots[p.id]
        for q in parts:
            if q is p:
                continue
            span = _iso.span_at(hulls[q.id], y)
            if span is not None and span[1] > x + DOT_GAP:
                return "leader", p, q
    ordered = sorted(parts, key=lambda p: dots[p.id][1])
    for a, b in itertools.pairwise(ordered):
        if dots[b.id][1] - dots[a.id][1] < pitch:
            return "labels", a, b
    return None


def _settle(parts: list[_Part], k: float, s: float, pitch: float) -> float:
    """Smallest gap (≥ the formula) that keeps leaders off parts and labels apart at scale s."""
    base = _base_gap(parts, k)
    gap = base
    limit = 4 * base + 400
    while True:
        _stack(parts, gap)
        clash = _clash(parts, _iso.Projection(0, 0, s), pitch)
        if clash is None:
            return gap
        kind, a, b = clash
        if a.level == b.level or gap > limit:
            what = (
                f"the leader of {a.id!r} crosses {b.id!r}"
                if kind == "leader"
                else f"the labels of {a.id!r} and {b.id!r} sit closer than {pitch:.0f}px"
            )
            raise kit.over_capacity(
                f"{what}{' on the same level' if a.level == b.level else ''}"
                f"{f' at {s:.0%} scale' if s < 1 else ''}",
                "move one of them in plan (a part further back lifts its label), split the level"
                + (", or use a larger preset or fit" if s < 1 else ""),
                pointer=f"/{BLOCK}/parts/{b.i}/rect",
            )
        gap += 4


@dataclass
class _Fit:
    s: float
    gap: float
    left: float  # object extents at origin (0, 0), scale s
    top: float
    width: float
    height: float
    col: float  # label column x relative to the origin


def _measure(page: Page, parts: list[_Part], s: float, k: float) -> _Fit:
    _, _, _, _, block_h = _type(page.ramp)
    pitch = max(36.0, float(block_h))  # label blocks may touch, never overlap
    gap = _settle(parts, k, s, pitch)
    proj = _iso.Projection(0, 0, s)
    boxes = [_iso.screen_box(p.rect, p.z, p.top, proj) for p in parts]
    dots = [_dot(p, proj) for p in parts]
    col = max(d[0] for d in dots) + DOT_GAP + LEADER + COL_GAP
    label_w = max(page.nodes[p.id].box.w for p in parts)
    left = min(b[0] for b in boxes)
    top = min(min(b[1] for b in boxes), min(d[1] for d in dots) - block_h / 2)
    bottom = max(max(b[3] for b in boxes), max(d[1] for d in dots) + block_h / 2)
    return _Fit(s, gap, left, top, col + 4 + label_w - left, bottom - top, col)


def _scale(page: Page, parts: list[_Part], k: float, area: Box, avail_h: float, fit: bool) -> _Fit:
    if fit:
        return _measure(page, parts, 1.0, k)
    last: _Fit | None = None
    for step in range(int(MAX_SCALE * 20), int(MIN_SCALE * 20) - 1, -1):
        m = _measure(page, parts, step / 20, k)
        if m.width <= area.w and m.height <= avail_h:
            return m
        last = m
    assert last is not None
    raise kit.over_capacity(
        f"the exploded object needs {last.width:.0f} × {last.height:.0f}px at {MIN_SCALE:.0%} scale; "
        f"the content area is {area.w:.0f} × {avail_h:.0f}px",
        "use a larger preset or fit, fewer levels, or a smaller gap (spread: normal)",
    )


# ---------------------------------------------------------------- painting


def _part_cells(p: _Part, proj: _iso.Projection, theme: Theme) -> list[ExtraCell]:
    shade = _iso.accent() if p.focal else _iso.neutral()
    cid = f"part-{p.id}"
    top_extra: list[ExtraCell] = []
    if p.housing:
        inner = p.rect.inset(float(p.raw.get("wall", 6)))
        floor = p.z + min(FLOOR, p.t - 4)
        top_extra += [
            stencil_cell(
                f"{cid}-cavity",
                "part-face",
                [_iso.loop(inner, p.top, proj)],
                theme,
                fill=("accent", 0.30) if p.focal else ("ink", 0.15),
            ),
            stencil_cell(
                f"{cid}-floor", "part-face", [_iso.loop(inner, floor, proj)], theme, fill=shade.left
            ),
            stencil_cell(
                f"{cid}-rim", "part-face", [_iso.band(p.rect, inner, p.top, proj)], theme, fill=shade.top
            ),
            _iso.outline_cell(f"{cid}-lip", "detail", [inner], p.top, proj, theme, shade.inner),
        ]
    insets = [_iso.Rect.of(i["rect"], float(i.get("r", 0))) for i in p.raw.get("insets", [])]
    if insets:
        top_extra.append(
            _iso.outline_cell(
                f"{cid}-insets",
                "detail",
                insets,
                p.top,
                proj,
                theme,
                shade.inner,
            )
        )
    user = _iso.declared(p.rect, p.z, p.t, proj)
    user["dd-part"] = p.id
    return _iso.prism(cid, "part", p.rect, p.z, p.top, proj, theme, shade, user=user, top_extra=top_extra)


def _label_html(theme: Theme, p: dict[str, Any], ramp: dict[str, Any], focal: bool) -> str:
    name_px, sub_px, name_h, sub_h, _ = _type(ramp)
    name = (
        f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{name_px}px;'
        f'line-height:{name_h}px;color:{theme.c("ink")}">{kit.esc(p["label"])}</div>'
    )
    if not p.get("sublabel"):
        return name
    sub = (
        f'<div style="font-family:{theme.font("mono")};font-size:{sub_px}px;letter-spacing:0.08em;'
        f'line-height:{sub_h}px;color:{theme.c("accent" if focal else "muted")}">'
        f"{kit.esc(p['sublabel'])}</div>"
    )
    return name + sub


def _keys(theme: Theme, block: dict[str, Any], parts: list[_Part]) -> list[LegendEntry]:
    if not any(p.focal for p in parts):
        return []
    swatch = kit.box_style(theme, fill=("accent", 0.10), stroke="accent", stroke_width=1.2, radius=0)
    return [LegendEntry("focal", str(block.get("focalKey", "Focal part")), [LegendSwatch(swatch, 20, 8)])]


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    parts = _parts(spec)
    k = SPREAD[str(block.get("spread", "normal"))]
    keys = _keys(theme, block, parts)
    note = str(block.get("note", ""))
    caption = 44 if note and not keys else 0  # no key strip: the note becomes a caption
    avail_h = area.bottom - area.y - caption
    m = _scale(page, parts, k, area, avail_h, fit)
    _stack(parts, m.gap)

    x_start = area.x if fit else area.x + (area.w - m.width) / 2
    y_start = area.y if fit else area.y + (avail_h - m.height) / 2
    proj = _iso.Projection(round(x_start - m.left), round(y_start - m.top), m.s)
    col_x = kit.ceil4(proj.ox + m.col)

    # Trace lines: straight up through the bottom part's left and right extremes.
    levels = _levels(parts)
    if len(levels) > 1:
        base = max(levels[0], key=lambda p: p.rect.w * p.rect.d)
        z_top = levels[-1][0].z
        for side in ("left", "right"):
            x, y = base.rect.extreme(side)
            a, b = proj(x, y, base.top), proj(x, y, z_top)
            page.extras.append(
                ExtraCell(
                    f"trace-{side}",
                    "trace",
                    Box(a[0], b[1], 1, a[1] - b[1]),
                    style=kit.polyline_style(theme, ("ink", 0.30), 0.8, dashed="4 3"),
                    points=[a, b],
                    z="back",
                    mark=True,
                )
            )

    # Parts: bottom level first; inside a level, back to front.
    for level in levels:
        order = _iso.paint_order([(p.rect, p.z, p.top) for p in level], proj)
        for i in order:
            page.extras.extend(_part_cells(level[i], proj, theme))

    _, _, _, _, block_h = _type(ramp)
    lowest = 0.0
    for p in parts:
        dx, dy = _dot(p, proj)
        pn = page.nodes[p.id]
        pn.box = Box(col_x, kit.round4(dy - block_h / 2), pn.box.w, pn.box.h)
        lowest = max(lowest, pn.box.bottom)
        pn.style = kit.text_style(theme, family="sans", size=_type(ramp)[0], color="ink", align="left")
        pn.label = _label_html(theme, p.raw, ramp, p.focal)
        colour: kit.Colour = "accent" if p.focal else ("ink", 0.40)
        page.extras.append(
            ExtraCell(
                f"leader-{p.id}",
                "leader",
                Box(dx + DOT_GAP, dy, col_x - COL_GAP - dx - DOT_GAP, 1),
                style=kit.polyline_style(theme, colour, 0.8),
                points=[(dx + DOT_GAP, dy), (col_x - COL_GAP, dy)],
                mark=True,
            )
        )
        page.extras.append(
            ExtraCell(
                f"dot-{p.id}",
                "leader-dot",
                Box(dx - 2, dy - 2, 4, 4),
                style=kit.ellipse_style(theme, fill="accent" if p.focal else "ink", stroke="none"),
                mark=True,
            )
        )

    bottom = max(lowest, proj.oy + m.top + m.height)
    if note and not keys:
        nw = kit.ceil4(kit.width(note, 13, "serif") + 16)
        page.extras.append(
            ExtraCell(
                "note",
                "note",
                Box(area.x, kit.ceil4(bottom + 24), nw, 20),
                label=note,
                style=kit.text_style(
                    theme, family="callout", size=13, color="muted", italic=True, align="left"
                ),
            )
        )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    parts = [
        c for c in page.cells.values() if c.attrs.get("dd-role") == "part" and c.attrs.get("dd-deco") != "1"
    ]
    focal = [c for c in parts if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(Finding("LR-Y-exploded-001", f"{len(focal)} focal parts; at most one", cell=focal[1].id))
    out += _iso.reproject(page, "LR-Y-exploded-007", "part")
    return out
