"""Tree: one root, bus-routed children (PRD §12.4, type-tree.md). `check` is shared with org-chart."""

from __future__ import annotations

from ddraw import registry
from ddraw.errors import Finding
from ddraw.layout.engines import tree as layout
from ddraw.spec.model import Spec

__all__ = ["check", "layout"]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    budget = registry.type_budget(spec.type, spec.detail)
    parents: dict[str, list[str]] = {}
    children: dict[str, list[str]] = {}
    for e in spec.edges:
        parents.setdefault(e.dst, []).append(e.src)
        children.setdefault(e.src, []).append(e.dst)
    for i, n in enumerate(spec.nodes):
        if len(parents.get(n.id, [])) > 1:
            out.append(
                Finding(
                    "LR-Y-tree-001",
                    f"{n.id!r} has {len(parents[n.id])} parents; a tree has one",
                    pointer=f"/nodes/{i}",
                    fix="use an architecture or dependency diagram for fan-in",
                )
            )
        if len(children.get(n.id, [])) > budget.get("breadth", 5):
            out.append(
                Finding(
                    "LR-Y-tree-002",
                    f"{n.id!r} has {len(children[n.id])} children; at most {budget.get('breadth', 5)}",
                    pointer=f"/nodes/{i}",
                    fix="group children under intermediate nodes (pods, teams)",
                )
            )
    roots = [n.id for n in spec.nodes if n.id not in parents]
    if not roots and spec.nodes:
        out.append(Finding("LR-Y-tree-003", "no root: every node has a parent (cycle)", pointer="/edges"))
    depth: dict[str, int] = {}

    def walk(node: str, d: int, seen: frozenset[str]) -> None:
        if node in seen:
            return
        depth[node] = max(depth.get(node, 0), d)
        for c in children.get(node, []):
            walk(c, d + 1, seen | {node})

    for r in roots:
        walk(r, 1, frozenset())
    deepest = max(depth.values(), default=0)
    if deepest > budget.get("depth", 4):
        out.append(
            Finding(
                "LR-Y-tree-004",
                f"tree is {deepest} levels deep; at most {budget.get('depth', 4)}",
                pointer="/nodes",
                fix="collapse a level or split into overview + subtree",
            )
        )
    return out
