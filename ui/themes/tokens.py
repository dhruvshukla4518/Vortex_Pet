"""VORTEX Neural Command Deck design tokens and minimal sci-fi stylesheet."""

from __future__ import annotations

FONT_STACK = '"Inter", "Space Grotesk", "Segoe UI Variable", "Segoe UI", sans-serif'

PALETTE = {
    "bg_canvas": "#090D16",
    "bg_rail": "#0B101B",
    "bg_sidebar": "#0B101B",
    "bg_panel": "#0E1420",
    "bg_card": "#151C29",
    "bg_surface": "#151C29",
    "bg_surface_elevated": "#1C2536",
    "bg_card_alt": "#1C2536",
    "bg_input": "#0C121D",
    "border_subtle": "#1E283A",
    "border_hairline": "rgba(232, 237, 245, 0.08)",
    "border_focus": "#35D9F5",
    "accent_cyan": "#35D9F5",
    "accent_cyan_dim": "#14667B",
    "accent_violet": "#9875FF",
    "accent_violet_dim": "#4A3294",
    "text_primary": "#E8EDF5",
    "text_secondary": "#8995A8",
    "text_muted": "#616E82",
    "success": "#10B981",
    "warning": "#F59E0B",
    "danger": "#EF4444",
}


def build_stylesheet() -> str:
    """Build the unified Neural Command Deck PySide6 QSS stylesheet."""
    p = PALETTE
    return f"""
    QMainWindow, QWidget {{
        background-color: {p["bg_canvas"]};
        color: {p["text_primary"]};
        font-family: {FONT_STACK};
        font-size: 13px;
    }}

    QFrame#navRail {{
        background-color: {p["bg_rail"]};
        border-right: 1px solid rgba(232, 237, 245, 0.07);
    }}

    QFrame#sidebar {{
        background-color: {p["bg_rail"]};
        border-right: 1px solid rgba(232, 237, 245, 0.07);
    }}

    QLabel#brandTitle {{
        color: {p["text_primary"]};
        font-size: 15px;
        font-weight: 700;
        letter-spacing: 3px;
        background: transparent;
    }}

    QLabel#brandSub {{
        color: {p["text_secondary"]};
        font-size: 10px;
        letter-spacing: 0.6px;
        background: transparent;
    }}

    QLabel#railGroupLabel {{
        color: {p["text_muted"]};
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1.2px;
        padding: 6px 10px 2px 10px;
        background: transparent;
    }}

    QPushButton#navButton {{
        background-color: transparent;
        color: {p["text_secondary"]};
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 8px 10px;
        text-align: left;
        font-weight: 500;
    }}

    QPushButton#navButton:hover {{
        background-color: rgba(232, 237, 245, 0.04);
        color: {p["text_primary"]};
        border: 1px solid rgba(232, 237, 245, 0.06);
    }}

    QPushButton#navButton[active="true"] {{
        background-color: rgba(53, 217, 245, 0.09);
        color: {p["accent_cyan"]};
        border: 1px solid rgba(53, 217, 245, 0.24);
        border-left: 2px solid {p["accent_cyan"]};
        font-weight: 600;
    }}

    QPushButton#railToggleBtn {{
        background-color: transparent;
        color: {p["text_secondary"]};
        border: 1px solid rgba(232, 237, 245, 0.07);
        border-radius: 7px;
        padding: 6px;
    }}

    QPushButton#railToggleBtn:hover {{
        color: {p["accent_cyan"]};
        border-color: rgba(53, 217, 245, 0.35);
    }}

    QFrame#monitoringBar {{
        background-color: rgba(14, 20, 32, 0.94);
        border-bottom: 1px solid rgba(232, 237, 245, 0.07);
    }}

    QFrame#glassPanel, QFrame#card {{
        background-color: rgba(21, 28, 41, 0.88);
        border: 1px solid rgba(232, 237, 245, 0.07);
        border-radius: 12px;
    }}

    QFrame#glassPanelAccent, QFrame#cardHighlight {{
        background-color: rgba(21, 28, 41, 0.94);
        border: 1px solid rgba(53, 217, 245, 0.22);
        border-radius: 12px;
    }}

    QFrame#heroStage {{
        background-color: rgba(21, 28, 41, 0.95);
        border: 1px solid rgba(53, 217, 245, 0.26);
        border-radius: 14px;
    }}

    QFrame#hairlineRow {{
        background-color: transparent;
        border: none;
        border-bottom: 1px solid rgba(232, 237, 245, 0.06);
    }}

    QFrame#commandPalette {{
        background-color: rgba(15, 21, 33, 0.98);
        border: 1px solid rgba(53, 217, 245, 0.35);
        border-radius: 14px;
    }}

    QLabel#pageTitle {{
        color: {p["text_primary"]};
        font-size: 19px;
        font-weight: 700;
        letter-spacing: -0.2px;
        background: transparent;
    }}

    QLabel#pageSubtitle {{
        color: {p["text_secondary"]};
        font-size: 12px;
        background: transparent;
    }}

    QLabel#eyebrowLabel, QLabel#sectionHeader {{
        color: {p["text_secondary"]};
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1.1px;
        background: transparent;
    }}

    QLabel#cardTitle {{
        color: {p["text_secondary"]};
        font-size: 11px;
        font-weight: 600;
        letter-spacing: 0.3px;
        background: transparent;
    }}

    QLabel#cardValue {{
        color: {p["text_primary"]};
        font-size: 19px;
        font-weight: 700;
        background: transparent;
    }}

    QLabel#cardCaption {{
        color: {p["text_muted"]};
        font-size: 11px;
        background: transparent;
    }}

    QPushButton {{
        background-color: rgba(28, 37, 54, 0.85);
        color: {p["text_primary"]};
        border: 1px solid rgba(232, 237, 245, 0.10);
        border-radius: 7px;
        padding: 7px 13px;
        font-weight: 600;
        font-size: 12px;
    }}

    QPushButton:hover {{
        background-color: {p["bg_surface_elevated"]};
        border-color: rgba(53, 217, 245, 0.45);
    }}

    QPushButton:disabled {{
        background-color: rgba(21, 28, 41, 0.5);
        color: {p["text_muted"]};
        border-color: rgba(232, 237, 245, 0.04);
    }}

    QPushButton#primaryBtn {{
        background-color: rgba(53, 217, 245, 0.16);
        color: {p["accent_cyan"]};
        border: 1px solid rgba(53, 217, 245, 0.48);
    }}

    QPushButton#primaryBtn:hover {{
        background-color: rgba(53, 217, 245, 0.25);
        color: #FFFFFF;
    }}

    QPushButton#primaryBtn:disabled {{
        background-color: rgba(21, 28, 41, 0.5);
        color: {p["text_muted"]};
        border-color: rgba(53, 217, 245, 0.12);
    }}

    QPushButton#violetBtn {{
        background-color: rgba(152, 117, 255, 0.16);
        color: {p["accent_violet"]};
        border: 1px solid rgba(152, 117, 255, 0.45);
    }}

    QPushButton#violetBtn:hover {{
        background-color: rgba(152, 117, 255, 0.26);
        color: #FFFFFF;
    }}

    QPushButton#dangerBtn {{
        background-color: rgba(239, 68, 68, 0.16);
        color: #FCA5A5;
        border: 1px solid rgba(239, 68, 68, 0.50);
    }}

    QPushButton#dangerBtn:hover {{
        background-color: rgba(239, 68, 68, 0.28);
        color: #FFFFFF;
    }}

    QPushButton#cmdTriggerBtn {{
        background-color: rgba(12, 18, 29, 0.85);
        color: {p["text_secondary"]};
        border: 1px solid rgba(232, 237, 245, 0.10);
        border-radius: 7px;
        padding: 5px 12px;
        font-size: 11px;
        font-weight: 500;
    }}

    QPushButton#cmdTriggerBtn:hover {{
        color: {p["accent_cyan"]};
        border-color: rgba(53, 217, 245, 0.40);
    }}

    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background-color: {p["bg_input"]};
        color: {p["text_primary"]};
        border: 1px solid rgba(232, 237, 245, 0.10);
        border-radius: 8px;
        padding: 7px 10px;
    }}

    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
        border: 1px solid rgba(53, 217, 245, 0.65);
    }}

    QTableWidget, QListWidget {{
        background-color: {p["bg_panel"]};
        alternate-background-color: rgba(21, 28, 41, 0.65);
        gridline-color: rgba(232, 237, 245, 0.04);
        border: 1px solid rgba(232, 237, 245, 0.07);
        border-radius: 10px;
        outline: 0;
    }}

    QTableWidget::item, QListWidget::item {{
        padding: 5px 8px;
        border-bottom: 1px solid rgba(232, 237, 245, 0.04);
    }}

    QTableWidget::item:selected, QListWidget::item:selected {{
        background-color: rgba(53, 217, 245, 0.14);
        color: {p["text_primary"]};
    }}

    QHeaderView::section {{
        background-color: {p["bg_card"]};
        color: {p["text_secondary"]};
        padding: 7px 8px;
        border: none;
        border-bottom: 1px solid rgba(232, 237, 245, 0.08);
        font-size: 11px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.4px;
    }}

    QTabWidget::pane {{
        border: 1px solid rgba(232, 237, 245, 0.07);
        border-radius: 10px;
        background-color: rgba(21, 28, 41, 0.55);
    }}

    QTabBar::tab {{
        background-color: transparent;
        color: {p["text_secondary"]};
        padding: 8px 14px;
        border: none;
        border-bottom: 2px solid transparent;
        margin-right: 6px;
        font-weight: 600;
        font-size: 12px;
    }}

    QTabBar::tab:hover {{
        color: {p["text_primary"]};
    }}

    QTabBar::tab:selected {{
        color: {p["accent_cyan"]};
        border-bottom: 2px solid {p["accent_cyan"]};
    }}

    QProgressBar {{
        background-color: {p["bg_input"]};
        border: 1px solid rgba(232, 237, 245, 0.08);
        border-radius: 6px;
        text-align: center;
        color: {p["text_primary"]};
        font-size: 11px;
        font-weight: 600;
        min-height: 18px;
    }}

    QProgressBar::chunk {{
        background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {p["accent_cyan"]}, stop:1 {p["accent_violet"]});
        border-radius: 5px;
    }}

    QScrollArea {{
        border: none;
        background-color: transparent;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(137, 149, 168, 0.25);
        border-radius: 3px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: rgba(53, 217, 245, 0.45);
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}

    QCheckBox {{
        spacing: 8px;
        background: transparent;
    }}
    """
