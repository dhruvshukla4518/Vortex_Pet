"""Activity Monitor workspace with timeline segmentation and manual category corrections."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from modules.activity.categorizer import ACTIVITY_CATEGORIES
from ui.components.panels import GlassPanel, StatusRowWidget
from ui.components.telemetry_charts import ActivityTimelineWidget
from ui.pages.base_page import BasePage
from ui.themes.tokens import PALETTE

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


def _fmt_duration(seconds: int) -> str:
    mins, secs = divmod(max(0, seconds), 60)
    hrs, mins = divmod(mins, 60)
    if hrs:
        return f"{hrs}h {mins}m"
    if mins:
        return f"{mins}m {secs}s"
    return f"{secs}s"


class ActivityMonitorPage(BasePage):
    """Transparent foreground usage viewer with timeline bar and inline manual corrections."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "Activity Monitor",
            "Transparent foreground window duration, idle tracking, and user category corrections (zero keylogging).",
            parent,
            eyebrow="ACTIVITY INTELLIGENCE",
        )
        self._container = container

        # 1. Unified Summary & Proportion Timeline Panel
        top_panel = GlassPanel("LIVE OBSERVATION & CATEGORY DISTRIBUTION", "Editable Classifications")
        summary_split = QHBoxLayout()
        summary_split.setSpacing(18)
        self.current_card = StatusRowWidget(
            "Foreground Window", "Monitoring Stopped", "Press Start above to observe"
        )
        self.productive_card = StatusRowWidget("Productive Focus", "0s", "Programming, Learning, Research, Docs")
        self.active_idle_card = StatusRowWidget("Active / Idle", "0s / 0s", "Idle threshold: 60s")
        self.switches_card = StatusRowWidget("App Switches", "0", "Context switches today")
        for w in (self.current_card, self.productive_card, self.active_idle_card, self.switches_card):
            summary_split.addWidget(w, 1)
        top_panel.main_layout.addLayout(summary_split)

        self.timeline_widget = ActivityTimelineWidget()
        top_panel.main_layout.addWidget(self.timeline_widget)
        self.body_layout.addWidget(top_panel)

        # 2. Category Breakdown Panel
        cat_panel = GlassPanel("TODAY'S CATEGORY BREAKDOWN")
        self.category_table = QTableWidget(0, 3)
        self.category_table.setHorizontalHeaderLabels(["Category", "Active Time", "Share %"])
        self.category_table.horizontalHeader().setStretchLastSection(True)
        self.category_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.category_table.setMaximumHeight(175)
        cat_panel.main_layout.addWidget(self.category_table)
        self.body_layout.addWidget(cat_panel)

        # 3. Session Log & Correction Panel
        sess_panel = GlassPanel("RECENT WORK SESSIONS & CATEGORY CORRECTION")
        sess_row = QHBoxLayout()
        self.correction_combo = QComboBox()
        self.correction_combo.addItems(ACTIVITY_CATEGORIES)
        apply_btn = QPushButton("Correct Selected Row")
        apply_btn.setObjectName("primaryBtn")
        refresh_btn = QPushButton("Refresh")
        apply_btn.clicked.connect(self._apply_correction)
        refresh_btn.clicked.connect(self.refresh_data)

        sess_row.addWidget(QLabel("Reclassify selected session to:"))
        sess_row.addWidget(self.correction_combo)
        sess_row.addWidget(apply_btn)
        sess_row.addStretch(1)
        sess_row.addWidget(refresh_btn)
        sess_panel.main_layout.addLayout(sess_row)

        self.sessions_table = QTableWidget(0, 7)
        self.sessions_table.setHorizontalHeaderLabels(
            ["ID", "Started", "Application", "Window Title (Sanitized)", "Active", "Idle", "Category"]
        )
        self.sessions_table.horizontalHeader().setStretchLastSection(True)
        self.sessions_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.sessions_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.sessions_table.setAlternatingRowColors(True)
        self.sessions_table.setMinimumHeight(250)
        sess_panel.main_layout.addWidget(self.sessions_table)
        self.body_layout.addWidget(sess_panel)

        self.finalize()
        self.refresh_data()

    def update_live_activity(self, payload: dict) -> None:
        proc = str(payload.get("process_name", "unknown"))
        title = str(payload.get("window_title", ""))
        cat = str(payload.get("category", "Other"))
        is_idle = bool(payload.get("is_idle", False))
        state_lbl = "Idle" if is_idle else cat
        color = PALETTE["warning"] if is_idle else PALETTE["accent_cyan"]
        self.current_card.set_value(f"{proc} ({state_lbl})", title or "No title", color)
        self.refresh_data()

    def refresh_data(self) -> None:
        if not self._container.lifecycle.is_monitoring:
            state = self._container.lifecycle.monitoring_state.value
            self.current_card.set_value(f"Monitoring {state}", "Press Start above to observe windows")

        summary = self._container.activity_repo.get_summary_for_date()
        self.productive_card.set_value(
            _fmt_duration(summary.productive_seconds),
            "Programming, Learning, Research, Documentation",
        )
        self.active_idle_card.set_value(
            f"{_fmt_duration(summary.total_active_seconds)} / {_fmt_duration(summary.total_idle_seconds)}",
            "Active vs idle seconds",
        )
        self.switches_card.set_value(str(summary.switch_count), "Application switches recorded today")
        self.timeline_widget.set_distribution(summary.by_category)

        total_act = max(1, summary.total_active_seconds)
        cats = sorted(summary.by_category.items(), key=lambda x: x[1], reverse=True)
        self.category_table.setRowCount(len(cats))
        for idx, (cat_name, secs) in enumerate(cats):
            pct = (secs / total_act) * 100.0 if summary.total_active_seconds > 0 else 0.0
            for col, text in enumerate([cat_name, _fmt_duration(secs), f"{pct:.1f}%"]):
                self.category_table.setItem(idx, col, QTableWidgetItem(text))

        sessions = self._container.activity_repo.recent_sessions(limit=40)
        self.sessions_table.setRowCount(len(sessions))
        for idx, row in enumerate(sessions):
            effective_cat = row.user_corrected_category or row.category
            if row.user_corrected_category:
                effective_cat = f"{row.user_corrected_category} (edited)"
            vals = [
                str(row.id),
                row.started_at.astimezone().strftime("%H:%M:%S"),
                row.process_name,
                row.window_title,
                _fmt_duration(row.duration_seconds),
                _fmt_duration(row.idle_seconds),
                effective_cat,
            ]
            for col, text in enumerate(vals):
                self.sessions_table.setItem(idx, col, QTableWidgetItem(text))

    def _apply_correction(self) -> None:
        row_idx = self.sessions_table.currentRow()
        if row_idx < 0:
            QMessageBox.information(self, "Select Session", "Select an activity session row to reclassify.")
            return
        id_item = self.sessions_table.item(row_idx, 0)
        if id_item is None:
            return
        session_id = int(id_item.text())
        new_cat = self.correction_combo.currentText()
        if self._container.activity_repo.correct_session_category(session_id, new_cat):
            self._container.audit.record(
                "ACTIVITY_CORRECTED",
                action="activity.correct",
                status="success",
                details={"session_id": session_id, "new_category": new_cat},
            )
            self.refresh_data()
