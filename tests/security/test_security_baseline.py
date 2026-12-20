"""Security baseline tests for SecretsManager, PrivacyFilter, and SecurityAuditLogger."""

from __future__ import annotations

from pathlib import Path

from security.audit import SecurityAuditLogger
from security.privacy_filter import PrivacyFilter
from security.secrets_manager import SecretsManager


def test_secrets_manager_encrypted_vault(tmp_path: Path) -> None:
    mgr = SecretsManager(tmp_path / "secrets", prefer_keyring=False)
    backend = mgr.set_secret("gmail_oauth_token", '{"refresh_token": "top_secret_123"}')
    assert backend == "encrypted_vault"
    raw_bytes = (tmp_path / "secrets" / ".vortex_vault.enc").read_bytes()
    assert b"top_secret_123" not in raw_bytes
    assert mgr.get_secret("gmail_oauth_token") == '{"refresh_token": "top_secret_123"}'
    assert mgr.delete_secret("gmail_oauth_token") is True
    assert mgr.get_secret("gmail_oauth_token") is None


def test_privacy_filter_exclusions() -> None:
    pf = PrivacyFilter(["1password.exe", "bank"])
    title, excluded = pf.sanitize_window_title("1Password.exe", "Vault - Personal")
    assert excluded is True
    assert "Vault" not in title

    title2, excluded2 = pf.sanitize_window_title("chrome.exe", "HDFC NetBanking Login")
    assert excluded2 is True
    assert "HDFC" not in title2

    title3, excluded3 = pf.sanitize_window_title("Code.exe", "main.py - VORTEX")
    assert excluded3 is False
    assert title3 == "main.py - VORTEX"


def test_audit_logger_redacts_secrets(tmp_path: Path) -> None:
    audit = SecurityAuditLogger(tmp_path / "logs")
    entry = audit.record(
        "OAUTH_TEST",
        action="oauth.refresh",
        status="success",
        details={"header": "Bearer ya29.superSecretBearerToken"},
    )
    assert "superSecretBearerToken" not in entry["details"]["header"]
    events = audit.recent_events(limit=5)
    assert len(events) == 1
    assert "superSecretBearerToken" not in events[0]["details"]["header"]
