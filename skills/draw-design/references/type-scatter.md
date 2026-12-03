# Scatter

**Use when** the relationship (or its absence) between two continuous measures of 5–30 items is the message: deploy frequency against lead time, price against conversion, size against cost. Clusters, outliers and the one high or low performer show at a glance.
**Don't use** for a trend over ordered time (line), for one measure across categories (bar), for a judgement placed on two qualitative axes (quadrant), or for more than 30 points (bin them).

## Layout grammar

- Two linear axes; ticks by the 1-2-5 rule with 4–6 intervals each, cut 2% past the data so no dot sits on the plot edge. Both axes include zero unless `zero: false` (use it when the range is narrow and far from zero).
- Gridlines `ink @ 0.08` 0.8px on both axes; axis lines `ink @ 0.25` 1px; tick labels mono 8px; the y title is rotated left of the ticks, the x title sits centred under the x ticks (mono 8px, tracked).
- Points are r = 5 dots (`muted @ 0.20` fill, `muted` stroke) at their exact data position; the **focal** point is r = 6 with an accent stroke and accent tint.
- Labels: only the focal point and at most two `annotate` points print their label (mono 8px uppercase; focal in accent). A label sits beside its dot on the first side (right, left, above, below, then the diagonals) where it covers no other dot, axis, trend line or label; if none is free the build fails with `LAYOUT-001`.
- `trend: true` draws the least-squares line across the data's x range, dashed `ink @ 0.30`; it is refused when |r| < 0.5 (`LR-Y-scatter-004`).
- `corners` prints faint region names in the plot corners (mono 8px, `soft`).
- The legend strip shows the focal key, the other points and the trend line.

## Spec block

```json
{
  "ddVersion": 1, "type": "scatter", "title": "Deploy frequency against lead time, 12 teams",
  "description": "Teams that deploy more often ship faster; the platform team is the best performer.",
  "scatter": {
    "x": "Deploys per week", "y": "Lead time (days)", "trend": true,
    "points": [
      { "id": "billing", "label": "Billing", "x": 2, "y": 20 },
      { "id": "platform", "label": "Platform", "x": 18, "y": 3, "focal": true },
      { "id": "tools", "label": "Dev tools", "x": 20, "y": 2, "annotate": true }
    ],
    "corners": { "tl": "High lead time", "bl": "Low lead time" },
    "keys": { "focal": "Platform team · best performer", "other": "Engineering team" }
  }
}
```

| Field | Rule |
|---|---|
| `x`, `y` | Axis titles (≤ 32 characters) |
| `xUnit`, `yUnit` | Units for tick labels |
| `zero` | Include zero on both axes (default `true`) |
| `points[].label` | Name (≤ 24 characters): tooltip on every dot, printed only for focal / `annotate` points |
| `points[].id` | Optional (defaults `point-1`, …); printed points are nodes callouts can target |
| `points[].focal` | One focal point (`LR-Y-scatter-001`: two is an error, none a warning) |
| `points[].annotate` | Print the label; focal + annotated ≤ 3 (`LR-Y-scatter-003`) |
| `trend` | Least-squares trend line, only with |r| ≥ 0.5 (`LR-Y-scatter-004`) |
| `corners` | `tl` / `tr` / `bl` / `br` region names |
| `keys` | Legend labels: `focal`, `other`, `trend` |
| `note` | One italic line on the legend row |

Do not use `nodes` or `edges` with this type (`LR-Y-scatter-006`).

## Budget

5–30 points (fewer: warning; more: error), one focal point, at most 3 printed labels.

## Anti-patterns

- A trend line forced through scattered data (refused); labels on every point.
- Size or colour as an ad-hoc third variable (the `bubble` variant, not shipped yet, pins area to a value).
- Jittering or moving a dot to clear room for a label: the label moves, never the data.
- Zero forced into a narrow, far-from-zero range (use `zero: false`); zero dropped when absolute position matters.

## Checks

| Code | When |
|---|---|
| `LR-Y-scatter-000` | No `scatter` block |
| `LR-Y-scatter-001` | More than one focal point (error); none (warn) |
| `LR-Y-scatter-002` | More than 30 points (error); fewer than 5 (warn) |
| `LR-Y-scatter-003` | More than 3 printed labels |
| `LR-Y-scatter-004` | `trend` on a weak correlation (|r| < 0.5) |
| `LR-Y-scatter-006` | `nodes` / `edges` given |
| `LR-Y-scatter-010` | Lint: a dot no longer sits where its `dd-x` / `dd-y` maps |
| `LR-Y-scatter-011` | Lint: more than one accent dot |

## draw.io notes

Every point is an ellipse at its exact data position (`dd-mark=1`, off the 4px grid) carrying `dd-x`, `dd-y`, `dd-category` and a `tooltip`. Printed points are nodes (`dd-role=point`): a transparent grid-aligned box holding the dot and its label, so moving the node moves both. Unlabelled points are decoration, not nodes, so the node budget counts labels, not points. The trend line is a free edge carrying `dd-intercept` and `dd-slope`.

Approximations vs the upstream design: upstream paints a paper mask under each dot; here fills are opaque composites, which needs no mask. Labels are tracked mono like upstream but placed by a collision search rather than by hand. Variants (`bubble`, `beeswarm`, `box-plot`) are not shipped yet.
