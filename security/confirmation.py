"""Single-use, action-bound human confirmation tokens with tamper & replay protection."""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from security.audit import SecurityAuditLogger


def _canonical_args_hash(tool_name: str, arguments: dict[str, Any]) -> str:
    payload = json.dumps({"tool": tool_name, "args": arguments}, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(slots=True)
class ConfirmationRequest:
    token_id: str
    session_id: str
    task_uid: str | None
    action_uid: str
    tool_name: str
    args_hash: str
    summary: str
    expires_at: datetime
    approved: bool = False
    rejected: bool = False
    used: bool = False


class ConfirmationGate:
    """Prevents replay, cross-session, cross-task, or post-approval argument tampering."""

    def __init__(self, audit: SecurityAuditLogger, ttl_seconds: int = 300) -> None:
        self._audit = audit
        self._ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._requests: dict[str, ConfirmationRequest] = {}

    def create_request(
        self,
        *,
        session_id: str,
        task_uid: str | None,
        action_uid: str,
        tool_name: str,
        arguments: dict[str, Any],
        summary: str,
    ) -> ConfirmationRequest:
        now = datetime.now(UTC)
        req = ConfirmationRequest(
            token_id=f"cfm_{uuid.uuid4().hex[:16]}",
            session_id=session_id,
            task_uid=task_uid,
            action_uid=action_uid,
            tool_name=tool_name,
            args_hash=_canonical_args_hash(tool_name, arguments),
            summary=summary,
            expires_at=now + timedelta(seconds=self._ttl_seconds),
        )
        with self._lock:
            self._requests[req.token_id] = req
        return req

    def approve(self, token_id: str) -> ConfirmationRequest:
        with self._lock:
            req = self._requests.get(token_id)
            if req is None:
                raise KeyError(f"Confirmation token not found: {token_id}")
            if req.used or req.rejected:
                raise ValueError("Confirmation token is already consumed or rejected.")
            if datetime.now(UTC) > req.expires_at:
                raise ValueError("Confirmation token has expired.")
            req.approved = True
            self._audit.record(
                "CONFIRMATION_APPROVED",
                action=req.tool_name,
                status="approved",
                details={"token_id": token_id, "action_uid": req.action_uid},
            )
            return req

    def reject(self, token_id: str, reason: str = "User denied") -> None:
        with self._lock:
            req = self._requests.get(token_id)
            if req is None:
                return
            req.rejected = True
            self._audit.record(
                "CONFIRMATION_REJECTED",
                action=req.tool_name,
                status="rejected",
                details={"token_id": token_id, "action_uid": req.action_uid, "reason": reason},
            )

    def consume_for_execution(
        self,
        *,
        token_id: str,
        session_id: str,
        task_uid: str | None,
        action_uid: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> tuple[bool, str]:
        """Atomically validate approval + exact scope binding and burn single-use token."""
        with self._lock:
            req = self._requests.get(token_id)
            if req is None:
                return False, "Confirmation token does not exist."
            if req.used:
                self._audit.record(
                    "CONFIRMATION_REPLAY_BLOCKED",
                    action=tool_name,
                    status="blocked",
                    details={"token_id": token_id},
                )
                return False, "Confirmation token replay blocked (single-use only)."
            if req.rejected:
                return False, "Confirmation was explicitly rejected by user."
            if not req.approved:
                return False, "Confirmation has not been approved by user."
            if datetime.now(UTC) > req.expires_at:
                return False, "Confirmation token expired."
            if req.session_id != session_id or req.task_uid != task_uid or req.action_uid != action_uid:
                self._audit.record(
                    "CONFIRMATION_SCOPE_MISMATCH",
                    action=tool_name,
                    status="blocked",
                    details={"token_id": token_id},
                )
                return False, "Confirmation token session/task/action binding mismatch."
            expected_hash = _canonical_args_hash(tool_name, arguments)
            if req.args_hash != expected_hash:
                self._audit.record(
                    "CONFIRMATION_TAMPER_BLOCKED",
                    action=tool_name,
                    status="blocked",
                    details={"token_id": token_id},
                )
                return False, "Tool arguments changed after confirmation approval (blocked)."
            req.used = True
            return True, "Confirmation verified and consumed."

    def list_pending(self) -> list[ConfirmationRequest]:
        now = datetime.now(UTC)
        with self._lock:
            return [
                r
                for r in self._requests.values()
                if not r.used and not r.rejected and not r.approved and r.expires_at >= now
            ]
