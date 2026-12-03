# Venn

**Use when** two or three concepts, domains or groups overlap and **one intersection is the claim**: "where A meets B", desirable × feasible × viable, an ikigai-style frame.
**Don't use** for four or more sets (use a matrix or a quadrant), for sets that do not overlap (use a list or a tree), or for quantities (use a bar chart).

## Layout grammar

- 2 or 3 circles. Three sets sit in a triangle (one on top, two below); two sets sit side by side.
- Radii are **equal** by default. Give `weight` when the sets really differ in size: the circle's area follows the weight. Don't fake equal sizes, and don't fake differences.
- Fills are very light translucent tints of `ink`, `muted` and `soft` (`fillOpacity` 5–6%), so overlaps compound naturally; strokes are 1px hairlines in the same colours.
- **Set labels sit outside their circle**, never across a stroke: the top set above its circle, the others beside theirs.
- Intersection labels sit **inside their region** (inside every named set, outside the others). A region too small for its label gets a hairline **leader** with an anchor dot out to clear space beside or below the figure.
- Exactly one intersection is `focal`, the sweet spot: its label gets an **accent label stroke** (paper box, accent outline, accent name).
- `note` on the block: one italic caption under the figure.

## Spec block

```json
{
  "ddVersion": 1, "type": "venn", "title": "Where a product is shippable",
  "description": "Desirable, feasible and viable overlap; only the centre is shippable.",
  "venn": {
    "sets": [
      { "id": "desirable", "label": "Desirable", "sublabel": "people want it" },
      { "id": "feasible", "label": "Feasible", "sublabel": "we can build it" },
      { "id": "viable", "label": "Viable", "sublabel": "business sustains" }
    ],
    "intersections": [
      { "id": "shippable", "sets": ["desirable", "feasible", "viable"], "label": "Shippable", "sublabel": "the sweet spot", "focal": true },
      { "id": "prototype", "sets": ["desirable", "feasible"], "label": "Prototype" }
    ],
    "note": "Each pair alone falls short; ship from the centre."
  }
}
```

| Field | Rule |
|---|---|
| `sets[]` | 2–3 sets, in drawing order (top, bottom-left, bottom-right) |
| `sets[].id` | Unique id; callouts may target it |
| `sets[].label` / `sublabel` | ≤ 20 / ≤ 24 characters; the sublabel is set in tracked capitals |
| `sets[].weight` | Optional, > 0 (`LR-Y-venn-004`); circle area ∝ weight |
| `intersections[]` | 1–4; `sets` names 2–3 set ids (`LR-Y-venn-002`), one label per region (`LR-Y-venn-003`) |
| `intersections[].label` / `sublabel` | ≤ 16 / ≤ 18 characters; keep them short, regions are small |
| `intersections[].focal` | Exactly one (`LR-Y-venn-001`) |

Do not use `nodes`, `edges` or `zones` with this type (`LR-Y-venn-005`). If the circles would be smaller than 88px in radius, or a leader label has no clear space, the build fails with `LAYOUT-001`: use `doc-wide` or `fit`, or shorter labels.

## Budget

≤ 3 circles, ≤ 4 intersection labels, one focal intersection, no arrows.

## Anti-patterns

- Unlabelled regions the reader must decode.
- Circles that don't overlap when overlap is the point.
- Equal circles for obviously different sets (use `weight`).
- Accent on several regions: the sweet-spot signal dies.
- Labels sitting on circle strokes.
- 4+ circles where 2–3 would do.

## draw.io notes

Circles are locked-style decoration ellipses (`dd-role=set-circle`, `fillOpacity`); the nodes are the set labels (`dd-role=set`) and intersection labels (`dd-role=intersection`), which callouts target. The reference's **clipped accent tint** on the focal region needs a computed stencil (PRD §12.2 S3) and is not drawn; the accent label stroke marks the sweet spot instead.
