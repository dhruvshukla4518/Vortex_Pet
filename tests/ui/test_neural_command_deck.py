"""Headless Qt tests for Neural Command Deck: NavRail persistence, Core states, Ctrl+K safety & Gmail honesty."""

from __future__ import annotations

import os
from datetime import date, datetime
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QMessageBox

from app.bootstrap import VortexContainer
from ui.components.vortex_core import CoreVisualState
from ui.main_window import VortexMainWindow


def test_neural_nav_rail_persistence_event_driven_core_and_command_palette(
    qtbot, vortex_container: VortexContainer
) -> None:
    win = VortexMainWindow(vortex_container)
    qtbot.addWidget(win)

    # 1. NavRail starts expanded (216px) and persists collapse cleanly across window recreation
    assert win.nav_rail.is_expanded is True
    assert win.nav_rail.width() == 216
    win.nav_rail.set_reduced_motion(True)
    win.nav_rail.toggle_expanded()
    assert win.nav_rail.is_expanded is False
    assert win.nav_rail.width() == 62
    assert bool(vortex_container.settings_repo.get("nav_rail_expanded", True)) is False

    # Dynamic hardware detection check (no hardcoded vendor strings)
    prof = vortex_container.resources.profile
    assert prof.cpu_name in win.overview_page.hero_hw.text()
    assert prof.cpu_name in win.system_health_page.cpu_card.caption_label.text()

    # 2. Event-driven VORTEX Core orb states + reduced motion support
    assert win.overview_page.hero_core.core_state == CoreVisualState.IDLE
    vortex_container.event_bus.publish("voice.status", {"mic_enabled": True}, source="test")
    qtbot.waitUntil(lambda: win.overview_page.hero_core.core_state == CoreVisualState.LISTENING)
    vortex_container.event_bus.publish("ai.thinking", {"conversation_id": 1}, source="test")
    qtbot.waitUntil(lambda: win.overview_page.hero_core.core_state == CoreVisualState.THINKING)
    vortex_container.event_bus.publish("ai.speaking", {"model": "test"}, source="test")
    qtbot.waitUntil(lambda: win.overview_page.hero_core.core_state == CoreVisualState.SPEAKING)
    vortex_container.event_bus.publish("diagnostic.alert", {"message": "Simulated Error"}, source="test")
    qtbot.waitUntil(lambda: win.overview_page.hero_core.core_state == CoreVisualState.ERROR)
    for st in CoreVisualState:
        win.overview_page.hero_core.set_core_state(st, st.value)
        win.overview_page.hero_core.repaint()
    win.overview_page.hero_core.set_reduced_motion(True)
    assert win.overview_page.hero_core._timer.isActive() is False

    # 3. Command Palette (Ctrl+K) navigation & confirmation guard for emergency stop
    pal = win.create_command_palette()
    pal._apply_filter("System Health")
    assert pal.execute_selected() is True
    assert win.stack.currentWidget() is win.system_health_page

    pal_kill = win.create_command_palette()
    pal_kill._apply_filter("Emergency Stop")
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
        assert pal_kill.execute_selected() is False
    assert vortex_container.lifecycle.is_emergency_stopped is False

    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        assert pal_kill.execute_selected() is True
    assert vortex_container.lifecycle.is_emergency_stopped is True

    # 4. Gmail status accuracy: QUEUED report never shows as Delivered/Sent
    rep = vortex_container.report_generator.generate_daily_report(date(2026, 12, 10))
    vortex_container.email_delivery.enqueue_daily_report(
        report_id=rep.report_id,
        report_date=rep.report_date,
        recipient="dhruvdatascience18@gmail.com",
        subject=rep.title,
        body_text=rep.summary_text,
        attachment_path=rep.pdf_path,
    )
    win.overview_page.refresh_state()
    assert "Not Sent" in win.overview_page.card_last_report.value_label.text()
    assert "Sent (Confirmed)" not in win.overview_page.card_last_report.value_label.text()
    win.reports_page.refresh_state()
    assert "Queued (Not Sent)" in win.reports_page.queue_card.value_label.text()

    # 5. Genuine activity timeline + sparklines accept real rows cleanly
    vortex_container.activity_repo.create_session(
        started_at=datetime.now().astimezone(),
        process_name="code.exe",
        window_title="VORTEX",
        category="Programming",
        project_id=None,
        is_excluded=False,
        confidence=0.9,
    )
    win.overview_page.refresh_state()
    win.overview_page.activity_timeline.repaint()
    win.system_health_page.cpu_spark.repaint()

    # Confirm nav rail preference restores collapsed cleanly in a fresh window
    win.close()
    win2 = VortexMainWindow(vortex_container)
    qtbot.addWidget(win2)
    assert win2.nav_rail.is_expanded is False
    assert win2.nav_rail.width() == 62
    win2.close()
