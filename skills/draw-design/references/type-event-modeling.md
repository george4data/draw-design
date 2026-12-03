# Event modeling

**Use when** a scenario names its commands, the events they produce and the read models those events feed, across up to six ordered stages, and the reader needs to see those three roles and their links side by side.
**Don't use** for actor lifelines and replies (sequence), data moving between systems without commands and projections (data flow), dated occurrences (timeline), or a branching decision (flowchart). Do not use it to imply an event store, broker or delivery guarantee.

## Layout grammar

- Stages are equal columns, left to right (288px max with 24px gutters, never below 136px), right of a 96px lane-label margin. Each header is `01 STAGE` (sans 600, muted) over a 2px rule; the focal stage's header and rule are accent.
- Three fixed lanes, top to bottom, labelled in the margin: `COMMAND`, `EVENT`, `READ MODEL`. One element of each per stage, 64px cards with a mono reference (`CMD-01`, `EVT-01`, `VIEW-01`) over the name (sans 600):

| Role | Look | Naming |
|---|---|---|
| command | link-blue stroke, blue reference | an imperative intent (*Publish review*) |
| event | ink stroke | a past-tense fact (*ReviewPublished*) |
| read model | ink 30% stroke | a view or projection (*Published reviews*) |
| focal event | accent stroke and reference | the one event the figure is about |

- Links run straight down each column: `EMITS` (command → event) and `PROJECTS` (event → read model), labelled. A link the source does not establish is not drawn: its gap carries `EMITS: LINK UNKNOWN` instead.
- An optional `note` line under the lanes, e.g. *Illustrative flow · stage order, not elapsed time*. Stage spacing is order, never duration.
- Legend (bottom strip): command, event, read model, focal event.
- Text that does not fit fails the build with `LAYOUT-001`. Text never shrinks.

## Spec block

```json
{
  "ddVersion": 1, "type": "event-modeling", "size": "doc-wide", "title": "Review workflow, illustrated",
  "description": "Each command emits one past-tense event and each event projects one read model.",
  "eventModeling": {
    "stages": [
      { "id": "submit", "label": "Submit", "command": { "label": "Submit finding" },
        "event": { "label": "FindingSubmitted" }, "readModel": { "label": "Open findings" } },
      { "id": "publish", "label": "Publish", "focal": true, "command": { "label": "Publish review" },
        "event": { "label": "ReviewPublished" }, "readModel": { "label": "Published reviews" } },
      { "id": "close", "label": "Close", "projects": false, "command": { "label": "Close case" },
        "event": { "label": "CaseClosed" }, "readModel": { "label": "Closed cases" } }
    ],
    "note": "Illustrative flow · stage order, not elapsed time"
  }
}
```

| Field | Rule |
|---|---|
| `stages[]` | 2–6 stages (`LR-Y-event-modeling-001` above 6) |
| `stages[].label` | ≤ 20 characters |
| `command`, `event`, `readModel` | Required, `{ id?, label, ref? }`. Node ids default to `<stage>-command`, `<stage>-event`, `<stage>-read-model`; `ref` defaults to `CMD-nn` / `EVT-nn` / `VIEW-nn` |
| `event.label` | Should read as a past-tense fact (`LR-Y-event-modeling-004`, warning) |
| `readModel.label` | Must not repeat the event (`LR-Y-event-modeling-005`, warning) |
| `emits`, `projects` | `true` (default) draws the link; `false` marks it unknown and draws the labelled gap |
| `focal` | At most one stage (`LR-Y-event-modeling-002`) |
| `note` | Optional footer line, ≤ 80 characters |

Do not use `nodes` or `edges`; links come from the stages (`LR-Y-event-modeling-003`).

## Budget

≤ 6 stages, one command, one event and one read model per stage, ≤ 12 links, at most two accent uses (the focal stage header and its event).

## Anti-patterns

- Commands and events in the same lane, or an event named as an instruction (*SubmitFinding*).
- Stage spacing presented as measured duration.
- A read model shown as proof of persistence, delivery or test coverage.
- A generic producer → broker → consumer flow renamed as event modeling.
- Silently connecting elements whose link the source does not state.

## draw.io notes

Each element is a node (`dd-role` = `command`, `event` or `read-model`; `dd-meta-stage`, `dd-meta-ref`, `dd-meta-order`). Links are real draw.io edges (`dd-kind=default`, labels `EMITS` / `PROJECTS`) routed straight down the column, so they follow the cards when moved. Stage headers (`dd-stage`, `dd-stage-order`), rules, lane labels, unknown-link labels (`dd-event-rel`) and the note are decoration. `ddraw lint` re-checks that every link joins command → event or event → read model within one stage (`LR-Y-event-modeling-006`).

Approximations vs the upstream HTML: lane labels sit in the left margin instead of above each lane; links carry their relation as a label (upstream leaves them unlabelled) so the role reads without colour; command blue is the theme's `link` colour.
