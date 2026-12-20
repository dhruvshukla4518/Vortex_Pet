"""Integration tests for local-first daily reports, Gmail OAuth token security, offline queue & dedup."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from app.bootstrap import VortexContainer
from modules.reporting.email_queue import EmailDeliveryService


def test_daily_report_local_first_offline_queue_dedup_and_test_verification(
    vortex_container: VortexContainer,
) -> None:
    # 1. Local report saves HTML, PDF, and JSON before email attempt
    bundle = vortex_container.report_generator.generate_daily_report(date(2026, 12, 8))
    assert bundle.html_path.exists()
    assert bundle.pdf_path.exists()
    assert bundle.json_path.exists()

    # 2. Enqueue report for default recipient dhruvdatascience18@gmail.com
    recipient = vortex_container.settings_repo.get("report_recipient_email")
    assert recipient == "dhruvdatascience18@gmail.com"

    # Simulate valid unexpired stored OAuth token in SecretsManager + offline sender failure
    vortex_container.secrets.set_secret(
        "gmail_oauth_token",
        '{"token": "ya29.fake", "refresh_token": "1//fake", "client_id": "cid", "client_secret": "csec", "token_uri": "https://oauth2.googleapis.com/token", "expiry": "2099-01-01T00:00:00Z"}',
    )
    vortex_container.settings_repo.set("gmail_connection_status", "AUTHORIZED_UNVERIFIED", "email")

    online_flag = {"online": False, "sent_calls": 0}

    def mock_sender(_creds, to_addr: str, subject: str, _body: str, att: Path | None) -> str:
        if not online_flag["online"]:
            raise ConnectionError("Offline: network unreachable")
        online_flag["sent_calls"] += 1
        assert to_addr == "dhruvdatascience18@gmail.com"
        return f"gmail_msg_{online_flag['sent_calls']}"

    svc = EmailDeliveryService(
        vortex_container.event_bus,
        vortex_container.db,
        vortex_container.settings_repo,
        vortex_container.gmail_oauth,
        vortex_container.audit,
        sender=mock_sender,
    )

    row1, created1 = svc.enqueue_daily_report(
        report_id=bundle.report_id,
        report_date=bundle.report_date,
        recipient=recipient,
        subject=bundle.title,
        body_text=bundle.summary_text,
        attachment_path=bundle.pdf_path,
    )
    assert created1 is True

    # Duplicate report for same date/recipient is prevented cleanly
    row2, created2 = svc.enqueue_daily_report(
        report_id=bundle.report_id,
        report_date=bundle.report_date,
        recipient=recipient,
        subject=bundle.title,
        body_text=bundle.summary_text,
        attachment_path=bundle.pdf_path,
    )
    assert created2 is False
    assert row2.id == row1.id

    # Offline flush schedules retry & NEVER destroys local reports
    res_offline = svc.flush_queue(now=datetime.now().astimezone())
    assert res_offline.sent_count == 0
    assert res_offline.queued_count == 1
    assert "Sent=0, Queued=1" in res_offline.message
    assert bundle.pdf_path.exists()
    assert bundle.html_path.exists()

    # Connectivity returns -> retry delivers queued report without duplicates
    online_flag["online"] = True
    res_online = svc.flush_queue(now=datetime.now().astimezone() + timedelta(hours=2))
    assert res_online.sent_count == 1
    assert online_flag["sent_calls"] == 1

    # Re-flushing sends 0 duplicate emails
    res_again = svc.flush_queue(now=datetime.now().astimezone() + timedelta(hours=3))
    assert res_again.sent_count == 0
    assert online_flag["sent_calls"] == 1

    # Send Test Email updates OAuth verification status strictly after real send succeeds
    assert vortex_container.gmail_oauth.get_status().test_email_verified is False
    ok, msg = svc.send_test_email(recipient)
    assert ok is True
    assert "gmail_msg_2" in msg
    assert vortex_container.gmail_oauth.get_status().status == "VERIFIED"

    # Disconnect wipes stored token and resets verified state
    st_disc = vortex_container.gmail_oauth.disconnect()
    assert st_disc.has_token is False
    assert st_disc.test_email_verified is False
