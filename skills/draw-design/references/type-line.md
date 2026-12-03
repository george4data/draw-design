# Line

**Use when** the direction and rate of change across 4–12 ordered points is the message: signups per week, revenue per month, latency per release. Up to 5 series, one of them focal.
**Don't use** for discrete categories with no order (bar), for one value at two moments (bar `dumbbell`, or a sentence), for two continuous measures per item (scatter), or for more than 12 points (aggregate into periods first).

## Layout grammar

- Value axis on a **zero baseline** (the domain always contains 0; signed data brackets both sides, with the zero line in axis weight). Ticks follow the 1-2-5 rule with 4–6 intervals; gridlines `ink @ 0.08` 0.8px at every tick; tick labels mono 8px right-aligned 8px left of the plot; `axis` is the rotated value-axis title.
- X positions are evenly spaced on the 4px grid, the first on the y axis, the last at the plot's right edge; x labels mono 8px centred under each point.
- Lines are straight polylines through the values, **never smoothed**. A `null` value breaks the line into separate runs (a gap, not an interpolation).
- The **focal** series is accent at 1.8px with an r = 4 dot on every vertex; the others take theme series colours in order (`series:0`, `series:1`, …) at 1.2px with no dots.
- Each series is named by a **direct end label** right of its last value (sans 600, the series colour); labels that would collide are pushed apart in 16px steps, never the data.
- `area: true` shades the focal series down to the zero baseline at 8% accent (only for a focal series with no gaps and no negative values).
- The legend strip repeats the series keys (focal key: dot + heavy line); `keys` renames entries by series id.
- If the x labels do not fit the step, or the plot would be shorter than 120px, the build fails with `LAYOUT-001` (use `doc-wide` or `fit`). Text never shrinks.

## Spec block

```json
{
  "ddVersion": 1, "type": "line", "title": "Weekly signups by channel, W1–W8",
  "description": "Signups per week from three channels on a zero baseline; organic grows from 120 to 210.",
  "line": {
    "axis": "Signups / week",
    "x": ["W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8"],
    "area": true,
    "series": [
      { "id": "organic", "name": "Organic", "values": [120, 135, 148, 162, 155, 178, 195, 210], "focal": true },
      { "id": "direct", "name": "Direct", "values": [80, 82, 88, 90, 86, 92, 95, 98] },
      { "id": "referral", "name": "Referral", "values": [45, 52, null, 60, 55, 68, 62, 75] }
    ],
    "keys": { "organic": "Organic · focal" }
  }
}
```

| Field | Rule |
|---|---|
| `x` | Ordered x labels (≤ 12 characters each); 4–12 of them (`LR-Y-line-002`) |
| `series[].id` | Optional (defaults `series-1`, …); the node id callouts target |
| `series[].name` | Series name ≤ 24 characters: end label and legend key |
| `series[].values` | One number (or `null` for a gap) per x position (`LR-Y-line-003`) |
| `series[].focal` | Exactly one focal series when there are several (`LR-Y-line-001`) |
| `axis`, `unit` | Value-axis title; unit for tick labels (`%` and words suffix, `$ € £ ¥` prefix) |
| `area` | Shade the focal series (`LR-Y-line-005` if there is none, or it has gaps or negative values) |
| `keys` | Legend labels by series id |
| `note` | One italic line on the legend row |

Do not use `nodes` or `edges` with this type (`LR-Y-line-006`).

## Budget

4–12 x positions (fewer: warning), ≤ 5 series, exactly one focal series (the only accent).

## Anti-patterns

- More than 5 series (mush: reduce, or split into small multiples); dots on every series.
- Smoothed or spline curves through sampled data; bridging a gap in the data with a line.
- A value axis that does not include zero when the magnitude matters (refused by construction).
- A hue per series *and* a second accent; colour as the only way to tell series apart (the end labels name them).

## Checks

| Code | When |
|---|---|
| `LR-Y-line-000` | No `line` block |
| `LR-Y-line-001` | More than one focal series (error); none among several (warn) |
| `LR-Y-line-002` | More than 12 x positions or 5 series (error); fewer than 4 x positions (warn) |
| `LR-Y-line-003` | A series' value count does not match `x`, or it has fewer than two values |
| `LR-Y-line-005` | `area` without a focal series, or over a gap or negative values |
| `LR-Y-line-006` | `nodes` / `edges` given |
| `LR-Y-line-010` | Lint: a vertex (focal dot or polyline waypoint) no longer sits on the shared value scale |

## draw.io notes

Each series is one node (`dd-role=series`): its end label, a text cell on the 4px grid, so callouts and the accent budget see it. The line itself is decoration: a free edge (`edgeStyle=none`, `curved=0`) through the values, carrying `dd-series`, `dd-values` and `dd-index`; focal dots carry `dd-value`, `dd-series`, `dd-category`. Dragging a vertex in draw.io is reported by `ddraw lint` (`LR-Y-line-010`). The area fill is an S3 inline stencil (`fillOpacity=8`) behind the lines.

Approximations vs the upstream design: series are also labelled directly at their end (upstream relies on the legend alone); the legend swatch is a 24px line rather than a 16×8 rect (as the upstream HTML actually ships). The lint model does not read a free edge's end points, so `LR-Y-line-010` re-checks interior waypoints and the focal dots, not a moved first/last vertex of a non-focal series. Variants (`slopegraph`, `bump`, `ridgeline`, `streamgraph`) are not shipped yet.
