"""Page composition: frame, header (eyebrow, title, subtitle), content area, legend strip."""

from __future__ import annotations

from ddraw import registry
from ddraw.ir import Box, Legend, LegendEntry, LegendItem, Page, TextItem
from ddraw.text.measure import ceil4, width

LEGEND_ORDER_NODES = ("focal", "backend", "store", "external", "input", "optional", "security")
LEGEND_ORDER_EDGES = ("accent", "default", "link", "async", "return")
NODE_LABELS = {
    "focal": "FOCAL",
    "backend": "SERVICE",
    "store": "DATA STORE",
    "external": "EXTERNAL",
    "input": "CLIENT / INPUT",
    "optional": "OPTIONAL",
    "security": "SECURITY BOUNDARY",
}
EDGE_LABELS = {
    "accent": "PRIMARY PATH",
    "default": "CALL",
    "link": "HTTP / API",
    "async": "ASYNC",
    "return": "RETURN",
}


def header(page: Page) -> float:
    """Add header text items; return the y where content may start."""
    spec, ramp, safe = page.spec, page.ramp, page.preset["safe"]
    x = page.frame.x + safe
    y = page.frame.y + safe
    eyebrow = (spec.eyebrow or page.spec.type.replace("-", " ")).upper()
    page.texts.append(
        TextItem(
            "title-eyebrow", "eyebrow", eyebrow, Box(x, y, ceil4(width(eyebrow, 8, "mono", 0.18) + 8), 12)
        )
    )
    y += 16
    th = ceil4(ramp["title"] * 1.3)
    page.texts.append(
        TextItem(
            "title", "title", spec.title, Box(x, y, ceil4(width(spec.title, ramp["title"], "serif") + 16), th)
        )
    )
    y += th
    if spec.subtitle:
        page.texts.append(
            TextItem(
                "subtitle",
                "subtitle",
                spec.subtitle,
                Box(x, y + 4, ceil4(width(spec.subtitle, 12, "sans") + 8), 16),
            )
        )
        y += 20
    return float(ceil4(y + 24))


LegendSource = Legend | list[LegendEntry] | tuple[list[tuple[str, str]], list[tuple[str, str]]]

ROW = 20  # legend row pitch
INDENT = 72  # keys start this far right of the LEGEND title
KEY_GAP = 20  # between keys
LABEL_GAP = 8  # swatch to label
SWATCH_GAP = 4  # between swatches of one key, and after a prefix


def as_legend(value: LegendSource) -> Legend:
    """Normalise a `legend_items` result: a `Legend`, a list of `LegendEntry`, or the legacy
    `(nodes, edges)` pair of `(key, LABEL)` lists (built-in swatches)."""
    if isinstance(value, Legend):
        return value
    if isinstance(value, list):
        return Legend(value)
    nodes, edges = value
    return Legend(
        [LegendEntry(k, label) for k, label in nodes]
        + [LegendEntry(k, label, kind="edge") for k, label in edges]
    )


def legend_items(page: Page) -> Legend:
    from ddraw.layout.types import hook

    custom = hook(page.spec.type, "legend_items")
    if callable(custom):
        return as_legend(custom(page))
    treatments = {pn.treatment for pn in page.nodes.values()}
    kinds = {pe.edge.kind for pe in page.edges}
    node_keys = [t for t in LEGEND_ORDER_NODES if t in treatments]
    edge_keys = [k for k in LEGEND_ORDER_EDGES if k in kinds]
    if len(node_keys) <= 1 and len(edge_keys) <= 1:
        return Legend()
    if len(node_keys) <= 1:
        node_keys = [k for k in node_keys if k != "backend"]
    if len(edge_keys) <= 1:
        edge_keys = [k for k in edge_keys if k != "default"]
    info = registry.types().get(page.spec.type)
    backend_label = info.legend_backend if info else NODE_LABELS["backend"]
    nodes = [(k, backend_label if k == "backend" else NODE_LABELS[k]) for k in node_keys]
    edges = [(k, EDGE_LABELS[k]) for k in edge_keys]
    return as_legend((nodes, edges))


