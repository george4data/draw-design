# Loop / flywheel

**Use when** a cycle really returns to its start **and** every pass writes durable state back to one shared centre: a flywheel, an operating loop, a feedback loop where memory, standards or evidence accumulate. The reader must see both motions at once: work advancing clockwise, and each station writing back to the hub.
**Don't use** when the path ends or branches toward an outcome (flowchart), when nothing accumulates in the centre (a plain cycle or steps), or for more than eight stations (split into an overview loop plus detail diagrams).

## Layout grammar

- One **hub** (the one dark element: `ink` fill, `paper` text) at the centre; 5–8 **stations** on a circle of radius `R` around it. Station 0 sits at twelve o'clock; the others follow clockwise at equal `360°/N` steps. Order is semantic.
- **Ring flow**: solid `muted` connectors from each station to the next, the last returning to the first. Every segment is a piece of **one circle** (same centre, same radius); it leaves the source box where the circle crosses its outline and lands on the destination's outline.
- **Write-back spokes**: dashed `soft` connectors (edge kind `return`), true radii from a station's inner edge to the hub's outline. Spokes never cross each other or the ring.
- Spoke labels are optional and curated (`spokeLabel`, ≤ 14, uppercase): beside the spoke on the side the ring flows toward, 8px off the stroke, on a paper mask.
- At most one **focal** station (`accentTint` fill, `accent` stroke and name): the editorial gate.
- `R` is 240px when it fits and shrinks in 4px steps while stations keep 16px between each other and 24px from the hub, and each ring segment stays at least 32px long. A 6-station loop needs `doc-wide` (or `fit`, `social-square`, a print preset); `doc-inline` fails with `LAYOUT-001`. The presentation ramp's larger boxes need `fit` or `social-square`.
- Legend: `FLOW` / `WRITE-BACK`. `note`: one italic line under the figure.

## Spec block

```json
{
  "ddVersion": 1, "type": "loop", "size": "doc-wide", "title": "The self-improving loop",
  "description": "Six stations run clockwise; every station writes back to one shared record.",
  "loop": {
    "hub": { "id": "memory", "label": "Shared memory", "sublabel": "one record, every loop" },
    "stations": [
      { "id": "capture", "label": "Capture", "sublabel": "signals in / intake", "spokeLabel": "SIGNALS" },
      { "id": "research", "label": "Research", "sublabel": "evidence pulled" },
      { "id": "decide", "label": "Decide", "sublabel": "human approves", "focal": true },
      { "id": "act", "label": "Act", "sublabel": "work ships", "spokeLabel": "OUTCOMES" },
      { "id": "measure", "label": "Measure", "sublabel": "outcomes logged" },
      { "id": "learn", "label": "Learn", "sublabel": "playbook updated" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `hub` | Exactly one: `id`, `label` ≤ 24, `sublabel` ≤ 28. Accumulated state, not a seventh step |
| `stations[]` | 5–8 (schema), clockwise from the top; `label` ≤ 20, `sublabel` ≤ 24 |
| `stations[].focal` | At most one (`LR-Y-loop-001`) |
| `stations[].writeBack` | Default `true`: a dashed spoke to the hub. At least one station must write back (`LR-Y-loop-002`) |
| `stations[].spokeLabel` | ≤ 14; only on a station that writes back (`LR-Y-loop-003`); label at most half the spokes (`LR-Y-loop-004`, warn) |
| `note` | One italic line (≤ 80) |

The ring and spoke edges are generated (ids `<station>-next`, `<station>-writeback`); do not use `nodes`, `edges` or `zones` (`LR-Y-loop-005`).

## Budget

5–8 stations plus exactly one hub; up to 16 edges (8 ring + 8 spokes); one accented station.

## Anti-patterns

- Two hubs: two accumulated states are two diagrams (`LR-Y-loop-006` in lint).
- Solid spokes: they read as primary flow and kill the write-back signal.
- Uneven station angles; a ring mixing arcs with orthogonal or straight segments.
- Connectors through the hub; accent on several stations.
- A "cycle" that never actually returns: that is a flowchart drawn in a circle.

## Checks

| Code | When |
|---|---|
| `LR-Y-loop-001` | More than one focal station (also re-checked by `ddraw lint`) |
| `LR-Y-loop-002` | No station writes back |
| `LR-Y-loop-003` | `spokeLabel` on a station with `writeBack: false` |
| `LR-Y-loop-004` | More than half the spokes labelled (warn) |
| `LR-Y-loop-005` | `nodes` / `edges` / `zones` given |
| `LR-Y-loop-006` | Lint: more than one hub cell |

## draw.io notes

Stations (`dd-role=station`) and the hub (`dd-role=hub`) are nodes; ring arcs and spokes are real connectors with source and target, so they follow the boxes when moved. draw.io has no circular-arc connector: each ring segment is a `curved=1` edge through waypoints sampled every 6° on the station circle (`edgeStyle=none`), which draw.io renders as a smooth spline lying on the circle; the reference's exact SVG `A R R 0 0 1` arcs and 6px marker gap before the hub are approximated (arrowheads land on the outline). Ring arcs and spokes are documented orthogonal-rule exemptions (PRD §12.6); because lint does not read the registry's `orthogonalExempt` yet, the spokes also carry `curved=1` (a two-point curved edge is still straight), which is what exempts them from LR-C001. Attach points are kept 10px clear of box corners.
