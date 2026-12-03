# High-level

**Use when** the story is an end-to-end data stack at a glance: a phase banner (sources → ingestion → storage → analysis → visualization), the components that implement each phase inside one cluster, the orchestrator that drives them and the services that cut across everything.
**Don't use** when the wires and protocols are the point (use `dp-integration`), for deployment detail such as replicas and versions (use `deployment`), or for a generic service architecture without phases (use `architecture`).

## Layout grammar

- **Phase banner**: 2–6 chevrons across the top, one per phase, alternating dark and slightly lighter ink (a `tint` recolours one). A phase is one or two columns wide (`columns`).
- **Sources zone** (dashed, label top centre) sits under the first phase when `sources` are given; sources are external cards stacked and centred.
- **Cluster** (solid border, label bottom-left: `Kubernetes`, `AWS account`) holds everything else. The optional **bar** across its top is the orchestrator; its triggers drop straight down into the components (dashed, unlabelled).
- **Components** sit centred under their phase's chevron, stacked top to bottom in declaration order. Exactly one is `focal` (the hub, usually the lake).
- **Crosscuts** (≤ 3, identity, monitoring) are full-width strips under the cluster. They take no connections.
- **Concern strip**: a vertical chevron per cross-cutting concern on the right edge, one per bar or crosscut, in the same order.
- **Connection styles**: out of the bar → trigger (dashed); `style: "query"` → read-back (muted, unlabelled), even into the focal hub; touching the focal component → primary data path (accent); otherwise a data flow (ink).
- The legend is automatic: FOCAL COMPONENT, CLUSTER COMPONENT, EXTERNAL SOURCE, CROSS-CUTTING SERVICE; PRIMARY DATA PATH, DATA FLOW, QUERY / READ-BACK, ORCHESTRATION TRIGGER.

## Spec block

```json
{
  "ddVersion": 1, "type": "high-level", "description": "Web forms feed NiFi into a MinIO lake on Kubernetes; Trino and notebooks read it; Airflow orchestrates.",
  "title": "Statistics data stack", "size": "doc-wide",
  "highLevel": {
    "phases": [{ "label": "Data sources" }, { "label": "Ingestion" }, { "label": "Storage" }, { "label": "Analysis" }],
    "concerns": [{ "label": "Orchestration" }, { "label": "Security", "tint": "rust" }],
    "sources": [{ "id": "web", "label": "Web forms", "sublabel": "census · survey", "tag": "EXT" }],
    "cluster": "Kubernetes",
    "bar": { "id": "airflow", "label": "Orchestration / workflow automation", "sublabel": "Apache Airflow" },
    "nodes": [
      { "id": "nifi", "label": "Apache NiFi", "sublabel": "collect · route", "phase": "Ingestion", "tag": "COLL" },
      { "id": "trino", "label": "Trino", "sublabel": "SQL · virtualization", "phase": "Storage", "tag": "VIRT" },
      { "id": "minio", "label": "MinIO / S3", "sublabel": "object store", "phase": "Storage", "tag": "STORE", "focal": true },
      { "id": "notebooks", "label": "Data modeling", "sublabel": "notebooks · Python", "phase": "Analysis" } ],
    "crosscuts": [{ "id": "identity", "label": "Identity manager", "sublabel": "Keycloak · LDAP · OIDC", "tint": "rust" }],
    "connections": [
      { "from": "web", "to": "nifi", "label": "HTTPS" },
      { "from": "nifi", "to": "minio", "label": "WRITE" },
      { "from": "trino", "to": "minio", "style": "query" },
      { "from": "minio", "to": "notebooks", "label": "READ" },
      { "from": "airflow", "to": "nifi" } ]
  }
}
```

| Field | Rule |
|---|---|
| `phases[]` | 2–6; `label` ≤ 28, `columns` 1–2, optional `tint` |
| `sources[]` | ≤ 4 external cards under the first phase; never tinted, never a connection target |
| `nodes[]` | 1–10; `phase` must name a phase, and not the first one when sources exist (`LR-Y-high-level-003`) |
| `focal` | Exactly one node (`LR-Y-high-level-001`: two is an error, none warns) |
| `bar` | Optional orchestrator; `label` ≤ 40, `sublabel` ≤ 48; never a connection target |
| `crosscuts[]` | ≤ 3; never wired (`LR-Y-high-level-004`) |
| `concerns[]` | ≤ 4 strip labels, one per bar plus crosscut (`LR-Y-high-level-005`) |
| `connections[]` | ≤ 14; `label` ≤ 10 (dropped on triggers and queries); `style: "query"` is the only override. A non-focal component fanning out to more than three warns (`-006`) |
| `tint` | ≤ 2 distinct tints (`LR-Y-high-level-002`) |

Do not use top-level `nodes`, `edges` or `zones` with this type (`LR-Y-high-level-007`).

## Budget

≤ 14 nodes (sources, bar, components and crosscuts together), ≤ 14 connections, ≤ 4 accent. Over budget: drop the sources into one card, or split ingestion and consumption into two diagrams.

## Anti-patterns

- A component per microservice: this is the stack, one card per product.
- Wiring the identity service to everything instead of a crosscut and a concern chevron.
- Two hubs: if two things are focal, use `dp-integration`.
- Phases that are teams rather than steps of the data's journey.
- Labels on orchestration triggers or read-backs.

## draw.io notes

Chevrons use draw.io's native `step` shape (`dd-role=phase` and `concern`), so the first chevron has a notch and the last a point, where the upstream banner has flat ends; band 2 is approximated as ink at 85%. The sources zone and cluster are zone containers. Crosscuts and the bar are semantic nodes with the store treatment. Approximations against the upstream HTML: no generic icons (tags carry the role; `icon` takes vendor ids); tints map to theme series colours; source wires are fanned into the first component with staggered trunks, and a short source label can sit close to the dashed sources-zone border.
