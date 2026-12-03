"""Medallion: tiers of one dataset's storage, promoted left to right (PRD §12.4 #38, type-medallion.md).

Spec block `medallion.tiers[]` → one node per tier: a native draw.io swimlane card (tinted header
band with the tier name, body below) whose bucket, field rows and example payload are child text
cells, so a card moves as one. `medallion.promotions[]` → one edge per adjacent pair, drawn by
this module as a `curved=1` arc over the top of the cards (PRD §12.6 exemption): out of the source
card's top, peaking in the 80px arc band, down into the target's top. The edge into the focal
tier is accent. `medallion.paths[]` (0–2 write-method cards) are decoration under the tiers.
"""

from __future__ import annotations

from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode, Port
from ddraw.layout import kit
from ddraw.layout.types import _tables
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec
from ddraw.theme.model import Theme

BLOCK = "medallion"
FIELDS = (("tool", "Tool"), ("format", "Format"), ("writer", "Writer"))
GAP = 16  # between tier cards
TIER_FIT = 184
TIER_MAX = 200
TIER_MIN = 136
INSET = 16  # text inset inside a card
ARC_BAND = 80  # above the cards: promotion arcs and their labels
ARC_RISE = 64  # arc peak above the card tops
ARC_LABEL = 28  # label centre below the arc peak
PORT_SPLIT = 8  # out of a card at cx + 8, into the next one at cx - 8 (LR-C004 port spacing)
PATH_H = 56
PATH_GAP = 16
STYLES = ("outer", "default", "focal", "cold")


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def _tiers(spec: Spec) -> list[dict[str, Any]]:
    tiers: list[dict[str, Any]] = _block(spec).get("tiers", [])
    return tiers


