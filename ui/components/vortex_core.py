"""Signature animated VORTEX Core orb widget driven strictly by genuine runtime events."""

from __future__ import annotations

import math
from enum import StrEnum

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ui.themes.tokens import PALETTE


class CoreVisualState(StrEnum):
    """Distinct operational states of the VORTEX Core centerpiece."""

    IDLE = "IDLE"
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    SPEAKING = "SPEAKING"
    ERROR = "ERROR"


class VortexCoreWidget(QWidget):
    """Lightweight CPU QPainter orb visualizing real VORTEX runtime & AI states."""

    def __init__(self, size: int = 96, compact: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._compact = compact
        self._phase = 0.0
        self._state = "STOPPED"
        self._mode = "IDLE"
        self._core_state = CoreVisualState.IDLE
        self._status_detail = "Standby"
        self._reduced_motion = False
        self.setFixedSize(size, size)

        self._timer = QTimer(self)
        self._timer.setInterval(75 if not compact else 140)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    @property
    def core_state(self) -> CoreVisualState:
        return self._core_state

    @property
    def status_detail(self) -> str:
        return self._status_detail

    def set_runtime_state(self, state: str, mode: str) -> None:
        """Update underlying monitoring/operating mode; auto-surfaces ERROR cleanly when faulted."""
        self._state = state
        self._mode = mode
        if mode == "HIGH_TEMP":
            self._core_state = CoreVisualState.ERROR
            self._status_detail = "Thermal Throttle Active"
        elif self._core_state == CoreVisualState.ERROR and state == "RUNNING" and mode != "HIGH_TEMP":
            self._core_state = CoreVisualState.IDLE
            self._status_detail = "Monitoring Active"
        self.update()

    def set_core_state(self, core_state: CoreVisualState | str, detail: str = "") -> None:
        """Set genuine event-driven AI / runtime state (IDLE, LISTENING, THINKING, SPEAKING, ERROR)."""
        resolved = CoreVisualState(str(core_state).upper())
        self._core_state = resolved
        if detail:
            self._status_detail = detail
        else:
            self._status_detail = resolved.value.title()
        self.update()

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced_motion = reduced
        if reduced:
            self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start()
        self.update()

    def stop_animation(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        speeds = {
            CoreVisualState.IDLE: 0.045 if self._state == "RUNNING" else 0.022,
            CoreVisualState.LISTENING: 0.095,
            CoreVisualState.THINKING: 0.145,
            CoreVisualState.SPEAKING: 0.17,
            CoreVisualState.ERROR: 0.12,
        }
        self._phase = (self._phase + speeds.get(self._core_state, 0.04)) % (2.0 * math.pi)
        self.update()

    def _state_palette(self) -> tuple[QColor, QColor]:
        if self._core_state == CoreVisualState.ERROR:
            return QColor(PALETTE["danger"]), QColor(PALETTE["warning"])
        if self._core_state == CoreVisualState.THINKING:
            return QColor(PALETTE["accent_violet"]), QColor(PALETTE["accent_cyan"])
        if self._core_state == CoreVisualState.SPEAKING:
            return QColor(PALETTE["accent_cyan"]), QColor(PALETTE["success"])
        if self._core_state == CoreVisualState.LISTENING:
            return QColor(PALETTE["accent_cyan"]), QColor("#7CE8FA")
        if self._state == "PAUSED" or self._mode == "BATTERY":
            return QColor(PALETTE["warning"]), QColor(PALETTE["accent_violet"])
        if self._state == "RUNNING":
            return QColor(PALETTE["accent_cyan"]), QColor(PALETTE["accent_violet"])
        return QColor(PALETTE["text_secondary"]), QColor(PALETTE["accent_violet"])

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0
        primary, secondary = self._state_palette()
        pulse = 0.0 if self._reduced_motion else math.sin(self._phase)
        min_dim = min(w, h)

        # Controlled subtle radial halo (avoids washed-out neon)
        halo_r = min_dim * 0.46 + pulse * (1.5 if not self._compact else 0.6)
        glow = QRadialGradient(QPointF(cx, cy), halo_r)
        c_mid = QColor(primary)
        c_mid.setAlpha(95 if self._core_state != CoreVisualState.IDLE or self._state == "RUNNING" else 52)
        c_edge = QColor(primary)
        c_edge.setAlpha(0)
        glow.setColorAt(0.0, c_mid)
        glow.setColorAt(0.75, QColor(secondary.red(), secondary.green(), secondary.blue(), 18))
        glow.setColorAt(1.0, c_edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        outer_r = min_dim * 0.37

        if self._core_state == CoreVisualState.LISTENING and not self._compact:
            # Concentric expanding capture sonar wave
            for idx in range(2):
                prog = ((self._phase / (2.0 * math.pi)) + idx * 0.5) % 1.0
                rr = min_dim * (0.20 + prog * 0.25)
                col = QColor(primary)
                col.setAlpha(int((1.0 - prog) * 160))
                painter.setPen(QPen(col, 1.3))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QPointF(cx, cy), rr, rr)

        elif self._core_state == CoreVisualState.THINKING and not self._compact:
            # Dual counter-rotating segmented arcs (cyan + violet)
            deg_a = int(math.degrees(self._phase * 2.0))
            deg_b = int(-math.degrees(self._phase * 1.4))
            rect_a = QRectF(cx - outer_r, cy - outer_r, outer_r * 2.0, outer_r * 2.0)
            r_in = outer_r * 0.78
            rect_b = QRectF(cx - r_in, cy - r_in, r_in * 2.0, r_in * 2.0)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(primary, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(rect_a, deg_a * 16, 130 * 16)
            painter.drawArc(rect_a, (deg_a + 180) * 16, 110 * 16)
            painter.setPen(QPen(secondary, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(rect_b, deg_b * 16, 150 * 16)

        elif self._core_state == CoreVisualState.SPEAKING and not self._compact:
            # Harmonic radial speech waveform bars around perimeter
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for idx in range(12):
                ang = (idx / 12.0) * 2.0 * math.pi + self._phase * 0.4
                amp = (
                    0.0
                    if self._reduced_motion
                    else abs(math.sin(self._phase * 2.5 + idx * 0.8)) * (min_dim * 0.08)
                )
                r0 = outer_r * 0.84
                r1 = r0 + 3.0 + amp
                bar_col = primary if idx % 2 == 0 else secondary
                painter.setPen(QPen(bar_col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(
                    QPointF(cx + r0 * math.cos(ang), cy + r0 * math.sin(ang)),
                    QPointF(cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)),
                )

        elif self._core_state == CoreVisualState.ERROR:
            # Interrupted hazard pulse arc
            painter.setBrush(Qt.BrushStyle.NoBrush)
            err_pen = QPen(primary, 2.0 if not self._compact else 1.5, Qt.PenStyle.DashLine)
            painter.setPen(err_pen)
            painter.drawEllipse(QPointF(cx, cy), outer_r, outer_r)

        # Crisp fine baseline ring (shared geometric anchor)
        if self._core_state in (CoreVisualState.IDLE, CoreVisualState.LISTENING):
            base_pen = QPen(
                QColor(primary.red(), primary.green(), primary.blue(), 175), 1.5 if not self._compact else 1.2
            )
            painter.setPen(base_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), outer_r, outer_r)
            if not self._compact:
                dot_x = cx + outer_r * math.cos(self._phase)
                dot_y = cy + outer_r * math.sin(self._phase)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(secondary)
                painter.drawEllipse(QPointF(dot_x, dot_y), 2.8, 2.8)

        # Signature inner glass core orb
        core_r = min_dim * (0.165 + 0.018 * pulse)
        core_grad = QRadialGradient(QPointF(cx - core_r * 0.28, cy - core_r * 0.28), core_r * 1.45)
        core_grad.setColorAt(0.0, QColor("#FFFFFF"))
        core_grad.setColorAt(0.35, primary)
        core_grad.setColorAt(1.0, secondary)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(core_grad)
        painter.drawEllipse(QPointF(cx, cy), core_r, core_r)
