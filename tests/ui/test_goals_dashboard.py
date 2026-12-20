"""Headless Qt UI test for the Goal Dashboard (creation, progress, timeline, task board, calendar)."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.bootstrap import VortexContainer
from ui.main_window import VortexMainWindow


def test_goals_dashboard_ui_flow(qtbot, vortex_container: VortexContainer) -> None:
    window = VortexMainWindow(vortex_container)
    qtbot.addWidget(window)

    window.navigate_to("Projects")
    gp = window.goals_page
    gp.goal_input.setText("Prepare for my Physics examination within 5 days.")
    gp.mode_combo.setCurrentText("GUIDED")
    gp._create_goal()

    assert gp.goal_selector.count() == 1
    assert gp.milestone_table.rowCount() == 3
    assert gp.task_table.rowCount() >= 4
    assert gp.calendar_table.rowCount() == gp.task_table.rowCount()
    assert gp.progress_bar.value() == 0

    # Complete first task via engine and verify UI updates weighted progress
    first_uid = gp.task_table.item(0, 0).text()
    vortex_container.goal_engine.complete_task(
        first_uid,
        actual_result="Audited Physics syllabus",
        evidence=["notes.md created"],
        time_spent_minutes=30,
    )
    gp.refresh_goals()
    assert gp.progress_bar.value() > 0

    window.close()
