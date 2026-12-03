"""Axonometric plan: one floor or site seen from above at an angle (PRD §12.4 #50,
type-axonometric-plan.md).

Spec block `axonometricPlan`: a plate, rooms (named floor areas), walls, boxes (furniture, racks,
trees, buildings) and flat marks (roads, paths, floor tints). Nodes are the tags: one per room and
one per named building, so callouts and the accent budget work. Everything else is decoration in
the 2:1 dimetric projection (`_iso`): the plate, then flat marks, then every box in topological
back-to-front order (a plain x + y sort draws long walls over the furniture in front of them),
then the tags (nodes paint after every decoration cell behind them, so walls never cut a tag).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendEntry, LegendSwatch, Page, PNode
from ddraw.layout import kit
from ddraw.layout.stencil import Path, stencil_cell
from ddraw.layout.types import _iso
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "axonometricPlan"
SLUG = "axonometric-plan"
WALL_T = 6  # wall thickness (model units)
WALL_H = 22  # walls are cut at desk height so no wall hides a room
PLATE_T = {"floor": 6.0, "site": 8.0}
PLATE_R = {"floor": 0.0, "site": 8.0}
HEIGHT = {"furniture": 10.0, "rack": 42.0, "tree": 16.0, "building": 40.0}
TRUNK_H = 8.0
SHELF, UPRIGHT = 14.0, 30.0  # rack shelf line pitch (height) and upright pitch (length)
MIN_SCALE = 0.5
MAX_SCALE = 1.5  # non-fit presets scale the whole figure (never the text) to fill the area
TAG_CLEAR = 4  # px between tags


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


@dataclass
class _Box:
    i: int  # index in its list
    src: str  # "walls" | "boxes"
    kind: str
    rect: _iso.Rect
    h: float
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def pointer(self) -> str:
        return f"/{BLOCK}/{self.src}/{self.i}"


def _plate(block: dict[str, Any]) -> tuple[_iso.Rect, float, str]:
    plate = block["plate"]
    kind = str(plate.get("kind", "floor"))
    w, d = plate["size"]
    return _iso.Rect.of([0, 0, w, d], PLATE_R[kind]), PLATE_T[kind], kind


def _boxes(block: dict[str, Any]) -> list[_Box]:
    out = [_Box(i, "walls", "wall", _iso.Rect.of(w), WALL_H) for i, w in enumerate(block.get("walls", []))]
    for i, b in enumerate(block.get("boxes", [])):
        kind = str(b.get("kind", "furniture"))
        r = float(b.get("r", 0))
        rect = _iso.Rect.of(b["rect"], r)
        if kind == "tree":
            rect = _iso.Rect.of(b["rect"], min(rect.w, rect.d) / 2)
        out.append(_Box(i, "boxes", kind, rect, float(b.get("h", HEIGHT[kind])), b))
    return out


def _tagged_boxes(block: dict[str, Any]) -> list[dict[str, Any]]:
    return [b for b in block.get("boxes", []) if b.get("label")]


def prepare(spec: Spec) -> None:
    block = _block(spec)
    nodes = [
        Node(
            id=r["id"],
            label=r["label"],
            sublabel=r.get("sublabel", ""),
            role="room",
            focal=bool(r.get("focal", False)),
        )
        for r in block.get("rooms", [])
    ]
    nodes += [
        Node(
            id=b.get("id", f"building-{i + 1}"),
            label=b["label"],
            sublabel=b.get("sublabel", ""),
            role="building",
            focal=bool(b.get("focal", False)),
        )
        for i, b in enumerate(_tagged_boxes(block))
    ]
    for i, n in enumerate(nodes):
        n.index = i
    spec.nodes = nodes


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    block = _block(spec)
    plate, _, _ = _plate(block)
    rooms: list[dict[str, Any]] = block.get("rooms", [])
    raw_boxes: list[dict[str, Any]] = block.get("boxes", [])
    focal = [f"/{BLOCK}/rooms/{i}" for i, r in enumerate(rooms) if r.get("focal")]
    focal += [f"/{BLOCK}/boxes/{i}" for i, b in enumerate(raw_boxes) if b.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-axonometric-plan-001",
                f"{len(focal)} focal rooms or buildings; one wears the accent",
                pointer=f"{focal[1]}/focal",
                fix="keep focal: true on the one room or building under discussion",
            )
        )
    things: list[tuple[str, _iso.Rect]] = [
        (f"/{BLOCK}/rooms/{i}/rect", _iso.Rect.of(r["rect"])) for i, r in enumerate(rooms)
    ]
    things += [
        (f"/{BLOCK}/marks/{i}/rect", _iso.Rect.of(m["rect"])) for i, m in enumerate(block.get("marks", []))
    ]
    boxes = _boxes(block)
    things += [(f"{b.pointer}{'/rect' if b.src == 'boxes' else ''}", b.rect) for b in boxes]
    for ptr, rect in things:
        if rect.w <= 0 or rect.d <= 0:
            out.append(
                Finding(
                    "LR-Y-axonometric-plan-002",
                    "a rect needs x1 > x0 and y1 > y0",
                    pointer=ptr,
                    fix="write rects as [x0, y0, x1, y1]",
                )
            )
        elif not plate.contains(rect):
            out.append(
                Finding(
                    "LR-Y-axonometric-plan-002",
                    "extends past the plate edge; everything stands on the plate",
                    pointer=ptr,
                    fix=f"keep it inside 0…{plate.x1:g} × 0…{plate.y1:g} or enlarge the plate",
                )
            )
    for a_i, a in enumerate(boxes):
        for b in boxes[a_i + 1 :]:
            if a.rect.overlaps(b.rect):
                out.append(
                    Finding(
                        "LR-Y-axonometric-plan-003",
                        f"{a.kind} {a.pointer} and {b.kind} {b.pointer} overlap on the plate",
                        pointer=b.pointer,
                        fix="run one wall through a junction and stop the other at its face; "
                        "move furniture apart",
                    )
                )
    for i, r in enumerate(rooms):
        if "tagAt" in r and not _iso.Rect.of(r["rect"]).has(*r["tagAt"]):
            out.append(
                Finding(
                    "LR-Y-axonometric-plan-004",
                    f"the tag of room {r['id']!r} is outside the room",
                    pointer=f"/{BLOCK}/rooms/{i}/tagAt",
                    fix="put tagAt on open floor inside the room's rect",
                )
            )
    for key in ("nodes", "edges", "zones"):
        if spec.raw.get(key):
            out.append(
                Finding(
                    "LR-Y-axonometric-plan-005",
                    f"an axonometric plan draws from axonometricPlan; {key} is not used",
                    pointer=f"/{key}",
                    fix=f"remove {key}",
                )
            )
    for b in boxes:
        if b.kind == "wall" and WALL_T not in (b.rect.w, b.rect.d):
            out.append(
                Finding(
                    "LR-Y-axonometric-plan-006",
                    f"wall is {min(b.rect.w, b.rect.d):g} units thick; walls are {WALL_T}",
                    pointer=b.pointer,
                    severity="warn",
                    fix=f"make the short side of the wall {WALL_T} units",
                )
            )
    for i, rb in enumerate(raw_boxes):
        named = bool(rb.get("label")) or bool(rb.get("id")) or bool(rb.get("focal"))
        if named and (rb.get("kind") != "building" or not rb.get("id") or not rb.get("label")):
            out.append(
                Finding(
                    "LR-Y-axonometric-plan-008",
                    "only buildings carry a tag, and a tagged building needs both id and label",
                    pointer=f"/{BLOCK}/boxes/{i}",
                    fix="give the building an id and a label; drop id / label / focal from other boxes",
                )
            )
    budget = registry.type_budget(SLUG, spec.detail)
    tags = len(rooms) + len(_tagged_boxes(block))
    if tags > budget.get("tags", 8):
        out.append(
            Finding(
                "LR-Y-axonometric-plan-009",
                f"{tags} tags; at most {budget.get('tags', 8)}",
                pointer=f"/{BLOCK}/rooms",
                fix="merge rooms or split the floor into two figures",
            )
        )
    if len(boxes) > budget.get("boxes", 40):
        out.append(
            Finding(
                "LR-Y-axonometric-plan-009",
                f"{len(boxes)} walls and boxes; at most {budget.get('boxes', 40)}",
                pointer=f"/{BLOCK}/boxes",
                fix="drop furniture that does not carry the story, or split the plan",
            )
        )
    return out


# ---------------------------------------------------------------- sizing


def _type(ramp: dict[str, Any]) -> tuple[int, int, int, int, int]:
    """(name px, sublabel px, name line, sublabel line, tag height)."""
    name_px, sub_px = int(ramp["node"]), int(ramp["sublabel"])
    name_h, sub_h = math.ceil(name_px * 1.25), math.ceil(sub_px * 1.4)
    return name_px, sub_px, name_h, sub_h, max(32, kit.ceil4(name_h + sub_h + 6))


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    name_px, sub_px, _, _, tag_h = _type(ramp)
    out: dict[str, PNode] = {}
    for n in spec.nodes:
        w = max(kit.width(n.label, name_px, "sans") * 1.06, kit.width(n.sublabel, sub_px, "mono", 0.08))
        out[n.id] = PNode(
            node=n,
            box=Box(0, 0, kit.ceil4(w + 24), tag_h if n.sublabel else tag_h - 8),
            treatment="focal" if n.focal else n.role,
        )
    return out


def legend_items(page: Page) -> Legend:
    """The focal room / building key and the note. Without a focal tag there is no key, and the
    layout shows the note as a caption under the drawing instead (so it is not repeated here)."""
    block = _block(page.spec)
    keys = _keys(kit.theme_of(page), block)
    return Legend(keys, str(block.get("note", "")) if keys else "")


# ---------------------------------------------------------------- tags


@dataclass
class _Tag:
    id: str
    home: _iso.Rect | None  # the room (open floor to move to), None for a building roof
    at: tuple[float, float]
    z: float


def _tags(block: dict[str, Any], top: float) -> list[_Tag]:
    out = []
    for r in block.get("rooms", []):
        room = _iso.Rect.of(r["rect"])
        at = tuple(r["tagAt"]) if "tagAt" in r else room.centre
        out.append(_Tag(r["id"], room, (float(at[0]), float(at[1])), top))
    for i, b in enumerate(_tagged_boxes(block)):
        rect = _iso.Rect.of(b["rect"])
        h = float(b.get("h", HEIGHT["building"]))
        out.append(_Tag(b.get("id", f"building-{i + 1}"), None, rect.centre, top + h))
    return out


def _tag_box(page: Page, tag: _Tag, at: tuple[float, float], proj: _iso.Projection) -> Box:
    pn = page.nodes[tag.id]
    cx, cy = proj(at[0], at[1], tag.z)
    return Box(kit.round4(cx - pn.box.w / 2), kit.round4(cy - pn.box.h / 2), pn.box.w, pn.box.h)


def _candidates(tag: _Tag) -> list[tuple[float, float]]:
    """The preferred point, then open floor inside the room, nearest first."""
    if tag.home is None:
        return [tag.at]
    room = tag.home.inset(min(8.0, tag.home.w / 4, tag.home.d / 4))
    nx, ny = 6, 6
    pts = [
        (room.x0 + room.w * i / nx, room.y0 + room.d * j / ny) for i in range(nx + 1) for j in range(ny + 1)
    ]
    pts.sort(key=lambda p: ((p[0] - tag.at[0]) ** 2 + (p[1] - tag.at[1]) ** 2, p))
    return [tag.at, *pts]


def _place_tags(page: Page, tags: list[_Tag], proj: _iso.Projection) -> dict[str, Box] | str:
    """Tag boxes that never overlap, or the id of the first tag with no free spot."""
    placed: dict[str, Box] = {}
    for tag in tags:
        for at in _candidates(tag):
            b = _tag_box(page, tag, at, proj)
            if not any(
                b.inflate(TAG_CLEAR / 2).intersects(o.inflate(TAG_CLEAR / 2)) for o in placed.values()
            ):
                placed[tag.id] = b
                break
        else:
            return tag.id
    return placed


# ---------------------------------------------------------------- painting


def _shade(kind: str, focal: bool) -> _iso.Shade:
    if focal:
        return _iso.accent()
    if kind == "tree":
        return _iso.Shade("ruleSolid", ("ink", 0.30), ("ink", 0.40), "ink", ("ink", 0.55))
    return _iso.neutral()


def _rack_lines(rect: _iso.Rect, z0: float, z1: float, proj: _iso.Projection) -> list[Path]:
    paths: list[Path] = []
    zz = z0 + SHELF
    while zz < z1 - 2:
        paths.append(
            Path()
            .move(*proj(rect.x0, rect.y1, zz))
            .line(*proj(rect.x1, rect.y1, zz))
            .line(*proj(rect.x1, rect.y0, zz))
        )
        zz += SHELF
    x = rect.x0 + UPRIGHT
    while x < rect.x1 - 2:
        paths.append(Path().move(*proj(x, rect.y1, z0)).line(*proj(x, rect.y1, z1)))
        x += UPRIGHT
    y = rect.y1 - UPRIGHT
    while y > rect.y0 + 2:
        paths.append(Path().move(*proj(rect.x1, y, z0)).line(*proj(rect.x1, y, z1)))
        y -= UPRIGHT
    return paths


def _box_cells(b: _Box, z0: float, proj: _iso.Projection, theme: Theme) -> list[ExtraCell]:
    focal = bool(b.raw.get("focal"))
    shade = _shade(b.kind, focal)
    cid = f"{b.src[:-1]}-{b.i + 1}"
    cells: list[ExtraCell] = []
    if b.kind == "tree":
        trunk_w = max(2.0, min(b.rect.w, b.rect.d) / 5)
        cx, cy = b.rect.centre
        trunk = _iso.Rect(cx - trunk_w / 2, cy - trunk_w / 2, cx + trunk_w / 2, cy + trunk_w / 2)
        tu = {**_iso.declared(trunk, z0, TRUNK_H, proj), "dd-kind": "trunk"}
        cells += _iso.prism(
            f"{cid}-trunk", "tree", trunk, z0, z0 + TRUNK_H, proj, theme, _iso.neutral(), user=tu
        )
        z0 += TRUNK_H
    top_extra: list[ExtraCell] = []
    if b.kind == "furniture" and min(b.rect.w, b.rect.d) >= 16:
        top_extra.append(
            _iso.outline_cell(f"{cid}-inset", "detail", [b.rect.inset(3)], z0 + b.h, proj, theme, shade.inner)
        )
    user = _iso.declared(b.rect, z0, b.h, proj)
    user["dd-kind"] = b.kind
    cells += _iso.prism(cid, b.kind, b.rect, z0, z0 + b.h, proj, theme, shade, user=user, top_extra=top_extra)
    if b.kind == "rack":
        cells.append(
            stencil_cell(
                f"{cid}-shelves",
                "detail",
                _rack_lines(b.rect, z0, z0 + b.h, proj),
                theme,
                fill="none",
                stroke=shade.inner,
                stroke_width=0.8,
            )
        )
    return cells


def _flat(
    cid: str, role: str, rect: _iso.Rect, z: float, proj: _iso.Projection, theme: Theme, fill: kit.Colour
) -> ExtraCell:
    return stencil_cell(cid, role, [_iso.loop(rect, z, proj)], theme, fill=fill)


def _keys(theme: Theme, block: dict[str, Any]) -> list[LegendEntry]:
    rooms = block.get("rooms", [])
    if any(r.get("focal") for r in rooms):
        label = "Focal room"
    elif any(b.get("focal") for b in block.get("boxes", [])):
        label = "Focal building"
    else:
        return []
    swatch = kit.box_style(theme, fill=("accent", 0.10), stroke="accent", stroke_width=1.0, radius=0)
    return [LegendEntry("focal", str(block.get("focalKey", label)), [LegendSwatch(swatch, 20, 8)])]


@dataclass
class _Fit:
    s: float
    tags: dict[str, Box]  # at origin (0, 0)
    left: float
    top: float
    width: float
    height: float


def _measure(page: Page, block: dict[str, Any], s: float) -> _Fit | str:
    plate, t, _ = _plate(block)
    proj = _iso.Projection(0, 0, s)
    tallest = max((b.h + (TRUNK_H if b.kind == "tree" else 0) for b in _boxes(block)), default=0.0)
    lf, tp, r, _ = _iso.screen_box(plate, 0, t + tallest, proj)
    bt = _iso.screen_box(plate, 0, t, proj)[3]
    placed = _place_tags(page, _tags(block, t), proj)
    if isinstance(placed, str):
        return placed
    for b in placed.values():
        lf, tp, r, bt = min(lf, b.x), min(tp, b.y), max(r, b.right), max(bt, b.bottom)
    return _Fit(s, placed, lf, tp, r - lf, bt - tp)


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec = page.spec
    block = _block(spec)
    keys = _keys(theme, block)
    note = str(block.get("note", ""))
    caption = 44 if note and not keys else 0  # no key strip: the note becomes a caption
    avail_h = area.bottom - area.y - caption

    m: _Fit | str = "no scale"
    scales = [1.0] if fit else [step / 20 for step in range(int(MAX_SCALE * 20), int(MIN_SCALE * 20) - 1, -1)]
    for s in scales:
        m = _measure(page, block, s)
        if isinstance(m, _Fit) and (fit or (m.width <= area.w and m.height <= avail_h)):
            break
    if isinstance(m, str):
        raise kit.over_capacity(
            f"the tag of {m!r} has no open floor that clears the other tags",
            "set tagAt on open floor, shorten the sublabel, or use a larger preset",
            pointer=f"/{BLOCK}/rooms",
        )
    if not fit and (m.width > area.w or m.height > avail_h):
        raise kit.over_capacity(
            f"the plan needs {m.width:.0f} × {m.height:.0f}px at {m.s:.0%} scale; "
            f"the content area is {area.w:.0f} × {avail_h:.0f}px",
            "use a larger preset or fit, or a smaller plate",
            pointer=f"/{BLOCK}/plate",
        )

    x_start = area.x if fit else area.x + (area.w - m.width) / 2
    y_start = area.y if fit else area.y + (avail_h - m.height) / 2
    dx, dy = kit.round4(x_start - m.left), kit.round4(y_start - m.top)
    proj = _iso.Projection(dx, dy, m.s)
    plate, t, _ = _plate(block)

    # Plate, flat marks, the focal room's floor tint, then every box back to front.
    user = _iso.declared(plate, 0, t, proj)
    user["dd-kind"] = "plate"
    page.extras += _iso.prism("plate", "plate", plate, 0, t, proj, theme, _iso.neutral(), user=user)
    for i, mk in enumerate(block.get("marks", [])):
        rect = _iso.Rect.of(mk["rect"], float(mk.get("r", 0)))
        mkind = str(mk.get("kind", "tint"))
        page.extras.append(
            _flat(f"mark-{i + 1}", mkind, rect, t, proj, theme, ("ink", 0.10 if mkind == "road" else 0.05))
        )
        if mkind == "road":
            cx, cy = rect.centre
            ends = [(rect.x0, cy), (rect.x1, cy)] if rect.w >= rect.d else [(cx, rect.y0), (cx, rect.y1)]
            pts = [proj(*p, t) for p in ends]
            page.extras.append(
                ExtraCell(
                    f"mark-{i + 1}-centre",
                    "road-line",
                    Box(min(p[0] for p in pts), min(p[1] for p in pts), 1, 1),
                    style=kit.polyline_style(theme, ("ink", 0.25), 0.8, dashed="6 5"),
                    points=pts,
                    z="back",
                    mark=True,
                )
            )
    for i, r in enumerate(block.get("rooms", [])):
        if r.get("focal"):
            page.extras.append(
                _flat(
                    f"room-{i + 1}-floor",
                    "room-floor",
                    _iso.Rect.of(r["rect"]),
                    t,
                    proj,
                    theme,
                    ("accent", 0.10),
                )
            )
    boxes = _boxes(block)
    for i in _iso.paint_order([(b.rect, t, t + b.h) for b in boxes], proj):
        page.extras += _box_cells(boxes[i], t, proj, theme)

    # Tags (nodes): paint after every box.
    name_px, sub_px, name_h, sub_h, _ = _type(page.ramp)
    for nid, b in m.tags.items():
        pn = page.nodes[nid]
        pn.box = b.moved(dx, dy)
        focal = pn.node.focal
        pn.style = kit.box_style(
            theme,
            fill="nodeFill",
            stroke="accent" if focal else "rule",
            stroke_width=1.0,
            radius=2,
            extra=[("align", "center"), ("verticalAlign", "middle"), ("spacing", "0")],
        )
        colour = theme.c("accent" if focal else "ink")
        label = (
            f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{name_px}px;'
            f'line-height:{name_h}px;color:{colour}">{kit.esc(pn.node.label)}</div>'
        )
        if pn.node.sublabel:
            label += (
                f'<div style="font-family:{theme.font("mono")};font-size:{sub_px}px;letter-spacing:0.08em;'
                f'line-height:{sub_h}px;color:{theme.c("accent" if focal else "muted")}">'
                f"{kit.esc(pn.node.sublabel)}</div>"
            )
        pn.label = label

    bottom = dy + m.top + m.height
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
    tags = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-role") in ("room", "building") and c.attrs.get("dd-deco") != "1"
    ]
    focal = [c for c in tags if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-axonometric-plan-001", f"{len(focal)} focal rooms or buildings; one", cell=focal[1].id
            )
        )
    out += _iso.reproject(page, "LR-Y-axonometric-plan-007", "box")
    return out
