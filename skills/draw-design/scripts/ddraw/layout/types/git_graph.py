"""Git graph: commits on branch lanes over a shared column grid (OQ-14, reference type-git-graph.md).

Spec block `gitGraph.lanes[]` (2–5, trunk first) and `gitGraph.commits[]` (4–16). Each commit is a
node (a 16px dot, so callouts and the accent budget work); each parent → child link is a pre-routed
connector edge with no arrowhead:

* same lane: a horizontal run along the rail;
* branch-off: vertical at the parent's column, then horizontal on the child lane;
* merge from another lane: horizontal on the source lane, then vertical into the merge dot.

Rails, lane names, merge rings, tags and the `TIME →` cue are decoration. Columns are time: every
dot sits on `col_x(column)`, unused columns keep the pitch.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ddraw.emit import styles
from ddraw.errors import Finding
from ddraw.ir import Box, ExtraCell, Page, PEdge, PNode, Point, Port
from ddraw.layout import kit
from ddraw.lint.model import DrawPage
from ddraw.lint.rules import Context
from ddraw.spec.model import Edge, Node, Spec

BLOCK = "gitGraph"
R = 8  # commit dot radius
RING = 12  # merge ring radius
COL_MAX, COL_MIN = 120, 48
PITCH_WIDE, PITCH_TIGHT = 140, 96  # lane pitch for 2–3 lanes / 4–5 lanes (the minimum)
CUE_H = 24  # "TIME →" band above the graph
TAG_ROOM = 44  # tag chips above the first lane
BOTTOM_ROOM = 32  # commit labels under the last lane
TAG_H = 20
LABEL_PX = 9


# ---------------------------------------------------------------- model


@dataclass
class Link:
    """One connector in grid units: `kind` same | branch | merge."""

    src: str
    dst: str
    kind: str


def _block(spec: Spec) -> dict[str, Any]:
    block: dict[str, Any] = spec.raw[BLOCK]
    return block


def _lanes(spec: Spec) -> list[dict[str, Any]]:
    lanes: list[dict[str, Any]] = _block(spec)["lanes"]
    return lanes


def _commits(spec: Spec) -> list[dict[str, Any]]:
    commits: list[dict[str, Any]] = _block(spec)["commits"]
    return commits


def _links(commits: list[dict[str, Any]], lane_index: dict[str, int]) -> list[Link]:
    """Parent → child links. A plain commit's parent is `parent`, else the previous commit on its
    lane; a merge has exactly the two `merge` parents. Unresolvable parents are skipped (check
    reports them)."""
    by_id = {c["id"]: c for c in commits}
    out: list[Link] = []
    for c in commits:
        if c["lane"] not in lane_index:
            continue
        parents = list(c.get("merge", [])) or ([c["parent"]] if "parent" in c else [])
        if not parents:
            earlier = [
                p for p in commits if p["lane"] == c["lane"] and p["column"] < c["column"] and p is not c
            ]
            if earlier:
                parents = [max(earlier, key=lambda p: p["column"])["id"]]
        for pid in parents:
            p = by_id.get(pid)
            if p is None or p["lane"] not in lane_index:
                continue
            kind = "same" if p["lane"] == c["lane"] else ("merge" if "merge" in c else "branch")
            out.append(Link(pid, c["id"], kind))
    return out


def _segments(link: Link, pos: dict[str, tuple[int, int]]) -> list[tuple[Point, Point]]:
    """The connector's segments in grid units (column, lane index)."""
    (pc, pl), (cc, cl) = pos[link.src], pos[link.dst]
    if link.kind == "same":
        return [((pc, pl), (cc, cl))]
    if link.kind == "branch":
        return [((pc, pl), (pc, cl)), ((pc, cl), (cc, cl))]
    return [((pc, pl), (cc, pl)), ((cc, pl), (cc, cl))]


def _on(seg: tuple[Point, Point], p: Point) -> bool:
    (x1, y1), (x2, y2) = seg
    return min(x1, x2) <= p[0] <= max(x1, x2) and min(y1, y2) <= p[1] <= max(y1, y2)


