# Axonometric plan

**Use when** one floor or one site is seen from above at an angle, with what stands on it: an office floor with rooms and furniture, a campus with buildings and roads, a warehouse with racks and zones, a store layout. The reader needs rooms or buildings in relation to each other in a single view.
**Don't use** for the parts of one object pulled apart (`exploded`), containment without geography (`nested`), where software runs (`deployment`), or a list of rooms and capacities (a table).

## Layout grammar

- **Projection:** the same 2:1 dimetric as `exploded`, `iso(x, y, z) = (ox + s·(x − y), oy + s·((x + y)/2 − z))`, from one function.
- **Plate:** one floor slab (`kind: "floor"`, 6 units, square corners) or one site (`"site"`, 8 units, corner radius 8), `size: [w, d]` in model units. Everything stands on it and nothing extends past its edge.
- **Walls:** `[x0, y0, x1, y1]` rects 6 units thick, cut at desk height (22 units) so no wall hides a room. Doors are gaps. Walls meet without overlapping: run one through a junction and stop the other at its face.
- **Boxes:** `furniture` (default height 10; a top inset rim when both sides are ≥ 16), `rack` (42; a shelf line every 14 units, an upright every 30), `tree` (a canopy cylinder on an 8-unit trunk, canopy top `ruleSolid`), `building` (40; tagged on its roof). Heights are to scale with each other; footprints never overlap.
- **Flat marks:** `road` (`ink 0.10` with a dashed `ink 0.25` centre line), `path` and `tint` (`ink 0.05`) on the plate's top face, no thickness.
- **Paint order:** plate, flat marks, the focal room's accent floor tint, then every box back to front with a topological sort: box A paints before box B when A lies entirely behind B (`A.x1 ≤ B.x0` or `A.y1 ≤ B.y0`) and their screen outlines overlap. A plain `x + y` sort draws long walls over the furniture in front of them.
- **Faces:** top `nodeFill`, left `ink 0.05`, right `ink 0.15`, silhouette `ink` 1.2, inner edges `ink 0.55` 0.8; a focal building uses the accent ramp.
- **Tags:** one per room (at `tagAt` or the room's centre, on the floor) and per tagged building (on its roof): the name (sans 600, ramp node) over a tracked mono sublabel, on an opaque `nodeFill` backing with a `rule` hairline. Tags are nodes, painted after every box, never tilted. If two tags would overlap, the later one moves to the nearest open floor inside its room; if none is free the build fails with `LAYOUT-001`.
- **Focal:** one room (accent floor tint + accent tag) or one building (accent faces + accent tag). Furniture in a focal room stays neutral.
- **Fit:** on a fixed preset the plan scales as a whole (150% down to 50%) to fill the content area; `fit` draws it at 100%. Tags never shrink; below 50% the build fails with `LAYOUT-001`.

## Spec block

```json
{
  "ddVersion": 1, "type": "axonometric-plan", "title": "The third floor",
  "description": "An office floor: open office, lobby, booth, kitchen and the meeting room under discussion.",
  "axonometricPlan": {
    "plate": { "size": [360, 240], "kind": "floor" },
    "rooms": [
      { "id": "open-office", "label": "Open office", "sublabel": "24 desks", "rect": [6, 6, 214, 140], "tagAt": [112, 124] },
      { "id": "meeting", "label": "Meeting room", "sublabel": "12 seats", "rect": [220, 6, 354, 100], "focal": true }
    ],
    "walls": [[0, 0, 360, 6], [0, 6, 6, 240], [214, 6, 220, 50]],
    "boxes": [
      { "rect": [24, 28, 68, 52] },
      { "rect": [330, 112, 348, 228], "h": 16 }
    ],
    "note": "Walls cut at desk height so every room reads from one view."
  }
}
```

| Field | Rule |
|---|---|
| `plate.size` / `kind` | Model units 40–2000 / `floor` or `site` |
| `rooms[]` | ≤ 8; `id`, `label` (≤ 20), `sublabel` (≤ 24), `rect`; `tagAt` must be inside the room (`LR-Y-axonometric-plan-004`) |
| `walls[]` | Rects 6 units thick (`LR-Y-axonometric-plan-006`, warning) |
| `boxes[]` | `rect`, `kind`, `h`, `r`; only a `building` carries `id` + `label` (+ `sublabel`, `focal`) (`LR-Y-axonometric-plan-008`) |
| `marks[]` | ≤ 12 flat `road` / `path` / `tint` rects |
| everything | Inside the plate (`-002`); walls and boxes never overlap (`-003`); one focal room or building (`-001`) |
| `focalKey` / `note` | Key label (default "Focal room" / "Focal building") / italic note |

Do not use `nodes`, `edges` or `zones` with this type (`LR-Y-axonometric-plan-005`).

## Budget

≤ 8 tags (rooms + tagged buildings) and ≤ 40 walls and boxes together (`LR-Y-axonometric-plan-009`); one focal room or building; no arrows, no numbered key.

## Anti-patterns

- Full-height walls that hide the rooms behind them.
- Boxes that overlap on the plate, or a box hanging past the plate edge.
- Painting by `x + y` alone.
- Tags tilted onto the floor plane, tags that overlap, or a numbered key under the figure.
- Accent on the focal room and on its furniture as well.
- Gradients, shadows or glow on the plate or the boxes.

## draw.io notes

- Every face is an S3 computed stencil (`shape=stencil(…)`, ADR 0008): one cell per visible face (`dd-role=<kind>-face`), a stroke-only silhouette (`dd-role=silhouette`, `dd-kind=plate|wall|furniture|rack|tree|trunk|building`) and the inner edges, all `dd-deco=1` marks. Tags are nodes (`dd-role=room` / `building`).
- Projection re-check: each silhouette carries `dd-rect`, `dd-z`, `dd-h`, `dd-origin`, `dd-scale`; `ddraw lint` reprojects it (`LR-Y-axonometric-plan-007`). Edit the spec and rebuild rather than dragging faces.
- Approximations vs the upstream HTML: face fills are composited over `paper` (left face `ink 0.05` instead of 0.07, road `ink 0.10`, on the LR-T001 palette); tags use the ramp sizes; room tags that collide move to open floor automatically instead of failing; the phase-by-phase reveal animation is not ported.
