"""Page legend with custom keys (ADR 0015): layout, emission and LR-L001."""

from __future__ import annotations

import copy
import xml.etree.ElementTree as ET

import pytest

from ddraw.ir import Box, Legend, LegendEntry, LegendSwatch
from ddraw.layout import kit
from ddraw.layout import page as page_mod
from ddraw.layout.types import module_for
from ddraw.pipeline import build
from helpers import example


def _users(xml: str) -> dict[str, ET.Element]:
    return {u.get("id", ""): u for u in ET.fromstring(xml).iter("UserObject")}


def test_place_matches_builtin_geometry_and_wraps() -> None:
    builtin = Legend([LegendEntry("focal", "FOCAL"), LegendEntry("async", "ASYNC", kind="edge")])
    items, note, rows = page_mod.place(builtin, 40, 1000, 400)
    assert rows == 1 and note is None
    sw, text = items[0].swatches[0], items[0].text
    assert (sw.x, sw.y, sw.w, sw.h) == (112, 420, 20, 8)  # x0 + 72, one row under the rule
    assert text is not None and (text.x, text.y) == (140, 416)  # 8px after the swatch
    assert items[1].id == "legend-edge-async"

    many = Legend([LegendEntry(f"k{i}", f"series {i}", [LegendSwatch("x", 12, 12)]) for i in range(12)])
    items, _, rows = page_mod.place(many, 40, 600, 400)
    assert rows > 1
    for it in items:
        assert it.text is not None and it.text.x % 4 == 0 and it.text.y % 4 == 0


def test_note_goes_right_on_the_last_row_or_wraps() -> None:
    lg = Legend([LegendEntry("a", "A", [LegendSwatch("x")])], note="a short note")
    _, note, rows = page_mod.place(lg, 40, 1000, 400)
    assert note is not None and rows == 1 and note.right == 1000
    _, note, rows = page_mod.place(lg, 40, 220, 400)
    assert note is not None and rows == 2


def test_legacy_tuple_is_still_a_legend() -> None:
    lg = page_mod.as_legend(([("focal", "FOCAL")], [("accent", "PRIMARY PATH")]))
    assert [(e.key, e.kind) for e in lg.entries] == [("focal", "node"), ("accent", "edge")]


def _custom(page: object) -> Legend:
    theme = kit.theme_of(page)  # type: ignore[arg-type]
    return Legend(
        [
            LegendEntry("focal", "Focal"),  # built-in swatches: they cover the treatments (LR-L001)
            LegendEntry("backend", "Step"),
            LegendEntry(
                "curve",
                "Sentiment curve",
                [
                    LegendSwatch(
                        kit.polyline_style(theme, "muted", 1.5), 24, 8, points=[(0, 8), (12, 0), (24, 4)]
                    )
                ],
            ),
            LegendEntry(
                "trough",
                "Trough",
                [
                    LegendSwatch(
                        kit.line_style(theme, "accent", 1.5),
                        overlay=[(Box(6, 0, 8, 8), kit.ellipse_style(theme, fill="accent", stroke="none"))],
                    )
                ],
            ),
            LegendEntry("ramp", "High", [LegendSwatch(kit.box_style(theme), 12, 12)] * 3, prefix="Low"),
            LegendEntry("pk", "Primary key", [LegendSwatch(kit.text_style(theme), 24, 16, label="PK")]),
        ],
        note="positions are illustrative",
    )


def test_custom_keys_are_emitted_and_lint_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = module_for("steps")
    monkeypatch.setattr(mod, "legend_items", _custom, raising=False)
    result = build(example("steps"))
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    users = _users(result.xml)
    curve = users["dd-legend-curve"]
    cell = curve.find("mxCell")
    assert cell is not None and cell.get("edge") == "1" and curve.get("dd-legend-key") == "curve"
    assert curve.get("dd-deco") == "1" and curve.get("dd-legend-custom") == "1"
    assert "dd-legend-trough-o1" in users  # the dot drawn over the line
    assert "dd-legend-ramp-3" in users and "dd-legend-ramp-prefix" in users
    assert users["dd-legend-pk"].get("label") == "PK"
    assert users["dd-legend-note"].get("label") == "positions are illustrative"


def test_layout_legend_replaces_the_hook_result(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = module_for("steps")
    assert mod is not None
    orig = mod.layout

    def layout(page, area, fit):  # type: ignore[no-untyped-def]
        late = LegendEntry("late", "Decided by layout", [LegendSwatch(kit.box_style(kit.theme_of(page)))])
        lg = Legend([LegendEntry("focal", "Focal"), LegendEntry("backend", "Step"), late])
        reserve = page_mod.legend_reserve(page, lg)
        assert reserve == 24 + 20 + 16
        orig(page, Box(area.x, area.y, area.w, area.h - reserve), fit)
        page.layout_legend = lg

    monkeypatch.setattr(mod, "layout", layout)
    monkeypatch.setattr(mod, "legend_items", lambda page: Legend(), raising=False)
    result = build(example("steps"))
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    assert "dd-legend-late" in _users(result.xml)


def test_l001_ignores_custom_keys_but_still_wants_treatments(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = module_for("architecture")
    base = build(example("architecture"))
    auto = page_mod.legend_items(base.page)
    assert len(auto.entries) > 1

    def only_custom(page: object) -> Legend:
        return Legend([LegendEntry("curve", "A custom mark", [LegendSwatch("line;html=1;")])])

    monkeypatch.setattr(mod, "legend_items", only_custom, raising=False)
    codes = [f.message for f in build(example("architecture")).findings if f.code == "LR-L001"]
    assert codes and "legend misses" in codes[0] and "curve" not in codes[0]

    def plus_custom(page: object) -> Legend:
        lg = page_mod.as_legend(([(e.key, e.label) for e in auto.entries if e.kind == "node"], []))
        edges = [e for e in auto.entries if e.kind == "edge"]
        return Legend(
            [*lg.entries, *edges, LegendEntry("curve", "A custom mark", [LegendSwatch("line;html=1;")])]
        )

    monkeypatch.setattr(mod, "legend_items", plus_custom, raising=False)
    assert not [f for f in build(example("architecture")).findings if f.code == "LR-L001"]


def test_bottom_callout_stays_above_a_layout_legend() -> None:
    data = copy.deepcopy(example("treemap"))
    first = build(copy.deepcopy(data))
    data["callouts"] = [
        {"text": "Callout at the bottom", "target": next(iter(first.page.nodes)), "corner": "br"}
    ]
    result = build(data)
    assert [f.human() for f in result.findings if f.severity in ("error", "warn")] == []
    rule, (callout, _) = result.page.legend_rule, result.page.callouts[0]
    assert rule is not None and callout.box.bottom <= rule.y
