# Polar chart

**Use when** one quantitative series runs over 4–8 categories whose **clockwise order means something**: hours of the day, months, phases of a cycle. A ray from the centre per category; its length is the value. Think "radial lollipop".
**Don't use** for several series (radar), for categories with no cyclic order (bar), for more than eight ordered buckets (line), or for qualitative wheels (DISC, competency or personality profiles): their sectors carry no quantity.

## Layout grammar

- Category `i` of `N` sits at angle `startAngle + 360°·i/N` (default `-90`, twelve o'clock), clockwise unless `clockwise: false`. Input order is kept: never sort by value, it destroys the circular meaning.
- Five grid rings at 20 / 40 / 60 / 80 / 100 % of the outer radius `R` (hairlines, `rule`; the outer ring `ruleSolid`), and one faint spoke per category. Scale labels (`0.2·max` … `max`) sit beside the first spoke only.
- **Radius is the only encoding**: the value ray runs from the centre to `R · value / max`. Non-focal rays are 2px `muted`, the focal ray 2.4px `accent`. Each ray ends in a constant-size marker (r 4, focal r 5, paper fill): a lollipop head, not a bubble. No wedges, no fills, no donut hub.
- A value of `0` draws no ray and no marker; its spoke and its `0` value label stay.
- Category names (sans 600, horizontal, never rotated) sit 16px outside the outer ring: centred within 15° of vertical, left-aligned on the right half, right-aligned on the left half. The value sits beside the name (above it in the upper half, below it otherwise), mono 8px.
- `R` is 160px when it fits and steps down by 20px (so every ring stays on the 4px grid) to 100px; below that the build fails with `LAYOUT-001`. `unit` prints as an eyebrow (`% OF DAILY PEAK · 0–100`) in the top-left; `note` as an italic line at the bottom.

## Spec block

```json
{
  "ddVersion": 1, "type": "polar", "title": "Request demand by UTC window",
  "description": "Normalised request demand across eight three-hour UTC windows; 12–15 is the peak.",
  "polar": {
    "unit": "% of daily peak",
    "scale": { "min": 0, "max": 100 },
    "categories": [
      { "id": "w00", "label": "00–03", "value": 32 },
      { "id": "w03", "label": "03–06", "value": 18 },
      { "id": "w06", "label": "06–09", "value": 24 },
      { "id": "w09", "label": "09–12", "value": 58 },
      { "id": "w12", "label": "12–15", "value": 100, "focal": true },
      { "id": "w15", "label": "15–18", "value": 82 },
      { "id": "w18", "label": "18–21", "value": 76 },
      { "id": "w21", "label": "21–24", "value": 45 }
    ],
    "note": "Illustrative normalised workload profile."
  }
}
```

| Field | Rule |
|---|---|
| `scale.min` / `scale.max` | `min` is 0 (`LR-Y-polar-001`); `max` finite and > 0 (`LR-Y-polar-002`) |
| `categories[]` | 4–8 (schema); `id`, `label` ≤ 16 (unique after trimming, `LR-Y-polar-003`), `value` in `0…max` (`LR-Y-polar-002`) |
| `categories[].focal` | At most one (`LR-Y-polar-004`) |
| `startAngle`, `clockwise` | Degrees (−180…180, default −90) and direction (default clockwise) |
| `unit`, `note` | Eyebrow (≤ 32) and one italic line (≤ 80) |

Do not use `nodes`, `edges` or `zones` (`LR-Y-polar-005`). A missing value is not zero: ask whether to omit the category or supply the number.

## Budget

4–8 categories, exactly one series, at most one focal category, five rings, one value label per category. No legend: the accent only directs attention; position and numbers carry the data.

## Anti-patterns

- Filled wedges, sectors or gradient bands (area would compete with the radius encoding).
- A donut hub or any non-zero inner baseline; a truncated scale.
- Rotated or tangent category labels.
- Several series on one chart (use radar); categories sorted by value.
- Treating a missing value as zero.

## Checks

| Code | When |
|---|---|
| `LR-Y-polar-001` | `scale.min` is not 0 |
| `LR-Y-polar-002` | `scale.max` ≤ 0, or a value outside `0…max` |
| `LR-Y-polar-003` | Two categories share a label |
| `LR-Y-polar-004` | More than one focal category (also re-checked by `ddraw lint`) |
| `LR-Y-polar-005` | `nodes` / `edges` / `zones` given |
| `LR-Y-polar-006` | Lint: a marker no longer sits at `R · value / max` from the centre |

## draw.io notes

Each category name is a node (`dd-role=category`), so callouts and the accent budget see it. Rings are `fillColor=none` ellipses, spokes and rays are free decoration edges (`ExtraCell.points`), markers are ellipses at exact data positions (`dd-mark=1`) carrying `dd-value`, `dd-max` and `dd-r`; `ddraw lint` re-measures each marker against the ring centre. Approximations vs the upstream SVG: the single `0` scale label at the centre is not drawn (it would sit on the converging rays; the zero baseline is implicit because `scale.min` must be 0), and the unit and note lines move beside the chart when the margin allows instead of reserving rows above and below it.
