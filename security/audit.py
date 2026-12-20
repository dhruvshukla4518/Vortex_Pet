"""Structured security audit logging with automatic secret redaction."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from app.logging_setup import redact_sensitive_text


class SecurityAuditLogger:
    """Writes immutable-style JSONL security audit events (secrets always redacted)."""

    def __init__(self, logs_dir: Path) -> None:
        self._audit_path = Path(logs_dir) / "security_audit.jsonl"
        self._audit_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def record(
        self,
        event_type: str,
        *,
        action: str,
        status: str,
        session_id: str = "desktop",
        task_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        safe_details = {
            k: redact_sensitive_text(str(v)) if isinstance(v, str) else v for k, v in (details or {}).items()
        }
        entry = {
            "event_id": f"aud_{uuid.uuid4().hex[:12]}",
            "timestamp": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "event_type": event_type,
            "session_id": session_id,
            "task_id": task_id,
            "action": action,
            "status": status,
            "details": safe_details,
        }
        line = json.dumps(entry, ensure_ascii=False)
        with self._lock:
            with self._audit_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        return entry

    def recent_events(self, limit: int = 50) -> list[dict[str, Any]]:
        if not self._audit_path.exists():
            return []
        with self._lock:
            lines = self._audit_path.read_text(encoding="utf-8").splitlines()
        events: list[dict[str, Any]] = []
        for raw in lines[-limit:]:
            try:
                events.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
        return list(reversed(events))
