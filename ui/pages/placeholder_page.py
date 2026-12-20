"""Clean phase-readiness page for upcoming VORTEX modules (Phases 2-8)."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from ui.pages.base_page import BasePage
from ui.themes.tokens import PALETTE


class PlaceholderPage(BasePage):
    """Informative empty-state page showing scheduled phase and architectural safeguards."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        phase_label: str,
        capabilities: list[str],
        safeguard_note: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(title, subtitle, parent)

        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        badge = QLabel(phase_label)
        badge.setStyleSheet(f"color: {PALETTE['accent_cyan']}; font-weight: 700; font-size: 13px;")
        layout.addWidget(badge)

        caps_text = "\n".join(f"- {item}" for item in capabilities)
        caps_label = QLabel(caps_text)
        caps_label.setWordWrap(True)
        layout.addWidget(caps_label)

        note = QLabel(f"Safeguard: {safeguard_note}")
        note.setObjectName("cardCaption")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.body_layout.addWidget(card)
        self.finalize()
