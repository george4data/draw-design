# Steps

**Use when** a short, ordered method of 3–7 stages is the whole story and the order is the claim: a playbook, an onboarding path, a launch checklist, a "how it works" explainer.
**Don't use** when spacing should encode real time (timeline), the route branches (flowchart), ownership and handoffs matter (swimlane), or each stage has actors and inputs/outputs (process).

## Layout grammar

- One contiguous rail, left to right. Each stage owns one equal segment; segments alternate two ink tints. No arrows: the rail already says the order.
- Each stage has a numbered medallion (r = 36) on the rail, a title under it, and an optional description of one or two short lines.
- Exactly one stage is `focal`. Its rail segment, medallion, number and title turn accent together.
- Stage width is the content width divided by the number of stages, capped at 224px, on the 8px grid. If a title or description line does not fit, the build fails with `LAYOUT-001`: use `doc-wide`, fewer stages or shorter copy. Text never shrinks.
- `note` (optional) is one italic line under the stages, e.g. "Equal spacing shows order, not elapsed time."

## Spec block

```json
{
  "ddVersion": 1, "type": "steps", "title": "How we make product decisions",
  "description": "A five-stage decision method with synthesis as the focal step.",
  "steps": {
    "stages": [
      { "id": "frame", "title": "Frame", "description": ["Define the decision", "and its success signal"] },
      { "id": "research", "title": "Research", "description": ["Gather evidence from", "customers, operators"] },
      { "id": "synth", "title": "Synthesize", "description": ["Turn observations into", "one testable direction"], "focal": true },
      { "id": "decide", "title": "Decide" },
      { "id": "ship", "title": "Ship" }
    ],
    "note": "Equal spacing shows order, not elapsed time."
  }
}
```

| Field | Rule |
|---|---|
| `stages[].id` | Unique id; callouts may target it |
| `stages[].number` | Optional; defaults to `01`, `02`, … |
| `stages[].title` | ≤ 24 characters |
| `stages[].description` | 0–2 lines, ≤ 26 characters each (`LR-Y-steps-002`) |
| `stages[].focal` | Exactly one stage (`LR-Y-steps-001`) |

Do not use `nodes` or `edges` with this type; arrows are refused (`LR-Y-steps-003`).

## Budget

3–7 stages, one focal stage. More than seven: group stages or split the method.

## Anti-patterns

- A different colour per stage (an infographic, not a method). Colour is for the one focal stage.
- Arrows between stages.
- Using steps for elapsed time: use `timeline`.

## draw.io notes

Each medallion is an ellipse node (`dd-role=step`); rail segments, titles and descriptions are locked-style decoration cells (`dd-deco=1`). Move a whole stage by selecting its column.
