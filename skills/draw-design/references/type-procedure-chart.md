# Procedure chart

**Use when** an administrative procedure is the subject and the paperwork matters as much as the people: who handles a form, what happens to it at each step, where it waits, who checks it and where each copy ends up (a claim or approval routed between offices, a records workflow, a before/after methods study). The grammar follows the procedure chart of AFMAN 38-102 §11.3 and its Figure 11.4 symbols.
**Don't use** for decision logic with branches (flowchart — on a procedure chart a diamond is an *inspection*, never a decision), ownership of steps without the paperwork (swimlane), payload handoffs between systems (process, sequence) or front-stage vs backstage (service-blueprint).

Write the step narrative first (who does the work, where, what happens to each document), then chart it.

## Layout grammar

- **Rows are steps**, top to bottom, 72px apart, numbered `01`, `02`… in a mono gutter. Every activity of a step shares the row's centre line.
- **One personnel column**, leftmost and implicit: what people do, present tense ("Checks receipt against claim"), with the role printed in the meta line. Personnel symbols are operation, inspection and move only.
- **One element column per office** (`columns[]`). A document's symbols sit in the column of whoever holds it, past tense ("Claim verified"). Column bands alternate a faint ink tint.
- **One lane per artifact** in every column it visits, so its line can be followed across. Plain vertical flow lines (no arrowheads) join consecutive symbols of one line in one column.
- **Handoffs**: a document changes column only at a `move`; an arrowed orthogonal handoff runs down to the row boundary, across, and down into the next symbol, labelled `<ID> <from> → <to>` above the stroke. The sending row must have a personnel move.
- **Information take-off** (`>` on the line): an arrow from the take-off over the row to the receiving artifact's activity on the same or next step; the meta line prints `To <artifact>`.
- Meta lines print the activity ID, then processing time (`minutes`, as `15 min`, `1 h 30 min`, `1 d 32 min`) and distance (`distance`, moves only, `40 m`). The header prints procedure ID, charting date, analyst and `charted time` (the sum of every declared time, including `0 min`).
- Under the rows: an **artifact key** (ID, title, copies, source, disposition) and the **symbol key** (every symbol used, Figure 11.4 names, with "diamond = inspection, never a decision").
- **One focal** activity (usually the longest delay): accent symbol and accent meta line — two accent elements.
- Symbols: personnel 24px, paperwork 16px.

| Symbol | Shape | Track |
|---|---|---|
| `origination` | square | paperwork |
| `operation` | circle | both |
| `move` | down block arrow | both |
| `delay` | D shape | paperwork |
| `file` | inverted triangle | paperwork |
| `inspection` | diamond | both |
| `information-take-off` | `>` chevron | paperwork |
| `destroy` | X | paperwork |
| `gap` | hourglass | paperwork |
| `item-change` | two bars across the line | paperwork |

## Spec block

```json
{
  "ddVersion": 1, "type": "procedure-chart", "title": "Expense claim reimbursement",
  "description": "A claim moves requester → approver → finance; the day in the tray is the finding.",
  "size": "fit",
  "procedureChart": {
    "procedure": "exp-001", "charted": "2026-11-27", "analyst": "J. Doe",
    "columns": [ { "id": "requester", "label": "Requester" }, { "id": "approver", "label": "Approver" } ],
    "artifacts": [ { "id": "exp-001-a1", "title": "Expense claim form", "copies": 1, "source": "requester", "disposition": "file" } ],
    "steps": [
      { "personnel": { "id": "exp-001-01", "symbol": "operation", "text": "Completes claim", "role": "requester" },
        "paperwork": [ { "id": "exp-001-02", "symbol": "origination", "artifact": "exp-001-a1", "column": "requester", "text": "Claim created", "minutes": 15 } ] },
      { "personnel": { "id": "exp-001-03", "symbol": "move", "text": "Takes claim to approver", "role": "requester" },
        "paperwork": [ { "id": "exp-001-04", "symbol": "move", "artifact": "exp-001-a1", "column": "requester", "text": "Claim moved", "distance": 40, "handoff": "exp-h1" } ] },
      { "paperwork": [ { "id": "exp-001-05", "symbol": "delay", "artifact": "exp-001-a1", "column": "approver", "text": "Claim waited in tray", "minutes": 1440, "focal": true } ] },
      { "personnel": { "id": "exp-001-06", "symbol": "inspection", "text": "Checks and files claim", "role": "approver" },
        "paperwork": [ { "id": "exp-001-07", "symbol": "file", "artifact": "exp-001-a1", "column": "approver", "text": "Claim filed" } ] }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `procedure`, `charted`, `analyst` | Header fields; IDs are lowercase in the spec and printed upper-case |
| `columns[]` | 1–4 element columns (the personnel column is implicit) |
| `artifacts[]` | 1–3; `source` is a column, `disposition` is `file`, `destroy` or `move` |
| `steps[]` | 2–12; each has an optional `personnel` activity and up to 4 `paperwork` activities |
| `personnel.role` | The element column doing the work; on a step with paperwork it must hold some of it (`LR-Y-procedure-chart-006`) |
| `paperwork.handoff` | Optional handoff ID on a `move` (default `<procedure>-h<n>`) |
| `paperwork.target` | Required on (and only on) an information take-off (`-008`) |
| `focal` | One activity (`-001`) |

Checks: unknown columns, roles, artifacts (`-002`); a non-personnel symbol on the personnel track (`-003`); a column change without a move, or a handoff / distance on a non-move (`-004`, `-011`); a handoff without a personnel move on its step (`-005`); origination not first, not in the source column, a line continuing after destroy, or a disposition that differs from the last symbol (`-007`); a take-off target missing, not on this or the next step, or entering on top of an existing flow line (`-008`); two symbols of one artifact on one step (`-009`); free `nodes` / `edges` (`-010`). `decision` is not a symbol (schema error).

## Budget

≤ 12 steps, 1 personnel + ≤ 4 element columns, ≤ 3 artifacts, ≤ 24 activities, ≤ 6 handoffs, 2 accent elements (replaces the 9-node / 12-edge universal rows for this type). Charts are wide and tall: use `fit` or `print-a3-landscape`; a smaller preset fails with `LAYOUT-001`. Longer procedures split by phase.

## Anti-patterns

- A diamond used for a decision, or a legend that lists Decision beside Inspection.
- Personnel and paperwork symbols in one column; a second personnel column for a second person (record the role instead).
- A document that jumps columns without a move and a labelled handoff.
- A delay drawn as a long line instead of a delay symbol: idle time is the finding.
- Colour as the only difference between symbols; presenting an illustrative run as measured data.

## draw.io notes

Activities are nodes (`dd-role=personnel|paperwork`, `dd-meta-symbol`, `-column`, `-step`, `-artifact`) with comment and meta as child text cells; square, circle, diamond and D (`shape=delay`) are native shapes, the block arrow, inverted triangle, chevron, X, hourglass and bars are inline stencils (an inverted `triangle;direction=south` would rotate draw.io's connection points). Flow lines, handoffs and take-offs are real edges, so symbols can be moved and lines follow. Column bands carry `dd-proc-column` / `dd-proc-column-id`; handoff labels `dd-proc-label-for`; the key entries `dd-proc-legend`. Approximations vs upstream: paperwork symbols are 16px (upstream 20) and personnel 24px so every centre lands on the 4px grid; the `cross-over` symbol is not offered (draw.io's edge line jumps draw the hop); the illustrative trace is not supported; handoff corners use draw.io rounding rather than 8px quadratic elbows.