def _shared(a: tuple[Point, Point], b: tuple[Point, Point]) -> bool:
    """Collinear segments with a common run of positive length."""
    (a1, a2), (b1, b2) = a, b
    if a1[1] == a2[1] == b1[1] == b2[1]:
        lo, hi = max(min(a1[0], a2[0]), min(b1[0], b2[0])), min(max(a1[0], a2[0]), max(b1[0], b2[0]))
        return hi - lo > 0
    if a1[0] == a2[0] == b1[0] == b2[0]:
        lo, hi = max(min(a1[1], a2[1]), min(b1[1], b2[1])), min(max(a1[1], a2[1]), max(b1[1], b2[1]))
        return hi - lo > 0
    return False


def _sides(links: list[Link], pos: dict[str, tuple[int, int]]) -> dict[str, set[str]]:
    """Which sides of each dot a connector uses (to keep labels and tags off them)."""
    used: dict[str, set[str]] = {}
    for lk in links:
        (_, pl), (_, cl) = pos[lk.src], pos[lk.dst]
        if lk.kind == "same":
            used.setdefault(lk.src, set()).add("right")
            used.setdefault(lk.dst, set()).add("left")
        elif lk.kind == "branch":
            used.setdefault(lk.src, set()).add("bottom" if cl > pl else "top")
            used.setdefault(lk.dst, set()).add("left")
        else:
            used.setdefault(lk.src, set()).add("right")
            used.setdefault(lk.dst, set()).add("bottom" if pl > cl else "top")
    return used


# ---------------------------------------------------------------- hooks


def prepare(spec: Spec) -> None:
    commits = _commits(spec)
    spec.nodes = [
        Node(id=c["id"], label=c.get("label", ""), role="commit", focal=bool(c.get("focal", False)), index=i)
        for i, c in enumerate(commits)
    ]
    lane_index = {ln["id"]: i for i, ln in enumerate(_lanes(spec))}
    ids = {c["id"] for c in commits}
    spec.edges = [
        Edge(id=f"{lk.src}-to-{lk.dst}", src=lk.src, dst=lk.dst, index=i)
        for i, lk in enumerate(_links(commits, lane_index))
        if lk.src in ids
    ]