def _text_w(text: str) -> int:
    return ceil4(width(text.upper(), 8, "mono", 0.08) + 4)


def _note_w(note: str) -> int:
    return ceil4(width(note, 12, "serif") + 4)


def _slots(e: LegendEntry) -> list[tuple[int, int]]:
    return [(s.w, s.h) for s in e.swatches] or [(20, 8)]


def entry_width(e: LegendEntry) -> int:
    """Prefix, swatches and label of one key (without the gap to the next key)."""
    slots = _slots(e)
    w = sum(sw for sw, _ in slots) + SWATCH_GAP * (len(slots) - 1)
    if e.prefix:
        w += _text_w(e.prefix) + SWATCH_GAP
    if e.label:
        w += LABEL_GAP + _text_w(e.label)
    return w


def place(lg: Legend, x0: float, x1: float, top: float) -> tuple[list[LegendItem], Box | None, int]:
    """Lay the keys out in rows from `x0 + 72` (the LEGEND title sits at `x0`) under the rule at
    `top`; wrap at `x1`. Returns the placed keys, the note box and the row count."""
    start = x0 + INDENT
    x, row_y, rows = start, top + ROW, 1
    items: list[LegendItem] = []
    ids: set[str] = set()
    for i, e in enumerate(lg.entries):
        if x + entry_width(e) > x1 and x > start:
            x, row_y, rows = start, row_y + ROW, rows + 1
        prefix = None
        if e.prefix:
            pw = _text_w(e.prefix)
            prefix = Box(x, row_y - 4, pw, 16)
            x += pw + SWATCH_GAP
        boxes = []
        for sw, sh in _slots(e):
            boxes.append(Box(x, row_y + 4 - sh / 2, sw, sh))
            x += sw + SWATCH_GAP
        x -= SWATCH_GAP
        text = None
        if e.label:
            tw = _text_w(e.label)
            text = Box(x + LABEL_GAP, row_y - 4, tw, 16)
            x += LABEL_GAP + tw
        x += KEY_GAP
        cid = f"legend-{e.kind}-{e.key}" if not e.swatches else f"legend-{e.key}"
        if cid in ids:
            cid = f"{cid}-{i + 1}"
        ids.add(cid)
        items.append(LegendItem(cid, e, boxes, text, prefix))
    note = None
    if lg.note:
        nw = _note_w(lg.note)
        if x + nw > x1 and x > start:
            row_y, rows = row_y + ROW, rows + 1
        note = Box(x1 - nw, row_y - 4, nw, 16)
    return items, note, rows


def legend_rows(lg: Legend, page: Page, frame_w: float) -> int:
    if not lg.entries:
        return 0
    safe = page.preset["safe"]
    return place(lg, safe, frame_w - safe, 0)[2]


def legend_natural_width(lg: Legend) -> int:
    if not lg.entries:
        return 0
    total = INDENT + sum(entry_width(e) + KEY_GAP for e in lg.entries)
    return total + (_note_w(lg.note) if lg.note else -KEY_GAP)


def strip_height(rows: int) -> int:
    return 24 + 20 * rows if rows else 0


def legend_reserve(page: Page, lg: Legend) -> int:
    """Height a non-fit layout keeps free under its content for a legend it sets itself
    (`page.layout_legend`): the strip and the 16px gap above it, at the page width."""
    if not page.spec.legend or not lg.entries:
        return 0
    return strip_height(legend_rows(lg, page, page.frame.w)) + 16


def legend(lg: Legend, page: Page, strip_top: float) -> None:
    if not lg.entries:
        return
    safe = page.preset["safe"]
    x0 = page.frame.x + safe
    x1 = page.frame.right - safe
    page.legend_rule = Box(x0, strip_top, x1 - x0, 0)
    page.texts.append(
        TextItem("legend-title", "legend-title", "LEGEND", Box(x0, strip_top + ROW - 4, 56, 16))
    )
    items, note, _ = place(lg, x0, x1, strip_top)
    page.legend.extend(items)
    if note is not None:
        page.legend_note = TextItem("legend-note", "legend-note", lg.note, note, "right")