def tier_style(tiers: list[dict[str, Any]], i: int) -> str:
    """outer | default | focal | cold. Focal wins; an explicit style next; then the first tier is
    outer, the last cold, the rest default."""
    t = tiers[i]
    if t.get("focal"):
        return "focal"
    if t.get("style"):
        return str(t["style"])
    if i == 0:
        return "outer"
    if i == len(tiers) - 1:
        return "cold"
    return "default"


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    if BLOCK not in spec.raw:
        return
    tiers = _tiers(spec)
    spec.nodes = [
        Node(id=t["id"], label=t["name"], role="tier", focal=bool(t.get("focal", False)), index=i)
        for i, t in enumerate(tiers)
    ]
    ids = {t["id"] for t in tiers}
    focal = {t["id"] for t in tiers if t.get("focal")}
    spec.edges = [
        Edge(
            id=f"promotion-{k + 1}",
            src=p["from"],
            dst=p["to"],
            label=p["label"],
            kind="accent" if p["to"] in focal else "default",
            transit=p.get("style") == "lifecycle",
            index=k,
        )
        for k, p in enumerate(_block(spec).get("promotions", []))
        if p["from"] in ids and p["to"] in ids
    ]


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                "LR-Y-medallion-000",
                'medallion diagrams need a "medallion" block with tiers',
                pointer="/medallion",
                fix="see references/type-medallion.md",
            )
        ]
    out: list[Finding] = []
    block = _block(spec)
    tiers = _tiers(spec)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-medallion-004",
                "medallion diagrams are drawn from the medallion block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="move tiers into medallion.tiers and arrows into medallion.promotions",
            )
        )
    focal = [i for i, t in enumerate(tiers) if t.get("focal")]
    if len(focal) != 1:
        out.append(
            Finding(
                "LR-Y-medallion-001",
                f"{len(focal)} focal tiers; a medallion has exactly one",
                pointer="/medallion/tiers",
                severity="error" if len(focal) > 1 else "warn",
                fix="mark the tier downstream consumers query (usually the aggregated one) focal: true",
            )
        )
    for i, t in enumerate(tiers):
        if t.get("focal") and t.get("style"):
            out.append(
                Finding(
                    "LR-Y-medallion-003",
                    f"tier {t['id']!r} is focal and also sets style {t['style']!r}",
                    pointer=f"/medallion/tiers/{i}/style",
                    fix="drop style: the focal treatment replaces it",
                )
            )
        if tier_style(tiers, i) == "cold" and i != len(tiers) - 1:
            out.append(
                Finding(
                    "LR-Y-medallion-003",
                    f"tier {t['id']!r} is cold but is not the last (archive) tier",
                    pointer=f"/medallion/tiers/{i}",
                    severity="warn",
                    fix="the dashed cold look is reserved for the retention / archive tier",
                )
            )
        if not t.get("example"):
            out.append(
                Finding(
                    "LR-Y-medallion-005",
                    f"tier {t['id']!r} has no example payload",
                    pointer=f"/medallion/tiers/{i}",
                    severity="warn",
                    fix="add 1–2 example lines so the reader sees what the tier holds",
                )
            )
    index = {t["id"]: i for i, t in enumerate(tiers)}
    seen: set[int] = set()
    promotions = block.get("promotions", [])
    for k, p in enumerate(promotions):
        a, b = index.get(p["from"]), index.get(p["to"])
        ptr = f"/medallion/promotions/{k}"
        if a is None or b is None:
            missing = p["from"] if a is None else p["to"]
            out.append(
                Finding(
                    "LR-Y-medallion-002",
                    f"promotion endpoint {missing!r} is not a tier",
                    pointer=ptr,
                    fix="use tier ids from medallion.tiers",
                )
            )
        elif b != a + 1:
            out.append(
                Finding(
                    "LR-Y-medallion-002",
                    f"promotion {p['from']} → {p['to']} does not join adjacent tiers left to right",
                    pointer=ptr,
                    fix="promotions always go from a tier to the next one; backflow needs another type",
                )
            )
        elif a in seen:
            out.append(
                Finding(
                    "LR-Y-medallion-002",
                    f"two promotions from {p['from']} to {p['to']}",
                    pointer=ptr,
                    fix="merge them into one labelled promotion",
                )
            )
        else:
            seen.add(a)
    if tiers and len(seen) != len(tiers) - 1 and not any(f.code == "LR-Y-medallion-002" for f in out):
        out.append(
            Finding(
                "LR-Y-medallion-006",
                f"{len(seen)} promotions for {len(tiers)} tiers; every adjacent pair has one",
                pointer="/medallion/promotions",
                severity="warn",
                fix="add the missing promotion (verb in caps, e.g. MASK IDS)",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, TIER_FIT, 320), treatment="focal" if n.focal else "backend")
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    treatments = {pn.treatment for pn in page.nodes.values()}
    kinds = {pe.edge.kind for pe in page.edges}
    nodes = [(k, label) for k, label in (("focal", "FOCAL TIER"), ("backend", "TIER")) if k in treatments]
    edges = [
        (k, label) for k, label in (("accent", "INTO FOCAL TIER"), ("default", "PROMOTION")) if k in kinds
    ]
    if len(nodes) <= 1 and len(edges) <= 1:
        return [], []
    return nodes, edges


# ---------------------------------------------------------------- text helpers


def _wrap(text: str, px: int, limit: float) -> list[str] | None:
    """Greedy word wrap with the mono measure; None if a single word is wider than `limit`."""
    lines: list[str] = []
    cur = ""
    for word in text.split():
        cand = f"{cur} {word}" if cur else word
        if kit.width(cand, px, "mono") <= limit:
            cur = cand
            continue
        if not cur or kit.width(word, px, "mono") > limit:
            return None
        lines.append(cur)
        cur = word
    if cur:
        lines.append(cur)
    return lines


class _Metrics:
    """Type sizes and vertical rhythm from the ramp (standard: 13 / 11 / 9 / 8)."""

    def __init__(self, ramp: dict[str, Any]) -> None:
        self.title = int(ramp["node"]) + 1
        self.label = int(ramp["node"]) - 1
        self.mono = int(ramp["sublabel"])
        self.arrow = int(ramp["arrow"]) + 2
        self.header = max(40, kit.ceil4(self.title * 3))
        self.line = kit.ceil4(self.mono * 1.34)
        self.label_h = kit.ceil4(self.label * 1.4)
        self.example_line = kit.ceil4(self.mono * 1.6)


