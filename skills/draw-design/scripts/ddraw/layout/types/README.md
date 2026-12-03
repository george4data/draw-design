# Writing a diagram type module

A diagram type is shipped by adding **only its own files** (AGENTS.md rule 5):

| File | Purpose |
|---|---|
| `data/types.d/<slug>.json` | Registry entry. Set `status: "shipped"`, `budget`, `roles`, `directions`, `defaultDirection`, `aliases`, `useWhen` (one line, shown in SKILL.md), `legendBackend` |
| `schemas/blocks/<slug>.json` | *Optional.* JSON Schema for the type's own top-level spec block. The key is the slug in camelCase (`db-schema` → `"dbSchema"`). It is merged into `spec.schema.json` at load time; `#/$defs/id` etc. resolve against the core schema |
| `scripts/ddraw/layout/types/<module>.py` | The type module (`<module>` = slug with `-` → `_`). All hooks optional |
| `references/type-<slug>.md` | Agent-facing reference: *Use when / Don't use*, *Layout grammar*, *Spec block*, *Budget*, *Anti-patterns*, *draw.io notes* |
| `examples/<slug>.dd.json` | Canonical example. `tests/unit/test_build.py` builds every example lint-clean (no errors **or warnings**), checks determinism and writes `tests/golden/<slug>.drawio` on first run |
| `tests/unit/test_type_<module>.py` | Tests for the type's checks and edge cases (bad input → the right finding code) |

Do not edit shared files (pipeline, emitter, router, lint rules, SKILL.md, generated blocks). If the
infrastructure is missing something, say so in your report. The one exception: a draw.io style key
that `emit/styles.py` `ALLOWED` rejects may be added there (one line, keep the list tidy).

## Hooks

```python
BLOCK = "gantt"                          # documentation only; the key is block_key(slug)

def prepare(spec: Spec) -> None          # expand spec.raw[BLOCK] into spec.nodes / spec.edges / spec.zones.
                                         # Runs after schema validation, before semantic checks, so the
                                         # generic id / budget / accent / callout checks see your nodes.
def check(spec: Spec) -> list[Finding]   # type rules, codes LR-Y-<slug>-NNN, JSON pointers into the spec
def size(spec, ramp) -> dict[str, PNode] # node boxes (w, h; x/y set later). Default: layout.sizing.size_nodes
def layout(page: Page, area: Box, fit: bool) -> None
                                         # place everything. Required. An engine-backed type can just
                                         # assign one: `from ddraw.layout.engines import lanes as layout`
                                         # (engines: layered, lanes, tree, bands, lifelines)
def legend_items(page) -> Legend         # override the auto legend: keys with custom swatches (see Legend)
def lint(page: DrawPage, ctx) -> list[Finding]
                                         # rules re-checked on the emitted file (`ddraw lint`)
```

`layout(page, area, fit)`:

- `area` is the content box (below the header, above the legend). With `fit=True` the area is a huge
  virtual canvas: place content from `area.x, area.y` at natural size; the frame shrinks to fit.
- Set `page.nodes[id].box` for every node. Nodes are the semantic, connectable things (a class, a
  table, a task, a stage, a data point a callout may target). Give them a custom look with
  `pn.style` (full style string) and `pn.label` (HTML), or keep the default treatment style.
- Everything else is decoration: append `ExtraCell(id, role, box, label=..., style=..., z=...)` to
  `page.extras`. With `style` set, the cell is emitted with `dd-deco="1"` (lint never counts it as a
  node). `z="back"` paints before edges and nodes (rails, bands, grid lines, zone tints); `"front"`
  (default) paints after nodes (text, chips, rows inside a node). `parent="<node or zone id>"` nests
  the cell and makes its box **relative** to the parent box. `mark=True` exempts a data mark (bar,
  dot) from the 4px grid; every structural coordinate stays on the 4px grid (LR-G001).
- Lines that are marks, not connectors (a chart series, a sentiment curve, fishbone bones, rays,
  carry lines): `ExtraCell(..., style=kit.polyline_style(theme, stroke, width, curved=..., dashed=...),
  points=[(x, y), ...])` is emitted as a free edge through those points (no source/target, `dd-deco`);
  connector lint rules skip it. `box` is ignored for these.
- Filled paths draw.io cannot draw natively (sankey ribbons, radar/area fills, axonometric faces):
  `ddraw.layout.stencil` — build a `Path()` in page coordinates (`move/line/curve/quad/arc/close`,
  `Path.polygon(points)`) and append `stencil_cell(id, role, [path], theme, fill=..., stroke=...)`.
  It becomes one movable cell with `shape=stencil(<compressed XML>)` (PRD §A.6, ADR 0008).
- `html=True` means `label` is HTML you built: escape user text with `kit.esc` / `kit.text_html`.
- Zones: `page.zones[zid] = PZone(zone, box, depth)` for containers drawn with the standard zone style;
  set `PZone.style` to replace that style (e.g. dashed deployment zones). Nodes with `zone` set become
  children of the zone cell and move with it in draw.io.
- Edges: `page.edges` holds one `PEdge` per spec edge. Leave `page.prerouted = False` and the
  orthogonal router routes them around node boxes after your layout. To draw them yourself (straight
  or curved, e.g. state/radial), set `page.prerouted = True` and fill `src_port`, `dst_port`, `path`.
  `pe.style_overrides = [("endArrow", "ERmany"), ...]` replaces individual keys of the edge style.
  If you route some edges yourself, use the router's public API (`route`, `route_one`,
  `place_labels`, `seg_hits_box`, `overlaps`, `Seg`, see the `route/router.py` docstring); never
  import its underscore names.
