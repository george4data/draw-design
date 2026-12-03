"""Layout engines wrapped as type-module `layout(page, area, fit)` hooks.

A type module that is "an engine plus conventions" assigns one of these (``layout = engines.lanes``)
or calls it from its own `layout`. The layered and tree adapters retry in the type's other
direction when the default does not fit and the spec did not pin one.
"""

from __future__ import annotations

from collections.abc import Callable

from ddraw import registry
from ddraw.errors import DDError
from ddraw.ir import Box, Page
from ddraw.layout import bands as bands_engine
from ddraw.layout import lanes as lanes_engine
from ddraw.layout import layered as layered_engine
from ddraw.layout import sequence as sequence_engine
from ddraw.layout import sizing
from ddraw.layout import tree as tree_engine
from ddraw.spec.model import Spec

Bias = Callable[[Spec, str], dict[str, float]]


def bands(page: Page, area: Box, fit: bool) -> None:
    bands_engine.layout(page.spec, page.nodes, area, page.ramp, fit)


def lifelines(page: Page, area: Box, fit: bool) -> None:
    sequence_engine.layout(page, area, fit)


def lanes(page: Page, area: Box, fit: bool) -> None:
    page.zones = lanes_engine.layout(page.spec, page.nodes, area, page.ramp, fit)


def tree(page: Page, area: Box, fit: bool) -> None:
    spec = page.spec
    try:
        tree_engine.layout(spec, page.nodes, area, page.direction, fit)
    except DDError:
        info = registry.types()[spec.type]
        alt = next((d for d in info.directions if d != page.direction), "")
        if spec.direction or not alt:
            raise
        page.direction = alt
        tree_engine.layout(spec, page.nodes, area, alt, fit)


def _no_bias(spec: Spec, direction: str) -> dict[str, float]:
    return {}


def layered(page: Page, area: Box, fit: bool, bias: Bias = _no_bias) -> None:
    spec, ramp = page.spec, page.ramp
    try:
        page.zones = layered_engine.layout(
            spec, page.nodes, area, page.direction, ramp, fit=fit, bias=bias(spec, page.direction)
        )
    except DDError as exc:
        info = registry.types()[spec.type]
        alt = next((d for d in info.directions if d != page.direction), "")
        if spec.direction or not alt or not any(f.code == "LAYOUT-001" for f in exc.findings):
            raise
        page.direction = alt
        page.nodes = sizing.size_nodes(spec.nodes, ramp)
        for e in spec.edges:  # undo side hints the first attempt's conventions set
            e.from_side = next(
                (
                    x["fromSide"]
                    for i, x in enumerate(spec.raw.get("edges", []))
                    if i == e.index and "fromSide" in x
                ),
                "",
            )
        try:
            page.zones = layered_engine.layout(
                spec, page.nodes, area, alt, ramp, fit=fit, bias=bias(spec, alt)
            )
        except DDError as exc2:
            exc2.findings[0].message += f" (also tried {info.default_direction})"
            raise
