"""Minimalist QPainter telemetry sparklines and genuine foreground activity timeline strips."""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.themes.tokens import PALETTE

CATEGORY_PALETTE: dict[str, str] = {
    "Programming": PALETTE["accent_cyan"],
    "Learning": PALETTE["accent_violet"],
    "Research": "#38BDF8",
    "Documentation": "#10B981",
    "Communication": "#F59E0B",
    "Entertainment": "#EC4899",
    "Other": PALETTE["text_muted"],
}


class ThinSparklineWidget(QWidget):
    """Lightweight 1.6px trend sparkline displaying real hardware samples (no synthetic curves)."""

    def __init__(
        self,
        title: str,
        unit: str = "%",
        accent_hex: str = PALETTE["accent_cyan"],
        max_samples: int = 36,
        y_max: float = 100.0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._unit = unit
        self._accent = QColor(accent_hex)
        self._y_max = max(1.0, y_max)
        self._samples: deque[float] = deque(maxlen=max_samples)
        self.setMinimumHeight(74)
        self.setMaximumHeight(88)

    def push_sample(self, value: float) -> None:
        self._samples.append(max(0.0, min(self._y_max, float(value))))
        self.update()

    def set_series(self, values: list[float]) -> None:
        self._samples.clear()
        for v in values[-self._samples.maxlen :]:  # type: ignore[misc]
            self._samples.append(max(0.0, min(self._y_max, float(v))))
        self.update()

    def sample_count(self) -> int:
        return len(self._samples)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = float(self.width()), float(self.height())
        # Header label & latest genuine readout
        painter.setPen(QColor(PALETTE["text_secondary"]))
        font = painter.font()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            QRectF(2, 0, w * 0.65, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._title.upper(),
        )

        latest_txt = f"{self._samples[-1]:.1f}{self._unit}" if self._samples else "--"
        painter.setPen(QColor(PALETTE["text_primary"]))
        painter.drawText(
            QRectF(w * 0.55, 0, w * 0.45 - 2, 16),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            latest_txt,
        )

        plot = QRectF(4, 22, max(10.0, w - 8), max(20.0, h - 26))

        # Midpoint hairline
        painter.setPen(QPen(QColor(232, 237, 245, 18), 1.0, Qt.PenStyle.DashLine))
        mid_y = plot.top() + plot.height() * 0.5
        painter.drawLine(QPointF(plot.left(), mid_y), QPointF(plot.right(), mid_y))
        painter.setPen(QPen(QColor(232, 237, 245, 24), 1.0))
        painter.drawLine(QPointF(plot.left(), plot.bottom()), QPointF(plot.right(), plot.bottom()))

        if len(self._samples) < 2:
            painter.setPen(QColor(PALETTE["text_muted"]))
            f_sub = painter.font()
            f_sub.setBold(False)
            painter.setFont(f_sub)
            msg = "Awaiting live samples..." if not self._samples else "Collecting trend points..."
            painter.drawText(plot, Qt.AlignmentFlag.AlignCenter, msg)
            return

        vals = list(self._samples)
        n = len(vals)
        dx = plot.width() / max(1, n - 1)
        pts = [
            QPointF(plot.left() + i * dx, plot.bottom() - (v / self._y_max) * (plot.height() - 4))
            for i, v in enumerate(vals)
        ]

        line_path = QPainterPath()
        line_path.moveTo(pts[0])
        for pt in pts[1:]:
            line_path.lineTo(pt)

        fill_path = QPainterPath(line_path)
        fill_path.lineTo(QPointF(pts[-1].x(), plot.bottom()))
        fill_path.lineTo(QPointF(pts[0].x(), plot.bottom()))
        fill_path.closeSubpath()

        grad = QLinearGradient(QPointF(0, plot.top()), QPointF(0, plot.bottom()))
        c_top = QColor(self._accent)
        c_top.setAlpha(48)
        c_bot = QColor(self._accent)
        c_bot.setAlpha(0)
        grad.setColorAt(0.0, c_top)
        grad.setColorAt(1.0, c_bot)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawPath(fill_path)

        stroke = QPen(self._accent, 1.65)
        stroke.setCapStyle(Qt.PenCapStyle.RoundCap)
        stroke.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(stroke)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(line_path)

        # Latest sample endpoint dot
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._accent)
        painter.drawEllipse(pts[-1], 2.8, 2.8)


class _TimelineBarCanvas(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._segments: list[tuple[str, int, str]] = []
        self.setFixedHeight(14)

    def set_segments(self, segments: list[tuple[str, int, str]]) -> None:
        self._segments = segments
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0, 2, float(self.width()), float(self.height() - 4))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(232, 237, 245, 14))
        painter.drawRoundedRect(rect, 5, 5)

        total = sum(secs for _, secs, _ in self._segments)
        if total <= 0:
            return
        x = rect.left()
        for _cat, secs, color_hex in self._segments:
            seg_w = (secs / total) * rect.width()
            if seg_w < 2.0:
                continue
            painter.setBrush(QColor(color_hex))
            painter.drawRoundedRect(QRectF(x, rect.top(), max(2.0, seg_w - 1.5), rect.height()), 3, 3)
            x += seg_w


class ActivityTimelineWidget(QWidget):
    """Proportion timeline bar visualizing real foreground time distribution by category."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self._bar = _TimelineBarCanvas()
        layout.addWidget(self._bar)

        self._legend_label = QLabel("No foreground sessions recorded today.")
        self._legend_label.setObjectName("cardCaption")
        self._legend_label.setWordWrap(True)
        layout.addWidget(self._legend_label)

        self._footer_row = QHBoxLayout()
        layout.addLayout(self._footer_row)

    def set_distribution(self, by_category: dict[str, int]) -> None:
        cleaned = [
            (k, int(v), CATEGORY_PALETTE.get(k, PALETTE["text_muted"])) for k, v in by_category.items() if v > 0
        ]
        cleaned.sort(key=lambda item: item[1], reverse=True)
        self._bar.set_segments(cleaned)
        total = sum(s for _, s, _ in cleaned)
        if total <= 0:
            self._legend_label.setText("No foreground sessions recorded today.")
            return
        parts = []
        for cat, secs, _hex in cleaned[:4]:
            mins = secs // 60
            pct = (secs / total) * 100.0
            parts.append(f"{cat}: {mins}m ({pct:.0f}%)")
        self._legend_label.setText("  ·  ".join(parts))
