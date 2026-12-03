# ADR 0015: Custom keys in the page legend

**Status:** accepted (2026-12-03). Amends ADR 0014 (`legend_items` hook), PRD FR-033 and LR-L001.

## Context

The page legend (`layout/page.py`) could only show node treatments, edge kinds and `series-<n>`, each with a fixed swatch from `emit/styles.legend_swatch`. LR-L001 requires a legend entry for every treatment and edge kind in use once more than one is used. Many types encode meaning in marks the page legend could not draw: a sentiment curve, a dot, an arrowhead, a dashed pain marker, a colour ramp, a relation glyph. While the 54 catalogue types were built in parallel, each agent worked around this inside its own module, so three legend renderers grew side by side:

- `layout/axes.py` `legend_cells` / `legend_plan` / `finish_legend`: 17 chart and grid types drew their own strip and returned no legend items;
- `layout/types/_tables.py` `legend` with per-type glyph callbacks: er, db-schema, uml-class, and through `_stagegrid.py` journey, story-map, service-blueprint, event-modeling;
- the pipeline legend for everything else.

Each copy re-implemented the strip geometry slightly differently (12 px vs 24 px under the last row, 16 vs 24 px above the strip, different fit-mode placement), and every chart that drew its own strip had to reserve room for it in its own layout arithmetic. Some types also gave non-focal nodes treatments outside the legend vocabulary (`mark`, `part`, `station`) so LR-L001 would not ask for keys the page legend could not draw.

## Decision

One legend renderer: the pipeline's page legend. A type module's `legend_items(page)` hook returns an `ir.Legend`:

```python
Legend(entries: list[LegendEntry], note: str = "")
LegendEntry(key: str, label: str, swatches: list[LegendSwatch] = [], prefix: str = "", kind: str = "node")
LegendSwatch(style: str, w: int = 20, h: int = 8, points: list[Point] = [], overlay: list[tuple[Box, str]] = [], label: str = "")
```

- `key` is a node treatment, an edge kind, `series-<n>` or a custom key of the type (`curve`, `pain`, `critical`). It is written as `dd-legend-key` on the swatch cells. An entry without `swatches` gets the built-in swatch of its key (`kind` picks node treatments or edge kinds). The old `(nodes, edges)` tuple of `(key, LABEL)` pairs is still accepted.
- A custom swatch is a full, theme-bound style string drawn in a `w × h` slot, centred on the row. `points` (slot coordinates) draws it as a free polyline (curves, zig-zags, arrows); `overlay` stacks extra cells on the slot (a dot on a line, an arrowhead after a stroke; with `style=""` the overlay alone is the swatch); `label` is trusted HTML inside the slot (a chip's `PK`, a `#` glyph). `stencil.stencil_swatch` builds a stencil swatch from paths in slot coordinates. Off-grid swatch cells get `dd-mark="1"` (exempt from LR-G001); custom swatch cells get `dd-deco="1"` and `dd-legend-custom="1"`, so connector lint skips polyline swatches.
- `prefix` puts text before the swatches (`LOW ▮▮▮ HIGH`); `note` is an italic note right-aligned on the last row, or on a row of its own.
- The pipeline calls `legend_items` **before** `layout` to reserve the strip, so keys are computed from the spec. A type whose keys depend on its own layout (treemap lists the parts too small to label) returns no items from the hook, sets `page.layout_legend` in `layout` and reserves the room itself with `page_mod.legend_reserve(page, legend)`; the pipeline draws `page.layout_legend` instead.
- Strip geometry is the existing pipeline geometry: rule, `LEGEND` title, keys from x0 + 72 on 20 px rows, 20 px between keys, 8 px from swatch to label, the strip 16 px under the content at the bottom of the frame (non-fit) or 24 px under the lowest content (fit). In fit mode the pipeline now also counts self-routed edge paths and their labels as content, so the strip never runs over an edge that dips below the nodes.
- **LR-L001** only checks keys in the treatment / edge-kind vocabulary: every treatment and edge kind in use must be covered (when more than one is used) and no vocabulary key may be unused. Any other key (`series-<n>`, custom keys) describes the type's own marks and is accepted. A custom entry that stands for a treatment should use the treatment as its key, so it covers it.

`axes.legend_cells` / `legend_plan` / `finish_legend` / `Key` / `Swatch` and `_tables.legend` / `legend_rows` / `legend_height` / `legend_width` are removed. `_tables.page_legend` and `_stagegrid.page_legend` turn the table and stage-grid glyph entries into page legend keys.

## Consequences

- Every type's legend comes from one place: same geometry, same wrapping, same lint attributes. A chart no longer reserves room for its legend; the pipeline hands it an area without the strip.
- Goldens changed for the 24 migrated types. The table and stage-grid types (er, db-schema, uml-class, journey, story-map, service-blueprint, event-modeling) are pixel-identical: only cell ids and `dd-*` attributes changed. The chart and grid types moved to the pipeline strip geometry: the strip sits 12 px higher and the content area is 4 px shorter, so marks shift by a few pixels (heatmap, sankey, unit-grid, dp-security-matrix and requirement-traceability not at all); swatch styles and labels are unchanged. Quadrant snaps its plot to 8 px steps, so it is 8 px shorter. Wardley used to round its row pitch down to 4 px per row, which would have made its 8-row map 32 px shorter; its rows now share the exact height (dots are data marks, labels snap themselves), so the map is 4 px shorter and one label moved from above its dot to its right. Treemap chooses its plot height with the legend it needs (`_settle`), and the example keeps its labelled parts.
- On a fixed-size page with `page.layout_legend`, bottom-corner callouts are kept above the strip, as they are for a hook legend.
- Types that keep a key of their own, documented in the module: procedure-chart's symbol key is part of the AFMAN 38-102 Figure 11.4 form (a seven-column grid of 24 px symbols with sans names and the standard's caption), checked by its own lint rule, so it stays in the layout. Types with deliberately no legend (polar, packet-structure, schedule-network: one treatment, meaning carried by position, printed values or stroke weight) are unchanged; `mark`-style treatments remain allowed for data marks that are not boxes.
- `layout/types/README.md` documents the hook; ADR 0014's one-line description of `legend_items` is superseded by this ADR.
