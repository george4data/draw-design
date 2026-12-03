"""2:1 dimetric projection and shaded prisms for the spatial types (exploded, axonometric-plan).

PRD §11.2 (projection grammar), §12.3 S3, ADR 0008. World x runs right and down, y runs left and
down, z runs up; one function places every point:

    iso(x, y, z) = (ox + s·(x − y), oy + s·((x + y) / 2 − z))

A footprint is a rounded rectangle (`Rect`, corner radius r; r = 0 is a box, r = w/2 = d/2 a
cylinder). A model circle of radius r projects to an axis-aligned ellipse (rx = r√2, ry = r/√2),
and Bézier curves are affine-invariant, so each corner is built as two 45° cubic arcs in model
space and projected point by point: the screen extremes (top, right, bottom, left) are exactly the
arc mid-points. A prism is painted as S3 stencil cells: top, left (lit) and right (shade) faces,
then a silhouette (ink 1.2) and the inner edges (top-front rim and front corner, ink 0.55).
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Sequence
from dataclasses import dataclass

from ddraw.errors import Finding
from ddraw.ir import ExtraCell, Point
from ddraw.layout.kit import Colour
from ddraw.layout.stencil import Path, bbox, stencil_cell
from ddraw.lint.model import DrawPage
from ddraw.theme.model import Theme

K45 = 4 / 3 * math.tan(math.pi / 16)  # cubic handle length for a 45° arc (unit radius)

Pt = tuple[float, float]  # model plan point (x, y)
Op = tuple[Pt, ...]  # (end,) for a line, (c1, c2, end) for a cubic


def iso(x: float, y: float, z: float, ox: float = 0.0, oy: float = 0.0, s: float = 1.0) -> Point:
    """Model point to page point; (ox, oy) is where model (0, 0, 0) lands, s is px per unit."""
    return ox + s * (x - y), oy + s * ((x + y) / 2 - z)


@dataclass(frozen=True)
class Projection:
    ox: float = 0.0
    oy: float = 0.0
    s: float = 1.0

    def __call__(self, x: float, y: float, z: float) -> Point:
        return iso(x, y, z, self.ox, self.oy, self.s)


@dataclass(frozen=True)
class Rect:
    """A rounded-rectangle footprint in model units."""

    x0: float
    y0: float
    x1: float
    y1: float
    r: float = 0.0

    @classmethod
    def of(cls, v: Sequence[float], r: float = 0.0) -> Rect:
        x0, y0, x1, y1 = (float(a) for a in v[:4])
        return cls(x0, y0, x1, y1, min(float(r), (x1 - x0) / 2, (y1 - y0) / 2))

    @property
    def w(self) -> float:
        return self.x1 - self.x0

    @property
    def d(self) -> float:
        return self.y1 - self.y0

    @property
    def centre(self) -> Pt:
        return (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2

    def moved(self, dx: float, dy: float) -> Rect:
        return Rect(self.x0 + dx, self.y0 + dy, self.x1 + dx, self.y1 + dy, self.r)

    def inset(self, d: float) -> Rect:
        """Same corner centres, smaller radius (an inner rim)."""
        return Rect(self.x0 + d, self.y0 + d, self.x1 - d, self.y1 - d, max(0.0, self.r - d))

    def overlaps(self, o: Rect) -> bool:
        """Footprints share area (touching edges do not count)."""
        return self.x0 < o.x1 and o.x0 < self.x1 and self.y0 < o.y1 and o.y0 < self.y1

    def contains(self, o: Rect, margin: float = 0.0) -> bool:
        return (
            o.x0 >= self.x0 + margin
            and o.y0 >= self.y0 + margin
            and o.x1 <= self.x1 - margin
            and o.y1 <= self.y1 - margin
        )

    def has(self, x: float, y: float) -> bool:
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1

    def behind(self, o: Rect) -> bool:
        """Entirely behind `o` for the viewer (smaller x or smaller y, no shared span)."""
        return self.x1 <= o.x0 or self.y1 <= o.y0

    def extreme(self, which: str) -> Pt:
        """Model point that projects to the screen extreme: top, right, bottom or left."""
        k = self.r * (1 - math.sqrt(0.5))
        return {
            "top": (self.x0 + k, self.y0 + k),
            "right": (self.x1 - k, self.y0 + k),
            "bottom": (self.x1 - k, self.y1 - k),
            "left": (self.x0 + k, self.y1 - k),
        }[which]


@dataclass
class Chain:
    """An open model-space outline piece: a start point and line / cubic ops."""

    start: Pt
    ops: list[Op]

    @property
    def end(self) -> Pt:
        return self.ops[-1][-1] if self.ops else self.start

    def reversed(self) -> Chain:
        pts = [self.start] + [op[-1] for op in self.ops]
        out: list[Op] = []
        for i in range(len(self.ops) - 1, -1, -1):
            op = self.ops[i]
            out.append((pts[i],) if len(op) == 1 else (op[1], op[0], pts[i]))
        return Chain(self.end, out)

    def __add__(self, o: Chain) -> Chain:
        return Chain(self.start, self.ops + ([(o.start,)] if o.start != self.end else []) + o.ops)


def _arc(c: Pt, r: float, a_deg: float, b_deg: float) -> Op:
    """Cubic for a 45° circle arc from angle a to b = a − 45 (clockwise on screen)."""
    a, b = math.radians(a_deg), math.radians(b_deg)
    p0 = (c[0] + r * math.cos(a), c[1] + r * math.sin(a))
    p3 = (c[0] + r * math.cos(b), c[1] + r * math.sin(b))
    k = K45 * r
    c1 = (p0[0] + k * math.sin(a), p0[1] - k * math.cos(a))
    c2 = (p3[0] - k * math.sin(b), p3[1] + k * math.cos(b))
    return (c1, c2, p3)


def quarters(rect: Rect) -> tuple[Chain, Chain, Chain, Chain]:
    """The outline as four chains between screen extremes: left→bottom, bottom→right,
    right→top, top→left (the first two are the visible front)."""
    x0, y0, x1, y1, r = rect.x0, rect.y0, rect.x1, rect.y1, rect.r
    if r <= 0:
        lb, bb, rr, tt = (x0, y1), (x1, y1), (x1, y0), (x0, y0)
        return (Chain(lb, [(bb,)]), Chain(bb, [(rr,)]), Chain(rr, [(tt,)]), Chain(tt, [(lb,)]))
    cl, cb, cr, ct = (x0 + r, y1 - r), (x1 - r, y1 - r), (x1 - r, y0 + r), (x0 + r, y0 + r)

    def pt(c: Pt, deg: float) -> Pt:
        return c[0] + r * math.cos(math.radians(deg)), c[1] + r * math.sin(math.radians(deg))

    return (
        Chain(pt(cl, 135), [_arc(cl, r, 135, 90), ((x1 - r, y1),), _arc(cb, r, 90, 45)]),
        Chain(pt(cb, 45), [_arc(cb, r, 45, 0), ((x1, y0 + r),), _arc(cr, r, 0, -45)]),
        Chain(pt(cr, -45), [_arc(cr, r, -45, -90), ((x0 + r, y0),), _arc(ct, r, -90, -135)]),
        Chain(pt(ct, -135), [_arc(ct, r, -135, -180), ((x0, y1 - r),), _arc(cl, r, 180, 135)]),
    )


def _put(path: Path, chain: Chain, z: float, proj: Projection, *, move: bool) -> Path:
    sx, sy = proj(*chain.start, z)
    if move:
        path.move(sx, sy)
    else:
        path.line(sx, sy)
    for op in chain.ops:
        if len(op) == 1:
            path.line(*proj(*op[0], z))
        else:
            (ax, ay), (bx, by), (cx, cy) = (proj(*p, z) for p in op)
            path.curve(ax, ay, bx, by, cx, cy)
    return path


def loop(rect: Rect, z: float, proj: Projection) -> Path:
    """The closed footprint outline at height z."""
    lb, br, rt, tl = quarters(rect)
    return _put(Path(), lb + br + rt + tl, z, proj, move=True).close()


def side(chain: Chain, z0: float, z1: float, proj: Projection) -> Path:
    """A vertical face swept by `chain` from z0 up to z1."""
    p = _put(Path(), chain, z1, proj, move=True)
    return _put(p, chain.reversed(), z0, proj, move=False).close()


def silhouette(rect: Rect, z0: float, z1: float, proj: Projection) -> Path:
    lb, br, rt, tl = quarters(rect)
    p = _put(Path(), rt + tl, z1, proj, move=True)
    return _put(p, lb + br, z0, proj, move=False).close()


def band(outer: Rect, inner: Rect, z: float, proj: Projection) -> Path:
    """The front rim at height z: between the visible front of `outer` and that of `inner`."""
    o = quarters(outer)
    i = quarters(inner)
    p = _put(Path(), o[0] + o[1], z, proj, move=True)
    return _put(p, (i[0] + i[1]).reversed(), z, proj, move=False).close()


def hull(rect: Rect, z0: float, z1: float, proj: Projection) -> list[Point]:
    """Screen outline of a prism (convex hexagon, clockwise): top, right ×2, bottom, left ×2."""
    t, r, b, lf = (rect.extreme(k) for k in ("top", "right", "bottom", "left"))
    return [proj(*t, z1), proj(*r, z1), proj(*r, z0), proj(*b, z0), proj(*lf, z0), proj(*lf, z1)]


def span_at(poly: list[Point], y: float) -> tuple[float, float] | None:
    """The x interval where the horizontal line at y crosses a convex polygon (None: misses)."""
    xs: list[float] = []
    n = len(poly)
    for i in range(n):
        (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
        if ay == by:
            if ay == y:
                xs += [ax, bx]
            continue
        if min(ay, by) <= y <= max(ay, by):
            xs.append(ax + (bx - ax) * (y - ay) / (by - ay))
    return (min(xs), max(xs)) if xs else None


def screen_box(rect: Rect, z0: float, z1: float, proj: Projection) -> tuple[float, float, float, float]:
    """(left, top, right, bottom) of the prism on screen."""
    pts = hull(rect, z0, z1, proj)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def paint_order(items: Sequence[tuple[Rect, float, float]], proj: Projection) -> list[int]:
    """Back-to-front order of prisms standing side by side (rect, z0, z1).

    A paints before B when A lies entirely behind B (`A.x1 <= B.x0` or `A.y1 <= B.y0`) and their
    screen outlines overlap; a plain x + y sort fails on long walls. Ties (and any cycle, which
    non-overlapping footprints do not produce) break by x0 + y0, then z0, then input order."""
    n = len(items)
    boxes = [screen_box(r, z0, z1, proj) for r, z0, z1 in items]
    after: list[list[int]] = [[] for _ in range(n)]
    indeg = [0] * n
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            a, b = items[i][0], items[j][0]
            bi, bj = boxes[i], boxes[j]
            screen = bi[0] < bj[2] and bj[0] < bi[2] and bi[1] < bj[3] and bj[1] < bi[3]
            if screen and a.behind(b) and not b.behind(a):
                after[i].append(j)
                indeg[j] += 1

    def key(i: int) -> tuple[float, float, int]:
        r, z0, _ = items[i]
        return (r.x0 + r.y0, z0, i)

    ready = [key(i) for i in range(n) if indeg[i] == 0]
    heapq.heapify(ready)
    done: list[int] = []
    left = set(range(n))
    while left:
        if not ready:  # cycle: release the front-most candidate by key
            i = min(left, key=key)
            indeg[i] = 0
            heapq.heappush(ready, key(i))
        _, _, i = heapq.heappop(ready)
        if i not in left:
            continue
        left.discard(i)
        done.append(i)
        for j in after[i]:
            indeg[j] -= 1
            if indeg[j] == 0 and j in left:
                heapq.heappush(ready, key(j))
    return done


@dataclass(frozen=True)
class Shade:
    """Face fills and line colours of one prism."""

    top: Colour
    left: Colour
    right: Colour
    edge: Colour  # silhouette
    inner: Colour  # top-front rim, front corner, detail lines


def neutral() -> Shade:
    return Shade("nodeFill", ("ink", 0.05), ("ink", 0.15), "ink", ("ink", 0.55))


def accent() -> Shade:
    return Shade(("accent", 0.10), ("accent", 0.20), ("accent", 0.30), "accent", ("accent", 0.55))


def prism(
    cid: str,
    role: str,
    rect: Rect,
    z0: float,
    z1: float,
    proj: Projection,
    theme: Theme,
    shade: Shade,
    *,
    user: dict[str, str] | None = None,
    top_extra: list[ExtraCell] | None = None,
) -> list[ExtraCell]:
    """Stencil cells for one shaded prism, back to front: top, `top_extra` (cells that sit on the
    top face), left, right, silhouette, inner edges. A flat mark (z1 == z0) is its top face only.

    The silhouette cell carries `user` (dd-rect, dd-z, … for the lint re-projection)."""
    out = [stencil_cell(f"{cid}-top", f"{role}-face", [loop(rect, z1, proj)], theme, fill=shade.top)]
    out += top_extra or []
    if z1 <= z0:
        return out
    lb, br, _, _ = quarters(rect)
    out += [
        stencil_cell(f"{cid}-left", f"{role}-face", [side(lb, z0, z1, proj)], theme, fill=shade.left),
        stencil_cell(f"{cid}-right", f"{role}-face", [side(br, z0, z1, proj)], theme, fill=shade.right),
    ]
    sil = stencil_cell(
        f"{cid}-outline",
        "silhouette",
        [silhouette(rect, z0, z1, proj)],
        theme,
        fill="none",
        stroke=shade.edge,
        stroke_width=1.2,
    )
    sil.user.update(user or {})
    out.append(sil)
    b = rect.extreme("bottom")
    corner = Path().move(*proj(*b, z1)).line(*proj(*b, z0))
    out.append(
        stencil_cell(
            f"{cid}-edges",
            "inner-edge",
            [_put(Path(), lb + br, z1, proj, move=True), corner],
            theme,
            fill="none",
            stroke=shade.inner,
            stroke_width=0.8,
        )
    )
    return out


def outline_cell(
    cid: str, role: str, rects: list[Rect], z: float, proj: Projection, theme: Theme, stroke: Colour
) -> ExtraCell:
    """Detail lines on a face (insets, rims): stroke-only outlines at height z."""
    return stencil_cell(
        cid, role, [loop(r, z, proj) for r in rects], theme, fill="none", stroke=stroke, stroke_width=0.8
    )


def declared(rect: Rect, z0: float, h: float, proj: Projection) -> dict[str, str]:
    """dd-* attributes the lint hook re-projects (PRD T-5.6/T-5.7 projection re-check)."""

    def f(v: float) -> str:
        s = f"{v:.2f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s

    return {
        "dd-rect": " ".join(f(v) for v in (rect.x0, rect.y0, rect.x1, rect.y1, rect.r)),
        "dd-z": f(z0),
        "dd-h": f(h),
        "dd-origin": f"{f(proj.ox)} {f(proj.oy)}",
        "dd-scale": f(proj.s),
    }


def reprojected(attrs: dict[str, str]) -> tuple[float, float, float, float] | None:
    """The silhouette box (x, y, w, h) its dd-* attributes declare, or None if they are absent."""
    try:
        x0, y0, x1, y1, r = (float(v) for v in attrs["dd-rect"].split())
        z0, h = float(attrs["dd-z"]), float(attrs["dd-h"])
        ox, oy = (float(v) for v in attrs["dd-origin"].split())
        s = float(attrs["dd-scale"])
    except (KeyError, ValueError):
        return None
    b = bbox([silhouette(Rect(x0, y0, x1, y1, r), z0, z0 + h, Projection(ox, oy, s))])
    return b.x, b.y, b.w, b.h


def reproject(page: DrawPage, code: str, what: str) -> list[Finding]:
    """Projection re-check: every silhouette matches the box its dd-* attributes declare."""
    out: list[Finding] = []
    for c in page.cells.values():
        if c.attrs.get("dd-role") != "silhouette" or c.abs_box is None:
            continue
        want = reprojected(c.attrs)
        if want is None:
            continue
        b = c.abs_box
        if max(abs(a - e) for a, e in zip((b.x, b.y, b.w, b.h), want, strict=True)) > 0.5:
            out.append(
                Finding(
                    code,
                    f"{what} outline is not the projection of its declared box "
                    f"(dd-rect {c.attrs['dd-rect']!r})",
                    cell=c.id,
                    fix="rebuild from the spec; move things in the spec, not in draw.io",
                )
            )
    return out
