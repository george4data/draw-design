# DP security matrix

**Use when** stakeholders need to audit *who can do what* across a data platform: platform components (object storage, query catalogs, notebooks, orchestrators, SSO) as rows, roles or AD groups as columns, one access level per intersection, and one critical access rule flagged.
**Don't use** for *who talks to what* (protocols, topology: dp-integration or architecture), for *how* access is granted (process or sequence), or for numeric values per cell (heatmap).

## Layout grammar

- Header row: a white corner cell (`Component` / `vs. AD group`, overridable with `corner`) and one **ink banner** per role with the role name (sans 600, white) and its AD-group code (mono, `ruleSolid`).
- Data rows (36px, 4px apart; taller on the presentation ramp): a white label cell with the component name left and an optional `hint` (mono, muted) right, then one value cell per role.
- Columns: component 208px and roles 148px when they fit; they shrink towards their measured need, then the gutters shrink 12 → 8px; beyond that, `LAYOUT-001`. Height grows with the component count; more than about 8 components need `doc-wide`, a print preset or `fit`.
- **Levels** (closed vocabulary) drive the styling; the printed text is free (`labels`, per-cell `value`):

| Level | Fill | Text |
|---|---|---|
| `full` | `ink @ 0.08` | ink, bold |
| `rw` | white (`nodeFill`) | ink |
| `read` | `muted @ 0.08` | muted |
| `none` | paper | soft |
| focal | `accent @ 0.08`, accent stroke 1.2 | accent, bold, optional `sub` line (mono 8px) |

  Non-focal cells share a hairline `ink @ 0.12` stroke.
- **No connectors.** The information is in the cells.
- Legend: one swatch per level actually used (labelled with the level's label), plus the focal key.

## Spec block

```json
{
  "ddVersion": 1, "type": "dp-security-matrix", "title": "Platform access by AD group",
  "description": "Access levels of five AD groups across five components; partners read only shared dashboards.",
  "dpSecurityMatrix": {
    "roles": [ { "name": "Data Engineer", "code": "GRP-DATA-ENG" }, { "name": "External Partner", "code": "GRP-PARTNER" } ],
    "components": [
      { "name": "Object storage", "hint": "S3", "access": ["rw", "none"] },
      { "name": "BI tool", "hint": "DASH", "access": ["rw", "read"] }
    ],
    "labels": { "full": "Admin", "rw": "Write", "read": "Read", "none": "None" },
    "cells": [ { "component": "BI tool", "role": "External Partner", "sub": "shared dashboards", "focal": true, "key": "Partner read boundary" } ]
  }
}
```

| Field | Rule |
|---|---|
| `roles[]` | 2–6 (`LR-Y-dp-security-matrix-002`); `name` ≤ 22, optional `code` ≤ 22; names unique (`-004`) |
| `components[]` | 2–14 (`-002`); `name` ≤ 30, optional `hint` ≤ 8; `access` = one level per role, in role order (`-003`) |
| `labels` | Display text per level; defaults `Full`, `R/W`, `Read`, `No access` |
| `cells[]` | Optional per-cell overrides by component and role name (`-005` if unknown or repeated): `value` (≤ 14), `sub` (≤ 24, second line), `focal` (at most one, `-001`), `key` (focal legend text) |
| `corner`, `note` | Corner cell title / sub; one note line in the legend |

Cell node ids are `<component>-<role>` slugged (`bi-tool-external-partner`; prefixed `c-` if they would start with a digit). Each carries `dd-meta-level`. Do not use `nodes` or `edges` (`-006`).

## Budget

2–6 roles × 2–14 components (≤ 84 cells), one focal cell.

## Anti-patterns

- More than one focal cell: focal marks *the* critical access rule.
- Connectors anywhere (`-012`).
- Free-form levels: use `value` for domain text (`SELECT`, `Login`), keep the level from the vocabulary.
- Using `none` for *unknown*: `none` means no access; document unknowns elsewhere.
- More than 6 roles or 14 components: split (human vs service accounts; storage vs compute).

## Checks

| Code | When |
|---|---|
| `LR-Y-dp-security-matrix-000` | No `dpSecurityMatrix` block |
| `-001` | More than one focal cell |
| `-002` | Too many roles or components |
| `-003` | A component's `access` length differs from the role count |
| `-004` | Role or component names collide after slugging |
| `-005` | A `cells` entry names an unknown role/component, or repeats one |
| `-006` | `nodes` / `edges` given |
| `-010` | Lint: a cell's fill does not match its `dd-meta-level` |
| `-011` | Lint: more than one accent cell |
| `-012` | Lint: a connector in the file |

## draw.io notes

Value cells are nodes whose label is the printed value (edit it in place); the focal `sub` line is an HTML second line in the theme's mono font. Banners, the corner cell and label cells are decoration. Approximations vs upstream: per-cell / per-row / per-role custom hex colours (upstream §4) are not supported, since every colour must be a theme role (LR-T001), so use the levels and the one accent; the focal fill is `accent @ 0.08` (upstream 0.07) and its stroke 1.2px (upstream 1.4); the role code is `ruleSolid` instead of white at 0.85 opacity; dark mode follows the theme, not upstream's §6 table.
