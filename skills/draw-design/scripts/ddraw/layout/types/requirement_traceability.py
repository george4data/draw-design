"""Requirement traceability (PRD §12.4 #30, reference type-requirement-traceability.md).

Spec block `requirementTraceability.rows[]`: one row per requirement with four fixed columns,
Source → Requirement → Satisfied by → Verified by. Every cell is a node (so callouts can target
the gap), ids `<req>-source`, `<req>`, `<req>-satisfied`, `<req>-verified` from the slugged
requirement id. An absent link is drawn as an explicit gap cell that names the condition; it is
never left empty and never invented. Each cell carries its trace contract as `dd-meta-trace-*`
attributes (row, kind, id, relationship, missing), which the lint hook re-checks on the file.
"""

from __future__ import annotations

from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, Legend, LegendEntry, Page, PNode
from ddraw.layout import axes, kit
from ddraw.layout.types import _gridcells as gc
from ddraw.lint.model import Cell, DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Node, Spec

BLOCK = "requirementTraceability"
SLUG = "requirement-traceability"
COLS = ("source", "requirement", "satisfiedBy", "verifiedBy")
HEADINGS = ("SOURCE", "REQUIREMENT", "SATISFIED BY", "VERIFIED BY")
SUFFIX = {"source": "-source", "requirement": "", "satisfiedBy": "-satisfied", "verifiedBy": "-verified"}
ROLE = {"source": "source", "requirement": "requirement", "satisfiedBy": "design", "verifiedBy": "test"}
REL = {"source": "source", "requirement": "derives", "satisfiedBy": "satisfies", "verifiedBy": "verifies"}
MISSING_NAME = {"satisfiedBy": "No linked element", "verifiedBy": "No verification linked"}
MISSING_REL = {"satisfiedBy": "NOT SATISFIED", "verifiedBy": "NO VERIFICATION"}
GAP_ID = "OPEN GAP"
PAD = 12  # text inset inside a cell
COL_GAP = 16
HEAD = 40  # column headings + rule above the first row
MIN_W = (144, 200, 184, 184)  # natural column widths at fit

# Cell geometry per tier: (height, row gap). Roomy = id / name / relationship on three lines;
# compact = id and relationship share the first line (used when roomy rows do not fit).
ROOMY = (64, 12)
COMPACT = (48, 8)


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw.get(BLOCK, {})
    return block


def _rows(spec: Spec) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = _block(spec).get("rows", [])
    return rows


def req_node(rid: str) -> str:
    return gc.node_id(rid, prefix="r")


def cell_node(rid: str, col: str) -> str:
    return gc.node_id(rid, prefix="r") + SUFFIX[col]


def _rel_text(col: str, row: dict[str, Any]) -> str:
    if col not in ("source", "requirement") and col not in row:
        return MISSING_REL[col]
    return {
        "source": "SOURCE",
        "requirement": f"DERIVED FROM {row['source']['id']}".upper(),
        "satisfiedBy": "SATISFIES",
        "verifiedBy": "VERIFIES",
    }[col]


def _texts(col: str, row: dict[str, Any]) -> tuple[str, str, str]:
    """(id line, name, relationship eyebrow) printed in a cell."""
    el = row.get(col)
    if el is None:
        return GAP_ID, MISSING_NAME[col], MISSING_REL[col]
    return str(el["id"]), str(el["label"]), _rel_text(col, row)


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    nodes: list[Node] = []
    for row in _rows(spec):
        rid = str(row["requirement"]["id"])
        gaps = [c for c in ("satisfiedBy", "verifiedBy") if c not in row]
        focal_row = bool(row.get("focal"))
        for col in COLS:
            el: dict[str, Any] = row.get(col) or {}
            missing = not el
            meta = {
                "trace-row": rid,
                "trace-kind": ROLE[col],
                "trace-rel": REL[col],
            }
            if missing:
                meta["trace-missing"] = "true"
            else:
                meta["trace-id"] = str(el["id"])
            focal = focal_row and (col in gaps if gaps else col == "requirement")
            nodes.append(
                Node(
                    id=cell_node(rid, col),
                    label=MISSING_NAME[col] if missing else str(el["label"]),
                    role="gap" if missing else ROLE[col],
                    focal=focal,
                    meta=meta,
                    index=len(nodes),
                )
            )
    spec.nodes = nodes