def _plan(
    tiers: list[dict[str, Any]], m: _Metrics, tier_w: int
) -> tuple[dict[str, list[list[str]]], dict[str, int], str]:
    """Wrapped field values per key (per tier) and the line count of each field row.

    Returns (wrapped, rows, problem): `problem` is a message when copy cannot fit `tier_w`."""
    inner = tier_w - 2 * INSET
    wrapped: dict[str, list[list[str]]] = {}
    rows: dict[str, int] = {}
    for key, _label in FIELDS:
        if not any(key in t.get("fields", {}) for t in tiers):
            continue
        per: list[list[str]] = []
        for t in tiers:
            value = t.get("fields", {}).get(key, "")
            lines = _wrap(value, m.mono, inner) if value else []
            if lines is None or len(lines) > 2:
                return {}, {}, f"the {key} of tier {t['id']!r} needs more than two {inner}px lines"
            per.append(lines)
        wrapped[key] = per
        rows[key] = max(1, max(len(x) for x in per))
    for t in tiers:
        if kit.width(t["name"], m.title, "sans") + 16 > tier_w:
            return {}, {}, f"tier name {t['name']!r} is wider than its {tier_w}px card"
        for text in [t.get("bucket", ""), *t.get("example", [])]:
            if kit.width(text, m.mono, "mono") > inner:
                return {}, {}, f"{text!r} is wider than the {inner}px inside a tier card"
    return wrapped, rows, ""


def _tier_height(tiers: list[dict[str, Any]], m: _Metrics, rows: dict[str, int]) -> int:
    y = m.header + 8
    if any(t.get("bucket") for t in tiers):
        y += m.line + 16
    else:
        y += 8
    for key in rows:
        y += m.label_h + rows[key] * m.line + 12
    if any(t.get("example") for t in tiers):
        n = max(len(t.get("example", [])) for t in tiers)
        y += 12 + 12 + n * m.example_line
    return kit.ceil4(y + 16)


# ---------------------------------------------------------------- layout


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    block = _block(spec)
    tiers = _tiers(spec)
    paths: list[dict[str, Any]] = block.get("paths", [])
    m = _Metrics(ramp)
    n = len(tiers)
    tier_w = TIER_FIT if fit else int(kit.rhythm(area.w, n, TIER_MAX, GAP))
    if tier_w < TIER_MIN:
        raise kit.over_capacity(
            f"{n} tiers leave {tier_w}px per card; a tier card needs at least {TIER_MIN}px",
            "use doc-wide or fit, or fewer tiers",
            pointer="/medallion/tiers",
        )
    wrapped, rows, problem = _plan(tiers, m, tier_w)
    if problem:
        raise kit.over_capacity(
            problem, "use doc-wide or fit, or shorter copy (text never shrinks)", "/medallion/tiers"
        )
    stride = tier_w + GAP
    for p in block.get("promotions", []):
        lw = kit.width(p["label"].upper(), m.arrow, "mono", 0.06) + 8
        if lw > stride - 2 * PORT_SPLIT - 24:
            raise kit.over_capacity(
                f"promotion label {p['label']!r} needs {lw:.0f}px; the arc between two tiers spans "
                f"{stride - 2 * PORT_SPLIT}px",
                "shorten the verb (≤ 14 characters, e.g. AGGREGATE) or use doc-wide",
                "/medallion/promotions",
            )
    tier_h = _tier_height(tiers, m, rows)
    total_h = ARC_BAND + tier_h + (PATH_GAP + PATH_H if paths else 0)
    strip_w = n * tier_w + (n - 1) * GAP
    if not fit and total_h > area.h:
        raise kit.over_capacity(
            f"the medallion needs {total_h}px; the content area is {area.h:.0f}px tall",
            "use doc-wide, a taller preset or fit, or drop the path cards",
        )
    x0 = area.x if fit else kit.round4(area.x + (area.w - strip_w) / 2)
    top = area.y if fit else kit.round4(area.y + (area.h - total_h) / 2)
    tier_y = top + ARC_BAND

    for i, _t in enumerate(tiers):
        _tier(page, theme, m, tiers, i, Box(x0 + i * stride, tier_y, tier_w, tier_h), wrapped, rows)
    _promotions(page, theme, m, tier_y)
    if paths:
        _paths(page, theme, m, paths, x0, tier_y + tier_h + PATH_GAP, strip_w)


