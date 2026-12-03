# Gantt

**Use when** a project plan has tasks with explicit start and end dates, grouped into phases, and the reader needs to see overlap, parallel tracks and sequencing at a glance.
**Don't use** for durations without dates or a critical-path calculation (`schedule-network`, which has the fixed ES/EF/LS/LF grid and finish-to-start contract), for point-in-time events (timeline), or for who-hands-off-to-whom (swimlane).

## Layout grammar

- A left label column (task names, sans 600; the focal task's name in accent) and a plot area to its right. The column is as wide as the longest name plus padding, 120–240px.
- Rows are 40px; each bar is 24px tall, rx 4, centred in its row. Bars run from the start of the first day to the end of the last day, on one px-per-day scale (no axis breaks: a bar never crosses hidden time).
- Axis: the coarser unit (e.g. months) is labelled above the plot, centred in its span, with dashed gridlines at its boundaries; the finer unit (e.g. weeks) draws faint gridlines. Units are chosen by span: ≤ 3 weeks → days/weeks, ≤ 4 months → weeks/months, ≤ 2 years → months/quarters.
- `phases` draw a tinted band behind their rows (ink 2%, hairline border) with an eyebrow label at the top left. Every task then belongs to one phase, and each phase's tasks are listed together.
- Exactly one bar is `focal`: accent fill and stroke. All others are muted. A short `tag` (e.g. `GATE`) is printed inside the bar, or just right of it when the bar is too short.
- `today` (optional) draws a dashed muted line through the plot, labelled `TODAY` underneath.
- Without `start` / `end`, the axis is padded out to whole coarse units around the tasks.
- If the rows do not fit the preset, the build fails with `LAYOUT-001`: use `doc-wide`, `slide-16x9` or `fit`, fewer tasks, or drop phases.

## Spec block

```json
{
  "ddVersion": 1, "type": "gantt", "title": "Q2 launch plan", "size": "doc-wide",
  "description": "Seven tasks in three phases; the design review gate decides launch.",
  "gantt": {
    "today": "2026-05-04",
    "phases": [{ "id": "discovery", "label": "Discovery" }, { "id": "design", "label": "Design" }],
    "tasks": [
      { "id": "research", "label": "Market research", "phase": "discovery", "start": "2026-04-01", "end": "2026-04-21" },
      { "id": "proto", "label": "Prototype", "phase": "design", "start": "2026-05-04", "end": "2026-05-31" },
      { "id": "review", "label": "Design review", "phase": "design", "start": "2026-06-01", "end": "2026-06-10", "tag": "Gate", "focal": true }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `tasks[].id` | Unique id; callouts may target it |
| `tasks[].label` | ≤ 28 characters; shown in the label column |
| `tasks[].start`, `end` | `YYYY-MM-DD` (or `YYYY-MM`: start = first, end = last day of that month). Real dates (`LR-Y-gantt-003`); end not before start (`LR-Y-gantt-002`) |
| `tasks[].phase` | A `phases[].id`; required for every task once phases exist; phases contiguous (`LR-Y-gantt-004`) |
| `tasks[].tag` | Optional, ≤ 10 characters, a role word not a date (`LR-Y-gantt-008`, warning) |
| `tasks[].focal` | Exactly one (`LR-Y-gantt-001`: error for two or more, warning for none) |
| `phases[]` | 0–4 phases, each with at least one task |
| `start`, `end`, `today` | Optional; must contain the tasks / sit inside the plot (`LR-Y-gantt-007`) |

Do not use `nodes` or `edges`: no dependency arrows in v1 (`LR-Y-gantt-005`).

## Budget

≤ 12 tasks (`LR-B001`), ≤ 4 phases, ≤ 5 tasks running in parallel within a phase (`LR-Y-gantt-006`, warning), one accent bar.

## Anti-patterns

- More than 12 tasks: split into sub-plans or collapse into a phase-level view.
- More than 5 parallel tracks in one phase.
- Dependency arrows between bars.
- Start and end dates printed in the bar label; the axis says when.
- Equal visual weight for all bars: the focal task must stand out.

## draw.io notes

Each bar is a node (`dd-role=task`, `dd-meta-start`, `dd-meta-end`). Phase bands, names, gridlines, axis labels and the today line are decoration (`dd-deco=1`). Rebuild from the spec after changing dates rather than dragging bars.
