"""SQLite + SQLAlchemy engine, WAL pragmas, backup/restore, and v0.1 migration."""

from __future__ import annotations

import gc
import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from database.models import Base
from database.models.entities import HardwareSnapshot

logger = logging.getLogger("vortex.database")


def _configure_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


class DatabaseManager:
    """Manages SQLAlchemy engine lifecycle, sessions, migrations, and verified backups."""

    def __init__(self, db_path: Path, backups_dir: Path | None = None) -> None:
        self.db_path = Path(db_path)
        self.backups_dir = Path(backups_dir) if backups_dir else (self.db_path.parent / "backups")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        self._engine: Engine = self._create_engine()
        self._session_factory = sessionmaker(bind=self._engine, expire_on_commit=False, class_=Session)

    def _create_engine(self) -> Engine:
        engine = create_engine(
            f"sqlite:///{self.db_path.as_posix()}",
            future=True,
            connect_args={"check_same_thread": False},
        )
        event.listen(engine, "connect", _configure_sqlite_pragma)
        return engine

    @property
    def engine(self) -> Engine:
        return self._engine

    def initialize(self, legacy_v01_db_path: Path | None = None, alembic_ini_path: Path | None = None) -> None:
        """Apply Alembic migrations (or fallback create_all) and optionally import legacy v0.1 snapshots."""
        ini_path = alembic_ini_path or (self.db_path.parent.parent / "alembic.ini")
        if ini_path.exists():
            import os

            from alembic import command
            from alembic.config import Config

            cfg = Config(str(ini_path))
            cfg.set_main_option("script_location", str(ini_path.parent / "database" / "migrations"))
            prev_url = os.environ.get("VORTEX_DB_URL")
            os.environ["VORTEX_DB_URL"] = f"sqlite:///{self.db_path.as_posix()}"
            try:
                command.upgrade(cfg, "head")
            finally:
                if prev_url is None:
                    os.environ.pop("VORTEX_DB_URL", None)
                else:
                    os.environ["VORTEX_DB_URL"] = prev_url
        else:
            Base.metadata.create_all(self._engine)

        if legacy_v01_db_path and legacy_v01_db_path.exists():
            self._import_legacy_v01(legacy_v01_db_path)
        logger.info("SQLite database initialized at %s", self.db_path)

    def _import_legacy_v01(self, legacy_path: Path) -> int:
        """Import system_snapshots rows from VORTEX v0.1 SQLite DB without duplicating."""
        imported = 0
        try:
            with closing(sqlite3.connect(legacy_path)) as conn:
                tables = {
                    row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                }
                if "system_snapshots" not in tables:
                    return 0
                rows = conn.execute(
                    "SELECT timestamp, cpu_percent, ram_percent, ram_used_gb, ram_total_gb, disk_free_gb "
                    "FROM system_snapshots ORDER BY id ASC"
                ).fetchall()
        except sqlite3.Error as exc:
            logger.warning("Could not read legacy v0.1 DB %s: %s", legacy_path, exc)
            return 0

        if not rows:
            return 0

        with self.session() as session:
            existing_ts = {r[0] for r in session.query(HardwareSnapshot.timestamp).all()}
            for ts, cpu, ram_pct, ram_used, ram_tot, disk_free in rows:
                if ts in existing_ts:
                    continue
                session.add(
                    HardwareSnapshot(
                        timestamp=str(ts),
                        cpu_percent=float(cpu),
                        ram_percent=float(ram_pct),
                        ram_used_gb=float(ram_used),
                        ram_total_gb=float(ram_tot),
                        disk_free_gb=float(disk_free),
                        operating_mode="ACTIVE",
                    )
                )
                imported += 1
        if imported:
            logger.info("Migrated %d legacy snapshots from %s", imported, legacy_path)
        return imported

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Provide a transactional SQLAlchemy session with safe rollback on error."""
        sess = self._session_factory()
        try:
            yield sess
            sess.commit()
        except Exception:
            sess.rollback()
            raise
        finally:
            sess.close()

    def integrity_check(self, target_db: Path | None = None) -> bool:
        """Run SQLite PRAGMA integrity_check on the live or backup DB."""
        path = Path(target_db) if target_db else self.db_path
        if not path.exists():
            return False
        with closing(sqlite3.connect(path)) as conn:
            result = conn.execute("PRAGMA integrity_check;").fetchone()
            return bool(result and result[0] == "ok")

    def backup(self, dest_path: Path | None = None) -> Path:
        """Create a consistent online SQLite backup and verify its integrity."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = Path(dest_path) if dest_path else (self.backups_dir / f"vortex_backup_{stamp}.db")
        target.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.db_path)) as src_conn:
            with closing(sqlite3.connect(target)) as dst_conn:
                src_conn.backup(dst_conn)
        if not self.integrity_check(target):
            target.unlink(missing_ok=True)
            raise RuntimeError(f"Backup integrity check failed for {target}")
        logger.info("Verified SQLite backup created at %s", target)
        return target

    def restore(self, backup_path: Path) -> None:
        """Verify and restore SQLite database from backup, preserving a safety pre-restore copy."""
        src = Path(backup_path)
        if not src.exists():
            raise FileNotFoundError(f"Backup file not found: {src}")
        if not self.integrity_check(src):
            raise ValueError(f"Backup file failed integrity check: {src}")

        safety_copy = self.backups_dir / f"pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        if self.db_path.exists():
            self.backup(safety_copy)

        self._engine.dispose()
        gc.collect()
        with closing(sqlite3.connect(src)) as src_conn:
            with closing(sqlite3.connect(self.db_path)) as dst_conn:
                src_conn.backup(dst_conn)

        self._engine = self._create_engine()
        self._session_factory = sessionmaker(bind=self._engine, expire_on_commit=False, class_=Session)
        if not self.integrity_check(self.db_path):
            raise RuntimeError("Restored database failed integrity check")
        logger.info("Database successfully restored from %s", src)

    def close(self) -> None:
        self._engine.dispose()
