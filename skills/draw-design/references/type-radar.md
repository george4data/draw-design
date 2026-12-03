# Radar / spider

**Use when** 3–5 entities are scored on 3–5 quantitative criteria on one normalised 0–N scale and the *shape* of each option is the point: capability matrices, backend or framework evaluations, team scorecards.
**Don't use** for one or two entities (grouped bar chart or a table), for more than five criteria or series (split, or a comparison table), for axes on different native scales that you have not normalised, or for non-quantitative criteria.

## Layout grammar

- N axes (3–5) on a regular polygon, the first at the top, clockwise. Five grid rings at 0.2 / 0.4 / 0.6 / 0.8 / 1.0 of the radius (inner rings ink 0.10, the outer ring ink 0.20), spokes from the centre to each outer vertex. No arrowheads.
- Axis labels (sans 600) sit 16px outside the outer ring along the axis: top and bottom labels centred, right-side labels start at the anchor, left-side labels end there. Scale ticks only on the top axis, right-aligned 6px left of it.
- Each series is one closed polygon: 1.5px stroke in its colour, fill the same colour at 18% opacity. Non-focal series take the theme series palette in order and are painted smallest area first; the focal series is accent, 1.8px, painted last, and is the only one with vertex dots (r = 4).
- Radius: 160px at `fit`; otherwise the largest radius (≤ 200px) at which rings, labels and ticks fit the content area above the legend. Below 96px the build fails with `LAYOUT-001`: use a larger preset or shorter axis labels. Text never shrinks.
- Legend strip at the bottom: one 16×8 swatch per series (stroke + fill, like the polygon), focal first, and an optional italic `note`.

## Spec block

```json
{
  "ddVersion": 1, "type": "radar", "title": "Object storage for the lakehouse",
  "description": "Four storage backends scored 0–10 on five workload dimensions; MinIO is recommended.",
  "radar": {
    "axes": ["Small-file handling", "Large-object reads", "Write throughput", "Operational simplicity", "Iceberg integration"],
    "max": 10,
    "series": [
      { "id": "minio", "label": "MinIO · recommended", "values": [9, 8, 9, 9, 9], "focal": true },
      { "id": "s3", "label": "Amazon S3", "values": [6, 10, 9, 5, 8] },
      { "id": "ceph", "label": "Ceph", "values": [7, 7, 7, 4, 6] }
    ],
    "note": "One accent: colour is reserved for the recommended option."
  }
}
```

| Field | Rule |
|---|---|
| `axes` | 3–5 criterion names (`LR-Y-radar-004`), ≤ 28 characters; one or two words reads best. Node ids are `axis-1` … `axis-N` (callout targets) |
| `max` | Top of the common scale (default 10); ticks at 0.2…1.0 of it |
| `unit` | Optional tick unit (`%` and words suffix, currency prefixes) |
| `series[]` | 3–5 entities (`LR-Y-radar-005`: more is an error, fewer a warning); `values` one per axis, in axis order (`LR-Y-radar-002`), each within 0…`max` (`LR-Y-radar-003`) |
| `series[].focal` | Exactly one (`LR-Y-radar-001`) |
| `note` | One italic line on the legend row |

Do not use `nodes` or `edges` with this type (`LR-Y-radar-006`).

## Budget

3–5 axes, 3–5 series, one focal series. Fits every preset with the example's copy; long axis labels on small presets fail with `LAYOUT-001`.

## Anti-patterns

- More than five series (mush) or dots on every series (a bead curtain).
- Axes on inconsistent native scales; a grid that starts above zero to exaggerate differences (refused: the scale is 0…max).
- A radar for two entities: a grouped bar chart or a two-row table is clearer.
- A rainbow: only as many series colours as there are non-focal entities; accent only on the recommended one.
- Mono axis labels: names are sans.

## Checks

| Code | When |
|---|---|
| `LR-Y-radar-000` | No `radar` block |
| `LR-Y-radar-001` | Not exactly one focal series (none: warn); lint: more than one |
| `LR-Y-radar-002` | A series has a different number of values than axes |
| `LR-Y-radar-003` | A value outside 0…`max` |
| `LR-Y-radar-004` | Fewer than 3 or more than 5 axes |
| `LR-Y-radar-005` | More than 5 series (error), fewer than 3 (warn); lint: more than 5 polygons |
| `LR-Y-radar-006` | `nodes` / `edges` given |
| `LR-Y-radar-007` | Lint: vertex dots on a non-focal series, or not one per axis (warn) |

## draw.io notes

Each axis label is a node (`dd-role=axis`, text style). Rings and spokes are free decoration edges (`dd-deco=1`) through the polygon vertices. Each series is one movable cell with an inline computed stencil (`shape=stencil(…)`, PRD §12.3 S3): *Edit Shape* shows the polygon path; colours stay on the cell (`fillColor`, `strokeColor`, `fillOpacity=18`), so overlapping series blend as in the reference. The cells carry `dd-series` and `dd-values`; focal dots carry `dd-value` and `dd-category`.

Approximations vs the reference: the fill is the series colour with `fillOpacity` (true translucency) rather than an `rgba()` fill; the radius adapts to the preset (96–200px) instead of a fixed 160px; the legend uses the house strip (mono uppercase labels) rather than sans 8.5px labels; there is no dotted background pattern.
