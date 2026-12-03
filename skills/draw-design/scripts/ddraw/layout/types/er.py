"""ER / data model: entities with fields, relationships with cardinality (PRD §12.4 #5,
reference type-er.md).

Spec block `er.entities[]` → one node per entity (a draw.io swimlane: header band with the
`ENTITY` eyebrow and the name, one row per field); `er.relations[]` → one edge per relationship
with crow's-foot ends and the cardinality written on the line next to each box.
"""

from __future__ import annotations

from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, Legend, Page, PNode
from ddraw.layout import kit
from ddraw.layout.types import _tables as tb
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec

BLOCK = "er"
HEADER = 48
ROW = 20  # 24 on the presentation ramp, see _row()
PAD = 16
MIN_W = 160
MAX_FIELDS = 10
MARK_GAP = 12  # box edge → cardinality text (room for the crow's foot)

# cardinality token → draw.io crow's-foot marker
MARKER = {
    "1": "ERmandOne",
    "0..1": "ERzeroToOne",
    "N": "ERmany",
    "M": "ERmany",
    "*": "ERmany",
    "0..N": "ERzeroToMany",
    "0..*": "ERzeroToMany",
    "1..N": "ERoneToMany",
    "1..*": "ERoneToMany",
}
PREFIX = {"pk": "# ", "fk": "→ ", "pk+fk": "# → "}


def _row(ramp: dict[str, Any]) -> int:
    """Row pitch: 20px for 9px rows, 24px once the ramp's sublabel is larger (slides)."""
    return ROW if int(ramp["sublabel"]) <= 10 else ROW + 4


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _entities(spec: Spec) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = _block(spec)["entities"]
    return out


def _relations(spec: Spec) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = _block(spec).get("relations", [])
    return out


def _ends(r: dict[str, Any]) -> tuple[str, str]:
    a, _, b = str(r.get("cardinality", "1:N")).partition(":")
    return a, b


def prepare(spec: Spec) -> None:
    spec.nodes = [
        Node(
            id=e["id"],
            label=e["name"],
            role="backend",
            focal=bool(e.get("root", False)),
            place=dict(e.get("place", {})),
            index=i,
        )
        for i, e in enumerate(_entities(spec))
    ]
    spec.edges = [
        Edge(
            id=r.get("id") or f"rel-{i + 1}",
            src=r["from"],
            dst=r["to"],
            label=r.get("label", ""),
            index=i,
        )
        for i, r in enumerate(_relations(spec))
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-er-004",
                "ER diagrams take er.entities and er.relations, not nodes / edges",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="move the boxes into er.entities and the lines into er.relations",
            )
        )
    entities = _entities(spec)
    roots = [i for i, e in enumerate(entities) if e.get("root")]
    if len(roots) > 1:
        out.append(
            Finding(
                "LR-Y-er-001",
                f"{len(roots)} aggregate roots; accent marks the one central entity",
                pointer=f"/{BLOCK}/entities/{roots[1]}/root",
                fix="keep root: true on the one entity the model is organised around",
            )
        )
    related = {r["from"] for r in _relations(spec)} | {r["to"] for r in _relations(spec)}
    for i, e in enumerate(entities):
        fields = e.get("fields", [])
        keys = [f.get("key", "") for f in fields]
        if not e.get("join") and not any(k in ("pk", "pk+fk") for k in keys):
            out.append(
                Finding(
                    "LR-Y-er-002",
                    f"entity {e['id']!r} has no primary key field",
                    pointer=f"/{BLOCK}/entities/{i}/fields",
                    severity="warn",
                    fix='mark its identity with "key": "pk" (join tables may set "join": true instead)',
                )
            )
        if len(fields) > MAX_FIELDS:
            out.append(
                Finding(
                    "LR-Y-er-005",
                    f"entity {e['id']!r} lists {len(fields)} fields; at most {MAX_FIELDS}",
                    pointer=f"/{BLOCK}/entities/{i}/fields",
                    severity="warn",
                    fix="keep the fields the story needs; ER is a model, not the DDL (use db-schema)",
                )
            )
        seen: set[str] = set()
        for j, f in enumerate(fields):
            if f["name"] in seen:
                out.append(
                    Finding(
                        "LR-Y-er-006",
                        f"field {f['name']!r} appears twice in {e['id']!r}",
                        pointer=f"/{BLOCK}/entities/{i}/fields/{j}/name",
                    )
                )
            seen.add(f["name"])
        if any(k in ("fk", "pk+fk") for k in keys) and e["id"] not in related:
            out.append(
                Finding(
                    "LR-Y-er-007",
                    f"entity {e['id']!r} has a foreign key but no relationship line",
                    pointer=f"/{BLOCK}/entities/{i}",
                    severity="warn",
                    fix="add the relation the foreign key implements, or drop the → marker",
                )
            )
    tokens = [t for r in _relations(spec) for t in _ends(r)]
    if any("*" in t for t in tokens) and any(t in ("N", "M", "0..N", "1..N") for t in tokens):
        out.append(
            Finding(
                "LR-Y-er-003",
                "cardinality mixes N and * notation",
                pointer=f"/{BLOCK}/relations",
                severity="warn",
                fix="use one notation throughout (1 / N or 1 / *)",
            )
        )
    return out


