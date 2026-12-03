# Story map

**Use when** you plan a product release with Jeff Patton's user story map: a narrative backbone of activities left to right, the steps under each, and stories sliced into releases top to bottom. The **release cut** is the decision the figure records.
**Don't use** when columns are states (kanban), when one persona's feelings are the story (journey), or when nothing is being sliced (a plain backlog list).

## Layout grammar

- **Backbone**: up to five activity cards (rx 6, ink 5% fill, muted stroke), equal columns 224px max with 24px gutters, right of a 96px slice-label margin. Name (sans 600) over an `ACTIVITY n` eyebrow.
- **Walking skeleton**: up to two step cards per activity (32px, white, ink stroke), inset 16px in the column. Room for two is reserved whenever any activity has two, so rows align.
- **Release slices**: full-width bands, alternating ink 2% / none, labelled in the margin (mono 8 tracked: `MVP`, `RELEASE 2`, `LATER`). Story cards (48px, rx 4) sit in their activity's column: title (sans 600) and a mono `TICKET · estimate` sublabel. One story per activity per slice.
- When any activity × slice cell is empty, dashed ink 10% column separators run from under the backbone to the last slice, so a gappy grid still reads as columns.
- **Release cut**: a full-width 1.5px accent rule under the cut slice (default: the first), with a masked `RELEASE CUT` label at its right end.
- **Riskiest story** (at most one, `risk: true`): accent 5% fill, accent dashed `4 4` stroke and a `RISK` tag on its sublabel line.
- Legend (bottom strip): story card, highest risk, release cut.
- Text that does not fit fails the build with `LAYOUT-001`: use `doc-wide` or `fit`, or shorten it. Text never shrinks.

## Spec block

```json
{
  "ddVersion": 1, "type": "story-map", "size": "doc-wide", "title": "Reporting, first release",
  "description": "The cut ships one story per activity; row-level permissions is the riskiest story.",
  "storyMap": {
    "activities": [
      { "id": "find", "label": "Find the data", "steps": ["Search datasets", "Preview rows"] },
      { "id": "share", "label": "Share it", "steps": ["Send a link"] },
      { "id": "trust", "label": "Trust it", "steps": ["Check freshness"] }
    ],
    "slices": [{ "id": "mvp", "label": "MVP" }, { "id": "r2", "label": "Release 2" }, { "id": "later", "label": "Later" }],
    "cut": "mvp",
    "stories": [
      { "id": "rpt-101", "title": "Keyword search", "activity": "find", "slice": "mvp", "ticket": "RPT-101", "estimate": "3pt" },
      { "id": "rpt-103", "title": "Public link", "activity": "share", "slice": "mvp", "ticket": "RPT-103", "estimate": "2pt" },
      { "id": "rpt-114", "title": "Row-level permissions", "activity": "trust", "slice": "r2", "ticket": "RPT-114", "estimate": "3pt", "risk": true }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `activities[]` | Narrative order, ≤ 5 (`LR-Y-story-map-001`); label ≤ 24 characters; `steps` 0–2, ≤ 24 characters |
| `slices[]` | Top to bottom, 2–3 (`LR-Y-story-map-002`); label ≤ 12 characters, named by outcome (MVP, Later), not by date |
| `stories[]` | ≤ 12 in all and ≤ 4 per slice (`LR-Y-story-map-003`); `activity` and `slice` must exist (`-004`); one per activity × slice (`-005`) |
| `stories[].id` | Node id; callouts may target it |
| `stories[].title` | ≤ 28 characters, a user-visible outcome |
| `stories[].ticket`, `estimate` | Optional (≤ 12 / ≤ 8 characters), joined as the sublabel |
| `stories[].risk` | At most one story (`LR-Y-story-map-007`) |
| `cut` | Slice id the cut sits under; not the last slice (`LR-Y-story-map-006`) |

Do not use `nodes` or `edges` (`LR-Y-story-map-008`).

## Budget

≤ 5 activities, ≤ 3 slices, ≤ 12 story cards, ≤ 4 per slice; exactly two accents: the release cut and the riskiest card.

## Anti-patterns

- No release cut: a backlog in a grid.
- Activities ordered by priority instead of narrative sequence.
- Stories that are engineering tasks ("Refactor the charting service"), not user-visible outcomes.
- Slices named by quarter: they drift the moment the schedule slips.
- More than three slices; state columns (kanban); a sentiment curve (journey).

## draw.io notes

Story cards are the nodes (`dd-role=story`, `dd-meta-activity`, `dd-meta-slice`; the risky one is `dd-focal=1` and carries its `RISK` tag as a child cell). Activity and step cards (`dd-activity`), slice bands and labels (`dd-slice`), column separators and the cut line (`dd-role=release-cut`) are decoration (`dd-deco=1`), so moving a column means selecting it. `ddraw lint` re-checks that the cut line exists and that at most one story is risky.

Approximations vs the upstream HTML: the `RISK` tag sits on the sublabel line (12px tall) so it never collides with a long title; the cut label sits on the line with a paper mask rather than above it.
