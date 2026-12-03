"""Shared pieces of the platform-landscape types: it-state, high-level, dp-integration.

Private to those three modules (and architecture-delta's card label). Cards are the semantic nodes
(name + mono sublabel, optional role badge or vendor icon); bars are full-width strips; tints map
the upstream semantic hex palette onto the theme's series colours so LR-T001 stays green.
"""

from __future__ import annotations

from typing import Any

from ddraw.emit import styles
from ddraw.ir import Box, ExtraCell, Page, PEdge, Port
from ddraw.layout import kit, sizing
from ddraw.route import router
from ddraw.theme import color
from ddraw.theme.model import Theme

# Upstream semantic tints (olive #7a8c47, slate-blue #5a7d9a, warm yellow #c9a23a, rust-red #b85450,
# warm-brown #8c6d3f) → the nearest theme series colour.
TINTS = {"olive": 0, "slate": 1, "ochre": 2, "rust": 3, "plum": 4}
TINT_NAMES = list(TINTS)
PAD_X = 16


def tint_hex(theme: Theme, tint: str, alpha: float | None = None) -> str:
    """A series colour composited over paper (alpha at a 0.05 step keeps LR-T001 green)."""
    return color.composite(theme.series(TINTS[tint]), theme.solid("paper"), alpha)


def card_need(ramp: dict[str, Any], name: str, subs: list[str], *, icon: bool = False) -> float:
    """Width a card needs for its name and sublabel lines (never shrink text)."""
    need = max(
        [kit.width(name, int(ramp["node"]), "sans")]
        + [kit.width(s, int(ramp["sublabel"]), "mono") for s in subs]
    )
    return need + 2 * PAD_X + (sizing.ICON_ROOM if icon else 0)


def card_style(
    theme: Theme,
    kind: str,
    *,
    tint: str = "",
    align: str = "center",
    icon: bool = False,
    tag: bool = False,
    stroke_width: float | None = None,
    radius: int | None = None,
) -> str:
    """kind: standard | focal | external | source | bar | muted-bar."""
    fills: dict[str, tuple[kit.Colour, kit.Colour, float, str]] = {
        "standard": ("nodeFill", "ink", 1.0, ""),
        "focal": (("accent", 0.08), "accent", 1.2, ""),
        "external": ("nodeFill", "muted", 1.0, "4 3"),
        "store": (("ink", 0.05), "muted", 1.0, ""),
        "source": (("muted", 0.05), "soft", 1.0, ""),
        "bar": (("ink", 0.05), ("ink", 0.30), 0.8, ""),
        "quiet": ("nodeFill", ("ink", 0.30), 1.0, ""),
    }
    fill, stroke, width, dash = fills[kind]
    if tint and kind != "focal":
        fill, stroke = tint_hex(theme, tint, 0.05), tint_hex(theme, tint, 0.45)
    extra: list[tuple[str, str]] = [
        ("align", "left" if icon else align),
        ("verticalAlign", "middle"),
        ("spacing", "4"),
        ("spacingLeft", str(sizing.ICON_TEXT_X - 4 if icon else (PAD_X - 4 if align == "left" else 4))),
        ("fontColor", theme.c("ink")),
    ]
    if tag and not icon:
        extra.append(("spacingTop", "12"))
    return kit.box_style(
        theme,
        fill=fill,
        stroke=stroke,
        stroke_width=width if stroke_width is None else stroke_width,
        radius=radius,
        dashed=dash,
        extra=extra,
    )


def card_label(
    theme: Theme,
    ramp: dict[str, Any],
    name: str,
    subs: list[str],
    *,
    name_colour: str = "",
    sub_colours: list[str] | None = None,
    name_px: int | None = None,
) -> str:
    """HTML: sans 600 name over mono sublabel lines (escaped)."""
    px = name_px or int(ramp["node"])
    sp = int(ramp["sublabel"])
    nc = name_colour or theme.c("ink")
    out = (
        f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{px}px;'
        f'line-height:1.3;color:{nc}">{kit.esc(name)}</div>'
    )
    cols = sub_colours or []
    for i, s in enumerate(subs):
        c = cols[i] if i < len(cols) and cols[i] else theme.c("muted")
        top = 4 if i == 0 else 0
        out += (
            f'<div style="font-family:{theme.font("mono")};font-size:{sp}px;line-height:1.5;'
            f'margin-top:{top}px;color:{c}">{kit.esc(s)}</div>'
        )
    return out


def card_height(ramp: dict[str, Any], lines: int, *, tag: bool = False, floor: int = 48) -> int:
    """Height for a name plus `lines` sublabel lines, on the 4px grid."""
    text = kit.ceil4(int(ramp["node"]) * 1.3) + (
        4 + kit.ceil4(int(ramp["sublabel"]) * 1.5 * lines) if lines else 0
    )
    return max(floor, kit.ceil4(text + 24 + (12 if tag else 0)))


EDGE_STYLE: dict[str, str] = {
    # upstream style → ddraw edge kind
    "neutral": "default",
    "secondary": "default",
    "link": "link",
    "federated": "link",
    "accent": "accent",
    "primary": "accent",
    "trigger": "async",
    "query": "return",
}


def dress_edge(pe: PEdge, theme: Theme, *, dashed: bool = False) -> None:
    """Label colour follows the stroke; `dashed` adds the upstream 4,3 dash."""
    colour = {"link": "link", "accent": "accent"}.get(pe.edge.kind)
    if colour:
        pe.style_overrides.append(("fontColor", theme.c(colour)))
    if dashed and pe.edge.kind in ("default", "link", "accent"):
        pe.style_overrides += [("dashed", "1"), ("dashPattern", "4 3")]
    if pe.edge.kind == "async":
        pe.style_overrides += [("dashPattern", "4 3"), ("endSize", "5")]


