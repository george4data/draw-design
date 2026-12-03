# UML class

**Use when** the static structure of an object model is the point: classes, what they own, what they extend or implement, what they merely depend on. The distinguishing content is the operations compartment and the typed relationship vocabulary (the arrowheads carry meaning).
**Don't use** when there is no inheritance and no operations (that is `er`), or for the other UML diagrams: sequence → `sequence`, state machine → `state`, component / deployment → `architecture`, activity → `swimlane` or `flowchart`.

## Layout grammar

- Each class is one box divided by hairlines into up to three compartments, each as tall as its content:
  1. **Name**, centred, sans 600. An interface or enumeration carries a `«interface»` / `«enumeration»` line above the name; an abstract class sets the name in italic.
  2. **Attributes**, one per line, left-aligned, mono: `- id: String` (`+` public, `-` private, `#` protected).
  3. **Operations**, one per line: `+ charge(order: Order): Receipt`.
  An empty compartment is omitted. At most 5 members per compartment; the rest becomes a `…` line.
- Relationship vocabulary (marker at the target / owner end):

  | Kind | Line | Ending |
  |---|---|---|
  | `inheritance` | solid | hollow triangle at the parent (`to`) |
  | `realization` | dashed 5 4 | hollow triangle at the interface (`to`) |
  | `composition` | solid | filled diamond at the whole (`from`) |
  | `aggregation` | solid | hollow diamond at the whole (`from`) |
  | `association` | solid | open arrowhead at `to`; multiplicity at both ends |
  | `dependency` | dashed 4 3 | open arrowhead at `to` |

- Multiplicities (`1`, `0..*`, `1..*`) are written beside the line next to each box.
- Accent: one focal class (the type being implemented or extended): accent tint and stroke. Its inbound inheritance / realization lines turn accent too and count as one group, so the focal class plus its generalizations are the two accent elements.
- Placement is the layered engine, `TB` by default: parents and interfaces above their subclasses, wholes above their parts. `place.rank` / `place.order` override it.
- The legend always shows all six relation kinds, used or not: it is the type's grammar reference.

## Spec block

```json
{
  "ddVersion": 1, "type": "uml-class", "title": "Payment object model",
  "description": "PaymentService depends on the PaymentMethod interface, which Card realizes.",
  "size": "doc-wide",
  "umlClass": {
    "classes": [
      { "id": "service", "name": "PaymentService", "operations": ["+ charge(order: Order): Receipt"] },
      { "id": "method", "name": "PaymentMethod", "stereotype": "interface", "focal": true,
        "operations": ["+ authorize(amount: Money): AuthResult"] },
      { "id": "card", "name": "Card", "attributes": ["- number: String"] },
      { "id": "order", "name": "Order", "attributes": ["- id: String"] },
      { "id": "line", "name": "OrderLine", "attributes": ["- sku: String"] }
    ],
    "relations": [
      { "from": "service", "to": "method", "kind": "dependency", "label": "uses" },
      { "from": "card", "to": "method", "kind": "realization" },
      { "from": "order", "to": "line", "kind": "composition", "multiplicity": "1:1..*" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `classes[].id` / `name` | Unique id; name ≤ 32 characters |
| `classes[].stereotype` | `interface`, `enumeration` (guillemet line) or `abstract` (italic name) |
| `classes[].attributes` / `operations` | Strings ≤ 48 characters, ≤ 5 shown per compartment (`LR-Y-uml-class-001`) |
| `classes[].focal` | At most one (`LR-Y-uml-class-005`) |
| `relations[].kind` | One of the six kinds above (required) |
| `relations[].multiplicity` | `from:to`, e.g. `0..*:1`; either side may be empty (`:1..*`) |
| `relations[].label` | ≤ 14 characters, shown uppercase |

Do not use `nodes` / `edges` with this type (`LR-Y-uml-class-007`).

## Budget

At most 7 classes, 8 relationships, 5 members per compartment, 2 accent elements. Seven is the ceiling, not the target: 4–5 classes is the normal size. Over budget: split by package.

## Checks

| Code | Rule |
|---|---|
| `LR-Y-uml-class-001` | More than 5 members in a compartment (warn; the overflow shows as `…`) |
| `LR-Y-uml-class-002` | An association without multiplicity at both ends (warn) |
| `LR-Y-uml-class-003` | A getter / setter listed as an operation (warn) |
| `LR-Y-uml-class-004` | No operations and no inheritance: use `er` (warn) |
| `LR-Y-uml-class-005` | More than one focal class (error) |
| `LR-Y-uml-class-006` | `inheritance` into an interface, or `realization` into a non-interface (warn) |
| `LR-Y-uml-class-007` | `nodes` / `edges` given instead of the `umlClass` block (error) |

## Anti-patterns

- Getters and setters as operations; every attribute and method dumped in. A class diagram is an argument, not a header file.
- Composition and aggregation used interchangeably: the filled diamond means the part dies with the whole.
- Associations without multiplicity.
- Stereotype guillemets on everything, not just interfaces and enumerations.
- Boxes padded to equal height.

## draw.io notes

Each class is a native `swimlane` container (`dd-role=backend`): the name compartment is the swimlane title, members and compartment hairlines are child cells (`dd-deco=1`). Relationship lines are connectors whose arrowheads are plain style keys (`endArrow=block;endFill=0`, `startArrow=diamondThin;startFill=1`, `endArrow=open`, `dashed=1`), editable in the Format panel. Multiplicity labels are free text cells placed at build time; move them if you re-route a line by hand. The legend's relation glyphs are small shapes (triangle, rhombus, a rotated partial rectangle for the open arrowhead), not connectors.
