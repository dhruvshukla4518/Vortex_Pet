"""Daily Reports & Email Delivery contextual workspace (local-first HTML/PDF/JSON + Gmail)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QWidget,
)

from database.models.entities import EmailDeliveryQueue
from ui.components.panels import GlassPanel, StatusRowWidget
from ui.pages.base_page import BasePage
from ui.themes.tokens import PALETTE

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


class DailyReportsPage(BasePage):
    """Generates local HTML/PDF/JSON productivity reports and exposes exact OAuth/queue state."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "Daily Reports",
            "Local reports are verified and stored on disk first; Gmail delivery uses OAuth 2.0 with offline retry queuing.",
            parent,
            eyebrow="REPORTING & DELIVERY",
        )
        self._container = container

        # 1. Contextual Email & Delivery Operations Panel
        ops_panel = GlassPanel("GMAIL OAUTH & LOCAL REPORT PIPELINE", "Never displays queued as delivered")
        strip = QHBoxLayout()
        strip.setSpacing(18)
        self.email_status_card = StatusRowWidget("Gmail OAuth Status", "--", "Configure in Settings")
        self.queue_card = StatusRowWidget("Offline Email Queue", "0 Queued", "Pending reconnect / retry")
        self.schedule_card = StatusRowWidget(
            "Scheduled Report Time", "21:30 Daily", "Saved locally prior to email"
        )
        for w in (self.email_status_card, self.queue_card, self.schedule_card):
            strip.addWidget(w, 1)
        ops_panel.main_layout.addLayout(strip)

        btn_row = QHBoxLayout()
        gen_btn = QPushButton("Generate Daily Report Now (Local + Queue Email)")
        gen_btn.setObjectName("primaryBtn")
        flush_btn = QPushButton("Flush Offline Email Queue")
        flush_btn.setObjectName("violetBtn")
        refresh_btn = QPushButton("Refresh")

        gen_btn.clicked.connect(self._generate_and_queue)
        flush_btn.clicked.connect(self._flush_queue)
        refresh_btn.clicked.connect(self.refresh_state)

        for b in (gen_btn, flush_btn, refresh_btn):
            btn_row.addWidget(b)
        btn_row.addStretch(1)
        ops_panel.main_layout.addLayout(btn_row)
        self.body_layout.addWidget(ops_panel)

        # 2. Local Reports & Preview Split Panel
        rep_panel = GlassPanel("GENERATED LOCAL REPORTS & INSPECTOR")
        self.reports_table = QTableWidget(0, 6)
        self.reports_table.setHorizontalHeaderLabels(["Date", "Type", "Title", "Status", "PDF Path", "HTML Path"])
        self.reports_table.horizontalHeader().setStretchLastSection(True)
        self.reports_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.reports_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.reports_table.itemSelectionChanged.connect(self._preview_selected)
        self.reports_table.setMinimumHeight(180)
        rep_panel.main_layout.addWidget(self.reports_table)

        self.preview_box = QTextEdit()
        self.preview_box.setReadOnly(True)
        self.preview_box.setPlaceholderText(
            "Select a generated report row above to preview its Markdown/JSON summary..."
        )
        self.preview_box.setMinimumHeight(160)
        rep_panel.main_layout.addWidget(self.preview_box)
        self.body_layout.addWidget(rep_panel)

        self.finalize()
        self.refresh_state()

    def refresh_state(self) -> None:
        oauth_st = self._container.gmail_oauth.get_status()
        recipient = str(
            self._container.settings_repo.get(
                "report_recipient_email", self._container.settings.default_report_recipient
            )
        )
        if oauth_st.status == "VERIFIED" and oauth_st.test_email_verified:
            color = PALETTE["success"]
            st_lbl = "VERIFIED & READY"
        elif oauth_st.status == "REAUTHORIZATION_REQUIRED":
            color = PALETTE["danger"]
            st_lbl = "REAUTHORIZATION REQUIRED"
        elif oauth_st.status == "AUTHORIZED_UNVERIFIED":
            color = PALETTE["warning"]
            st_lbl = "AUTHORIZED (TEST PENDING)"
        else:
            color = PALETTE["warning"]
            st_lbl = oauth_st.status.replace("_", " ")

        self.email_status_card.set_value(
            st_lbl,
            f"Recipient: {recipient or 'Unconfigured'}",
            color,
        )

        with self._container.db.session() as session:
            queued_n = (
                session.query(EmailDeliveryQueue)
                .filter(EmailDeliveryQueue.status.in_(["QUEUED", "RETRY_SCHEDULED"]))
                .count()
            )
            sent_n = session.query(EmailDeliveryQueue).filter(EmailDeliveryQueue.status == "SENT").count()
            failed_n = (
                session.query(EmailDeliveryQueue)
                .filter(EmailDeliveryQueue.status == "BLOCKED_UNCONFIGURED")
                .count()
            )
        q_color = (
            PALETTE["warning"]
            if queued_n > 0
            else (PALETTE["danger"] if failed_n > 0 else PALETTE["text_primary"])
        )
        self.queue_card.set_value(
            f"{queued_n} Queued (Not Sent)",
            f"Confirmed Sent: {sent_n} · Blocked/Failed: {failed_n}",
            q_color,
        )

        sched = str(self._container.settings_repo.get("daily_report_time", "21:30"))
        self.schedule_card.set_value(f"Daily @ {sched}", "HTML/PDF/JSON saved before send")

        reports = self._container.report_generator.list_reports(limit=30)
        self.reports_table.setRowCount(len(reports))
        for idx, r in enumerate(reports):
            for col, txt in enumerate(
                [r.report_date.isoformat(), r.report_type, r.title, r.status, r.pdf_path, r.html_path]
            ):
                self.reports_table.setItem(idx, col, QTableWidgetItem(txt))

    def _preview_selected(self) -> None:
        row = self.reports_table.currentRow()
        if row < 0:
            return
        reports = self._container.report_generator.list_reports(limit=30)
        if row >= len(reports):
            return
        rep = reports[row]
        if rep.markdown_path:
            p = Path(rep.markdown_path)
            if p.exists():
                self.preview_box.setPlainText(p.read_text(encoding="utf-8"))
                return
        if rep.json_path:
            p = Path(rep.json_path)
            if p.exists():
                self.preview_box.setPlainText(p.read_text(encoding="utf-8"))
                return
        self.preview_box.setPlainText(rep.summary_json)

    def _generate_and_queue(self) -> None:
        res = self._container.run_daily_report_pipeline()
        self.refresh_state()
        QMessageBox.information(self, "Daily Report Generated", res)

    def _flush_queue(self) -> None:
        res = self._container.email_delivery.flush_queue()
        self.refresh_state()
        QMessageBox.information(self, "Email Queue Flush", res.message)
