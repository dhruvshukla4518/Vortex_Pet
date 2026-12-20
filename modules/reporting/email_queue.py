"""Offline-resilient, idempotent Gmail delivery queue and test email verifier."""

from __future__ import annotations

import base64
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from app.config import EMAIL_REGEX
from core.event_bus import EventBus
from database.engine import DatabaseManager
from database.models.entities import EmailDeliveryQueue
from database.repositories.settings_repo import SettingsRepository
from modules.reporting.gmail_oauth import GmailOAuthManager
from security.audit import SecurityAuditLogger

logger = logging.getLogger("vortex.reporting.email_queue")


def _default_gmail_sender(
    creds: Any, recipient: str, subject: str, body_text: str, attachment_path: Path | None
) -> str:
    """Send MIME email via official Gmail API v1 using authorized OAuth credentials."""
    from googleapiclient.discovery import build

    msg = EmailMessage()
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body_text)

    if attachment_path and attachment_path.exists():
        data = attachment_path.read_bytes()
        maintype, subtype = (
            ("application", "pdf") if attachment_path.suffix.lower() == ".pdf" else ("text", "html")
        )
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=attachment_path.name)

    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    res = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    return str(res.get("id", "sent"))


@dataclass(slots=True)
class EmailFlushResult:
    sent_count: int
    queued_count: int
    failed_count: int
    message: str


