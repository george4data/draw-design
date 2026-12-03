"""Packet structure: named fields on one bit-boundary scale (OQ-14, reference type-packet-structure.md).

Spec block `packetStructure.fields[]` in source order, `bitsPerRow` (8, 16, 32 or 64) and a
`source` caption. Each field is a node (a rectangle whose width is `bits × px-per-bit`, so callouts
and the accent budget work); its absolute range (`8–23 / 16b`) is a child text cell. The ruler,
ticks, row offsets, caption and abbreviation key are decoration. Fields never cross a row boundary,
rows are covered completely, and a field never widens to fit its label: a name that does not fit
needs an `abbrev` (explained under the figure) or the build fails with LAYOUT-001.
"""

from __future__ import annotations

from typing import Any

from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec
from ddraw.theme.model import Theme

BLOCK = "packetStructure"
MAX_ROWS = 6
ROW_H = 64
ROW_GAP = 24
PAD = 8  # text inset inside a field
GUTTER = 64  # row-offset column
RULER_H = 64  # eyebrow + boundary numbers + baseline
BIT_PX_MAX = 96
RANGE_PX = 9


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _fields(spec: Spec) -> list[dict[str, Any]]:
    fields: list[dict[str, Any]] = _block(spec)["fields"]
    return fields


def offsets(fields: list[dict[str, Any]]) -> list[int]:
    """Absolute start bit of every field (declared `offset` wins; otherwise the running sum)."""
    out: list[int] = []
    at = 0
    for f in fields:
        start = int(f.get("offset", at))
        out.append(start)
        at = start + int(f["bits"])
    return out


def range_text(start: int, bits: int) -> str:
    end = start + bits - 1
    return f"{start}–{end} / {bits}b" if bits > 1 else f"{start} / 1b"


def prepare(spec: Spec) -> None:
    fields = _fields(spec)
    spec.nodes = [
        Node(
            id=f["id"],
            label=f["name"],
            role="field",
            focal=bool(f.get("focal", False)),
            meta={"offset": str(o), "bits": str(f["bits"])},
            index=i,
        )
        for i, (f, o) in enumerate(zip(fields, offsets(fields), strict=True))
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    block, fields = _block(spec), _fields(spec)
    row = int(block["bitsPerRow"])
    focal = [f for f in fields if f.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-packet-structure-001",
                f"{len(focal)} focal fields; a packet structure highlights at most one",
                pointer=f"/{BLOCK}/fields",
                fix="keep focal on the one field the figure is about",
            )
        )
    at = 0
    for i, f in enumerate(fields):
        start, bits = int(f.get("offset", at)), int(f["bits"])
        if start > at:
            out.append(
                Finding(
                    "LR-Y-packet-structure-002",
                    f"bits {at}–{start - 1} before {f['name']!r} are not covered by any field",
                    pointer=f"/{BLOCK}/fields/{i}/offset",
                    fix="name the gap explicitly, e.g. a Reserved field with its width",
                )
            )
        elif start < at:
            out.append(
                Finding(
                    "LR-Y-packet-structure-002",
                    f"{f['name']!r} starts at bit {start} but bits up to {at - 1} are already used",
                    pointer=f"/{BLOCK}/fields/{i}/offset",
                    fix="fields are contiguous and in source order; fix the offset or the widths",
                )
            )
        if start // row != (start + bits - 1) // row:
            out.append(
                Finding(
                    "LR-Y-packet-structure-003",
                    f"{f['name']!r} ({range_text(start, bits)}) crosses a {row}-bit row boundary",
                    pointer=f"/{BLOCK}/fields/{i}/bits",
                    fix="split it into explicitly named parts (e.g. Sequence hi / lo) or use wider rows",
                )
            )
        at = start + bits
    if at % row:
        out.append(
            Finding(
                "LR-Y-packet-structure-004",
                f"the last row ends at bit {at - 1}; rows are covered completely ({row} bits each)",
                pointer=f"/{BLOCK}/fields",
                fix=f"add a named Reserved / Padding field of {row - at % row} bits, "
                "or name the excluded region",
            )
        )
    rows = -(-at // row)
    if rows > MAX_ROWS:
        out.append(
            Finding(
                "LR-Y-packet-structure-005",
                f"{rows} rows; one overview shows at most {MAX_ROWS}",
                pointer=f"/{BLOCK}/fields",
                fix="split into an overview plus a detail figure, or use wider rows",
            )
        )
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-packet-structure-006",
                "free nodes or edges in a packet structure",
                pointer="/edges" if spec.raw.get("edges") else "/nodes",
                fix="put every field in packetStructure.fields; adjacency already says the order",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, 8, ROW_H), treatment="backend")  # accent is the stroke; no legend
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    return [], []  # the ruler, offsets and caption are the key