def _left(f: dict[str, Any]) -> str:
    return PREFIX.get(f.get("key", ""), "") + str(f["name"])


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    name_px, row_px = int(ramp["node"]), int(ramp["sublabel"])
    out: dict[str, PNode] = {}
    for n, e in zip(spec.nodes, _entities(spec), strict=True):
        fields = e.get("fields", [])
        eyebrow = "ENTITY · AGGREGATE ROOT" if e.get("root") else ("JOIN" if e.get("join") else "ENTITY")
        need = max(
            kit.width(e["name"], name_px, "sans"),
            kit.width(eyebrow, 8, "mono", 0.14),
            max(
                (
                    kit.width(_left(f), row_px, "mono")
                    + (24 + kit.width(f.get("type", ""), row_px, "mono") if f.get("type") else 0)
                    for f in fields
                ),
                default=0,
            ),
        )
        w = max(MIN_W, tb.ceil8(need + 2 * PAD))
        h = tb.ceil8(HEADER + (8 + _row(ramp) * len(fields) + 8 if fields else 8))
        treatment = "focal" if e.get("root") else ("optional" if e.get("join") else "backend")
        out[n.id] = PNode(node=n, box=Box(0, 0, w, h), treatment=treatment)
    return out


def _legend_entries(page: Page) -> list[tb.LegendEntry]:
    ents = _entities(page.spec)
    out: list[tb.LegendEntry] = []
    if any(e.get("root") for e in ents):
        out.append(tb.LegendEntry("AGGREGATE ROOT", "box:focal", "focal"))
    out.append(tb.LegendEntry("ENTITY", "box:backend", "backend"))
    if any(e.get("join") for e in ents):
        out.append(tb.LegendEntry("JOIN TABLE", "box:join", "optional"))
    keys = {f.get("key", "") for e in ents for f in e.get("fields", [])}
    if keys & {"pk", "pk+fk"}:
        out.append(tb.LegendEntry("PRIMARY KEY", "text:#"))
    if keys & {"fk", "pk+fk"}:
        out.append(tb.LegendEntry("FOREIGN KEY", "text:→"))
    if _relations(page.spec):
        out.append(tb.LegendEntry("CARDINALITY (ONE / MANY)", "text:1 N"))
    return out


def legend_items(page: Page) -> Legend:
    return tb.page_legend(page, _legend_entries(page))


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    region = area
    tb.place(page, region, fit)

    name_px, row_px = int(ramp["node"]), int(ramp["sublabel"])
    row = _row(ramp)
    for e in _entities(spec):
        pn = page.nodes[e["id"]]
        w = pn.box.w
        root, join = bool(e.get("root")), bool(e.get("join"))
        if root:
            pn.style = tb.table_style(
                theme,
                header=("accent", 0.10),
                body=("accent", 0.05),
                stroke="accent",
                stroke_width=1.2,
                start=HEADER,
            )
            eyebrow, eb_colour = "ENTITY · AGGREGATE ROOT", "accent"
        elif join:
            pn.style = tb.table_style(
                theme, header=("ink", 0.05), body=("ink", 0.03), stroke="ink", start=HEADER, dashed="4 4"
            )
            eyebrow, eb_colour = "JOIN", "soft"
        else:
            pn.style = tb.table_style(
                theme, header=("ink", 0.03), body="nodeFill", stroke="ink", start=HEADER
            )
            eyebrow, eb_colour = "ENTITY", "soft"
        pn.label = tb.eyebrow_html(theme, eyebrow, eb_colour) + tb.name_html(theme, e["name"], name_px)
        fields = e.get("fields", [])
        if not fields:
            continue
        nid = e["id"]
        page.extras.append(
            tb.rule(theme, f"{nid}-divider", nid, HEADER, w, ("accent", 0.30) if root else ("ink", 0.20))
        )
        for j, f in enumerate(fields):
            y = HEADER + 8 + j * row
            left = _left(f)
            page.extras.append(
                tb.text_cell(
                    theme,
                    f"{nid}-f{j + 1}",
                    nid,
                    Box(PAD, y, w - 2 * PAD, row),
                    left,
                    size=row_px,
                    colour="ink",
                )
            )
            if f.get("type"):
                tw = kit.ceil4(kit.width(f["type"], row_px, "mono") + 4)
                page.extras.append(
                    tb.text_cell(
                        theme,
                        f"{nid}-f{j + 1}-type",
                        nid,
                        Box(w - PAD - tw, y, tw, row),
                        f["type"],
                        size=row_px,
                        colour="muted",
                        align="right",
                    )
                )

    for pe, r in zip(page.edges, _relations(spec), strict=True):
        a, b = _ends(r)
        pe.style_overrides = [
            ("startArrow", MARKER.get(a, "none")),
            ("startFill", "0"),
            ("startSize", "10"),
            ("endArrow", MARKER.get(b, "none")),
            ("endFill", "0"),
            ("endSize", "10"),
        ]
    tb.route(page, tb.route_bounds(page, region, fit))

    taken = [pe.label_box for pe in page.edges if pe.label_box is not None]
    for pe, r in zip(page.edges, _relations(spec), strict=True):
        a, b = _ends(r)
        if r.get("showCardinality", True):
            page.extras.append(tb.end_label(page, pe, True, a, MARK_GAP, taken))
            page.extras.append(tb.end_label(page, pe, False, b, MARK_GAP, taken))


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    focal = [
        c for c in page.cells.values() if c.attrs.get("dd-focal") == "1" and c.attrs.get("dd-deco") != "1"
    ]
    if len(focal) > 1:
        return [
            Finding(
                "LR-Y-er-001",
                f"{len(focal)} aggregate roots; accent marks the one central entity",
                cell=focal[1].id,
            )
        ]
    return []
