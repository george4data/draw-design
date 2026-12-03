# Quadrant

**Use when** up to 12 items are placed on two judged dimensions to decide what to do (Impact × Effort, Reach × Frequency, portfolio maps): position is the signal. **Variant `consultant`**: four named futures, archetypes or strategic options framed by two independent drivers (scenario planning, 2×2 strategy frames); the reader leaves with four named bets, not a point cloud.
**Don't use** when the two values are measured data with a scale the reader must read (scatter), for 3×3 or 2×3 grids (a matrix, not this type), or when position inside a consultant cell would carry meaning (use the standard quadrant).

## Layout grammar

Standard:

- A 1px cross (`ink @ 0.45`) through the centre of the plot, with a small arrowhead at each named end. **One word per arrow tip**, mono 9px tracked 0.18em, uppercase, beyond the tip (never on the line, never at the midpoint). `"x": "Effort"` is single-ended (a word at the high end only); `"x": ["Cheap", "Costly"]` names both ends.
- Items are dots at their exact position (`x`, `y` from 0 to 100, 50 is the cross): r = 4 in ink, the focal item r = 6 in accent with a bold ink label. Labels (sans, `muted`) sit 8px to the right of the dot, or left / above / below when that would cross an axis, another item or a quadrant name. If no side is free the build fails with `LAYOUT-001` rather than overlap.
- Optional quadrant names (`quadrants.tl|tr|bl|br`) in the outer corners, mono 9px tracked; `focalQuadrant` tints that quadrant `accent @ 0.04` and turns its name accent.

Consultant (`"variant": "consultant"`):

- Four equal scenario cells (≤ 320 × 200) around a 1.2px ink cross with **double-ended** arrows; the cross passes between the cells (40px horizontal, 32px vertical gap). One word at each of the four tips.
- Each cell: a corner tag `NN · Y-WORD / X-WORD` generated from the axis words (so it can never disagree with them), the scenario title (sans 16px 600), and 1–3 description lines (sans 11px, `muted`).
- Exactly one focal cell: `accentTint` fill, accent stroke 1.2px, accent tag, and the whole quadrant behind it tinted `accent @ 0.04`. Other cells: `ink @ 0.04` fill, `muted @ 0.30` stroke.
- The copy needs about 240 × 144px per cell, so this variant needs `doc-wide`, a slide preset or `fit`; at `doc-inline` it fails with `LAYOUT-001`.

## Spec block

```json
{
  "ddVersion": 1, "type": "quadrant", "title": "Q3 roadmap: impact against effort",
  "description": "Eight candidate projects by impact and effort; the schematic skill is the one to start.",
  "quadrant": {
    "x": "Effort", "y": "Impact",
    "quadrants": { "tl": "Do first", "tr": "Major projects", "bl": "Quick wins", "br": "Avoid" },
    "focalQuadrant": "tl",
    "items": [
      { "id": "schematic", "label": "Schematic skill v4", "x": 18, "y": 82, "focal": true },
      { "id": "changelog", "label": "Update changelog", "x": 32, "y": 64 },
      { "id": "nuxt", "label": "Port to Nuxt", "x": 80, "y": 30 }
    ],
    "keys": { "focal": "Start tomorrow", "other": "Candidate project" },
    "note": "Position is the signal; colour marks the one action item."
  }
}
```

Consultant:

```json
{
  "type": "quadrant", "variant": "consultant", "size": "doc-wide", …,
  "quadrant": {
    "x": ["Human", "AI"], "y": ["In-person", "Remote"],
    "cells": [
      { "id": "distributed", "quadrant": "tl", "title": "Distributed humans", "description": ["Async-first, global hiring."] },
      { "id": "agents", "quadrant": "tr", "title": "Agent teams", "description": ["Humans orchestrate; AI", "handles the routine layer."], "focal": true },
      { "id": "office", "quadrant": "bl", "title": "Office classic" },
      { "id": "smart-office", "quadrant": "br", "title": "In-person + AI" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `x`, `y` | One word (letters, digits, hyphen; ≤ 16), or `[low, high]`; no `HIGH` / `LOW` modifiers (`LR-Y-quadrant-005`). Consultant needs both ends (`LR-Y-quadrant-004`) |
| `items[]` | `id`, `label` ≤ 24, `x` / `y` 0–100, at least 3 units off 50 (`LR-Y-quadrant-003`); ≤ 12 items (`LR-Y-quadrant-002`); ≤ 1 `focal` (`LR-Y-quadrant-001`) |
| `quadrants`, `focalQuadrant` | Corner names (≤ 20) and the tinted "do first" quadrant (standard only) |
| `cells[]` | Consultant only: four cells, one per `quadrant` tl / tr / bl / br (`LR-Y-quadrant-007`); `title` ≤ 24, `description` ≤ 3 lines × 36; exactly one `focal` |
| `keys`, `note` | Legend labels (focal / other) and one italic note line |

Do not use `nodes` or `edges` (`LR-Y-quadrant-006`).

## Budget

≤ 12 items, one accented item (and optionally one tinted quadrant); consultant: exactly four cells, one focal.

## Anti-patterns

- Four filled quadrants in different colours: position and label do the work.
- Items on an axis line (ambiguous quadrant); labels crossing an axis.
- Missing axis names; arrow glyphs, parentheticals or HIGH / LOW in the axis words; labels at the axis midpoint.
- Consultant: unnamed cells (`Scenario 1`, `LR-Y-quadrant-008`), coral on more than one cell, dots inside cells, corner tags that disagree with the axis words (impossible here: tags are generated).

## Checks

| Code | When |
|---|---|
| `LR-Y-quadrant-000` | No `quadrant` block |
| `LR-Y-quadrant-001` | More than one focal item / cell (error), nothing accented (warn) |
| `LR-Y-quadrant-002` | No items, or more than 12 |
| `LR-Y-quadrant-003` | An item within 3 units of the cross |
| `LR-Y-quadrant-004` | Consultant axis with one word |
| `LR-Y-quadrant-005` | Axis word is a modifier (warn) |
| `LR-Y-quadrant-006` | `nodes` / `edges` given |
| `LR-Y-quadrant-007` | Items / cells / variant mismatch, or cells not one per quadrant |
| `LR-Y-quadrant-008` | Unnamed scenario cell (warn) |
| `LR-Y-quadrant-010` | Lint: a dot touches an axis line |
| `LR-Y-quadrant-011` | Lint: an item label crosses an axis line |
| `LR-Y-quadrant-012` | Lint: a dot's position no longer matches its `dd-x` / `dd-y` |

## draw.io notes

Standard: each item is a node (`dd-role=item`), a transparent grid-aligned box holding the dot (a data mark at its exact position, `dd-mark=1`, with `dd-x` / `dd-y`) and the label, so the two move together and callouts can target the item. Consultant: each scenario is a node (`dd-role=scenario`) with its tag, title and description as child cells. The cross, arrowheads (`shape=triangle`), tip words, quadrant names and the tint are decoration. `ddraw lint` re-checks dot positions against the axes after manual edits.
