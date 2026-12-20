"""Settings page covering General/Hardware, Gmail OAuth Daily Reports, AI Boy Companion, and DB Backup."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import EMAIL_REGEX, TIME_REGEX
from database.models.entities import EmailDeliveryQueue
from ui.pages.base_page import BasePage
from ui.themes.tokens import PALETTE

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


class SettingsPage(BasePage):
    """Comprehensive settings manager including Gmail OAuth configuration and Companion controls."""

    settings_saved = Signal()

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "Settings",
            "Configure local AI preferences, hardware safety thresholds, Gmail daily reports, AI companion, and backups.",
            parent,
            eyebrow="SYSTEM CONFIGURATION",
        )
        self._container = container

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_general_tab(), "General & Hardware")
        self.tabs.addTab(self._build_email_tab(), "Email Configuration (Gmail)")
        self.tabs.addTab(self._build_companion_tab(), "AI Boy Companion")
        self.tabs.addTab(self._build_database_tab(), "Database & Backup")
        self.body_layout.addWidget(self.tabs)

        self.finalize()
        self.load_from_repository()

    def _build_general_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(10)

        self.ai_mode_combo = QComboBox()
        self.ai_mode_combo.addItems(["LOCAL_FIRST", "LOCAL_ONLY", "HYBRID"])

        self.cloud_fallback_check = QCheckBox(
            "Allow explicit cloud AI fallback when local Ollama model is unavailable"
        )
        self.reduced_motion_check = QCheckBox("Reduced motion UI animations")

        self.cpu_thresh = QDoubleSpinBox()
        self.cpu_thresh.setRange(50.0, 99.0)
        self.cpu_thresh.setSuffix(" %")

        self.ram_thresh = QDoubleSpinBox()
        self.ram_thresh.setRange(50.0, 99.0)
        self.ram_thresh.setSuffix(" %")

        self.gpu_high_thresh = QDoubleSpinBox()
        self.gpu_high_thresh.setRange(60.0, 95.0)
        self.gpu_high_thresh.setSuffix(" °C")

        self.gpu_resume_thresh = QDoubleSpinBox()
        self.gpu_resume_thresh.setRange(50.0, 88.0)
        self.gpu_resume_thresh.setSuffix(" °C")

        self.battery_thresh = QSpinBox()
        self.battery_thresh.setRange(5, 80)
        self.battery_thresh.setSuffix(" %")

        self.temp_cap_mb = QSpinBox()
        self.temp_cap_mb.setRange(64, 4096)
        self.temp_cap_mb.setSuffix(" MB")

        form.addRow("AI Architecture:", self.ai_mode_combo)
        form.addRow("Cloud Fallback:", self.cloud_fallback_check)
        form.addRow("Accessibility:", self.reduced_motion_check)
        form.addRow("CPU High Threshold:", self.cpu_thresh)
        form.addRow("RAM High Threshold:", self.ram_thresh)
        form.addRow("GPU High Temp Pause:", self.gpu_high_thresh)
        form.addRow("GPU Temp Resume:", self.gpu_resume_thresh)
        form.addRow("Battery Low Mode:", self.battery_thresh)
        form.addRow("Temp Storage Cap:", self.temp_cap_mb)

        save_btn = QPushButton("Save General Settings")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._save_general)

        layout.addLayout(form)
        layout.addWidget(save_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)
        return tab

    def _build_email_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        status_card = QFrame()
        status_card.setObjectName("cardHighlight")
        status_row = QHBoxLayout(status_card)
        status_row.setContentsMargins(14, 12, 14, 12)
        self.email_conn_label = QLabel("Connection Status: NOT CONFIGURED")
        self.email_conn_label.setStyleSheet(f"font-weight: 700; color: {PALETTE['warning']};")
        self.email_acct_label = QLabel("Authorized Account: None")
        self.email_acct_label.setObjectName("pageSubtitle")
        status_row.addWidget(self.email_conn_label)
        status_row.addStretch(1)
        status_row.addWidget(self.email_acct_label)
        layout.addWidget(status_card)

        form = QFormLayout()
        form.setSpacing(10)

        self.recipient_edit = QLineEdit()
        self.recipient_edit.setPlaceholderText("dhruvdatascience18@gmail.com")

        self.daily_email_check = QCheckBox(
            "Send generated daily productivity report via Gmail when online (queue if offline)"
        )
        self.schedule_time_edit = QLineEdit()
        self.schedule_time_edit.setPlaceholderText("21:30")
        self.schedule_time_edit.setMaximumWidth(120)

        oauth_row = QHBoxLayout()
        self.oauth_client_edit = QLineEdit()
        self.oauth_client_edit.setPlaceholderText(
            "Select Google Cloud Desktop OAuth client_secret.json (stored outside git)"
        )
        browse_oauth = QPushButton("Browse JSON...")
        browse_oauth.clicked.connect(self._browse_oauth_client)
        oauth_row.addWidget(self.oauth_client_edit, 1)
        oauth_row.addWidget(browse_oauth)

        form.addRow("Recipient Gmail Address:", self.recipient_edit)
        form.addRow("Daily Report Delivery:", self.daily_email_check)
        form.addRow("Scheduled Report Time (HH:MM):", self.schedule_time_edit)
        form.addRow("Google OAuth Client JSON:", oauth_row)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.save_email_btn = QPushButton("Save Email Settings")
        self.save_email_btn.setObjectName("primaryBtn")
        self.auth_gmail_btn = QPushButton("Authorize Gmail (OAuth 2.0)")
        self.auth_gmail_btn.setObjectName("violetBtn")
        self.test_email_btn = QPushButton("Send Test Email")
        self.disconnect_gmail_btn = QPushButton("Disconnect Account")
        self.disconnect_gmail_btn.setObjectName("dangerBtn")

        self.save_email_btn.clicked.connect(self._save_email)
        self.auth_gmail_btn.clicked.connect(self._authorize_gmail)
        self.test_email_btn.clicked.connect(self._send_test_email)
        self.disconnect_gmail_btn.clicked.connect(self._disconnect_gmail)

        for b in (self.save_email_btn, self.auth_gmail_btn, self.test_email_btn, self.disconnect_gmail_btn):
            btn_row.addWidget(b)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        security_note = QLabel(
            "Security policy: Uses official Google OAuth 2.0 (gmail.send scope). "
            "Gmail passwords are never requested or stored. OAuth tokens are stored in Windows Credential Manager. "
            "Reports are always saved locally before any email attempt."
        )
        security_note.setObjectName("cardCaption")
        security_note.setWordWrap(True)
        layout.addWidget(security_note)

        log_hdr = QLabel("REPORT DELIVERY STATUS & ERROR LOGS")
        log_hdr.setObjectName("sectionHeader")
        layout.addWidget(log_hdr)

        self.email_queue_table = QTableWidget(0, 5)
        self.email_queue_table.setHorizontalHeaderLabels(
            ["Recipient", "Subject", "Status", "Attempts", "Last Error / Message ID"]
        )
        self.email_queue_table.horizontalHeader().setStretchLastSection(True)
        self.email_queue_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.email_queue_table.setMinimumHeight(180)
        layout.addWidget(self.email_queue_table)
        return tab

    def _build_companion_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(10)

        self.companion_enabled_check = QCheckBox("Enable floating 3D boy desktop companion")
        self.companion_anim_check = QCheckBox(
            "Enable character animations (disable for 0% idle animation overhead)"
        )
        self.companion_ontop_check = QCheckBox("Keep floating companion always-on-top")

        size_row = QHBoxLayout()
        self.companion_size_slider = QSlider(Qt.Orientation.Horizontal)
        self.companion_size_slider.setRange(96, 320)
        self.companion_size_label = QLabel("160 px")
        self.companion_size_slider.valueChanged.connect(lambda v: self.companion_size_label.setText(f"{v} px"))
        size_row.addWidget(self.companion_size_slider, 1)
        size_row.addWidget(self.companion_size_label)

        self.companion_sleep_spin = QSpinBox()
        self.companion_sleep_spin.setRange(30, 3600)
        self.companion_sleep_spin.setSuffix(" sec")

        form.addRow("Desktop Companion:", self.companion_enabled_check)
        form.addRow("Animations:", self.companion_anim_check)
        form.addRow("Window Layering:", self.companion_ontop_check)
        form.addRow("Character Size:", size_row)
        form.addRow("Sleep After Inactivity:", self.companion_sleep_spin)

        save_btn = QPushButton("Save Companion Settings")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._save_companion)

        layout.addLayout(form)
        layout.addWidget(save_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)
        return tab

    def _build_database_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        self.db_info_label = QLabel(f"SQLite Database: {self._container.settings.db_path}")
        self.db_info_label.setWordWrap(True)
        layout.addWidget(self.db_info_label)

        btn_row = QHBoxLayout()
        integrity_btn = QPushButton("Verify Database Integrity")
        backup_btn = QPushButton("Create Verified Backup")
        backup_btn.setObjectName("primaryBtn")
        restore_btn = QPushButton("Restore From Backup...")
        restore_btn.setObjectName("dangerBtn")

        integrity_btn.clicked.connect(self._check_integrity)
        backup_btn.clicked.connect(self._create_backup)
        restore_btn.clicked.connect(self._restore_backup)

        for b in (integrity_btn, backup_btn, restore_btn):
            btn_row.addWidget(b)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)
        layout.addStretch(1)
        return tab

    def load_from_repository(self) -> None:
        repo = self._container.settings_repo
        cfg = self._container.settings

        self.ai_mode_combo.setCurrentText(str(repo.get("ai_mode", cfg.ai_mode.value)))
        self.cloud_fallback_check.setChecked(bool(repo.get("cloud_fallback", cfg.cloud_fallback)))
        self.reduced_motion_check.setChecked(bool(repo.get("reduced_motion", cfg.reduced_motion)))
        self.cpu_thresh.setValue(float(repo.get("cpu_high_percent", cfg.cpu_high_percent)))
        self.ram_thresh.setValue(float(repo.get("ram_high_percent", cfg.ram_high_percent)))
        self.gpu_high_thresh.setValue(float(repo.get("gpu_temp_high_c", cfg.gpu_temp_high_c)))
        self.gpu_resume_thresh.setValue(float(repo.get("gpu_temp_resume_c", cfg.gpu_temp_resume_c)))
        self.battery_thresh.setValue(int(repo.get("battery_low_percent", cfg.battery_low_percent)))
        self.temp_cap_mb.setValue(int(repo.get("temp_storage_cap_mb", cfg.temp_storage_cap_mb)))

        self.recipient_edit.setText(str(repo.get("report_recipient_email", cfg.default_report_recipient)))
        self.daily_email_check.setChecked(
            bool(repo.get("daily_report_email_enabled", cfg.daily_report_email_enabled))
        )
        self.schedule_time_edit.setText(str(repo.get("daily_report_time", cfg.daily_report_time)))
        self.oauth_client_edit.setText(str(repo.get("gmail_oauth_client_path", cfg.gmail_oauth_client_path)))

        self._refresh_email_status()

        self.companion_enabled_check.setChecked(bool(repo.get("companion_enabled", cfg.companion_enabled)))
        self.companion_anim_check.setChecked(
            bool(repo.get("companion_animations_enabled", cfg.companion_animations_enabled))
        )
        self.companion_ontop_check.setChecked(
            bool(repo.get("companion_always_on_top", cfg.companion_always_on_top))
        )
        size_val = int(repo.get("companion_size", cfg.companion_size))
        self.companion_size_slider.setValue(size_val)
        self.companion_size_label.setText(f"{size_val} px")
        self.companion_sleep_spin.setValue(
            int(repo.get("companion_inactivity_sleep_seconds", cfg.companion_inactivity_sleep_seconds))
        )

    def _refresh_email_status(self) -> None:
        oauth_st = self._container.gmail_oauth.get_status()
        conn_status = oauth_st.status
        account = oauth_st.connected_account
        verified = oauth_st.test_email_verified

        if conn_status == "VERIFIED" and verified:
            color = PALETTE["success"]
            text = "VERIFIED & READY"
        elif conn_status == "AUTHORIZED_UNVERIFIED":
            color = PALETTE["warning"]
            text = "AUTHORIZED (SEND TEST EMAIL PENDING)"
        elif conn_status == "REAUTHORIZATION_REQUIRED":
            color = PALETTE["danger"]
            text = "REAUTHORIZATION REQUIRED"
        else:
            color = PALETTE["warning"]
            text = conn_status.replace("_", " ")

        self.email_conn_label.setText(f"Connection Status: {text}")
        self.email_conn_label.setStyleSheet(f"font-weight: 700; color: {color};")
        self.email_acct_label.setText(f"Authorized Account: {account or 'None'}")

        with self._container.db.session() as session:
            rows = session.query(EmailDeliveryQueue).order_by(EmailDeliveryQueue.id.desc()).limit(25).all()
        self.email_queue_table.setRowCount(len(rows))
        for idx, row in enumerate(rows):
            if row.status == "SENT":
                st_display = "SENT (Confirmed)"
                detail = f"Gmail ID: {row.gmail_message_id or '--'}"
            elif row.status in ("QUEUED", "RETRY_SCHEDULED"):
                st_display = f"{row.status.replace('_', ' ')} (Not Sent)"
                detail = row.last_error or "Pending online delivery"
            else:
                st_display = row.status
                detail = row.last_error or "--"
            for col, text_val in enumerate([row.recipient, row.subject, st_display, str(row.attempts), detail]):
                self.email_queue_table.setItem(idx, col, QTableWidgetItem(text_val))

    def _save_general(self) -> None:
        repo = self._container.settings_repo
        repo.set("ai_mode", self.ai_mode_combo.currentText(), "ai")
        repo.set("cloud_fallback", self.cloud_fallback_check.isChecked(), "ai")
        repo.set("reduced_motion", self.reduced_motion_check.isChecked(), "ui")
        repo.set("cpu_high_percent", self.cpu_thresh.value(), "hardware")
        repo.set("ram_high_percent", self.ram_thresh.value(), "hardware")
        repo.set("gpu_temp_high_c", self.gpu_high_thresh.value(), "hardware")
        repo.set("gpu_temp_resume_c", self.gpu_resume_thresh.value(), "hardware")
        repo.set("battery_low_percent", self.battery_thresh.value(), "hardware")
        repo.set("temp_storage_cap_mb", self.temp_cap_mb.value(), "privacy")
        self._container.settings.gpu_temp_high_c = self.gpu_high_thresh.value()
        self._container.settings.gpu_temp_resume_c = self.gpu_resume_thresh.value()
        self._container.settings.battery_low_percent = self.battery_thresh.value()
        self.settings_saved.emit()
        QMessageBox.information(self, "VORTEX Settings", "General and hardware settings saved locally.")

    def _browse_oauth_client(self) -> None:
        start_dir = str(Path.home() / "Downloads")
        if not Path(start_dir).exists():
            start_dir = str(self._container.settings.resolved_secrets_dir)
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Google OAuth Desktop Client JSON",
            start_dir,
            "JSON Files (*.json)",
        )
        if path:
            ok, msg, _ = self._container.gmail_oauth.validate_client_secrets_file(Path(path))
            if not ok:
                QMessageBox.warning(self, "Invalid OAuth Client JSON", msg)
                return
            self.oauth_client_edit.setText(path)

    def _save_email(self) -> None:
        recipient = self.recipient_edit.text().strip()
        sched = self.schedule_time_edit.text().strip()
        client_json = self.oauth_client_edit.text().strip()
        if recipient and not EMAIL_REGEX.match(recipient):
            QMessageBox.warning(self, "Invalid Email", "Please enter a valid Gmail recipient address.")
            return
        if not TIME_REGEX.match(sched):
            QMessageBox.warning(self, "Invalid Time", "Schedule time must use 24-hour HH:MM format (e.g. 21:30).")
            return
        if client_json:
            ok, msg, _ = self._container.gmail_oauth.validate_client_secrets_file(Path(client_json))
            if not ok:
                QMessageBox.warning(self, "Invalid OAuth Client JSON", msg)
                return

        repo = self._container.settings_repo
        repo.set("report_recipient_email", recipient, "email")
        repo.set("daily_report_email_enabled", self.daily_email_check.isChecked(), "email")
        repo.set("daily_report_time", sched, "email")
        repo.set("gmail_oauth_client_path", client_json, "email")
        self._container.schedule_daily_jobs()
        self._refresh_email_status()
        self.settings_saved.emit()
        QMessageBox.information(self, "Email Settings", "Email delivery settings saved locally.")

    def _authorize_gmail(self) -> None:
        client_path = (
            Path(self.oauth_client_edit.text().strip()) if self.oauth_client_edit.text().strip() else None
        )
        if not client_path or not client_path.exists():
            QMessageBox.warning(
                self,
                "Google OAuth Client Missing",
                "Select a valid Google Cloud Desktop App client_secret.json file first.",
            )
            return
        try:
            st = self._container.gmail_oauth.authorize_interactive(client_path)
            self._refresh_email_status()
            self.settings_saved.emit()
            QMessageBox.information(
                self,
                "Gmail OAuth Authorized",
                f"Authorized account: {st.connected_account}\n"
                "Click 'Send Test Email' now to verify end-to-end delivery.",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Gmail OAuth Failed", f"Authorization failed:\n{exc}")

    def _send_test_email(self) -> None:
        recipient = self.recipient_edit.text().strip()
        ok, msg = self._container.email_delivery.send_test_email(recipient)
        self._refresh_email_status()
        self.settings_saved.emit()
        if ok:
            QMessageBox.information(self, "Test Email Delivered", msg)
        else:
            QMessageBox.warning(self, "Test Email Not Delivered", msg)

    def _disconnect_gmail(self) -> None:
        self._container.gmail_oauth.disconnect()
        self._refresh_email_status()
        self.settings_saved.emit()
        QMessageBox.information(self, "Gmail Disconnected", "OAuth tokens removed from credential store.")

    def _save_companion(self) -> None:
        repo = self._container.settings_repo
        repo.set("companion_enabled", self.companion_enabled_check.isChecked(), "companion")
        repo.set("companion_animations_enabled", self.companion_anim_check.isChecked(), "companion")
        repo.set("companion_always_on_top", self.companion_ontop_check.isChecked(), "companion")
        repo.set("companion_size", self.companion_size_slider.value(), "companion")
        repo.set("companion_inactivity_sleep_seconds", self.companion_sleep_spin.value(), "companion")
        self.settings_saved.emit()
        QMessageBox.information(self, "Companion Settings", "AI Boy Companion settings saved locally.")

    def _check_integrity(self) -> None:
        ok = self._container.db.integrity_check()
        if ok:
            QMessageBox.information(self, "Database Integrity", "SQLite PRAGMA integrity_check passed (ok).")
        else:
            QMessageBox.critical(self, "Database Integrity", "SQLite integrity_check failed!")

    def _create_backup(self) -> None:
        path = self._container.db.backup()
        self._container.audit.record(
            "DB_BACKUP", action="db.backup", status="success", details={"path": str(path)}
        )
        QMessageBox.information(self, "Backup Created", f"Verified SQLite backup saved to:\n{path}")

    def _restore_backup(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select SQLite Backup", str(self._container.settings.backups_dir), "SQLite DB (*.db)"
        )
        if not file_path:
            return
        reply = QMessageBox.question(
            self,
            "Confirm Database Restore",
            f"Restore VORTEX database from:\n{file_path}\n\nA safety copy of the current DB will be kept.",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self._container.db.restore(Path(file_path))
            self._container.audit.record(
                "DB_RESTORE", action="db.restore", status="success", details={"src": file_path}
            )
            self.load_from_repository()
            self.settings_saved.emit()
            QMessageBox.information(self, "Restore Complete", "Database restored and verified cleanly.")
        except Exception as exc:
            QMessageBox.critical(self, "Restore Failed", f"Could not restore database:\n{exc}")
