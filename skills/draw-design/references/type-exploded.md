# Exploded axonometric

**Use when** one physical object (or a stack the reader should see as the parts of one thing) is pulled apart along one axis and each part is labelled: a device teardown, an unboxing, an assembly order, the layers of a product drawn as slabs.
**Don't use** when nothing has a footprint or a thickness (a list of abstraction levels is `layers`), when connections between components matter (`architecture`: an exploded view has no arrows), for containment without order (`nested`), or for where software runs (`deployment`).

## Layout grammar

- **Projection:** 2:1 dimetric, `iso(x, y, z) = (ox + s·(x − y), oy + s·((x + y)/2 − z))`. World x runs right and down, y left and down, z up. Every point comes from that one function; nothing is placed by hand.
- **Parts:** 2–5, listed bottom to top. Each is a rounded prism: `rect` `[x0, y0, x1, y1]` in model units, corner radius `r` (default 8; `r = w/2 = d/2` is a cylinder), thickness `t` (default 16). Up to four `insets` (outlines on the top face, e.g. a screen or a chip) in the same model coordinates, 4 units or more inside the edge.
- **Explode axis:** vertical only. The bottom level stays at `z = 0`; nothing rotates or slides sideways.
- **Levels:** parts that sit side by side in the assembled object share a `level` and lift together. Levels run 0, 1, 2 … in list order (default: one level per part).
- **Gap:** one gap between every pair of levels, `max(k · top-face height, 3 · thickest solid part)` rounded up to 4, where the top-face height is `(w + d)/2` of the largest footprint and housings do not count toward thickness. `k = 0.5` (`spread: "normal"`); `spread: "wide"` sets `k = 0.75` for when a part would hide the focal part below it. The gap is then raised in steps of 4 until no leader crosses a part and label blocks never overlap.
- **Housing:** `kind: "housing"` is a tray: an outer prism with a `wall` (default 6) rim, a cavity and a floor.
- **Paint order:** bottom level first; inside a level, back to front (topological: a part entirely behind another paints first).
- **Faces:** top `nodeFill`, left (lit) `ink 0.05`, right (shade) `ink 0.15`; silhouette `ink` 1.2; top-front rim and front corner `ink 0.55` 0.8. The focal part uses `accent` 0.10 / 0.20 / 0.30 and an accent silhouette. Trace lines (dashed `ink 0.30`) run straight up from the bottom part's left and right extremes to the top level and paint before every part.
- **Labels:** one per part in one column right of the object: the name (sans 600, ramp node + 4) over a tracked mono sublabel. A horizontal leader (`ink 0.40`, 0.8) runs from 6px right of a dot on the part's right extreme at mid-thickness to 12px left of the column. The focal part's dot, leader and sublabel take the accent; its name stays ink.
- **Fit:** on a fixed preset the object is scaled as a whole (150% down to 50%, steps of 5%) to fill the content area; `fit` draws it at 100%. Text never shrinks. If it does not fit at 50% the build fails with `LAYOUT-001`.
- **Key strip:** when a part is focal, the strip at the bottom shows its swatch (`focalKey`, default "Focal part") and the italic `note`.

## Spec block

```json
{
  "ddVersion": 1, "type": "exploded", "title": "Inside the phone",
  "description": "A phone teardown: housing, logic board and battery on one level, display on top.",
  "exploded": {
    "parts": [
      { "id": "housing", "label": "Housing", "sublabel": "aluminium frame", "rect": [0, 0, 140, 280], "r": 24, "t": 20, "kind": "housing" },
      { "id": "board", "label": "Logic board", "sublabel": "soc, modem, nand", "rect": [8, 8, 132, 112], "r": 4, "t": 4, "level": 1, "focal": true,
        "insets": [{ "rect": [24, 24, 72, 72], "r": 4 }] },
      { "id": "battery", "label": "Battery", "sublabel": "3,349 mah li-ion", "rect": [10, 136, 130, 268], "r": 6, "t": 8, "level": 1 },
      { "id": "display", "label": "Display", "sublabel": "6.1 in oled", "rect": [0, 0, 140, 280], "r": 24, "t": 6 }
    ],
    "spread": "wide",
    "note": "The board and battery share a level: they sit side by side in the housing."
  }
}
```

| Field | Rule |
|---|---|
| `parts[]` | 2–5, bottom to top |
| `parts[].id` | Unique id; callouts may target it (the label is the node) |
| `parts[].label` / `sublabel` | ≤ 24 / ≤ 32 characters; one or two words for the name |
| `parts[].rect` / `r` / `t` | Footprint in model units (±400), corner radius, thickness 2–160 |
| `parts[].level` | 0, 1, 2 … in list order, no gaps (`LR-Y-exploded-002`); parts on one level must not overlap in plan (`LR-Y-exploded-003`) |
| `parts[].kind` / `wall` | `solid` (default) or `housing`; a housing needs a cavity: `2 · wall < min(w, d)` and `t ≥ 8` (`LR-Y-exploded-006`) |
| `parts[].insets[]` | ≤ 4 rects, 4 units inside the part (`LR-Y-exploded-004`) |
| `parts[].focal` | At most one (`LR-Y-exploded-001`) |
| `spread` | `normal` (k = 0.5) or `wide` (k = 0.75) |
| `focalKey` / `note` | Key label (≤ 24) / italic note (≤ 100) |

Do not use `nodes`, `edges` or `zones` with this type (`LR-Y-exploded-005`).

## Budget

2–5 parts, at most one focal part, no arrows, no legend beyond the focal key. Two parts on one level whose labels would collide (or whose leaders would cross each other's part) cannot be fixed by the gap: the build fails with `LAYOUT-001`; move one in plan (a part further back has its right extreme higher on screen) or split the level.

## Anti-patterns

- Outline-only parts with no face shading (they flip like a Necker cube).
- Parts that rotate, slide sideways, or explode along two axes.
- Unequal gaps, or a gap shrunk to fit the canvas: use `fit`, a larger preset or fewer parts.
- Labels on the parts, angled with a face, or in two columns; numbered callouts with a key.
- More than one part in the accent, or other parts faded to show which one matters.
- An exploded view of something with no physical sense of parts: use `layers`.

## draw.io notes

- Every face is an S3 computed stencil (`shape=stencil(…)`, ADR 0008): one cell per face (`dd-role=part-face`), plus a stroke-only silhouette (`dd-role=silhouette`) and the inner edges (`inner-edge`), all `dd-deco=1` marks. Rounded corners are cubic Béziers built in model space and projected (exact under the affine projection), so the screen extremes are exact. Edit a face with *Edit Shape*.
- The label (name + sublabel) is the part's node (`dd-role=part`); leaders are free polylines and dots are 4px ellipses.
- Projection re-check: each silhouette carries `dd-rect`, `dd-z`, `dd-h`, `dd-origin`, `dd-scale`; `ddraw lint` reprojects it and reports `LR-Y-exploded-007` if the cell moved or the attributes were edited. Move parts in the spec, not in draw.io.
- Approximations vs the upstream HTML: face fills are composited over `paper`, not over a white base (left face `ink 0.05` instead of 0.07, all on the LR-T001 palette); the label block uses the ramp (16/10px on `standard`); the keycap-style grid parts and the reveal animation are not ported; no container split for an assembled frame (only the exploded frame is drawn, so a housing paints whole before the levels above it).
