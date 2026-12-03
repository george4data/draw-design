"""Kanban: a census of work in progress by state (PRD §12.4 #17, reference type-kanban.md).

Spec block `kanban.columns[].cards[]` → one node per card (so callouts and the accent budget work).
Column fills, headers, WIP chips, header rules, the blocked accent bar and the `+N more` count card
are decoration. A board has no connectors at all.
"""

from __future__ import annotations

from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec

BLOCK = "kanban"
COL_W = 240
COL_MIN = 176
GUTTER = 32
HEAD = 48
PAD = 16
CARD_H = 56
MORE_H = 40
CARD_GAP = 12
MAX_CARDS = 4  # per column
MAX_TOTAL = 12
MAX_ACCENT = 2  # blocked cards + over-limit chips
STATES = {"default": "backend", "blocked": "security", "waiting": "optional", "done": "store"}
LEGEND = [
    ("backend", "DEFAULT"),
    ("security", "BLOCKED"),
    ("optional", "WAITING / EXTERNAL"),
    ("store", "DONE"),
]


def _columns(spec: Spec) -> list[dict[str, Any]]:
    cols: list[dict[str, Any]] = spec.raw[BLOCK]["columns"]
    return cols


def _count(col: dict[str, Any]) -> int:
    return len(col.get("cards", [])) + int(col.get("more", 0))


def _over(col: dict[str, Any]) -> bool:
    return "limit" in col and _count(col) > int(col["limit"])


def _sub(card: dict[str, Any]) -> str:
    return " · ".join(x for x in (card.get("ticket", ""), card.get("owner", "")) if x)


def prepare(spec: Spec) -> None:
    nodes: list[Node] = []
    for c in _columns(spec):
        for card in c.get("cards", []):
            state = card.get("state", "default")
            nodes.append(
                Node(
                    id=card["id"],
                    label=card["title"],
                    sublabel=_sub(card),
                    role="card",
                    focal=state == "blocked",
                    meta={"column": c["id"], "state": state},
                    index=len(nodes),
                )
            )
    spec.nodes = nodes


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    cols = _columns(spec)
    total = 0
    for i, c in enumerate(cols):
        cards = c.get("cards", [])
        total += len(cards)
        if len(cards) > MAX_CARDS:
            out.append(
                Finding(
                    "LR-Y-kanban-001",
                    f"column {c['id']!r} lists {len(cards)} cards; at most {MAX_CARDS} per column",
                    pointer=f"/{BLOCK}/columns/{i}/cards",
                    fix=f"keep the {MAX_CARDS} that matter and fold the rest into more: <n> (a +N more card)",
                )
            )
        inner = 0 < i < len(cols) - 1
        if inner and "limit" not in c:
            out.append(
                Finding(
                    "LR-Y-kanban-003",
                    f"in-process column {c['id']!r} has no WIP limit",
                    pointer=f"/{BLOCK}/columns/{i}",
                    severity="warn",
                    fix="add limit: <n>; only the entry queue and the terminal column show a bare count",
                )
            )
        if _over(c):
            out.append(
                Finding(
                    "LR-Y-kanban-007",
                    f"column {c['id']!r} is over its WIP limit ({_count(c)}/{c['limit']}); "
                    "its chip turns accent",
                    pointer=f"/{BLOCK}/columns/{i}/limit",
                    severity="info",
                )
            )
    if total > MAX_TOTAL:
        out.append(
            Finding(
                "LR-Y-kanban-002",
                f"{total} cards on the board; at most {MAX_TOTAL}",
                pointer=f"/{BLOCK}/columns",
                fix="aggregate quiet columns into a +N more card (more: <n>)",
            )
        )
    blocked = sum(1 for c in cols for card in c.get("cards", []) if card.get("state") == "blocked")
    over = sum(1 for c in cols if _over(c))
    if blocked + over > MAX_ACCENT:
        out.append(
            Finding(
                "LR-Y-kanban-004",
                f"{blocked} blocked cards and {over} over-limit columns are {blocked + over} accents; "
                f"at most {MAX_ACCENT}",
                pointer=f"/{BLOCK}/columns",
                fix="keep blocked on the one card that is actually stuck; accent everywhere reads as noise",
            )
        )
    if spec.edges or spec.raw.get("nodes"):
        out.append(
            Finding(
                "LR-Y-kanban-005",
                "a kanban board has no arrows or free nodes; it shows state, not flow",
                pointer="/edges" if spec.edges else "/nodes",
                fix="put every card in kanban.columns[].cards; for flow use swimlane or process",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, COL_W - 2 * PAD, CARD_H), treatment=STATES[n.meta["state"]])
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    used = {pn.treatment for pn in page.nodes.values()}
    if len(used) < 2:
        return [], []
    return [(k, label) for k, label in LEGEND if k in used], []


