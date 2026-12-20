"""Base scrollable page layout for VORTEX Neural Command Deck workspaces."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget


class BasePage(QWidget):
    """Reusable scrollable workspace container with clean typographic hierarchy."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        parent: QWidget | None = None,
        *,
        eyebrow: str = "NEURAL COMMAND DECK",
    ) -> None:
        super().__init__(parent)
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        self.body_layout = QVBoxLayout(content)
        self.body_layout.setContentsMargins(24, 18, 24, 22)
        self.body_layout.setSpacing(14)

        hdr_box = QVBoxLayout()
        hdr_box.setSpacing(3)
        eyebrow_lbl = QLabel(eyebrow.upper())
        eyebrow_lbl.setObjectName("eyebrowLabel")

        title_row = QHBoxLayout()
        header_title = QLabel(title)
        header_title.setObjectName("pageTitle")
        title_row.addWidget(header_title)
        title_row.addStretch(1)

        header_sub = QLabel(subtitle)
        header_sub.setObjectName("pageSubtitle")
        header_sub.setWordWrap(True)

        hdr_box.addWidget(eyebrow_lbl)
        hdr_box.addLayout(title_row)
        hdr_box.addWidget(header_sub)
        self.body_layout.addLayout(hdr_box)

        scroll.setWidget(content)
        root_layout.addWidget(scroll)

    def finalize(self) -> None:
        self.body_layout.addStretch(1)