def _tier(
    page: Page,
    theme: Theme,
    m: _Metrics,
    tiers: list[dict[str, Any]],
    i: int,
    box: Box,
    wrapped: dict[str, list[list[str]]],
    rows: dict[str, int],
) -> None:
    t = tiers[i]
    nid = t["id"]
    style = tier_style(tiers, i)
    looks: dict[str, tuple[kit.Colour, kit.Colour, kit.Colour, float, str]] = {
        "outer": (("muted", 0.10), "nodeFill", "muted", 1.0, ""),
        "default": (("ink", 0.05), "nodeFill", "ink", 1.0, ""),
        "focal": (("accent", 0.15), ("accent", 0.08), "accent", 1.6, ""),
        "cold": (("muted", 0.20), "paper2", "muted", 1.0, "5 3"),
    }
    header, body, stroke, width, dashed = looks[style]
    pay: kit.Colour = "accent" if style == "focal" else "muted"
    pn = page.nodes[nid]
    pn.box = box
    pn.style = _tables.table_style(
        theme,
        header=header,
        body=body,
        stroke=stroke,
        start=m.header,
        stroke_width=width,
        dashed=dashed,
        align="center",
    )
    pn.label = _tables.name_html(theme, t["name"], m.title)
    inner = box.w - 2 * INSET
    y = m.header + 8

    def text(cid: str, b: Box, label: str, **kw: Any) -> None:
        html = bool(kw.pop("html", False))
        page.extras.append(
            ExtraCell(
                f"{nid}-{cid}",
                kw.pop("role", "tier-text"),
                b,
                label=label,
                html=html,
                parent=nid,
                style=kit.text_style(theme, **kw),
            )
        )

    if any(x.get("bucket") for x in tiers):
        if t.get("bucket"):
            text("bucket", Box(INSET, y, inner, m.line), t["bucket"], family="mono", size=m.mono, color=pay)
        y += m.line + 16
    else:
        y += 8
    for key, label in FIELDS:
        if key not in rows:
            continue
        lines = wrapped[key][i]
        if lines:
            text(
                f"{key}-label",
                Box(INSET, y, inner, m.label_h),
                label,
                family="sans",
                size=m.label,
                color="ink",
                bold=True,
                align="left",
            )
            text(
                f"{key}",
                Box(INSET, y + m.label_h, inner, len(lines) * m.line),
                kit.text_html(lines, line_height=round(m.line / m.mono, 2)),
                html=True,
                family="mono",
                size=m.mono,
                color="muted",
                align="left",
                valign="top",
            )
        y += m.label_h + rows[key] * m.line + 12
    example = t.get("example", [])
    if example:
        # The example section sits on the bottom of the card, whatever the field rows took.
        most = max(len(x.get("example", [])) for x in tiers)
        ey = box.h - 16 - most * m.example_line - 12
        label = str(_block(page.spec).get("exampleLabel", "Example")).upper()
        text(
            "example-label",
            Box(INSET, ey, inner, 12),
            kit.tracked(label, 0.08),
            html=True,
            role="eyebrow",
            family="mono",
            size=8,
            color="soft",
            align="left",
        )
        text(
            "example",
            Box(INSET, ey + 12, inner, len(example) * m.example_line),
            kit.text_html(example, line_height=round(m.example_line / m.mono, 2)),
            html=True,
            family="mono",
            size=m.mono,
            color=pay,
            align="left",
            valign="top",
        )


def _promotions(page: Page, theme: Theme, m: _Metrics, tier_y: float) -> None:
    peak = tier_y - ARC_RISE
    for pe in page.edges:
        e = pe.edge
        sb, db = page.nodes[e.src].box, page.nodes[e.dst].box
        sx, dx = sb.cx + PORT_SPLIT, db.cx - PORT_SPLIT
        pe.src_port = Port("top", sx, tier_y, round((sx - sb.x) / sb.w, 4), 0.0)
        pe.dst_port = Port("top", dx, tier_y, round((dx - db.x) / db.w, 4), 0.0)
        # A quadratic spline through these points (draw.io `curved=1`): it leaves and lands
        # vertically and peaks exactly at the middle of the top segment.
        pe.path = [(sx, tier_y), (sx, peak), (dx, peak), (dx, tier_y)]
        pe.label_param = 0.0
        pe.label_offset = (0.0, float(ARC_LABEL))
        accent = e.kind == "accent"
        pe.style_overrides = [
            ("edgeStyle", "none"),
            ("curved", "1"),
            ("rounded", "0"),
            ("strokeWidth", "1.6" if accent else "1.4"),
            ("fontColor", theme.c("accent" if accent else "muted")),
            ("fontSize", str(m.arrow)),
        ]
    page.prerouted = True


