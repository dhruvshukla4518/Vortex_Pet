"""Compact persistent monitoring bar with Ctrl+K Command Palette trigger."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from ui.components.vortex_core import CoreVisualState, VortexCoreWidget
from ui.themes.tokens import PALETTE


class MonitoringBar(QFrame):
    """Always-visible top command bar preserving Start, Pause, Stop, Companion & Kill Switch."""

    start_clicked = Signal()
    pause_clicked = Signal()
    stop_clicked = Signal()
    kill_clicked = Signal()
    companion_toggle_clicked = Signal()
    command_palette_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("monitoringBar")
        self.setFixedHeight(54)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 6, 16, 6)
        layout.setSpacing(10)

        self.core_indicator = VortexCoreWidget(size=32, compact=True)
        layout.addWidget(self.core_indicator)

        self.status_badge = QLabel("MONITORING: STOPPED")
        self.status_badge.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.status_badge.setStyleSheet(
            f"background: {PALETTE['bg_surface']}; border: 1px solid rgba(232, 237, 245, 0.12); "
            f"border-radius: 6px; padding: 4px 12px; font-size: 11px; font-weight: 700; color: {PALETTE['text_secondary']};"
        )
        layout.addWidget(self.status_badge)

        self.mode_badge = QLabel("MODE: IDLE")
        self.mode_badge.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.mode_badge.setStyleSheet(
            f"background: {PALETTE['bg_surface']}; border: 1px solid rgba(152, 117, 255, 0.35); "
            f"border-radius: 6px; padding: 4px 12px; font-size: 11px; font-weight: 600; color: {PALETTE['accent_violet']};"
        )
        layout.addWidget(self.mode_badge)

        self.privacy_note = QLabel("Local-first")
        self.privacy_note.setObjectName("cardCaption")
        self.privacy_note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.privacy_note, 1)

        self.cmd_palette_btn = QPushButton("Command Palette  Ctrl+K")
        self.cmd_palette_btn.setObjectName("cmdTriggerBtn")
        self.cmd_palette_btn.setToolTip("Open Command Palette (Ctrl+K)")
        self.cmd_palette_btn.clicked.connect(self.command_palette_clicked.emit)
        layout.addWidget(self.cmd_palette_btn)

        self.start_btn = QPushButton("Start")
        self.start_btn.setObjectName("primaryBtn")
        self.pause_btn = QPushButton("Pause")
        self.stop_btn = QPushButton("Stop")
        self.companion_btn = QPushButton("Pet: Visible")
        self.companion_btn.setToolTip("Show or hide the floating AI Boy companion")
        self.kill_btn = QPushButton("STOP VORTEX")
        self.kill_btn.setObjectName("dangerBtn")
        self.kill_btn.setToolTip("Emergency kill switch: halt active monitoring & background automation")

        self.pause_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)

        self.start_btn.clicked.connect(self.start_clicked.emit)
        self.pause_btn.clicked.connect(self.pause_clicked.emit)
        self.stop_btn.clicked.connect(self.stop_clicked.emit)
        self.companion_btn.clicked.connect(self.companion_toggle_clicked.emit)
        self.kill_btn.clicked.connect(self.kill_clicked.emit)

        for btn in (self.start_btn, self.pause_btn, self.stop_btn, self.companion_btn, self.kill_btn):
            layout.addWidget(btn)

    def update_companion_toggle(self, visible: bool, enabled: bool) -> None:
        self.companion_btn.setEnabled(enabled)
        if not enabled:
            self.companion_btn.setText("Pet: Off")
        elif visible:
            self.companion_btn.setText("Pet: Shown")
        else:
            self.companion_btn.setText("Pet: Hidden")

    def set_core_state(self, state: CoreVisualState | str, detail: str = "") -> None:
        self.core_indicator.set_core_state(state, detail)

    def update_state(self, monitoring_state: str, operating_mode: str) -> None:
        self.core_indicator.set_runtime_state(monitoring_state, operating_mode)
        self.status_badge.setText(f"MONITORING: {monitoring_state}")
        self.mode_badge.setText(f"MODE: {operating_mode}")

        if monitoring_state == "RUNNING":
            color = PALETTE["success"]
            self.start_btn.setEnabled(False)
            self.pause_btn.setEnabled(True)
            self.stop_btn.setEnabled(True)
        elif monitoring_state == "PAUSED":
            color = PALETTE["warning"]
            self.start_btn.setEnabled(True)
            self.pause_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
        else:
            color = PALETTE["text_secondary"]
            self.start_btn.setEnabled(True)
            self.pause_btn.setEnabled(False)
            self.stop_btn.setEnabled(False)

        self.status_badge.setStyleSheet(
            f"background: {PALETTE['bg_surface']}; border: 1px solid {color}; "
            f"border-radius: 6px; padding: 4px 12px; font-size: 11px; font-weight: 700; color: {color};"
        )
