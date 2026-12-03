# Heatmap

**Use when** the data is a cross-tab (row × column) and *which combination stands out* is the story: CI failure rate by service and sprint, ticket volume by team and week, a confusion matrix. The reader scans the whole matrix at once and one cell is editorially distinct.
**Don't use** to compare individual values precisely (bar), to show a trend (line), for signed data around a meaningful centre (a diverging encoding is planned, not this ramp), or for fewer than 3 rows or columns (a table says it with less ink).

## Layout grammar

- A cell grid (`layout/grid.py`): cells 116 × 56 with 4px gutters; larger grids shrink cells towards 80 × 40 to fit the preset, never the text. If even the floor does not fit, `LAYOUT-001`.
- Row labels right-aligned in the left gutter, column labels centred above each column (mono 9px). `rowAxis` (rotated) and `colAxis` are the axis titles (mono 8px, tracked, uppercase).
- **One ink ramp.** Non-focal cells use `ink` at an alpha proportional to `value / max(non-focal)` × 0.70, rounded to 0.05 steps and bounded to **0.05–0.70**, so the lowest cell still separates from paper and the highest never reaches the accent's weight. Opacity never decreases as the value grows.
- Value text (mono 9px) is centred in each cell: `ink` below alpha 0.40, `paper` at 0.40 and above.
- **One focal cell**: `accent @ 0.85` fill, accent stroke 1.2px, value bold with an optional one-word `label` under it, text `inkStrong` (≥ 4.5:1 on that fill). The focal cell is left out of the ramp's scale so an outlier does not flatten the rest.
- Legend strip: `LOW` + eight ramp swatches + `HIGH`, the focal key, and an italic note that states the non-focal scale (`Non-focal scale 1%–9%`) followed by `note`. The ramp is comparative, not a continuous colour bar.

## Spec block

```json
{
  "ddVersion": 1, "type": "heatmap", "title": "CI failure rate by service and sprint",
  "description": "Share of failed CI runs, five services by six sprints; payments spiked in sprint 4.",
  "heatmap": {
    "rows": ["auth", "payments", "api-gateway", "billing", "notifications"],
    "cols": ["S1", "S2", "S3", "S4", "S5", "S6"],
    "rowAxis": "Service", "colAxis": "Sprint", "unit": "%",
    "values": [[4, 5, 6, 3, 2, 2], [3, 4, 5, 47, 6, 4], [2, 3, 4, 2, 1, 1], [5, 7, 9, 6, 4, 3], [1, 2, 2, 2, 1, 1]],
    "focal": { "row": "payments", "col": "S4", "label": "Regression", "key": "Payments S4 · deploy regression" },
    "note": "Illustrative CI failure rates"
  }
}
```

| Field | Rule |
|---|---|
| `rows`, `cols` | 3–7 rows, 3–8 columns (`LR-Y-heatmap-002`); labels unique after slugging (`LR-Y-heatmap-004`) |
| `values` | One array per row, one number ≥ 0 per column; no gaps (`LR-Y-heatmap-003`) |
| `focal` | `row` and `col` name one cell exactly (`LR-Y-heatmap-001`); `label` ≤ 14 characters inside the cell; `key` is its legend text (default `row · col · value`) |
| `rowAxis`, `colAxis`, `unit`, `note` | Axis titles, value unit, one note line |
| `showValues` | `false` hides the numbers (the data stays in the file) |

Cell ids are `<row>-<col>` slugged (`payments-s4`, `api-gateway-s1`; prefixed `c-` if they would start with a digit). Callouts target them. Do not use `nodes` or `edges` (`LR-Y-heatmap-006`).

## Budget

≤ 7 rows × 8 columns (56 cells), one focal cell.

## Anti-patterns

- A hue per row or column; a multi-hue diverging ramp for unsigned data.
- More than one accent cell (`LR-Y-heatmap-012`): two focal cells need a different title.
- A continuous gradient legend instead of the LOW → HIGH strip.
- Dropping rows or columns that spoil the pattern: name everything included, say what was excluded in `note`.

## Checks

| Code | When |
|---|---|
| `LR-Y-heatmap-000` | No `heatmap` block |
| `LR-Y-heatmap-001` | No focal cell (warn) or a focal row/col that does not exist |
| `LR-Y-heatmap-002` | Too many (error) or too few (warn) rows / columns |
| `LR-Y-heatmap-003` | `values` does not match rows × cols |
| `LR-Y-heatmap-004` | Duplicate row or column labels |
| `LR-Y-heatmap-006` | `nodes` / `edges` given |
| `LR-Y-heatmap-010` | Lint: a non-focal fill is off the single ink ramp (0.05–0.70) |
| `LR-Y-heatmap-011` | Lint: the ramp is not monotone (a larger value is lighter) |
| `LR-Y-heatmap-012` | Lint: more than one accent cell |
| `LR-Y-heatmap-013` | Lint: value text colour does not flip at 0.40 (warn) |

## draw.io notes

Every cell is a node (`dd-role=cell`, grid-aligned, no stroke) so it can be selected, moved or targeted by a callout. Its value text is a child cell carrying `dd-value`, `dd-row` and `dd-col`; `ddraw lint` reads those values against the parent cell's fill to verify the ramp after manual edits. Recolouring a cell by hand off the ramp is reported (`LR-Y-heatmap-010`).
