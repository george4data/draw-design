"""Database schema: physical tables with typed columns and column-to-column foreign keys
(PRD §12.4 #14, reference type-db-schema.md).

Spec block `dbSchema.tables[]` → one node per table (a draw.io swimlane: `schema.table` header with
a TABLE tag, fixed 24px column rows with constraint chips and the SQL type, optional overflow row
and INDEXES compartment); `dbSchema.foreignKeys[]` → one edge per FK that leaves the source column
row and enters the referenced column row (port fractions at row height). Tables outside the default
schema are grouped in a zone per schema. Accent: the one `ON DELETE CASCADE` key and the header of
the table the delete cascades into.
"""

from __future__ import annotations

from typing import Any

from ddraw.errors import DDError, Finding
from ddraw.ir import Box, ExtraCell, Legend, LegendSwatch, Page, PEdge, PNode, Port
from ddraw.layout import kit, layered
from ddraw.layout.types import _tables as tb
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec, Zone
from ddraw.theme.model import Theme

BLOCK = "dbSchema"
HEADER = 40
ROW = 24
TOP = 4  # header → first row
PAD = 16
CHIP_W, CHIP_H, CHIP_GAP = 24, 16, 4
TAG_W = 44
MIN_W = 200
MAX_ROWS = 8
MAX_INDEXES = 3
IDX_ROW = 20
CHIPS = ("PK", "FK", "UQ", "NN")
ON_DELETE = {
    "cascade": "ON DELETE CASCADE",
    "restrict": "ON DELETE RESTRICT",
    "set-null": "ON DELETE SET NULL",
    "set-default": "ON DELETE SET DEFAULT",
    "no-action": "ON DELETE NO ACTION",
}


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _tables(spec: Spec) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = _block(spec)["tables"]
    return out


def _fks(spec: Spec) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = _block(spec).get("foreignKeys", [])
    return out


def _ref(ref: str) -> tuple[str, str]:
    table, _, column = ref.partition(".")
    return table, column


def _schema(t: dict[str, Any]) -> str:
    name = str(t["name"])
    return name.split(".", 1)[0] if "." in name else ""


def _default_schema(spec: Spec) -> str:
    return str(_block(spec).get("defaultSchema", "public"))


def _accent_fk(spec: Spec) -> int | None:
    """Index of the destructive FK that carries the accent (the only cascade, or the focal one)."""
    fks = _fks(spec)
    cascades = [i for i, f in enumerate(fks) if f.get("onDelete") == "cascade"]
    flagged = [i for i in cascades if fks[i].get("focal")]
    if len(flagged) == 1:
        return flagged[0]
    if len(cascades) == 1 and not flagged:
        return cascades[0]
    return None


