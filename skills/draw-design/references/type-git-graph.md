# Git graph

**Use when** the claim is *what happened on which branch*: a branching model, a release cut and hotfix, a backport, rebase versus merge. Time reads left to right on one shared column grid, and a merge exists only as a commit with two parents.
**Don't use** when events sit on a calendar with no branch topology (timeline), ownership and handoffs are the claim (swimlane), duration and overlap matter (gantt), or the story is package fan-in (dependency).

## Layout grammar

- One horizontal lane per branch, trunk first (top). Branch names are mono labels right-aligned at the lane start; lanes are never colour-coded.
- Lane pitch 140px for 2–3 lanes, 96px (the minimum) for 4–5. A taller layout than the content area falls back to 96px, then fails with `LAYOUT-001`.
- Column pitch `min(120, available / max column)` on the 4px grid, at least 48px. Unused column indices keep the pitch: the grid is the claim, dots are never nudged.
- A commit is a 16px dot (ink; accent when `focal`). A merge commit adds a 24px outline ring.
- Connectors have no arrowheads and are pre-routed:
  - same lane: horizontal run along the rail;
  - branch-off: vertical at the parent's column, then horizontal on the child lane;
  - merge from another lane: horizontal on the source lane, then vertical into the merge dot.
- A faint rail runs from each lane's first to its last commit. `TIME →` sits above the first column.
- `label` prints under the dot (above it when a connector leaves downward); `tag` is an outlined chip above the dot.
- `note` (optional) is one italic line under the lanes.

## Spec block

```json
{
  "ddVersion": 1, "type": "git-graph", "title": "Release 1.2 branching model",
  "description": "Feature merge, release cut, hotfix and tagged release.",
  "gitGraph": {
    "lanes": [ { "id": "main", "label": "main" }, { "id": "release", "label": "release/1.2" }, { "id": "billing", "label": "feat/billing" } ],
    "commits": [
      { "id": "c0", "lane": "main", "column": 0 },
      { "id": "c1", "lane": "billing", "column": 1, "parent": "c0" },
      { "id": "c2", "lane": "billing", "column": 2 },
      { "id": "m1", "lane": "main", "column": 3, "merge": ["c0", "c2"], "label": "merge" },
      { "id": "c3", "lane": "main", "column": 4 },
      { "id": "r0", "lane": "release", "column": 5, "parent": "c3", "label": "cut" },
      { "id": "h1", "lane": "release", "column": 6, "label": "hotfix", "focal": true },
      { "id": "r1", "lane": "release", "column": 7, "tag": "v1.2.0", "focal": true },
      { "id": "m2", "lane": "main", "column": 8, "merge": ["c3", "r1"] }
    ],
    "focalLabel": "Hotfix / release",
    "note": "Columns are time; a merge is a dot with two parents."
  }
}
```

| Field | Rule |
|---|---|
| `lanes[]` | 2–5; trunk first. `label` (≤ 24) is the branch name, e.g. `release/1.2` |
| `commits[]` | 4–16; `column` 0–15. Two commits never share a lane and column (`LR-Y-git-graph-003`) |
| `commits[].parent` | The branch point. Defaults to the previous commit on the same lane; the first commit of a non-trunk lane must set it (`-006`) |
| `commits[].merge` | Exactly two earlier parents on different lanes (`-004`, `-005`); not combined with `parent` |
| `commits[].focal` | At most two (`-001`), typically the hotfix and the tagged release |
| `commits[].label` / `tag` | ≤ 16 characters. Label the merge, the hotfix, the tag — not every hash |
| `focalLabel` | Legend text for the accent dots (default `HIGHLIGHT`) |

Parents must sit on strictly earlier columns (`-004`). Two connectors may meet at a commit but never share a run, and a connector never passes through a third commit (`-007`): cut a release from a later trunk commit than the feature merge, or move the merge one column later. A tag or label on a side a connector uses warns (`-008`). Unknown lanes or parents are `-002`; empty lanes warn (`-010`); free `nodes` / `edges` are refused (`-009`).

## Budget

2–5 lanes, 4–16 commits, at most 20 connectors, 2 accent commits. Larger histories: an overview plus a zoom.

## Anti-patterns

- Labelling every commit; rainbow lane colours (branch identity is the name at the rail start).
- A merge drawn as a plain line with no merge commit.
- A feature merge and a release cut that share a vertical; connectors running right to left.
- Using timeline or swimlane for a branching model.
- More than two accent commits, or accent on a whole lane.

## draw.io notes

Commits are 16px ellipse nodes (`dd-role=commit`); connectors are real edges between them with explicit waypoints and `endArrow=none`, so dragging a commit keeps its lines attached. Rails, lane names, rings, tags and the time cue are decoration (`dd-deco=1`; tags carry `dd-tag` / `dd-commit`). Approximations vs upstream: the legend swatches are the standard rectangles (focal / commit), not dots, and there is no legend entry for the tag chip; the tag chip is 20px tall (upstream 22) to stay on the 4px grid; a commit label moves above the dot when a connector leaves downward (upstream draws it across the line).
