"""In-memory intermediate representation produced by layout and routing."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ddraw.spec.model import Edge, Node, Spec, Zone
from ddraw.theme.model import Theme

Point = tuple[float, float]


@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    def inflate(self, d: float) -> Box:
        return Box(self.x - d, self.y - d, self.w + 2 * d, self.h + 2 * d)

    def intersects(self, o: Box) -> bool:
        return self.x < o.right and o.x < self.right and self.y < o.bottom and o.y < self.bottom

    def contains(self, o: Box) -> bool:
        return self.x <= o.x and self.y <= o.y and o.right <= self.right and o.bottom <= self.bottom

    def union(self, o: Box) -> Box:
        x, y = min(self.x, o.x), min(self.y, o.y)
        return Box(x, y, max(self.right, o.right) - x, max(self.bottom, o.bottom) - y)

    def moved(self, dx: float, dy: float) -> Box:
        return Box(self.x + dx, self.y + dy, self.w, self.h)


@dataclass
class PNode:
    node: Node
    box: Box
    shape: str = "box"  # box | pill | rhombus | ellipse
    treatment: str = "backend"
    # Type modules (layout/types/<slug>.py) may replace the computed style or HTML label.
    style: str = ""
    label: str | None = None

    @property
    def id(self) -> str:
        return self.node.id


@dataclass
class PZone:
    zone: Zone
    box: Box
    depth: int = 0
    style: str = ""  # type modules may replace the standard zone style (e.g. dashed deployment zones)


@dataclass
class Port:
    side: str
    x: float
    y: float
    fx: float
    fy: float


@dataclass
class PEdge:
    edge: Edge
    src_port: Port | None = None
    dst_port: Port | None = None
    path: list[Point] = field(default_factory=list)  # absolute, port to port
    label_box: Box | None = None
    label_param: float = 0.0
    label_offset: Point = (0.0, 0.0)
    bus: bool = False
    # Type modules may override individual keys of the computed edge style (e.g. ER arrowheads).
    style_overrides: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class TextItem:
    id: str
    role: str  # eyebrow | title | subtitle | legend-title | legend-text | callout
    text: str
    box: Box
    align: str = "left"


@dataclass
class LegendSwatch:
    """A custom legend swatch drawn in a `w` × `h` slot (ADR 0015).

    `style` is a full, theme-bound draw.io style (`kit.box_style`, `kit.line_style`,
    `kit.ellipse_style`, `stencil.stencil_swatch`, …). With >= 2 `points` (slot coordinates,
    0..w × 0..h) the swatch is a free polyline (`kit.polyline_style`): a curve, an arrow with its
    head, a zig-zag. `overlay` adds cells on top of the slot, boxes in slot coordinates (a dot on a
    line, an arrowhead after a stroke); with `style=""` the overlay alone draws the swatch. `label`
    is trusted HTML inside the slot cell (a chip's `PK`, a `#` glyph): escape user text with
    `kit.esc`."""

    style: str
    w: int = 20
    h: int = 8
    points: list[Point] = field(default_factory=list)
    overlay: list[tuple[Box, str]] = field(default_factory=list)
    label: str = ""


@dataclass
class LegendEntry:
    """One key of the page legend, returned by a type module's `legend_items` hook (ADR 0015).

    `key` is a node treatment (`focal`, `backend`, …), an edge kind (`accent`, `async`, …),
    `series-<n>`, or a custom key of the type (`curve`, `pain`, `critical`). It is written as
    `dd-legend-key` on the swatch cells; a treatment or edge kind key covers that treatment or kind
    for LR-L001. Without `swatches` the entry gets the built-in swatch of `key` (`kind` says which
    vocabulary: node treatments or edge kinds). `prefix` is text before the swatches
    (`LOW ▮▮▮ HIGH`)."""

    key: str
    label: str
    swatches: list[LegendSwatch] = field(default_factory=list)
    prefix: str = ""
    kind: str = "node"  # node | edge: the built-in swatch vocabulary when `swatches` is empty


@dataclass
class Legend:
    """The page legend: keys in reading order and an optional italic note on the last row."""

    entries: list[LegendEntry] = field(default_factory=list)
    note: str = ""


@dataclass
class LegendItem:
    """A placed legend entry: one box per swatch (page coordinates), the prefix and label boxes."""

    id: str
    entry: LegendEntry
    swatches: list[Box]
    text: Box | None
    prefix: Box | None = None


@dataclass
class ExtraCell:
    """Type-specific decoration (activation bar, fragment frame, guard text, divider, chart mark).

    Built-in roles (activation, fragment, guard, else) get their style from `emit/styles.py`.
    Type modules set `style` (a full draw.io style string, see `layout/types/README.md`):
    the cell is then emitted with `dd-deco="1"` so lint never counts it as a node.
    """

    id: str
    role: str
    box: Box
    label: str = ""
    parent: str = ""  # node, zone or extra id for nested cells (coordinates relative to its box)
    style: str = ""
    html: bool = False  # label is trusted HTML built by the type module (escape user text yourself)
    z: str = "front"  # back: before edges (behind lines) | front: after nodes
    mark: bool = False  # data mark at a computed position: exempt from the 4px grid (LR-G001)
    user: dict[str, str] = field(default_factory=dict)  # extra dd-* attributes
    # Decoration polyline (chart series, curve, bone, ray): with >= 2 points and `style` set the
    # cell is emitted as a free edge (sourcePoint, waypoints, targetPoint); `box` is ignored.
    points: list[Point] = field(default_factory=list)


@dataclass
class Page:
    spec: Spec
    preset: dict[str, Any]
    ramp: dict[str, Any]
    direction: str
    frame: Box
    content: Box
    nodes: dict[str, PNode] = field(default_factory=dict)
    zones: dict[str, PZone] = field(default_factory=dict)
    edges: list[PEdge] = field(default_factory=list)
    texts: list[TextItem] = field(default_factory=list)
    legend: list[LegendItem] = field(default_factory=list)
    legend_rule: Box | None = None
    legend_note: TextItem | None = None
    # A legend whose keys depend on the layout (ADR 0015): set by `layout`, drawn instead of the
    # `legend_items` result. Non-fit layouts reserve its height with `page.legend_reserve`.
    layout_legend: Legend | None = None
    callouts: list[tuple[TextItem, str]] = field(default_factory=list)
    extras: list[ExtraCell] = field(default_factory=list)
    edges_first: bool = True
    prerouted: bool = False
    theme: Theme | None = None  # set by the pipeline; type modules read it via layout.kit.theme_of
