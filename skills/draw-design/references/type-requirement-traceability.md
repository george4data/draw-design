# Requirement traceability

**Use when** the reader needs to see, for up to six requirements, where each one comes from (source), what satisfies it (a design element) and what verifies it (a test or inspection), and above all **which link is missing**. The IDs and relationships must come from supplied sources; an illustrative trace must say so in `note`.
**Don't use** for a package or service dependency graph (dependency), for values in a cross-tab (heatmap), for type structure (uml-class), or for a many-to-many trace of dozens of rows (a table, or an overview plus detail traces).

## Layout grammar

- Four fixed columns, left to right: **Source**, **Requirement**, **Satisfied by**, **Verified by**. The headings (mono 9px, tracked, uppercase) state the relationship direction; a solid rule sits under them. No arrows between cells.
- One row per requirement, in source order. Each cell prints its element ID (mono 9px bold), its name (sans 12px 600) and the relationship as an eyebrow (`SOURCE`, `DERIVED FROM SRC-01`, `SATISFIES`, `VERIFIES`).
- **Roomy tier** (64px cells, 12px apart, three lines) when it fits; otherwise the **compact tier** (48px, 8px apart) puts the relationship on the ID line, right-aligned. Six rows fit `doc-inline` in the compact tier. If even compact rows do not fit: `LAYOUT-001` (never smaller text).
- Column widths come from the longest ID, name and eyebrow in each column (+24px); spare width is shared evenly.
- Linked design and test cells have a `link` stroke and a `link` ID. Source and requirement cells have a neutral `ruleSolid` stroke.
- **An absent link is drawn**, never left blank: a gap cell printing `OPEN GAP`, `No linked element` / `No verification linked` and `NOT SATISFIED` / `NO VERIFICATION`, with a dashed neutral stroke.
- **One focal row at most.** Its gap cells take the accent (stroke, ID and eyebrow); a focal row without a gap accents its requirement cell. The text always names the condition, so colour is never the only signal.
- Legend: `Linked element`, `No linked element` (dashed), `Open gap` / `Focal requirement` (accent), each only when used; `note` sits right-aligned on the strip.

## Spec block

```json
{
  "ddVersion": 1, "type": "requirement-traceability", "title": "Account access: every requirement traced",
  "description": "Four account-access requirements traced to design and test; REQ-04 has no verification yet.",
  "requirementTraceability": {
    "rows": [
      { "source": { "id": "SRC-01", "label": "Review brief §1" },
        "requirement": { "id": "REQ-01", "label": "Retain decision source" },
        "satisfiedBy": { "id": "DES-01", "label": "Decision record" },
        "verifiedBy": { "id": "TST-01", "label": "Source link check" } },
      { "source": { "id": "SRC-03", "label": "Review brief §3" },
        "requirement": { "id": "REQ-04", "label": "Export trace IDs" },
        "satisfiedBy": { "id": "DES-04", "label": "Trace export" },
        "focal": true }
    ],
    "note": "Illustrative trace · one open verification gap"
  }
}
```

| Field | Rule |
|---|---|
| `rows[]` | 1–6 rows (`LR-Y-requirement-traceability-002`); requirement ids unique (`-003`) |
| `source`, `requirement` | Required. `id` ≤ 16 characters (`SRC-01`, `REQ-1.2`), `label` ≤ 28 / 32 characters |
| `satisfiedBy`, `verifiedBy` | Optional. **Omit** the key when the relationship is absent in the input; the cell becomes an explicit gap. Never invent a link |
| `focal` | At most one row (`-001`) |
| `note` | Where the trace comes from, or that it is illustrative (`-005` warns when missing) |

Node ids derive from the slugged requirement id: `req-04` (requirement), `req-04-source`, `req-04-satisfied`, `req-04-verified`. Callouts target them (e.g. the gap). Every cell carries `dd-meta-trace-row`, `-kind` (source / requirement / design / test), `-rel` (source / derives / satisfies / verifies), and `-id` or `-missing="true"`. Do not use `nodes` or `edges` (`-004`).

## Budget

≤ 6 requirement rows (24 cells), one primary design and one primary verification link per row, ≤ 1 focal row (≤ 2 accent cells when both links are missing).

## Anti-patterns

- Anonymous boxes or untyped lines; a design-to-test arrow presented as proof that a test verifies the requirement.
- A green or blank cell hiding a missing test ID or source reference.
- Repeating one test across requirements without checking it verifies each (`-006`, info).
- Treating an illustrative specimen as evidence of a real system's compliance.

## Checks

| Code | When |
|---|---|
| `LR-Y-requirement-traceability-000` | No `requirementTraceability` block |
| `-001` | More than one focal row |
| `-002` | More than 6 rows |
| `-003` | Duplicate requirement id |
| `-004` | `nodes` / `edges` given |
| `-005` | No `note` (warn) |
| `-006` | One test id verifies several requirements (info) |
| `-010` | Lint: a trace row lacks one of source / requirement / design / test cells (a gap cell was deleted) |
| `-011` | Lint: a cell's printed id disagrees with `dd-meta-trace-id`, or a gap carries an id |

## draw.io notes

Every cell is a rounded rectangle node with three child text cells (ID, name, relationship), so a cell moves as one piece. The trace contract (upstream's `data-trace-*` attributes) lives in `dd-meta-trace-*` attributes; `ddraw lint` re-reads them. Approximations vs upstream: headings and IDs use the house mono eyebrow instead of upstream's sans caps; the closing "illustrative" line is the legend note rather than a separate footer rule; the compact tier is a ddraw addition so six rows fit `doc-inline`.
