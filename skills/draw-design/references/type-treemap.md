# Treemap

**Use when** one total decomposes into 4–8 parts and the reader's question is *what dominates, and by how much*: disk or bundle usage, budget or spend, market share, population.
**Don't use** for ranked lists where exact values matter more than proportion (bar), containment without quantity (nested), a hierarchy to trace (tree), or a two-way split (the marimekko variant, not shipped yet).

## Layout grammar

- **Squarified layout** (Bruls, Huizing & van Wijk 2000): parts sorted descending, each row laid against the shorter side of the remaining rectangle, so aspect ratios stay near 1. Never stripes.
- The plot fills the content area (`fit`: 880 × 400, widened to the legend strip). Cell edges sit on the **4px grid** with a **4px gutter**. Snapping moves area, so every interior edge is tried on both neighbouring grid lines, and the plot may give up to 16px per axis; the layout with the smallest worst **relative** area error (`|drawn − true| / true`) wins. The example is within 2.1% at `doc-inline`; the sliver is always the worst case.
- **Fill:** one rank-ordered `ink` ramp, 0.15 → 0.02 (larger is stronger), 1px `ink @ 0.30` hairline. One optional **accent** part: `accent @ 0.15` with a 1.5px accent stroke; it need not be the largest.
- **Labels inside the cell**, 16px in: name (sans 600, node + 2px; node size in medium cells) and `value · share` (mono 9px, muted), with `of <whole>` on the focal (or largest) part. Smaller cells: name and value only; a 3-letter `abbr` if given and it fits; otherwise an `ink` **info disc** (12px, paper `i`) when the cell holds it; below that, nothing in the cell. Every part not fully labelled gets a legend entry (`Oceania · 0.05B, 0.6% — too small to label`). Never a rotated label, never a cell resized to fit its label.
- Legend: the focal key, the ramp key worded by contrast (`Other continents · stronger contrast is larger`), the too-small entries, and the note: `Area = <encoding> · <note> · <total> total`, plus `parts rounded, may not sum` whenever the printed shares do not add to 100% or the parts do not match `total` exactly.

## Spec block

```json
{
  "ddVersion": 1, "type": "treemap", "title": "Asia holds more than half the world's people",
  "description": "World population by continent, mid-2023: Asia 4.78 billion (59%), Africa 1.48, ...",
  "treemap": {
    "items": [ { "label": "Asia", "value": 4.78, "focal": true }, { "label": "Africa", "value": 1.48 },
               { "label": "Oceania", "value": 0.05 } ],
    "suffix": "B", "whole": "world", "encoding": "population", "rampKey": "Other continents",
    "note": "UN WPP via OWID, mid-2023"
  }
}
```

| Field | Rule |
|---|---|
| `items[]` | 4–8 parts (`LR-Y-treemap-002`: more is an error, fewer a warning); `label` ≤ 24, unique (`-004`); `value` > 0 (`-006`); optional `abbr` (2–3 characters); `focal` on at most one (`-001`) |
| `prefix`, `suffix` | Printed around every value (`$`, `B`, ` GB`) |
| `whole` | Names the total in the headline share (`59% of world`) |
| `encoding` | What area encodes (`population`), printed as `Area = …` |
| `total` | Optional stated total; parts must match it within display rounding (`-003`) |
| `focalKey`, `rampKey`, `note` | Legend wording and the source line |

Parts are nodes named by their slugged label (`north-america`), each with `dd-meta-share` (true percentage) and `dd-meta-value`. Do not use `nodes` or `edges` (`-005`).

## Budget

4–8 parts; group the tail into one named "Other" and say what it holds in `note`. A part too small for any cell on the grid is `LAYOUT-001` (merge it, or use a bar chart).

## Honest data

Area is the only encoding. Never clip, floor or log-scale a cell, never drop a part because it is small, and disclose rounding. If several parts are invisible at the target size, the data wants a bar chart.

## Anti-patterns

- More than 8 parts without "Other"; a stated total the parts contradict (`-003`).
- Stripe layouts; rainbow fills; more than one accent (`-011`); a ramp that is lighter for a larger part (`-012`).
- Nesting more than one level deep; 3-D or shadows.

## Checks

| Code | When |
|---|---|
| `LR-Y-treemap-000` | No `treemap` block |
| `-001` | More than one focal part |
| `-002` | More than 8 parts (error) or fewer than 4 (warn) |
| `-003` | Stated `total` contradicts the parts beyond display rounding |
| `-004` | Duplicate labels |
| `-005` | `nodes` / `edges` given |
| `-006` | A value of 0 |
| `-010` | Lint: a cell's drawn area is more than 10% (relative) off its `dd-meta-share` |
| `-011` | Lint: more than one accent cell |
| `-012` | Lint: ink ramp not monotone (or a fill off the ramp) |
| `-013` | Lint: an info disc crosses its cell |

## draw.io notes

Cells are native rounded rectangles (radius 2) at computed positions; labels and the info disc are children of their cell, so moving a cell moves them. `ddraw lint` recomputes every cell's drawn share from its geometry, so resizing a cell by hand is caught. Approximations vs upstream: the source line is the house italic legend note (upstream: mono caps on the LEGEND row); the ramp tops out at 0.15 (upstream 0.16) to stay on the palette's 0.05 steps; the medium name tier uses the node size (12px) per upstream's 12–14px range. The marimekko variant is not implemented.
