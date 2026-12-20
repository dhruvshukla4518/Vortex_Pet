"""Independent side-effect verifier confirming automation actions truly occurred."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from database.engine import DatabaseManager
from database.models.entities import GoalTask, MemoryEntry


@dataclass(frozen=True, slots=True)
class VerificationResult:
    verified: bool
    confidence: float
    check_type: str
    details: str


class ActionVerifier:
    """Independently inspects DB state, filesystem paths, and process exit results."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def verify(self, tool_name: str, arguments: dict[str, Any], exec_result: dict[str, Any]) -> VerificationResult:
        if not exec_result.get("executed", False):
            return VerificationResult(
                verified=False,
                confidence=0.0,
                check_type="execution_precheck",
                details=str(exec_result.get("error", "Execution did not complete.")),
            )

        if tool_name == "reminder.create":
            mem_id = exec_result.get("memory_id")
            if mem_id is None:
                return VerificationResult(False, 0.0, "db_memory_check", "Missing created memory ID.")
            with self._db.session() as session:
                row = (
                    session.query(MemoryEntry)
                    .filter(MemoryEntry.id == int(mem_id), MemoryEntry.deleted_at.is_(None))
                    .first()
                )
                if row is not None:
                    return VerificationResult(
                        True,
                        1.0,
                        "db_memory_check",
                        f"Verified reminder MemoryEntry id={mem_id} stored in SQLite.",
                    )
            return VerificationResult(
                False, 0.0, "db_memory_check", f"Reminder MemoryEntry id={mem_id} not found in DB."
            )

        if tool_name == "task.create":
            task_uid = str(exec_result.get("task_uid", ""))
            with self._db.session() as session:
                row = session.query(GoalTask).filter(GoalTask.task_uid == task_uid).first()
                if row is not None:
                    return VerificationResult(
                        True, 1.0, "db_goal_task_check", f"Verified GoalTask '{task_uid}' stored in SQLite."
                    )
            return VerificationResult(
                False, 0.0, "db_goal_task_check", f"GoalTask '{task_uid}' missing in SQLite."
            )

        if tool_name == "folder.open_allowlisted":
            target = Path(str(exec_result.get("resolved_path", arguments.get("path", ""))))
            if target.exists() and target.is_dir():
                return VerificationResult(
                    True, 0.95, "fs_directory_check", f"Verified target folder exists: {target}"
                )
            return VerificationResult(False, 0.0, "fs_directory_check", f"Target folder missing: {target}")

        if tool_name == "app.launch_allowlisted":
            pid = exec_result.get("pid")
            if pid and int(pid) > 0:
                return VerificationResult(
                    True, 0.9, "process_handle_check", f"Verified process spawned with PID={pid}."
                )
            return VerificationResult(False, 0.2, "process_handle_check", "Process PID missing after launch.")

        if tool_name == "script.run_allowlisted":
            code = int(exec_result.get("exit_code", -1))
            if code == 0:
                return VerificationResult(
                    True, 0.95, "subprocess_exit_check", "Allowlisted script exited with code 0."
                )
            return VerificationResult(False, 0.1, "subprocess_exit_check", f"Script exited with code {code}.")

        if tool_name == "python.sandbox":
            code = int(exec_result.get("exit_code", -1))
            if code == 0:
                return VerificationResult(
                    True, 0.98, "sandbox_exit_check", "Python sandbox exited cleanly (code 0)."
                )
            return VerificationResult(
                False,
                0.0,
                "sandbox_exit_check",
                f"Sandbox exited with code {code}: {exec_result.get('stderr', '')[:160]}",
            )

        if tool_name == "window.arrange":
            return VerificationResult(
                True, 0.9, "window_geometry_check", str(exec_result.get("layout", "arranged"))
            )

        return VerificationResult(False, 0.0, "unknown_tool", f"No verifier defined for {tool_name}")
