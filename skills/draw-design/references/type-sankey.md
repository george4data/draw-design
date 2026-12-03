# Sankey

**Use when** a quantity splits and merges across exactly three stages and the reader must compare magnitudes: a compute or cost budget by stage and outcome, headcount allocation, volume routing. Band thickness carries the data.
**Don't use** for a single narrowing quantity (pyramid / funnel), a plain step sequence where nothing splits or merges (process or steps), more than three stages (split into two linked sankeys), or when magnitudes do not matter.

## Layout grammar

- Exactly three columns, left to right, each headed by an uppercase eyebrow (`columns`). Nodes are 12px ink bars; a node's height is its quantity times **one** px-per-unit constant `k` for the whole diagram. Bars in a column stack in spec order (order them to avoid crossings).
- Flows are filled ribbons, one closed path each: the top edge is a cubic Bézier from the source bar to the target bar whose two control points both sit on the mid x between the columns, the bottom edge the same curve run back. Every band leaves and arrives horizontally. No arrowheads: direction is the column order. Each node stacks its outgoing ribbons in target order and its incoming ribbons in source order, so ribbons never share an attach point.
- Ordinary ribbons are muted at 18% opacity; the ribbons of the one focal path are accent at 28%, painted last among ribbons.
- Labels: name (sans 600) with the quantity under it (mono, muted). Column 1 outside left, right-aligned; column 3 outside right; column 2 centred in the 44px gutter above its bar, on clean paper (no mask).
- Scale: when the flow values share a quantum (e.g. all multiples of 200), `k` makes every flow a whole number of 4px steps, so the drawn area is exactly the printed number. Otherwise thicknesses are rounded to 4px and each middle node is reconciled so its in- and outflows still sum to its bar; a ribbon that would be under 4px fails with `LAYOUT-001` (fold it into an "other" flow). Bars total ≤ 320px at `fit`, ≤ 480px otherwise.
- Legend strip at the bottom: flow, focal path and node swatches (labels from `keys`) and an optional italic `note`.

## Spec block

```json
{
  "ddVersion": 1, "type": "sankey", "size": "doc-wide", "title": "Where a month of CI compute goes",
  "description": "12,000 CI minutes split across test stages and merge into outcomes; flaky reruns are the accent path.",
  "sankey": {
    "columns": ["Budget", "Test stage", "Outcome"],
    "unit": "min",
    "nodes": [
      { "id": "ci", "label": "CI minutes", "column": 0 },
      { "id": "unit", "label": "Unit tests", "column": 1 },
      { "id": "build", "label": "Build", "column": 1 },
      { "id": "passed", "label": "Passed", "column": 2 },
      { "id": "flaked", "label": "Flaked", "column": 2 }
    ],
    "flows": [
      { "from": "ci", "to": "unit", "value": 5200 },
      { "from": "ci", "to": "build", "value": 2000 },
      { "from": "unit", "to": "flaked", "value": 800, "focal": true },
      { "from": "unit", "to": "passed", "value": 4400 },
      { "from": "build", "to": "passed", "value": 2000 }
    ],
    "keys": { "flow": "Flow · stage routing", "focal": "Flaked path · reruns", "node": "Node · stage total" },
    "note": "Flaky reruns burn ~11% of these CI minutes."
  }
}
```

| Field | Rule |
|---|---|
| `columns` | Exactly 3 eyebrow headers (`LR-Y-sankey-001`) |
| `unit` | Printed after each quantity (`min`, `%`; `$ € £ ¥` prefix) |
| `nodes[]` | `id`, `label` ≤ 24 characters, `column` 0–2 (every column needs a node). Optional `value` must equal the sum of its flows (`LR-Y-sankey-002`); it is computed otherwise |
| `flows[]` | `from` → `to` one column to the next (`LR-Y-sankey-003`), `value` > 0 (`LR-Y-sankey-005`), one flow per pair (`LR-Y-sankey-007`) |
| `flows[].focal` | The ribbons of one connected path (`LR-Y-sankey-006`); they count as one accent |
| `keys` | Legend labels for `flow`, `focal`, `node` |
| `note` | One italic line on the legend row |

Conservation (`LR-Y-sankey-002`): every middle node sends out what it takes in, every node has flows on the sides it needs, and the three column totals are equal. Do not use top-level `nodes` or `edges` (`LR-Y-sankey-008`).

## Budget

Exactly 3 columns, ≤ 8 nodes, ≤ 12 flows (`LR-Y-sankey-004`), one focal path. Over budget: split into an overview sankey (stage 1 → 2) and a detail sankey (stage 2 → 3).

## Anti-patterns

- Ribbons meeting a bar at a slant (controls not on the mid x) — impossible here by construction.
- A mask behind a column-2 label; labels flush to the top of their gutter.
- A bar that disagrees with its printed number: choose grid-friendly quantities when the data are yours.
- Ribbons crossing more than once: reorder the nodes in that column.
- Ribbons under 4px: fold them into an "other" flow.
- A hue per flow: muted for ordinary flows, accent for the one path that carries the point.
- Quantities that do not balance.

## Checks

| Code | When |
|---|---|
| `LR-Y-sankey-000` | No `sankey` block |
| `LR-Y-sankey-001` | Not exactly 3 columns, a node outside columns 0–2, or an empty column; lint: the file's bars are not in 3 columns |
| `LR-Y-sankey-002` | Conservation broken (middle node in ≠ out, a node without inflow/outflow, a stated `value` that differs, column totals differ); lint: column totals differ |
| `LR-Y-sankey-003` | A flow to an unknown node or not from one column to the next |
| `LR-Y-sankey-004` | More than 8 nodes or 12 flows |
| `LR-Y-sankey-005` | A flow value that is not positive; lint: a ribbon under 4px |
| `LR-Y-sankey-006` | No focal flow (warn) or focal ribbons that are not one connected path |
| `LR-Y-sankey-007` | Two flows between the same nodes |
| `LR-Y-sankey-008` | Top-level `nodes` / `edges` given |
| `LR-Y-sankey-009` | Lint: a bar's height is more than one 4px step off its value × the diagram's `k` |

## draw.io notes

Each node is a bar (`dd-role=stage`) carrying `dd-meta-column` and `dd-meta-value`; its name and quantity are child text cells, so a bar and its labels move together. Each ribbon is one movable cell with an inline computed stencil (`shape=stencil(…)`, PRD §12.3 S3; *Edit Shape* shows the path) and carries `dd-from`, `dd-to`, `dd-value` and `dd-thickness`. Ribbons are decoration, not connectors: they do not follow a moved bar. `ddraw lint` re-reads the bars, so a bar resized by hand is reported (`LR-Y-sankey-009`).

Approximations vs the reference: ribbon fills use `fillOpacity` on the muted / accent colour instead of an `rgba()` fill; the column-2 gutter is 44px (label centred, 8px clear on each side) instead of 32px; outer-column gaps grow so stacked outside labels never touch; the legend uses the house strip (mono uppercase labels).
