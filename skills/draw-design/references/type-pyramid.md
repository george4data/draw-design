# Pyramid / funnel

**Use when** a few levels form a ranked hierarchy where the narrow end is rarer, more valuable or more important (hierarchy of needs, value pyramid, content importance stack), or when an audience narrows stage by stage to a conversion (funnel).
**Don't use** for data that is not hierarchical (use a tree or a bar chart), for ordered steps where nothing narrows (steps), or for a funnel whose drop is so steep that the last stage cannot hold its label (bar chart).

## Layout grammar

- **Pick one orientation.** `"orientation": "pyramid"` (default) points up: the apex is a triangle, the base the widest level. `"orientation": "funnel"` is the same silhouette flipped: widest at the top, the conversion at the bottom.
- Levels are listed **top to bottom as drawn**. 4–6 levels, all the same height (56–72px; the build picks the largest that fits). A pyramid's apex is drawn up to twice as tall so its label sits in the wide lower part of the triangle.
- Widths taper **linearly** from the base. A funnel with `value` on every level uses **honest widths**: each stage's top edge is proportional to its value.
- Each level shows its `label` (sans 600) and an optional `sublabel` (mono) centred inside the shape. Labels never touch the slanted edges; if one does not fit, the build fails with `LAYOUT-001` (use `doc-wide` or `fit`, or shorter copy). Text never shrinks.
- `note` per level: a short mono annotation right of the slanted edge (a cadence, a count, a drop-off such as `−40%`).
- Exactly one level is `focal` (accent outline and tint, accent label and note): the apex of a pyramid, the conversion stage or the bottleneck of a funnel. **Never the widest level.**
- `axis` (optional): a vertical arrow left of the silhouette with a tracked label, e.g. `rarer · fewer · compounds` (points up for a pyramid, down for a funnel).
- `note` on the block: one italic caption under the figure.

## Spec block

```json
{
  "ddVersion": 1, "type": "pyramid", "title": "The publishing pyramid",
  "description": "Four content levels from daily posts at the base to a flagship book at the apex.",
  "pyramid": {
    "levels": [
      { "id": "book", "label": "Flagship book", "sublabel": "every 3–5 years", "note": "the apex", "focal": true },
      { "id": "guides", "label": "Long-form guides", "sublabel": "quarterly · 4,000+ words", "note": "~4/yr" },
      { "id": "essays", "label": "Essays", "sublabel": "weekly · 800–1,500 words", "note": "~48/yr" },
      { "id": "posts", "label": "Short posts", "sublabel": "daily · ~200 words", "note": "~240/yr" }
    ],
    "axis": "rarer · fewer · compounds",
    "note": "The base funds the apex. The apex defines the base."
  }
}
```

A funnel: `"orientation": "funnel"` and `"value"` on every level (largest first), e.g. `{ "id": "paid", "label": "Paid", "sublabel": "9,000", "note": "−40%", "value": 9000, "focal": true }`.

| Field | Rule |
|---|---|
| `orientation` | `pyramid` (default) or `funnel` |
| `levels[]` | 3–6, top to bottom; fewer than 4 warns (`LR-Y-pyramid-005`) |
| `levels[].id` | Unique id; callouts may target it |
| `levels[].label` / `sublabel` | ≤ 28 / ≤ 36 characters |
| `levels[].note` | ≤ 20 characters, right of the shape |
| `levels[].value` | Funnel only (`LR-Y-pyramid-003`), on every level or none, > 0, never larger than the level above (`LR-Y-pyramid-004`) |
| `levels[].focal` | Exactly one (`LR-Y-pyramid-001`), never the widest level (`LR-Y-pyramid-002`) |
| `axis` | ≤ 40 characters |
| `note` | ≤ 80 characters |

Do not use `nodes`, `edges` or `zones` with this type (`LR-Y-pyramid-006`).

## Budget

4–6 levels, one focal level, no arrows. Seven or more levels: compress or split.

## Anti-patterns

- 7+ levels (illegible).
- A pyramid for data with no hierarchy: use a tree or a bar chart.
- Dishonest widths: fake equal steps for a funnel whose drops are unequal. Give every stage its `value`.
- Accent on the base: it dilutes the "narrow = rare" signal.
- Mixing orientations in one figure.

## draw.io notes

Each level is a `shape=trapezoid` node (`dd-role=level`) whose `size` sets the taper; a funnel adds `flipV=1`. Levels are stacked edge to edge, so moving one breaks the silhouette: move the whole figure. Notes, the axis and the caption are decoration cells (`dd-deco=1`).
