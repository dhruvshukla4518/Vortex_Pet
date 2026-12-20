"""Premium Goal-Based Execution Engine Dashboard inside VORTEX."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from database.models.entities import Goal
from ui.components.panels import GlassPanel, StatusRowWidget
from ui.pages.base_page import BasePage
from ui.themes.tokens import PALETTE

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer

STATUS_COLORS = {
    "Pending": PALETTE["text_secondary"],
    "In Progress": PALETTE["accent_cyan"],
    "Completed": PALETTE["success"],
    "Blocked": PALETTE["danger"],
}


class GoalsDashboardPage(BasePage):
    """Goal intake, weighted progress cards, milestone timeline, task board, calendar & final reports."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "Goals & Projects",
            "Convert natural-language goals into verifiable milestones, weighted tasks, execution modes, and final reports.",
            parent,
            eyebrow="GOAL EXECUTION ENGINE",
        )
        self._container = container
        self._current_goal_uid: str | None = None

        # Add New Goal Bar
        add_card = QFrame()
        add_card.setObjectName("cardHighlight")
        add_layout = QVBoxLayout(add_card)
        add_layout.setContentsMargins(14, 12, 14, 12)
        add_hdr = QLabel("ADD NEW NATURAL-LANGUAGE GOAL")
        add_hdr.setObjectName("sectionHeader")
        add_layout.addWidget(add_hdr)

        row = QHBoxLayout()
        self.goal_input = QLineEdit()
        self.goal_input.setPlaceholderText(
            "e.g. Complete my Python project within 7 days / Learn SQL and practice daily"
        )
        self.goal_input.returnPressed.connect(self._create_goal)

        self.prio_combo = QComboBox()
        self.prio_combo.addItems(["AUTO", "HIGH", "MEDIUM", "LOW"])

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["GUIDED", "ASSISTED", "AUTOMATION"])

        add_btn = QPushButton("Generate Plan")
        add_btn.setObjectName("primaryBtn")
        add_btn.clicked.connect(self._create_goal)

        row.addWidget(self.goal_input, 1)
        row.addWidget(QLabel("Priority:"))
        row.addWidget(self.prio_combo)
        row.addWidget(QLabel("Mode:"))
        row.addWidget(self.mode_combo)
        row.addWidget(add_btn)
        add_layout.addLayout(row)
        self.body_layout.addWidget(add_card)

        # Goal Selector & Filter
        sel_row = QHBoxLayout()
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["ALL", "ACTIVE", "COMPLETED"])
        self.filter_combo.currentTextChanged.connect(lambda _t: self.refresh_goals())

        self.goal_selector = QComboBox()
        self.goal_selector.setMinimumWidth(340)
        self.goal_selector.currentIndexChanged.connect(self._on_goal_selected)

        sel_row.addWidget(QLabel("Filter:"))
        sel_row.addWidget(self.filter_combo)
        sel_row.addWidget(QLabel("Selected Goal:"))
        sel_row.addWidget(self.goal_selector, 1)
        self.body_layout.addLayout(sel_row)

        # Weighted Progress Bar + Contextual Strip Panel
        prog_panel = GlassPanel("ACTIVE GOAL PROGRESS & WORKLOAD", "Weighted Task DAG")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Weighted Completion: %p%")
        prog_panel.main_layout.addWidget(self.progress_bar)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(16)
        self.card_tasks = StatusRowWidget("Tasks (Done / Left)", "0 / 0", "Calculated from task weights")
        self.card_milestone = StatusRowWidget("Current Milestone", "--", "Milestone timeline")
        self.card_time = StatusRowWidget("Time Spent / Est Left", "0m / 0m", "Overdue: 0 | Blocked: 0")
        self.card_next = StatusRowWidget("Next Recommended Action", "Create a goal above", "Ready")
        for w in (self.card_tasks, self.card_milestone, self.card_time, self.card_next):
            cards_row.addWidget(w, 1)
        prog_panel.main_layout.addLayout(cards_row)
        self.body_layout.addWidget(prog_panel)

        # Sub-tabs
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_timeline_tab(), "Milestone Timeline & Plan")
        self.tabs.addTab(self._build_task_board_tab(), "Task Board")
        self.tabs.addTab(self._build_calendar_tab(), "Calendar View")
        self.tabs.addTab(self._build_reports_tab(), "Goal History & Final Reports")
        self.body_layout.addWidget(self.tabs)

        self.finalize()
        self.refresh_goals()

    def _build_timeline_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        self.plan_details = QTextEdit()
        self.plan_details.setReadOnly(True)
        self.plan_details.setMaximumHeight(160)
        layout.addWidget(self.plan_details)

        adapt_row = QHBoxLayout()
        self.adapt_label = QLabel("Adaptive Check: No delays detected.")
        self.adapt_label.setObjectName("cardCaption")
        self.adapt_btn = QPushButton("Approve Suggested Schedule Shift")
        self.adapt_btn.setEnabled(False)
        self.adapt_btn.clicked.connect(self._approve_schedule_shift)
        adapt_row.addWidget(self.adapt_label, 1)
        adapt_row.addWidget(self.adapt_btn)
        layout.addLayout(adapt_row)

        self.milestone_table = QTableWidget(0, 5)
        self.milestone_table.setHorizontalHeaderLabels(
            ["Order", "Milestone", "Target Date", "Status", "Success Criteria"]
        )
        self.milestone_table.horizontalHeader().setStretchLastSection(True)
        self.milestone_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.milestone_table.setMinimumHeight(180)
        layout.addWidget(self.milestone_table)
        return tab

    def _build_task_board_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        btn_row = QHBoxLayout()
        exec_btn = QPushButton("Execute / Start Selected")
        exec_btn.setObjectName("primaryBtn")
        complete_btn = QPushButton("Verify & Complete Selected")
        complete_btn.setObjectName("violetBtn")
        block_btn = QPushButton("Mark Blocked")
        block_btn.setObjectName("dangerBtn")

        exec_btn.clicked.connect(self._execute_selected_task)
        complete_btn.clicked.connect(self._complete_selected_task)
        block_btn.clicked.connect(self._block_selected_task)

        for b in (exec_btn, complete_btn, block_btn):
            btn_row.addWidget(b)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        self.task_table = QTableWidget(0, 8)
        self.task_table.setHorizontalHeaderLabels(
            [
                "Task UID",
                "Title",
                "Status",
                "Priority",
                "Weight",
                "Scheduled",
                "Deadline",
                "Expected / Actual Result",
            ]
        )
        self.task_table.horizontalHeader().setStretchLastSection(True)
        self.task_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.task_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.task_table.setMinimumHeight(240)
        layout.addWidget(self.task_table)
        return tab

    def _build_calendar_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        self.calendar_table = QTableWidget(0, 5)
        self.calendar_table.setHorizontalHeaderLabels(["Scheduled Date", "Deadline", "Task", "Est. Min", "Status"])
        self.calendar_table.horizontalHeader().setStretchLastSection(True)
        self.calendar_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.calendar_table.setMinimumHeight(260)
        layout.addWidget(self.calendar_table)
        return tab

    def _build_reports_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        row = QHBoxLayout()
        gen_btn = QPushButton("Verify & Generate Final Report (PDF + MD + JSON)")
        gen_btn.setObjectName("primaryBtn")
        gen_btn.clicked.connect(self._generate_final_report)
        row.addWidget(gen_btn)
        row.addStretch(1)
        layout.addLayout(row)

        self.history_table = QTableWidget(0, 6)
        self.history_table.setHorizontalHeaderLabels(
            ["Goal UID", "Title", "Mode", "Status", "Progress %", "Target Date"]
        )
        self.history_table.horizontalHeader().setStretchLastSection(True)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.setMaximumHeight(160)
        layout.addWidget(self.history_table)

        self.report_preview = QTextEdit()
        self.report_preview.setReadOnly(True)
        self.report_preview.setPlaceholderText("Generated final goal report preview appears here...")
        self.report_preview.setMinimumHeight(140)
        layout.addWidget(self.report_preview)
        return tab

    def _create_goal(self) -> None:
        text = self.goal_input.text().strip()
        if not text:
            return
        prio = None if self.prio_combo.currentText() == "AUTO" else self.prio_combo.currentText()
        mode = self.mode_combo.currentText()
        goal = self._container.goal_engine.create_goal(text, priority=prio, execution_mode=mode)
        self.goal_input.clear()
        self._current_goal_uid = goal.goal_uid
        self.refresh_goals()

    def refresh_goals(self) -> None:
        filt = self.filter_combo.currentText()
        goals = self._container.goal_engine.list_goals(status=filt)

        self.goal_selector.blockSignals(True)
        self.goal_selector.clear()
        selected_idx = 0
        for idx, g in enumerate(goals):
            self.goal_selector.addItem(f"[{g.status}] {g.title} ({g.progress_percent:.0f}%)", userData=g.goal_uid)
            if g.goal_uid == self._current_goal_uid:
                selected_idx = idx
        if goals:
            self.goal_selector.setCurrentIndex(selected_idx)
            self._current_goal_uid = str(self.goal_selector.currentData())
        else:
            self._current_goal_uid = None
        self.goal_selector.blockSignals(False)

        self._populate_history_table()
        self._refresh_selected_goal()

    def _on_goal_selected(self, _idx: int) -> None:
        self._current_goal_uid = str(self.goal_selector.currentData()) if self.goal_selector.count() > 0 else None
        self._refresh_selected_goal()

    def _populate_history_table(self) -> None:
        all_goals = self._container.goal_engine.list_goals(status="ALL")
        self.history_table.setRowCount(len(all_goals))
        for idx, g in enumerate(all_goals):
            for col, txt in enumerate(
                [
                    g.goal_uid,
                    g.title,
                    g.execution_mode,
                    g.status,
                    f"{g.progress_percent:.1f}%",
                    g.target_date.isoformat(),
                ]
            ):
                self.history_table.setItem(idx, col, QTableWidgetItem(txt))

    def _refresh_selected_goal(self) -> None:
        if not self._current_goal_uid:
            self.progress_bar.setValue(0)
            self.card_tasks.set_value("0 / 0", "Add a goal above to begin")
            self.card_milestone.set_value("--", "No goal selected")
            self.card_time.set_value("0m / 0m", "")
            self.card_next.set_value("Create a goal above", "")
            self.plan_details.clear()
            self.milestone_table.setRowCount(0)
            self.task_table.setRowCount(0)
            self.calendar_table.setRowCount(0)
            return

        goal: Goal | None = self._container.goal_engine.get_goal(self._current_goal_uid)
        if goal is None:
            return
        prog = self._container.goal_engine.compute_progress(goal.goal_uid)

        self.progress_bar.setValue(int(round(prog.overall_percent)))
        self.card_tasks.set_value(
            f"{prog.completed_tasks} / {prog.remaining_tasks}",
            f"Weighted progress: {prog.overall_percent:.1f}%",
        )
        self.card_milestone.set_value(
            prog.current_milestone, f"Mode: {goal.execution_mode} | Due: {goal.target_date.isoformat()}"
        )
        self.card_time.set_value(
            f"{prog.time_spent_minutes}m / {prog.estimated_remaining_minutes}m",
            f"Overdue: {prog.overdue_tasks} | Blocked: {prog.blocked_tasks}",
            PALETTE["danger"] if prog.blocked_tasks or prog.overdue_tasks else None,
        )
        self.card_next.set_value(prog.next_recommended_action, "Verified evidence required for completion")

        assumptions = json.loads(goal.assumptions_json or "[]")
        clarifs = json.loads(goal.clarifications_json or "[]")
        criteria = json.loads(goal.completion_criteria_json or "[]")
        self.plan_details.setPlainText(
            f"Deliverable: {goal.expected_final_output}\n"
            f"Achievability: {goal.achievability_notes}\n"
            f"Assumptions: {'; '.join(assumptions) or 'None'}\n"
            f"Clarification Prompts: {'; '.join(clarifs) or 'None'}\n"
            f"Completion Criteria: {'; '.join(criteria)}"
        )

        proposal = self._container.goal_engine.propose_schedule_adjustment(goal.goal_uid)
        if proposal is not None:
            self.adapt_label.setText(proposal.explanation)
            self.adapt_btn.setEnabled(True)
        else:
            self.adapt_label.setText("Adaptive Check: Schedule on track (no overdue tasks).")
            self.adapt_btn.setEnabled(False)

        self.milestone_table.setRowCount(len(goal.milestones))
        for idx, ms in enumerate(goal.milestones):
            vals = [
                str(ms.order_index + 1),
                ms.title,
                ms.target_date.isoformat() if ms.target_date else "--",
                ms.status,
                ms.success_criteria,
            ]
            for col, txt in enumerate(vals):
                item = QTableWidgetItem(txt)
                if col == 3 and txt in STATUS_COLORS:
                    item.setForeground(QColor(STATUS_COLORS[txt]))
                self.milestone_table.setItem(idx, col, item)

        self.task_table.setRowCount(len(goal.tasks))
        for idx, t in enumerate(goal.tasks):
            res_text = t.actual_result or t.blocker_reason or t.expected_result
            vals = [
                t.task_uid,
                t.title,
                t.status,
                t.priority,
                f"{t.weight:.1f}",
                t.scheduled_date.isoformat() if t.scheduled_date else "--",
                t.deadline.isoformat() if t.deadline else "--",
                res_text,
            ]
            for col, txt in enumerate(vals):
                item = QTableWidgetItem(txt)
                if col == 2 and txt in STATUS_COLORS:
                    item.setForeground(QColor(STATUS_COLORS[txt]))
                self.task_table.setItem(idx, col, item)

        cal_tasks = sorted(goal.tasks, key=lambda x: (x.scheduled_date or goal.start_date, x.order_index))
        self.calendar_table.setRowCount(len(cal_tasks))
        for idx, t in enumerate(cal_tasks):
            vals = [
                t.scheduled_date.isoformat() if t.scheduled_date else "--",
                t.deadline.isoformat() if t.deadline else "--",
                t.title,
                f"{t.estimated_minutes}m",
                t.status,
            ]
            for col, txt in enumerate(vals):
                item = QTableWidgetItem(txt)
                if col == 4 and txt in STATUS_COLORS:
                    item.setForeground(QColor(STATUS_COLORS[txt]))
                self.calendar_table.setItem(idx, col, item)

    def _selected_task_uid(self) -> str | None:
        row = self.task_table.currentRow()
        if row < 0:
            return None
        item = self.task_table.item(row, 0)
        return item.text() if item else None

    def _execute_selected_task(self) -> None:
        uid = self._selected_task_uid()
        if not uid:
            return
        outcome = self._container.goal_engine.execute_task(uid, approved_by_user=False)
        if outcome.requires_confirmation and not outcome.requires_user_action:
            ans = QMessageBox.question(self, "Approve Task Execution", outcome.message)
            if ans == QMessageBox.StandardButton.Yes:
                outcome = self._container.goal_engine.execute_task(uid, approved_by_user=True)
        QMessageBox.information(self, "Task Execution", outcome.message)
        self.refresh_goals()

    def _complete_selected_task(self) -> None:
        uid = self._selected_task_uid()
        if not uid:
            return
        result_txt, ok1 = QInputDialog.getText(self, "Verify Task Result", "Actual outcome achieved:")
        if not ok1 or not result_txt.strip():
            return
        ev_txt, ok2 = QInputDialog.getText(
            self, "Evidence of Completion", "Provide verification evidence (e.g. file path, test pass, notes):"
        )
        if not ok2 or not ev_txt.strip():
            return
        mins, ok3 = QInputDialog.getInt(self, "Time Spent", "Minutes spent:", 25, 0, 1440)
        if not ok3:
            mins = 0
        try:
            self._container.goal_engine.complete_task(
                uid,
                actual_result=result_txt.strip(),
                evidence=[ev_txt.strip()],
                time_spent_minutes=mins,
            )
            self.refresh_goals()
        except Exception as exc:
            QMessageBox.warning(self, "Verification Blocked", str(exc))

    def _block_selected_task(self) -> None:
        uid = self._selected_task_uid()
        if not uid:
            return
        reason, ok = QInputDialog.getText(self, "Block Task", "Reason or missing dependency:")
        if ok:
            self._container.goal_engine.block_task(uid, reason)
            self.refresh_goals()

    def _approve_schedule_shift(self) -> None:
        if not self._current_goal_uid:
            return
        prop = self._container.goal_engine.propose_schedule_adjustment(self._current_goal_uid)
        if prop is None:
            return
        self._container.goal_engine.apply_schedule_adjustment(
            self._current_goal_uid,
            prop.suggested_shift_days,
            prop.explanation,
            approved_by_user=True,
            update_goal_deadline=False,
        )
        self.refresh_goals()

    def _generate_final_report(self) -> None:
        if not self._current_goal_uid:
            return
        rep = self._container.goal_reporter.generate_final_report(self._current_goal_uid)
        if rep.markdown_path and rep.markdown_path.exists():
            self.report_preview.setPlainText(rep.markdown_path.read_text(encoding="utf-8"))
        self.refresh_goals()
        QMessageBox.information(
            self,
            "Final Report Exported",
            f"Status: {rep.final_status}\nPDF: {rep.pdf_path}\nMarkdown: {rep.markdown_path}\nJSON: {rep.json_path}",
        )
