# Unit grid

**Use when** one bounded whole is expressed as 100 equal, discrete units and the exact count out of 100 is the story: completion, capacity, survey responses, a checklist (the canonical waffle).
**Don't use** for category-by-category comparison (bar), a part-of-whole with unequal pieces (treemap), continuous change (line), a matrix whose rows and columns mean something (heatmap), or a denominator that is not naturally 100.

## Layout grammar

- A 10 × 10 grid of **20px cells with 4px gutters** (236px square), centred in the content area, cells filled in **reading order** (left to right, top to bottom).
- Completed units: solid `ink`. Remaining units: paper with a `ruleSolid` hairline. At most one completed unit is `accent` (editorial emphasis, the same size as every other unit).
- Beside the grid, top-left: the percentage (`64%`, sans bold, about 1.7 × the title size) and the count (`64 complete · 36 remaining`, sans, muted).
- Legend: `Completed <unit>`, `Remaining <unit>`, the focal key, and the note `1 cell = one <unit> · <note>`.
- The grid never scales or shrinks; on a preset too short for it, `LAYOUT-001`.

## Spec block

```json
{
  "ddVersion": 1, "type": "unit-grid", "eyebrow": "Release gate · checklist",
  "title": "Release readiness: 64 of 100 checks pass",
  "description": "64 of 100 release checks are complete; the security sign-off is highlighted.",
  "unitGrid": { "total": 100, "filled": 64, "unit": "check", "focal": 63,
                "focalKey": "Security sign-off · editorial focus", "note": "Illustrative" }
}
```

| Field | Rule |
|---|---|
| `filled` | Integer 0–100, the number of completed units |
| `total` | Optional; must be `100` (version 1 is always 10 × 10) |
| `unit` | Singular name of one unit (`check`, `response`), used in the legend |
| `focal` | Optional 0-based index of a **completed** unit (`< filled`, else `LR-Y-unit-grid-001`) |
| `focalKey`, `note` | Legend text for the focal unit; source note |

Units are nodes `unit-0` … `unit-99` (0-based, reading order), each with `dd-meta-unit` (filled / empty) and `dd-meta-index`; a callout may target any of them. Do not use `nodes` or `edges` (`-002`).

## Budget

Exactly 100 cells, one count, at most one focal unit, one legend and one note.

## Honest data

One mark is one unit. Never round 63.4% to 64 filled cells without saying the display is rounded (put it in `note`); never use partial, merged, larger or differently shaped cells to recover precision. If the whole is not naturally 100, use another chart.

## Anti-patterns

- Partial, merged, oversized or differently shaped cells (`-012`).
- Rainbow status fills or more than one accent cell (`-011`).
- Filling in any order but reading order (`-013`).
- Rows or columns treated as categories; gradients, heatmap ramps, 3-D or shadows.

## Checks

| Code | When |
|---|---|
| `LR-Y-unit-grid-000` | No `unitGrid` block |
| `-001` | `focal` is not a completed unit |
| `-002` | `nodes` / `edges` given |
| `-010` | Lint: the printed percentage or count disagrees with the filled cells |
| `-011` | Lint: more than one accent unit |
| `-012` | Lint: not exactly 100 equal square cells |
| `-013` | Lint: completed units not in reading order |

## draw.io notes

Every unit is a 20 × 20 node (`dd-role=unit`) so it can be selected or targeted; the percentage and count text cells carry `dd-unit-filled` for the lint recount. Approximations vs upstream: the remaining-unit fill is paper with a `ruleSolid` hairline (upstream: a quiet paper-relative fill); upstream's in-chart eyebrow is the page eyebrow; the legend note is the house italic note rather than right-aligned mono caps.
