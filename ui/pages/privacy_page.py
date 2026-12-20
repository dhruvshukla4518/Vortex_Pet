"""Privacy Centre page for managing exclusions, local data controls, and audit transparency."""

from __future__ import annotations

import json
from datetime import datetime
from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from database.models.entities import HardwareSnapshot
from database.repositories.settings_repo import DEFAULT_SENSITIVE_EXCLUSIONS
from ui.pages.base_page import BasePage

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


class PrivacyPage(BasePage):
    """User-editable privacy exclusions, local-first guarantees, and data export/clear controls."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "Privacy Centre",
            "Control excluded apps/windows, inspect local-first guarantees, and export or clear telemetry.",
            parent,
            eyebrow="PRIVACY & EXCLUSION RULES",
        )
        self._container = container

        # Privacy commitments card
        guarantees = QFrame()
        guarantees.setObjectName("cardHighlight")
        g_layout = QVBoxLayout(guarantees)
        g_layout.setContentsMargins(16, 14, 16, 14)
        g_hdr = QLabel("ACTIVE PRIVACY GUARDRAILS")
        g_hdr.setObjectName("sectionHeader")
        g_body = QLabel(
            "- Zero keylogging or password capture\n"
            "- Monitoring starts stopped and requires explicit Start\n"
            "- Temporary screenshots/OCR artifacts deleted after verified report cycle\n"
            "- Secrets stored via Windows Credential Manager, never in source code or logs\n"
            "- All external uploads and cloud fallbacks disabled by default"
        )
        g_body.setWordWrap(True)
        g_layout.addWidget(g_hdr)
        g_layout.addWidget(g_body)
        self.body_layout.addWidget(guarantees)

        # Exclusions editor
        excl_hdr = QLabel("EXCLUDED SENSITIVE APPLICATIONS & WINDOW KEYWORDS")
        excl_hdr.setObjectName("sectionHeader")
        self.body_layout.addWidget(excl_hdr)

        add_row = QHBoxLayout()
        self.excl_input = QLineEdit()
        self.excl_input.setPlaceholderText("Add process or title keyword (e.g. bank, bitwarden.exe, private)")
        add_btn = QPushButton("Add Exclusion")
        add_btn.setObjectName("primaryBtn")
        remove_btn = QPushButton("Remove Selected")
        reset_btn = QPushButton("Reset Defaults")

        add_btn.clicked.connect(self._add_exclusion)
        remove_btn.clicked.connect(self._remove_selected)
        reset_btn.clicked.connect(self._reset_defaults)

        add_row.addWidget(self.excl_input, 1)
        add_row.addWidget(add_btn)
        add_row.addWidget(remove_btn)
        add_row.addWidget(reset_btn)
        self.body_layout.addLayout(add_row)

        self.excl_list = QListWidget()
        self.excl_list.setMinimumHeight(210)
        self.body_layout.addWidget(self.excl_list)

        # Export & Delete Controls
        data_row = QHBoxLayout()
        export_btn = QPushButton("Export Settings & Snapshot Summary (JSON)")
        clear_hw_btn = QPushButton("Clear Hardware Telemetry History")
        clear_hw_btn.setObjectName("dangerBtn")

        export_btn.clicked.connect(self._export_summary)
        clear_hw_btn.clicked.connect(self._clear_snapshots)
        data_row.addWidget(export_btn)
        data_row.addWidget(clear_hw_btn)
        data_row.addStretch(1)
        self.body_layout.addLayout(data_row)

        self.finalize()
        self.reload_exclusions()

    def reload_exclusions(self) -> None:
        terms = self._container.privacy_filter.get_exclusions()
        self.excl_list.clear()
        self.excl_list.addItems(terms)

    def _sync_exclusions(self, terms: list[str]) -> None:
        self._container.privacy_filter.set_exclusions(terms)
        self._container.settings_repo.set("privacy_exclusions", terms, "privacy")
        self.reload_exclusions()

    def _add_exclusion(self) -> None:
        term = self.excl_input.text().strip()
        if not term:
            return
        updated = self._container.privacy_filter.add_exclusion(term)
        self._sync_exclusions(updated)
        self.excl_input.clear()

    def _remove_selected(self) -> None:
        selected = self.excl_list.currentItem()
        if selected is None:
            return
        updated = self._container.privacy_filter.remove_exclusion(selected.text())
        self._sync_exclusions(updated)

    def _reset_defaults(self) -> None:
        self._sync_exclusions(list(DEFAULT_SENSITIVE_EXCLUSIONS))

    def _export_summary(self) -> None:
        out_path = (
            self._container.settings.workspace_outputs_dir
            / f"vortex_privacy_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        )
        payload = {
            "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "settings": self._container.settings_repo.get_all(),
            "exclusions": self._container.privacy_filter.get_exclusions(),
            "recent_snapshots_count": len(self._container.hardware_repo.recent_snapshots(limit=1000)),
        }
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        self._container.audit.record(
            "PRIVACY_EXPORT", action="privacy.export", status="success", details={"path": str(out_path)}
        )
        QMessageBox.information(self, "Data Exported", f"Local privacy summary written to:\n{out_path}")

    def _clear_snapshots(self) -> None:
        reply = QMessageBox.question(
            self,
            "Confirm Clear Telemetry",
            "Delete all stored hardware_snapshots rows from the local database?",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        with self._container.db.session() as session:
            deleted = session.query(HardwareSnapshot).delete()
        self._container.audit.record(
            "PRIVACY_CLEAR", action="snapshots.clear", status="success", details={"deleted": deleted}
        )
        QMessageBox.information(self, "Cleared", f"Removed {deleted} hardware telemetry rows.")
