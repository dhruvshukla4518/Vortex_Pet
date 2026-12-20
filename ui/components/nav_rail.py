"""Collapsible icon-based Navigation Rail with persistent expanded/collapsed preference."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui.themes.icons import render_vector_icon
from ui.themes.tokens import PALETTE

NAV_SECTIONS: list[tuple[str, list[str]]] = [
    ("COMMAND", ["Overview", "AI Assistant", "Projects"]),
    ("TELEMETRY", ["Activity Monitor", "Screen Intelligence", "Productivity Analytics", "System Health"]),
    ("MEMORY & OPS", ["Personal Memory", "Daily Reports", "Automation"]),
    ("SYSTEM", ["Settings", "Privacy Centre"]),
]

COLLAPSED_WIDTH = 62
EXPANDED_WIDTH = 216


class NavigationRail(QFrame):
    """Smoothly collapsible left navigation rail with vector glyphs and section hierarchy."""

    page_selected = Signal(str)
    expanded_changed = Signal(bool)

    def __init__(
        self,
        *,
        initial_expanded: bool = True,
        app_version: str = "1.0.0",
        reduced_motion: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("navRail")
        self._expanded = initial_expanded
        self._reduced_motion = reduced_motion
        self._active_page = "Overview"

        w = EXPANDED_WIDTH if initial_expanded else COLLAPSED_WIDTH
        self.setMinimumWidth(w)
        self.setMaximumWidth(w)

        self._anim_min: QPropertyAnimation | None = None
        self._anim_max: QPropertyAnimation | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 14, 10, 14)
        root.setSpacing(4)

        # Header row: brand + toggle button
        hdr = QHBoxLayout()
        hdr.setContentsMargins(4, 0, 2, 8)
        hdr.setSpacing(6)

        self._brand_col = QVBoxLayout()
        self._brand_col.setSpacing(1)
        self._brand_title = QLabel("VORTEX")
        self._brand_title.setObjectName("brandTitle")
        self._brand_sub = QLabel("NEURAL COMMAND DECK")
        self._brand_sub.setObjectName("brandSub")
        self._brand_col.addWidget(self._brand_title)
        self._brand_col.addWidget(self._brand_sub)
        hdr.addLayout(self._brand_col, 1)

        self.toggle_btn = QPushButton()
        self.toggle_btn.setObjectName("railToggleBtn")
        self.toggle_btn.setFixedSize(30, 30)
        self.toggle_btn.setIcon(render_vector_icon("collapse", PALETTE["text_secondary"], 16))
        self.toggle_btn.setToolTip("Collapse or expand navigation labels")
        self.toggle_btn.clicked.connect(self.toggle_expanded)
        hdr.addWidget(self.toggle_btn)
        root.addLayout(hdr)

        self.buttons: dict[str, QPushButton] = {}
        self._group_labels: list[QLabel] = []

        for group_name, items in NAV_SECTIONS:
            lbl = QLabel(group_name)
            lbl.setObjectName("railGroupLabel")
            root.addWidget(lbl)
            self._group_labels.append(lbl)

            for item in items:
                btn = QPushButton(f"  {item}")
                btn.setObjectName("navButton")
                btn.setProperty("active", "false")
                btn.setToolTip(item)
                btn.setIconSize(QSize(17, 17))
                btn.setIcon(render_vector_icon(item, PALETTE["text_secondary"], 17))
                btn.clicked.connect(lambda _checked=False, key=item: self.page_selected.emit(key))
                root.addWidget(btn)
                self.buttons[item] = btn

        root.addStretch(1)

        self._footer_lbl = QLabel(f"v{app_version} · LOCAL-FIRST")
        self._footer_lbl.setObjectName("brandSub")
        self._footer_lbl.setContentsMargins(6, 4, 4, 0)
        root.addWidget(self._footer_lbl)

        self._sync_labels()

    @property
    def is_expanded(self) -> bool:
        return self._expanded

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced_motion = reduced

    def set_expanded(self, expanded: bool, *, emit_signal: bool = True) -> None:
        if self._expanded == expanded:
            return
        self._expanded = expanded
        target_w = EXPANDED_WIDTH if expanded else COLLAPSED_WIDTH
        self._sync_labels()

        if self._reduced_motion:
            self.setMinimumWidth(target_w)
            self.setMaximumWidth(target_w)
        else:
            start_w = self.width() or (COLLAPSED_WIDTH if expanded else EXPANDED_WIDTH)
            self._anim_min = QPropertyAnimation(self, b"minimumWidth", self)
            self._anim_min.setDuration(170)
            self._anim_min.setStartValue(start_w)
            self._anim_min.setEndValue(target_w)
            self._anim_min.setEasingCurve(QEasingCurve.Type.OutCubic)

            self._anim_max = QPropertyAnimation(self, b"maximumWidth", self)
            self._anim_max.setDuration(170)
            self._anim_max.setStartValue(start_w)
            self._anim_max.setEndValue(target_w)
            self._anim_max.setEasingCurve(QEasingCurve.Type.OutCubic)

            self._anim_min.start()
            self._anim_max.start()

        if emit_signal:
            self.expanded_changed.emit(self._expanded)

    def toggle_expanded(self) -> None:
        self.set_expanded(not self._expanded, emit_signal=True)

    def _sync_labels(self) -> None:
        show_text = self._expanded
        self._brand_title.setVisible(show_text)
        self._brand_sub.setVisible(show_text)
        self._footer_lbl.setVisible(show_text)
        for lbl in self._group_labels:
            lbl.setVisible(show_text)
        for name, btn in self.buttons.items():
            btn.setText(f"  {name}" if show_text else "")

    def set_active(self, page_name: str) -> None:
        self._active_page = page_name
        for name, btn in self.buttons.items():
            is_act = name == page_name
            btn.setProperty("active", "true" if is_act else "false")
            icon_color = PALETTE["accent_cyan"] if is_act else PALETTE["text_secondary"]
            btn.setIcon(render_vector_icon(name, icon_color, 17))
            btn.style().unpolish(btn)
            btn.style().polish(btn)
