"""Productivity Analytics workspace exposing exact formulas, timeline & user corrections."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QWidget,
)

from ui.components.panels import GlassPanel, StatusRowWidget
from ui.components.telemetry_charts import ActivityTimelineWidget
from ui.pages.base_page import BasePage

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


class ProductivityAnalyticsPage(BasePage):
    """Daily & weekly productivity analysis with explicit calculation formulas and user overrides."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "Productivity Analytics",
            "Transparent activity, learning, and goal metrics exposing exact formulas and editable daily insights.",
            parent,
            eyebrow="ANALYTICS & INSIGHTS",
        )
        self._container = container

        # 1. Contextual Formula Summary & Distribution Strip
        kpi_panel = GlassPanel("TODAY'S METRICS & TRANSPARENT FORMULAS", "No Black-Box Scores")
        row_strip = QHBoxLayout()
        row_strip.setSpacing(16)
        self.focus_card = StatusRowWidget("Focus Ratio", "0%", "Formula exposed below")
        self.prod_card = StatusRowWidget("Productive / Active", "0m / 0m", "Observed foreground minutes")
        self.switch_card = StatusRowWidget("Context Switching", "0 / hr", "Window switches per hour")
        self.tasks_card = StatusRowWidget("Task Completion", "0%", "Completed vs active goal tasks")
        for w in (self.focus_card, self.prod_card, self.switch_card, self.tasks_card):
            row_strip.addWidget(w, 1)
        kpi_panel.main_layout.addLayout(row_strip)

        self.timeline_widget = ActivityTimelineWidget()
        kpi_panel.main_layout.addWidget(self.timeline_widget)

        self.formulas_label = QLabel("")
        self.formulas_label.setObjectName("cardCaption")
        self.formulas_label.setWordWrap(True)
        kpi_panel.main_layout.addWidget(self.formulas_label)
        self.body_layout.addWidget(kpi_panel)

        btn_row = QHBoxLayout()
        recompute_btn = QPushButton("Recompute Today's Analysis")
        recompute_btn.setObjectName("primaryBtn")
        save_edit_btn = QPushButton("Save User Corrections")
        save_edit_btn.setObjectName("violetBtn")
        recompute_btn.clicked.connect(lambda: self.refresh_analytics(force=True))
        save_edit_btn.clicked.connect(self._save_corrections)
        btn_row.addWidget(recompute_btn)
        btn_row.addWidget(save_edit_btn)
        btn_row.addStretch(1)
        self.body_layout.addLayout(btn_row)

        # 2. Split Insights Editor + Weekly Summary Table
        split = QHBoxLayout()
        split.setSpacing(14)

        ins_panel = GlassPanel("DAILY REFLECTION & USER-EDITABLE SUMMARY")
        ins_panel.main_layout.addWidget(QLabel("What went well:"))
        self.went_well_edit = QTextEdit()
        self.went_well_edit.setMaximumHeight(68)
        ins_panel.main_layout.addWidget(self.went_well_edit)

        ins_panel.main_layout.addWidget(QLabel("What could be improved:"))
        self.improvements_edit = QTextEdit()
        self.improvements_edit.setMaximumHeight(68)
        ins_panel.main_layout.addWidget(self.improvements_edit)

        ins_panel.main_layout.addWidget(QLabel("Tomorrow's priorities:"))
        self.priorities_edit = QTextEdit()
        self.priorities_edit.setMaximumHeight(68)
        ins_panel.main_layout.addWidget(self.priorities_edit)

        wk_panel = GlassPanel("LAST 7 DAYS SUMMARY")
        self.weekly_table = QTableWidget(0, 4)
        self.weekly_table.setHorizontalHeaderLabels(["Date", "Productive (min)", "Active (min)", "App Switches"])
        self.weekly_table.horizontalHeader().setStretchLastSection(True)
        self.weekly_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.weekly_table.setMinimumHeight(230)
        wk_panel.main_layout.addWidget(self.weekly_table)

        split.addWidget(ins_panel, 1)
        split.addWidget(wk_panel, 1)
        self.body_layout.addLayout(split)

        self.finalize()
        self.refresh_analytics(force=False)

    def refresh_analytics(self, *, force: bool = False) -> None:
        res = self._container.analytics.analyze_day(force_recompute=force)
        m = res.metrics
        f = res.formulas

        self.focus_card.set_value(f"{m['focus_ratio_percent']}%", f["focus_ratio_percent"])
        self.prod_card.set_value(
            f"{m['productive_minutes']}m / {m['active_minutes']}m",
            f"Idle: {m['idle_minutes']}m | Learning: {m['learning_minutes']}m",
        )
        self.switch_card.set_value(f"{m['switches_per_hour']}/hr", f"{m['app_switches']} switches today")
        self.tasks_card.set_value(f"{m['task_completion_rate_percent']}%", f["task_completion_rate_percent"])

        summary = self._container.activity_repo.get_summary_for_date()
        self.timeline_widget.set_distribution(summary.by_category)

        self.formulas_label.setText(
            f"Formulas: Focus = {f['focus_ratio_percent']} | Switches = {f['switches_per_hour']} | Tasks = {f['task_completion_rate_percent']}"
        )
        self.went_well_edit.setPlainText(res.went_well)
        self.improvements_edit.setPlainText(res.improvements)
        self.priorities_edit.setPlainText(res.priorities_tomorrow)

        weekly = self._container.analytics.analyze_weekly()
        days = list(weekly["days"])  # type: ignore[arg-type]
        self.weekly_table.setRowCount(len(days))
        for idx, d in enumerate(days):
            for col, txt in enumerate(
                [d["date"], str(d["productive_min"]), str(d["active_min"]), str(d["switches"])]
            ):
                self.weekly_table.setItem(idx, col, QTableWidgetItem(txt))

    def _save_corrections(self) -> None:
        self._container.analytics.save_user_correction(
            date.today(),
            went_well=self.went_well_edit.toPlainText(),
            improvements=self.improvements_edit.toPlainText(),
            priorities_tomorrow=self.priorities_edit.toPlainText(),
        )
        QMessageBox.information(self, "Corrections Saved", "Your edited daily insights are saved locally.")
