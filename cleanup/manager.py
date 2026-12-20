"""Automatic and manual temporary evidence cleanup manager with strict safety boundaries."""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path

from database.engine import DatabaseManager
from database.models.entities import CleanupLog
from database.repositories.settings_repo import SettingsRepository

logger = logging.getLogger("vortex.cleanup")


@dataclass(slots=True)
class CleanupCycleState:
    cycle_id: str
    artifacts: list[Path]
    verified: bool = False
    failed_retry_pending: bool = False
    verification_ref: str = ""


class CleanupManager:
    """Manages temporary processing artifacts strictly inside workspace/temp."""

    def __init__(
        self,
        temp_dir: Path,
        db: DatabaseManager,
        settings_repo: SettingsRepository,
    ) -> None:
        self._temp_dir = Path(temp_dir).resolve()
        self._temp_dir.mkdir(parents=True, exist_ok=True)
        self._db = db
        self._settings_repo = settings_repo
        self._lock = threading.RLock()
        self._cycles: dict[str, CleanupCycleState] = {}

    @property
    def temp_dir(self) -> Path:
        return self._temp_dir

    def _assert_inside_temp(self, path: Path) -> Path:
        resolved = Path(path).resolve()
        if not resolved.is_relative_to(self._temp_dir):
            raise PermissionError(f"CleanupManager refused to operate outside workspace/temp: {resolved}")
        return resolved

    def register_artifact(self, cycle_id: str, file_path: Path) -> Path:
        safe_path = self._assert_inside_temp(file_path)
        with self._lock:
            state = self._cycles.setdefault(cycle_id, CleanupCycleState(cycle_id=cycle_id, artifacts=[]))
            if safe_path not in state.artifacts:
                state.artifacts.append(safe_path)
        return safe_path

    def mark_cycle_verified(self, cycle_id: str, *, verified: bool, verification_ref: str = "") -> None:
        with self._lock:
            state = self._cycles.setdefault(cycle_id, CleanupCycleState(cycle_id=cycle_id, artifacts=[]))
            state.verified = verified
            state.failed_retry_pending = not verified
            state.verification_ref = verification_ref

    def purge_verified_cycle(self, cycle_id: str) -> dict[str, int | str]:
        """Delete temporary artifacts ONLY if the cycle was verified successful."""
        with self._lock:
            state = self._cycles.get(cycle_id)
            if state is None:
                return {"status": "NO_CYCLE", "files_scanned": 0, "files_deleted": 0, "bytes_reclaimed": 0}
            if not state.verified or state.failed_retry_pending:
                self._log_cleanup(
                    cycle_id=cycle_id,
                    scanned=len(state.artifacts),
                    deleted=0,
                    reclaimed=0,
                    verification_ref=state.verification_ref,
                    status="PRESERVED_FOR_RETRY",
                    details={"reason": "Processing not verified; evidence retained for retry"},
                )
                return {
                    "status": "PRESERVED_FOR_RETRY",
                    "files_scanned": len(state.artifacts),
                    "files_deleted": 0,
                    "bytes_reclaimed": 0,
                }

            scanned = len(state.artifacts)
            deleted = 0
            reclaimed = 0
            for artifact in list(state.artifacts):
                safe = self._assert_inside_temp(artifact)
                if safe.exists() and safe.is_file():
                    size = safe.stat().st_size
                    safe.unlink()
                    deleted += 1
                    reclaimed += size
            del self._cycles[cycle_id]

        self._log_cleanup(
            cycle_id=cycle_id,
            scanned=scanned,
            deleted=deleted,
            reclaimed=reclaimed,
            verification_ref=state.verification_ref,
            status="COMPLETED",
            details={"mode": "verified_cycle"},
        )
        return {
            "status": "COMPLETED",
            "files_scanned": scanned,
            "files_deleted": deleted,
            "bytes_reclaimed": reclaimed,
        }

    def manual_cleanup(self) -> dict[str, int | str]:
        """Delete temporary files inside workspace/temp not locked by pending retry cycles."""
        with self._lock:
            protected = {art for cyc in self._cycles.values() if cyc.failed_retry_pending for art in cyc.artifacts}
            scanned = 0
            deleted = 0
            reclaimed = 0
            for item in sorted(self._temp_dir.rglob("*")):
                if item.is_file():
                    scanned += 1
                    resolved = self._assert_inside_temp(item)
                    if resolved in protected:
                        continue
                    size = resolved.stat().st_size
                    resolved.unlink()
                    deleted += 1
                    reclaimed += size

        self._log_cleanup(
            cycle_id="manual",
            scanned=scanned,
            deleted=deleted,
            reclaimed=reclaimed,
            verification_ref="user_triggered",
            status="COMPLETED",
            details={"mode": "manual"},
        )
        return {
            "status": "COMPLETED",
            "files_scanned": scanned,
            "files_deleted": deleted,
            "bytes_reclaimed": reclaimed,
        }

    def enforce_storage_cap(self) -> int:
        """Trim oldest unprotected temporary files if usage exceeds configured MB cap."""
        cap_mb = int(self._settings_repo.get("temp_storage_cap_mb", 512))
        cap_bytes = max(1, cap_mb) * 1024 * 1024
        with self._lock:
            protected = {art for cyc in self._cycles.values() if cyc.failed_retry_pending for art in cyc.artifacts}
            files = [p for p in self._temp_dir.rglob("*") if p.is_file()]
            total = sum(p.stat().st_size for p in files)
            if total <= cap_bytes:
                return 0

            files_sorted = sorted(files, key=lambda p: p.stat().st_mtime)
            reclaimed = 0
            deleted = 0
            for item in files_sorted:
                if total <= cap_bytes:
                    break
                resolved = self._assert_inside_temp(item)
                if resolved in protected:
                    continue
                sz = resolved.stat().st_size
                resolved.unlink()
                total -= sz
                reclaimed += sz
                deleted += 1
        if deleted:
            self._log_cleanup(
                cycle_id="storage_cap",
                scanned=len(files),
                deleted=deleted,
                reclaimed=reclaimed,
                verification_ref=f"cap_{cap_mb}mb",
                status="CAP_TRIMMED",
                details={"cap_mb": cap_mb},
            )
        return deleted

    def temp_usage_stats(self) -> tuple[int, int, int]:
        """Return (file_count, total_bytes, cap_bytes) inside workspace/temp."""
        cap_mb = int(self._settings_repo.get("temp_storage_cap_mb", 512))
        files = [p for p in self._temp_dir.rglob("*") if p.is_file()]
        total = sum(p.stat().st_size for p in files)
        return len(files), total, cap_mb * 1024 * 1024

    def recent_logs(self, limit: int = 30) -> list[CleanupLog]:
        with self._db.session() as session:
            return session.query(CleanupLog).order_by(CleanupLog.id.desc()).limit(limit).all()

    def _log_cleanup(
        self,
        *,
        cycle_id: str,
        scanned: int,
        deleted: int,
        reclaimed: int,
        verification_ref: str,
        status: str,
        details: dict,
    ) -> None:
        with self._db.session() as session:
            session.add(
                CleanupLog(
                    cycle_id=cycle_id,
                    files_scanned=scanned,
                    files_deleted=deleted,
                    bytes_reclaimed=reclaimed,
                    verification_ref=verification_ref,
                    status=status,
                    details_json=json.dumps(details, ensure_ascii=False),
                )
            )