def check(spec: Spec) -> list[Finding]:
    out: list[Finding] = []
    lanes, commits = _lanes(spec), _commits(spec)
    lane_index = {ln["id"]: i for i, ln in enumerate(lanes)}
    by_id = {c["id"]: c for c in commits}
    focal = [c for c in commits if c.get("focal")]
    if len(focal) > 2:
        out.append(
            Finding(
                "LR-Y-git-graph-001",
                f"{len(focal)} focal commits; a git graph highlights at most two",
                pointer=f"/{BLOCK}/commits",
                fix="keep focal on the hotfix and the tagged release only",
            )
        )
    bad_ref = False
    for i, c in enumerate(commits):
        if c["lane"] not in lane_index:
            bad_ref = True
            out.append(
                Finding(
                    "LR-Y-git-graph-002",
                    f"commit {c['id']!r} is on unknown lane {c['lane']!r}",
                    pointer=f"/{BLOCK}/commits/{i}/lane",
                    fix=f"use one of: {', '.join(lane_index)}",
                )
            )
        refs = [("parent", c["parent"])] if "parent" in c else []
        refs += [(f"merge/{j}", p) for j, p in enumerate(c.get("merge", []))]
        for key, ref in refs:
            if ref not in by_id or ref == c["id"]:
                bad_ref = True
                out.append(
                    Finding(
                        "LR-Y-git-graph-002",
                        f"commit {c['id']!r} names parent {ref!r}, which is not another commit",
                        pointer=f"/{BLOCK}/commits/{i}/{key}",
                        fix="name an earlier commit id",
                    )
                )
        if "parent" in c and "merge" in c:
            out.append(
                Finding(
                    "LR-Y-git-graph-005",
                    f"merge commit {c['id']!r} also sets parent; a merge has exactly its two merge parents",
                    pointer=f"/{BLOCK}/commits/{i}/parent",
                    fix="drop parent",
                )
            )
    seen: dict[tuple[str, int], str] = {}
    for i, c in enumerate(commits):
        cell = (c["lane"], c["column"])
        if cell in seen:
            out.append(
                Finding(
                    "LR-Y-git-graph-003",
                    f"commits {seen[cell]!r} and {c['id']!r} share lane {c['lane']!r} "
                    f"and column {c['column']}",
                    pointer=f"/{BLOCK}/commits/{i}/column",
                    fix="move one commit to a free column; the grid is the claim",
                )
            )
        seen[cell] = c["id"]
    if bad_ref:
        return out
    for i, c in enumerate(commits):
        for key, ref in ([("parent", c["parent"])] if "parent" in c else []) + [
            (f"merge/{j}", p) for j, p in enumerate(c.get("merge", []))
        ]:
            if by_id[ref]["column"] >= c["column"]:
                out.append(
                    Finding(
                        "LR-Y-git-graph-004",
                        f"parent {ref!r} (column {by_id[ref]['column']}) is not earlier than "
                        f"{c['id']!r} (column {c['column']})",
                        pointer=f"/{BLOCK}/commits/{i}/{key}",
                        fix="parents sit on strictly earlier columns; connectors never run right to left",
                    )
                )
        merge = c.get("merge", [])
        if merge and (merge[0] == merge[1] or by_id[merge[0]]["lane"] == by_id[merge[1]]["lane"]):
            out.append(
                Finding(
                    "LR-Y-git-graph-005",
                    f"merge {c['id']!r} needs two parents on different lanes",
                    pointer=f"/{BLOCK}/commits/{i}/merge",
                    fix="name the last commit of each branch being joined",
                )
            )
    # Every commit but the root (first commit on the trunk) has a parent.
    trunk = [c for c in commits if c["lane"] == lanes[0]["id"]]
    root = min(trunk, key=lambda c: c["column"])["id"] if trunk else ""
    if not trunk:
        out.append(
            Finding(
                "LR-Y-git-graph-006",
                f"no commit on the trunk lane {lanes[0]['id']!r}",
                pointer=f"/{BLOCK}/lanes/0",
                fix="list main / trunk first and put the root commit on it",
            )
        )
    links = _links(commits, lane_index)
    has_parent = {lk.dst for lk in links}
    for i, c in enumerate(commits):
        if c["id"] != root and c["id"] not in has_parent:
            out.append(
                Finding(
                    "LR-Y-git-graph-006",
                    f"commit {c['id']!r} starts lane {c['lane']!r} without a branch point",
                    pointer=f"/{BLOCK}/commits/{i}",
                    fix="set parent to the commit the branch was cut from",
                )
            )
    for i, ln in enumerate(lanes):
        if not any(c["lane"] == ln["id"] for c in commits):
            out.append(
                Finding(
                    "LR-Y-git-graph-010",
                    f"lane {ln['id']!r} has no commits",
                    pointer=f"/{BLOCK}/lanes/{i}",
                    severity="warn",
                    fix="remove the empty lane",
                )
            )
    if any(f.severity == "error" for f in out):
        return out
    # Geometry: connectors never share a run and never touch a third commit.
    pos = {c["id"]: (c["column"], lane_index[c["lane"]]) for c in commits}
    segs = [(lk, s) for lk in links for s in _segments(lk, pos)]
    reported: set[tuple[str, str]] = set()
    for a in range(len(segs)):
        for b in range(a + 1, len(segs)):
            la, sa = segs[a]
            lb, sb = segs[b]
            pair = (f"{la.src}>{la.dst}", f"{lb.src}>{lb.dst}")
            if la is lb or pair in reported or not _shared(sa, sb):
                continue
            reported.add(pair)
            out.append(
                Finding(
                    "LR-Y-git-graph-007",
                    f"connectors {la.src} → {la.dst} and {lb.src} → {lb.dst} share a run",
                    pointer=f"/{BLOCK}/commits/{commits.index(by_id[lb.dst])}",
                    fix="cut the branch from a later commit, or move the merge one column later",
                )
            )
    for lk, s in segs:
        for c in commits:
            if c["id"] in (lk.src, lk.dst):
                continue
            if _on(s, (float(pos[c["id"]][0]), float(pos[c["id"]][1]))):
                out.append(
                    Finding(
                        "LR-Y-git-graph-007",
                        f"connector {lk.src} → {lk.dst} runs through commit {c['id']!r}",
                        pointer=f"/{BLOCK}/commits/{commits.index(by_id[lk.dst])}",
                        fix="move the merge (or the commit) one column later",
                    )
                )
                break
    used = _sides(links, pos)
    for i, c in enumerate(commits):
        sides = used.get(c["id"], set())
        if c.get("tag") and "top" in sides:
            out.append(
                Finding(
                    "LR-Y-git-graph-008",
                    f"tag on {c['id']!r} sits on a connector entering from above",
                    pointer=f"/{BLOCK}/commits/{i}/tag",
                    severity="warn",
                    fix="tag the commit before the merge, or reorder lanes",
                )
            )
        if c.get("label") and "bottom" in sides and ("top" in sides or c.get("tag")):
            out.append(
                Finding(
                    "LR-Y-git-graph-008",
                    f"label of {c['id']!r} has no free side: connectors or a tag above and below",
                    pointer=f"/{BLOCK}/commits/{i}/label",
                    severity="warn",
                    fix="drop the label; name the merge, the hotfix or the tag, not every commit",
                )
            )
    if spec.raw.get("nodes") or spec.raw.get("edges"):
        out.append(
            Finding(
                "LR-Y-git-graph-009",
                "free nodes or edges in a git graph",
                pointer="/edges" if spec.raw.get("edges") else "/nodes",
                fix="put commits in gitGraph.commits; parents (parent / merge) draw the connectors",
            )
        )
    return out


