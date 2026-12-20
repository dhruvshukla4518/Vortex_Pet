"""Official Google OAuth 2.0 authentication and least-privilege Gmail token management."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from database.repositories.settings_repo import SettingsRepository
from security.audit import SecurityAuditLogger
from security.secrets_manager import SecretsManager

logger = logging.getLogger("vortex.reporting.oauth")

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
]

SECRET_KEY_GMAIL_TOKEN = "gmail_oauth_token"


@dataclass(slots=True)
class GmailAuthStatus:
    status: (
        str  # NOT_CONFIGURED | NEEDS_AUTHORIZATION | AUTHORIZED_UNVERIFIED | REAUTHORIZATION_REQUIRED | VERIFIED
    )
    connected_account: str
    test_email_verified: bool
    has_client_file: bool
    has_token: bool


class GmailOAuthManager:
    """Handles official Google OAuth 2.0 Desktop flow with Windows Credential Manager storage."""

    def __init__(
        self,
        settings_repo: SettingsRepository,
        secrets: SecretsManager,
        audit: SecurityAuditLogger,
    ) -> None:
        self._settings_repo = settings_repo
        self._secrets = secrets
        self._audit = audit

    def validate_client_secrets_file(self, client_secrets_path: Path) -> tuple[bool, str, dict[str, Any] | None]:
        """Validate a Google Cloud Desktop App OAuth client JSON locally without logging secrets."""
        try:
            cfg_path = Path(client_secrets_path)
            if not str(client_secrets_path).strip() or not cfg_path.exists() or not cfg_path.is_file():
                return False, "Google OAuth client_secret.json file not found.", None
            raw_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return False, f"Selected file is not valid JSON: {exc.msg}", None
        except Exception as exc:
            return False, f"Failed reading OAuth client file: {exc}", None

        if not isinstance(raw_cfg, dict):
            return False, "Invalid Google OAuth client JSON: expected top-level JSON object.", None

        if "installed" not in raw_cfg:
            if "web" in raw_cfg:
                return (
                    False,
                    "Selected JSON is a 'Web application' OAuth client. Create an OAuth Client ID with "
                    "Application type = 'Desktop app' ('installed') in Google Cloud Console.",
                    None,
                )
            return False, "Invalid Google OAuth client JSON: missing 'installed' Desktop app section.", None

        installed = raw_cfg.get("installed")
        if not isinstance(installed, dict):
            return False, "Invalid Google OAuth client JSON: malformed 'installed' section.", None

        required = ("client_id", "client_secret", "auth_uri", "token_uri")
        missing = [k for k in required if not str(installed.get(k, "")).strip()]
        if missing:
            return False, f"Invalid Desktop OAuth JSON: missing field(s): {', '.join(missing)}.", None

        return True, "Valid Google Cloud OAuth 2.0 Desktop App client JSON.", raw_cfg

    def get_status(self) -> GmailAuthStatus:
        client_path_str = str(self._settings_repo.get("gmail_oauth_client_path", "")).strip()
        has_client = bool(client_path_str and Path(client_path_str).exists())
        token_raw = self._secrets.get_secret(SECRET_KEY_GMAIL_TOKEN)
        has_token = bool(token_raw)
        account = str(self._settings_repo.get("gmail_connected_account", ""))
        verified = bool(self._settings_repo.get("gmail_test_email_verified", False))
        stored_status = str(self._settings_repo.get("gmail_connection_status", "NOT_CONFIGURED"))

        if has_token and verified and stored_status == "VERIFIED":
            status = "VERIFIED"
        elif has_token:
            status = "AUTHORIZED_UNVERIFIED"
        elif stored_status == "REAUTHORIZATION_REQUIRED":
            status = "REAUTHORIZATION_REQUIRED"
        elif has_client:
            status = "NEEDS_AUTHORIZATION"
        else:
            status = "NOT_CONFIGURED"

        return GmailAuthStatus(
            status=status,
            connected_account=account,
            test_email_verified=verified,
            has_client_file=has_client,
            has_token=has_token,
        )

    def authorize_interactive(self, client_secrets_path: Path | None = None) -> GmailAuthStatus:
        """Launch official Google OAuth 2.0 loopback browser flow and store tokens securely locally."""
        path_str = (
            str(client_secrets_path)
            if client_secrets_path
            else str(self._settings_repo.get("gmail_oauth_client_path", ""))
        )
        cfg_path = Path(path_str)
        ok, err_msg, _raw_cfg = self.validate_client_secrets_file(cfg_path)
        if not ok:
            raise ValueError(err_msg) if cfg_path.exists() else FileNotFoundError(err_msg)

        from google_auth_oauthlib.flow import InstalledAppFlow

        flow = InstalledAppFlow.from_client_secrets_file(str(cfg_path), scopes=GMAIL_SCOPES)
        creds = flow.run_local_server(
            port=0,
            access_type="offline",
            prompt="consent",
            success_message="VORTEX Gmail OAuth authorization succeeded. You may close this browser tab.",
        )
        email = (
            self._extract_email_from_creds(creds)
            or self._fetch_authorized_email(creds.token)
            or "Authorized Google Account"
        )

        storage_backend = self._secrets.set_secret(SECRET_KEY_GMAIL_TOKEN, creds.to_json())
        self._settings_repo.set("gmail_oauth_client_path", str(cfg_path), "email")
        self._settings_repo.set("gmail_connected_account", email, "email")
        self._settings_repo.set("gmail_test_email_verified", False, "email")
        self._settings_repo.set("gmail_connection_status", "AUTHORIZED_UNVERIFIED", "email")
        self._audit.record(
            "GMAIL_OAUTH_AUTHORIZED",
            action="oauth.authorize",
            status="success",
            details={"account": email, "scopes": GMAIL_SCOPES, "storage": storage_backend},
        )
        return self.get_status()

    def load_credentials(self, request_factory: Callable[[], Any] | None = None) -> Any | None:
        """Load stored OAuth credentials, refresh expired tokens, and flag revoked tokens safely."""
        token_json = self._secrets.get_secret(SECRET_KEY_GMAIL_TOKEN)
        if not token_json:
            return None
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        try:
            info = json.loads(token_json)
            if not isinstance(info, dict):
                raise ValueError("Stored OAuth token payload is not a JSON object.")
            creds = Credentials.from_authorized_user_info(info, scopes=GMAIL_SCOPES)
        except Exception as exc:
            self._secrets.delete_secret(SECRET_KEY_GMAIL_TOKEN)
            self._settings_repo.set("gmail_test_email_verified", False, "email")
            self._settings_repo.set("gmail_connection_status", "REAUTHORIZATION_REQUIRED", "email")
            self._audit.record(
                "GMAIL_TOKEN_CORRUPT",
                action="oauth.load",
                status="failed",
                details={"error": str(exc)[:200]},
            )
            raise RuntimeError(
                "Stored OAuth token is corrupt or unreadable. Reauthorize Gmail in Settings."
            ) from exc

        if creds.expired:
            if not creds.refresh_token:
                self._secrets.delete_secret(SECRET_KEY_GMAIL_TOKEN)
                self._settings_repo.set("gmail_test_email_verified", False, "email")
                self._settings_repo.set("gmail_connection_status", "REAUTHORIZATION_REQUIRED", "email")
                self._audit.record(
                    "GMAIL_TOKEN_EXPIRED_NO_REFRESH",
                    action="oauth.refresh",
                    status="reauth_required",
                )
                raise RuntimeError(
                    "Gmail OAuth token expired without a refresh token. Reauthorize Gmail in Settings."
                )
            try:
                req = request_factory() if request_factory is not None else Request()
                creds.refresh(req)
                self._secrets.set_secret(SECRET_KEY_GMAIL_TOKEN, creds.to_json())
                self._audit.record("GMAIL_TOKEN_REFRESHED", action="oauth.refresh", status="success")
            except Exception as exc:
                err_lower = str(exc).lower()
                if any(tok in err_lower for tok in ("invalid_grant", "revoked", "invalid_client", "unauthorized")):
                    self._secrets.delete_secret(SECRET_KEY_GMAIL_TOKEN)
                    self._settings_repo.set("gmail_test_email_verified", False, "email")
                    self._settings_repo.set("gmail_connection_status", "REAUTHORIZATION_REQUIRED", "email")
                    self._audit.record(
                        "GMAIL_TOKEN_REVOKED",
                        action="oauth.refresh",
                        status="reauth_required",
                        details={"error": str(exc)[:240]},
                    )
                    raise RuntimeError(
                        "Gmail OAuth authorization expired or was revoked. Click 'Authorize Gmail (OAuth 2.0)' to reauthorize."
                    ) from exc
                raise
        return creds

    @staticmethod
    def _extract_email_from_creds(creds: Any) -> str:
        """Read email claim directly from OIDC id_token JWT payload if present without logging tokens."""
        raw_id_token = getattr(creds, "id_token", None)
        if isinstance(raw_id_token, dict):
            return str(raw_id_token.get("email", "")).strip()
        if isinstance(raw_id_token, str) and raw_id_token.count(".") == 2:
            try:
                import base64

                payload_b64 = raw_id_token.split(".")[1]
                padded = payload_b64 + "=" * (-len(payload_b64) % 4)
                claims = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
                return str(claims.get("email", "")).strip()
            except Exception:
                return ""
        return ""

    def mark_test_email_verified(self) -> None:
        self._settings_repo.set("gmail_test_email_verified", True, "email")
        self._settings_repo.set("gmail_connection_status", "VERIFIED", "email")
        self._audit.record("GMAIL_TEST_VERIFIED", action="oauth.test_verified", status="success")

    def disconnect(self) -> GmailAuthStatus:
        """Best-effort Google token revocation and complete local token cleanup."""
        token_json = self._secrets.get_secret(SECRET_KEY_GMAIL_TOKEN)
        if token_json:
            try:
                parsed = json.loads(token_json)
                tok = parsed.get("refresh_token") or parsed.get("token")
                if tok:
                    with httpx.Client(timeout=3.0) as client:
                        client.post("https://oauth2.googleapis.com/revoke", params={"token": tok})
            except Exception as exc:
                logger.info("Best-effort token revoke skipped/offline: %s", exc)

        self._secrets.delete_secret(SECRET_KEY_GMAIL_TOKEN)
        self._settings_repo.set("gmail_connected_account", "", "email")
        self._settings_repo.set("gmail_test_email_verified", False, "email")
        self._settings_repo.set(
            "gmail_connection_status",
            "NEEDS_AUTHORIZATION" if self._settings_repo.get("gmail_oauth_client_path", "") else "NOT_CONFIGURED",
            "email",
        )
        self._audit.record("GMAIL_DISCONNECTED", action="oauth.disconnect", status="success")
        return self.get_status()

    def _fetch_authorized_email(self, access_token: str | None) -> str:
        if not access_token:
            return ""
        try:
            with httpx.Client(timeout=4.0) as client:
                resp = client.get(
                    "https://openidconnect.googleapis.com/v1/userinfo",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if resp.status_code == 200:
                    return str(resp.json().get("email", ""))
        except Exception as exc:
            logger.warning("Failed fetching userinfo email: %s", exc)
        return ""
