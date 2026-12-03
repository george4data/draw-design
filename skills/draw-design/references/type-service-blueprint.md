# Service blueprint

**Use when** a service runs across 4–6 stages and the reader must see what the customer does and sees versus the work that stays hidden: the **line of visibility** is the claim. Typical: a payment retry that is really a dunning job, a support ticket that is really a queue and a fraud check.
**Don't use** when feelings across stages are the story (journey), handoffs between owners are the claim and need arrows (swimlane), columns are states not stages (kanban), rows are releases (story map), or there is no frontstage/backstage split to name.

## Layout grammar

- Stages are equal columns, left to right in narrative order (208px max with 16px gutters; narrower on smaller presets, never below 120px). Each column has a `STAGE n` mono eyebrow over the stage name (sans 600), centred.
- Layers are rows, top to bottom, labelled in a 96px left margin (mono 8px tracked, right-aligned, never rotated):

| Layer | Required | Height | Look |
|---|---|---|---|
| `evidence` (physical evidence) | optional | 40 | white fill, ink stroke |
| `customer` | yes | 56 | white fill, ink stroke |
| line of interaction | | 16 gap | 1px `rule` hairline |
| `frontstage` | yes | 56 | white fill, ink stroke |
| **line of visibility** | | 16 gap | **2px ink at 55%**, the heaviest line on the page |
| `backstage` | yes | 56 | ink 5% fill, muted stroke (hidden work) |
| line of internal interaction | | 16 gap | 1px `rule` hairline |
| `support` | optional | 40 | ink 5% fill, muted stroke |

- One action per stage per layer, one short line; an optional mono `detail` line for a system or wait (`dunning-job · 4h`). Empty cells say so: write `—` or `Not applicable` (drawn muted).
- At most one `focal` cell: the failure, wait or handoff the figure exists to show, usually on or below the line. Accent 10% fill, accent stroke, accent name.
- No arrows: stage order is the sequence; waits and systems are cell text.
- Legend (bottom strip): line of visibility, visible action, backstage / support, focal cell.
- If a stage name or cell does not fit its column, the build fails with `LAYOUT-001`: use `doc-wide` or `fit`, or shorten the text. Text never shrinks.

## Spec block

```json
{
  "ddVersion": 1, "type": "service-blueprint", "size": "doc-wide",
  "title": "Trial to paid: what the customer never sees",
  "description": "The customer just retries a payment; below the line the dunning job times out.",
  "serviceBlueprint": {
    "stages": [
      { "id": "signup", "label": "Sign up", "evidence": "Welcome email", "customer": "Create account",
        "frontstage": "Welcome screen", "backstage": "CRM write", "support": "Email service" },
      { "id": "limit", "label": "Hit the limit", "evidence": "Paywall", "customer": "Retry payment",
        "frontstage": "Pay modal", "support": "Card processor",
        "backstage": { "id": "dunning", "label": "dunning-job timeout", "detail": "dunning-job · 4h", "focal": true } },
      { "id": "upgrade", "label": "Upgrade", "evidence": "Checkout form", "customer": "Pick plan",
        "frontstage": "Checkout", "backstage": "Tax calc", "support": "—" },
      { "id": "invoice", "label": "First invoice", "evidence": "PDF invoice", "customer": "Read bill",
        "frontstage": "Receipt", "backstage": "Ledger", "support": "General ledger" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `stages[]` | 4–6 stages (`LR-Y-service-blueprint-005` above 6) |
| `stages[].label` | ≤ 24 characters |
| `customer`, `frontstage`, `backstage` | Required in every stage (`LR-Y-service-blueprint-001`); `—` when empty |
| `evidence`, `support` | Optional layers: in every stage or in none (`LR-Y-service-blueprint-002`) |
| cell | A string (≤ 28 characters) or `{ id?, label, detail?, focal? }`. Node id defaults to `<stage>-<layer>`; callouts may target it |
| `focal` | At most one cell (`LR-Y-service-blueprint-003`), never an empty one (`-006`) |

Do not use `nodes` or `edges`: a blueprint has no arrows (`LR-Y-service-blueprint-004`).

## Budget

4–6 stages, 3–5 layers, one action per cell (≤ 2 lines), at most one focal cell.

## Anti-patterns

- No visibility line, or a line in the wrong gap. Without it this is a table of rows.
- A sentiment curve on a blueprint: that is a journey; split the figures.
- Arrows crossing layers: that is a swimlane.
- Accent on every failing cell. One focal cell; the rest of the grid is census.
- Required layers with silent gaps. Write `—`.
- Vertical layer labels. Horizontal only, in the left margin.

## draw.io notes

Every cell is a node (`dd-role` = its layer, `dd-meta-stage`, `dd-meta-layer`), so the census is machine-readable and cells move individually. Stage headers (`dd-stage`), layer labels and the three lines (`dd-role` = `interaction`, `visibility`, `internal-interaction`) are decoration (`dd-deco=1`). `ddraw lint` re-checks the focal count and that the visibility line sits between the frontstage and backstage rows (`LR-Y-service-blueprint-007`).

Approximations vs the upstream HTML: layer heights are 56/40px instead of 64/48px so five layers and a legend fit a 1280×720 page; the legend adds a *visible action* key because the lint legend rule needs every node treatment named. The legend is drawn by the type as decoration cells, not by the page legend.
