# Packet structure

**Use when** the question is which named fields occupy which bit positions in a fixed-width header: one bit-boundary ruler, contiguous field rectangles and absolute row offsets make widths readable without guessing from label length.
**Don't use** for abstraction levels (layers), equal unit counts (unit-grid), typed columns and keys (db-schema), or when only field names and descriptions matter (a table).

## Layout grammar

- A ruler above the rows: eyebrow `BIT BOUNDARY / 32 BITS PER ROW`, a baseline, major ticks with boundary numbers and faint minor ticks at every bit. The first boundary is `0`, the last is the row width (exclusive: a 32-bit row holds bits 0–31). Numbers are thinned to a power-of-two step (≥ row/4) that keeps 8px of clear space; the bit scale never changes to make them fit.
- Rows of 8, 16, 32 or 64 bits share one scale: px-per-bit is the largest multiple of 4 that fits (≤ 96). Each row prints its absolute start offset on the left.
- A field is a rectangle at `x = x0 + (offset − row) × px`, `width = bits × px`; neighbours share an edge. It shows its name (sans, bold) and its absolute range and width (`8–23 / 16b`, mono).
- One focal field at most: accent outline and name. Highlighting never replaces offsets.
- A caption under the rows names the source and the total length (`Illustrative frame schema · 64 bits`). Say "illustrative" when the schema is not a published protocol.
- A name that does not fit its field uses `abbrev` (explained in a key under the caption). If the abbreviation or the range still does not fit, the build fails with `LAYOUT-001`: fields never widen and text never shrinks.

## Spec block

```json
{
  "ddVersion": 1, "type": "packet-structure", "title": "Frame header layout",
  "description": "An illustrative 64-bit frame in two 32-bit rows.",
  "packetStructure": {
    "bitsPerRow": 32,
    "source": "Illustrative frame schema",
    "fields": [
      { "id": "version", "name": "Version", "bits": 4 },
      { "id": "flags", "name": "Flags", "bits": 4 },
      { "id": "length", "name": "Length", "bits": 16 },
      { "id": "kind", "name": "Kind", "bits": 8, "focal": true },
      { "id": "sequence", "name": "Sequence", "bits": 32 }
    ]
  }
}
```

| Field | Rule |
|---|---|
| `bitsPerRow` | 8, 16, 32 or 64 |
| `source` | Required caption: the specification, or "Illustrative …" |
| `fields[]` | In source order. `bits` ≥ 1; optional `offset` (absolute) must equal the running sum: gaps and overlaps are `LR-Y-packet-structure-002` — name reserved bits explicitly |
| | A field never crosses a row boundary (`-003`): split it into named parts. The last row is covered completely (`-004`) |
| `fields[].abbrev` | ≤ 6 characters, printed when the name does not fit |
| `fields[].focal` | At most one (`-001`) |

More than 6 rows is `-005`; free `nodes` / `edges` are refused (`-006`).

## Budget

≤ 6 rows, ≤ 9 fields, 1 accent field. No variable-length payload, optional-field tree or inferred padding in this overview.

## Anti-patterns

- Equal-width boxes for unequal bit lengths, or widths chosen to fit labels.
- A ruler ending at 31 for a 32-bit row; resetting offsets to zero on every row.
- Missing reserved bits, overlapping ranges, a field silently wrapped onto the next row.
- Claiming protocol conformance because the figure is consistent. Bit position left to right says nothing about byte order or significance; state those separately.

## draw.io notes

Fields are rectangle nodes (`dd-role=field`) with the range as a child text cell carrying `dd-bit-offset` / `dd-bit-width`; the ruler, ticks (`dd-bit-boundary`), row offsets (`dd-packet-row`) and caption (`dd-packet-source`) are decoration. Approximations vs upstream: rows are 64px tall with a 24px gap (upstream ≈ 104 / 64 on a 1200 canvas); fields fill with the node colour rather than paper; minor per-bit ticks are added for reading narrow fields; there is no legend (the ruler and caption are the key).
