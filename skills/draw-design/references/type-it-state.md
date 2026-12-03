# IT current-state

**Use when** the story is the legacy landscape *before* a modernization: which systems sit in which phase or department, how data is handed between them (often by hand), and where it hurts.
**Don't use** for the target design (use `architecture` or `high-level`), for a step-by-step procedure (use `process`) or for a before/after comparison (use `architecture-delta`).

## Layout grammar

- **Zones** are the phases or departments (`Collection`, `Processing`, `Dissemination`): 2–4 labelled containers side by side (`LR`) or stacked (`TB`). Components are child cells of their zone, so moving a zone moves its systems.
- **Components** stack inside their zone in declaration order, all the same height so rows line up across zones. A component is a card: name, mono sublabel (`nightly · CSV`) and an optional second mono `note` line.
- **Roles**: `backend` (default, a system), `store` (a database or file store: grey fill), `external` (outside the organisation: dashed muted border).
- **Pain points**: up to two `focal` components (the bottleneck) take the accent; `style: "accent"` connectors are the painful hand-offs. Everything else stays ink and link blue.
- **Connectors** run between components, normally forward through the zones. `style`: `link` (default, data flow, blue), `neutral` (hand-off, ink), `accent` (pain point). `dashed: true` marks a manual or ad-hoc transfer. Labels are short uppercase formats (`CSV`, `EMAIL`).
- **Tints** (`olive`, `slate`, `ochre`, `rust`, `plum`) classify up to three groups of systems (owner, technology). Never on a focal component.
- **Footer** bars (≤ 3) are full-width strips under the zones for cross-cutting systems (identity, file shares) that touch everything and so carry no connectors.
- The legend is automatic: BOTTLENECK, SYSTEM, DATA STORE, EXTERNAL; DATA FLOW, PAIN POINT, HAND-OFF (only the ones in use).

## Spec block

```json
{
  "ddVersion": 1, "type": "it-state", "description": "Store exports land on a shared drive and are copied by hand into an on-prem database.",
  "title": "Retail reporting today", "size": "doc-wide",
  "itState": {
    "zones": [
      { "id": "collection", "label": "Collection", "components": [
        { "id": "pos", "label": "Point-of-Sale Exports", "sublabel": "nightly · CSV" },
        { "id": "supplier", "label": "Supplier Price Lists", "sublabel": "external · XLSX", "role": "external" } ] },
      { "id": "processing", "label": "Processing", "components": [
        { "id": "drive", "label": "Shared Drive", "sublabel": "no version control", "note": "department folders", "focal": true },
        { "id": "rdbms", "label": "On-prem RDBMS", "sublabel": "inventory · finance", "role": "store", "tint": "olive" } ] }
    ],
    "connectors": [
      { "from": "pos", "to": "drive", "label": "CSV" },
      { "from": "supplier", "to": "drive", "label": "XLSX", "dashed": true },
      { "from": "drive", "to": "rdbms", "label": "COPY", "style": "accent", "dashed": true }
    ],
    "footer": [{ "label": "Identity manager", "sublabel": "Active Directory · LDAP", "tint": "rust" }]
  }
}
```

| Field | Rule |
|---|---|
| `zones[]` | 2–4, label ≤ 14 characters, reading order |
| `zones[].components[]` | 1–5 per zone; `label` ≤ 28, `sublabel` / `note` ≤ 36; `role` backend / store / external; `icon` takes a vendor icon id |
| `focal` | ≤ 2 in the diagram (`LR-Y-it-state-001`) |
| `tint` | ≤ 3 distinct tints, never on a focal component (`LR-Y-it-state-002`) |
| `connectors[]` | ≤ 16; `label` ≤ 8, uppercase (`LR-Y-it-state-004` warns when missing). A connector that runs backwards must touch an `external` component and be `dashed` (`LR-Y-it-state-003`) |
| `footer[]` | ≤ 3 bars: `label`, `sublabel`, `tint` |
| `direction` | `LR` (default) or `TB` |

Do not use top-level `nodes`, `edges` or `zones` with this type (`LR-Y-it-state-005`).

## Budget

≤ 4 zones, ≤ 16 components, ≤ 16 connectors, ≤ 4 accent elements (2 focal components + 2 accent connectors). Over budget: one diagram per department, or move the cross-cutting systems into the footer.

## Anti-patterns

- Drawing the target state and calling it current state.
- Every connector accent: if everything hurts, nothing does.
- Zones as technology layers (`Database`, `App`) instead of phases or owners.
- Shared services wired to every component instead of a footer bar.
- Unlabelled connectors: the format or channel is the point of the diagram.
- Tints used as decoration rather than as a classification with a key.

## draw.io notes

Zones are containers (`dd-role=zone`) and components are their children. Footer bars are decoration cells (`dd-role=footer`) behind the diagram, not semantic nodes. Approximations against the upstream HTML: there are no generic icons yet, so `icon` only takes vendor ids (AWS, Google Cloud, Azure, Kubernetes) and other components show text only; zone labels sit inside the top-left corner instead of breaking the border; tints map to the theme's series colours rather than the upstream hex values; the legend swatch for EXTERNAL uses the standard external treatment, so it is not dashed; connector labels sit at the midpoint of the longest run, not next to the source.
