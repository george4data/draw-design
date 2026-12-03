"""Sequence: lifelines and messages from the `sequence` block (PRD §12.4, type-sequence.md)."""

from __future__ import annotations

from typing import Any

from ddraw import registry
from ddraw.errors import Finding
from ddraw.layout.engines import lifelines as layout
from ddraw.spec.model import Edge, Node, Spec

__all__ = ["check", "layout", "prepare"]

SEQ_ROLE = {"actor": "actor", "service": "service", "store": "store", "external": "external"}
SEQ_KIND = {"sync": "default", "async": "async", "return": "return"}


def _sequence_parts(seq: dict[str, Any]) -> tuple[list[Node], list[Edge]]:
    nodes = [
        Node(
            id=p["id"],
            label=p["label"],
            sublabel=p.get("sublabel", ""),
            role=p.get("role", "service"),
            focal=bool(p.get("focal", False)),
            icon=p.get("icon", ""),
            index=i,
        )
        for i, p in enumerate(seq.get("participants", []))
    ]
    edges = []
    for i, m in enumerate(seq.get("messages", [])):
        kind = m.get("kind", "sync")
        edges.append(
            Edge(
                id=f"m{i + 1}",
                src=m["from"],
                dst=m["to"],
                label=m.get("label", ""),
                kind="accent" if m.get("focal") else SEQ_KIND.get(kind, "default"),
                index=i,
                msg_kind=kind,
            )
        )
    return nodes, edges


def prepare(spec: Spec) -> None:
    """Participants become nodes and messages edges (m1, m2, …) before the generic checks."""
    seq = spec.raw.get("sequence")
    if isinstance(seq, dict):
        spec.nodes, spec.edges = _sequence_parts(seq)


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    seq = spec.raw.get("sequence")
    if not isinstance(seq, dict):
        return [
            Finding(
                "SPEC-030",
                'sequence diagrams need a "sequence" block with participants and messages',
                pointer="/sequence",
                fix="see references/type-sequence.md",
            )
        ]
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "SPEC-031",
                "use sequence.participants and sequence.messages, not nodes/edges",
                pointer="/nodes",
            )
        )
    budget = registry.type_budget(spec.type, spec.detail)
    if len(spec.nodes) > budget.get("lifelines", 5):
        out.append(
            Finding(
                "LR-B005",
                f"{len(spec.nodes)} lifelines; at most {budget.get('lifelines', 5)}",
                pointer="/sequence/participants",
                fix="merge participants or split the flow",
            )
        )
    n_msgs = len(spec.edges)
    frags = seq.get("fragments", [])
    if len(frags) > budget.get("fragments", 2):
        out.append(
            Finding(
                "LR-B005",
                f"{len(frags)} fragments; at most {budget.get('fragments', 2)}",
                pointer="/sequence/fragments",
            )
        )
    spans: list[tuple[int, int]] = []
    for i, f in enumerate(frags):
        lo, hi = int(f["from"]), int(f["to"])
        if not 1 <= lo <= hi <= n_msgs:
            out.append(
                Finding(
                    "SPEC-032",
                    f"fragment covers messages {lo}–{hi}; messages are numbered 1–{n_msgs}",
                    pointer=f"/sequence/fragments/{i}",
                )
            )
        if "elseAt" in f and not lo < int(f["elseAt"]) <= hi:
            out.append(
                Finding(
                    "SPEC-033",
                    "elseAt must fall inside the fragment, after its first message",
                    pointer=f"/sequence/fragments/{i}/elseAt",
                )
            )
        if "elseAt" in f and f["kind"] != "alt":
            out.append(
                Finding(
                    "SPEC-033",
                    "only alt fragments have an else region",
                    pointer=f"/sequence/fragments/{i}/elseAt",
                )
            )
        for a, b in spans:
            overlap = not (hi < a or lo > b)
            nested = (a <= lo and hi <= b) or (lo <= a and b <= hi)
            if overlap and not nested:
                out.append(
                    Finding(
                        "SPEC-034", "fragments must nest or be disjoint", pointer=f"/sequence/fragments/{i}"
                    )
                )
        spans.append((lo, hi))
    return out