def check(spec: Spec) -> list[Finding]:
    if BLOCK not in spec.raw:
        return [
            Finding(
                f"LR-Y-{SLUG}-000",
                'requirement-traceability diagrams need a "requirementTraceability" block with rows',
                pointer=f"/{BLOCK}",
                fix=f"see references/type-{SLUG}.md",
            )
        ]
    out: list[Finding] = []
    rows = _rows(spec)
    budget = registry.type_budget(SLUG, spec.detail)
    most = budget.get("rows", 6)
    if len(rows) > most:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-002",
                f"{len(rows)} requirement rows; at most {most} in one overview",
                pointer=f"/{BLOCK}/rows",
                fix="split into an overview and a detail trace, or use a table",
            )
        )
    focal = [i for i, r in enumerate(rows) if r.get("focal")]
    if len(focal) > 1:
        out.append(
            Finding(
                f"LR-Y-{SLUG}-001",
                f"{len(focal)} focal rows; a trace has at most one",
                pointer=f"/{BLOCK}/rows/{focal[1]}/focal",
                fix="keep the accent on the one gap or requirement the title is about",
            )
        )
    seen: dict[str, int] = {}
    for i, r in enumerate(rows):
        key = req_node(str(r["requirement"]["id"]))
        if key in seen:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-003",
                    f"requirement id {r['requirement']['id']!r} repeats row {seen[key] + 1}",
                    pointer=f"/{BLOCK}/rows/{i}/requirement/id",
                    fix="one row per requirement, each with a distinct stable id",
                )
            )
        seen.setdefault(key, i)
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-004",
                "the trace is drawn from the requirementTraceability block; nodes and edges are not used",
                pointer="/nodes" if spec.raw.get("nodes") else "/edges",
                fix="remove nodes/edges; links are the columns, not arrows",
            )
        )
    if not _block(spec).get("note"):
        out.append(
            Finding(
                f"LR-Y-{SLUG}-005",
                "no note: say where the trace comes from, or that it is illustrative",
                pointer=f"/{BLOCK}",
                severity="warn",
                fix='add "note": "Illustrative trace" or the source document and date',
            )
        )
    tests: dict[str, list[int]] = {}
    for i, r in enumerate(rows):
        if "verifiedBy" in r:
            tests.setdefault(str(r["verifiedBy"]["id"]), []).append(i)
    for tid, where in tests.items():
        if len(where) > 1:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-006",
                    f"{tid} verifies {len(where)} requirements; check it really verifies each one",
                    pointer=f"/{BLOCK}/rows/{where[1]}/verifiedBy/id",
                    severity="info",
                )
            )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(node=n, box=Box(0, 0, 8, 8), treatment="focal" if n.focal else "mark") for n in spec.nodes
    }


def legend_items(page: Page) -> Legend:
    return Legend(_keys(page), str(_block(page.spec).get("note", "")))


def _keys(page: Page) -> list[LegendEntry]:
    """Link / gap / focal keys. The focal row (at most one, LR-Y-…-001) accents either its gap
    cells or its requirement, so at most one of the two `focal` keys is present."""
    theme = kit.theme_of(page)
    nodes = page.spec.nodes
    keys: list[LegendEntry] = []
    if any(n.role in ("design", "test") for n in nodes):
        keys.append(LegendEntry("linked", "Linked element", [gc.swatch(theme, "paper", "link", 1.2)]))
    if any(n.role == "gap" and not n.focal for n in nodes):
        keys.append(
            LegendEntry(
                "unlinked",
                "No linked element",
                [gc.swatch(theme, "paper", "ruleSolid", 1.0, dashed="4 3")],
            )
        )
    if any(n.role == "gap" and n.focal for n in nodes):
        keys.append(LegendEntry("focal", "Open gap", [gc.swatch(theme, "paper", "accent", 1.2)]))
    elif any(n.role == "requirement" and n.focal for n in nodes):
        keys.append(LegendEntry("focal", "Focal requirement", [gc.swatch(theme, "paper", "accent", 1.2)]))
    return keys


