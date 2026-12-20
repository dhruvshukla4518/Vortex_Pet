"""LIFO rollback manager for reversible desktop automation actions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from database.engine import DatabaseManager
from database.models.entities import AutomationAction, GoalTask, MemoryEntry, RollbackRecord
from security.audit import SecurityAuditLogger
from security.policy import validate_path_within


@dataclass(frozen=True, slots=True)
class RollbackResult:
    success: bool
    action_uid: str
    rollback_type: str
    message: str


class RollbackManager:
    """Records undo metadata and applies LIFO rollbacks cleanly."""

    def __init__(self, db: DatabaseManager, sandbox_dir: Path, audit: SecurityAuditLogger) -> None:
        self._db = db
        self._sandbox_dir = sandbox_dir.resolve()
        self._audit = audit

    def register(self, action_uid: str, rollback_type: str, payload: dict[str, Any]) -> RollbackRecord:
        with self._db.session() as session:
            rec = RollbackRecord(
                action_uid=action_uid,
                rollback_type=rollback_type,
                payload_json=json.dumps(payload),
                executed=False,
            )
            session.add(rec)
            session.flush()
            return rec

    def pending_depth(self) -> int:
        with self._db.session() as session:
            return session.query(RollbackRecord).filter(RollbackRecord.executed.is_(False)).count()

    def rollback_last(self) -> RollbackResult:
        with self._db.session() as session:
            rec = (
                session.query(RollbackRecord)
                .filter(RollbackRecord.executed.is_(False))
                .order_by(RollbackRecord.id.desc())
                .first()
            )
            if rec is None:
                return RollbackResult(False, "", "none", "No pending reversible actions on rollback stack.")
            action_uid = rec.action_uid
        return self.rollback_action(action_uid)

    def rollback_action(self, action_uid: str) -> RollbackResult:
        with self._db.session() as session:
            rec = (
                session.query(RollbackRecord)
                .filter(RollbackRecord.action_uid == action_uid, RollbackRecord.executed.is_(False))
                .order_by(RollbackRecord.id.desc())
                .first()
            )
            if rec is None:
                return RollbackResult(False, action_uid, "missing", "No pending rollback record for this action.")

            payload = json.loads(rec.payload_json or "{}")
            rb_type = rec.rollback_type
            msg = ""

            if rb_type == "delete_memory":
                mem_id = int(payload.get("memory_id", 0))
                row = session.query(MemoryEntry).filter(MemoryEntry.id == mem_id).first()
                if row is not None:
                    row.deleted_at = datetime.now(UTC)
                    msg = f"Soft-deleted reminder MemoryEntry id={mem_id}."
                else:
                    msg = f"Reminder MemoryEntry id={mem_id} was already removed."

            elif rb_type == "delete_goal_task":
                task_uid = str(payload.get("task_uid", ""))
                row = session.query(GoalTask).filter(GoalTask.task_uid == task_uid).first()
                if row is not None:
                    session.delete(row)
                    msg = f"Removed created GoalTask '{task_uid}'."
                else:
                    msg = f"GoalTask '{task_uid}' already absent."

            elif rb_type == "delete_sandbox_files":
                removed = 0
                for raw_path in payload.get("files", []):
                    ok, resolved, _ = validate_path_within(str(raw_path), [self._sandbox_dir])
                    if ok and resolved is not None and resolved.exists() and resolved.is_file():
                        resolved.unlink(missing_ok=True)
                        removed += 1
                msg = f"Removed {removed} sandbox-created temporary file(s)."

            elif rb_type == "window_restore":
                msg = f"Recorded window state restore ({payload.get('previous_layout', 'default')})."

            else:
                return RollbackResult(False, action_uid, rb_type, f"Unsupported rollback type '{rb_type}'.")

            rec.executed = True
            rec.executed_at = datetime.now(UTC)
            act = session.query(AutomationAction).filter(AutomationAction.action_uid == action_uid).first()
            if act is not None:
                act.verification_status = "ROLLED_BACK"

        self._audit.record(
            "AUTOMATION_ROLLBACK",
            action=rb_type,
            status="success",
            details={"action_uid": action_uid, "message": msg},
        )
        return RollbackResult(True, action_uid, rb_type, msg)
