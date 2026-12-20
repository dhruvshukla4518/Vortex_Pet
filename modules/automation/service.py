"""Unified security-gated Desktop Automation service tying policy, confirmation, verification & rollback."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import VortexSettings
from core.event_bus import EventBus
from database.engine import DatabaseManager
from database.models.entities import AutomationAction, Goal, GoalTask
from database.repositories.settings_repo import SettingsRepository
from modules.automation.rollback import RollbackManager, RollbackResult
from modules.automation.sandbox import PythonSandboxExecutor
from modules.automation.verifier import ActionVerifier, VerificationResult
from modules.memory.service import MemoryService
from security.audit import SecurityAuditLogger
from security.confirmation import ConfirmationGate, ConfirmationRequest
from security.permissions import PolicyAction
from security.policy import DEFAULT_ALLOWED_APPS, SecurityPolicyEngine, SourceTrust


@dataclass(slots=True)
class AutomationExecutionOutcome:
    action_uid: str
    status: str  # EXECUTED | BLOCKED | AWAITING_CONFIRMATION | REJECTED | FAILED
    message: str
    confirmation_request: ConfirmationRequest | None = None
    verification: VerificationResult | None = None
    result: dict[str, Any] | None = None


class DesktopAutomationService:
    """Enforces 5-step security pipeline before running any desktop operation."""

    def __init__(
        self,
        settings: VortexSettings,
        event_bus: EventBus,
        db: DatabaseManager,
        settings_repo: SettingsRepository,
        memory: MemoryService,
        policy: SecurityPolicyEngine,
        confirmation: ConfirmationGate,
        verifier: ActionVerifier,
        rollback: RollbackManager,
        audit: SecurityAuditLogger,
        process_launcher: Callable[[list[str]], int] | None = None,
    ) -> None:
        self._settings = settings
        self._bus = event_bus
        self._db = db
        self._settings_repo = settings_repo
        self._memory = memory
        self._policy = policy
        self._confirmation = confirmation
        self._verifier = verifier
        self._rollback = rollback
        self._audit = audit
        self._sandbox = PythonSandboxExecutor(settings.workspace_sandbox_dir)
        self._launcher = process_launcher or self._default_process_launcher
        self._pending_payloads: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _default_process_launcher(argv: list[str]) -> int:
        proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return int(proc.pid)

    def _allowed_apps_from_settings(self) -> list[str]:
        raw = self._settings_repo.get("automation_allowed_apps", list(DEFAULT_ALLOWED_APPS.keys()))
        return list(raw) if isinstance(raw, list) else list(DEFAULT_ALLOWED_APPS.keys())

    def _allowed_folders_from_settings(self) -> list[Path]:
        raw = self._settings_repo.get("automation_allowed_folders", [])
        return [Path(p) for p in raw] if isinstance(raw, list) else []

    def request_action(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        session_id: str = "desktop_ui",
        task_uid: str | None = None,
        source_trust: SourceTrust = "USER_DIRECT",
    ) -> AutomationExecutionOutcome:
        """Evaluate Policy + Risk; execute ALLOW immediately or issue action-bound ConfirmationRequest."""
        action_uid = f"act_{uuid.uuid4().hex[:12]}"
        decision = self._policy.evaluate(
            tool_name,
            arguments,
            source_trust=source_trust,
            extra_allowed_apps=self._allowed_apps_from_settings(),
            extra_allowed_folders=self._allowed_folders_from_settings(),
        )

        self._record_action_row(
            action_uid=action_uid,
            session_id=session_id,
            task_uid=task_uid,
            tool_name=tool_name,
            arguments=arguments,
            permission_level=decision.permission_level.value,
            risk_level=decision.risk_level.value,
            decision=decision.policy_action.value,
            confirmed_by_user=False,
            verification_status="BLOCKED" if not decision.allowed else "PENDING",
            result={"reason": decision.reason},
        )

        if not decision.allowed or decision.policy_action == PolicyAction.DENY:
            self._audit.record(
                "AUTOMATION_DENIED",
                action=tool_name,
                status="denied",
                details={"action_uid": action_uid, "reason": decision.reason, "source": source_trust},
            )
            return AutomationExecutionOutcome(
                action_uid=action_uid,
                status="BLOCKED",
                message=decision.reason,
            )

        if decision.requires_confirmation or decision.policy_action == PolicyAction.CONFIRM:
            req = self._confirmation.create_request(
                session_id=session_id,
                task_uid=task_uid,
                action_uid=action_uid,
                tool_name=tool_name,
                arguments=arguments,
                summary=f"{tool_name} ({decision.permission_level.value}/{decision.risk_level.value}): {decision.reason}",
            )
            self._pending_payloads[req.token_id] = {
                "tool_name": tool_name,
                "arguments": dict(arguments),
                "session_id": session_id,
                "task_uid": task_uid,
                "action_uid": action_uid,
                "allowed_scope": decision.allowed_scope,
            }
            return AutomationExecutionOutcome(
                action_uid=action_uid,
                status="AWAITING_CONFIRMATION",
                message="User confirmation required before executing desktop operation.",
                confirmation_request=req,
            )

        # Explicitly safe ALLOW path (e.g. direct window.arrange)
        return self._execute_verified(
            action_uid=action_uid,
            tool_name=tool_name,
            arguments=arguments,
            allowed_scope=decision.allowed_scope,
            confirmed_by_user=False,
        )

    def confirm_and_execute(
        self,
        token_id: str,
        *,
        override_arguments: dict[str, Any] | None = None,
    ) -> AutomationExecutionOutcome:
        """Approve pending request and execute ONLY if single-use token & exact args hash verify."""
        meta = self._pending_payloads.get(token_id)
        if meta is None:
            return AutomationExecutionOutcome("", "BLOCKED", f"Pending request for token '{token_id}' not found.")

        exec_args = override_arguments if override_arguments is not None else meta["arguments"]
        try:
            self._confirmation.approve(token_id)
        except Exception as exc:
            return AutomationExecutionOutcome(meta["action_uid"], "BLOCKED", str(exc))

        ok, msg = self._confirmation.consume_for_execution(
            token_id=token_id,
            session_id=meta["session_id"],
            task_uid=meta["task_uid"],
            action_uid=meta["action_uid"],
            tool_name=meta["tool_name"],
            arguments=exec_args,
        )
        if not ok:
            self._update_action_status(
                meta["action_uid"], verified_status="BLOCKED", confirmed=False, result={"error": msg}
            )
            return AutomationExecutionOutcome(meta["action_uid"], "BLOCKED", msg)

        self._pending_payloads.pop(token_id, None)
        return self._execute_verified(
            action_uid=meta["action_uid"],
            tool_name=meta["tool_name"],
            arguments=exec_args,
            allowed_scope=meta.get("allowed_scope"),
            confirmed_by_user=True,
        )

    def reject_confirmation(self, token_id: str, reason: str = "User denied") -> None:
        meta = self._pending_payloads.pop(token_id, None)
        self._confirmation.reject(token_id, reason=reason)
        if meta:
            self._update_action_status(
                meta["action_uid"], verified_status="REJECTED", confirmed=False, result={"reason": reason}
            )

    def rollback_last(self) -> RollbackResult:
        res = self._rollback.rollback_last()
        self._bus.publish(
            "automation.rollback", {"action_uid": res.action_uid, "success": res.success}, source="automation"
        )
        return res

    def _execute_verified(
        self,
        *,
        action_uid: str,
        tool_name: str,
        arguments: dict[str, Any],
        allowed_scope: str | None,
        confirmed_by_user: bool,
    ) -> AutomationExecutionOutcome:
        exec_res: dict[str, Any] = {"executed": False}
        rb_type: str | None = None
        rb_payload: dict[str, Any] = {}

        try:
            if tool_name == "reminder.create":
                text = str(arguments.get("text", "")).strip()
                if not text:
                    raise ValueError("Reminder text cannot be empty.")
                due = str(arguments.get("due", "today")).strip()
                mem_res = self._memory.create_memory(
                    category="pending_task",
                    content=f"[Reminder | Due: {due}] {text}",
                    source="user_automation",
                    confidence=0.95,
                    confirmed=True,
                )
                exec_res = {"executed": True, "memory_id": mem_res.memory.id, "content": mem_res.memory.content}
                rb_type = "delete_memory"
                rb_payload = {"memory_id": mem_res.memory.id}

            elif tool_name == "task.create":
                goal_uid = str(arguments.get("goal_uid", "")).strip()
                title = str(arguments.get("title", "")).strip()
                if not title:
                    raise ValueError("Task title cannot be empty.")
                with self._db.session() as session:
                    goal = (
                        session.query(Goal).filter(Goal.goal_uid == goal_uid).first()
                        if goal_uid
                        else session.query(Goal).filter(Goal.status == "ACTIVE").order_by(Goal.id.desc()).first()
                    )
                    if goal is None:
                        raise ValueError("No active target goal found for task creation.")
                    uid = f"tsk_{uuid.uuid4().hex[:10]}"
                    task = GoalTask(
                        goal_id=goal.id,
                        task_uid=uid,
                        title=title,
                        description=str(arguments.get("description", "Created via approved desktop automation")),
                        order_index=len(goal.tasks) + 1,
                        status="Pending",
                        priority="MEDIUM",
                        weight=1.0,
                        estimated_minutes=int(arguments.get("estimated_minutes", 30)),
                        action_type="manual",
                    )
                    session.add(task)
                    session.flush()
                    exec_res = {"executed": True, "task_uid": uid, "goal_uid": goal.goal_uid}
                    rb_type = "delete_goal_task"
                    rb_payload = {"task_uid": uid}

            elif tool_name == "window.arrange":
                layout = str(arguments.get("layout", "focus_right"))
                exec_res = {"executed": True, "layout": layout}
                rb_type = "window_restore"
                rb_payload = {"previous_layout": "standard"}

            elif tool_name == "folder.open_allowlisted":
                target = Path(allowed_scope or str(arguments.get("path", "")))
                target.mkdir(parents=True, exist_ok=True)
                if os.name == "nt":
                    pid = self._launcher(["explorer.exe", str(target)])
                else:
                    pid = self._launcher(["xdg-open", str(target)])
                exec_res = {"executed": True, "resolved_path": str(target), "pid": pid}

            elif tool_name == "app.launch_allowlisted":
                app_key = (allowed_scope or str(arguments.get("app_id", ""))).lower()
                candidates = DEFAULT_ALLOWED_APPS.get(app_key, [app_key])
                pid = self._launcher([candidates[0]])
                exec_res = {"executed": True, "app_id": app_key, "executable": candidates[0], "pid": pid}

            elif tool_name == "script.run_allowlisted":
                script = Path(allowed_scope or "")
                if not script.exists():
                    raise FileNotFoundError(f"Allowlisted script not found: {script}")
                proc = subprocess.run(
                    [sys.executable, "-I", str(script)],
                    cwd=str(script.parent),
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                )
                exec_res = {
                    "executed": proc.returncode == 0,
                    "exit_code": proc.returncode,
                    "stdout": proc.stdout[:4000],
                    "stderr": proc.stderr[:2000],
                }

            elif tool_name == "python.sandbox":
                code = str(arguments.get("code", ""))
                sres = self._sandbox.execute(code)
                exec_res = {
                    "executed": sres.success,
                    "exit_code": sres.exit_code,
                    "stdout": sres.stdout,
                    "stderr": sres.stderr,
                    "created_files": sres.created_files,
                    "violations": sres.violations,
                    "error": "; ".join(sres.violations) if sres.violations else sres.stderr,
                }
                if sres.created_files:
                    rb_type = "delete_sandbox_files"
                    rb_payload = {"files": sres.created_files}

            else:
                exec_res = {"executed": False, "error": f"Unhandled tool '{tool_name}'"}

        except Exception as exc:
            exec_res = {"executed": False, "error": str(exc)}

        ver = self._verifier.verify(tool_name, arguments, exec_res)
        if ver.verified and rb_type:
            self._rollback.register(action_uid, rb_type, rb_payload)

        status_label = "EXECUTED" if ver.verified else "FAILED"
        ver_status = "VERIFIED" if ver.verified else "FAILED"
        self._update_action_status(
            action_uid,
            verified_status=ver_status,
            confirmed=confirmed_by_user,
            result={**exec_res, "verification": ver.details, "confidence": ver.confidence},
        )
        self._audit.record(
            "AUTOMATION_EXECUTED" if ver.verified else "AUTOMATION_FAILED",
            action=tool_name,
            status="success" if ver.verified else "failed",
            details={"action_uid": action_uid, "verified": ver.verified, "details": ver.details},
        )
        self._bus.publish(
            "automation.executed",
            {"action_uid": action_uid, "tool_name": tool_name, "verified": ver.verified},
            source="automation",
        )
        return AutomationExecutionOutcome(
            action_uid=action_uid,
            status=status_label,
            message=ver.details,
            verification=ver,
            result=exec_res,
        )

    def _record_action_row(
        self,
        *,
        action_uid: str,
        session_id: str,
        task_uid: str | None,
        tool_name: str,
        arguments: dict[str, Any],
        permission_level: str,
        risk_level: str,
        decision: str,
        confirmed_by_user: bool,
        verification_status: str,
        result: dict[str, Any],
    ) -> None:
        with self._db.session() as session:
            session.add(
                AutomationAction(
                    action_uid=action_uid,
                    session_id=session_id,
                    task_uid=task_uid,
                    tool_name=tool_name,
                    arguments_json=json.dumps(arguments, default=str),
                    permission_level=permission_level,
                    risk_level=risk_level,
                    decision=decision,
                    confirmed_by_user=confirmed_by_user,
                    verification_status=verification_status,
                    result_json=json.dumps(result, default=str),
                )
            )

    def _update_action_status(
        self,
        action_uid: str,
        *,
        verified_status: str,
        confirmed: bool,
        result: dict[str, Any],
    ) -> None:
        with self._db.session() as session:
            row = session.query(AutomationAction).filter(AutomationAction.action_uid == action_uid).first()
            if row is not None:
                row.verification_status = verified_status
                row.confirmed_by_user = confirmed
                row.result_json = json.dumps(result, default=str)

    def list_history(self, limit: int = 30) -> list[AutomationAction]:
        with self._db.session() as session:
            return session.query(AutomationAction).order_by(AutomationAction.id.desc()).limit(limit).all()