def size(spec: Spec, ramp: dict[str, Any]) -> dict[str, PNode]:
    return {
        n.id: PNode(
            node=n, box=Box(0, 0, 2 * R, 2 * R), shape="ellipse", treatment="focal" if n.focal else "backend"
        )
        for n in spec.nodes
    }


def legend_items(page: Page) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    if not any(pn.node.focal for pn in page.nodes.values()):
        return [], []
    label = str(_block(page.spec).get("focalLabel", "Highlight")).upper()
    return [("focal", label), ("backend", "COMMIT")], []


# ---------------------------------------------------------------- layout


def _dot_style(page: Page, focal: bool, label_side: str) -> str:
    theme = kit.theme_of(page)
    c = "accent" if focal else "ink"
    pairs: styles.Style = [
        ("html", "1"),
        ("whiteSpace", "nowrap"),
        ("fillColor", theme.c(c)),
        ("strokeColor", theme.c(c)),
        ("strokeWidth", "1"),
        ("perimeter", "ellipsePerimeter"),
        ("shadow", "0"),
        ("fontFamily", theme.font("mono")),
        ("fontSize", str(LABEL_PX)),
        ("fontColor", theme.c("accent" if focal else "muted")),
        ("labelPosition", "center"),
        ("align", "center"),
    ]
    if label_side == "top":
        pairs += [("verticalLabelPosition", "top"), ("verticalAlign", "bottom"), ("spacingBottom", "6")]
    else:
        pairs += [("verticalLabelPosition", "bottom"), ("verticalAlign", "top"), ("spacingTop", "6")]
    return styles.render("ellipse", pairs)


