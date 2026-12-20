"""Shared pytest fixtures for isolated VORTEX tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.bootstrap import VortexContainer, bootstrap_application
from app.config import VortexSettings


@pytest.fixture()
def vortex_settings(tmp_path: Path) -> VortexSettings:
    """Create isolated settings pointing strictly to pytest tmp_path."""
    cfg = VortexSettings(
        root_dir=Path(__file__).resolve().parent.parent,
        data_dir=tmp_path / "data",
        reports_dir=tmp_path / "reports",
        logs_dir=tmp_path / "logs",
        secrets_dir=tmp_path / "secrets",
        workspace_dir=tmp_path / "workspace",
    )
    cfg.ensure_directories()
    return cfg


@pytest.fixture()
def vortex_container(vortex_settings: VortexSettings) -> VortexContainer:
    """Bootstrap an isolated container with no background polling threads."""
    container = bootstrap_application(
        settings=vortex_settings,
        start_scheduler=False,
        start_resource_polling=False,
        start_activity_polling=False,
        start_screen_polling=False,
        prefer_keyring=False,
    )
    yield container
    container.shutdown()