def _vtick(theme: Theme, stroke: kit.Colour, width: float) -> str:
    return styles.render(
        "line",
        [
            ("html", "1"),
            ("strokeColor", kit.colour(theme, stroke)),
            ("strokeWidth", styles.fmt(float(width))),
            ("direction", "south"),
        ],
    )


def _label_step(row: int, px: int) -> int:
    """Smallest power-of-two step ≥ row/4 whose boundary numbers keep 8px of clear space."""
    step = max(1, row // 4)
    while step < row and px * step - kit.width(str(row), RANGE_PX, "mono") < 8:
        step *= 2
    return step


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block, fields = _block(spec), _fields(spec)
    row = int(block["bitsPerRow"])
    starts = offsets(fields)
    total = starts[-1] + int(fields[-1]["bits"])
    n_rows = -(-total // row)
    name_px = int(ramp["node"])
    avail = 1024 if fit else area.w - GUTTER
    px = int(min(BIT_PX_MAX, avail / row) // 4 * 4)
    if px < 4:
        raise kit.over_capacity(
            f"{row} bits per row need at least {row * 4 + GUTTER}px",
            "use doc-wide or fit, or fewer bits per row",
            pointer=f"/{BLOCK}/bitsPerRow",
        )
    plot_w = px * row
    height = RULER_H + n_rows * ROW_H + (n_rows - 1) * ROW_GAP + 24 + 20
    abbrevs = [(f["abbrev"], f["name"]) for f in fields if f.get("abbrev")]
    if abbrevs:
        height += 20
    if not fit and height > area.h:
        raise kit.over_capacity(
            f"{n_rows} rows need {height}px; the content area is {area.h:.0f}px tall",
            "use a taller preset or fit, or fewer rows",
            pointer=f"/{BLOCK}/fields",
        )
    x_left = kit.round4(area.x + (0 if fit else (area.w - GUTTER - plot_w) / 2))
    x0 = x_left + GUTTER
    top = kit.round4(area.y + (0 if fit else (area.h - height) / 2))

    # Ruler: eyebrow, boundary numbers, baseline, ticks.
    page.extras.append(
        ExtraCell(
            "ruler-eyebrow",
            "eyebrow",
            Box(
                x0,
                top,
                max(240, kit.ceil4(kit.width(f"BIT BOUNDARY / {row} BITS PER ROW", 8, "mono", 0.14) + 8)),
                12,
            ),
            label=kit.tracked(f"BIT BOUNDARY / {row} BITS PER ROW", 0.14),
            html=True,
            style=kit.text_style(theme, family="mono", size=8, color="muted", align="left"),
        )
    )
    base_y = top + RULER_H - 16
    page.extras.append(
        ExtraCell(
            "ruler-baseline",
            "axis",
            Box(x0, base_y - 4, plot_w, 8),
            style=kit.line_style(theme, "muted", 1.0),
            user={"dd-packet-baseline": "true"},
        )
    )
    step = _label_step(row, px)
    for b in range(row + 1):
        x = x0 + b * px
        major = b % step == 0
        if not major and px < 8:
            continue
        h = 16 if major else 8
        page.extras.append(
            ExtraCell(
                f"tick-{b}",
                "tick",
                Box(x - 4, base_y - h / 2, 8, h),
                style=_vtick(theme, "muted" if major else ("ink", 0.25), 1.0 if major else 0.8),
                mark=not major,
                user={"dd-bit-boundary": str(b)},
            )
        )
        if major:
            page.extras.append(
                ExtraCell(
                    f"tick-{b}-label",
                    "axis-label",
                    Box(x - 16, base_y - 28, 32, 12),
                    label=str(b),
                    style=kit.text_style(theme, family="mono", size=RANGE_PX, color="muted"),
                )
            )

    # Rows and fields.
    row_top = top + RULER_H + 8
    for r in range(n_rows):
        y = row_top + r * (ROW_H + ROW_GAP)
        page.extras.append(
            ExtraCell(
                f"row-{r * row}",
                "row-label",
                Box(x_left, y + ROW_H / 2 - 8, GUTTER - 16, 16),
                label=str(r * row),
                style=kit.text_style(theme, family="mono", size=RANGE_PX, color="muted", align="right"),
                user={"dd-packet-row": str(r * row)},
            )
        )
    for f, start in zip(fields, starts, strict=True):
        bits = int(f["bits"])
        r = start // row
        y = row_top + r * (ROW_H + ROW_GAP)
        w = bits * px
        focal = bool(f.get("focal"))
        rng = range_text(start, bits)
        name = f["name"]
        inner = w - 2 * PAD
        if kit.width(name, name_px, "sans") > inner and f.get("abbrev"):
            name = f["abbrev"]
        if kit.width(name, name_px, "sans") > inner or kit.width(rng, RANGE_PX, "mono") > inner:
            raise kit.over_capacity(
                f"field {f['name']!r} is {w}px wide ({bits} bits); its name or range {rng!r} needs more",
                "give it a short abbrev (explained under the figure), group flag bits into one "
                "named field, use fewer bits per row, or a wider preset",
                pointer=f"/{BLOCK}/fields/{fields.index(f)}",
            )
        pn = page.nodes[f["id"]]
        pn.box = Box(x0 + (start - r * row) * px, y, w, ROW_H)
        pn.label = kit.esc(name)
        pn.style = kit.box_style(
            theme,
            fill="nodeFill",
            stroke="accent" if focal else "muted",
            stroke_width=1.2 if focal else 1.0,
            radius=0,
            extra=[
                ("align", "left"),
                ("verticalAlign", "top"),
                ("spacing", "0"),
                ("spacingLeft", str(PAD)),
                ("spacingTop", "12"),
                ("fontFamily", theme.font("sans")),
                ("fontSize", str(name_px)),
                ("fontStyle", "1"),
                ("fontColor", theme.c("accent" if focal else "ink")),
            ],
        )
        page.extras.append(
            ExtraCell(
                f"{f['id']}-range",
                "field-range",
                Box(PAD, ROW_H - 28, w - 2 * PAD, 16),
                label=rng,
                parent=f["id"],
                style=kit.text_style(theme, family="mono", size=RANGE_PX, color="muted", align="left"),
                user={"dd-bit-offset": str(start), "dd-bit-width": str(bits)},
            )
        )

    # Caption and abbreviation key.
    y = row_top + n_rows * ROW_H + (n_rows - 1) * ROW_GAP + 24
    caption = f"{block['source']} · {total} bits"
    page.extras.append(
        ExtraCell(
            "source",
            "caption",
            Box(x0, y, max(plot_w, kit.ceil4(kit.width(caption, 12, "sans") + 8)), 20),
            label=caption,
            style=kit.text_style(theme, family="sans", size=12, color="muted", align="left"),
            user={"dd-packet-source": block["source"]},
        )
    )
    if abbrevs:
        key = " · ".join(f"{a} = {n}" for a, n in abbrevs)
        page.extras.append(
            ExtraCell(
                "abbrev-key",
                "caption",
                Box(x0, y + 20, max(plot_w, kit.ceil4(kit.width(key, RANGE_PX, "mono") + 8)), 16),
                label=key,
                style=kit.text_style(theme, family="mono", size=RANGE_PX, color="muted", align="left"),
            )
        )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    focal = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-role") == "field"
        and c.attrs.get("dd-focal") == "1"
        and c.attrs.get("dd-deco") != "1"
    ]
    if len(focal) > 1:
        return [
            Finding("LR-Y-packet-structure-001", f"{len(focal)} focal fields; at most one", cell=focal[1].id)
        ]
    return []
