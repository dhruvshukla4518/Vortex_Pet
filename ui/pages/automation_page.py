"""Phase 8 Automation & Optional Local Voice Page (Confirmation Modal + Rollback + Sandbox)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from modules.automation.service import AutomationExecutionOutcome
from ui.components.panels import GlassPanel, StatusRowWidget
from ui.pages.base_page import BasePage
from ui.themes.tokens import PALETTE

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


class AutomationPage(BasePage):
    """Security-gated desktop automation, confirmation workflow, sandbox, LIFO rollback & local voice."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "Automation & Voice Control",
            "Allowlisted desktop tools & AST sandbox protected by Policy, Risk Scoring, Confirmation & Rollback.",
            parent,
            eyebrow="EXECUTION & VOICE GATEWAY",
        )
        self._container = container

        ops_panel = GlassPanel("SECURITY GATEWAY & VOICE STANDBY", "No Unrestricted Shell")
        strip = QHBoxLayout()
        strip.setSpacing(18)
        self.policy_card = StatusRowWidget("Security Gate", "ENFORCED", "Allowlists & action confirmations")
        self.rollback_card = StatusRowWidget("Undo Stack Depth", "0 Reversible", "LIFO SQLite-backed undo")
        self.voice_card = StatusRowWidget("Voice Microphone", "DISABLED", "Explicit opt-in only")
        self.voice_card.set_value("DISABLED", "Explicit opt-in only", PALETTE["text_muted"])
        for w in (self.policy_card, self.rollback_card, self.voice_card):
            strip.addWidget(w, 1)
        ops_panel.main_layout.addLayout(strip)
        self.body_layout.addWidget(ops_panel)

        # Allowlisted Action Launcher
        launch_frame = QFrame()
        launch_frame.setObjectName("card")
        launch_layout = QVBoxLayout(launch_frame)
        launch_layout.setContentsMargins(16, 14, 16, 14)

        hdr = QLabel("ALLOWLISTED AUTOMATION LAUNCHER")
        hdr.setObjectName("sectionHeader")
        launch_layout.addWidget(hdr)

        form = QFormLayout()
        self.tool_combo = QComboBox()
        self.tool_combo.addItems(
            [
                "reminder.create",
                "folder.open_allowlisted",
                "app.launch_allowlisted",
                "window.arrange",
                "python.sandbox",
            ]
        )
        self.tool_combo.currentTextChanged.connect(self._on_tool_changed)
        self.arg_input = QLineEdit("Review VORTEX daily progress")
        self.code_editor = QTextEdit()
        self.code_editor.setPlaceholderText("Safe Python sandbox code (math/json/datetime/statistics only)...")
        self.code_editor.setPlainText("import math\nprint('sqrt(256)=', math.sqrt(256))")
        self.code_editor.setMaximumHeight(90)
        self.code_editor.setVisible(False)

        form.addRow("Allowlisted Tool:", self.tool_combo)
        form.addRow("Target / Argument:", self.arg_input)
        form.addRow("Sandbox Code:", self.code_editor)
        launch_layout.addLayout(form)

        btn_row = QHBoxLayout()
        self.run_btn = QPushButton("Request Execution")
        self.run_btn.setObjectName("primaryBtn")
        self.rollback_btn = QPushButton("Rollback Last Action (LIFO)")
        self.rollback_btn.setObjectName("violetBtn")
        refresh_btn = QPushButton("Refresh Audit Log")

        self.run_btn.clicked.connect(self._request_action)
        self.rollback_btn.clicked.connect(self._rollback_last)
        refresh_btn.clicked.connect(self.refresh_state)

        for b in (self.run_btn, self.rollback_btn, refresh_btn):
            btn_row.addWidget(b)
        btn_row.addStretch(1)
        launch_layout.addLayout(btn_row)
        self.body_layout.addWidget(launch_frame)

        # Optional Local Voice Assistant Card
        voice_frame = QFrame()
        voice_frame.setObjectName("card")
        voice_layout = QVBoxLayout(voice_frame)
        voice_layout.setContentsMargins(16, 14, 16, 14)

        vhdr = QLabel("OPTIONAL LOCAL VOICE ASSISTANT (OFFLINE-FIRST)")
        vhdr.setObjectName("sectionHeader")
        voice_layout.addWidget(vhdr)

        self.mic_checkbox = QCheckBox(
            "Enable Microphone Access (Opt-In — OFF by default; killed on Emergency Stop)"
        )
        self.mic_checkbox.stateChanged.connect(self._on_mic_toggled)
        voice_layout.addWidget(self.mic_checkbox)

        vrow = QHBoxLayout()
        self.voice_cmd_input = QLineEdit()
        self.voice_cmd_input.setPlaceholderText(
            "Push-to-talk text command (e.g., 'Summarize my daily progress')..."
        )
        self.ptt_btn = QPushButton("Process Push-to-Talk")
        self.speak_btn = QPushButton("Speak Daily Status Locally")
        self.ptt_btn.clicked.connect(self._run_ptt)
        self.speak_btn.clicked.connect(self._speak_status)
        vrow.addWidget(self.voice_cmd_input, 1)
        vrow.addWidget(self.ptt_btn)
        vrow.addWidget(self.speak_btn)
        voice_layout.addLayout(vrow)
        self.voice_output_label = QLabel("")
        self.voice_output_label.setObjectName("cardCaption")
        self.voice_output_label.setWordWrap(True)
        voice_layout.addWidget(self.voice_output_label)
        self.body_layout.addWidget(voice_frame)

        # History Table
        hist_hdr = QLabel("AUTOMATION ACTION & VERIFICATION AUDIT LOG")
        hist_hdr.setObjectName("sectionHeader")
        self.body_layout.addWidget(hist_hdr)

        self.history_table = QTableWidget(0, 6)
        self.history_table.setHorizontalHeaderLabels(
            ["Action UID", "Tool", "Permission", "Risk", "Decision", "Verification Status"]
        )
        self.history_table.horizontalHeader().setStretchLastSection(True)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.setMinimumHeight(200)
        self.body_layout.addWidget(self.history_table)

        self.finalize()
        self.refresh_state()

    def _on_tool_changed(self, tool_name: str) -> None:
        is_sandbox = tool_name == "python.sandbox"
        self.code_editor.setVisible(is_sandbox)
        if tool_name == "reminder.create":
            self.arg_input.setText("Review VORTEX daily progress")
        elif tool_name == "folder.open_allowlisted":
            self.arg_input.setText(str(self._container.settings.workspace_projects_dir))
        elif tool_name == "app.launch_allowlisted":
            self.arg_input.setText("notepad")
        elif tool_name == "window.arrange":
            self.arg_input.setText("focus_right")

    def refresh_state(self) -> None:
        depth = self._container.rollback_manager.pending_depth()
        self.rollback_card.set_value(f"{depth} Reversible", "LIFO SQLite-backed undo")

        vst = self._container.voice.get_status()
        self.mic_checkbox.blockSignals(True)
        self.mic_checkbox.setChecked(vst.mic_enabled)
        self.mic_checkbox.blockSignals(False)
        self.voice_card.set_value(
            "MIC ENABLED" if vst.mic_enabled else "DISABLED",
            f"TTS: {vst.tts_backend} | STT: {vst.stt_backend}",
            PALETTE["accent_cyan"] if vst.mic_enabled else PALETTE["text_muted"],
        )

        rows = self._container.automation.list_history(limit=30)
        self.history_table.setRowCount(len(rows))
        for idx, act in enumerate(rows):
            vals = [
                act.action_uid,
                act.tool_name,
                act.permission_level,
                act.risk_level,
                act.decision,
                act.verification_status,
            ]
            for col, text in enumerate(vals):
                self.history_table.setItem(idx, col, QTableWidgetItem(text))

    def _request_action(self) -> None:
        tool_name = self.tool_combo.currentText()
        arg = self.arg_input.text().strip()
        args: dict[str, str]
        if tool_name == "reminder.create":
            args = {"text": arg, "due": "today"}
        elif tool_name == "folder.open_allowlisted":
            args = {"path": arg}
        elif tool_name == "app.launch_allowlisted":
            args = {"app_id": arg}
        elif tool_name == "window.arrange":
            args = {"layout": arg}
        else:
            args = {"code": self.code_editor.toPlainText()}

        outcome: AutomationExecutionOutcome = self._container.automation.request_action(tool_name, args)
        if outcome.status == "AWAITING_CONFIRMATION" and outcome.confirmation_request is not None:
            req = outcome.confirmation_request
            reply = QMessageBox.question(
                self,
                "Confirm Desktop Operation",
                f"Approve single-use action?\n\n{req.summary}\n\nArgs: {args}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                outcome = self._container.automation.confirm_and_execute(req.token_id)
            else:
                self._container.automation.reject_confirmation(req.token_id, "Denied by user in dialog")
                self.refresh_state()
                return

        self.refresh_state()
        QMessageBox.information(self, f"Automation: {outcome.status}", outcome.message)

    def _rollback_last(self) -> None:
        res = self._container.automation.rollback_last()
        self.refresh_state()
        QMessageBox.information(self, "Rollback Result", res.message)

    def _on_mic_toggled(self) -> None:
        self._container.voice.set_microphone_enabled(self.mic_checkbox.isChecked())
        self.refresh_state()

    def _run_ptt(self) -> None:
        kind, msg = self._container.voice.process_push_to_talk_text(self.voice_cmd_input.text())
        self.voice_output_label.setText(f"[{kind}] {msg}")

    def _speak_status(self) -> None:
        day_res = self._container.analytics.analyze_day()
        m = day_res.metrics
        txt = (
            f"VORTEX summary: {m.get('active_minutes', 0.0)} active minutes recorded today "
            f"({m.get('productive_minutes', 0.0)} productive minutes)."
        )
        _ok, info = self._container.voice.speak_summary(txt)
        self.voice_output_label.setText(f"{txt} ({info})")