def _need(rows: list[dict[str, Any]], c: int, ramp: dict[str, Any], compact: bool) -> int:
    col = COLS[c]
    name_px, id_px = int(ramp["node"]), int(ramp["sublabel"])
    need = gc.tw(HEADINGS[c], id_px, "mono", 0.14)
    for row in rows:
        ident, name, rel = _texts(col, row)
        idw = gc.tw(ident, id_px, "mono", 0.08)
        relw = gc.tw(rel, 8, "mono", 0.14)
        line1 = idw + 12 + relw if compact else max(idw, relw)
        need = max(need, line1, gc.tw(name, name_px, "sans"))
    return kit.ceil4(need + 2 * PAD)


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec, ramp = page.spec, page.ramp
    rows = _rows(spec)
    n = len(rows)
    avail_h = area.bottom - area.y - HEAD

    compact = False
    if not fit and n * ROOMY[0] + (n - 1) * ROOMY[1] > avail_h:
        compact = True
        if n * COMPACT[0] + (n - 1) * COMPACT[1] > avail_h:
            raise kit.over_capacity(
                f"{n} trace rows need {n * COMPACT[0] + (n - 1) * COMPACT[1] + HEAD}px; "
                f"the content area is {avail_h + HEAD:.0f}px tall",
                "use doc-wide or fit, or split the trace into an overview and a detail",
                pointer=f"/{BLOCK}/rows",
            )
    cell_h, row_gap = COMPACT if compact else ROOMY
    needs = [_need(rows, c, ramp, compact) for c in range(4)]
    if fit:
        widths = [max(w, m) for w, m in zip(needs, MIN_W, strict=True)]
    else:
        avail_w = area.w - 3 * COL_GAP
        if sum(needs) > avail_w:
            raise kit.over_capacity(
                f"the four columns need {sum(needs) + 3 * COL_GAP}px; "
                f"the content area is {area.w:.0f}px wide",
                "shorten the longest labels or use a wider preset",
                pointer=f"/{BLOCK}/rows",
            )
        extra = int((avail_w - sum(needs)) // 16) * 4  # share the slack evenly, on the 4px grid
        widths = [w + extra for w in needs]
        widths[-1] += int(avail_w - sum(widths)) // 4 * 4
    xs: list[float] = []
    x = float(area.x)
    for w in widths:
        xs.append(x)
        x += w + COL_GAP
    right = xs[-1] + widths[-1]
    name_px, id_px = int(ramp["node"]), int(ramp["sublabel"])

    for c, heading in enumerate(HEADINGS):
        page.extras.append(
            axes.text(
                theme,
                f"heading-{c + 1}",
                heading,
                Box(xs[c], area.y, widths[c], 12),
                role="col-label",
                size=id_px,
                color="muted",
                align="left",
                tracking=0.14,
            )
        )
    page.extras.append(
        axes.hline(
            theme, "heading-rule", area.x, right, area.y + 24, stroke="ruleSolid", role="rule", z="back"
        )
    )

    top = area.y + HEAD
    for r, row in enumerate(rows):
        y = top + r * (cell_h + row_gap)
        rid = str(row["requirement"]["id"])
        for c, col in enumerate(COLS):
            cid = cell_node(rid, col)
            pn = page.nodes[cid]
            pn.box = Box(xs[c], y, widths[c], cell_h)
            pn.label = ""
            missing = col not in row
            focal = pn.node.focal
            linked = not missing and col in ("satisfiedBy", "verifiedBy")
            if focal:
                stroke, sw, dashed, id_col, rel_col = "accent", 1.2, "", "accent", "accent"
            elif missing:
                stroke, sw, dashed, id_col, rel_col = "ruleSolid", 1.0, "4 3", "muted", "muted"
            elif linked:
                stroke, sw, dashed, id_col, rel_col = "link", 1.2, "", "link", "muted"
            else:
                stroke, sw, dashed, id_col, rel_col = "ruleSolid", 1.0, "", "muted", "muted"
            pn.style = kit.box_style(theme, fill="paper", stroke=stroke, stroke_width=sw, dashed=dashed)
            ident, name, rel = _texts(col, row)
            w = widths[c]
            if compact:
                id_box = Box(PAD, 8, w - 2 * PAD, 12)
                name_box = Box(PAD, 24, w - 2 * PAD, 16)
                rel_box = Box(PAD, 8, w - 2 * PAD, 12)
            else:
                id_box = Box(PAD, 8, w - 2 * PAD, 12)
                name_box = Box(PAD, 24, w - 2 * PAD, 16)
                rel_box = Box(PAD, 44, w - 2 * PAD, 12)
            page.extras.append(
                gc.text_in(
                    theme,
                    f"{cid}-id",
                    cid,
                    id_box,
                    ident,
                    size=id_px,
                    color=id_col,
                    bold=True,
                    tracking=0.08,
                    role="trace-id",
                )
            )
            page.extras.append(
                gc.text_in(
                    theme,
                    f"{cid}-name",
                    cid,
                    name_box,
                    name,
                    family="sans",
                    size=name_px,
                    color="muted" if missing and not focal else "ink",
                    bold=True,
                    role="trace-name",
                )
            )
            page.extras.append(
                gc.text_in(
                    theme,
                    f"{cid}-rel",
                    cid,
                    rel_box,
                    rel,
                    size=8,
                    color=rel_col,
                    align="right" if compact else "left",
                    tracking=0.14,
                    role="trace-rel",
                )
            )


# ---------------------------------------------------------------- lint


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    rows: dict[str, list[Cell]] = {}
    children: dict[str, list[Cell]] = {}
    for c in page.cells.values():
        if "dd-meta-trace-row" in c.attrs and c.attrs.get("dd-deco") != "1":
            rows.setdefault(c.attrs["dd-meta-trace-row"], []).append(c)
        if c.role == "trace-id":
            children.setdefault(c.parent, []).append(c)
    for rid, cells in rows.items():
        kinds = sorted(c.attrs.get("dd-meta-trace-kind", "") for c in cells)
        if kinds != ["design", "requirement", "source", "test"]:
            out.append(
                Finding(
                    f"LR-Y-{SLUG}-010",
                    f"trace row {rid} has cells {', '.join(kinds)}; it needs one source, requirement, "
                    "design and test cell (a gap cell for an absent link)",
                    cell=cells[0].id,
                    fix="rebuild from the spec; never delete a gap cell",
                )
            )
        for c in cells:
            printed = " ".join(x.text for x in children.get(c.id, []))
            missing = c.attrs.get("dd-meta-trace-missing") == "true"
            want = GAP_ID if missing else c.attrs.get("dd-meta-trace-id", "")
            if missing and "dd-meta-trace-id" in c.attrs:
                out.append(
                    Finding(
                        f"LR-Y-{SLUG}-011",
                        "a missing link carries an element id",
                        cell=c.id,
                        fix="an absent relationship has no endpoint id",
                    )
                )
            elif want and want not in printed:
                out.append(
                    Finding(
                        f"LR-Y-{SLUG}-011",
                        f"cell prints {printed!r}; its trace id is {want!r}",
                        cell=c.id,
                        fix="the printed id and the dd-meta-trace-id must agree",
                    )
                )
    return out
