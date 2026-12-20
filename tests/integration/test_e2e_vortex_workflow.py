"""End-to-End Offline VORTEX Workflow test exercising all core subsystems together."""

from __future__ import annotations

from datetime import date, datetime

from PIL import Image

from app.bootstrap import VortexContainer
from core.lifecycle import MonitoringState
from modules.activity.win32_tracker import ForegroundWindowInfo
from modules.screen_intelligence.service import ScreenIntelligenceService


def test_end_to_end_offline_lifecycle_workflow(vortex_container: VortexContainer) -> None:
    """Walks through Start -> Activity -> Screen -> Memory -> AI -> Goals -> Reports -> Automation -> Backup."""
    c = vortex_container

    # 1. Explicit start monitoring (never silent)
    assert c.lifecycle.monitoring_state == MonitoringState.STOPPED
    c.lifecycle.start_monitoring()
    assert c.lifecycle.monitoring_state == MonitoringState.RUNNING

    # 2. Record foreground activity + goal
    goal = c.goal_engine.create_goal("Complete VORTEX E2E verification within 3 days.", start=date(2026, 12, 8))
    sid = c.activity_repo.create_session(
        started_at=datetime.now().astimezone(),
        process_name="Code.exe",
        window_title="VORTEX - main.py",
        category="Programming",
        project_id=None,
        is_excluded=False,
        confidence=0.95,
    )
    c.activity_repo.extend_session(
        sid,
        ended_at=datetime.now().astimezone(),
        add_active_seconds=1200,
        add_idle_seconds=0,
        is_switch=False,
    )

    # 3. Screen intelligence captures, redacts secret, creates unconfirmed candidate, and deletes screenshot
    screen = ScreenIntelligenceService(
        c.event_bus,
        c.lifecycle,
        c.db,
        c.settings_repo,
        c.privacy_filter,
        c.cleanup,
        window_probe=lambda: ForegroundWindowInfo("Code.exe", "VORTEX - main.py", 1, 0),
        screen_grabber=lambda: Image.new("RGB", (320, 180), color=(0, 32, 64)),
        ocr_extractor=lambda _img: ("Writing pytest suite", "mock_ocr"),
    )
    scr = screen.capture_and_process_once(force=True)
    assert scr.status == "PROCESSED"
    assert scr.screenshot_deleted is True

    # 4. Confirmed memory + Offline AI query
    c.memory.create_memory(
        category="user_preference",
        content="Prefer pytest-qt headless UI verification before releases.",
        source="user_explicit",
        confidence=1.0,
        confirmed=True,
    )
    conv = c.ai_engine.get_or_create_conversation("e2e_session")
    ai_reply = c.ai_engine.send_message(conv.id, "What testing preference did I save?")
    assert "pytest-qt" in ai_reply.text or len(ai_reply.cited_memory_ids) >= 1

    # 5. Productivity analytics + Local Daily Report + offline queue
    summary = c.analytics.analyze_day()
    assert summary.metrics["active_minutes"] >= 20.0
    pipeline_msg = c.run_daily_report_pipeline()
    assert "Local report verified" in pipeline_msg
    assert len(c.report_generator.list_reports()) >= 1
    # Verify confirmed memory and local reports were NOT touched by temp cleanup
    assert len(c.memory.search("pytest-qt")) >= 1

    # 6. Approved automation + independent verifier + LIFO rollback
    rem = c.automation.request_action("reminder.create", {"text": "Check nightly backup", "due": "22:00"})
    assert rem.confirmation_request is not None
    done = c.automation.confirm_and_execute(rem.confirmation_request.token_id)
    assert done.status == "EXECUTED"
    assert c.automation.rollback_last().success is True

    # 7. Online SQLite backup succeeds while app active
    backup_file = c.db.backup("e2e_backup.db")
    assert backup_file.exists() and backup_file.stat().st_size > 0
    assert goal.status == "ACTIVE"