- Never shrink text to make things fit. Raise `kit.over_capacity(message, fix)` (LAYOUT-001).

## Legend

The page legend is the only legend renderer (ADR 0015); never draw your own strip. Return its keys
from `legend_items(page)`:

```python
from ddraw.ir import Legend, LegendEntry, LegendSwatch


def legend_items(page: Page) -> Legend:
    theme = kit.theme_of(page)
    return Legend(
        [
            LegendEntry("focal", "Trough stage"),  # built-in swatch of a treatment
            LegendEntry(
                "curve",
                "Sentiment curve",
                [  # a line with a dot on it
                    LegendSwatch(
                        kit.line_style(theme, "muted", 1.5),
                        overlay=[(Box(6, 0, 8, 8), kit.ellipse_style(theme, fill="muted", stroke="none"))],
                    )
                ],
            ),
            LegendEntry(
                "trend",
                "Trend",
                [  # a polyline swatch, slot coordinates
                    LegendSwatch(
                        kit.polyline_style(theme, "accent", 1.5), 24, 8, points=[(0, 8), (12, 2), (24, 0)]
                    )
                ],
            ),
            LegendEntry("ramp", "High", [LegendSwatch(s, 12, 12) for s in ramp_styles], prefix="Low"),
        ],
        note="values rounded",  # italic, right of the last row
    )
```

- `key` is a node treatment, an edge kind (`kind="edge"`), `series-<n>` or your own kebab-case key;
  it is written as `dd-legend-key`. LR-L001 wants every treatment and edge kind in use covered
  (when more than one is used): a key named after a treatment covers it, whatever its swatch.
  Other keys are your type's own marks and always pass. The old `([(key, LABEL)], [(key, LABEL)])`
  tuple still works for built-in swatches.
- A swatch is a full theme-bound style in a `w × h` slot centred on the row (default 20 × 8).
  `points` draws it as a polyline; `overlay=[(Box, style), …]` stacks cells on the slot (with
  `style=""` only the overlay is drawn: a stroke plus an arrowhead); `label` is HTML inside the slot
  (a `PK` chip). `ddraw.layout.stencil.stencil_swatch(theme, paths, w, h, fill=…)` draws paths
  (slot coordinates) draw.io has no shape for. Reuse the very style builder your marks use, so the
  key matches the drawing.
- The pipeline calls `legend_items` before `layout` and hands `layout` an area without the strip,
  so build the keys from `page.spec`. If the keys depend on your layout (treemap: parts too small
  to label), return `Legend()` from the hook, set `page.layout_legend` at the end of `layout` and,
  on non-fit pages, keep `ddraw.layout.page.legend_reserve(page, legend)` free under the content.
- Labels are upper-cased for you. Keep them short; the strip wraps at the frame width.
- A key that is part of a standard form (procedure-chart's AFMAN Figure 11.4 symbol key) may stay
  in the layout; say why in the module docstring.

## Styles and colour

Use `ddraw.layout.kit`: `box_style`, `ellipse_style`, `line_style`, `polyline_style`, `text_style`, `tracked`,
`text_html`, `rhythm`, `round4`, `ceil4`, `width` (text measure), `theme_of(page)`. Colours are theme
roles, optionally with alpha: `"ink"`, `("ink", 0.05)`, `("accent", 0.08)`, `"series:2"`, `"none"`.
Lint LR-T001 accepts every role at the theme's alpha steps and ink/accent/muted/link/series at any
0.05 step (data ramps). Roles: paper, paper2, ink, inkStrong, muted, soft, rule, ruleSolid, accent,
accentTint, link, nodeFill. Fonts: `title` (serif), `sans` (names), `mono` (technical labels,
eyebrows), `callout` (italic serif).

House style (reference `style-guide.md`): one accent for the one thing the reader must see first
(≤ 2 accent elements); hairlines 0.8–1px; mono 8px tracked uppercase for eyebrows and axis labels;
sans 600 for names; no shadows or gradients (LR-T005); labels never overlap marks.

## Worked example

Shared helpers you may reuse (read-only for you): `layout/axes.py` (nice ticks, linear scales,
gridlines, tick labels), `layout/grid.py` (cell grids), `layout/timescale.py` (date axes),
`layout/types/_tables.py` (table nodes), `layout/stencil.py` (S3 shapes), and the engines
`layout/lanes.py`, `layered.py`, `tree.py`, `bands.py`. Shipped types to learn from: bar, heatmap,
quadrant (charts); process, timeline, gantt, kanban (lanes/time); er, db-schema (tables);
dependency, deployment, nested (graphs); pyramid, venn, steps (strategy).

`steps.py` + `schemas/blocks/steps.json` + `examples/steps.dd.json` + `references/type-steps.md`:
a block expanded into nodes in `prepare`, type checks, custom node style and label, rail and text
decoration cells, and a lint hook.

## Commands

```bash
PYTHONPATH=skills/draw-design/scripts .venv/bin/python -m ddraw build skills/draw-design/examples/<slug>.dd.json -o /tmp/x.drawio
PYTHONPATH=skills/draw-design/scripts .venv/bin/python -m ddraw export /tmp/x.drawio --format png -o /tmp/x.png   # then look at it
.venv/bin/python -m pytest -q tests -k "<slug> or <module>"
.venv/bin/python -m ruff check <your files> && .venv/bin/python -m ruff format <your files>
.venv/bin/python -m mypy <your .py files>
```
