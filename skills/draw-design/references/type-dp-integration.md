# DP integration

**Use when** the story is how a data platform connects: which sources plug in on the left, which consumers plug out on the right, which platform components the data passes through, and over which protocol each wire runs.
**Don't use** for the stack overview by phase (use `high-level`), for data lineage between datasets (use `data-flow`), for bronze/silver/gold refinement (use `medallion`) or for who-may-access-what (use `dp-security-matrix`).

## Layout grammar

- **Three columns**: sources (left), the platform zone (centre), consumers (right). Sources and consumers are compact cards stacked and centred on the platform; the platform zone fills the remaining width.
- **Platform rows** stack top to bottom inside the zone. A `bar` row is one full-width strip (an orchestrator, a catalogue); a `row` holds 1–4 components side by side.
- **Focal**: exactly two platform components carry the accent: the surfaces the integration is about (usually storage and the query engine).
- **Edge styles are topology, not choice**: a wire out of a bar is an orchestration *trigger* (dashed, unlabelled, dropped straight down); `style: "federated"` is a federated query (link blue, it reaches past ingestion); a wire touching a focal component is a *primary data path* (accent); every other wire is a plain data flow (ink).
- **Footer** components (identity, logging) span the full width under the platform. They are never wired: an AUTH line rises from the identity footer into the platform instead.
- Sources and consumers carry the `input` treatment, platform components `backend`, bars and footer `external`.
- The legend is automatic: FOCAL PLATFORM SURFACE, PLATFORM COMPONENT, SHARED SERVICE, SOURCE / CONSUMER; PRIMARY DATA PATH, DATA FLOW, FEDERATED QUERY, ORCHESTRATION TRIGGER.

## Spec block

```json
{
  "ddVersion": 1, "type": "dp-integration", "description": "CRM and ERP feed a platform of ingestion, storage and a federated query engine that serves BI.",
  "title": "Retail data platform", "size": "fit",
  "dpIntegration": {
    "label": "Data platform",
    "sources": [
      { "id": "crm", "label": "CRM", "sublabel": "customer records" },
      { "id": "erp", "label": "ERP database", "sublabel": "SQL · MariaDB" } ],
    "rows": [
      { "kind": "bar", "id": "orchestrator", "label": "Orchestrator", "sublabel": "schedules · retries", "tag": "DAG" },
      { "kind": "row", "nodes": [
        { "id": "ingest", "label": "Ingestion", "sublabel": "flow-based ETL", "tag": "INGEST" },
        { "id": "storage", "label": "Object storage", "sublabel": "versioned objects", "tag": "STORE", "focal": true },
        { "id": "query", "label": "Query engine", "sublabel": "federated SQL", "tag": "SQL", "focal": true } ] } ],
    "consumers": [{ "id": "bi", "label": "BI tool", "sublabel": "dashboards · reports" }],
    "footer": [{ "id": "idp", "label": "Identity provider", "sublabel": "SSO · service identities", "tint": "rust" }],
    "flows": [
      { "from": "crm", "to": "ingest", "label": "REST" },
      { "from": "erp", "to": "query", "label": "FEDERATE", "style": "federated" },
      { "from": "ingest", "to": "storage", "label": "WRITE" },
      { "from": "storage", "to": "query", "label": "READ" },
      { "from": "orchestrator", "to": "ingest" },
      { "from": "query", "to": "bi", "label": "JDBC" } ]
  }
}
```

| Field | Rule |
|---|---|
| `label` | Platform zone label |
| `sources[]`, `consumers[]` | 1–6 and ≤ 6 cards: `id`, `label` ≤ 24, `sublabel` ≤ 32, optional `tag`, `tint`, `icon` |
| `rows[]` | 1–4. `{"kind": "bar", "id", "label" ≤ 32, "sublabel" ≤ 48, "tag"}` or `{"kind": "row", "nodes": [1–4 components]}`; at least one `row` (`LR-Y-dp-integration-009`) |
| `focal` | Exactly two, both platform components (`LR-Y-dp-integration-001`) |
| `footer[]` | ≤ 3 full-width shared services; never a flow endpoint (`LR-Y-dp-integration-002`) |
| `flows[]` | 1–20; `label` ≤ 10, uppercase protocol (`LR-Y-dp-integration-003` warns when missing; a labelled trigger warns with `-004`). `style: "federated"` is the only override |
| Topology | Sources → platform → consumers; a source wired straight to a consumer, or a wire running backwards, is `LR-Y-dp-integration-007` |
| `tint` | ≤ 2 distinct tints, not on focal components (`LR-Y-dp-integration-006`) |

Do not use top-level `nodes`, `edges` or `zones` with this type (`LR-Y-dp-integration-005`). Fewer than 8 parts warns with `-008`: the story is probably simpler than an integration map.

## Budget

≤ 20 nodes, ≤ 20 flows. Accent ≤ 12 by exception: primary data paths are accent by rule, so a platform with four consumers spends most of it. Over budget: split sources by domain, one diagram each.

## Anti-patterns

- Sources wired directly to consumers, bypassing the platform.
- Identity or logging wired to every component instead of a footer.
- More than two focal surfaces: pick the two the reader must remember.
- Labels on orchestration triggers (the dash already says "schedules").
- Protocol labels that are sentences.
- A platform with one component: use `architecture`.

## draw.io notes

The platform is a zone container; sources, consumers and footer are top-level nodes. AUTH lines are decoration polylines (`dd-role=auth-line`) with text cells, not connectors, so they do not follow when the footer moves. Primary paths and fan-outs are pre-routed by the type (staggered trunks, straight trigger drops, an elbow under the screen for federated wires) and the rest by the orthogonal router. Approximations against the upstream HTML: no generic icons (tags carry the role; `icon` takes vendor ids); tints map to theme series colours; the legend uses the standard `input` swatch for SOURCE / CONSUMER; edge labels sit on the longest run rather than at the connector start.
