"""Comprehensive integration tests for Gmail OAuth 2.0 validation, refresh, revocation, UI & secret redaction."""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from google.auth.exceptions import RefreshError

from app.bootstrap import VortexContainer
from app.logging_setup import redact_sensitive_text
from modules.reporting.email_queue import EmailDeliveryService
from ui.main_window import VortexMainWindow


def test_oauth_client_json_validation_and_missing_credentials(
    vortex_container: VortexContainer, tmp_path: Path
) -> None:
    oauth = vortex_container.gmail_oauth

    # Missing file rejected cleanly
    ok_missing, msg_missing, _ = oauth.validate_client_secrets_file(tmp_path / "absent.json")
    assert ok_missing is False
    assert "not found" in msg_missing.lower()

    # Malformed JSON rejected cleanly
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    ok_bad, msg_bad, _ = oauth.validate_client_secrets_file(bad_json)
    assert ok_bad is False
    assert "valid json" in msg_bad.lower()

    # Wrong Web Application credential rejected with Desktop guidance
    web_json = tmp_path / "web_client.json"
    web_json.write_text(json.dumps({"web": {"client_id": "id"}}), encoding="utf-8")
    ok_web, msg_web, _ = oauth.validate_client_secrets_file(web_json)
    assert ok_web is False
    assert "Desktop app" in msg_web

    # Missing required fields rejected
    incomplete = tmp_path / "incomplete.json"
    incomplete.write_text(json.dumps({"installed": {"client_id": "only_id"}}), encoding="utf-8")
    ok_inc, msg_inc, _ = oauth.validate_client_secrets_file(incomplete)
    assert ok_inc is False
    assert "client_secret" in msg_inc

    # Valid Desktop App JSON passes without exposing secrets
    good = tmp_path / "client_secret_desktop.json"
    good.write_text(
        json.dumps(
            {
                "installed": {
                    "client_id": "12345.apps.googleusercontent.com",
                    "client_secret": "GOCSPX-TestSecretDoNotLeak",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            }
        ),
        encoding="utf-8",
    )
    ok_good, _, cfg = oauth.validate_client_secrets_file(good)
    assert ok_good is True and cfg is not None

    # Missing authorized credentials returns None and blocks test email safely
    assert oauth.load_credentials() is None
    with pytest.raises(FileNotFoundError):
        oauth.authorize_interactive(tmp_path / "absent.json")

    ok_send, err_send = vortex_container.email_delivery.send_test_email("dhruvdatascience18@gmail.com")
    assert ok_send is False
    assert "not authorized" in err_send.lower()


def test_oauth_token_refresh_revocation_corrupt_recovery_and_audit(
    vortex_container: VortexContainer,
) -> None:
    oauth = vortex_container.gmail_oauth

    # 1. Corrupt token in vault is flagged REAUTHORIZATION_REQUIRED cleanly
    vortex_container.secrets.set_secret("gmail_oauth_token", "{corrupt-token-blob")
    vortex_container.settings_repo.set("gmail_test_email_verified", True, "email")
    vortex_container.settings_repo.set("gmail_connection_status", "VERIFIED", "email")
    with pytest.raises(RuntimeError, match="corrupt"):
        oauth.load_credentials()
    assert oauth.get_status().status == "REAUTHORIZATION_REQUIRED"
    assert oauth.get_status().test_email_verified is False

    # 2. Expired token with valid refresh succeeds and persists updated token
    expired_payload = json.dumps(
        {
            "token": "ya29.oldExpiredAccess",
            "refresh_token": "1//validRefreshTokenABC",
            "client_id": "cid",
            "client_secret": "GOCSPX-MockSecretXYZ",
            "token_uri": "https://oauth2.googleapis.com/token",
            "expiry": "2020-01-01T00:00:00Z",
        }
    )
    vortex_container.secrets.set_secret("gmail_oauth_token", expired_payload)
    vortex_container.settings_repo.set("gmail_connection_status", "AUTHORIZED_UNVERIFIED", "email")

    def fake_refresh(cred_self, _request):
        cred_self.token = "ya29.freshRefreshedToken"
        cred_self.expiry = None

    with patch("google.oauth2.credentials.Credentials.refresh", fake_refresh):
        creds = oauth.load_credentials()
        assert creds is not None and creds.token == "ya29.freshRefreshedToken"

    persisted = json.loads(vortex_container.secrets.get_secret("gmail_oauth_token") or "{}")
    assert persisted["token"] == "ya29.freshRefreshedToken"

    # 3. Transient network error during expired refresh preserves stored refresh_token
    vortex_container.secrets.set_secret("gmail_oauth_token", expired_payload)
    with (
        patch("google.oauth2.credentials.Credentials.refresh", side_effect=ConnectionError("Offline")),
        pytest.raises(ConnectionError),
    ):
        oauth.load_credentials()
    assert vortex_container.secrets.get_secret("gmail_oauth_token") is not None

    # 4. Revoked token ('invalid_grant') clears token and enforces REAUTHORIZATION_REQUIRED
    with (
        patch(
            "google.oauth2.credentials.Credentials.refresh",
            side_effect=RefreshError(
                "('invalid_grant: Token has been expired or revoked.', {'error': 'invalid_grant'})"
            ),
        ),
        pytest.raises(RuntimeError, match="reauthorize"),
    ):
        oauth.load_credentials()
    assert oauth.get_status().status == "REAUTHORIZATION_REQUIRED"
    assert oauth.get_status().has_token is False

    # Audit log never stored raw GOCSPX / 1// / ya29 secrets
    audit_text = (vortex_container.settings.resolved_logs_dir / "security_audit.jsonl").read_text(encoding="utf-8")
    assert "GOCSPX-MockSecretXYZ" not in audit_text
    assert "1//validRefreshTokenABC" not in audit_text
    assert "ya29.oldExpiredAccess" not in audit_text


def test_test_email_workflow_empty_id_guard_and_settings_ui_controls(
    qtbot, vortex_container: VortexContainer
) -> None:
    unexpired = json.dumps(
        {
            "token": "ya29.liveFakeToken",
            "refresh_token": "1//refreshToken999",
            "client_id": "cid",
            "client_secret": "GOCSPX-Secret999",
            "token_uri": "https://oauth2.googleapis.com/token",
            "expiry": "2099-01-01T00:00:00Z",
        }
    )
    vortex_container.secrets.set_secret("gmail_oauth_token", unexpired)
    vortex_container.settings_repo.set("gmail_connected_account", "dhruvdatascience18@gmail.com", "email")
    vortex_container.settings_repo.set("gmail_connection_status", "AUTHORIZED_UNVERIFIED", "email")

    # Empty message ID must NOT falsely verify delivery
    svc_empty = EmailDeliveryService(
        vortex_container.event_bus,
        vortex_container.db,
        vortex_container.settings_repo,
        vortex_container.gmail_oauth,
        vortex_container.audit,
        sender=lambda *_args: "",
    )
    ok_empty, _ = svc_empty.send_test_email("dhruvdatascience18@gmail.com")
    assert ok_empty is False
    assert vortex_container.gmail_oauth.get_status().test_email_verified is False

    # Valid Gmail message ID captures ID, audits TEST_EMAIL_SENT, and marks VERIFIED
    svc_ok = EmailDeliveryService(
        vortex_container.event_bus,
        vortex_container.db,
        vortex_container.settings_repo,
        vortex_container.gmail_oauth,
        vortex_container.audit,
        sender=lambda *_args: "gmail_api_msg_1001",
    )
    ok_sent, msg_sent = svc_ok.send_test_email("dhruvdatascience18@gmail.com")
    assert ok_sent is True
    assert "gmail_api_msg_1001" in msg_sent
    assert vortex_container.gmail_oauth.get_status().status == "VERIFIED"

    events = vortex_container.audit.recent_events(limit=5)
    assert any(
        e["event_type"] == "TEST_EMAIL_SENT" and e["details"].get("gmail_message_id") == "gmail_api_msg_1001"
        for e in events
    )

    # Secret redaction helper covers JSON secrets & refresh tokens too
    red = redact_sensitive_text(
        '{"token": "abcToken", "client_secret": "GOCSPX-xyz", "refresh_token": "1//refreshABC"}'
    )
    assert "abcToken" not in red
    assert "GOCSPX-xyz" not in red
    assert "1//refreshABC" not in red

    # UI Settings -> Email Configuration controls verify cleanly
    win = VortexMainWindow(vortex_container)
    qtbot.addWidget(win)
    win.navigate_to("Settings")
    sp = win.settings_page
    assert sp.recipient_edit.text() == "dhruvdatascience18@gmail.com"
    assert "VERIFIED" in sp.email_conn_label.text()
    assert "dhruvdatascience18@gmail.com" in sp.email_acct_label.text()
    assert sp.auth_gmail_btn.isVisibleTo(sp.tabs.widget(1)) or sp.auth_gmail_btn.text().startswith("Authorize")
    assert sp.test_email_btn.text() == "Send Test Email"
    assert sp.disconnect_gmail_btn.text() == "Disconnect Account"
    win.close()
