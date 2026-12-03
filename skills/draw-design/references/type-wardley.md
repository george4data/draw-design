# Wardley map

**Use when** you position the components of one value chain against how evolved (commoditised) each one is, so a reader sees what to build, what to buy and what is about to move. A strategy artefact: it says nothing about runtime connections.
**Don't use** for request flow, protocols or topology (architecture), for a 2×2 judgement of independent items (quadrant), or for a maturity score per component (a table or a bar chart).

## Layout grammar

- **Y = value chain**, ordinal: list order runs from the most visible component (top) to the least visible (bottom), one row each. The axis is named by stacked mono words `VISIBLE TO / THE USER` at the top and `INVISIBLE` at the bottom, never by rotated text and never by numbers.
- **X = evolution** in four equal bands, `GENESIS | CUSTOM-BUILT | PRODUCT | COMMODITY` (rename with `stages`), separated by dashed `ink @ 0.10` hairlines; stage names mono 8px tracked under the axis. A component sits in its `stage` band at `at` (0.1–0.9 across the band, default the middle): a band, not a score.
- **Components:** r = 6 dots, paper fill, 1px `ink` stroke; the name in sans 600, above the dot by default, otherwise on the first side (right, left, below, diagonals) where it crosses no dependency, arrow or other dot (`LAYOUT-001` when none is free).
- **Dependencies** (`needs`): thin `muted` 0.8px straight lines from dot centre to dot centre, no arrowhead. They are the documented exemption from the orthogonal rule (PRD §12.6): position on the map is the data, so the line goes straight.
- **Movement** (`movesTo`): the component turns focal (accent tint fill, accent 1.5px ring) and carries a dashed accent arrow (`5 4`, 1.5px) rightward to the target stage (its middle, or `movesToAt`). No on-arrow label: the legend's *Evolving* key names it.
- Legend strip: Component, Dependency, Evolving (when something moves), optional italic `note`.

## Spec block

```json
{
  "ddVersion": 1, "type": "wardley", "title": "AI assistant: what to build, what to buy",
  "description": "Eight components from the user-visible answer down to GPU compute; agent orchestration is moving toward product.",
  "wardley": {
    "components": [
      { "id": "answer", "label": "Answer in the flow of work", "stage": "custom", "needs": ["chat-ui"] },
      { "id": "chat-ui", "label": "Chat UI", "stage": "product", "needs": ["agents"] },
      { "id": "agents", "label": "Agent orchestration", "stage": "custom", "movesTo": "product", "movesToAt": 0.3,
        "needs": ["eval", "llm"] },
      { "id": "eval", "label": "Eval harness", "stage": "genesis", "needs": ["llm"] },
      { "id": "llm", "label": "LLM API", "stage": "product", "at": 0.8, "needs": ["gpu"] },
      { "id": "gpu", "label": "GPU compute", "stage": "commodity" }
    ],
    "note": "One accent: the arrow marks what is about to commoditise."
  }
}
```

| Field | Rule |
|---|---|
| `components[]` | In value-chain order, most visible first; ≤ 9 (`LR-Y-wardley-002`) |
| `components[].stage` | `genesis`, `custom`, `product` or `commodity` |
| `components[].at` | Position inside the band, 0.1–0.9 (default 0.5) |
| `components[].needs` | Ids of the components it depends on: each a component (`LR-Y-wardley-003`), below it in the chain (`LR-Y-wardley-007`, warn); ≤ 12 links in total |
| `components[].movesTo`, `movesToAt` | Target stage (and position) of a movement arrow: always to the right (`LR-Y-wardley-004`); ≤ 2 movements (`LR-Y-wardley-001`) |
| `stages` | Four band names replacing the defaults |
| `keys` | Legend labels: `component`, `dependency`, `evolving` |
| `note` | One italic line on the legend row |

Do not use `nodes` or `edges` with this type (`LR-Y-wardley-006`); dependencies come from `needs`.

## Budget

≤ 9 components, ≤ 12 dependency links, ≤ 2 movement arrows, ≤ 2 accent elements (the moving components).

## Anti-patterns

- Treating the x axis as a 0–10 maturity score; numbering the y axis.
- A component with no dependency link (`LR-Y-wardley-005`, warn: wire it in or delete it).
- Movement arrows pointing left; more than two of them (the map turns into a forecast).
- Using the map as an architecture diagram (request direction, protocols, runtime topology).
- Rotated (`writing-mode`) axis text; on-arrow labels that restate the direction.

## Checks

| Code | When |
|---|---|
| `LR-Y-wardley-000` | No `wardley` block |
| `LR-Y-wardley-001` | More than 2 movement arrows |
| `LR-Y-wardley-002` | More than 9 components or 12 links |
| `LR-Y-wardley-003` | `needs` names an unknown component, or the component itself |
| `LR-Y-wardley-004` | `movesTo` is not to the right of `stage` |
| `LR-Y-wardley-005` | A component with no dependency link (warn) |
| `LR-Y-wardley-006` | `nodes` / `edges` given |
| `LR-Y-wardley-007` | A need sits higher in the value chain than what needs it (warn) |
| `LR-Y-wardley-010` | Lint: a movement arrow declares a backward move |
| `LR-Y-wardley-011` | Lint: a component's dot sits outside the band its stage names |

## draw.io notes

Each component is one node (`dd-role=component`): a transparent, grid-aligned box holding the dot (a data mark carrying `dd-stage`, `dd-at`, `dd-row`) and its name, so dragging the node moves both. Dependencies are real draw.io edges between the component nodes, pinned to the dot centres (`exitPerimeter=0`) with no waypoints, `edgeStyle=none` and `curved=1`: a two-point curved edge renders straight, and `curved=1` is how the shared connector lint (LR-C001/C003/C005) recognises an exempt line, since the registry has no `orthogonalExempt` field yet. Dragging a component in draw.io keeps its lines attached. Movement arrows are decoration free edges with an accent block head.

Approximations vs the upstream design: every component gets its own row (upstream places rows by hand); the label side is found by a collision search instead of always sitting above. The movement lint re-reads the declared stages (`dd-from` / `dd-to`) because the lint model does not parse a free edge's end points.
