"""UI tests covering Phase 7 (Analytics, Reports) and Phase 8 (Automation, Voice) pages."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.bootstrap import VortexContainer
from ui.main_window import VortexMainWindow


def test_analytics_reports_and_automation_pages(qtbot, vortex_container: VortexContainer) -> None:
    window = VortexMainWindow(vortex_container)
    qtbot.addWidget(window)

    # Productivity Analytics page generates insight formulas
    window.navigate_to("Productivity Analytics")
    window.analytics_page.refresh_analytics(force=True)
    assert "Formulas:" in window.analytics_page.formulas_label.text()
    assert window.analytics_page.weekly_table.rowCount() == 7

    # Daily Reports page generates local HTML/PDF/JSON report and refreshes table
    res = vortex_container.run_daily_report_pipeline()
    assert "Local report verified" in res
    window.navigate_to("Daily Reports")
    window.reports_page.refresh_state()
    assert window.reports_page.reports_table.rowCount() >= 1
    window.reports_page.reports_table.selectRow(0)
    assert len(window.reports_page.preview_box.toPlainText()) > 0

    # Automation page displays mic OFF by default and supports safe PTT toggle
    window.navigate_to("Automation")
    assert "DISABLED" in window.automation_page.voice_card.value_label.text()
    window.automation_page.mic_checkbox.setChecked(True)
    window.automation_page.voice_cmd_input.setText("Summarize my daily progress")
    window.automation_page._run_ptt()
    assert "[SUMMARY_QUERY]" in window.automation_page.voice_output_label.text()

    # Emergency Kill Switch disables mic immediately
    window.monitoring_bar.kill_btn.click()
    qtbot.waitUntil(lambda: vortex_container.voice.get_status().mic_enabled is False)
    window.close()
