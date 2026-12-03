# Medallion

**Use when** one dataset is stored in 3–6 tiers that differ in quality or access level (raw landing zone → anonymised → staging → aggregated → archive) and the reader needs to see what each bucket holds, who writes it, with which tool and format, and how data is promoted from tier to tier.
**Don't use** for a workflow with role lanes (process or swimlane), for the cluster architecture rather than the storage tiers (architecture / high-level), or when data flows back to an earlier tier (a medallion only promotes left to right).

## Layout grammar

- One row of equal tier cards, left to right, 16px apart. A card is a rounded swimlane: tinted header band with the tier name, then the bucket (mono), the field rows *Tool / Format / Writer* (sans label, mono value, up to two lines each), and the example payload anchored to the bottom of the card under an `exampleLabel` eyebrow. Field rows line up across cards.
- Card width is the content width divided by the tier count, capped at 200px (184px at `fit`), never under 136px. Card height follows the copy and is the same for every card.
- Four tier looks: `outer` (first tier: muted stroke, muted header tint), `default` (ink stroke, white body), `focal` (accent stroke 1.6, accent tints; its bucket and example lines turn accent), `cold` (last tier: dashed muted stroke, paper-2 body). Without `style`, the first tier is outer, the last cold, the rest default; `focal: true` overrides.
- Promotions are arcs **over the top** of the cards: out of the source card's top (8px right of centre), peaking 64px above the cards, down into the next card's top (8px left of centre) with an arrowhead. The uppercase verb sits inside the arc. The arc into the focal tier is accent (1.6); `style: "lifecycle"` is dashed. Arcs only join neighbours, left to right.
- `paths` (0–2) are write-method cards in a row under the tiers: a tag chip, a sans title, a mono sub line.
- Text never shrinks: a value that needs a third line, a word wider than the card, or an arc label wider than the arc fails with `LAYOUT-001`.

## Spec block

```json
{
  "ddVersion": 1, "type": "medallion", "size": "doc-wide",
  "title": "Five-tier e-commerce analytics storage",
  "description": "Clickstream and orders move from raw through anonymized, staging and aggregated tiers before archiving.",
  "medallion": {
    "tiers": [
      { "id": "raw", "name": "Raw", "bucket": "raw-commerce",
        "fields": { "tool": "NiFi ingest", "format": "JSON · Parquet", "writer": "Data Engineer" },
        "example": ["clickstream events", "order records"] },
      { "id": "anon", "name": "Anonymized", "bucket": "anon-commerce", "fields": { "tool": "Trino SQL" }, "example": ["session pseudonyms"] },
      { "id": "marts", "name": "Aggregated", "bucket": "analytics-marts", "focal": true, "example": ["daily conversion rate"] },
      { "id": "archive", "name": "Archive", "bucket": "archive-commerce", "example": ["closed order snapshots"] }
    ],
    "exampleLabel": "E-commerce example",
    "promotions": [
      { "from": "raw", "to": "anon", "label": "MASK IDS" },
      { "from": "anon", "to": "marts", "label": "AGGREGATE" },
      { "from": "marts", "to": "archive", "label": "LIFECYCLE", "style": "lifecycle" }
    ],
    "paths": [{ "tag": "SQL path", "title": "Trino INSERT INTO … SELECT", "sub": "filter · join · aggregate" }]
  }
}
```

| Field | Rule |
|---|---|
| `tiers[]` | 3–6 tiers, left to right. `id` (callouts may target it), `name` ≤ 20 characters |
| `tiers[].bucket` | Optional bucket / schema name, mono, one line |
| `tiers[].fields` | `tool`, `format`, `writer` (each optional, ≤ 2 lines in the card) |
| `tiers[].example` | 1–2 short lines of what the tier actually holds (`LR-Y-medallion-005` warns when missing) |
| `tiers[].style` | `outer` \| `default` \| `cold`; omit for the defaults above. Not on the focal tier (`LR-Y-medallion-003`) |
| `tiers[].focal` | Exactly one tier (`LR-Y-medallion-001`): the tier downstream consumers query |
| `exampleLabel` | Eyebrow over every example section (default `Example`) |
| `promotions[]` | `from` → `to` between neighbouring tiers, left to right (`LR-Y-medallion-002`); `label` an uppercase verb ≤ 14 characters; `style` `normal` \| `lifecycle` (dashed) |
| `paths[]` | 0–2 write-method cards: `tag`, `title`, optional `sub` |

Do not use `nodes` or `edges` with this type (`LR-Y-medallion-004`).

## Budget

3–6 tiers, one promotion per adjacent pair (`LR-Y-medallion-006` warns on gaps), one focal tier plus its incoming arc (2 accent elements), ≤ 2 path cards. Five tiers with paths need `doc-wide`, `print-a4-landscape` or `fit`; `doc-inline` is too short.

## Anti-patterns

- More than one focal tier; accent on a tier and on unrelated arcs.
- The dashed cold look on a tier that is not the archive (`LR-Y-medallion-003` warns).
- Backflow or skip arrows (aggregate writing back to raw); bidirectional promotions.
- Path cards that explain what a tier holds: that belongs in the tier's fields and example.
- Long arc labels ("CALCULATE & SUMMARIZE"): use one verb, e.g. AGGREGATE.
- Tiers without an example payload: the diagram turns abstract.

## Checks

| Code | When |
|---|---|
| `LR-Y-medallion-000` | No `medallion` block |
| `LR-Y-medallion-001` | Not exactly one focal tier (none: warn); lint: more than one |
| `LR-Y-medallion-002` | A promotion to an unknown tier, not between neighbours left to right, or duplicated; lint: same on the file |
| `LR-Y-medallion-003` | `style` on the focal tier (error); a cold tier that is not last (warn) |
| `LR-Y-medallion-004` | `nodes` / `edges` given |
| `LR-Y-medallion-005` | A tier without `example` (warn) |
| `LR-Y-medallion-006` | Not one promotion per adjacent pair (warn) |
| `LR-Y-medallion-007` | Lint: the accent arc is not the one into the focal tier (warn) |

## draw.io notes

Each tier is one node (`dd-role=tier`): a native rounded `swimlane` (header band = `fillColor`, body = `swimlaneFillColor`, no divider line) whose bucket, field and example text are child cells, so a card moves as one. Promotions are real edges between the tier cells, `edgeStyle=none;curved=1` through four points (exit, two at the peak height, entry): draw.io draws a quadratic spline that leaves and lands vertically and peaks exactly at the middle, where the label sits 28px below the peak. They stay attached when a card is moved (draw.io keeps the waypoints: drag them to reshape the arc). The pipeline legend lists focal tier / tier and the two arc kinds; the cold and lifecycle looks are not in it.

Approximations vs the reference: the arcs are quadratic splines through waypoints instead of cubic Béziers with controls at the top of the canvas; the two arcs meeting at a card's top are 16px apart instead of sharing one point (connector spacing rule `LR-C004`); the reference's per-tier `color: "#hex"` override is not offered (off-palette colours fail `LR-T001`); header and focal tints use the nearest theme alpha steps (ink 0.05, accent 0.15 / 0.08, muted 0.20 instead of 0.06, 0.14 / 0.07, 0.18); card height follows the copy instead of a fixed 380px.
