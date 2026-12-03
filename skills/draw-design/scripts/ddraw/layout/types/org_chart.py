"""Org chart: a tree of people and teams (PRD §12.4, type-org-chart.md)."""

from __future__ import annotations

from ddraw.layout.engines import tree as layout
from ddraw.layout.types.tree import check

__all__ = ["check", "layout"]
