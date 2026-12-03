# User journey

**Use when** one persona moves through up to six stages of an experience and how it *feels* at each stage is the finding: the dip in the sentiment curve is the claim, with what they did and where it happened underneath.
**Don't use** when there is no feeling to name (process, timeline), when frontstage vs backstage is the point (service blueprint), when releases are being sliced (story map), or for a system flow with no person in it (architecture, data flow).

## Layout grammar

- Stages are equal columns (200px max, 24px gutters) to the right of a 96px label margin. Each column: a `STAGE n` mono eyebrow over the stage name (sans 600), centred.
- **Sentiment band** under the headers: five ordinal levels, `high`, `med-high`, `neutral`, `med-low`, `low`, 36px apart. Hairlines (ink 10%) and margin labels for `HIGH`, `NEUTRAL` and `LOW` always; the two `MED` levels only when a stage uses them. Never numbers, never emoji.
- One dot per stage (r 6, muted) at its level, joined by a smooth 1.5px muted curve. The curve is a monotone cubic through the dot centres: it passes through every dot and never overshoots the band between two dots.
- The **trough** (the lowest stage, or the one marked `trough: true` on a tie) is the focal stage: its dot and its incoming curve segment turn accent.
- Rows under the band, separated by full-width hairlines and labelled in the margin: `ACTIONS` (sans, one line), `TOUCHPOINTS` (mono 9 muted), and an optional third row named by `noteRow` (owner, metric).
- **Pain markers**: up to two dashed accent tags under the trough's action, naming the friction.
- Legend (bottom strip): sentiment curve, trough stage, pain marker.
- Text that does not fit its column fails the build with `LAYOUT-001`: use `doc-wide` or `fit`, or shorten it. Text never shrinks.

## Spec block

```json
{
  "ddVersion": 1, "type": "journey", "size": "doc-wide", "title": "Trial to paid: the first week",
  "description": "Sentiment drops to its low when an export is blocked at the plan limit with no warning.",
  "journey": {
    "stages": [
      { "id": "signup", "label": "Sign up", "sentiment": "high", "action": "Create workspace", "touchpoint": "signup form" },
      { "id": "first-run", "label": "First run", "sentiment": "neutral", "action": "Import first dataset", "touchpoint": "onboarding wizard" },
      { "id": "limit", "label": "Hit the limit", "sentiment": "low", "action": "Export blocked mid-report",
        "touchpoint": "in-app modal", "pain": ["No warning at 80%", "Pricing is 3 clicks away"] },
      { "id": "upgrade", "label": "Upgrade", "sentiment": "neutral", "action": "Pick annual plan", "touchpoint": "billing page" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `stages[]` | 3–6 stages (`LR-Y-journey-007` above 6) |
| `stages[].id` | The sentiment dot's node id; callouts may target it |
| `stages[].sentiment` | `high`, `med-high`, `neutral`, `med-low` or `low`. All equal warns (`LR-Y-journey-004`): no curve, no journey |
| `stages[].trough` | Only to break a tie for the lowest level; must sit on a lowest stage (`LR-Y-journey-001`) |
| `stages[].action` | Required, ≤ 32 characters |
| `stages[].touchpoint`, `note` | Optional, ≤ 28 characters; a row is filled in every stage or none (`LR-Y-journey-008`, warning) |
| `stages[].pain` | 1–2 short frictions, on the trough only (`LR-Y-journey-002`), ≤ 2 in all (`-003`) |
| `noteRow` | Label of the third row, ≤ 12 characters; required when stages carry `note` (`LR-Y-journey-005`) |

Do not use `nodes` or `edges`; the curve is the only line (`LR-Y-journey-006`).

## Budget

≤ 6 stages, ≤ 3 content rows, 5 named sentiment levels, ≤ 2 pain markers, 2 accent elements (trough dot + incoming segment; its pain markers).

## Anti-patterns

- No sentiment curve, or every stage at the same level: draw a process.
- More than six stages: split into two journeys (acquisition, retention).
- A numeric sentiment axis or emoji markers. Sentiment is ordinal and named.
- Two personas on one map. One map per persona.
- Pain markers on every stage. If nothing is unmarked, nothing is focal.
- Vertical row labels. Horizontal only, in the left margin.

## draw.io notes

Each sentiment dot is a node (`dd-role=sentiment`, `dd-meta-stage`, `dd-meta-sentiment`; the trough is `dd-focal=1`), so callouts can point at a feeling and the dots stay movable. The curve is a decoration polyline (`dd-role=sentiment-curve`, `dd-deco=1`) through sampled points: draw.io's own `curved=1` spline treats waypoints as control points and would miss the dots, so the smooth curve is sampled (16 points per segment) and drawn with straight sub-segments; it is exempt from the orthogonal-connector rule. Headers, level hairlines, row text and pain tags are decoration; `ddraw lint` re-checks one trough, the five named levels (`LR-Y-journey-009`) and the pain-marker count.

Approximations vs the upstream HTML: dots are r 6 (upstream r 5) so they sit on the 4px grid; levels are 36px apart so the map fits a 1280×720 page with a legend.
