# Dependency graph

**Use when** you show what depends on what across packages, modules or services, and the data has what a tree cannot express: a node with **more than one dependent** (fan-in) or **one cycle**.
**Don't use** when every node has one parent and nothing points back (use `tree`; the build warns with `LR-Y-dependency-005`), for task durations and critical paths (`schedule-network`), or for runtime calls between services (`architecture`).

## Layout grammar

- Ranked rows, top to bottom, 120px apart: rank 0 holds the entry points nothing depends on; dependencies sit below their dependents. A forward edge never points upward; it may run sideways inside one row when you put both ends on the same rank with `place.rank` (a shallow dependency that shares its dependent's row).
- Ranks are the longest dependency path. Set `place.rank` to pull a leaf down (or a shallow dependency up into a shared row) and `place.order` to fix the order inside a row. Rank labels (`RANK 0` …) sit in the left margin.
- Nodes are 160px or wider (one width for the whole graph), with the kind in `tag` (`APP`, `SVC`, `PKG`, `EXT`) and the path or version in `sublabel`.
- Every node carries a **fan-in badge** in its top-right corner (`4 IN`): how many edges point at it. The highest fan-in badge is drawn in solid ink. This is the structural story; do not add `focal` to compete with it.
- Treatments are automatic: internal nodes white with an ink stroke, external nodes (`role: external`) the external treatment, leaves (no outgoing edges) `ink 0.05` fill with a muted stroke.
- **The cycle**: at most one edge is `"kind": "accent"`. It is the back-edge that closes the cycle, drawn dashed in accent around the **outside** of the node stack (left or right, whichever lets it leave and enter sideways), labelled `CYCLE` (or your own label). The two nodes it touches keep their normal treatment.
- All other edges are orthogonal, unlabelled by default, with line jumps at crossings.

## Spec example

```json
{
  "ddVersion": 1, "type": "dependency", "title": "Monorepo package dependencies",
  "description": "Four packages converge on shared-types, which closes a cycle through utils.",
  "size": "doc-wide",
  "nodes": [
    { "id": "web", "label": "web", "sublabel": "apps/web", "tag": "APP" },
    { "id": "api", "label": "api", "sublabel": "services/api", "tag": "SVC" },
    { "id": "shared-types", "label": "shared-types", "sublabel": "packages/shared-types", "tag": "PKG", "place": { "rank": 2 } },
    { "id": "db", "label": "db", "sublabel": "services/db", "tag": "SVC" },
    { "id": "utils", "label": "utils", "sublabel": "packages/utils", "tag": "PKG" },
    { "id": "zod", "label": "zod", "sublabel": "v3.23 · npm", "tag": "EXT", "role": "external" }
  ],
  "edges": [
    { "from": "web", "to": "api" },
    { "from": "api", "to": "shared-types" },
    { "from": "api", "to": "db" },
    { "from": "db", "to": "shared-types" },
    { "from": "shared-types", "to": "utils" },
    { "from": "shared-types", "to": "zod" },
    { "from": "utils", "to": "shared-types", "kind": "accent" }
  ]
}
```

| Field | Rule |
|---|---|
| `nodes[].role` | `backend` (default) or `external` |
| `nodes[].sublabel` | Path for internal nodes; version and registry for externals (`LR-Y-dependency-008` warns when missing) |
| `nodes[].place.rank` | Optional row; a forward edge must not point upward (`LR-Y-dependency-007`) |
| `nodes[].focal` | Not used: the accent is the cycle (`LR-Y-dependency-004`) |
| `edges[].kind: accent` | The one back-edge; it must close a cycle (`LR-Y-dependency-003`). One per diagram (`LR-Y-dependency-001`) |

An unmarked cycle among the other edges fails with `LR-Y-dependency-002`: mark its back-edge `accent`.

## Budget

≤ 9 nodes, ≤ 14 edges, ≤ 4 rank rows (`LR-Y-dependency-006`), 1 cycle, 2 accent elements (the back-edge and its label). Four rows of 120px need `doc-wide`, a slide preset or `fit`. Over budget: collapse a leaf cluster into one aggregate node labelled with its count (`+6 leaves`) and say so in the description.

## Anti-patterns

- Tree-shaped data drawn as a graph.
- A forward edge pointing upward, or a hairball with no ranks.
- One node per file instead of per package, module or service.
- External dependencies without a version or registry.
- Two highlighted cycles: pick the one that matters editorially.

## draw.io notes

Badges are child cells of their node (`dd-role=fan-in`, `dd-fan-in=<n>`), so they move with it; `ddraw lint` warns (`LR-Y-dependency-009`) when an edited badge no longer matches the incoming edges. Edges carry explicit waypoints; the cycle is a normal dashed accent edge you can re-route by dragging its waypoints. The arc-diagram variant is not built yet.
