# Timeline

**Use when** dated events are the story and real elapsed time is part of the claim: release history, project milestones, an incident timeline, a changelog.
**Don't use** when the order matters but the durations don't (steps), when work has a start and an end (gantt), or when the events branch (flowchart).

## Layout grammar

- One horizontal hairline axis across the content area, with end caps. Each event is a dot on the axis (r = 4); the one `focal` milestone is an accent dot (r = 6) with an accent stem and date.
- Labels alternate above and below the axis, joined to their dot by a hairline stem. Each label is a stack: date eyebrow (mono, tracked, upper case), title (sans 600) and an optional sublabel (mono). When neighbours on one side would touch, a label moves to a second, longer stem tier.
- Spacing is honest: one px-per-day for the whole axis. Ticks at day, week, month, quarter or year boundaries are chosen by span and thinned so labels never touch; the year is printed on the first tick and wherever it changes.
- **Axis break.** When events crowd (closer than 48px, or their labels cannot be placed) and one empty gap is at least 30% of the span, that gap is cut and drawn as a visible `//` break. Both sides keep the same px-per-day; no tick is drawn inside the break.
- Without `start` / `end`, the axis runs from the first to the last event with 40px of honest axis either side. With them, the axis spans exactly that domain.
- If labels still cannot be placed, the build fails with `LAYOUT-001`: use `doc-wide` or `fit`, fewer events, or shorter titles. Text never shrinks.
- `note` (optional) is one italic line under the axis, e.g. "Spacing is proportional to real elapsed time."

## Spec block

```json
{
  "ddVersion": 1, "type": "timeline", "title": "From first post to schematic skill",
  "description": "Five releases spaced by real elapsed time; v3 is the milestone.",
  "timeline": {
    "events": [
      { "id": "first-post", "date": "2025-02", "title": "First post" },
      { "id": "v1", "date": "2025-04", "title": "Design v1" },
      { "id": "v2", "date": "2025-09", "title": "Design v2", "sublabel": "typography pass" },
      { "id": "v3", "date": "2026-01", "title": "Design v3", "sublabel": "complexity budget", "focal": true },
      { "id": "skill", "date": "2026-04", "dateLabel": "Apr 2026 · now", "title": "Schematic skill" }
    ],
    "note": "Spacing is proportional to real elapsed time."
  }
}
```

| Field | Rule |
|---|---|
| `events[].id` | Unique id; callouts may target it |
| `events[].date` | `YYYY-MM-DD` or `YYYY-MM`; a real calendar date (`LR-Y-timeline-003`); oldest first (`LR-Y-timeline-002`); no two on the same day (`LR-Y-timeline-004`) |
| `events[].dateLabel` | Optional eyebrow text instead of the formatted date (e.g. `Apr 2026 · now`) |
| `events[].title` | ≤ 28 characters |
| `events[].sublabel` | Optional, ≤ 32 characters |
| `events[].focal` | Exactly one milestone (`LR-Y-timeline-001`: error for two or more, warning for none) |
| `start`, `end` | Optional domain; must contain every event (`LR-Y-timeline-005`) |
| `note` | Optional, ≤ 80 characters |

Do not use `nodes` or `edges` with this type (`LR-Y-timeline-006`).

## Budget

2–9 events, one accent milestone. More than nine: split into eras, or keep the events the reader needs and move the rest to a table.

## Anti-patterns

- Equal spacing for events that are not equally spaced in time. The compiler places dots by date; never reorder or nudge them by hand (`LR-Y-timeline-002` re-checks dot order in the file).
- Missing axis labels. Ticks always carry a unit and the year.
- Crowded labels with no vertical offset. Labels alternate sides and tiers; if they still collide the build fails instead of overlapping.
- Accent on several events. One milestone is the point.

## draw.io notes

Each event is a 16px transparent node (`dd-role=event`, `dd-meta-date`) holding its dot as a child cell, so moving the node moves the dot. Axis, ticks, break marks, stems and label text are decoration (`dd-deco=1`).
