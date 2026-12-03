"""Per-type modules: one file per diagram type (`<slug>.py`, hyphens as underscores).

A type module lets a diagram type own its spec block, checks, layout and lint rules without
editing shared compiler files. Every hook is optional; see `README.md` next to this file.

    BLOCK = "gantt"                       # top-level spec key the type reads (camelCase slug)
    def prepare(spec) -> None             # turn spec.raw[BLOCK] into spec.nodes / edges / zones
    def check(spec) -> list[Finding]      # semantic checks (LR-Y-<slug>-NNN), after prepare
    def size(spec, ramp) -> dict[str, PNode]   # node boxes (w/h); default: layout.sizing
    def layout(page, area, fit) -> None   # place nodes / zones / extras; replaces the grammar engine
    def legend_items(page) -> Legend      # override the auto legend; custom swatches allowed (ADR 0015)
    def lint(page, ctx) -> list[Finding]  # rules re-checked on the emitted .drawio file
"""

from __future__ import annotations

import importlib
from functools import cache
from types import ModuleType


def module_name(slug: str) -> str:
    return slug.replace("-", "_")


def block_key(slug: str) -> str:
    """The spec key a type's block lives under: the slug in camelCase (`db-schema` → `dbSchema`)."""
    head, *rest = slug.split("-")
    return head + "".join(p.capitalize() for p in rest)


@cache
def module_for(slug: str) -> ModuleType | None:
    try:
        return importlib.import_module(f"{__name__}.{module_name(slug)}")
    except ModuleNotFoundError as exc:
        if exc.name == f"{__name__}.{module_name(slug)}":
            return None
        raise


def hook(slug: str, name: str) -> object | None:
    mod = module_for(slug)
    return getattr(mod, name, None) if mod is not None else None
