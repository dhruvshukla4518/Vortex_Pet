"""Floating, transparent, draggable, always-on-top 3D AI Boy Companion window."""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QMenu, QWidget

from modules.companion.models import CompanionState, resolve_asset_path
from ui.themes.tokens import PALETTE

if TYPE_CHECKING:
    from database.repositories.settings_repo import SettingsRepository
    from modules.companion.controller import CompanionController


class CompanionWidget(QWidget):
    """Lightweight transparent desktop companion widget with 7 animated states."""

    open_assistant_requested = Signal()
    hide_requested = Signal()

    def __init__(
        self,
        controller: CompanionController,
        assets_dir: Path,
        settings_repo: SettingsRepository,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._controller = controller
        self._assets_dir = Path(assets_dir)
        self._settings_repo = settings_repo

        self._minimized_pill = False
        self._phase = 0.0
        self._drag_origin: QPoint | None = None
        self._press_global: QPoint | None = None
        self._was_dragged = False

        self._pixmap_cache: dict[tuple[CompanionState, int], QPixmap] = {}

        self._apply_window_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setToolTip("VORTEX AI Companion — Click to open assistant, drag to move, right-click for menu")

        self._apply_size(controller.size)
        self._restore_position()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._inactivity_timer = QTimer(self)
        self._inactivity_timer.setInterval(10000)
        self._inactivity_timer.timeout.connect(lambda: self._controller.check_inactivity())
        self._inactivity_timer.start()

        self._sync_timer_cadence()

    def _apply_window_flags(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self._controller.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def _apply_size(self, px: int) -> None:
        if self._minimized_pill:
            self.setFixedSize(74, 74)
        else:
            pad = 28
            self.setFixedSize(px + pad, px + pad + 26)
        self._pixmap_cache.clear()
        self.update()

    def _restore_position(self) -> None:
        x = self._settings_repo.get("companion_pos_x", None)
        y = self._settings_repo.get("companion_pos_y", None)
        if isinstance(x, int) and isinstance(y, int):
            self.move(x, y)
            return
        screen = self.screen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(geo.right() - self.width() - 28, geo.bottom() - self.height() - 28)

    def sync_from_controller(self) -> None:
        was_top = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if was_top != self._controller.always_on_top:
            self._apply_window_flags()
        self._apply_size(self._controller.size)
        self._sync_timer_cadence()
        if self._controller.visible:
            self.show()
        else:
            self.hide()
        self.update()

    def _sync_timer_cadence(self) -> None:
        fps = self._controller.effective_fps()
        if fps <= 0:
            self._timer.stop()
        else:
            self._timer.setInterval(max(40, int(1000 / fps)))
            if not self._timer.isActive():
                self._timer.start()

    def _tick(self) -> None:
        speed = {
            CompanionState.IDLE: 0.08,
            CompanionState.THINKING: 0.14,
            CompanionState.WORKING: 0.18,
            CompanionState.HAPPY: 0.25,
            CompanionState.SLEEPING: 0.05,
            CompanionState.SPEAKING: 0.28,
            CompanionState.ALERT: 0.30,
        }[self._controller.state]
        self._phase = (self._phase + speed) % (200.0 * math.pi)
        self.update()

    def _get_scaled_sprite(self, state: CompanionState, target_size: int) -> QPixmap | None:
        key = (state, target_size)
        if key in self._pixmap_cache:
            return self._pixmap_cache[key]
        asset_path = resolve_asset_path(self._assets_dir, state)
        if asset_path is None:
            return None
        pix = QPixmap(str(asset_path))
        if pix.isNull():
            return None
        scaled = pix.scaled(
            target_size,
            target_size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._pixmap_cache[key] = scaled
        return scaled

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        if self._minimized_pill:
            self._paint_minimized_pill(painter)
            return

        state = self._controller.state
        anim_on = self._controller.animations_enabled
        bob_amp = 4.0 if state == CompanionState.HAPPY else (1.5 if state == CompanionState.SLEEPING else 2.5)
        bob_y = math.sin(self._phase) * bob_amp if anim_on else 0.0

        w, h = self.width(), self.height()
        cx = w / 2.0
        char_size = self._controller.size

        # Ground subtle ambient glow disc
        glow_color = QColor(
            PALETTE["danger"]
            if state == CompanionState.ALERT
            else PALETTE["success"]
            if state == CompanionState.HAPPY
            else PALETTE["accent_violet"]
            if state == CompanionState.THINKING
            else PALETTE["accent_cyan"]
        )
        glow_grad = QRadialGradient(QPointF(cx, h - 22.0), char_size * 0.42)
        c1 = QColor(glow_color)
        c1.setAlpha(110 if state in (CompanionState.WORKING, CompanionState.ALERT, CompanionState.HAPPY) else 65)
        c2 = QColor(glow_color)
        c2.setAlpha(0)
        glow_grad.setColorAt(0.0, c1)
        glow_grad.setColorAt(1.0, c2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow_grad)
        painter.drawEllipse(QPointF(cx, h - 22.0), char_size * 0.42, 12.0)

        # Draw character sprite (or stylized 3D-shaded fallback if sprite unavailable)
        sprite = self._get_scaled_sprite(state, char_size)
        if sprite is not None:
            painter.save()
            if state == CompanionState.THINKING and anim_on:
                painter.translate(cx, char_size / 2.0)
                painter.rotate(math.sin(self._phase * 0.6) * 3.5)
                painter.translate(-cx, -char_size / 2.0)
            draw_x = (w - sprite.width()) / 2.0
            draw_y = 10.0 + bob_y + (char_size - sprite.height()) / 2.0
            painter.drawPixmap(int(draw_x), int(draw_y), sprite)
            painter.restore()
            self._paint_state_overlays(painter, state, cx, draw_y, sprite.width(), sprite.height(), anim_on)
        else:
            self._paint_fallback_boy(painter, state, cx, 14.0 + bob_y, char_size, anim_on)

        # Compact status caption pill
        pill_rect = QRectF(cx - 56, h - 22, 112, 18)
        painter.setPen(QPen(glow_color, 1.0))
        painter.setBrush(QColor(10, 16, 32, 210))
        painter.drawRoundedRect(pill_rect, 9, 9)
        painter.setPen(QColor(PALETTE["text_primary"]))
        font = painter.font()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, f"VORTEX · {state.value}")

    def _paint_minimized_pill(self, painter: QPainter) -> None:
        c = QColor(PALETTE["accent_cyan"])
        painter.setPen(QPen(c, 2.0))
        painter.setBrush(QColor(11, 17, 34, 230))
        painter.drawEllipse(QRectF(6, 6, 62, 62))
        painter.setPen(QColor(PALETTE["text_primary"]))
        f = painter.font()
        f.setPointSize(8)
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(QRectF(6, 6, 62, 62), Qt.AlignmentFlag.AlignCenter, "VTX\nPET")

    def _paint_state_overlays(
        self,
        painter: QPainter,
        state: CompanionState,
        cx: float,
        top_y: float,
        sw: float,
        sh: float,
        anim_on: bool,
    ) -> None:
        t = self._phase
        if state == CompanionState.IDLE and anim_on:
            # Periodic eye blink + subtle glancing cyan sparkle
            if int(t * 2) % 19 == 0:
                painter.setPen(QPen(QColor(18, 28, 48, 190), 2.5))
                eye_y = top_y + sh * 0.28
                painter.drawLine(QPointF(cx - sw * 0.12, eye_y), QPointF(cx - sw * 0.04, eye_y))
                painter.drawLine(QPointF(cx + sw * 0.04, eye_y), QPointF(cx + sw * 0.12, eye_y))
        elif state == CompanionState.THINKING:
            painter.setPen(Qt.PenStyle.NoPen)
            for idx in range(3):
                ang = t + idx * 2.1
                ox = cx + sw * 0.28 + math.cos(ang) * 8.0
                oy = top_y + 10.0 + math.sin(ang) * 5.0 - idx * 7.0
                painter.setBrush(QColor(139, 92, 246, 200 - idx * 35))
                painter.drawEllipse(QPointF(ox, oy), 4.0 - idx * 0.6, 4.0 - idx * 0.6)
        elif state == CompanionState.WORKING:
            holo = QRectF(cx + sw * 0.12, top_y + sh * 0.36, sw * 0.34, sh * 0.22)
            painter.setPen(QPen(QColor(0, 229, 255, 210), 1.4))
            painter.setBrush(QColor(0, 229, 255, 45))
            painter.drawRoundedRect(holo, 5, 5)
            scan_y = holo.top() + ((math.sin(t) + 1.0) * 0.5) * holo.height()
            painter.drawLine(QPointF(holo.left() + 4, scan_y), QPointF(holo.right() - 4, scan_y))
        elif state == CompanionState.HAPPY:
            for idx in range(5):
                ang = t * 1.4 + idx * 1.25
                sx = cx + math.cos(ang) * (sw * 0.42)
                sy = top_y + sh * 0.25 + math.sin(ang * 1.5) * 18.0
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(16, 185, 129, 220) if idx % 2 == 0 else QColor(0, 229, 255, 220))
                painter.drawEllipse(QPointF(sx, sy), 3.4, 3.4)
        elif state == CompanionState.SLEEPING:
            painter.setPen(QColor(167, 139, 250, 220))
            f = painter.font()
            f.setBold(True)
            for idx, txt in enumerate(("z", "Z", "Z")):
                f.setPointSize(8 + idx * 2)
                painter.setFont(f)
                drift = (t * 6.0 + idx * 8.0) % 24.0
                painter.drawText(QPointF(cx + sw * 0.20 + idx * 7.0, top_y + 18.0 - drift), txt)
        elif state == CompanionState.SPEAKING:
            painter.setPen(QPen(QColor(0, 229, 255, 220), 2.0))
            for i in range(5):
                bar_h = 4.0 + abs(math.sin(t * 2.2 + i * 0.9)) * 10.0
                bx = cx - 12.0 + i * 6.0
                by = top_y + sh * 0.44
                painter.drawLine(QPointF(bx, by - bar_h / 2.0), QPointF(bx, by + bar_h / 2.0))
        elif state == CompanionState.ALERT:
            pulse = 4.0 + abs(math.sin(t * 2.0)) * 6.0
            painter.setPen(QPen(QColor(239, 68, 68, 220), 2.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, top_y + sh * 0.5), sw * 0.44 + pulse, sh * 0.44 + pulse)
            badge = QRectF(cx + sw * 0.24, top_y + 4.0, 20.0, 20.0)
            painter.setBrush(QColor(239, 68, 68))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(badge)
            painter.setPen(QColor("#FFFFFF"))
            f = painter.font()
            f.setBold(True)
            painter.setFont(f)
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, "!")

    def _paint_fallback_boy(
        self,
        painter: QPainter,
        state: CompanionState,
        cx: float,
        top_y: float,
        size: int,
        anim_on: bool,
    ) -> None:
        """3D-shaded stylized cartoon boy fallback renderer when PNG sprites are absent."""
        scale = size / 160.0
        # Torso hoodie
        torso_grad = QLinearGradient(
            QPointF(cx - 30 * scale, top_y + 70 * scale), QPointF(cx + 30 * scale, top_y + 138 * scale)
        )
        torso_grad.setColorAt(0.0, QColor("#1E293B"))
        torso_grad.setColorAt(1.0, QColor("#0F172A"))
        painter.setPen(QPen(QColor(PALETTE["accent_cyan"]), 1.6))
        painter.setBrush(torso_grad)
        painter.drawRoundedRect(
            QRectF(cx - 28 * scale, top_y + 72 * scale, 56 * scale, 58 * scale),
            16 * scale,
            16 * scale,
        )
        # Cyan chest core emblem
        painter.setBrush(QColor(PALETTE["accent_cyan"]))
        painter.drawEllipse(QPointF(cx, top_y + 98 * scale), 7 * scale, 7 * scale)

        # Head
        head_grad = QRadialGradient(QPointF(cx - 8 * scale, top_y + 34 * scale), 36 * scale)
        head_grad.setColorAt(0.0, QColor("#FDE2C8"))
        head_grad.setColorAt(1.0, QColor("#E2B08A"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(head_grad)
        painter.drawEllipse(QPointF(cx, top_y + 42 * scale), 30 * scale, 30 * scale)

        # Futuristic dark hair
        hair_path = QPainterPath()
        hair_path.moveTo(cx - 31 * scale, top_y + 38 * scale)
        hair_path.quadTo(cx - 20 * scale, top_y + 6 * scale, cx, top_y + 12 * scale)
        hair_path.quadTo(cx + 25 * scale, top_y + 8 * scale, cx + 31 * scale, top_y + 38 * scale)
        hair_path.quadTo(cx + 10 * scale, top_y + 24 * scale, cx - 31 * scale, top_y + 38 * scale)
        painter.setBrush(QColor("#1E1B4B"))
        painter.drawPath(hair_path)

        # Eyes
        blink = anim_on and (
            state == CompanionState.SLEEPING or (state == CompanionState.IDLE and int(self._phase * 2) % 19 == 0)
        )
        if blink:
            painter.setPen(QPen(QColor("#1E293B"), 2.0))
            painter.drawLine(
                QPointF(cx - 15 * scale, top_y + 43 * scale), QPointF(cx - 7 * scale, top_y + 43 * scale)
            )
            painter.drawLine(
                QPointF(cx + 7 * scale, top_y + 43 * scale), QPointF(cx + 15 * scale, top_y + 43 * scale)
            )
        else:
            look_x = math.sin(self._phase * 0.5) * 2.0 * scale if anim_on else 0.0
            painter.setBrush(QColor("#0F172A"))
            painter.drawEllipse(QPointF(cx - 11 * scale + look_x, top_y + 43 * scale), 4.2 * scale, 4.8 * scale)
            painter.drawEllipse(QPointF(cx + 11 * scale + look_x, top_y + 43 * scale), 4.2 * scale, 4.8 * scale)
            painter.setBrush(QColor("#38BDF8"))
            painter.drawEllipse(QPointF(cx - 12 * scale + look_x, top_y + 41 * scale), 1.6 * scale, 1.6 * scale)
            painter.drawEllipse(QPointF(cx + 10 * scale + look_x, top_y + 41 * scale), 1.6 * scale, 1.6 * scale)

        # Mouth
        painter.setPen(QPen(QColor("#7C2D12"), 1.8))
        if state == CompanionState.SPEAKING and anim_on:
            mouth_h = (2.5 + abs(math.sin(self._phase * 2.5)) * 4.5) * scale
            painter.setBrush(QColor("#7C2D12"))
            painter.drawEllipse(QPointF(cx, top_y + 56 * scale), 5.0 * scale, mouth_h)
        elif state == CompanionState.HAPPY:
            painter.drawArc(QRectF(cx - 8 * scale, top_y + 50 * scale, 16 * scale, 10 * scale), 190 * 16, 160 * 16)
        else:
            painter.drawArc(QRectF(cx - 6 * scale, top_y + 52 * scale, 12 * scale, 7 * scale), 200 * 16, 140 * 16)

        self._paint_state_overlays(painter, state, cx, top_y, size, size, anim_on)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_global = event.globalPosition().toPoint()
            self._drag_origin = self._press_global - self.frameGeometry().topLeft()
            self._was_dragged = False
            self._controller.touch_activity()
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (
            (event.buttons() & Qt.MouseButton.LeftButton)
            and self._drag_origin is not None
            and self._press_global is not None
        ):
            curr = event.globalPosition().toPoint()
            if (curr - self._press_global).manhattanLength() > 5:
                self._was_dragged = True
                self.move(curr - self._drag_origin)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._was_dragged:
                pos = self.pos()
                self._settings_repo.set("companion_pos_x", pos.x(), "companion")
                self._settings_repo.set("companion_pos_y", pos.y(), "companion")
            else:
                if self._minimized_pill:
                    self._minimized_pill = False
                    self._apply_size(self._controller.size)
                self.open_assistant_requested.emit()
            self._drag_origin = None
            self._press_global = None

    def _show_context_menu(self, global_pos: QPoint) -> None:
        menu = QMenu(self)
        open_act = QAction("Open VORTEX Assistant", self)
        open_act.triggered.connect(self.open_assistant_requested.emit)
        menu.addAction(open_act)

        min_act = QAction("Restore Full Companion" if self._minimized_pill else "Minimize to Pill", self)
        min_act.triggered.connect(self._toggle_minimized)
        menu.addAction(min_act)

        hide_act = QAction("Hide Companion", self)
        hide_act.triggered.connect(self._hide_companion)
        menu.addAction(hide_act)

        menu.addSeparator()
        state_menu = menu.addMenu("Preview State")
        for st in CompanionState:
            act = QAction(st.value, self)
            act.triggered.connect(lambda _checked=False, s=st: self._controller.set_state(s))
            state_menu.addAction(act)

        size_menu = menu.addMenu("Size")
        for label, px in (("Small (120px)", 120), ("Medium (160px)", 160), ("Large (220px)", 220)):
            act = QAction(label, self)
            act.triggered.connect(lambda _checked=False, val=px: self._set_size_preset(val))
            size_menu.addAction(act)

        anim_act = QAction(
            "Disable Animations" if self._controller.animations_enabled else "Enable Animations",
            self,
        )
        anim_act.triggered.connect(self._toggle_animations)
        menu.addAction(anim_act)

        menu.exec(global_pos)

    def _toggle_minimized(self) -> None:
        self._minimized_pill = not self._minimized_pill
        self._apply_size(self._controller.size)

    def _hide_companion(self) -> None:
        self._controller.set_visible(False)
        self.hide_requested.emit()

    def _set_size_preset(self, px: int) -> None:
        self._settings_repo.set("companion_size", px, "companion")
        self._controller.reload_settings()
        self.sync_from_controller()

    def _toggle_animations(self) -> None:
        new_val = not self._controller.animations_enabled
        self._settings_repo.set("companion_animations_enabled", new_val, "companion")
        self._controller.reload_settings()
        self.sync_from_controller()

    def stop(self) -> None:
        self._timer.stop()
        self._inactivity_timer.stop()
