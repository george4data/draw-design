# Kanban

**Use when** you need a snapshot of work in progress by state: what is queued, what is moving, what is stuck, and which column is over its WIP limit. A board is a state census, not a flow.
**Don't use** when the flow itself is the story (swimlane, process), or for one card per person (org chart).

## Layout grammar

- Up to five equal columns, 240px wide with 32px gutters (narrower on smaller presets, never below 176px). Column background ink 2%, no border.
- Header band: column name (sans 600) left; a rectangular WIP chip (rx 2, never a pill) right, holding `n/limit`, or a bare `n` for a queue or terminal column with no limit. `n` counts the listed cards plus `more`. A hairline rule sits under the header.
- Cards: rx 6, column width minus 16px each side, 56px tall, 12px apart. Title (sans 600) and a mono sublabel `TICKET · owner`.
- Four card states:

| State | Look | Legend key |
|---|---|---|
| `default` | white fill, ink stroke | DEFAULT |
| `blocked` | accent 5% fill, accent dashed `4 4` stroke, 4px accent bar on the left edge | BLOCKED |
| `waiting` | ink 2% fill, ink 20% dashed `4 3` stroke (waiting on someone external) | WAITING / EXTERNAL |
| `done` | ink 5% fill, muted stroke | DONE |

- A column whose count exceeds its `limit` turns its chip accent (reported as `LR-Y-kanban-007`, info).
- `more: n` adds a dashed `+N MORE` count card under the column's cards instead of listing every item.
- If a title does not fit a card, the build fails with `LAYOUT-001`: use `doc-wide` or `fit`, or shorten the title. Text never shrinks.

## Spec block

```json
{
  "ddVersion": 1, "type": "kanban", "title": "Platform team board", "size": "doc-wide",
  "description": "In progress is over its WIP limit and the Postgres upgrade is blocked.",
  "kanban": {
    "columns": [
      { "id": "backlog", "label": "Backlog", "more": 2, "cards": [
        { "id": "ava-201", "title": "API rate limiting", "ticket": "AVA-201", "owner": "priya" } ] },
      { "id": "doing", "label": "In progress", "limit": 3, "cards": [
        { "id": "ava-118", "title": "Postgres 16 upgrade", "ticket": "AVA-118", "owner": "sam", "state": "blocked" },
        { "id": "ava-142", "title": "K8s node pool migration", "ticket": "AVA-142", "owner": "priya" } ] },
      { "id": "review", "label": "Review", "limit": 3, "cards": [
        { "id": "ava-183", "title": "Vendor SSO integration", "ticket": "AVA-183", "owner": "sam", "state": "waiting" } ] },
      { "id": "done", "label": "Done", "cards": [
        { "id": "ava-090", "title": "Log retention policy", "ticket": "AVA-090", "owner": "leo", "state": "done" } ] }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `columns[]` | 2–5 columns, left to right in flow order |
| `columns[].label` | ≤ 20 characters |
| `columns[].limit` | WIP limit. Required on every in-process column, i.e. all but the first and last (`LR-Y-kanban-003`, warning) |
| `columns[].more` | Optional hidden count, drawn as a `+N MORE` card |
| `columns[].cards[]` | ≤ 4 per column (`LR-Y-kanban-001`), ≤ 12 on the board (`LR-Y-kanban-002`) |
| `cards[].id` | Unique id; callouts may target it |
| `cards[].title` | ≤ 28 characters |
| `cards[].ticket`, `owner` | Optional, ≤ 12 characters each; joined as the sublabel |
| `cards[].state` | `default` (default), `blocked`, `waiting`, `done` |

Do not use `nodes` or `edges`: a board has no arrows (`LR-Y-kanban-005`).

## Budget

≤ 5 columns, ≤ 4 cards per column, ≤ 12 cards. At most two accent elements in all: blocked cards plus over-limit chips (`LR-Y-kanban-004`).

## Anti-patterns

- Arrows between cards. A board shows state, not flow.
- More than four cards in a column: aggregate with `more`.
- One card per person (an org chart wearing a kanban skin).
- In-process columns without WIP limits.
- Accenting every blocked card. One or two read as signal; a column of accent is noise.
- A Done column that grows without bound: cap it and note the archive point.
- Pill-shaped WIP tags. The chip is a rectangle at rx 2.

## draw.io notes

Each card is a node (`dd-role=card`, `dd-meta-column`, `dd-meta-state`); a blocked card is `dd-focal=1` and carries its accent bar as a child cell. Column fills, headers, WIP chips (`dd-count`, `dd-limit`, `dd-accent`), rules and count cards are decoration (`dd-deco=1`); `ddraw lint` re-checks that a chip is accent exactly when its count exceeds its limit (`LR-Y-kanban-006`).
