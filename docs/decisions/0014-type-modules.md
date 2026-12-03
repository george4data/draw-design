# ADR 0014: Type modules and type-owned spec blocks

**Status:** accepted (2026-12-02). Implements PRD FR-051 / §21.4 ("one agent per type") for Wave 2 onwards; amends §9 (spec blocks) and §12.1.

## Context

Wave 1 types were wired into shared files: `pipeline.compose` dispatches on the grammar, `spec/model.py` special-cases the `sequence` block, `emit/styles.py` knows every decoration role, and `spec.schema.json` lists every block. Adding the 16 Wave 1–2 types that way would have every type edit the same five files, so types could not be built in parallel and each change would risk the shipped ones.

## Decision

A diagram type may own a module `scripts/ddraw/layout/types/<slug>.py` (hyphens → underscores) with optional hooks, loaded lazily by slug:

- `prepare(spec)` expands the type's spec block into `spec.nodes` / `edges` / `zones` before the generic semantic checks, so id, budget, accent and callout rules apply unchanged.
- `check(spec)` adds `LR-Y-<slug>-NNN` findings; `lint(page, ctx)` re-checks the emitted file.
- `size(spec, ramp)` and `layout(page, area, fit)` replace the default sizing and the grammar engine. A module may still call an engine (layered, lanes, tree, bands).
- `legend_items(page)` overrides the automatic legend; node keys may be treatments or `series-<n>`. (Amended by ADR 0015: it returns an `ir.Legend` whose keys may carry custom swatches, and the page legend is the only legend renderer.)

Each type's block lives under its slug in camelCase (`db-schema` → `dbSchema`) and is described by `schemas/blocks/<slug>.json`, merged into the core schema at load time (`ddraw schema` prints the merged schema). A spec that carries another type's block fails with `SPEC-013`.

The IR gains fields a module uses instead of editing the emitter: `PNode.style` / `PNode.label` (custom node look), `PEdge.style_overrides` (e.g. ER arrowheads), and `ExtraCell.style` / `html` / `z` / `mark` / `user` (decoration with a full theme-bound style string). Decoration cells are emitted with `dd-deco="1"`; lint never counts them as nodes, and `dd-mark="1"` data marks are exempt from the 4px grid (LR-G001), as §11.2 already allowed for axes marks.

`layout/kit.py` gives modules theme-bound style builders, so colours stay on the palette (LR-T001) and fonts on the theme (LR-T002). The palette now accepts ink, accent, muted, link and series colours at any 0.05 alpha step for data ramps (heatmap, venn, alternating rails).

## Consequences

- A new type adds only its own files (AGENTS.md rule 5), and types can be built in parallel. `layout/types/README.md` is the contract for building one.
- Every shipped type now has a module, the original eight included (amended 2026-12-02): `architecture`, `state` and `flowchart` wrap `layout/engines.layered` (flowchart adds its YES/NO conventions and decision checks), `swimlane` wraps `engines.lanes`, `layers` `engines.bands`, `tree` and `org-chart` `engines.tree` (plus the tree checks), and `sequence` expands its block in `prepare` and checks it in `check`. `pipeline.compose` no longer dispatches on the grammar; a type without a `layout` hook fails with `LAYOUT-000`. Goldens were unchanged by the move.
- Type modules also get decoration polylines (`ExtraCell.points`, emitted as free `dd-deco` edges that connector lint skips) and the S3 stencil engine `layout/stencil.py` (ADR 0008).
- The router exposes a public API for modules (`route`, `route_one`, `place_labels`, `seg_hits_box`, `overlaps`, `Seg`); underscore names stay private.
- The palette check is a little looser (any 0.05 step of the strong roles); a brand colour outside the theme still fails.
