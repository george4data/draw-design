# Schedule network

**Use when** the question is which precedence chain sets the completion date and where the slack is: activity-on-node boxes for tasks with durations and finish-to-start dependencies, each printing its computed ES / EF / LS / LF and total float.
**Don't use** for dates and calendar overlap (gantt), undated package or service dependencies and cycles (dependency), or a "critical path" without durations and float cells.

## Layout grammar

- The compiler computes the schedule with exact decimal arithmetic. Time starts at 0; `ES = max(EF of predecessors)`, `EF = ES + duration`; project finish = max EF; `LF = min(LS of successors)` (finish at an end), `LS = LF − duration`; total float `TF = LS − ES`. All and only zero-float tasks are critical. A link is critical only when both ends are critical and `EF(source) = ES(target)`; every tied critical branch is kept.
- Rank = longest predecessor chain; tasks of one rank share x, ranks run left to right. Inside a rank tasks are ordered by the mean position of their predecessors. Multiple starts and ends are fine.
- Every task box is 176px tall and 192–240px wide (equal across the view, from the widest field). Eight mono 12px fields: `A: Scope`, `DUR 2 days`, `ES 0` / `EF 2`, `LS 0` / `LF 2`, `TF 0`, `CRITICAL` or `FLOAT`.
- Critical boxes and links: 2px ink. Others: 1px (box ink, link muted). No accent is spent: weight and the printed status carry the claim, so it reads in greyscale.
- Links leave the source's right edge and enter the target's left edge through the orthogonal router (ports fanned, rounded elbows, open arrowhead).
- `PROJECT FINISH 9 days` above the network; the assumptions line (`ILLUSTRATIVE SCHEDULE · days · ORIGIN 0 · FINISH-TO-START · ZERO LAG`) and `Task widths and spacing are not proportional to time.` below it.
- Rank spacing 56–96px. `doc-inline` holds 3 ranks, `doc-wide` 5 at the minimum box width. If the network does not fit the preset, the build fails with `LAYOUT-001`.

## Spec block

```json
{
  "ddVersion": 1, "type": "schedule-network", "title": "Release critical path",
  "description": "Five tasks; prepare carries one day of float.", "size": "doc-wide",
  "scheduleNetwork": {
    "unit": "days",
    "tasks": [
      { "id": "a", "name": "Scope", "duration": 2 },
      { "id": "b", "name": "Build", "duration": 4, "after": ["a"] },
      { "id": "c", "name": "Prepare", "duration": 3, "after": ["a"] },
      { "id": "d", "name": "Integrate", "duration": 2, "after": ["b", "c"] },
      { "id": "e", "name": "Release", "duration": 1, "after": ["d"] }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `unit` | One lowercase word of 1–8 letters (`days`, `weeks`) |
| `tasks[]` | 2–8. `id`: 1–6 lowercase letters / digits / hyphens (printed upper-case); `name`: ≤ 18 ASCII letters, digits, spaces, hyphens |
| `tasks[].duration` | Positive, ≤ 6 decimals (`LR-Y-schedule-network-006`). No zero-duration milestones |
| `tasks[].after` | Finish-to-start predecessors. Unknown or repeated ids are `-002`; a cycle is `-001` |

The network is one connected DAG (`-003`) of at most 5 ranks (`-004`) and 12 links. Free `nodes` / `edges` are refused (`-005`). No calendars, resources, deadlines, lag / lead or PERT estimates: reject these rather than guess.

## Budget

2–8 tasks, ≤ 12 links, ≤ 5 ranks. Larger: split by phase.

## Anti-patterns

- A dependency graph called a critical path, without duration and float cells.
- Treating every edge between critical tasks as critical, or hiding a tied path.
- Calendar dates derived from durations without calendar rules; a pseudo time axis or proportional widths.
- Confusing total float with free float.

## draw.io notes

Each task is one rectangle node (`dd-role=task`, computed values in `dd-meta-es` … `dd-meta-critical`) with eight child text cells (`dd-schedule-field`); links are real edges, so boxes can be moved and links follow. The summaries carry `dd-schedule-summary`. Approximations vs upstream: links are routed by the shared orthogonal router (rounded elbows, draw.io `open` arrowhead) instead of hand-placed paths with an 8px open head; the critical status prints bold; the summary lines are placed relative to the network, not at fixed canvas coordinates.
