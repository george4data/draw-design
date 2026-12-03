# ER / data model

**Use when** the story is entities and the cardinality between them: a conceptual or logical data model, API resource relationships, a domain model.
**Don't use** for the physical schema (real tables, SQL types, constraints, column-to-column foreign keys): use `db-schema`. When operations or inheritance are the point, use `uml-class`.

## Layout grammar

- Each entity is one box: a header band with the `ENTITY` eyebrow and the name, then one row per field. The field name is on the left, its type on the right (both mono, sublabel size). A primary key is prefixed `#`, a foreign key `→`.
- Boxes keep their natural height: an entity with three fields is shorter than one with seven.
- Relationships are lines between boxes with crow's-foot ends, and the cardinality written beside the line next to each box (`1`, `N`, `0..1`, `1..N`). An optional relationship label (`writes`, `belongs to`) sits on the line in uppercase.
- One entity may be the aggregate root (`root: true`): accent header, tint and stroke, eyebrow `ENTITY · AGGREGATE ROOT`. Nothing else is accent.
- Join entities (`join: true`) are dashed and grey, eyebrow `JOIN`.
- Placement is the layered engine, `LR` by default (`TB` allowed): put the `from` side of a relationship on the "one" side so the model reads left to right. `place.rank` / `place.order` on an entity override the engine.
- The legend shows the box kinds used, `#`, `→` and the cardinality notation.

## Spec block

```json
{
  "ddVersion": 1, "type": "er", "title": "Publishing data model",
  "description": "Authors write articles; articles are tagged through a join entity.",
  "size": "doc-wide",
  "er": {
    "entities": [
      { "id": "author", "name": "Author", "fields": [
        { "name": "id", "type": "uuid", "key": "pk" }, { "name": "handle", "type": "text" } ] },
      { "id": "article", "name": "Article", "root": true, "fields": [
        { "name": "id", "type": "uuid", "key": "pk" }, { "name": "author_id", "type": "uuid", "key": "fk" } ] },
      { "id": "article-tag", "name": "ArticleTag", "join": true, "fields": [
        { "name": "article_id", "type": "uuid", "key": "fk" } ] }
    ],
    "relations": [
      { "from": "author", "to": "article", "label": "writes", "cardinality": "1:N" },
      { "from": "article", "to": "article-tag", "cardinality": "1:N" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `entities[].id` | Unique id (lowercase, hyphens); relations and callouts use it |
| `entities[].name` | ≤ 32 characters |
| `entities[].fields[]` | `name`, optional `type` (free text, e.g. `text · unique`), optional `key`: `pk`, `fk` or `pk+fk`. At most 10 (`LR-Y-er-005`), unique names (`LR-Y-er-006`) |
| `entities[].root` | The one aggregate root (`LR-Y-er-001`) |
| `entities[].join` | A join / association entity: dashed, no primary key needed |
| `relations[].cardinality` | `from:to`, each end one of `1`, `0..1`, `N` (`M`, `*`), `0..N` (`0..*`), `1..N` (`1..*`). Default `1:N` |
| `relations[].label` | ≤ 14 characters, shown uppercase |
| `relations[].showCardinality` | `false` hides the written cardinality (the crow's feet stay) |

Do not use `nodes`, `edges` or `zones` with this type (`LR-Y-er-004`).

## Budget

At most 8 entities, 10 relationships, 1 accent (the aggregate root). Over budget: lay out by cluster and split into one diagram per aggregate.

## Checks

| Code | Rule |
|---|---|
| `LR-Y-er-001` | More than one aggregate root (error) |
| `LR-Y-er-002` | An entity (not a join) without a `pk` field (warn) |
| `LR-Y-er-003` | Cardinality mixes `N` and `*` notation (warn) |
| `LR-Y-er-004` | `nodes` / `edges` given instead of the `er` block (error) |
| `LR-Y-er-005` | More than 10 fields on one entity (warn) |
| `LR-Y-er-006` | A field name repeated in one entity (error) |
| `LR-Y-er-007` | An entity has a foreign key but no relationship line (warn) |

## Anti-patterns

- An arrow for every foreign key in a model with dozens of tables: lay out by cluster, show one aggregate.
- Inconsistent cardinality notation between the ends of one relationship.
- Boxes padded to equal height.
- Physical detail (indexes, `ON DELETE`, every column): that is `db-schema`.

## draw.io notes

Each entity is a native `swimlane` container (`dd-role=backend`): the header is the swimlane title, the field rows are child text cells (`dd-deco=1`), so moving the entity moves its fields. Relationship lines are ordinary connectors with `startArrow` / `endArrow` = `ERmandOne`, `ERzeroToOne`, `ERmany`, `ERzeroToMany`, `ERoneToMany`; changing the crow's foot in draw.io's Format panel works as usual. The written cardinality labels are free text cells placed at build time: if you re-route a line by hand, move them too (or set `showCardinality: false` and rely on the crow's feet).
