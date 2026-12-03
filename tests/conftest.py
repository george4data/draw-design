from __future__ import annotations

from pathlib import Path

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--update-golden", action="store_true", help="rewrite golden .drawio files")


@pytest.fixture
def update_golden(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--update-golden"))


@pytest.fixture
def planned_sankey(monkeypatch: pytest.MonkeyPatch) -> str:
    """Every registry type ships now; pretend sankey is still planned to test that path."""
    import dataclasses

    from ddraw import registry

    real = registry.types()
    fake = {**real, "sankey": dataclasses.replace(real["sankey"], status="planned")}
    monkeypatch.setattr(registry, "types", lambda: fake)
    return "sankey"


@pytest.fixture(autouse=True)
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "dd-home"
    monkeypatch.setenv("DRAW_DESIGN_HOME", str(home))
    return home
