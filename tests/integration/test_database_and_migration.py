"""Integration tests for Alembic schema, backup/restore, settings seeding, and v0.1 migration."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.config import VortexSettings
from database.engine import DatabaseManager
from database.models.entities import HardwareSnapshot
from database.repositories.settings_repo import SettingsRepository


def test_alembic_schema_backup_and_restore(vortex_settings: VortexSettings) -> None:
    db = DatabaseManager(vortex_settings.db_path, vortex_settings.backups_dir)
    alembic_ini = vortex_settings.root_dir / "alembic.ini"
    db.initialize(alembic_ini_path=alembic_ini)

    assert db.integrity_check() is True
    repo = SettingsRepository(db)
    repo.seed_defaults(vortex_settings)
    assert repo.get("report_recipient_email") == "dhruvdatascience18@gmail.com"

    backup_file = db.backup()
    assert backup_file.exists()

    # Mutate after backup
    repo.set("report_recipient_email", "changed@example.com", "email")
    assert repo.get("report_recipient_email") == "changed@example.com"

    # Restore backup and verify rollback
    db.restore(backup_file)
    assert db.integrity_check() is True
    assert repo.get("report_recipient_email") == "dhruvdatascience18@gmail.com"
    db.close()


def test_legacy_v01_snapshot_migration(tmp_path: Path, vortex_settings: VortexSettings) -> None:
    legacy_db = tmp_path / "vortex_local.db"
    with sqlite3.connect(legacy_db) as conn:
        conn.execute(
            """
            CREATE TABLE system_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                cpu_percent REAL NOT NULL,
                ram_percent REAL NOT NULL,
                ram_used_gb REAL NOT NULL,
                ram_total_gb REAL NOT NULL,
                disk_free_gb REAL NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT INTO system_snapshots (timestamp, cpu_percent, ram_percent, ram_used_gb, ram_total_gb, disk_free_gb) "
            "VALUES ('2026-12-08T15:30:00+05:30', 22.5, 60.0, 9.6, 16.0, 190.0)"
        )

    db = DatabaseManager(vortex_settings.db_path, vortex_settings.backups_dir)
    db.initialize(legacy_v01_db_path=legacy_db, alembic_ini_path=vortex_settings.root_dir / "alembic.ini")
    with db.session() as session:
        rows = session.query(HardwareSnapshot).all()
        assert len(rows) == 1
        assert rows[0].cpu_percent == 22.5
    # Re-initializing avoids duplicating already imported timestamps
    db.initialize(legacy_v01_db_path=legacy_db, alembic_ini_path=vortex_settings.root_dir / "alembic.ini")
    with db.session() as session:
        assert session.query(HardwareSnapshot).count() == 1
    db.close()