def _card_style(page: Page, state: str) -> str:
    theme = kit.theme_of(page)
    fill: kit.Colour
    stroke: kit.Colour
    dashed = ""
    if state == "blocked":
        fill, stroke, dashed = ("accent", 0.05), "accent", "4 4"
    elif state == "waiting":
        fill, stroke, dashed = ("ink", 0.02), ("ink", 0.20), "4 3"
    elif state == "done":
        fill, stroke = ("ink", 0.05), "muted"
    else:
        fill, stroke = "nodeFill", "ink"
    return kit.box_style(
        theme,
        fill=fill,
        stroke=stroke,
        radius=6,
        dashed=dashed,
        extra=[
            ("align", "left"),
            ("verticalAlign", "middle"),
            ("spacingLeft", "20" if state == "blocked" else "16"),
            ("spacingRight", "12"),
            ("fontColor", theme.c("ink")),
        ],
    )


def _card_label(page: Page, title: str, sub: str) -> str:
    theme, ramp = kit.theme_of(page), page.ramp
    name = (
        f'<div style="font-family:{theme.font("sans")};font-weight:600;font-size:{ramp["node"]}px;'
        f'line-height:1.25">{kit.esc(title)}</div>'
    )
    if not sub:
        return name
    return name + (
        f'<div style="font-family:{theme.font("mono")};font-size:{ramp["sublabel"]}px;line-height:1.3;'
        f'margin-top:4px;color:{theme.c("muted")}">{kit.esc(sub)}</div>'
    )


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    ramp = page.ramp
    cols = _columns(page.spec)
    n = len(cols)
    name_px, sub_px = int(ramp["node"]), int(ramp["sublabel"])
    col_w = float(COL_W) if fit else kit.rhythm(area.w, n, COL_W, GUTTER)
    gutter = GUTTER
    if col_w < COL_W and not fit:
        gutter = 24
        col_w = kit.rhythm(area.w, n, COL_W, gutter)
    if col_w < COL_MIN:
        raise kit.over_capacity(
            f"{n} columns are {col_w:.0f}px wide; a column needs at least {COL_MIN}px",
            "use doc-wide, slide-16x9 or fit, or fewer columns",
            pointer=f"/{BLOCK}/columns",
        )
    card_w = col_w - 2 * PAD
    for i, c in enumerate(cols):
        chip = _chip_text(c)
        chip_w = _chip_w(chip)
        if kit.width(c["label"], name_px, "sans") + chip_w + 8 > card_w:
            raise kit.over_capacity(
                f"column label {c['label']!r} and its WIP chip need more than {card_w:.0f}px",
                "shorten the column label or use a wider size",
                pointer=f"/{BLOCK}/columns/{i}/label",
            )
        for j, card in enumerate(c.get("cards", [])):
            need = max(kit.width(card["title"], name_px, "sans"), kit.width(_sub(card), sub_px, "mono")) + 32
            if need > card_w:
                raise kit.over_capacity(
                    f"card {card['id']!r} needs {need:.0f}px; cards are {card_w:.0f}px wide",
                    "shorten the title or use a wider size (doc-wide, fit)",
                    pointer=f"/{BLOCK}/columns/{i}/cards/{j}/title",
                )
    stack = max(
        len(c.get("cards", [])) * (CARD_H + CARD_GAP) + (MORE_H + CARD_GAP if c.get("more") else 0)
        for c in cols
    )
    col_h = HEAD + PAD + max(stack - CARD_GAP, CARD_H) + PAD
    if not fit and col_h > area.h:
        raise kit.over_capacity(
            f"the board needs {col_h}px; the content area is {area.h:.0f}px tall",
            "use a taller preset or fewer cards per column (more: <n>)",
        )
    board_w = n * col_w + (n - 1) * gutter
    x0 = kit.round4(area.x + (0 if fit else (area.w - board_w) / 2))
    top = kit.round4(area.y + (0 if fit else (area.h - col_h) / 2))

    radius_lg = int(theme.raw["radius"]["lg"])
    for i, c in enumerate(cols):
        cx = x0 + i * (col_w + gutter)
        over = _over(c)
        page.extras.append(
            ExtraCell(
                f"col-{c['id']}",
                "column",
                Box(cx, top, col_w, col_h),
                style=kit.box_style(theme, fill=("ink", 0.02), stroke="none", radius=radius_lg),
                z="back",
                user={"dd-column": c["id"]},
            )
        )
        chip = _chip_text(c)
        chip_w = _chip_w(chip)
        page.extras.append(
            ExtraCell(
                f"col-{c['id']}-label",
                "column-label",
                Box(cx + PAD, top, card_w - chip_w - 8, HEAD),
                label=c["label"],
                style=kit.text_style(
                    theme, family="sans", size=name_px, color="ink", bold=True, align="left"
                ),
            )
        )
        user = {"dd-count": str(_count(c))}
        if "limit" in c:
            user["dd-limit"] = str(c["limit"])
        if over:
            user["dd-accent"] = "1"
        page.extras.append(
            ExtraCell(
                f"col-{c['id']}-wip",
                "wip-chip",
                Box(cx + col_w - PAD - chip_w, top + 16, chip_w, 16),
                label=kit.tracked(chip, 0.08),
                html=True,
                style=kit.box_style(
                    theme,
                    fill="none",
                    stroke="accent" if over else ("ink", 0.30),
                    radius=2,
                    extra=[
                        ("fontFamily", theme.font("mono")),
                        ("fontSize", "8"),
                        ("fontColor", theme.c("accent" if over else "muted")),
                    ],
                ),
                user=user,
            )
        )
        page.extras.append(
            ExtraCell(
                f"col-{c['id']}-rule",
                "rule",
                Box(cx, top + HEAD - 4, col_w, 8),
                style=kit.line_style(theme, ("ink", 0.12), 0.8),
                z="back",
            )
        )
        y = top + HEAD + PAD
        for card in c.get("cards", []):
            state = card.get("state", "default")
            pn = page.nodes[card["id"]]
            pn.box = Box(cx + PAD, y, card_w, CARD_H)
            pn.style = _card_style(page, state)
            pn.label = _card_label(page, card["title"], _sub(card))
            if state == "blocked":
                page.extras.append(
                    ExtraCell(
                        f"{card['id']}-bar",
                        "blocked-bar",
                        Box(0, 0, 4, CARD_H),
                        parent=card["id"],
                        style=kit.box_style(theme, fill="accent", stroke="none", radius=0),
                    )
                )
            y += CARD_H + CARD_GAP
        more = int(c.get("more", 0))
        if more:
            page.extras.append(
                ExtraCell(
                    f"col-{c['id']}-more",
                    "more-card",
                    Box(cx + PAD, y, card_w, MORE_H),
                    label=kit.tracked(f"+{more} MORE", 0.14),
                    html=True,
                    style=kit.box_style(
                        theme,
                        fill="none",
                        stroke=("ink", 0.20),
                        radius=6,
                        dashed="2 3",
                        extra=[
                            ("fontFamily", theme.font("mono")),
                            ("fontSize", "8"),
                            ("fontColor", theme.c("muted")),
                        ],
                    ),
                    user={"dd-more": str(more)},
                )
            )