def drop(pe: PEdge, page: Page) -> bool:
    """A straight vertical line from the bottom (or top) of the source at the target's centre x
    (orchestration triggers out of a bar). False (nothing set) when another box is in the way or the
    target is not under (over) the source."""
    a, b = page.nodes[pe.edge.src].box, page.nodes[pe.edge.dst].box
    x = b.cx
    down = b.y >= a.bottom
    if not (a.x + 8 <= x <= a.right - 8) or not (down or b.bottom <= a.y):
        return False
    y1, y2 = (a.bottom, b.y) if down else (a.y, b.bottom)
    others = [pn.box for pn in page.nodes.values() if pn.box is not a and pn.box is not b]
    if any(router.seg_hits_box(x, y1, x, y2, o.inflate(router.CLEAR)) for o in others):
        return False
    pe.src_port = Port("bottom" if down else "top", x, y1, round((x - a.x) / a.w, 4), 1.0 if down else 0.0)
    pe.dst_port = Port("top" if down else "bottom", x, y2, 0.5, 0.0 if down else 1.0)
    pe.path = [(x, y1), (x, y2)]
    return True


def fan_in(edges: list[PEdge], page: Page, *, gap: float = 20, step: float = 16) -> None:
    """Edges from sources on the left into one target: ports spread down the target's left side in
    source order, one trunk each close to the target (mirror of `fan_out`), so each label sits on
    the long first run out of its source."""
    if not edges:
        return
    dst = page.nodes[edges[0].edge.dst].box
    edges = sorted(edges, key=lambda pe: (page.nodes[pe.edge.src].box.cy, pe.edge.index))
    n = len(edges)
    ports = [round(dst.y + dst.h * (k + 1) / (n + 1)) for k in range(n)]
    down = [k for k in range(n) if page.nodes[edges[k].edge.src].box.cy < ports[k]]
    up = [k for k in reversed(range(n)) if page.nodes[edges[k].edge.src].box.cy > ports[k]]
    trunk: dict[int, float] = {}
    for group in (down, up):
        for i, k in enumerate(group):
            trunk[k] = dst.x - gap - i * step
    for k, pe in enumerate(edges):
        src = page.nodes[pe.edge.src].box
        y, sy = ports[k], round(src.cy)
        pe.src_port = Port("right", src.right, sy, 1.0, round((sy - src.y) / src.h, 4))
        pe.dst_port = Port("left", dst.x, y, 0.0, round((y - dst.y) / dst.h, 4))
        if k in trunk:
            x = trunk[k]
            pe.path = [(src.right, sy), (x, sy), (x, y), (dst.x, y)]
        else:
            pe.path = [(src.right, sy), (dst.x, sy)]


def fan_out(edges: list[PEdge], page: Page, *, gap: float = 24, step: float = 16) -> None:
    """One source's edges to targets on its right: ports spread down the source's right side in
    target order, one trunk each (upward edges step right with their order, downward edges step
    right against it, so no two cross), entering each target's left side at its centre."""
    if not edges:
        return
    src = page.nodes[edges[0].edge.src].box
    edges = sorted(edges, key=lambda pe: (page.nodes[pe.edge.dst].box.cy, pe.edge.index))
    n = len(edges)
    ports = [round(src.y + src.h * (k + 1) / (n + 1)) for k in range(n)]
    up = [k for k in range(n) if page.nodes[edges[k].edge.dst].box.cy < ports[k]]
    down = [k for k in reversed(range(n)) if page.nodes[edges[k].edge.dst].box.cy > ports[k]]
    trunk: dict[int, float] = {}
    for group in (up, down):
        for i, k in enumerate(group):
            trunk[k] = src.right + gap + i * step
    for k, pe in enumerate(edges):
        dst = page.nodes[pe.edge.dst].box
        y, ty = ports[k], round(dst.cy)
        pe.src_port = Port("right", src.right, y, 1.0, round((y - src.y) / src.h, 4))
        pe.dst_port = Port("left", dst.x, ty, 0.0, round((ty - dst.y) / dst.h, 4))
        if k in trunk:
            x = trunk[k]
            pe.path = [(src.right, y), (x, y), (x, ty), (dst.x, ty)]
        else:
            pe.path = [(src.right, y), (dst.x, y)]


def finish_routing(page: Page, fixed: list[PEdge]) -> None:
    """Route every edge not in `fixed` (whose ports and paths the module set) with the orthogonal
    router, then place labels on all paths."""
    page.prerouted = True
    rest = [pe for pe in page.edges if pe not in fixed]
    if rest:
        router.route(rest, page.nodes, page.frame.inflate(-8), page.direction, page.ramp)
    router.place_labels(page.edges, page.nodes, page.ramp)


def bar_cell(
    page: Page,
    cid: str,
    role: str,
    box: Box,
    name: str,
    sub: str,
    *,
    tint: str = "",
    align: str = "left",
    user: dict[str, str] | None = None,
) -> ExtraCell:
    """A decoration strip (footer / cross-cutting bar) with name and sublabel."""
    theme = kit.theme_of(page)
    name_c = tint_hex(theme, tint) if tint else theme.c("ink")
    return ExtraCell(
        cid,
        role,
        box,
        label=card_label(theme, page.ramp, name, [sub] if sub else [], name_colour=name_c),
        html=True,
        style=card_style(theme, "bar", tint=tint, align=align),
        z="back",
        user=user or {},
    )


def eyebrow_style(theme: Theme, colour: kit.Colour = "soft", align: str = "left") -> str:
    return kit.text_style(theme, family="mono", size=8, color=colour, align=align)


def tag_style(theme: Theme, treatment: str) -> str:
    return styles.tag_style(theme, treatment)
