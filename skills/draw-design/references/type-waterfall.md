# Waterfall

**Use when** a start total becomes an end total through signed contributions and the running total is the story: a budget bridge, a headcount walk, a P&L walk, conversion gained and lost. Every bar either anchors the total or bridges one running level to the next, and the walk adds up exactly.
**Don't use** for two endpoints where only the gap matters (bar `dumbbell`), for independent category comparisons (bar), for a quantity that splits and merges (sankey), or for drop-off through one funnel (pyramid / funnel).

## Layout grammar

- Vertical columns left → right in narrative order: start total, signed bridges, at most one subtotal, end total. Equal pitch on the 4px grid (≤ 176px), the bar ~64% of the pitch.
- **Totals anchor, bridges float.** Totals and the subtotal stand on zero; each bridge spans exactly the running total before and after it. The value axis always contains zero (1-2-5 ticks, 4–6 intervals); for walks that dip below zero the zero line takes axis weight.
- **Carries:** a 1px `ink @ 0.55` line transports the running total across every gap, from one bar's edge to the next bar's edge, at its own level.
- **Sign by fill weight, never hue:** increase = `muted @ 0.15` fill + `muted` stroke; decrease = hollow (paper fill, `muted` stroke); totals are the heaviest marks (`ink @ 0.08` fill, 1px `ink` stroke); a subtotal is lighter (`ink @ 0.04`).
- **Focal bridge (≤ 1, optional):** accent tint + accent stroke, accent bold value label; it replaces that bar's sign fill (the signed label and the geometry still carry direction).
- Value labels mono 8px: totals and increases print above the bar, decreases (and negative totals) below it, where the next carry does not arrive. Bridges print an explicit sign (`+64`, `−38`, a true minus); totals print unsigned. When a bar falls to the domain floor the category names move down to keep its label clear.
- Category names sans 600 under the baseline; a legend strip with one key per treatment used (total, subtotal, increase, decrease, focal).
- If the names do not fit the pitch, or the plot would be shorter than 120px, the build fails with `LAYOUT-001`.

## Spec block

```json
{
  "ddVersion": 1, "type": "waterfall", "title": "Cloud spend bridge, FY25 to FY26",
  "description": "Monthly cloud spend walks from the FY25 base of 240 to the FY26 plan of 236.",
  "waterfall": {
    "axis": "Cloud spend · $K / mo",
    "bars": [
      { "id": "fy25", "label": "FY25 base", "kind": "total", "value": 240 },
      { "id": "headcount", "label": "Headcount", "value": 64 },
      { "id": "reserved", "label": "Reserved inst.", "value": -38 },
      { "id": "ml", "label": "ML workloads", "value": 22 },
      { "id": "storage", "label": "Storage tiering", "value": -52, "focal": true },
      { "id": "fy26", "label": "FY26 plan", "kind": "total", "value": 236 }
    ],
    "keys": { "total": "Start / end total", "increase": "Cost added", "decrease": "Cost removed" }
  }
}
```

| Field | Rule |
|---|---|
| `bars[].kind` | `total` (first and last bar; the first defaults to it), `subtotal` (≤ 1, inside the walk), `delta` (default) |
| `bars[].value` | Totals: the declared level. Bridges: the signed change, never 0 (`LR-Y-waterfall-005`) |
| `bars[].label` | Name ≤ 20 characters; must fit the pitch (`LAYOUT-001`) |
| `bars[].focal` | At most one, on a bridge (`LR-Y-waterfall-001`) |
| `axis`, `unit` | Value-axis title; unit for ticks and labels |
| `keys` | Legend labels: `total`, `subtotal`, `increase`, `decrease`, `focal` |
| `note` | One italic line on the legend row |

**Conservation is exact** (`LR-Y-waterfall-004`): start + every bridge = each subtotal and the end total, computed in decimal arithmetic, so `0.1 + 0.2` reconciles with `0.3`. Do not use `nodes` or `edges` (`LR-Y-waterfall-006`).

## Budget

3–8 bars including both totals (`LR-Y-waterfall-002`), ≤ 1 subtotal, ≤ 1 focal bridge.

## Anti-patterns

- A floating bar with no carry; a walk that does not add up; a bridge stretched "for legibility".
- Sign by hue alone (green up / red down, or accent on every decrease).
- A truncated value axis (refused by construction); more than one resting point (split the walk).
- Mixing units mid-walk; zero bridges drawn as empty columns; 3-D, shadows, rounded bars.

## Checks

| Code | When |
|---|---|
| `LR-Y-waterfall-000` | No `waterfall` block |
| `LR-Y-waterfall-001` | More than one focal bar, or focal on a total |
| `LR-Y-waterfall-002` | Fewer than 3 or more than 8 bars |
| `LR-Y-waterfall-003` | The walk does not start and end on a total; a mid-walk `total`; more than one subtotal |
| `LR-Y-waterfall-004` | A total or subtotal does not equal the running total |
| `LR-Y-waterfall-005` | A zero bridge |
| `LR-Y-waterfall-006` | `nodes` / `edges` given |
| `LR-Y-waterfall-007` | The start total is ≤ 0, or a total is negative |
| `LR-Y-waterfall-010` | Lint: a bar edge no longer sits at its running total on the shared scale |
| `LR-Y-waterfall-011` | Lint: a carry sits at the wrong level |
| `LR-Y-waterfall-012` | Lint: the declared values in the file no longer add up |

## draw.io notes

Each bar is one node (`dd-role` = `total`, `subtotal` or `delta`): a transparent, grid-aligned column holding the bar mark, its value label and its name. Marks sit at exact data coordinates (`dd-mark=1`) and carry `dd-value`, `dd-kind`, `dd-from`, `dd-to` and `dd-category`; carries are 8px `line` cells carrying `dd-carry`. `ddraw lint` refits the scale from every bar edge and re-adds the walk, so a resized bridge, a moved carry or an edited value is reported.

Approximations vs the upstream design: upstream paints a paper mask under each bar; fills here are opaque composites. Value labels use mono 8px like upstream; the y title is the house rotated mono title. A negative running total (allowed, unlike a negative end total) moves the axis line to zero.
