"""Schedule network: activity-on-node boxes with computed timings (OQ-14, type-schedule-network.md).

Spec block `scheduleNetwork.tasks[]` (2–8, each with a positive `duration` and `after` = its
finish-to-start predecessors) and one `unit`. The compiler computes ES / EF / LS / LF / total float
with exact decimal arithmetic; every task is a node (one box) holding eight bound field cells
(name, duration, ES, EF, LS, LF, TF, status). Critical tasks and critical links are drawn 2px ink,
the rest 1px; colour is never the only encoding and no accent is spent on them. Tasks of one
precedence rank share x; widths and spacing never encode time (there is no time axis).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PNode
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec

BLOCK = "scheduleNetwork"
BOX_H = 176
W_MIN, W_MAX = 192, 240
GAP_MIN, GAP_MAX = 56, 96
VGAP = 48
TEXT_PX = 12
MAX_RANKS = 5
HEAD_H = 48  # project finish line
FOOT_H = 64  # assumptions + scale note
# Field rows: (top offset inside the box) for name, duration, ES/EF, LS/LF, TF, status.
ROWS = (12, 36, 64, 92, 120, 144)


@dataclass
class Timing:
    es: Decimal
    ef: Decimal
    ls: Decimal
    lf: Decimal

    @property
    def tf(self) -> Decimal:
        return self.ls - self.es

    @property
    def critical(self) -> bool:
        return self.tf == 0


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _tasks(spec: Spec) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = _block(spec)["tasks"]
    return tasks


def num(v: Decimal) -> str:
    """Exact decimal without exponent or trailing zeros (2, 2.5, 10)."""
    s = format(v.normalize(), "f")
    return s if "." not in s else s.rstrip("0").rstrip(".")


def _dur(task: dict[str, Any]) -> Decimal:
    return Decimal(str(task["duration"]))


def order(tasks: list[dict[str, Any]]) -> list[str] | None:
    """Topological order over `after` links (spec order breaks ties); None on a cycle."""
    ids = [t["id"] for t in tasks]
    preds = {t["id"]: [p for p in t.get("after", []) if p in ids] for t in tasks}
    out: list[str] = []
    done: set[str] = set()
    while len(out) < len(ids):
        ready = [i for i in ids if i not in done and all(p in done for p in preds[i])]
        if not ready:
            return None
        out.append(ready[0])
        done.add(ready[0])
    return out


def schedule(tasks: list[dict[str, Any]]) -> tuple[dict[str, Timing], Decimal, dict[str, int]]:
    """Forward / backward pass: timings, project finish and precedence rank per task."""
    topo = order(tasks)
    assert topo is not None
    by_id = {t["id"]: t for t in tasks}
    preds = {t["id"]: list(t.get("after", [])) for t in tasks}
    succs: dict[str, list[str]] = {i: [] for i in by_id}
    for i, ps in preds.items():
        for p in ps:
            succs[p].append(i)
    es: dict[str, Decimal] = {}
    ef: dict[str, Decimal] = {}
    rank: dict[str, int] = {}
    for i in topo:
        es[i] = max((ef[p] for p in preds[i]), default=Decimal(0))
        ef[i] = es[i] + _dur(by_id[i])
        rank[i] = max((rank[p] + 1 for p in preds[i]), default=0)
    finish = max(ef.values())
    lf: dict[str, Decimal] = {}
    ls: dict[str, Decimal] = {}
    for i in reversed(topo):
        lf[i] = min((ls[s] for s in succs[i]), default=finish)
        ls[i] = lf[i] - _dur(by_id[i])
    return {i: Timing(es[i], ef[i], ls[i], lf[i]) for i in topo}, finish, rank


def critical_link(t: dict[str, Timing], src: str, dst: str) -> bool:
    return t[src].critical and t[dst].critical and t[src].ef == t[dst].es


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    tasks = _tasks(spec)
    ids = {t["id"] for t in tasks}
    spec.nodes = [Node(id=t["id"], label=t["name"], role="task", index=i) for i, t in enumerate(tasks)]
    spec.edges = []
    for t in tasks:
        for p in t.get("after", []):
            if p in ids:
                spec.edges.append(Edge(id=f"{p}-to-{t['id']}", src=p, dst=t["id"], index=len(spec.edges)))


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    tasks = _tasks(spec)
    ids = [t["id"] for t in tasks]
    for i, t in enumerate(tasks):
        after = t.get("after", [])
        for j, p in enumerate(after):
            if p not in ids or p == t["id"]:
                out.append(
                    Finding(
                        "LR-Y-schedule-network-002",
                        f"task {t['id']!r} follows {p!r}, which is not another task",
                        pointer=f"/{BLOCK}/tasks/{i}/after/{j}",
                        fix="name the id of a predecessor task",
                    )
                )
        if len(set(after)) != len(after):
            out.append(
                Finding(
                    "LR-Y-schedule-network-002",
                    f"task {t['id']!r} lists a predecessor twice",
                    pointer=f"/{BLOCK}/tasks/{i}/after",
                    fix="list each finish-to-start predecessor once",
                )
            )
    if out:
        return out
    if order(tasks) is None:
        return [
            Finding(
                "LR-Y-schedule-network-001",
                "the precedence links contain a cycle",
                pointer=f"/{BLOCK}/tasks",
                fix="a schedule network is a DAG: remove the link that points back",
            )
        ]
    # One connected network.
    adj: dict[str, set[str]] = {i: set() for i in ids}
    for t in tasks:
        for p in t.get("after", []):
            adj[p].add(t["id"])
            adj[t["id"]].add(p)
    seen, stack = {ids[0]}, [ids[0]]
    while stack:
        for nxt in adj[stack.pop()] - seen:
            seen.add(nxt)
            stack.append(nxt)
    if len(seen) != len(ids):
        loose = [i for i in ids if i not in seen]
        out.append(
            Finding(
                "LR-Y-schedule-network-003",
                f"tasks {', '.join(loose)} are not connected to {ids[0]!r}",
                pointer=f"/{BLOCK}/tasks/{ids.index(loose[0])}",
                fix="link them with after, or draw a separate network",
            )
        )
    _, _, rank = schedule(tasks)
    n_ranks = max(rank.values()) + 1
    if n_ranks > MAX_RANKS:
        out.append(
            Finding(
                "LR-Y-schedule-network-004",
                f"{n_ranks} precedence ranks; at most {MAX_RANKS}",
                pointer=f"/{BLOCK}/tasks",
                fix="split the network by phase, or merge a chain of tasks into one",
            )
        )
    for i, t in enumerate(tasks):
        exp = _dur(t).as_tuple().exponent
        if isinstance(exp, int) and exp < -6:
            out.append(
                Finding(
                    "LR-Y-schedule-network-006",
                    f"duration {t['duration']} of {t['id']!r} has more than six decimals",
                    pointer=f"/{BLOCK}/tasks/{i}/duration",
                    fix="round the estimate in the source, not in the drawing",
                )
            )
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-schedule-network-005",
                "free nodes or edges in a schedule network",
                pointer="/edges" if spec.raw.get("edges") else "/nodes",
                fix="put tasks in scheduleNetwork.tasks and links in their after lists",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    # One treatment: the critical set is encoded by stroke weight and printed status, not colour.
    return {n.id: PNode(node=n, box=Box(0, 0, W_MIN, BOX_H), treatment="backend") for n in spec.nodes}


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    return [], []


# ---------------------------------------------------------------- layout


def _unit(unit: str, value: object) -> str:
    """'1 day', '2 days': singular for exactly one when the unit is a plain English plural."""
    try:
        one = float(str(value)) == 1
    except ValueError:
        one = False
    return unit[:-1] if one and unit.endswith("s") and not unit.endswith("ss") else unit


def _fields(t: dict[str, Any], tm: Timing, unit: str) -> list[tuple[str, str, int, bool]]:
    """(field, text, row index, right column)."""
    return [
        ("name", f"{t['id'].upper()}: {t['name']}", 0, False),
        ("duration", f"DUR {num(_dur(t))} {_unit(unit, _dur(t))}", 1, False),
        ("es", f"ES {num(tm.es)}", 2, False),
        ("ef", f"EF {num(tm.ef)}", 2, True),
        ("ls", f"LS {num(tm.ls)}", 3, False),
        ("lf", f"LF {num(tm.lf)}", 3, True),
        ("tf", f"TF {num(tm.tf)}", 4, False),
        ("status", "CRITICAL" if tm.critical else "FLOAT", 5, False),
    ]


def _bary(task: dict[str, Any], prev: dict[str, int], all_prev: dict[str, int]) -> float:
    """Mean position of a task's predecessors in the previous rank (any earlier rank if none)."""
    ps = task.get("after", [])
    near = [prev[p] for p in ps if p in prev] or [all_prev[p] for p in ps]
    return sum(near) / len(near)


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec = page.spec
    block, tasks = _block(spec), _tasks(spec)
    unit = block["unit"]
    timing, finish, rank = schedule(tasks)
    by_id = {t["id"]: t for t in tasks}

    # Equal box width from the widest field.
    need = 0.0
    for t in tasks:
        for _f, text, _r, right in _fields(t, timing[t["id"]], unit):
            w = kit.width(text, TEXT_PX, "mono")
            need = max(need, 2 * (w + 24) if right else w + 32)
    box_w = max(W_MIN, kit.ceil4(need) // 8 * 8 + (8 if kit.ceil4(need) % 8 else 0))
    if box_w > W_MAX:
        raise kit.over_capacity(
            f"a task's fields need a {box_w}px box; the schedule grid allows {W_MAX}px",
            "shorten the task name or the unit",
            pointer=f"/{BLOCK}/tasks",
        )
    n_ranks = max(rank.values()) + 1
    cols: list[list[str]] = [[] for _ in range(n_ranks)]
    for t in tasks:
        cols[rank[t["id"]]].append(t["id"])
    # Barycentre order inside each rank (spec order for rank 0) keeps links from crossing.
    for k in range(1, n_ranks):
        prev = {i: j for j, i in enumerate(cols[k - 1])}
        all_prev = {i: j for c in cols[:k] for j, i in enumerate(c)}

        keys = {tid: (_bary(by_id[tid], prev, all_prev), tasks.index(by_id[tid])) for tid in cols[k]}
        cols[k].sort(key=keys.__getitem__)
    tallest = max(len(c) for c in cols)
    stack_h = tallest * BOX_H + (tallest - 1) * VGAP
    height = HEAD_H + stack_h + 24 + FOOT_H
    if fit or n_ranks == 1:
        gap = GAP_MAX
    else:
        gap = int(min(GAP_MAX, (area.w - n_ranks * box_w) / (n_ranks - 1)) // 8 * 8)
    if gap < GAP_MIN or (not fit and height > area.h):
        raise kit.over_capacity(
            f"{n_ranks} ranks of up to {tallest} tasks need "
            f"{n_ranks * box_w + (n_ranks - 1) * GAP_MIN}×{height}px; the content area is "
            f"{area.w:.0f}×{area.h:.0f}px",
            "use doc-wide, print-a3-landscape or fit, or split the network by phase",
            pointer=f"/{BLOCK}/tasks",
        )
    width = n_ranks * box_w + (n_ranks - 1) * gap
    x0 = kit.round4(area.x + (0 if fit else (area.w - width) / 2))
    top = kit.round4(area.y + (0 if fit else (area.h - height) / 2))
    mid = top + HEAD_H + stack_h / 2
    finish_text = f"PROJECT FINISH {num(finish)} {_unit(unit, finish)}"

    page.extras.append(
        ExtraCell(
            "finish",
            "schedule-summary",
            Box(
                x0,
                top,
                max(320, kit.ceil4(kit.width(finish_text, 16, "mono") + 8)),
                24,
            ),
            label=finish_text,
            style=kit.text_style(theme, family="mono", size=16, color="ink", align="left"),
            user={"dd-schedule-summary": "finish", "dd-project-duration": num(finish)},
        )
    )
    for k, col in enumerate(cols):
        h = len(col) * BOX_H + (len(col) - 1) * VGAP
        y = kit.round4(mid - h / 2)
        for tid in col:
            t, tm = by_id[tid], timing[tid]
            pn = page.nodes[tid]
            pn.box = Box(x0 + k * (box_w + gap), y, box_w, BOX_H)
            pn.label = ""
            pn.style = kit.box_style(
                theme, fill="nodeFill", stroke="ink", stroke_width=2.0 if tm.critical else 1.0, radius=4
            )
            for field, text, row, right in _fields(t, tm, unit):
                fx = box_w / 2 + 8 if right else 16
                page.extras.append(
                    ExtraCell(
                        f"{tid}-{field}",
                        "schedule-field",
                        Box(fx, ROWS[row], box_w / 2 - 24 if right else box_w - 32, 16),
                        label=text,
                        parent=tid,
                        style=kit.text_style(
                            theme,
                            family="mono",
                            size=TEXT_PX,
                            color="ink",
                            align="left",
                            bold=field == "status" and tm.critical,
                        ),
                        user={"dd-schedule-field": field},
                    )
                )
            pn.node.meta = {
                "es": num(tm.es),
                "ef": num(tm.ef),
                "ls": num(tm.ls),
                "lf": num(tm.lf),
                "tf": num(tm.tf),
                "critical": "true" if tm.critical else "false",
            }
            y += BOX_H + VGAP
    for pe in page.edges:
        crit = critical_link(timing, pe.edge.src, pe.edge.dst)
        pe.edge.from_side, pe.edge.to_side = "right", "left"
        pe.style_overrides = [
            ("strokeColor", theme.c("ink" if crit else "muted")),
            ("strokeWidth", "2" if crit else "1"),
            ("endArrow", "open"),
            ("endFill", "0"),
            ("endSize", "8"),
        ]
    fy = top + HEAD_H + stack_h + 24
    lines = (
        ("assumptions", f"ILLUSTRATIVE SCHEDULE · {unit} · ORIGIN 0 · FINISH-TO-START · ZERO LAG"),
        ("scale", "Task widths and spacing are not proportional to time."),
    )
    for j, (key, text) in enumerate(lines):
        page.extras.append(
            ExtraCell(
                f"summary-{key}",
                "schedule-summary",
                Box(x0, fy + j * 28, max(width, kit.ceil4(kit.width(text, TEXT_PX, "mono") + 8)), 20),
                label=text,
                style=kit.text_style(theme, family="mono", size=TEXT_PX, color="ink", align="left"),
                user={"dd-schedule-summary": key},
            )
        )


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    for c in page.cells.values():
        if c.attrs.get("dd-schedule-field") == "status" and c.text.strip() not in ("CRITICAL", "FLOAT"):
            out.append(
                Finding(
                    "LR-Y-schedule-network-007",
                    f"status {c.text.strip()!r} is not CRITICAL or FLOAT",
                    cell=c.id,
                )
            )
    return out
