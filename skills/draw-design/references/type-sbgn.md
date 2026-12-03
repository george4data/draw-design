# SBGN

**Use when** you draw a biological process as a **bipartite species / process graph** (SBGN Process Description subset): a metabolic map, a cleavage family, a signalling step. Each reaction is a process glyph, each molecule a species glyph, and every arc has a role, so the reader sees what is consumed, what is produced, what modulates, and inside which compartment.
**Don't use** for a runtime system (architecture), decision logic (flowchart), containment without reactions (nested), or quantities splitting across stages (sankey). This type is authored from the prompt; it does not import SBML or SBGN-ML.

## Layout grammar

- **Bipartite**: arcs join a species and a process, never two of a kind (`LR-Y-sbgn-001`).
- Glyphs: **macromolecule** = rounded rectangle (radius 16, name + optional mono sublabel); **process** = small square (40 × 40, radius 2, optional ≤ 3-character label); **source / sink** = empty set (24px circle with a diagonal bar).
- **Compartment** (optional, one): a zone drawn behind everything, its name as an uppercase eyebrow.
- Flow runs **left → right**: substrates, processes, products (the shared layered engine, then the orthogonal router with rounded elbows and arc hops at the one unavoidable crossing). Each process is pulled onto the axis of its first substrate so consumption arcs run straight; a process with several products sends a product whose level path is blocked out of its top or bottom.
- Arc markers (greyscale-safe, not colour-coded): **consumption** species → process and **production** process → species take the filled arrow; **reversible** has two heads; **modulation** species → process ends in an open circle and enters the process from the top or bottom.
- At most two accent elements: the focal species and/or process (`accentTint` + `accent`). Every arc stays `muted`.
- A 13-glyph map needs `doc-wide` (or `fit`, a print preset); when the columns do not fit, the build fails with `LAYOUT-001`.
- The legend strip shows only the glyphs and arc kinds the map uses.

## Spec block

```json
{
  "ddVersion": 1, "type": "sbgn", "size": "doc-wide", "title": "CCD1 cleaves beta-carotene",
  "description": "CCD1 modulates beta-carotene cleavage; the ionone product is degraded.",
  "sbgn": {
    "compartment": { "id": "cyt", "label": "Cytosol" },
    "species": [
      { "id": "bcar", "label": "B-carotene", "sublabel": "bcar", "focal": true },
      { "id": "ccd1", "label": "CCD1", "sublabel": "enzyme" },
      { "id": "b10", "label": "B-10-apo" },
      { "id": "bio", "label": "B-ionone" },
      { "id": "sink", "kind": "source-sink" }
    ],
    "processes": [ { "id": "v1", "focal": true }, { "id": "v2" }, { "id": "v3" } ],
    "arcs": [
      { "from": "bcar", "to": "v1", "kind": "consumption" },
      { "from": "ccd1", "to": "v1", "kind": "modulation" },
      { "from": "v1", "to": "b10", "kind": "production" },
      { "from": "b10", "to": "v2", "kind": "reversible" },
      { "from": "v2", "to": "bio", "kind": "production" },
      { "from": "bio", "to": "v3", "kind": "consumption" },
      { "from": "v3", "to": "sink", "kind": "production" }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `species[]` | `id`, `label` ≤ 20 (default: the id), `sublabel` ≤ 20, `kind` `macromolecule` (default) or `source-sink`, `focal` |
| `processes[]` | `id`, `label` ≤ 3 (default: the id when it is ≤ 3 characters), `focal` |
| `arcs[]` | `from`, `to`, `kind`: `consumption` / `reversible` / `modulation` run species → process, `production` runs process → species (`LR-Y-sbgn-003`); endpoints must exist (`LR-Y-sbgn-002`); a source / sink only takes consumption or production (`LR-Y-sbgn-004`) |
| `compartment` | Optional; `id`, `label` ≤ 24. Every glyph sits inside it |
| `note` | One italic line in the legend strip |

Each process should consume and produce something (`LR-Y-sbgn-005`, warn; use a source / sink for creation from or degradation to nothing). Do not use `nodes`, `edges` or `zones` (`LR-Y-sbgn-007`).

## Budget

≤ 7 macromolecules, ≤ 6 processes, ≤ 2 source / sink glyphs (`LR-Y-sbgn-006`), ≤ 1 compartment, ≤ 16 arcs, 2 accent elements. This replaces the universal 9-node / 12-edge rows for SBGN only. More species: split the map (an overview of the pools, then one reaction family).

## Anti-patterns

- A species → species arrow with no process: it hides the reaction (that is a flowchart).
- Colour as the only difference between consumption and modulation: the markers must differ.
- Database or architecture boxes used as macromolecules.
- Flattening the compartment into a caption ("all of this is cytosol").
- Importing SBML / SBGN-ML here: author from the prompt.

## Checks

| Code | When |
|---|---|
| `LR-Y-sbgn-001` | An arc joins two species or two processes (also re-checked by `ddraw lint` on the emitted file) |
| `LR-Y-sbgn-002` | An arc endpoint is not a species or process |
| `LR-Y-sbgn-003` | An arc runs against its kind's direction |
| `LR-Y-sbgn-004` | A source / sink takes part in modulation or a reversible arc |
| `LR-Y-sbgn-005` | A process with no input or no output (warn) |
| `LR-Y-sbgn-006` | Over the macromolecule / process / source-sink budget |
| `LR-Y-sbgn-007` | `nodes` / `edges` / `zones` given |

## draw.io notes

Species (`dd-role=macromolecule`, `source-sink`) and processes (`dd-role=process`) are nodes inside the compartment zone; arcs are routed connectors (`edgeStyle=orthogonalEdgeStyle`, `jumpStyle=arc`) with `endArrow=block` (consumption, production), `startArrow=block` added for reversible, and `endArrow=oval;endFill=0` for modulation. Approximations vs the upstream SVG: process squares are 40px instead of 32px, so two arcs on one side stay 13px apart (the router's 12px parallel-route rule); the empty-set bar is a decoration line (`dd-role=source-sink-bar`) nested in its circle, so the two move together; legend swatches for arcs are plain lines (a legend swatch cannot carry arrowheads).
