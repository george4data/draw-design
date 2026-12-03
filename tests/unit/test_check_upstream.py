"""scripts/check-upstream.py: new / planned / changed upstream types."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_upstream", ROOT / "scripts" / "check-upstream.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _upstream(tmp: Path, slugs: dict[str, str]) -> Path:
    refs = tmp / "skills" / "diagram-design" / "references"
    shots = tmp / "docs" / "screenshots"
    refs.mkdir(parents=True)
    shots.mkdir(parents=True)
    for slug, text in slugs.items():
        (refs / f"type-{slug}.md").write_text(text, encoding="utf-8")
        (shots / f"{slug}.png").write_bytes(b"png")
    (shots / "quadrant-consultant.png").write_bytes(b"png")
    return tmp


def test_reports_new_planned_and_changed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _script()
    up = _upstream(tmp_path / "up", {"bar": "v1", "brand-new-type": "x"})
    lock = tmp_path / "lock.json"
    monkeypatch.setattr(mod, "LOCK", lock)
    lock.write_text(json.dumps({"types": {"bar": {"reference": mod.sha(Path("/nonexistent")) or "old"}}}))
    r = mod.report(up)
    assert r["new"] == ["brand-new-type"]
    assert {"slug": "bar", "changed": ["reference"]} in r["changed"]
    assert "quadrant-consultant" in r["screenshots_without_type"]
    assert mod.main(["--upstream", str(up)]) == 1


def test_missing_checkout_is_a_usage_error(tmp_path: Path) -> None:
    assert _script().main(["--upstream", str(tmp_path / "nope")]) == 2
