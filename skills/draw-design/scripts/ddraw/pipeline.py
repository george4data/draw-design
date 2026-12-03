"""validate → theme → size → layout → route → page → emit → lint (PRD §7.3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ddraw import registry
from ddraw.emit import mxgraph
from ddraw.errors import DDError, Finding
from ddraw.ir import Box, Page, PEdge, TextItem
from ddraw.layout import page as page_mod
from ddraw.layout import sizing
from ddraw.layout.types import hook
from ddraw.lint.runner import lint_text
from ddraw.route import router
from ddraw.spec.model import Spec
from ddraw.spec.validate import validate
from ddraw.text.measure import ceil4, width
from ddraw.theme.model import Theme, load_theme
from ddraw.theme.resolve import profile_path, resolve

VIRTUAL = 4000


@dataclass
class BuildResult:
    xml: str
    page: Page
    theme: Theme
    findings: list[Finding] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(f.severity == "error" for f in self.findings)


def pick_theme(spec: Spec, *, project: Path | None, theme_path: Path | None, profile: str | None) -> Theme:
    if theme_path:
        return load_theme(theme_path)
    slug = profile or spec.theme_ref.get("profile")
    if spec.theme_ref.get("path") and project:
        return load_theme((project / spec.theme_ref["path"]).resolve())
    if slug and slug != "default":
        p = profile_path(slug)
        if p is None or not p.is_file():
            raise DDError(
                [Finding("THEME-002", f"profile {slug!r} not found", fix="run: ddraw profile list")]
            )
        return load_theme(p)
    if slug == "default":
        return load_theme(None)
    if project is not None:
        res = resolve(project)
        if res.status in ("profile", "custom-unsaved") and res.path:
            return load_theme(res.path)
    return load_theme(None)


def resolve_theme_for(project: Path | None, profile: str | None = None) -> Theme:
    """Theme for operations without a spec (import, library): profile > project marker > default."""
    if profile and profile != "default":
        p = profile_path(profile)
        if p is None or not p.is_file():
            raise DDError(
                [Finding("THEME-002", f"profile {profile!r} not found", fix="run: ddraw profile list")]
            )
        return load_theme(p)
    if project is not None and profile != "default":
        res = resolve(project)
        if res.status in ("profile", "custom-unsaved") and res.path:
            return load_theme(res.path)
    return load_theme(None)


def compose(spec: Spec, theme: Theme) -> Page:
    presets = registry.presets()
    preset = dict(presets["presets"][spec.size])
    ramp = dict(presets["ramps"][preset["ramp"]])
    info = registry.types()[spec.type]
    direction = spec.direction or info.default_direction
    fit = spec.size == "fit"
    safe = int(preset["safe"])
    fw, fh = (VIRTUAL, VIRTUAL) if fit else (preset["width"], preset["height"])
    frame = Box(0, 0, fw, fh)
    page = Page(spec=spec, preset=preset, ramp=ramp, direction=direction, frame=frame, content=frame)
    page.theme = theme
    type_size = hook(spec.type, "size")
    type_layout = hook(spec.type, "layout")
    page.nodes = type_size(spec, ramp) if callable(type_size) else sizing.size_nodes(spec.nodes, ramp)
    page.edges = [PEdge(edge=e) for e in spec.edges]
    content_top = page_mod.header(page)
    lg = page_mod.legend_items(page)
    has_legend = spec.legend and bool(lg.entries)
    rows = page_mod.legend_rows(lg, page, fw if not fit else 1280) if has_legend else 0
    strip = page_mod.strip_height(rows)
    bottom = fh - safe - (strip + 16 if has_legend else 0)
    if spec.callouts:
        content_top += 24
    if any(c.corner in ("bl", "br") for c in spec.callouts):
        bottom -= 28  # room for a bottom-corner callout inside the safe area, legend or not
    area = Box(safe, content_top, fw - 2 * safe, bottom - content_top)
    page.content = area
    if not callable(type_layout):
        raise DDError([Finding("LAYOUT-000", f"type {spec.type!r} has no layout module yet")])
    type_layout(page, area, fit)
    if page.layout_legend is not None:  # keys that depend on the layout (the module reserved room)
        lg = page.layout_legend
        has_legend = spec.legend and bool(lg.entries)
        strip = page_mod.strip_height(page_mod.legend_rows(lg, page, fw)) if has_legend and not fit else 0
        if strip and any(c.corner in ("bl", "br") for c in spec.callouts):
            # bottom callouts hang under page.content: keep them above the strip the module reserved
            page.content = Box(area.x, area.y, area.w, min(area.h, fh - safe - strip - 16 - 28 - area.y))
    if fit:
        boxes = [pn.box for pn in page.nodes.values()] + [z.box for z in page.zones.values()]
        boxes += [x.box for x in page.extras if not x.parent]
        if page.prerouted:  # self-routed edges and their labels may reach past the nodes
            boxes += [Box(px, py, 0, 0) for pe in page.edges for px, py in pe.path]
            boxes += [pe.label_box for pe in page.edges if pe.label_box is not None]
        right = max(b.right for b in boxes)
        lowest = max(b.bottom for b in boxes)
        title_w = max((t.box.right for t in page.texts), default=0)
        fw = ceil4(max(right, title_w) + safe)
        if has_legend:
            fw = max(fw, min(ceil4(safe + page_mod.legend_natural_width(lg) + safe), 1280))
            strip = page_mod.strip_height(page_mod.legend_rows(lg, page, fw))
        fh = ceil4(lowest + 24 + strip + safe)
        page.frame = Box(0, 0, fw, fh)
        page.content = Box(safe, content_top, fw - 2 * safe, lowest - content_top)
    if not page.prerouted:
        router.route(page.edges, page.nodes, page.frame.inflate(-8), page.direction, ramp, mode=info.routing)
    if has_legend:
        page_mod.legend(lg, page, page.frame.h - safe - strip)
    for i, c in enumerate(spec.callouts):
        tw = ceil4(width(c.text, 14, "serif") + 8)
        right = c.corner in ("tr", "br")
        x = page.frame.right - safe - tw if right else page.frame.x + safe
        y = page.content.y - 28 if c.corner in ("tl", "tr") else page.content.bottom + 4
        page.callouts.append(
            (
                TextItem(
                    f"callout-{i + 1}", "callout", c.text, Box(x, y, tw, 20), "right" if right else "left"
                ),
                c.target,
            )
        )
    return page


def build(
    data: dict[str, Any],
    *,
    project: Path | None = None,
    theme_path: Path | None = None,
    profile: str | None = None,
    run_lint: bool = True,
) -> BuildResult:
    spec, findings = validate(data)
    if spec is None:
        raise DDError(findings)
    theme = pick_theme(spec, project=project, theme_path=theme_path, profile=profile)
    page = compose(spec, theme)
    xml = mxgraph.write(page, theme)
    if run_lint:
        findings.extend(lint_text(xml, theme, "<build>"))
    return BuildResult(xml=xml, page=page, theme=theme, findings=findings)
