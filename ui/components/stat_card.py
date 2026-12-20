"""Refined translucent metric strip tile preserving StatCard API compatibility."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class StatCard(QFrame):
    """Neural Command Deck telemetry tile with title, crisp value, and muted caption."""

    def __init__(
        self,
        title: str,
        value: str = "--",
        caption: str = "",
        highlight: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("glassPanelAccent" if highlight else "glassPanel")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        self.title_label = QLabel(title.upper())
        self.title_label.setObjectName("eyebrowLabel")

        self.value_label = QLabel(value)
        self.value_label.setObjectName("cardValue")
        self.value_label.setWordWrap(True)

        self.caption_label = QLabel(caption)
        self.caption_label.setObjectName("cardCaption")
        self.caption_label.setWordWrap(True)

        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.caption_label)
        layout.addStretch(1)

    def set_value(self, value: str, caption: str | None = None, color: str | None = None) -> None:
        self.value_label.setText(value)
        if color:
            self.value_label.setStyleSheet(
                f"color: {color}; font-size: 18px; font-weight: 700; background: transparent;"
            )
        else:
            self.value_label.setStyleSheet("")
        if caption is not None:
            self.caption_label.setText(caption)
