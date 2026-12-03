# Nested

**Use when** hierarchy is containment: scope boundaries, configuration inheritance, trust zones, folder nesting, blast radius. Outer is broader, inner is more specific.
**Don't use** for parent/child relations with siblings (use `tree` or `org-chart`), for stacked layers that are peers (use `layers`), or when the boxes would hold content that is not part of the hierarchy (draw a sibling diagram).

## Layout grammar

- 3–5 levels (at most 6), outermost first. Each level is a rounded box inset 32px horizontally and 36px vertically inside its parent (32px when a preset is tight); the insets are always even.
- Each level is labelled top-left with a tracked mono eyebrow on a paper tab over its top border. Labels keep their case (paths such as `~/.claude/` read as written).
- Strokes step from faint at the outside (ink 0.30) through ink 0.40 / 0.50 and muted to **accent on the focal level**; fills step up by depth. Exactly one level is accent: the one marked `focal`, or the innermost if none is.
- The innermost level may hold a `title` and `note`: the one piece of content, centred, and the node callouts can target (its id is the innermost level's id).
- `note` on an outer level is a short aside top-right inside that level. `file` adds a folded-corner file glyph with its name bottom-right, in the band below the next level, hinting at what each scope contributes.
- `caption` (optional) is one italic line under the figure.

## Spec block

```json
{
  "ddVersion": 1, "type": "nested", "title": "Where Claude finds its guidance",
  "description": "Five nested scopes from the global folder down to one project, which inherits every level above it.",
  "nested": {
    "levels": [
      { "id": "global", "label": "~/.claude/ (global)", "file": "CLAUDE.md" },
      { "id": "vault", "label": "~/vault/ (notes)", "file": "CLAUDE.md" },
      { "id": "business", "label": "/business", "file": "CLAUDE.md" },
      { "id": "marketing", "label": "/marketing", "file": "CLAUDE.md" },
      { "id": "project", "label": "/project", "title": "PROJECT GUIDANCE", "note": "inherits every level above", "focal": true }
    ],
    "caption": "Structure is the index: no imports, no configuration."
  }
}
```

| Field | Rule |
|---|---|
| `levels[]` | Outermost first; 3–6 (`LR-Y-nested-002` above 6, `LR-Y-nested-003` warns below 3) |
| `levels[].label` | ≤ 32 characters |
| `levels[].note` | ≤ 40 characters |
| `levels[].file` | ≤ 24 characters; draws the file glyph |
| `levels[].title` | Innermost level only (`LR-Y-nested-004`) |
| `levels[].focal` | At most one level (`LR-Y-nested-001`); default the innermost |

Do not use top-level `nodes`, `edges` or `zones` with this type (`LR-Y-nested-005`). Callouts may target the innermost level's id when it has a title.

## Budget

3–5 levels (max 6), one accent level, 1–2 callouts. Five levels fit `doc-inline`; deeper or wordier figures need `doc-wide` or `fit`.

## Anti-patterns

- More than 6 levels: information disappears inward.
- Irregular padding between levels: unaligned nesting looks accidental (`ddraw lint` warns with `LR-Y-nested-006` on edited files).
- Content inside the rings that is not part of the hierarchy.
- Accent on more than one level: the hierarchy collapses.

## draw.io notes

Each level is a container cell (`dd-role=level`) nested inside its parent, so moving an outer level moves everything inside it, and shapes dropped onto a level become its children. Labels, notes and file glyphs are child cells of their level. The centred title is a separate text node (`dd-role=scope`) at the root: move it with the innermost level when you rearrange.
