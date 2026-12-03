# Fishbone

**Use when** you lay out a structured root-cause analysis: **one observed effect**, causes grouped by category, the findings under each, and the one confirmed root cause. It is the standard post-mortem artefact: it shows what was investigated, not only the conclusion.
**Don't use** for a chronology of failures (timeline or sequence), for causes of several effects (one fishbone each), for a solution plan, or for an empty 6M template (Man / Machine / Material / Method / Measurement / Environment) waiting to be filled.

## Layout grammar

- A horizontal **spine** (`ink`, 1.2px) ends in an arrowhead on the **effect box** at the right (the head): `accentTint` fill, `accent` stroke, an `EFFECT` eyebrow chip, the observed effect in sans 600 on up to two lines (the box widens from 200px before it wraps further).
- **Bones** are straight lines at a fixed **60°** to the spine, alternating above and below. `bones[0]` attaches nearest the head; the rest step left at an even pitch (160px when it fits). Each bone ends 8px short of its **category tag** (a small box, radius 4, uppercase sans 600).
- **Sub-causes** are 32px horizontal ticks (`muted`) at even fractions of the bone, each with a mono label ending 4px past the open end. They are listed top to bottom: outermost first above the spine, innermost first below it.
- Exactly one bone is the **confirmed root cause**: its line is `accent`, its tag `accentTint` + `accent`. With the effect box this is the full 2-accent budget.
- The bone rise is 168px when the area allows and shrinks to 104px; the pitch must leave room for the widest sub-cause between two same-side bones. A 5-bone fishbone with long findings needs `doc-wide` (or `fit`, a print preset); when it does not fit the build fails with `LAYOUT-001`.
- Legend strip: category (bone), confirmed root cause, sub-cause, observed effect (labels overridable with `keys`). `note`: italic, right-aligned in the strip.

## Spec block

```json
{
  "ddVersion": 1, "type": "fishbone", "size": "doc-wide", "title": "Why checkout p99 latency spiked",
  "description": "Five investigated categories; a missing index in the data category is the root cause.",
  "fishbone": {
    "effect": { "id": "effect", "label": "Checkout p99 latency 4x for 90 minutes" },
    "bones": [
      { "id": "deploy", "label": "Deploy", "causes": ["config drift", "canary skipped"] },
      { "id": "data", "label": "Data", "focal": true, "causes": ["index missing on orders.created_at", "table 3x forecast"] },
      { "id": "runtime", "label": "Runtime", "causes": ["GC pauses", "connection pool cap 20"] },
      { "id": "observability", "label": "Observability", "causes": ["no p99 alert", "dashboard sampled at 5m"] },
      { "id": "people", "label": "People", "causes": ["on-call handover mid-incident"] }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `effect` | `id`, `label` ≤ 64 (what was observed: a symptom or measurement, never the fix), `eyebrow` ≤ 16 (default `EFFECT`) |
| `bones[]` | 2–6 (schema), nearest the head first; `label` ≤ 18, named from the investigation |
| `bones[].causes` | 1–3 findings, ≤ 36 characters each (empty: `LR-Y-fishbone-002`; restating the category: `LR-Y-fishbone-003`, warn) |
| `bones[].focal` | Exactly one confirmed root cause (`LR-Y-fishbone-001`: error if several, warn if none) |
| `keys`, `note` | Legend labels (`bone`, `root`, `cause`, `effect`) and one italic line |

Do not use `nodes`, `edges` or `zones` (`LR-Y-fishbone-004`).

## Budget

≤ 6 bones, ≤ 3 sub-causes per bone (≤ 18 in all), 2 accent elements (root-cause bone + tag, effect box).

## Anti-patterns

- More bones than the canvas holds: widen deliberately (`doc-wide`, `fit`) or split by subsystem.
- Sub-causes that restate their category ("Deploy" → "deployment issue").
- A bone with no sub-causes; a generic 6M template with empty categories.
- Accenting two root causes (two confirmed causes are two diagrams, or one merged cause).
- A chronology drawn as a fishbone; an effect phrased as a remedy ("add a p99 alert").

## Checks

| Code | When |
|---|---|
| `LR-Y-fishbone-001` | Not exactly one focal bone (error if several, warn if none; re-checked by `ddraw lint`) |
| `LR-Y-fishbone-002` | A bone with no sub-causes |
| `LR-Y-fishbone-003` | A sub-cause contains its category's name (warn) |
| `LR-Y-fishbone-004` | `nodes` / `edges` / `zones` given |

## draw.io notes

The effect box (`dd-role=effect`) and the category tags (`dd-role=category`) are nodes, so callouts can target them. Spine, bones and ticks are free decoration edges (`ExtraCell.points`, `dd-deco=1`): they are the type's grammar and exempt from the orthogonal rule (PRD §12.6), never connectors to re-route. Sub-cause labels are decoration text on the 4px grid; bone ends sit at exact 60° positions. Approximations vs the upstream SVG: the bone pitch and rise adapt to the preset (reference: 160px pitch, 168px rise at a 1440px canvas) and the first bone attaches 48px from the head instead of 320px, so five bones fit a `doc-wide` page.
