"""Minimalist vector line icons rendered in-process via QPainter (zero external icon assets)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def render_vector_icon(name: str, color_hex: str, size: int = 18) -> QIcon:
    """Render a razor-sharp geometric monochrome QIcon for Command Deck navigation & palette."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    pen = QPen(QColor(color_hex), 1.55)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    m = s * 0.17
    w = s - 2 * m
    cx, cy = s / 2.0, s / 2.0
    key = name.lower()

    if "overview" in key or "grid" in key:
        half = w * 0.42
        painter.drawRoundedRect(QRectF(m, m, half, half), 2, 2)
        painter.drawRoundedRect(QRectF(s - m - half, m, half, half), 2, 2)
        painter.drawRoundedRect(QRectF(m, s - m - half, half, half), 2, 2)
        painter.drawRoundedRect(QRectF(s - m - half, s - m - half, half, half), 2, 2)
    elif "assistant" in key or "ai" in key or "spark" in key:
        path = QPainterPath()
        path.moveTo(cx, m)
        path.quadTo(cx, cy, s - m, cy)
        path.quadTo(cx, cy, cx, s - m)
        path.quadTo(cx, cy, m, cy)
        path.quadTo(cx, cy, cx, m)
        painter.drawPath(path)
    elif "activity" in key or "pulse" in key:
        path = QPainterPath()
        path.moveTo(m, cy + 1)
        path.lineTo(m + w * 0.25, cy + 1)
        path.lineTo(m + w * 0.42, m + 1)
        path.lineTo(m + w * 0.62, s - m - 1)
        path.lineTo(m + w * 0.78, cy + 1)
        path.lineTo(s - m, cy + 1)
        painter.drawPath(path)
    elif "screen" in key or "eye" in key:
        painter.drawRoundedRect(QRectF(m, m + 1.5, w, w * 0.68), 2, 2)
        painter.drawLine(QPointF(cx - 2.5, s - m), QPointF(cx + 2.5, s - m))
        painter.drawEllipse(QPointF(cx, m + 1.5 + w * 0.34), 2.0, 2.0)
    elif "memory" in key or "db" in key:
        painter.drawEllipse(QRectF(m + 1, m, w - 2, 4.5))
        painter.drawLine(QPointF(m + 1, m + 2.2), QPointF(m + 1, s - m - 2.2))
        painter.drawLine(QPointF(s - m - 1, m + 2.2), QPointF(s - m - 1, s - m - 2.2))
        painter.drawArc(QRectF(m + 1, s - m - 4.5, w - 2, 4.5), 180 * 16, 180 * 16)
    elif "project" in key or "goal" in key:
        painter.drawEllipse(QPointF(cx, cy), w * 0.46, w * 0.46)
        painter.drawEllipse(QPointF(cx, cy), w * 0.22, w * 0.22)
        painter.drawLine(QPointF(cx, cy), QPointF(s - m, m))
    elif "analytic" in key or "chart" in key:
        painter.drawLine(QPointF(m, s - m), QPointF(s - m, s - m))
        painter.drawLine(QPointF(m + 2, s - m), QPointF(m + 2, cy + 1))
        painter.drawLine(QPointF(cx, s - m), QPointF(cx, m + 2))
        painter.drawLine(QPointF(s - m - 2, s - m), QPointF(s - m - 2, m + 4))
    elif "report" in key or "mail" in key:
        painter.drawRoundedRect(QRectF(m, m + 1.5, w, w - 3), 2, 2)
        painter.drawLine(QPointF(m + 1.5, m + 3), QPointF(cx, cy + 1))
        painter.drawLine(QPointF(s - m - 1.5, m + 3), QPointF(cx, cy + 1))
    elif "automation" in key or "terminal" in key:
        painter.drawRoundedRect(QRectF(m, m + 1, w, w - 2), 2, 2)
        painter.drawLine(QPointF(m + 3, m + 5), QPointF(m + 6, cy))
        painter.drawLine(QPointF(m + 6, cy), QPointF(m + 3, s - m - 4))
        painter.drawLine(QPointF(cx + 1, s - m - 4), QPointF(s - m - 3, s - m - 4))
    elif "health" in key or "cpu" in key:
        painter.drawRoundedRect(QRectF(m + 2.5, m + 2.5, w - 5, w - 5), 2, 2)
        for off in (-2.5, 2.5):
            painter.drawLine(QPointF(cx + off, m), QPointF(cx + off, m + 2.5))
            painter.drawLine(QPointF(cx + off, s - m - 2.5), QPointF(cx + off, s - m))
            painter.drawLine(QPointF(m, cy + off), QPointF(m + 2.5, cy + off))
            painter.drawLine(QPointF(s - m - 2.5, cy + off), QPointF(s - m, cy + off))
    elif "setting" in key:
        painter.drawEllipse(QPointF(cx, cy), w * 0.22, w * 0.22)
        for off_x, off_y in ((0, -w * 0.42), (0, w * 0.42), (-w * 0.42, 0), (w * 0.42, 0)):
            painter.drawLine(QPointF(cx + off_x * 0.72, cy + off_y * 0.72), QPointF(cx + off_x, cy + off_y))
    elif "privacy" in key or "shield" in key:
        path = QPainterPath()
        path.moveTo(cx, m)
        path.lineTo(s - m, m + w * 0.22)
        path.quadTo(s - m, cy + w * 0.25, cx, s - m)
        path.quadTo(m, cy + w * 0.25, m, m + w * 0.22)
        path.closeSubpath()
        painter.drawPath(path)
    elif "collapse" in key or "menu" in key:
        painter.drawLine(QPointF(m, m + 2), QPointF(s - m, m + 2))
        painter.drawLine(QPointF(m, cy), QPointF(s - m - 3, cy))
        painter.drawLine(QPointF(m, s - m - 2), QPointF(s - m, s - m - 2))
    else:
        painter.drawEllipse(QPointF(cx, cy), w * 0.38, w * 0.38)

    painter.end()
    return QIcon(pix)
