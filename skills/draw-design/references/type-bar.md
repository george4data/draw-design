# Bar

**Use when** one quantity is compared across 4–8 discrete categories (sprint velocity, monthly revenue, adoption per feature) and the comparison between bars is the message. Two series per category: `grouped`. Parts of a total: `stacked`. Exactly two values per category where the *gap* is the message (before/after, target vs actual): `dumbbell`.
**Don't use** for a trend over many time points (line), for more than 8 categories (group them into periods or split the chart), for a cross-tab where one cell stands out (heatmap), or for two independent measures per item (scatter / quadrant).

## Layout grammar

- Vertical columns on a **zero baseline**; the value axis is never truncated. Ticks follow the 1-2-5 rule with 4–6 intervals; the domain follows the data's range (all-positive data starts at 0).
- Each category owns one slot of equal pitch (≤ 176px, on the 4px grid). The bar is ~64% of the pitch and never less than half of it; grouped bars share ~76% of the pitch with a 4px gap.
- Gridlines `ink @ 0.08` 0.8px at every tick; baseline and y-axis line `ink @ 0.25` 1px. Tick labels mono 8px, right-aligned 8px left of the plot. `axis` (optional) is the rotated value-axis title.
- A value label sits above every bar (stacked: the total above the stack; segment values inside segments ≥ 16px tall). Category names under the baseline, sans 600.
- Exactly one **focal** bar: accent tint + accent stroke (simple) or solid accent (grouped / stacked segment). Its value label turns accent.
- `simple` bars: `muted @ 0.15` fill + `muted` stroke. `grouped` / `stacked`: solid theme series colours (`series:0`, `series:1`, `series:2`) so the legend swatches match the marks exactly; stacked segments are separated by a 1px paper stroke.
- `dumbbell`: horizontal rows; one shared value axis with vertical gridlines; the domain floor (or zero, for signed data) in axis weight. Per row: a connector `ink @ 0.55`, the first series as a hollow dot (paper fill, `muted` 1.5px stroke), the second as a solid accent dot with a 1px ink stroke, r = 6 (both shrink to r = 4 when the pair is closer than 16px; they are never moved). Value labels sit **outside** the pair by geometry; a value on the domain floor is centred above its dot. Accent marks the second series on every row; no row is focal.
- The legend strip (LEGEND, keys, optional italic note) is drawn by the type: `keys.focal` / `keys.other` for simple bars, series names (plus the focal key) for grouped / stacked, hollow/solid dots for dumbbell with `order` (and `note`) right-aligned.
- If the category labels do not fit the pitch, or the plot would be shorter than 120px, the build fails with `LAYOUT-001` (use `doc-wide` or `fit`). Text never shrinks.

## Spec block

```json
{
  "ddVersion": 1, "type": "bar", "title": "Sprint velocity, S1–S8",
  "description": "Story points per sprint on a zero baseline; sprint 5 is the record high.",
  "bar": {
    "axis": "Story points",
    "bars": [
      { "id": "s1", "label": "S1", "value": 72 },
      { "id": "s5", "label": "S5", "value": 110, "focal": true },
      { "id": "s6", "label": "S6", "value": 102 },
      { "id": "s7", "label": "S7", "value": 85 }
    ],
    "keys": { "focal": "Sprint 5 · record high", "other": "Other sprints" }
  }
}
```

Grouped (`"mode": "stacked"` takes 2–3 series the same way):

```json
"bar": { "mode": "grouped", "series": ["2025", "2026"], "unit": "%",
  "bars": [ { "id": "search", "label": "Search", "values": [42, 71], "focal": true, "focalSeries": 1 }, … ] }
```

Dumbbell (first series = reference, hollow; second = focal, solid accent):

```json
"bar": { "mode": "dumbbell", "series": ["Before", "After"], "axis": "Confidence score",
  "order": "Sorted by absolute change",
  "bars": [ { "id": "platform", "label": "Platform", "values": [34, 71] }, … ] }
```

| Field | Rule |
|---|---|
| `mode` | `simple` (default without `series`), `grouped` (default with `series`), `stacked`, `dumbbell` |
| `series` | Series names: 2 for grouped / dumbbell, 2–3 for stacked; none for simple (`LR-Y-bar-003`) |
| `bars[].id` | Optional (defaults `bar-1`, `bar-2`, …); callouts target it |
| `bars[].label` | Category name ≤ 20 characters; must fit the slot (`LAYOUT-001`) |
| `bars[].value` / `values` | One number (simple) or one per series (`LR-Y-bar-003`); ≥ 0 except dumbbell (`LR-Y-bar-004`) |
| `bars[].focal`, `focalSeries` | Exactly one focal bar (`LR-Y-bar-001`); `focalSeries` picks the accented series (0-based, grouped / stacked, `LR-Y-bar-007`) |
| `axis`, `unit` | Value-axis title; unit for ticks and labels (`%` and words suffix, `$ € £ ¥` prefix) |
| `keys` | Legend labels for the focal bar and the other bars |
| `order` | Dumbbell row order, stated in the legend (`LR-Y-bar-005` warns when missing) |
| `note` | One italic line on the legend row |

Do not use `nodes` or `edges` with this type (`LR-Y-bar-006`).

## Budget

4–8 categories (`LR-Y-bar-002`: more is an error, fewer a warning), ≤ 2 series grouped, ≤ 3 stacked, exactly one focal bar.

## Anti-patterns

- More than 8 bars without grouping; truncated y-axis (refused by construction: the domain always contains 0).
- Accent on more than one bar (`LR-Y-bar-001`, lint `LR-Y-bar-012`); a hue per category.
- 3-D extrusion, shadows, gradients; rotated category labels (shorten them or use `fit`).
- Dumbbell: a third series; narrowing the axis to the data's extremes; labelling only the focal end; moving a dot to clear an overlap.

## Checks

| Code | When |
|---|---|
| `LR-Y-bar-000` | No `bar` block |
| `LR-Y-bar-001` | Not exactly one focal bar; any focal row in a dumbbell |
| `LR-Y-bar-002` | Fewer than 4 (warn) or more than 8 bars |
| `LR-Y-bar-003` | Series names / values do not match the mode |
| `LR-Y-bar-004` | Negative values on upward bars |
| `LR-Y-bar-005` | Dumbbell without a stated row order (warn) |
| `LR-Y-bar-006` | `nodes` / `edges` given |
| `LR-Y-bar-007` | `focalSeries` out of range |
| `LR-Y-bar-010` | Lint: a bar's height (or a dot's position) no longer matches its `dd-value` |
| `LR-Y-bar-011` | Lint: bars do not share one zero baseline |
| `LR-Y-bar-012` | Lint: more than one accent bar |
| `LR-Y-bar-013` | Lint: a dumbbell pair is closer than 9px (warn) |

## draw.io notes

Each category is one node (`dd-role=category`): a transparent, grid-aligned column (a row, for dumbbell) whose children are the bar marks, value labels and the category name, so moving the node moves the whole column. Marks are decoration at exact data coordinates (`dd-mark=1`, exempt from the 4px grid) and carry `dd-value`, `dd-series` and `dd-category`; `ddraw lint` re-reads them, so a bar resized by hand is reported (`LR-Y-bar-010`). A zero value is kept as a hairline on the baseline. Gridlines, axes and tick labels are decoration behind the columns.
