"""Unit tests for VORTEX settings validation and log secret redaction."""

from __future__ import annotations

import logging

import pytest

from app.config import AIMode, VortexSettings
from app.logging_setup import configure_logging, redact_sensitive_text


def test_settings_defaults(vortex_settings: VortexSettings) -> None:
    assert vortex_settings.ai_mode == AIMode.LOCAL_FIRST
    assert vortex_settings.cloud_fallback is False
    assert vortex_settings.startup_mode == "MANUAL"
    assert vortex_settings.screen_monitoring_enabled is False
    assert vortex_settings.default_report_recipient == "dhruvdatascience18@gmail.com"
    assert vortex_settings.daily_report_time == "21:30"


def test_settings_rejects_invalid_recipient_and_time(tmp_path) -> None:
    with pytest.raises(ValueError):
        VortexSettings(root_dir=tmp_path, default_report_recipient="not-an-email")
    with pytest.raises(ValueError):
        VortexSettings(root_dir=tmp_path, daily_report_time="25:99")


def test_secret_redaction_strips_tokens(tmp_path) -> None:
    raw = (
        "Authorization: Bearer ya29.secretTokenValue refresh_token=supersecret123 client_secret: GOCSPX-abc123XYZ"
    )
    redacted = redact_sensitive_text(raw)
    assert "supersecret123" not in redacted
    assert "GOCSPX-abc123XYZ" not in redacted
    assert "ya29.secretTokenValue" not in redacted

    logs_dir = tmp_path / "logs"
    logger = configure_logging(logs_dir)
    logger.info("OAuth payload refresh_token=my_secret_value password=hunter2")
    for h in logger.handlers:
        h.flush()
        h.close()
    text = (logs_dir / "vortex.log").read_text(encoding="utf-8")
    assert "my_secret_value" not in text
    assert "hunter2" not in text
    assert "[REDACTED]" in text
    logging.shutdown()
