"""Settings and hardware telemetry repositories."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import desc

from app.config import VortexSettings
from core.resource_manager import ResourceSnapshot
from database.engine import DatabaseManager
from database.models.entities import HardwareSnapshot, UserSetting

DEFAULT_SENSITIVE_EXCLUSIONS = [
    "1password.exe",
    "bitwarden.exe",
    "keepass.exe",
    "keepassxc.exe",
    "lastpass",
    "credentialuibroker.exe",
    "bank",
    "netbanking",
    "paypal",
    "signin",
    "password",
    "incognito",
    "inprivate",
]


class SettingsRepository:
    """Typed JSON-backed key/value settings store in SQLite."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def get(self, key: str, default: Any = None) -> Any:
        with self._db.session() as session:
            row = session.get(UserSetting, key)
            if row is None:
                return default
            return json.loads(row.value_json)

    def set(self, key: str, value: Any, category: str = "general") -> None:
        serialized = json.dumps(value, ensure_ascii=False)
        with self._db.session() as session:
            row = session.get(UserSetting, key)
            if row is None:
                session.add(UserSetting(key=key, value_json=serialized, category=category))
            else:
                row.value_json = serialized
                row.category = category

    def get_by_category(self, category: str) -> dict[str, Any]:
        with self._db.session() as session:
            rows = session.query(UserSetting).filter(UserSetting.category == category).all()
            return {row.key: json.loads(row.value_json) for row in rows}

    def get_all(self) -> dict[str, Any]:
        with self._db.session() as session:
            rows = session.query(UserSetting).all()
            return {row.key: json.loads(row.value_json) for row in rows}

    def seed_defaults(self, settings: VortexSettings) -> None:
        """Insert initial VORTEX preferences once without overwriting user customizations."""
        defaults: list[tuple[str, Any, str]] = [
            ("ai_mode", settings.ai_mode.value, "ai"),
            ("cloud_fallback", settings.cloud_fallback, "ai"),
            ("ollama_default_model", settings.ollama_default_model, "ai"),
            ("report_recipient_email", settings.default_report_recipient, "email"),
            ("daily_report_time", settings.daily_report_time, "email"),
            ("daily_report_email_enabled", settings.daily_report_email_enabled, "email"),
            ("gmail_oauth_client_path", settings.gmail_oauth_client_path, "email"),
            ("gmail_connection_status", "NOT_CONFIGURED", "email"),
            ("gmail_connected_account", "", "email"),
            ("gmail_test_email_verified", False, "email"),
            ("companion_enabled", settings.companion_enabled, "companion"),
            ("companion_animations_enabled", settings.companion_animations_enabled, "companion"),
            ("companion_size", settings.companion_size, "companion"),
            ("companion_always_on_top", settings.companion_always_on_top, "companion"),
            ("companion_pos_x", None, "companion"),
            ("companion_pos_y", None, "companion"),
            ("screen_monitoring_enabled", settings.screen_monitoring_enabled, "privacy"),
            ("screen_capture_interval_sec", 30, "privacy"),
            ("privacy_exclusions", list(DEFAULT_SENSITIVE_EXCLUSIONS), "privacy"),
            ("temp_storage_cap_mb", settings.temp_storage_cap_mb, "privacy"),
            ("reduced_motion", settings.reduced_motion, "ui"),
            ("goal_execution_mode", settings.goal_execution_mode, "goals"),
        ]
        with self._db.session() as session:
            existing = {r[0] for r in session.query(UserSetting.key).all()}
            for key, val, cat in defaults:
                if key not in existing:
                    session.add(
                        UserSetting(
                            key=key,
                            value_json=json.dumps(val, ensure_ascii=False),
                            category=cat,
                        )
                    )


class HardwareRepository:
    """Stores and retrieves timestamped hardware snapshots."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def record_snapshot(self, snap: ResourceSnapshot) -> HardwareSnapshot:
        row = HardwareSnapshot(
            timestamp=snap.timestamp,
            cpu_percent=snap.cpu_percent,
            ram_percent=snap.ram_percent,
            ram_used_gb=snap.ram_used_gb,
            ram_total_gb=snap.ram_total_gb,
            gpu_util_percent=snap.gpu_util_percent,
            gpu_vram_used_mib=snap.gpu_vram_used_mib,
            gpu_vram_total_mib=snap.gpu_vram_total_mib,
            gpu_temp_c=snap.gpu_temp_c,
            disk_free_gb=snap.disk_project_free_gb,
            battery_percent=snap.battery_percent,
            operating_mode=snap.operating_mode,
        )
        with self._db.session() as session:
            session.add(row)
        return row

    def recent_snapshots(self, limit: int = 50) -> list[HardwareSnapshot]:
        with self._db.session() as session:
            return session.query(HardwareSnapshot).order_by(desc(HardwareSnapshot.id)).limit(limit).all()
