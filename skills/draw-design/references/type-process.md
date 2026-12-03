# Process

**Use when** a sequential business process runs across several actors and the reader must see **who** does each step, **what data** enters and leaves it, and **which tool** is used: responsibility audits, data-quality gate reviews, cross-divisional handoff maps.
**Don't use** when payloads and tools don't matter (swimlane is simpler), for branching decision logic (flowchart), for onstage vs offstage work (service blueprint), or for a short method with no actors (steps).

## Layout grammar

- **Lanes** are actors, top to bottom, with an uppercase label in the left column and alternating light tints. Each lane has a 2–3 letter `key` shown as the role chip on every card in it.
- **Steps** are columns, left to right, with a numbered chip and an uppercase label in the header. The focal step's chip and label turn accent (default: the focal node's step).
- **Nodes** are step cards, one per (lane, step) cell that has work; empty cells draw nothing. A card shows the role chip, the `title`, an `in → out` line (`flow`), the `tool`, and IN / OUT data chips at the bottom corners.
- **Flows are single-bend and run left to right**: exit the right side, one right-angle bend, enter the top (target below) or bottom (target above); same-lane flows run straight into the left side. A flow must move to a later step, and its route must be clear of other cards: if it is not, swap step assignments or split the diagram (`LR-Y-process-006`).
- Flows into or out of the focal node turn accent automatically (critical handoff). `"trigger": true` draws a dashed orchestration trigger. Flows are unlabelled.
- Exactly one focal node: the one that receives the critical handoff.

## Spec block

```json
{
  "ddVersion": 1, "type": "process", "title": "Order to cash", "size": "doc-wide",
  "description": "An order moves through support, the warehouse and finance; allocation decides whether it ships on time.",
  "process": {
    "lanes": [
      { "id": "customer", "label": "Customer", "key": "CUS" },
      { "id": "support", "label": "Support", "key": "SUP" },
      { "id": "warehouse", "label": "Warehouse", "key": "WHS" }
    ],
    "steps": [
      { "id": "order", "label": "Order" },
      { "id": "verify", "label": "Verify" },
      { "id": "allocate", "label": "Allocate", "focal": true }
    ],
    "nodes": [
      { "id": "place", "lane": "customer", "step": "order", "title": "Place order", "flow": "cart → order", "tool": "storefront", "out": "DB" },
      { "id": "check", "lane": "support", "step": "verify", "title": "Verify order", "flow": "order → cleared", "tool": "service desk", "in": "DB", "out": "DB" },
      { "id": "allocate", "lane": "warehouse", "step": "allocate", "title": "Allocate stock", "flow": "order → pick list", "tool": "inventory system", "in": "DB", "focal": true }
    ],
    "flows": [
      { "from": "place", "to": "check" },
      { "from": "check", "to": "allocate" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `lanes[]` | 1–6; `id`, `label` (≤ 16), `key` (2–3 capitals, the role chip) |
| `steps[]` | 2–12; `id`, `label` (≤ 10, ≤ 9 reads best), optional `focal` (at most one, `LR-Y-process-002`) |
| `nodes[]` | 1–12; `lane` and `step` name a lane and a step id (`LR-Y-process-003`); one node per cell (`LR-Y-process-004`) |
| `nodes[].title` | ≤ 20 characters, one line |
| `nodes[].flow` / `tool` | ≤ 24 characters each (`order → pick list`, `inventory system`) |
| `nodes[].in` / `out` | Data chip code: `LS` list / task, `DB` records, `TB` table, `FL` document, `WB` web / public. No IN chip in the first step, no OUT chip in the last (`LR-Y-process-007`, warning) |
| `nodes[].focal` | Exactly one (`LR-Y-process-001`) |
| `flows[]` | ≤ 16; `from` / `to` node ids, a later step (`LR-Y-process-005`), clear route (`LR-Y-process-006`); `trigger: true` for a dashed trigger |

Do not use top-level `nodes`, `edges` or `zones` with this type (`LR-Y-process-008`). A lane with no node warns (`LR-Y-process-009`).

The figure is wide: a card is about 130px and each step column adds 24–64px. Six steps fit `doc-wide`; more need a slide preset or `fit`. If it does not fit, the build fails with `LAYOUT-001`; text never shrinks.

## Budget

≤ 6 lanes, ≤ 12 steps, ≤ 12 nodes, ≤ 16 flows, 1 focal node plus its accent in / out flows (≤ 3 accent elements), 2 data chips per card. Above that: split into overview + detail.

## Anti-patterns

- Placeholder cards in empty cells: leave the cell empty.
- Diagonal or multi-bend arrows; flows that enter a card from the left from another lane, or leave from the top or bottom.
- More than one focal node or focal step.
- Every arrow in the same style when some are orchestration triggers: mark them `trigger`.
- Labels on every arrow: the step and lane already carry the meaning.
- Data chips on a card whose title wraps: shorten the title.
- More than 12 steps without splitting.

## draw.io notes

Each card is a rounded node (`dd-role=step`); its role chip, flow and tool lines and data chips are child decoration cells (`parent` = the card), so they move with it. Lanes, the header and the label column are decoration cells. Flows are pre-routed with explicit waypoints and ports. Data chip colours come from the theme's categorical series; per-node colour overrides of the reference are not supported (theme colours only).
