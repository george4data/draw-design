# Architecture delta

**Use when** the story is a *change* to an architecture: a migration, a redesign, a release that rewires services. Before and After are drawn as two synchronized snapshots on the same grid, with a ledger in between naming every change.
**Don't use** for a single architecture (use `architecture`), for the legacy landscape on its own (use `it-state`), or for a timeline of many releases (use `timeline` or `gantt`).

## Layout grammar

- **Three panels**, left to right: *Before*, *Changes* (the ledger), *After*, each with a title and an optional mono note. Dividers separate them.
- **One grid, two snapshots**: every component has a cell `at: [col, row]` and is drawn at the same panel-relative position in both snapshots, so anything that did not move lines up exactly. A component whose cell changes is `moved` and gives `atAfter`.
- **Status treatments** (components): `unchanged` plain; `added` (After only) double outline; `removed` (Before only) dashed 4,4; `changed` an inset rule; `moved` dotted 1,3; `changed-moved` both. Relations: `added` heavier ink, `removed` dashed 6,4 in soft ink, `changed` relabelled, `rewired` dotted, `changed-rewired` both.
- **Relation labels** carry their id (`r1 · HTTPS`) so the ledger can cite them; a rewired relation without a label reads `r2 · REWIRED`.
- **Ledger**: one numbered entry per change, generated from the statuses in component then relation order (CHANGED, REMOVED, ADDED, MOVED, REWIRED…). `change` replaces the generated sentence. A closing *PRESERVED* line counts what did not change.
- **Key row** under the panels: a swatch per status in use and change totals on the right. No standard legend.
- **Focal**: at most one component, the change the delta is about (accent).

## Spec block

```json
{
  "ddVersion": 1, "type": "architecture-delta", "description": "A durable queue replaces the legacy dispatcher and the fulfilment worker moves behind it.",
  "title": "Order fulfilment, v1 → v2", "size": "fit",
  "architectureDelta": {
    "before": { "label": "Before", "note": "Synchronous dispatch · v1" },
    "after": { "label": "After", "note": "Queued fulfilment · v2" },
    "components": [
      { "id": "api", "label": "Orders API", "sublabel": "/orders · v1", "sublabelAfter": "/orders · v2",
        "status": "changed", "at": [1, 1], "focal": true, "change": "Orders API v1 → v2: enqueue, not dispatch" },
      { "id": "legacy", "label": "Legacy dispatcher", "sublabel": "dispatcher:v1", "status": "removed", "at": [1, 2] },
      { "id": "queue", "label": "Order queue", "sublabel": "durable · at-least-once", "status": "added", "at": [1, 2] },
      { "id": "worker", "label": "Fulfilment worker", "status": "moved", "at": [0, 3], "atAfter": [2, 3] }
    ],
    "relations": [
      { "id": "r2", "from": "api", "to": "legacy", "toAfter": "queue", "status": "rewired" },
      { "id": "r3", "from": "legacy", "to": "worker", "status": "removed" },
      { "id": "r4", "from": "queue", "to": "worker", "status": "added" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `before`, `after` | Panel `label` ≤ 24, `note` ≤ 48 |
| `components[]` | 1–8; `label` ≤ 24, `sublabel` ≤ 28, `at` 0–5 per axis; two components may share a cell only if one is removed and the other added (`LR-Y-architecture-delta-006`) |
| `moved` | Iff `atAfter` differs from `at` (`LR-Y-architecture-delta-001`, also when an added/removed component carries After fields) |
| `changed` | Iff `labelAfter` / `sublabelAfter` differ (`LR-Y-architecture-delta-002`) |
| `relations[]` | 1–10, unique `id` (`-009`); `label` ≤ 10, `labelAfter` for `changed` (`-002`) |
| `rewired` | Iff `fromAfter` / `toAfter` differ (`LR-Y-architecture-delta-003`) |
| Endpoints | Must exist in that snapshot: a relation into a removed component must itself be removed (`-004`) |
| `focal` | ≤ 1 (`-008`) |
| `change` | Ledger text override, ≤ 56 characters |

At most 8 ledger entries (`-005`); a delta with no change warns (`-007`). Do not use top-level `nodes`, `edges` or `zones` (`-010`). Lint re-checks the drawn file: a component that sits at a different panel-relative position in After without being `moved` is `LR-Y-architecture-delta-001`.

## Budget

≤ 8 components and ≤ 10 relations per snapshot (≤ 16 drawn nodes, ≤ 20 drawn connectors), ≤ 8 ledger entries, ≤ 2 accents. Over budget: split the migration into steps, one delta each.

## Anti-patterns

- Re-laying out the After panel: if things move that did not change, the eye reads false changes.
- A change that only appears in the ledger, or only in the picture.
- Every component `changed`: show the two or three that matter and let the rest be unchanged.
- Colour as the only status cue: every status also has a dash, outline or rule.
- Using `moved` for a cosmetic shuffle.

## draw.io notes

Each component is drawn twice (`before-<id>` and `after-<id>`) with `dd-snapshot`, `dd-object` and `dd-status` attributes; relations likewise. The ledger, panel titles, dividers and key row are decoration cells. Status is not a node treatment, so the standard legend strip is replaced by the bespoke key row. Edges are routed by the orthogonal router inside each panel; relation labels sit at the midpoint of the longest run. Status colours stay on the palette (ink, soft, accent); outline and dash patterns carry the status, so it survives greyscale printing.
