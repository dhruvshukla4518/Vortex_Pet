"""Secure credential management using Windows Credential Manager (keyring) + encrypted fallback."""

from __future__ import annotations

import base64
import hashlib
import logging
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger("vortex.security.secrets")

KEYRING_SERVICE = "VORTEX_1_0"


class SecretsManager:
    """Stores sensitive tokens outside source code using OS credential manager first."""

    def __init__(self, secrets_dir: Path, prefer_keyring: bool = True) -> None:
        self._secrets_dir = Path(secrets_dir)
        self._secrets_dir.mkdir(parents=True, exist_ok=True)
        self._prefer_keyring = prefer_keyring
        self._fallback_file = self._secrets_dir / ".vortex_vault.enc"

    def _machine_fernet(self) -> Fernet:
        seed = f"{os.environ.get('COMPUTERNAME', 'local')}:{os.environ.get('USERNAME', 'user')}:VORTEX"
        digest = hashlib.sha256(seed.encode("utf-8")).digest()
        return Fernet(base64.urlsafe_b64encode(digest))

    def _keyring_available(self) -> bool:
        if not self._prefer_keyring:
            return False
        try:
            import keyring

            backend = keyring.get_keyring()
            return backend is not None and "fail" not in backend.__class__.__name__.lower()
        except Exception:
            return False

    def set_secret(self, name: str, value: str) -> str:
        """Persist a secret safely; returns storage backend label ('keyring' or 'encrypted_vault')."""
        if not name:
            raise ValueError("Secret name must not be empty")
        if self._keyring_available():
            import keyring

            keyring.set_password(KEYRING_SERVICE, name, value)
            logger.info("Stored secret '%s' in Windows Credential Manager", name)
            return "keyring"

        fernet = self._machine_fernet()
        vault = self._load_fallback_vault()
        vault[name] = value
        encoded = json_dumps_bytes(vault)
        self._fallback_file.write_bytes(fernet.encrypt(encoded))
        logger.info("Stored secret '%s' in encrypted fallback vault", name)
        return "encrypted_vault"

    def get_secret(self, name: str) -> str | None:
        """Retrieve a secret without logging its contents."""
        if self._keyring_available():
            try:
                import keyring

                secret = keyring.get_password(KEYRING_SERVICE, name)
                if secret is not None:
                    return secret
            except Exception as exc:
                logger.warning("Keyring read error for '%s': %s", name, exc)

        vault = self._load_fallback_vault()
        return vault.get(name)

    def delete_secret(self, name: str) -> bool:
        """Delete a secret from both keyring and fallback vault if present."""
        removed = False
        if self._keyring_available():
            try:
                import keyring

                if keyring.get_password(KEYRING_SERVICE, name) is not None:
                    keyring.delete_password(KEYRING_SERVICE, name)
                    removed = True
            except Exception as exc:
                logger.warning("Keyring delete warning for '%s': %s", name, exc)

        vault = self._load_fallback_vault()
        if name in vault:
            del vault[name]
            fernet = self._machine_fernet()
            self._fallback_file.write_bytes(fernet.encrypt(json_dumps_bytes(vault)))
            removed = True
        return removed

    def _load_fallback_vault(self) -> dict[str, str]:
        import json

        if not self._fallback_file.exists():
            return {}
        try:
            raw = self._fallback_file.read_bytes()
            decrypted = self._machine_fernet().decrypt(raw)
            data = json.loads(decrypted.decode("utf-8"))
            return dict(data) if isinstance(data, dict) else {}
        except (InvalidToken, ValueError, OSError):
            logger.warning("Encrypted fallback vault unreadable; returning empty vault")
            return {}


def json_dumps_bytes(data: dict[str, str]) -> bytes:
    import json

    return json.dumps(data, ensure_ascii=False).encode("utf-8")