class EmailDeliveryService:
    """Queues reports locally when offline and sends idempotently via official Gmail API."""

    def __init__(
        self,
        event_bus: EventBus,
        db: DatabaseManager,
        settings_repo: SettingsRepository,
        oauth: GmailOAuthManager,
        audit: SecurityAuditLogger,
        *,
        sender: Callable[[Any, str, str, str, Path | None], str] = _default_gmail_sender,
    ) -> None:
        self._bus = event_bus
        self._db = db
        self._settings_repo = settings_repo
        self._oauth = oauth
        self._audit = audit
        self._sender = sender

    def enqueue_daily_report(
        self,
        *,
        report_id: int | None,
        report_date: date,
        recipient: str,
        subject: str,
        body_text: str,
        attachment_path: Path | None,
        report_kind: str = "daily",
    ) -> tuple[EmailDeliveryQueue, bool]:
        """Queue report idempotently; returns (row, created_new) preventing duplicate deliveries."""
        clean_recipient = (recipient or "").strip().lower()
        if not clean_recipient or not EMAIL_REGEX.match(clean_recipient):
            raise ValueError("Cannot queue report: valid recipient email is not configured")

        idem_key = f"{report_kind}:{report_date.isoformat()}:{clean_recipient}"
        with self._db.session() as session:
            existing = (
                session.query(EmailDeliveryQueue).filter(EmailDeliveryQueue.idempotency_key == idem_key).first()
            )
            if existing is not None:
                return existing, False

            row = EmailDeliveryQueue(
                report_id=report_id,
                idempotency_key=idem_key,
                recipient=clean_recipient,
                subject=subject,
                body_text=body_text,
                attachment_path=str(attachment_path) if attachment_path else "",
                status="QUEUED",
                attempts=0,
            )
            session.add(row)
            session.flush()
            return row, True

    def flush_queue(self, *, now: datetime | None = None) -> EmailFlushResult:
        """Attempt sending all due QUEUED/RETRY_SCHEDULED reports safely without duplicates."""
        raw_now = now or datetime.now(UTC)
        current_ts = raw_now.astimezone(UTC) if raw_now.tzinfo is not None else raw_now.replace(tzinfo=UTC)
        creds = None
        try:
            creds = self._oauth.load_credentials()
        except Exception as exc:
            logger.warning("Failed loading/refreshing Gmail credentials: %s", exc)
            return EmailFlushResult(0, self.pending_count(), 0, f"OAuth error: {exc}")

        if creds is None:
            return EmailFlushResult(0, self.pending_count(), 0, "Gmail OAuth authorization required")

        sent = 0
        queued = 0
        failed = 0
        with self._db.session() as session:
            due_rows = (
                session.query(EmailDeliveryQueue)
                .filter(EmailDeliveryQueue.status.in_(["QUEUED", "RETRY_SCHEDULED"]))
                .order_by(EmailDeliveryQueue.id.asc())
                .all()
            )
            for row in due_rows:
                if row.next_retry_at is not None:
                    next_retry_utc = (
                        row.next_retry_at.astimezone(UTC)
                        if row.next_retry_at.tzinfo is not None
                        else row.next_retry_at.replace(tzinfo=UTC)
                    )
                    if next_retry_utc > current_ts:
                        queued += 1
                        continue
                if not EMAIL_REGEX.match(row.recipient):
                    row.status = "BLOCKED_UNCONFIGURED"
                    row.last_error = "Invalid recipient address"
                    failed += 1
                    continue
                att = Path(row.attachment_path) if row.attachment_path else None
                try:
                    msg_id = self._sender(creds, row.recipient, row.subject, row.body_text, att)
                    row.status = "SENT"
                    row.attempts += 1
                    row.sent_at = current_ts
                    row.gmail_message_id = msg_id
                    row.last_error = ""
                    sent += 1
                    self._audit.record(
                        "REPORT_EMAIL_SENT",
                        action="email.send",
                        status="success",
                        details={"recipient": row.recipient, "msg_id": msg_id, "key": row.idempotency_key},
                    )
                except Exception as exc:
                    row.attempts += 1
                    row.last_error = str(exc)[:400]
                    backoff_min = min(60, 2 ** min(6, row.attempts))
                    row.next_retry_at = current_ts + timedelta(minutes=backoff_min)
                    row.status = "RETRY_SCHEDULED"
                    queued += 1
                    self._audit.record(
                        "REPORT_EMAIL_DEFERRED",
                        action="email.retry_scheduled",
                        status="queued",
                        details={"recipient": row.recipient, "error": row.last_error},
                    )

        self._bus.publish(
            "email.status",
            {"sent": sent, "queued": queued, "failed": failed},
            source="email_queue",
        )
        return EmailFlushResult(sent, queued, failed, f"Sent={sent}, Queued={queued}, Failed={failed}")

    def send_test_email(self, recipient: str) -> tuple[bool, str]:
        """Send an explicit verification email via Gmail OAuth and mark verified only when API confirms ID."""
        clean = (recipient or "").strip()
        if not clean or not EMAIL_REGEX.match(clean):
            return False, "Enter a valid recipient Gmail address first."
        oauth_status = self._oauth.get_status()
        try:
            creds = self._oauth.load_credentials()
        except Exception as exc:
            self._audit.record(
                "TEST_EMAIL_FAILED",
                action="email.send_test",
                status="failed",
                details={"recipient": clean, "error": str(exc)[:300]},
            )
            return False, f"OAuth token error: {exc}"
        if creds is None:
            return False, "Gmail account is not authorized yet. Click 'Authorize Gmail (OAuth 2.0)' first."

        sender_acct = oauth_status.connected_account or "Authorized Google Account"
        try:
            msg_id = str(
                self._sender(
                    creds,
                    clean,
                    "VORTEX Daily Report Configuration — Test Email",
                    (
                        "This test email confirms your VORTEX Gmail OAuth 2.0 configuration is active.\n\n"
                        f"Authorized account: {sender_acct}\n"
                        f"Configured recipient: {clean}\n"
                        "Reports are saved locally before delivery."
                    ),
                    None,
                )
                or ""
            ).strip()
            if not msg_id:
                raise RuntimeError("Gmail API did not return a confirmation message ID.")
            self._audit.record(
                "TEST_EMAIL_SENT",
                action="email.send_test",
                status="success",
                details={
                    "recipient": clean,
                    "authorized_account": sender_acct,
                    "gmail_message_id": msg_id,
                },
            )
            self._oauth.mark_test_email_verified()
            self._bus.publish("email.status", {"verified": True, "msg_id": msg_id}, source="email_queue")
            return True, f"Test email delivered from {sender_acct} to {clean} (Gmail ID: {msg_id})."
        except Exception as exc:
            logger.warning("Test email failed: %s", exc)
            self._audit.record(
                "TEST_EMAIL_FAILED",
                action="email.send_test",
                status="failed",
                details={"recipient": clean, "error": str(exc)[:300]},
            )
            return False, f"Test email delivery failed: {exc}"

    def pending_count(self) -> int:
        with self._db.session() as session:
            return (
                session.query(EmailDeliveryQueue)
                .filter(EmailDeliveryQueue.status.in_(["QUEUED", "RETRY_SCHEDULED"]))
                .count()
            )
