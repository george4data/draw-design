# Database schema

**Use when** the physical schema is the point: real tables, SQL types, constraints, the indexes that matter, and foreign keys that connect one column to another. Migrations, a review of a real database, anything where a column type or the `ON DELETE` behaviour is the question.
**Don't use** for domain modelling (what an Order *is*): use `er`, where lines join boxes and carry cardinality. If the conversation is what happens when a row is deleted, use this.

## Layout grammar

- **Table box**: header band with `schema.table` (sans 600) and a rectangular `TABLE` tag; a hairline; then one fixed 24px row per column: name (sans) on the left, constraint chips `PK` `FK` `UQ` `NN` in a shared column, SQL type (mono, muted) right-aligned. Every second row has an `ink 0.02` band.
- **Overflow row**: `more: N` adds a `+ N more columns` line. Never drop columns silently.
- **Index compartment** (optional): a hairline, an `INDEXES` eyebrow, then the index names that matter to the story.
- **Foreign keys** leave the source column row and enter the referenced column row (row-height attach points, not the box centre), are routed orthogonally, and are labelled with the referential action (`ON DELETE RESTRICT`). Two keys on the same row and side fan ±8px around the row centre. `FK` chips are added to source columns automatically.
- Referenced (parent) tables are ranked first, left to right. Tables are then slid vertically so key rows line up and connectors run straight where they can, and the channels between columns are widened so the long action labels fit. Two tables in one column are joined by a C-shaped route on their quieter side. `place.rank` / `place.order` on a table steer the arrangement.
- **Schema groups**: tables whose name is in a schema other than `defaultSchema` (default `public`) are grouped in a zone labelled with the schema name.
- **Accent**: the one `ON DELETE CASCADE` key (line and label) and the header band of the table the delete cascades into (the referencing table). No cascade, no accent. With several cascades, mark the one the figure is about with `focal: true`.
- Direction is `LR` only.

## Spec block

```json
{
  "ddVersion": 1, "type": "db-schema", "title": "Orders schema",
  "description": "Order items cascade-delete with their order; orders restrict customer deletes.",
  "size": "doc-wide",
  "dbSchema": {
    "tables": [
      { "id": "customers", "name": "public.customers", "columns": [
        { "name": "id", "type": "uuid", "constraints": ["PK"] },
        { "name": "email", "type": "text", "constraints": ["UQ", "NN"] } ] },
      { "id": "orders", "name": "public.orders", "indexes": ["idx_orders_customer_id"], "columns": [
        { "name": "id", "type": "uuid", "constraints": ["PK"] },
        { "name": "customer_id", "type": "uuid", "constraints": ["NN"] } ] },
      { "id": "order-items", "name": "public.order_items", "more": 2, "columns": [
        { "name": "id", "type": "uuid", "constraints": ["PK"] },
        { "name": "order_id", "type": "uuid", "constraints": ["NN"] } ] }
    ],
    "foreignKeys": [
      { "from": "orders.customer_id", "to": "customers.id", "onDelete": "restrict" },
      { "from": "order-items.order_id", "to": "orders.id", "onDelete": "cascade" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `tables[].id` | Unique id (lowercase, hyphens), used in `foreignKeys` |
| `tables[].name` | Physical name `schema.table` (`LR-Y-db-schema-006` warns without a schema) |
| `tables[].columns[]` | `name`, `type` (required), `constraints` ⊆ `PK FK UQ NN`. At most 8 shown (`LR-Y-db-schema-001`) |
| `tables[].more` | Hidden column count, shown as the overflow row |
| `tables[].indexes` | Index names; at most 3 (`LR-Y-db-schema-007`) |
| `foreignKeys[].from` / `to` | `tableId.column`; both must be shown columns (`LR-Y-db-schema-002`) |
| `foreignKeys[].onDelete` | `cascade`, `restrict`, `set-null`, `set-default`, `no-action` (missing: `LR-Y-db-schema-003`) |
| `foreignKeys[].focal` | Picks the accented key when there are several cascades (`LR-Y-db-schema-005`) |
| `defaultSchema` | Schema drawn without a group (default `public`) |

Do not use `nodes`, `edges` or `zones` with this type (`LR-Y-db-schema-004`). Self-referencing keys (`employees.manager_id → employees.id`) are not drawn yet.

## Budget

At most 5 tables, 8 column rows shown per table, 6 foreign keys, 2 accent elements. Over budget: show the subsystem, not the database, and say so in the subtitle. Five full tables need `doc-wide` or `fit`; the build fails with `LAYOUT-001` rather than shrinking text.

## Checks

| Code | Rule |
|---|---|
| `LR-Y-db-schema-001` | More than 8 columns shown in a table (error) |
| `LR-Y-db-schema-002` | A foreign key names a missing table or column, or a column repeats (error) |
| `LR-Y-db-schema-003` | A foreign key without `onDelete` (warn) |
| `LR-Y-db-schema-004` | `nodes` / `edges` / `zones` given instead of the `dbSchema` block (error) |
| `LR-Y-db-schema-005` | Several cascades and no single `focal` one (error) |
| `LR-Y-db-schema-006` | Table name without `schema.` (warn) |
| `LR-Y-db-schema-007` | More than 3 indexes listed on a table (warn) |
| `LR-Y-db-schema-008` | Every column of a table carries two or more chips (warn: chip noise) |
| `LR-Y-db-schema-009` | (lint) A key attaches to the table header instead of a column row (warn) |

## Anti-patterns

- Every column of every table (a `\d+` dump): show the subsystem.
- Lines that join box to box instead of column to column: that is `er`.
- Missing SQL types; unlabelled keys; `NN` chips on every row; every index listed.
- Conceptual entity names mixed with physical table names.

## draw.io notes

Each table is a native `swimlane` container (`dd-role=backend`) whose children are the header tag, rows, chips and index lines (`dd-deco=1`), so a table moves as one. Foreign keys are connectors whose attach points are row-height port fractions (`exitY` / `entryY`), so they stay on the column row when the table moves; they are not attached to the row cells themselves (rows are decoration, not connectable). The schema group is a standard zone container (solid hairline rather than the reference's dashed outline). The cascade label colour is set on the edge (`fontColor`).
