"""Headless Qt UI tests for VORTEX main window, monitoring controls, and Settings."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.bootstrap import VortexContainer
from core.lifecycle import MonitoringState
from ui.main_window import NAVIGATION_ITEMS, VortexMainWindow


def test_main_window_navigation_and_monitoring_controls(qtbot, vortex_container: VortexContainer) -> None:
    window = VortexMainWindow(vortex_container)
    qtbot.addWidget(window)

    # Monitoring starts explicitly stopped (never secret)
    assert vortex_container.lifecycle.monitoring_state == MonitoringState.STOPPED
    assert "STOPPED" in window.monitoring_bar.status_badge.text()

    # Every navigation item loads without raising
    for item in NAVIGATION_ITEMS:
        window.navigate_to(item)
        assert window.stack.currentWidget() is window._pages[item]

    # Start -> Pause -> Stop -> Kill Switch transitions
    window.monitoring_bar.start_btn.click()
    qtbot.waitUntil(
        lambda: (
            vortex_container.lifecycle.monitoring_state == MonitoringState.RUNNING
            and window.monitoring_bar.pause_btn.isEnabled()
        )
    )
    window.monitoring_bar.pause_btn.click()
    qtbot.waitUntil(
        lambda: (
            vortex_container.lifecycle.monitoring_state == MonitoringState.PAUSED
            and window.monitoring_bar.stop_btn.isEnabled()
        )
    )
    window.monitoring_bar.stop_btn.click()
    qtbot.waitUntil(
        lambda: (
            vortex_container.lifecycle.monitoring_state == MonitoringState.STOPPED
            and window.monitoring_bar.start_btn.isEnabled()
        )
    )

    window.monitoring_bar.start_btn.click()
    qtbot.waitUntil(
        lambda: (
            vortex_container.lifecycle.monitoring_state == MonitoringState.RUNNING
            and window.monitoring_bar.kill_btn.isEnabled()
        )
    )
    window.monitoring_bar.kill_btn.click()
    qtbot.waitUntil(lambda: vortex_container.lifecycle.is_emergency_stopped is True)
    assert vortex_container.lifecycle.monitoring_state == MonitoringState.STOPPED

    # Default email recipient populated in Settings
    window.navigate_to("Settings")
    assert window.settings_page.recipient_edit.text() == "dhruvdatascience18@gmail.com"

    # Activity Monitor page displays recorded session and supports correction
    from datetime import datetime

    sid = vortex_container.activity_repo.create_session(
        started_at=datetime.now().astimezone(),
        process_name="chrome.exe",
        window_title="Test Tab",
        category="Other",
        project_id=None,
        is_excluded=False,
        confidence=0.6,
    )
    vortex_container.activity_repo.extend_session(
        sid,
        ended_at=datetime.now().astimezone(),
        add_active_seconds=45,
        add_idle_seconds=0,
        is_switch=True,
    )
    window.navigate_to("Activity Monitor")
    assert window.activity_page.sessions_table.rowCount() >= 1
    window.activity_page.sessions_table.selectRow(0)
    window.activity_page.correction_combo.setCurrentText("Research")
    window.activity_page._apply_correction()
    assert "Research (edited)" in window.activity_page.sessions_table.item(0, 6).text()

    window.close()
    assert window._shutdown_called is True
