"""Flowchart: layered steps and decisions; YES exits right, NO below (PRD §12.4, type-flowchart.md)."""

from __future__ import annotations

from ddraw import registry
from ddraw.errors import Finding
from ddraw.ir import Box, Page
from ddraw.layout import engines
from ddraw.spec.model import Spec

__all__ = ["check", "layout", "type_conventions"]

YES = {"YES", "Y", "TRUE", "OK", "PASS"}
NO = {"NO", "N", "FALSE", "FAIL"}


def type_conventions(spec: Spec, direction: str) -> dict[str, float]:
    """Type grammar defaults (only where the spec gave no hint). Returns order-axis bias per node.

    Flowchart: YES exits right, NO exits below. In TB the YES target sits to the right of the
    decision; in LR the NO target sits below it.
    """
    bias: dict[str, float] = {}
    if spec.type == "flowchart":
        decisions = {n.id for n in spec.nodes if n.role == "decision"}
        tb = direction in ("TB", "BT")
        for e in spec.edges:
            if e.src not in decisions:
                continue
            if e.label in YES:
                if not e.from_side:
                    e.from_side = "right"
                if tb:
                    bias[e.dst] = bias.get(e.dst, 0.0) + 1.0
            elif e.label in NO:
                if not e.from_side:
                    e.from_side = "bottom"
                if not tb:
                    bias[e.dst] = bias.get(e.dst, 0.0) + 1.0
    return bias


def layout(page: Page, area: Box, fit: bool) -> None:
    engines.layered(page, area, fit, bias=type_conventions)


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    budget = registry.type_budget(spec.type, spec.detail)
    for n in spec.nodes:
        if n.role == "decision":
            exits = [e for e in spec.edges if e.src == n.id]
            if len(exits) > budget.get("decisionExits", 3):
                out.append(
                    Finding(
                        "LR-Y-flowchart-001",
                        f"decision {n.id!r} has {len(exits)} exits; max 3",
                        pointer="/edges",
                    )
                )
            for e in exits:
                if not e.label:
                    out.append(
                        Finding(
                            "LR-Y-flowchart-002",
                            f"exit {e.id} of decision {n.id!r} is unlabelled",
                            pointer=f"/edges/{e.index}/label",
                            fix="label every exit, e.g. YES / NO",
                        )
                    )
    return out
