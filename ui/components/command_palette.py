"""Keyboard-accessible Ctrl+K Command Palette with safety confirmations for critical ops."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from ui.themes.icons import render_vector_icon
from ui.themes.tokens import PALETTE


@dataclass(slots=True)
class CommandAction:
    action_id: str
    title: str
    subtitle: str
    category: str
    icon_key: str
    callback: Callable[[], None]
    requires_confirmation: bool = False
    confirmation_prompt: str = ""


class CommandPaletteDialog(QDialog):
    """Quick-command overlay triggered via Ctrl+K; blocks dangerous commands behind explicit confirmation."""

    def __init__(self, actions: list[CommandAction], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._actions = actions
        self._filtered: list[CommandAction] = list(actions)

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.resize(560, 400)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)

        frame = QFrame()
        frame.setObjectName("commandPalette")
        inner = QVBoxLayout(frame)
        inner.setContentsMargins(14, 14, 14, 12)
        inner.setSpacing(10)

        top_row = QHBoxLayout()
        eyebrow = QLabel("VORTEX COMMAND PALETTE")
        eyebrow.setObjectName("eyebrowLabel")
        shortcut_hint = QLabel("ESC TO CLOSE · ENTER TO RUN")
        shortcut_hint.setObjectName("cardCaption")
        top_row.addWidget(eyebrow)
        top_row.addStretch(1)
        top_row.addWidget(shortcut_hint)
        inner.addLayout(top_row)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Type a workspace or command (e.g. Overview, Report, Backup, Gmail)..."
        )
        self.search_input.textChanged.connect(self._apply_filter)
        self.search_input.installEventFilter(self)
        inner.addWidget(self.search_input)

        self.results_list = QListWidget()
        self.results_list.itemActivated.connect(lambda _item: self.execute_selected())
        inner.addWidget(self.results_list, 1)

        outer.addWidget(frame)
        self._apply_filter("")

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if obj is self.search_input and event.type() == QEvent.Type.KeyPress:
            key = event.key()  # type: ignore[attr-defined]
            if key == Qt.Key.Key_Down and self.results_list.count() > 0:
                nxt = min(self.results_list.count() - 1, self.results_list.currentRow() + 1)
                self.results_list.setCurrentRow(nxt)
                return True
            if key == Qt.Key.Key_Up and self.results_list.count() > 0:
                prv = max(0, self.results_list.currentRow() - 1)
                self.results_list.setCurrentRow(prv)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.execute_selected()
                return True
        return super().eventFilter(obj, event)

    def _apply_filter(self, query: str) -> None:
        q = query.strip().lower()
        if not q:
            self._filtered = list(self._actions)
        else:
            self._filtered = [
                a
                for a in self._actions
                if q in a.title.lower() or q in a.subtitle.lower() or q in a.category.lower()
            ]

        self.results_list.clear()
        for act in self._filtered:
            prefix = "[CONFIRM] " if act.requires_confirmation else ""
            item = QListWidgetItem(f"{prefix}{act.title}   —   {act.subtitle}")
            color = PALETTE["danger"] if act.requires_confirmation else PALETTE["accent_cyan"]
            item.setIcon(render_vector_icon(act.icon_key, color, 16))
            item.setData(Qt.ItemDataRole.UserRole, act.action_id)
            self.results_list.addItem(item)
        if self.results_list.count() > 0:
            self.results_list.setCurrentRow(0)

    def execute_selected(self) -> bool:
        row = self.results_list.currentRow()
        if row < 0 or row >= len(self._filtered):
            return False
        act = self._filtered[row]
        if act.requires_confirmation:
            msg = act.confirmation_prompt or f"Confirm running '{act.title}'?"
            reply = QMessageBox.question(
                self,
                f"Confirm Action: {act.title}",
                msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False
        self.accept()
        act.callback()
        return True

    def open_centered(self) -> None:
        if self.parentWidget() is not None:
            geo = self.parentWidget().geometry()
            self.move(
                geo.center().x() - self.width() // 2,
                geo.top() + max(72, int(geo.height() * 0.16)),
            )
        self.search_input.clear()
        self._apply_filter("")
        self.search_input.setFocus()
        self.exec()