def _paths(
    page: Page, theme: Theme, m: _Metrics, paths: list[dict[str, Any]], x0: float, y: float, strip_w: float
) -> None:
    n = len(paths)
    w = int((strip_w - (n - 1) * GAP) / n // 4) * 4
    for k, p in enumerate(paths):
        cid = f"path-{k + 1}"
        page.extras.append(
            ExtraCell(
                cid,
                "path-card",
                Box(x0 + k * (w + GAP), y, w, PATH_H),
                style=kit.box_style(theme, fill="nodeFill", stroke=("ink", 0.20), radius=6),
            )
        )
        tag = p["tag"].upper()
        chip_w = kit.ceil4(kit.width(tag, 8, "mono", 0.08) + 16)
        page.extras.append(
            ExtraCell(
                f"{cid}-tag",
                "tag",
                Box(12, 8, chip_w, 12),
                label=kit.tracked(tag, 0.08),
                html=True,
                parent=cid,
                style=kit.box_style(
                    theme,
                    fill="none",
                    stroke=("ink", 0.30),
                    stroke_width=0.8,
                    radius=2,
                    extra=[
                        ("fontFamily", theme.font("mono")),
                        ("fontSize", "8"),
                        ("fontColor", theme.c("ink")),
                        ("align", "center"),
                        ("verticalAlign", "middle"),
                        ("spacing", "0"),
                    ],
                ),
            )
        )
        tx = 12 + chip_w + 16
        tw = w - tx - 12
        if kit.width(p["title"], m.label, "sans") > tw or kit.width(p.get("sub", ""), m.mono, "mono") > tw:
            raise kit.over_capacity(
                f"path card {p['tag']!r} is {w}px wide; its title or sub does not fit",
                "use doc-wide or fit, or shorter path copy",
                f"/medallion/paths/{k}",
            )
        page.extras.append(
            ExtraCell(
                f"{cid}-title",
                "path-title",
                Box(tx, 8, tw, 20),
                label=p["title"],
                parent=cid,
                style=kit.text_style(
                    theme, family="sans", size=m.label, color="ink", bold=True, align="left"
                ),
            )
        )
        if p.get("sub"):
            page.extras.append(
                ExtraCell(
                    f"{cid}-sub",
                    "path-sub",
                    Box(tx, 28, tw, 16),
                    label=p["sub"],
                    parent=cid,
                    style=kit.text_style(theme, family="mono", size=m.mono, color="muted", align="left"),
                )
            )


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    """Re-check on the emitted file: one focal tier, promotions run left to right between
    neighbours, and the promotion into the focal tier is the accent one."""
    out: list[Finding] = []
    tiers = sorted(
        (c for c in page.cells.values() if c.role == "tier" and c.abs_box is not None),
        key=lambda c: c.abs_box.x if c.abs_box else 0.0,
    )
    focal = [c for c in tiers if c.attrs.get("dd-focal") == "1"]
    if len(focal) > 1:
        out.append(
            Finding(
                "LR-Y-medallion-001",
                f"{len(focal)} focal tiers; a medallion has exactly one",
                cell=focal[1].id,
            )
        )
    order = {c.id: i for i, c in enumerate(tiers)}
    for c in page.cells.values():
        if not c.edge or c.attrs.get("dd-deco") == "1" or c.source not in order or c.target not in order:
            continue
        if order[c.target] != order[c.source] + 1:
            out.append(
                Finding(
                    "LR-Y-medallion-002",
                    "promotion does not run left to right between neighbouring tiers",
                    cell=c.id,
                )
            )
        into_focal = page.cells[c.target].attrs.get("dd-focal") == "1"
        if into_focal != (c.attrs.get("dd-kind") == "accent"):
            out.append(
                Finding(
                    "LR-Y-medallion-007",
                    "the promotion into the focal tier, and only that one, is accent",
                    cell=c.id,
                    severity="warn",
                )
            )
    return out