def prepare(spec: Spec) -> None:
    default = _default_schema(spec)
    schemas: list[str] = []
    for t in _tables(spec):
        s = _schema(t)
        if s and s != default and s not in schemas:
            schemas.append(s)
    spec.zones = [Zone(id=f"schema-{s.lower()}", label=s, index=i) for i, s in enumerate(schemas)]
    accent = _accent_fk(spec)
    focal_table = _ref(_fks(spec)[accent]["from"])[0] if accent is not None else ""
    spec.nodes = [
        Node(
            id=t["id"],
            label=t["name"],
            role="backend",
            focal=t["id"] == focal_table,
            zone=f"schema-{_schema(t).lower()}" if _schema(t) in schemas else "",
            place=dict(t.get("place", {})),
            index=i,
        )
        for i, t in enumerate(_tables(spec))
    ]
    spec.edges = [
        Edge(
            id=f.get("id") or f"fk-{i + 1}",
            src=_ref(f["from"])[0],
            dst=_ref(f["to"])[0],
            label=ON_DELETE.get(f.get("onDelete", ""), ""),
            kind="accent" if i == accent else "default",
            index=i,
        )
        for i, f in enumerate(_fks(spec))
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    if spec.raw.get("nodes") or spec.raw.get("edges") or spec.raw.get("zones"):
        out.append(
            Finding(
                "LR-Y-db-schema-004",
                "database schemas take dbSchema.tables and dbSchema.foreignKeys, not nodes / edges / zones",
                pointer="/nodes",
                fix="move tables into dbSchema.tables; schema groups follow from the schema.table names",
            )
        )
    tables = {t["id"]: t for t in _tables(spec)}
    for i, t in enumerate(_tables(spec)):
        cols = t["columns"]
        if len(cols) > MAX_ROWS:
            out.append(
                Finding(
                    "LR-Y-db-schema-001",
                    f"table {t['id']!r} shows {len(cols)} columns; at most {MAX_ROWS}",
                    pointer=f"/{BLOCK}/tables/{i}/columns",
                    fix='keep the columns the story needs and set "more": <hidden count>',
                )
            )
        if "." not in t["name"]:
            out.append(
                Finding(
                    "LR-Y-db-schema-006",
                    f"table name {t['name']!r} has no schema",
                    pointer=f"/{BLOCK}/tables/{i}/name",
                    severity="warn",
                    fix="write the physical name as schema.table (public.orders)",
                )
            )
        if len(t.get("indexes", [])) > MAX_INDEXES:
            out.append(
                Finding(
                    "LR-Y-db-schema-007",
                    f"table {t['id']!r} lists {len(t['indexes'])} indexes; at most {MAX_INDEXES}",
                    pointer=f"/{BLOCK}/tables/{i}/indexes",
                    severity="warn",
                    fix="list only the indexes that matter to the story",
                )
            )
        if len(cols) >= 4 and all(len(c.get("constraints", [])) >= 2 for c in cols):
            out.append(
                Finding(
                    "LR-Y-db-schema-008",
                    f"every column of {t['id']!r} carries two or more constraint chips",
                    pointer=f"/{BLOCK}/tables/{i}/columns",
                    severity="warn",
                    fix="keep the chips that matter (PK, FK, UQ); NN on everything is noise",
                )
            )
        names = [c["name"] for c in cols]
        for j, name in enumerate(names):
            if name in names[:j]:
                out.append(
                    Finding(
                        "LR-Y-db-schema-002",
                        f"column {name!r} appears twice in {t['id']!r}",
                        pointer=f"/{BLOCK}/tables/{i}/columns/{j}/name",
                    )
                )
    for i, f in enumerate(_fks(spec)):
        for end in ("from", "to"):
            table, column = _ref(f[end])
            if table not in tables:
                out.append(
                    Finding(
                        "LR-Y-db-schema-002",
                        f"foreign key {end} {f[end]!r}: no table {table!r}",
                        pointer=f"/{BLOCK}/foreignKeys/{i}/{end}",
                    )
                )
            elif column not in {c["name"] for c in tables[table]["columns"]}:
                out.append(
                    Finding(
                        "LR-Y-db-schema-002",
                        f"foreign key {end} {f[end]!r}: {table!r} shows no column {column!r}",
                        pointer=f"/{BLOCK}/foreignKeys/{i}/{end}",
                        fix="FKs anchor column to column; list the column in the table",
                    )
                )
        if not f.get("onDelete"):
            out.append(
                Finding(
                    "LR-Y-db-schema-003",
                    f"foreign key {f['from']} → {f['to']} has no referential action",
                    pointer=f"/{BLOCK}/foreignKeys/{i}",
                    severity="warn",
                    fix='add "onDelete": "restrict" | "cascade" | "set-null"; reviewers look for it',
                )
            )
    cascades = [i for i, f in enumerate(_fks(spec)) if f.get("onDelete") == "cascade"]
    if len(cascades) > 1 and _accent_fk(spec) is None:
        out.append(
            Finding(
                "LR-Y-db-schema-005",
                f"{len(cascades)} ON DELETE CASCADE keys; accent marks one",
                pointer=f"/{BLOCK}/foreignKeys/{cascades[0]}",
                fix='mark the destructive key the figure is about with "focal": true',
            )
        )
    return out


def _chips(spec: Spec, t: dict[str, Any], c: dict[str, Any]) -> list[str]:
    given = [str(x) for x in c.get("constraints", [])]
    fk_cols = {_ref(f["from"]) for f in _fks(spec)}
    if (t["id"], c["name"]) in fk_cols and "FK" not in given:
        given.append("FK")
    return [x for x in CHIPS if x in given]


def _measure(spec: Spec, t: dict[str, Any], ramp: dict[str, Any]) -> tuple[float, float, float]:
    """(name column width, chip column width, type column width)."""
    name_px, sub_px = int(ramp["node"]), int(ramp["sublabel"])
    cols = t["columns"]
    name_w = max(kit.width(c["name"], name_px, "sans") for c in cols)
    n_chips = max(len(_chips(spec, t, c)) for c in cols)
    chip_w = n_chips * (CHIP_W + CHIP_GAP) - CHIP_GAP if n_chips else 0
    type_w = max(kit.width(c["type"], sub_px, "mono") for c in cols)
    return name_w, chip_w, type_w


def _rows_h(t: dict[str, Any]) -> int:
    return TOP + ROW * (len(t["columns"]) + (1 if t.get("more") else 0)) + 4


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    name_px, sub_px = int(ramp["node"]), int(ramp["sublabel"])
    out: dict[str, PNode] = {}
    for n, t in zip(spec.nodes, _tables(spec), strict=True):
        name_w, chip_w, type_w = _measure(spec, t, ramp)
        body = PAD + name_w + 16 + chip_w + 16 + type_w + PAD
        head = PAD + kit.width(t["name"], name_px, "sans") + 16 + TAG_W + PAD
        idx = max((kit.width(x, sub_px, "mono") for x in t.get("indexes", [])), default=0) + 2 * PAD
        w = max(MIN_W, tb.ceil8(max(body, head, idx)))
        h = HEADER + _rows_h(t)
        if t.get("indexes"):
            h += 8 + 16 + IDX_ROW * len(t["indexes"]) + 8
        out[n.id] = PNode(node=n, box=Box(0, 0, w, tb.ceil8(h)), treatment="focal" if n.focal else "backend")
    return out


def _row_y(t: dict[str, Any], column: str) -> float:
    """Row centre (relative to the table box) of a column."""
    k = [c["name"] for c in t["columns"]].index(column)
    return HEADER + TOP + ROW * k + ROW / 2


def _ports(page: Page) -> Any:
    spec = page.spec
    tables = {t["id"]: t for t in _tables(spec)}

    def assign(edges: list[PEdge]) -> None:
        ends: dict[tuple[str, str, float], list[tuple[PEdge, bool]]] = {}
        load: dict[tuple[str, str], int] = {}
        plan: list[tuple[PEdge, str, str, str, str, tuple[str, str] | None]] = []
        for pe, f in zip(edges, _fks(spec), strict=True):
            (st, sc), (dt, dc) = _ref(f["from"]), _ref(f["to"])
            s, d = page.nodes[st].box, page.nodes[dt].box
            sides: tuple[str, str] | None = None
            if d.x >= s.right + 16:
                sides = ("right", "left")
            elif d.right <= s.x - 16:
                sides = ("left", "right")
            if sides:
                load[(st, sides[0])] = load.get((st, sides[0]), 0) + 1
                load[(dt, sides[1])] = load.get((dt, sides[1]), 0) + 1
            plan.append((pe, st, sc, dt, dc, sides))
        for pe, st, sc, dt, dc, sides in plan:
            if sides is None:  # stacked tables: a C-shaped route on the quieter side
                side = min(
                    ("right", "left"),
                    key=lambda x: (load.get((st, x), 0) + load.get((dt, x), 0), x != "right"),
                )
                sides = (side, side)
                load[(st, side)] = load.get((st, side), 0) + 1
                load[(dt, side)] = load.get((dt, side), 0) + 1
            ends.setdefault((st, sides[0], _row_y(tables[st], sc)), []).append((pe, True))
            ends.setdefault((dt, sides[1], _row_y(tables[dt], dc)), []).append((pe, False))
        for (tid, side, ry), items in ends.items():
            box = page.nodes[tid].box
            n = len(items)
            for k, (pe, is_src) in enumerate(sorted(items, key=lambda it: it[0].edge.index)):
                y = box.y + ry + kit.round4((k - (n - 1) / 2) * (16 if n == 2 else 12))
                port = Port(
                    side, box.right if side == "right" else box.x, y, 1.0 if side == "right" else 0.0, 0.0
                )
                port.fy = round((y - box.y) / box.h, 4)
                if is_src:
                    pe.src_port = port
                else:
                    pe.dst_port = port

    return assign


def _legend_entries(page: Page) -> list[tb.LegendEntry]:
    out = [tb.LegendEntry("TABLE", "box:backend", "backend")]
    if any(pn.node.focal for pn in page.nodes.values()):
        out.append(tb.LegendEntry("CASCADE TARGET", "head:accent", "focal"))
    if page.spec.zones:
        out.append(tb.LegendEntry("SCHEMA GROUP", "zone"))
    out.append(tb.LegendEntry("CONSTRAINT CHIP", "chip:PK"))
    if page.edges:
        out.append(tb.LegendEntry("FOREIGN KEY (COLUMN TO COLUMN)", "line:default", "default"))
    if any(pe.edge.kind == "accent" for pe in page.edges):
        out.append(tb.LegendEntry("DESTRUCTIVE DELETE (CASCADE)", "line:accent", "accent"))
    return out


def _glyph(theme: Theme, e: tb.LegendEntry) -> list[LegendSwatch]:
    if e.glyph != "head:accent":
        return []
    return [LegendSwatch(kit.box_style(theme, fill=("accent", 0.10), stroke="ink", radius=2))]


def legend_items(page: Page) -> Legend:
    return tb.page_legend(page, _legend_entries(page), _glyph)


def _draw_table(page: Page, t: dict[str, Any]) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    name_px, sub_px = int(ramp["node"]), int(ramp["sublabel"])
    pn = page.nodes[t["id"]]
    nid, w = t["id"], pn.box.w
    pn.style = tb.table_style(
        theme,
        header=("accent", 0.10) if pn.node.focal else ("ink", 0.03),
        body="nodeFill",
        stroke="ink",
        start=HEADER,
    )
    pn.label = tb.name_html(theme, t["name"], name_px)
    page.extras.append(tb.chip(theme, f"{nid}-tag", nid, Box(w - PAD - TAG_W, 12, TAG_W, 16), "TABLE"))
    page.extras.append(tb.rule(theme, f"{nid}-divider", nid, HEADER, w, ("ink", 0.20)))
    name_w, _, _ = _measure(spec, t, ramp)
    chip_x = kit.ceil4(PAD + name_w + 16)
    y = HEADER + TOP
    for j, c in enumerate(t["columns"]):
        rid = f"{nid}-c{j + 1}"
        if j % 2 == 1:
            page.extras.append(
                ExtraCell(
                    f"{rid}-band",
                    "row-band",
                    Box(1, y, w - 2, ROW),
                    parent=nid,
                    mark=True,
                    style=kit.box_style(theme, fill=("ink", 0.02), stroke="none", radius=0),
                )
            )
        page.extras.append(
            tb.text_cell(
                theme,
                f"{rid}-name",
                nid,
                Box(PAD, y, chip_x - PAD, ROW),
                c["name"],
                family="sans",
                size=name_px,
                colour="ink",
            )
        )
        for k, label in enumerate(_chips(spec, t, c)):
            page.extras.append(
                tb.chip(
                    theme,
                    f"{rid}-{label.lower()}",
                    nid,
                    Box(chip_x + k * (CHIP_W + CHIP_GAP), y + 4, CHIP_W, CHIP_H),
                    label,
                )
            )
        tw = kit.ceil4(kit.width(c["type"], sub_px, "mono") + 4)
        page.extras.append(
            tb.text_cell(
                theme,
                f"{rid}-type",
                nid,
                Box(w - PAD - tw, y, tw, ROW),
                c["type"],
                size=sub_px,
                colour="muted",
                align="right",
            )
        )
        y += ROW
    if t.get("more"):
        n = int(t["more"])
        page.extras.append(
            tb.text_cell(
                theme,
                f"{nid}-more",
                nid,
                Box(PAD, y, w - 2 * PAD, ROW),
                f"+ {n} more column{'s' if n != 1 else ''}",
                size=sub_px,
                colour="muted",
            )
        )
        y += ROW
    y += 4
    if t.get("indexes"):
        page.extras.append(tb.rule(theme, f"{nid}-idx-divider", nid, y, w, ("ink", 0.20)))
        page.extras.append(
            tb.text_cell(
                theme,
                f"{nid}-idx-title",
                nid,
                Box(PAD, y + 8, w - 2 * PAD, 16),
                "",
                size=8,
                colour="soft",
                html=kit.tracked("INDEXES", 0.14),
            )
        )
        for k, name in enumerate(t["indexes"]):
            page.extras.append(
                tb.text_cell(
                    theme,
                    f"{nid}-idx-{k + 1}",
                    nid,
                    Box(PAD, y + 24 + k * IDX_ROW, w - 2 * PAD, IDX_ROW),
                    name,
                    size=sub_px,
                    colour="muted",
                )
            )


def _spread(page: Page, region: Box, fit: bool) -> None:
    """Widen the channels between table columns (LR) so long referential-action labels fit beside
    the connectors that run through them. Column widths never change; only the gaps do."""
    if page.direction not in ("LR", "RL"):
        return
    cols: list[list[str]] = []
    for nid, pn in sorted(page.nodes.items(), key=lambda kv: kv[1].box.cx):
        if cols and abs(page.nodes[cols[-1][0]].box.cx - pn.box.cx) < 1:
            cols[-1].append(nid)
        else:
            cols.append([nid])
    if len(cols) < 2:
        return
    col_of = {nid: k for k, col in enumerate(cols) for nid in col}
    left = [min(page.nodes[n].box.x for n in col) for col in cols]
    right = [max(page.nodes[n].box.right for n in col) for col in cols]
    gaps = [left[k + 1] - right[k] for k in range(len(cols) - 1)]
    users: list[list[float]] = [[] for _ in gaps]
    for pe in page.edges:
        a, b = sorted((col_of[pe.edge.src], col_of[pe.edge.dst]))
        lw = kit.width(pe.edge.label, page.ramp["arrow"], "mono", 0.06) + 8
        # a stacked pair (same column) takes a C-shaped route through one of its two channels
        span = range(a, b) if a != b else range(max(a - 1, 0), min(a + 1, len(gaps)))
        for k in span:
            users[k].append(lw)
    want = [
        float(tb.ceil8(max(u) + 48 + 24 * (len(u) - 1))) if u else g for u, g in zip(users, gaps, strict=True)
    ]
    want = [max(w, g) for w, g in zip(want, gaps, strict=True)]
    widths = sum(r - lft for lft, r in zip(left, right, strict=True))
    if not fit:
        room = region.w - widths
        if sum(want) > room:
            extra = room - sum(gaps)
            if extra <= 0:
                return
            grow = [w - g for w, g in zip(want, gaps, strict=True)]
            scale = extra / sum(grow)
            want = [g + int(d * scale // 8 * 8) for g, d in zip(gaps, grow, strict=True)]
    x = left[0]
    shifts = []
    for k in range(len(cols)):
        shifts.append(x - left[k])
        if k < len(gaps):
            x += (right[k] - left[k]) + want[k]
    if not fit:
        total = sum(r - lft for lft, r in zip(left, right, strict=True)) + sum(want)
        start = kit.round4(region.x + (region.w - total) / 2)
        shifts = [sh + start - left[0] for sh in shifts]
    for k, col in enumerate(cols):
        for nid in col:
            pn = page.nodes[nid]
            pn.box = pn.box.moved(kit.round4(shifts[k]), 0)
    page.zones = layered.build_zones(page.spec, page.nodes, True)


def _align(page: Page, region: Box) -> None:
    """Slide tables vertically so FK rows line up and connectors run straight.

    The accent key goes first, then the others in order. Each table moves at most once; the one
    with fewer keys moves. A move is kept only if the table stays in the region, keeps a 24px gap
    to every other table, and the schema zones stay clear of each other."""
    spec = page.spec
    assign = _ports(page)
    degree: dict[str, int] = {}
    for pe in page.edges:
        for nid in (pe.edge.src, pe.edge.dst):
            degree[nid] = degree.get(nid, 0) + 1
    pinned: set[str] = set()
    lr = page.direction in ("LR", "RL")
    order = sorted(page.edges, key=lambda pe: (pe.edge.kind != "accent", pe.edge.index))
    for pe in order:
        assign(page.edges)
        sp, dp = pe.src_port, pe.dst_port
        if sp is None or dp is None or sp.side == dp.side:
            continue
        dy = sp.y - dp.y
        src, dst = pe.edge.src, pe.edge.dst
        if dy == 0:
            pinned |= {src, dst}
            continue
        if dy % 4:
            continue
        moves = [(dst, dy), (src, -dy)]
        moves.sort(key=lambda m: (m[0] in pinned, degree[m[0]], m[0] != dst))
        for nid, shift in moves:
            if nid in pinned:
                continue
            pn = page.nodes[nid]
            old = pn.box
            new = old.moved(0, shift)
            if new.y < region.y or new.bottom > region.bottom:
                continue
            others = [o.box.inflate(24) for k, o in page.nodes.items() if k != nid]
            if any(new.intersects(b) for b in others):
                continue
            pn.box = new
            try:
                zones = layered.build_zones(spec, page.nodes, lr)
                layered.check_zone_overlap(zones, page.nodes)
            except DDError:
                pn.box = old
                continue
            if any(z.box.y < region.y or z.box.bottom > region.bottom for z in zones.values()):
                pn.box = old
                continue
            page.zones = zones
            pinned |= {src, dst}
            break


def layout(page: Page, area: Box, fit: bool) -> None:
    spec = page.spec
    region = area
    # Rank referenced (parent) tables first: FKs point from child to parent.
    tb.place(page, region, fit, {pe.edge.id for pe in page.edges})
    _spread(page, region, fit)
    _align(page, region)
    for t in _tables(spec):
        _draw_table(page, t)
    theme = kit.theme_of(page)
    for pe in page.edges:
        if pe.edge.kind == "accent":
            pe.style_overrides = [("fontColor", theme.c("accent"))]
    tb.route(page, tb.route_bounds(page, region, fit), _ports(page))


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    """Every FK edge attaches at row height (not at a box corner or the header)."""
    out: list[Finding] = []
    for c in page.cells.values():
        if not c.edge or c.attrs.get("dd-role") != "edge":
            continue
        for key, end in (("exitY", c.source), ("entryY", c.target)):
            cell = page.cells.get(end)
            if cell is None or cell.abs_box is None or key not in c.style:
                continue
            y = float(c.style[key]) * cell.abs_box.h
            if y < HEADER:
                out.append(
                    Finding(
                        "LR-Y-db-schema-009",
                        "foreign key attaches to the table header, not to a column row",
                        cell=c.id,
                        severity="warn",
                        fix="FK lines anchor column to column",
                    )
                )
                break
    return out
