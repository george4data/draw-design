# Deployment

**Use when** the story is where software *runs*: which host, VM, pod or managed service, in which environment or network zone, at how many replicas, with which versioned artifacts.
**Don't use** when no placement decision is visible (no zone boundary, no replica count, no version that matters): that is the logical architecture with hostnames bolted on, so use `architecture` (`LR-Y-deployment-005` warns).

## Layout grammar

- **Zones** (environment or network boundaries: `edge`, `prod / eu-west-1`, `data`) sit side by side, left to right, all the same height: dashed 4,4 boxes with a faint fill and an uppercase eyebrow label inside the top-left corner.
- **Infrastructure nodes** stack inside their zone in declaration order. Each carries a type tag (`kind`: `POD`, `VM`, `MANAGED`, `CDN`, …) top-left and, when `replicas` > 1, a replica badge (`x3`) top-right. One node per service, never one per replica.
- **Artifact chips** are what is deployed on the node: 24px chips with the name left and the version right, stacked 8px apart. The node grows with its chip count.
- **Network paths** are orthogonal and labelled with protocol and port (`HTTPS:443`). Their colour is automatic: a path that crosses zones is link blue, a path inside one zone muted, an `async` (replication) path dashed.
- **Focal**: up to two accent elements, usually the single point of failure or the new piece (`focal: true` on a node) and its replication path (`focal: true` on a path; with `async: true` it stays dashed).
- Treatments: `backend` (default, infra node), `store` (standby, replica store), `external` (managed service, CDN).

## Spec block

```json
{
  "ddVersion": 1, "type": "deployment", "title": "Checkout in production",
  "description": "Cloudflare forwards HTTPS to the ingress pod; three app replicas call the RDS primary, which streams WAL to a standby.",
  "size": "doc-wide",
  "deployment": {
    "zones": [
      { "id": "edge", "label": "Edge", "nodes": [
        { "id": "cdn", "label": "Cloudflare", "kind": "CDN", "role": "external", "artifacts": [{ "name": "edge-cache", "version": "v1.2" }] } ] },
      { "id": "prod", "label": "prod / eu-west-1", "nodes": [
        { "id": "app", "label": "app", "kind": "POD", "replicas": 3, "artifacts": [
          { "name": "checkout-api", "version": "v2.4.1" }, { "name": "sidecar-otel", "version": "v0.9" } ] } ] },
      { "id": "data", "label": "Data", "nodes": [
        { "id": "rds-primary", "label": "rds-primary", "kind": "MANAGED", "focal": true, "artifacts": [{ "name": "postgres", "version": "16.2" }] },
        { "id": "rds-standby", "label": "rds-standby", "kind": "MANAGED", "role": "store", "artifacts": [{ "name": "postgres", "version": "16.2" }] } ] }
    ],
    "paths": [
      { "from": "cdn", "to": "app", "label": "HTTPS:443" },
      { "from": "app", "to": "rds-primary", "label": "TLS:5432" },
      { "from": "rds-primary", "to": "rds-standby", "label": "WAL STREAM", "async": true, "focal": true }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `zones[]` | 1–3 real boundaries, outermost reading order left to right (`LR-B005` above 3) |
| `zones[].nodes[].kind` | Type tag, ≤ 8 characters, shown uppercase |
| `zones[].nodes[].replicas` | Replica count; drawn as `xN` when > 1 |
| `zones[].nodes[].artifacts[]` | ≤ 4 per node, ≤ 9 in total (`LR-Y-deployment-003`); every chip needs a `version` (`LR-Y-deployment-001` warns) |
| `paths[]` | ≤ 8; `label` is protocol:port, ≤ 14 characters (`LR-Y-deployment-002` warns when missing) |

Do not use top-level `nodes`, `edges` or `zones` with this type (`LR-Y-deployment-006`). Nodes in one zone named `app-1`, `app-2` … warn with `LR-Y-deployment-004`: draw one node with `replicas`.

## Budget

≤ 3 zones, ≤ 6 nodes, ≤ 9 artifact chips, ≤ 8 paths, ≤ 2 accents. Over budget: one deployment diagram per environment.

## Anti-patterns

- The logical architecture with hostnames bolted on.
- Zones that are only visual grouping, not an environment or network boundary.
- Chips without versions; unlabelled paths.
- One node per replica instead of a replica badge.
- Vendor icon soup instead of named hosts.
- Two environments side by side without a boundary that separates them.

## draw.io notes

Chips, versions and replica badges are child cells of their node (`dd-role=artifact`, `artifact-version`, `replicas`), so they move with it. Zones are decoration cells (`dd-role=zone`, dashed); unlike architecture zones they are not containers, so moving a zone does not move its nodes: select the zone and its nodes together.
