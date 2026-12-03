# Data flow

**Use when** a data pipeline runs across organisational roles and the reader must see **who** touches the data at each stage and **what shape** it has when it changes hands: a data platform (admins → engineers → scientists → consumers), an ingestion-to-insight path, a request queue in front of a constrained team, or a conversation being turned into a structured record. Each card carries typed payload chips (input left, output right), and one cross-role handoff is the point of the figure.
**Don't use** for a business process where payload types don't matter (swimlane), when tools and per-step data quality gates are the story across more than 4 actors (process), for system components and protocols (architecture), or for branching decisions (flowchart).

## Layout grammar

- **Lanes** are roles, top to bottom (≤ 4), with an uppercase label in the left column (multi-word labels break onto two balanced lines) and alternating light tints. Each lane has a 2–3 letter `key`, shown as the role chip on every card in it.
- **Steps** are pipeline stages, left to right (≤ 6), with a numbered pill (`01`, `02`, …) and an uppercase label in the header. The focal step's pill and label turn accent (default: the focal node's step).
- **Nodes** are cards, one per (lane, step) cell that has work; empty cells draw nothing. A card shows the role chip, the `title`, a `sub` line (what happens, `raw → staging → anon`), the `tool`, and the **payload chips**: input at the bottom-left, output at the bottom-right. A hint under the grid says `LEFT CHIP = INPUT · RIGHT CHIP = OUTPUT`.
- **Flows run left to right with one bend**: exit the right side, one right-angle bend, enter the top (target below) or bottom (target above); a same-lane flow runs straight into the left side. A flow between two lanes **in the same step** drops straight down (or up) between the cards (an admin action enabling the engineers' work, a published view read by consumers). A flow's route must be clear of other cards (`LR-Y-data-flow-006`).
- **Flow kinds**: `handoff` (default, muted solid), `trigger` (dashed: a governance action enables downstream work, no payload), `publish` (link blue: published / externally consumed output), `defer` (dashed soft: the deferred or rejected outcome of a queue).
- **Exactly one focal handoff**: the cross-role flow into the focal node, `focal: true`, accent, and the **only labelled arrow**: a short payload descriptor (`anon data`), uppercase, accent, on a paper mask beside the horizontal run.
- **Typed payloads chain**: on a handoff, publish or focal flow the source's `out` chip should equal the target's `in` chip (`LR-Y-data-flow-010`, warning). Triggers carry no payload.

### Patterns

Set top-level `"pattern"` to have the pattern's required primitives and tighter budget checked (`LR-Y-data-flow-011` for a pattern this type does not draw).

- **`fan-in-queue`** — several producers converge on one constrained service. Exactly one card has `capacity` (`8/day`, drawn as `CAP 8/DAY` between its chips) and a `queue` (`slots` 1–5, `depth` filled slots, drawn as slot marks with a `4/5` count in the card's top row). 2–5 distinct sources flow into it; it has exactly one admitted outcome and one `kind: "defer"` outcome; ≤ 9 nodes (`LR-Y-data-flow-012`). The bottleneck is the focal node; its incoming flows are peers, so no focal flow is required. Single-bend routing means the two outcomes leave the bottleneck's lane (one up, one down): put the bottleneck in the middle lane.
- **`unstructured-to-artifact`** — a loose conversation becomes a durable record. The source card has `excerpt` lines (≤ 4 in all): statements render as italic quotes, lines starting `Q:` are clarifying questions. The artifact card has `fields` (`name`, optional `value`; a missing value renders as a dashed `UNKNOWN` tag) on a tinted band with a stronger border. `from: n` cites excerpt line *n* (1-based, counted across cards) and draws the same numbered provenance marker on the line and the field. Required: a source excerpt with a `Q:` line, one artifact, 1–3 provenance links, at least one unknown field, and the focal node as the one transformation (source → focal → artifact) (`LR-Y-data-flow-013`).

## Spec block

```json
{
  "ddVersion": 1, "type": "data-flow", "title": "Analytics platform data flow", "size": "doc-wide",
  "description": "Engineers land and stage the data, scientists model the anonymised tables and consumers read the published views.",
  "dataFlow": {
    "lanes": [
      { "id": "engineers", "label": "Data engineers", "key": "ENG" },
      { "id": "scientists", "label": "Data scientists", "key": "SCI" },
      { "id": "consumers", "label": "Data consumers", "key": "CON" }
    ],
    "steps": [
      { "id": "store", "label": "Store" },
      { "id": "transform", "label": "Transform" },
      { "id": "analyze", "label": "Analyze", "focal": true },
      { "id": "publish", "label": "Publish" }
    ],
    "nodes": [
      { "id": "raw", "lane": "engineers", "step": "store", "title": "Raw store", "sub": "raw landing zone", "tool": "object store", "in": "DB", "out": "DB" },
      { "id": "stage", "lane": "engineers", "step": "transform", "title": "Clean and stage", "sub": "raw → staging → anon", "tool": "NiFi · Trino", "in": "DB", "out": "TB" },
      { "id": "model", "lane": "scientists", "step": "analyze", "title": "Explore and model", "sub": "anon data → insights", "tool": "JupyterHub", "in": "TB", "out": "FL", "focal": true },
      { "id": "findings", "lane": "scientists", "step": "publish", "title": "Publish findings", "sub": "models → dashboards", "tool": "Superset", "in": "FL", "out": "TB" },
      { "id": "query", "lane": "consumers", "step": "publish", "title": "Query insights", "sub": "aggregated views", "tool": "Trino (read-only)", "in": "TB" }
    ],
    "flows": [
      { "from": "raw", "to": "stage" },
      { "from": "stage", "to": "model", "focal": true, "label": "anon data" },
      { "from": "model", "to": "findings" },
      { "from": "findings", "to": "query", "kind": "publish" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `lanes[]` | 1–4 roles; `id`, `label` (≤ 24, two words read best: `Data engineers`), `key` (2–3 capitals, the role chip) |
| `steps[]` | 2–6; `id`, `label` (≤ 10, ≤ 9 reads best), optional `focal` (at most one, `LR-Y-data-flow-002`) |
| `nodes[]` | 1–12; `lane` and `step` name a lane and a step id (`LR-Y-data-flow-003`); one card per cell (`LR-Y-data-flow-004`) |
| `nodes[].title` | ≤ 20 characters, one line |
| `nodes[].sub` / `tool` | ≤ 24 characters each; `sub` says what happens to the data, `tool` what does it |
| `nodes[].in` / `out` | Payload chip: `WB` web / public, `DB` dataset / raw file, `TB` table / analysis-ready, `FL` file / report / export, `LS` live stream / event. Either may be omitted (a source has no `in`, a sink no `out`) |
| `nodes[].focal` | Exactly one: the node that receives the focal handoff (`LR-Y-data-flow-001`) |
| `nodes[].capacity` / `queue` | Bottleneck of `fan-in-queue`: capacity text ≤ 12 (`8/day`); `queue: {slots 1–5, depth 0–slots}` (`LR-Y-data-flow-014`) |
| `nodes[].excerpt` | ≤ 4 lines of ≤ 28 characters; `Q:` starts a clarifying question |
| `nodes[].fields` | ≤ 6 of `{name ≤ 12, value? ≤ 14, from? 1–4}`; `from` must name an existing excerpt line, and a card cannot carry both `excerpt` and `fields` (`LR-Y-data-flow-015`) |
| `flows[]` | ≤ 14; `from` / `to` node ids in a later step, or another lane of the same step (`LR-Y-data-flow-005`), clear route (`LR-Y-data-flow-006`); `kind` handoff / trigger / publish / defer |
| `flows[].focal` / `label` | Exactly one focal flow: into the focal node, a handoff, labelled (≤ 14 characters); a label on any other flow is an error (`LR-Y-data-flow-007`) |

Do not use top-level `nodes`, `edges` or `zones` with this type (`LR-Y-data-flow-008`). A lane with no card warns (`LR-Y-data-flow-009`).

The figure is wide and tall: a card is about 136–160px wide and 84px tall (excerpt and field cards grow by 16px a row), each step column adds 24–56px, each lane 108px. Five steps and four lanes fit `doc-wide` and `print-a4-landscape`; more need `print-a3-landscape` or `fit`. If it does not fit, the build fails with `LAYOUT-001`; text never shrinks.

## Budget

≤ 4 lanes, ≤ 6 steps, ≤ 12 nodes, ≤ 14 flows, exactly 1 focal node and 1 focal (labelled) flow (2 accent elements), 2 payload chips per card. `fan-in-queue`: ≤ 5 sources, ≤ 5 queue slots, 1 bottleneck, 2 outcomes, ≤ 9 nodes. `unstructured-to-artifact`: ≤ 4 exchanges, ≤ 6 fields, 1 transformation, ≤ 3 provenance links. Above that: split into two diagrams (ingestion pipeline / analytics pipeline).

## Anti-patterns

- Placeholder cards in empty cells: leave the cell empty.
- More than one labelled arrow; labels that restate the chips (`data`, `flow`).
- Diagonal or multi-bend arrows; arrows that leave a card from the top or bottom except a same-step drop.
- Accent on more than one node, one step and one arrow.
- Payload chips that change on the wire (`out: TB` into `in: DB`) without a reason.
- A trigger drawn as a handoff, or governance actions mixed into the data path unmarked.
- An equal-width pipeline that hides contention when the story is a queue: use `fan-in-queue`.
- “AI magic” between a chat and a record, fields with no source, or invented certainty: use `unstructured-to-artifact` and leave unknowns unknown.

## draw.io notes

Each card is a rounded node (`dd-role=step`); its role chip, sub and tool lines, payload chips (`dd-data`, `dd-chip=in|out`), queue slots (`dd-queue=filled|empty`), capacity, excerpt lines, field rows, `UNKNOWN` tags and provenance markers are child decoration cells (`parent` = the card), so they move with it. Lanes, lane labels, the header pills and the chip hint are decoration cells. Flows are pre-routed with explicit waypoints and ports (rounded corners); the focal label is the edge's own label, accent and bold, with a paper background mask.

Approximations of the upstream HTML/SVG design: no dot-grid background (draw.io has no pattern fill; lanes keep their alternating tints); the legend is the standard one-strip legend (task treatments, the payload codes used, the flow kinds used) instead of the three-row `STEPS / DATA TYPE / FLOW` strip, with the input/output hint drawn under the grid; triggers use the house async style (dashed, open arrowhead) rather than a dashed line with a filled head; per-node / lane / step `color` overrides are not supported (theme colours only, LR-T001); provenance markers and `UNKNOWN` tags are centred on their text row, so they are exempt from the 4px grid as marks.