def layout(page: Page, area: Box, fit: bool) -> None:
    theme = kit.theme_of(page)
    spec = page.spec
    block, lanes, commits = _block(spec), _lanes(spec), _commits(spec)
    lane_index = {ln["id"]: i for i, ln in enumerate(lanes)}
    pos = {c["id"]: (c["column"], lane_index[c["lane"]]) for c in commits}
    links = _links(commits, lane_index)
    used = _sides(links, pos)
    name_px = int(page.ramp["node"])
    label_w = kit.ceil4(max(kit.width(ln.get("label", ln["id"]), name_px, "mono") for ln in lanes))
    gutter = label_w + 48
    max_col = max(c["column"] for c in commits)
    tag_w = {
        c["id"]: kit.ceil4(kit.width(c["tag"], LABEL_PX, "mono") + 16) // 8 * 8 + 8
        for c in commits
        if c.get("tag")
    }
    lab_w = {
        c["id"]: kit.ceil4(kit.width(c["label"], LABEL_PX, "mono") + 4) for c in commits if c.get("label")
    }
    right_pad = max([w / 2 for w in [*tag_w.values(), *lab_w.values()]] + [float(RING)])
    if fit or max_col == 0:
        pitch = COL_MAX
    else:
        pitch = int(min(COL_MAX, (area.w - gutter - right_pad) / max_col) // 4 * 4)
    if pitch < COL_MIN:
        raise kit.over_capacity(
            f"{max_col + 1} columns need a {COL_MIN}px pitch; the content area allows {pitch}px",
            "use doc-wide or fit, or split into an overview plus a zoom",
            pointer=f"/{BLOCK}/commits",
        )
    n = len(lanes)
    lane_pitch = PITCH_WIDE if n <= 3 else PITCH_TIGHT
    height = CUE_H + TAG_ROOM + (n - 1) * lane_pitch + BOTTOM_ROOM
    if not fit and height > area.h and lane_pitch > PITCH_TIGHT:
        lane_pitch = PITCH_TIGHT
        height = CUE_H + TAG_ROOM + (n - 1) * lane_pitch + BOTTOM_ROOM
    if not fit and height > area.h:
        raise kit.over_capacity(
            f"{n} lanes need {height}px; the content area is {area.h:.0f}px tall",
            "use a taller preset or fit, or fewer lanes",
            pointer=f"/{BLOCK}/lanes",
        )
    width = gutter + max_col * pitch + right_pad
    x0 = kit.round4(area.x + (0 if fit else max(0.0, (area.w - width) / 2)))
    top = kit.round4(area.y + (0 if fit else (area.h - height) / 2))
    col0 = x0 + gutter
    lane0 = top + CUE_H + TAG_ROOM

    def cx(col: int) -> float:
        return float(col0 + col * pitch)

    def cy(lane: int) -> float:
        return float(lane0 + lane * lane_pitch)

    # Label boxes must not collide (tags above, labels below / above each dot).
    boxes: list[tuple[str, Box]] = []
    sides_for_label: dict[str, str] = {}
    for c in commits:
        x, y = cx(c["column"]), cy(lane_index[c["lane"]])
        if c["id"] in tag_w:
            w = tag_w[c["id"]]
            boxes.append((c["id"], Box(x - w / 2, y - R - 12 - TAG_H, w, TAG_H)))
        if c["id"] in lab_w:
            s = used.get(c["id"], set())
            side = "top" if "bottom" in s and "top" not in s and c["id"] not in tag_w else "bottom"
            sides_for_label[c["id"]] = side
            w = lab_w[c["id"]]
            ly = y - R - 6 - 12 if side == "top" else y + R + 6
            boxes.append((c["id"], Box(x - w / 2, ly, w, 12)))
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if boxes[i][1].inflate(2).intersects(boxes[j][1]):
                raise kit.over_capacity(
                    f"labels of {boxes[i][0]!r} and {boxes[j][0]!r} collide at a {pitch}px column pitch",
                    "shorten the labels or tags, leave a column between them, or use a wider preset",
                    pointer=f"/{BLOCK}/commits",
                )

    # Cue, lane names and rails.
    page.extras.append(
        ExtraCell(
            "time-cue",
            "axis-label",
            Box(col0 - 4, top, 96, 16),
            label=kit.tracked("TIME →", 0.14),
            html=True,
            style=kit.text_style(theme, family="mono", size=8, color="soft", align="left"),
        )
    )
    for k, ln in enumerate(lanes):
        y = cy(k)
        page.extras.append(
            ExtraCell(
                f"lane-{ln['id']}",
                "lane-label",
                Box(x0, y - 12, label_w, 24),
                label=ln.get("label", ln["id"]),
                style=kit.text_style(
                    theme, family="mono", size=name_px, color="muted", bold=True, align="right"
                ),
                user={"dd-lane": ln["id"]},
            )
        )
        cols = [c["column"] for c in commits if c["lane"] == ln["id"]]
        if cols and max(cols) > min(cols):
            page.extras.append(
                ExtraCell(
                    f"rail-{ln['id']}",
                    "rail",
                    Box(cx(min(cols)), y - 4, cx(max(cols)) - cx(min(cols)), 8),
                    style=kit.line_style(theme, ("ink", 0.12), 0.8),
                    z="back",
                    user={"dd-lane": ln["id"]},
                )
            )

    # Commits.
    for c in commits:
        pn = page.nodes[c["id"]]
        x, y = cx(c["column"]), cy(lane_index[c["lane"]])
        pn.box = Box(x - R, y - R, 2 * R, 2 * R)
        focal = bool(c.get("focal"))
        pn.style = _dot_style(page, focal, sides_for_label.get(c["id"], "bottom"))
        pn.label = kit.esc(c.get("label", ""))
        if "merge" in c:
            page.extras.append(
                ExtraCell(
                    f"{c['id']}-ring",
                    "merge-ring",
                    Box(x - RING, y - RING, 2 * RING, 2 * RING),
                    style=kit.ellipse_style(
                        theme, fill="none", stroke="accent" if focal else "ink", stroke_width=1.0
                    ),
                    user={"dd-commit": c["id"]},
                )
            )
        if c.get("tag"):
            w = tag_w[c["id"]]
            page.extras.append(
                ExtraCell(
                    f"{c['id']}-tag",
                    "tag",
                    Box(x - w / 2, y - R - 12 - TAG_H, w, TAG_H),
                    label=c["tag"],
                    style=kit.box_style(
                        theme,
                        fill="paper",
                        stroke="ink",
                        radius=2,
                        extra=[
                            ("fontFamily", theme.font("mono")),
                            ("fontSize", str(LABEL_PX)),
                            ("fontStyle", "1"),
                            ("fontColor", theme.c("ink")),
                        ],
                    ),
                    user={"dd-tag": c["tag"], "dd-commit": c["id"]},
                )
            )

    # Connectors (pre-routed, no arrowheads: the grid already says "later").
    by_edge = {(pe.edge.src, pe.edge.dst): pe for pe in page.edges}
    for lk in links:
        pe = by_edge.get((lk.src, lk.dst))
        if pe is None:
            continue
        _route(pe, lk, page.nodes[lk.src].box, page.nodes[lk.dst].box)
        pe.style_overrides = [
            ("endArrow", "none"),
            ("endFill", "0"),
            ("rounded", "0"),
            ("strokeWidth", "1.2"),
        ]
    page.prerouted = True

    note = block.get("note", "")
    if note:
        page.extras.append(
            ExtraCell(
                "note",
                "note",
                Box(
                    col0 - 4,
                    kit.round4(cy(n - 1) + BOTTOM_ROOM - 4),
                    max(240, kit.ceil4(kit.width(note, 13, "serif") + 8)),
                    20,
                ),
                label=note,
                style=kit.text_style(
                    theme, family="callout", size=13, color="muted", italic=True, align="left"
                ),
            )
        )


def _route(pe: PEdge, lk: Link, s: Box, d: Box) -> None:
    if lk.kind == "same":
        pe.src_port = Port("right", s.right, s.cy, 1.0, 0.5)
        pe.dst_port = Port("left", d.x, d.cy, 0.0, 0.5)
        pe.path = [(s.right, s.cy), (d.x, d.cy)]
    elif lk.kind == "branch":
        down = d.cy > s.cy
        sy = s.bottom if down else s.y
        pe.src_port = Port("bottom" if down else "top", s.cx, sy, 0.5, 1.0 if down else 0.0)
        pe.dst_port = Port("left", d.x, d.cy, 0.0, 0.5)
        pe.path = [(s.cx, sy), (s.cx, d.cy), (d.x, d.cy)]
    else:
        up = s.cy > d.cy  # source lane below the merge: enter the merge from below
        dy = d.bottom if up else d.y
        pe.src_port = Port("right", s.right, s.cy, 1.0, 0.5)
        pe.dst_port = Port("bottom" if up else "top", d.cx, dy, 0.5, 1.0 if up else 0.0)
        pe.path = [(s.right, s.cy), (d.cx, s.cy), (d.cx, dy)]


def lint(page: DrawPage, ctx: Context) -> list[Finding]:
    focal = [
        c
        for c in page.cells.values()
        if c.attrs.get("dd-role") == "commit"
        and c.attrs.get("dd-focal") == "1"
        and c.attrs.get("dd-deco") != "1"
    ]
    if len(focal) > 2:
        return [Finding("LR-Y-git-graph-001", f"{len(focal)} focal commits; at most two", cell=focal[2].id)]
    return []
