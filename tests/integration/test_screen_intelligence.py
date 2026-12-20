"""Integration tests for ScreenIntelligenceService exclusions, OCR redaction, and cleanup."""

from __future__ import annotations

from PIL import Image

from app.bootstrap import VortexContainer
from database.models.entities import MemoryEntry
from modules.activity.win32_tracker import ForegroundWindowInfo
from modules.screen_intelligence.service import ScreenIntelligenceService


def test_screen_intelligence_skips_sensitive_and_purges_verified(
    vortex_container: VortexContainer,
) -> None:
    win_state = {"info": ForegroundWindowInfo("1Password.exe", "Master Vault", 101, 0)}

    def grab() -> Image.Image:
        return Image.new("RGB", (640, 360), color=(20, 40, 80))

    def fake_ocr(_img: Image.Image) -> tuple[str, str]:
        return "Python FastAPI debugging refresh_token=superSecretToken999", "mock_ocr"

    svc = ScreenIntelligenceService(
        vortex_container.event_bus,
        vortex_container.lifecycle,
        vortex_container.db,
        vortex_container.settings_repo,
        vortex_container.privacy_filter,
        vortex_container.cleanup,
        window_probe=lambda: win_state["info"],
        screen_grabber=grab,
        ocr_extractor=fake_ocr,
    )

    # Disabled by default
    assert svc.is_enabled() is False
    assert svc.capture_and_process_once().status == "DISABLED"

    # Sensitive window automatically skipped even when forced
    res_sens = svc.capture_and_process_once(force=True)
    assert res_sens.status == "SKIPPED_SENSITIVE"
    assert svc.skipped_sensitive_count == 1

    # Non-sensitive window processed -> secret redacted -> candidate unconfirmed -> screenshot deleted
    win_state["info"] = ForegroundWindowInfo("Code.exe", "main.py - VORTEX", 102, 0)
    res_ok = svc.capture_and_process_once(force=True)
    assert res_ok.status == "PROCESSED"
    assert res_ok.screenshot_deleted is True
    assert "superSecretToken999" not in res_ok.extracted_summary
    assert len(list((vortex_container.cleanup.temp_dir / "screenshots").glob("*.png"))) == 0

    with vortex_container.db.session() as session:
        mem = session.query(MemoryEntry).filter(MemoryEntry.memory_type == "screen_context").first()
        assert mem is not None
        assert mem.confirmed is False
        assert "superSecretToken999" not in mem.content
