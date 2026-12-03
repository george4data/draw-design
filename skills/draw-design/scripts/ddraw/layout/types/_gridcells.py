"""Shared helpers for the wave-3 grid types (requirement-traceability, dp-security-matrix,
unit-grid, treemap). Not a diagram type (no slug starts with `_`).

Holds what they do the same way: slugged node ids, measured text widths, a text cell nested in a
node, and a swatch for the page legend (`ir.LegendSwatch`, ADR 0015).
"""

from __future__ import annotations

import re

from ddraw.ir import Box, ExtraCell, LegendSwatch
from ddraw.layout import axes, kit
from ddraw.theme.model import Theme

ID = re.compile(r"^[a-z][a-z0-9-]{0,47}$")


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def node_id(*parts: str, prefix: str = "c") -> str:
    """Spec-valid node id from free text: `("BI tool", "Analyst")` → `bi-tool-analyst`.
    Prefixed `<prefix>-` when it would not start with a letter; cut to 48 characters."""
    cid = "-".join(p for p in (slug(x) for x in parts) if p)
    if not cid or not cid[0].isalpha():
        cid = f"{prefix}-{cid}".rstrip("-")
    cid = cid[:48].rstrip("-")
    return cid if ID.match(cid) else prefix


def tw(text: str, size: float, family: str = "sans", tracking: float = 0.0) -> int:
    """Measured width on the 4px grid (+4 slack), as `axes.text_w`."""
    return axes.text_w(text, size, family, tracking)


def text_in(
    theme: Theme,
    cid: str,
    parent: str,
    box: Box,
    text: str,
    *,
    family: str = "mono",
    size: int = 9,
    color: kit.Colour = "muted",
    align: str = "left",
    bold: bool = False,
    tracking: float = 0.0,
    role: str = "cell-text",
    user: dict[str, str] | None = None,
) -> ExtraCell:
    """A text cell nested in node `parent` (box relative to the node)."""
    return axes.text(
        theme,
        cid,
        text,
        box,
        role=role,
        family=family,
        size=size,
        color=color,
        align=align,
        bold=bold,
        tracking=tracking,
        parent=parent,
        user=user,
    )


def swatch(
    theme: Theme,
    fill: kit.Colour,
    stroke: kit.Colour = "none",
    stroke_width: float = 1.0,
    *,
    dashed: str = "",
    w: int = 16,
    h: int = 12,
    radius: int = 2,
) -> LegendSwatch:
    style = kit.box_style(
        theme, fill=fill, stroke=stroke, stroke_width=stroke_width, radius=radius, dashed=dashed
    )
    return LegendSwatch(style, w, h)