def _chip_text(col: dict[str, Any]) -> str:
    return f"{_count(col)}/{col['limit']}" if "limit" in col else str(_count(col))


def _chip_w(text: str) -> int:
    return max(32, kit.ceil4(kit.width(text, 8, "mono", 0.08) + 16))


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    blocked = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-role") == "card"
        and c.attrs.get("dd-focal") == "1"
        and c.attrs.get("dd-deco") != "1"
    ]
    chips = [c for c in page.cells.values() if c.attrs.get("dd-role") == "wip-chip"]
    over = [c for c in chips if c.attrs.get("dd-accent") == "1"]
    if len(blocked) + len(over) > MAX_ACCENT:
        out.append(
            Finding(
                "LR-Y-kanban-004",
                f"{len(blocked) + len(over)} accent elements (blocked cards + over-limit chips); "
                f"at most {MAX_ACCENT}",
                cell=(blocked + over)[MAX_ACCENT].id,
            )
        )
    for c in chips:
        count, limit = c.attrs.get("dd-count", ""), c.attrs.get("dd-limit", "")
        if not (count.isdigit() and limit.isdigit()):
            continue
        if (int(count) > int(limit)) != (c.attrs.get("dd-accent") == "1"):
            out.append(
                Finding(
                    "LR-Y-kanban-006",
                    f"WIP chip {count}/{limit} is "
                    f"{'not ' if int(count) > int(limit) else ''}flagged over limit",
                    cell=c.id,
                    fix="rebuild from the spec; the chip goes accent exactly when count > limit",
                )
            )
    return out
