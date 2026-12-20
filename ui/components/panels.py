"""Reusable Neural Command Deck translucent glass panels and hairline operational rows."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.themes.tokens import PALETTE


class GlassPanel(QFrame):
    """Subtle frosted slate panel replacing monotonous bordered rectangles."""

    def __init__(
        self,
        eyebrow: str = "",
        trailing_text: str = "",
        *,
        accent: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("glassPanelAccent" if accent else "glassPanel")

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(16, 14, 16, 14)
        self.main_layout.setSpacing(10)

        if eyebrow or trailing_text:
            hdr_row = QHBoxLayout()
            hdr_row.setContentsMargins(0, 0, 0, 2)
            self.eyebrow_label = QLabel(eyebrow.upper())
            self.eyebrow_label.setObjectName("eyebrowLabel")
            hdr_row.addWidget(self.eyebrow_label)
            hdr_row.addStretch(1)
            self.trailing_label = QLabel(trailing_text)
            self.trailing_label.setObjectName("cardCaption")
            hdr_row.addWidget(self.trailing_label)
            self.main_layout.addLayout(hdr_row)
        else:
            self.eyebrow_label = QLabel("")
            self.trailing_label = QLabel("")


class StatusRowWidget(QFrame):
    """Compact hairline-divided row exposing title/value/caption semantics."""

    def __init__(
        self,
        title: str,
        value: str = "--",
        caption: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("hairlineRow")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 6, 2, 8)
        layout.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        self.value_label = QLabel(value)
        self.value_label.setStyleSheet(
            f"color: {PALETTE['text_primary']}; font-size: 13px; font-weight: 700; background: transparent;"
        )
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.title_label)
        top.addStretch(1)
        top.addWidget(self.value_label)

        self.caption_label = QLabel(caption)
        self.caption_label.setObjectName("cardCaption")
        self.caption_label.setWordWrap(True)

        layout.addLayout(top)
        layout.addWidget(self.caption_label)

    def set_value(self, value: str, caption: str | None = None, color: str | None = None) -> None:
        self.value_label.setText(value)
        tone = color or PALETTE["text_primary"]
        self.value_label.setStyleSheet(
            f"color: {tone}; font-size: 13px; font-weight: 700; background: transparent;"
        )
        if caption is not None:
            self.caption_label.setText(caption)
