"""Screen Intelligence & Automatic Temporary Cleanup page."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ui.components.panels import GlassPanel, StatusRowWidget
from ui.pages.base_page import BasePage
from ui.themes.tokens import PALETTE

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


class ScreenIntelligencePage(BasePage):
    """User-controlled local OCR context extraction and temporary evidence lifecycle view."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "Screen Intelligence",
            "User-controlled local OCR understanding with automatic sensitive-window skipping and verified temp cleanup.",
            parent,
            eyebrow="EPHEMERAL VISION & CLEANUP",
        )
        self._container = container

        # Unified Contextual Status Strip Panel
        status_panel = GlassPanel("CAPTURE LIFECYCLE & OCR ENGINE", "Disabled by Default")
        strip = QHBoxLayout()
        strip.setSpacing(16)
        self.capture_card = StatusRowWidget("Screen Capture", "Disabled", "Explicit user opt-in required")
        self.ocr_card = StatusRowWidget("Tesseract OCR Engine", "--", "Local text extraction")
        self.temp_card = StatusRowWidget("Temp Storage Used", "0 KB", "Purged after verified processing")
        self.skipped_card = StatusRowWidget("Sensitive Skips", "0", "Excluded apps never captured")
        for w in (self.capture_card, self.ocr_card, self.temp_card, self.skipped_card):
            strip.addWidget(w, 1)
        status_panel.main_layout.addLayout(strip)
        self.body_layout.addWidget(status_panel)

        # Controls card
        ctrl_card = QFrame()
        ctrl_card.setObjectName("card")
        ctrl_layout = QVBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(16, 14, 16, 14)
        ctrl_layout.setSpacing(10)

        self.enable_check = QCheckBox(
            "Enable user-controlled periodic screen context capture (when Monitoring is Running)"
        )
        self.enable_check.setChecked(self._container.screen_intel.is_enabled())
        self.enable_check.toggled.connect(self._on_toggle)
        ctrl_layout.addWidget(self.enable_check)

        opts = QHBoxLayout()
        opts.addWidget(QLabel("Interval (sec):"))
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(10, 300)
        self.interval_spin.setValue(int(self._container.settings_repo.get("screen_capture_interval_sec", 30)))

        opts.addWidget(self.interval_spin)
        opts.addWidget(QLabel("Max Resolution:"))
        self.res_combo = QComboBox()
        self.res_combo.addItems(["960x540", "1280x720", "1600x900"])
        self.res_combo.setCurrentText("1280x720")
        opts.addWidget(self.res_combo)

        save_btn = QPushButton("Apply")
        save_btn.clicked.connect(self._apply_settings)
        capture_now_btn = QPushButton("Capture & Analyze Once")
        capture_now_btn.setObjectName("primaryBtn")
        capture_now_btn.clicked.connect(self._capture_once)
        cleanup_btn = QPushButton("Run Manual Temp Cleanup")
        cleanup_btn.clicked.connect(self._manual_cleanup)

        opts.addWidget(save_btn)
        opts.addStretch(1)
        opts.addWidget(capture_now_btn)
        opts.addWidget(cleanup_btn)
        ctrl_layout.addLayout(opts)
        self.body_layout.addWidget(ctrl_card)

        ocr_hdr = QLabel("RECENT LOCAL SCREEN SUMMARIES (EPHEMERAL SCREENSHOTS PURGED)")
        ocr_hdr.setObjectName("sectionHeader")
        self.body_layout.addWidget(ocr_hdr)

        self.results_table = QTableWidget(0, 5)
        self.results_table.setHorizontalHeaderLabels(
            ["Cycle ID", "Status", "App", "Screenshot Deleted", "Summary / Reason"]
        )
        self.results_table.horizontalHeader().setStretchLastSection(True)
        self.results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.results_table.setMinimumHeight(175)
        self.body_layout.addWidget(self.results_table)

        cln_hdr = QLabel("CLEANUP LIFECYCLE AUDIT LOG")
        cln_hdr.setObjectName("sectionHeader")
        self.body_layout.addWidget(cln_hdr)

        self.cleanup_table = QTableWidget(0, 5)
        self.cleanup_table.setHorizontalHeaderLabels(["Cycle", "Status", "Scanned", "Deleted", "Bytes Reclaimed"])
        self.cleanup_table.horizontalHeader().setStretchLastSection(True)
        self.cleanup_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.cleanup_table.setMinimumHeight(165)
        self.body_layout.addWidget(self.cleanup_table)

        self.finalize()
        self.refresh_state()

    def _on_toggle(self, checked: bool) -> None:
        self._container.screen_intel.set_enabled(checked)
        self._container.audit.record(
            "SCREEN_INTEL_TOGGLED",
            action="screen.toggle",
            status="success",
            details={"enabled": checked},
        )
        self.refresh_state()

    def _apply_settings(self) -> None:
        self._container.settings_repo.set("screen_capture_interval_sec", self.interval_spin.value(), "privacy")
        w_str, h_str = self.res_combo.currentText().split("x", 1)
        self._container.settings_repo.set("screen_max_width", int(w_str), "privacy")
        self._container.settings_repo.set("screen_max_height", int(h_str), "privacy")
        self.refresh_state()

    def _capture_once(self) -> None:
        res = self._container.screen_intel.capture_and_process_once(force=True)
        self.refresh_state()
        QMessageBox.information(
            self,
            "Screen Intelligence",
            f"Cycle {res.cycle_id}: {res.status}\n{res.reason}",
        )

    def _manual_cleanup(self) -> None:
        stats = self._container.cleanup.manual_cleanup()
        self.refresh_state()
        QMessageBox.information(
            self,
            "Temp Cleanup Complete",
            f"Scanned: {stats['files_scanned']} | Deleted: {stats['files_deleted']} | "
            f"Reclaimed: {stats['bytes_reclaimed']} bytes",
        )

    def refresh_state(self) -> None:
        enabled = self._container.screen_intel.is_enabled()
        self.enable_check.blockSignals(True)
        self.enable_check.setChecked(enabled)
        self.enable_check.blockSignals(False)

        self.capture_card.set_value(
            "Enabled" if enabled else "Disabled",
            "Active only when Monitoring is Running" if enabled else "No background screen capture",
            PALETTE["success"] if enabled else PALETTE["text_secondary"],
        )

        if self._container.screen_intel.tesseract_available():
            self.ocr_card.set_value("Ready", "Local Tesseract OCR detected", PALETTE["success"])
        else:
            self.ocr_card.set_value(
                "Binary Missing",
                "Install tesseract.exe to enable OCR text extraction",
                PALETTE["warning"],
            )

        count, total_bytes, cap_bytes = self._container.cleanup.temp_usage_stats()
        self.temp_card.set_value(
            f"{total_bytes / 1024:.1f} KB ({count} files)",
            f"Cap: {cap_bytes // (1024 * 1024)} MB | Only temp files",
        )
        self.skipped_card.set_value(
            str(self._container.screen_intel.skipped_sensitive_count),
            "Protected apps automatically skipped",
        )

        results = self._container.screen_intel.recent_results()
        self.results_table.setRowCount(len(results))
        for idx, r in enumerate(results):
            summary = r.extracted_summary or r.reason
            for col, txt in enumerate([r.cycle_id, r.status, r.process_name, str(r.screenshot_deleted), summary]):
                self.results_table.setItem(idx, col, QTableWidgetItem(txt))

        logs = self._container.cleanup.recent_logs(limit=25)
        self.cleanup_table.setRowCount(len(logs))
        for idx, row in enumerate(logs):
            for col, txt in enumerate(
                [
                    row.cycle_id,
                    row.status,
                    str(row.files_scanned),
                    str(row.files_deleted),
                    str(row.bytes_reclaimed),
                ]
            ):
                self.cleanup_table.setItem(idx, col, QTableWidgetItem(txt))
