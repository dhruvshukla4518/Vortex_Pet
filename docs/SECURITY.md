# VORTEX 1.0 — Security Architecture & Controls

VORTEX enforces defense-in-depth guarantees so neither AI inferences nor desktop automation can compromise user credentials, system stability, or local privacy.

---

## 1. Secrets & OAuth Credential Protection (`security/secrets_manager.py`, `modules/reporting/gmail_oauth.py`)
- **Zero Plaintext Secrets in Repo or Logs**: `SecretRedactionFilter` and `redact_sensitive_text()` strip passwords, `client_secret`, `"token"`, `"id_token"`, refresh tokens (`1//...`, `refresh_token=`), access tokens (`ya29....`, `Bearer ...`), and Google secrets (`GOCSPX-...`) before writing to rotating logs (`logs/vortex.log`, `logs/security_audit.jsonl`). Git exclusions (`.gitignore`) ignore `.env`, `secrets/`, `credentials/`, `*client_secret*.json`, and `*token*.json`.
- **Windows Credential Manager + Encrypted Vault**: `SecretsManager` stores tokens primarily in the native OS keyring (`VORTEX_1_0` service via `keyring`) and falls back to a machine-bound encrypted file store (`cryptography.fernet` + PBKDF2-HMAC-SHA256) under `secrets/` when running headless or without OS keyring access.
- **Google OAuth 2.0 Desktop Flow**: Uses `InstalledAppFlow.from_client_secrets_file()` over localhost loopback with local validation (`validate_client_secrets_file()` ensuring `'installed'` Desktop credentials rather than `'web'`) and least-privilege scopes:
  - `https://www.googleapis.com/auth/gmail.send`
  - `openid`
  - `https://www.googleapis.com/auth/userinfo.email`
- **No Password Storage & Revocation Recovery**: VORTEX never asks for, accepts, or stores Google/Gmail passwords. Expired tokens refresh silently without disturbing queued reports offline; corrupt or revoked (`invalid_grant`) tokens automatically wipe stale tokens and transition status cleanly to `REAUTHORIZATION_REQUIRED`.
- **Disconnect / Revocation**: Disconnecting wipes stored OAuth tokens locally and sends best-effort revocation to `https://oauth2.googleapis.com/revoke`.

## 2. Deterministic Security Gate for Desktop Automation
No LLM prompt, screen OCR snippet, or external content can trigger unapproved system actions. Every call passes through five deterministic Python gates:

1. **Tool & Target Allowlist (`security/policy.py`)**
   - Arbitrary shell tools (`shell.exec`, `powershell.exec`, `cmd.exec`, `system.delete_arbitrary`, `registry.write`, `secrets.read_raw`) are permanently `DENY` (`CRITICAL` risk).
   - Folders open only inside allowlisted workspace roots (`workspace/projects`, `workspace/outputs`, `workspace/sandbox`, `reports/`) via `validate_path_within()`, which resolves symlinks and blocks `..`, `C:\Windows`, `secrets/`, and `data/vortex.db`.
   - Apps launch strictly against normalized allowlisted names (`DEFAULT_ALLOWED_APPS` + user Settings list) without shell interpolation (`subprocess.Popen` argv lists).
2. **Deterministic Risk Engine (`security/risk_engine.py`)**
   - Computes an objective score (`0–100`) and `RiskLevel` (`LOW` / `MEDIUM` / `HIGH` / `CRITICAL`) from tool permission level (`SAFE`, `READ_ONLY`, `REVERSIBLE`, `SENSITIVE`, `HIGH_IMPACT`), source provenance (`USER_DIRECT`, `LLM_SUGGESTION`, `SCREEN_OCR`, `UNTRUSTED_WEB`), and suspicious argument patterns (`subprocess`, `eval`, `..`, encoded PowerShell, network commands).
3. **Single-Use Action-Bound Confirmation (`security/confirmation.py`)**
   - Issues expiring `cfm_*` confirmation requests bound to `(session_id, task_uid, action_uid, canonical_sha256(args))`.
   - Blocks argument tampering after approval (`CONFIRMATION_TAMPER_BLOCKED`), cross-task replay (`CONFIRMATION_SCOPE_MISMATCH`), and reuse (`CONFIRMATION_REPLAY_BLOCKED`).
4. **AST-Isolated Python Sandbox (`modules/automation/sandbox.py`)**
   - Statically blocks all imports outside `{math, statistics, json, datetime, collections, re, itertools, csv, decimal}`, rejects dunder escapes (`__class__`, `__subclasses__`, `__globals__`), blocks `open`/`eval`/`exec`, strips environment variables (`VORTEX_*` removed), and runs via `python -I` inside `workspace/sandbox/` with timeout caps.
5. **Independent Verification & LIFO Rollback (`modules/automation/verifier.py`, `modules/automation/rollback.py`)**
   - Confirms side effects in SQLite/filesystem independently and persists `RollbackRecord` payloads so reversible actions (`reminder.create`, `task.create`, `window.arrange`, sandbox temp outputs) undo in strict LIFO order.

## 3. Emergency Stop ("STOP VORTEX") & Privacy Exclusions
- Clicking **STOP VORTEX** immediately stops Activity Monitoring, Screen Intelligence, background analysis, and Voice Microphone access cleanly via `kill_switch.triggered`.
- Sensitive windows (`1Password`, `Bitwarden`, `KeePass`, password managers, Incognito/InPrivate browsers, banking titles) are skipped before capture (`PrivacyFilter`), and zero keystroke logging is implemented anywhere in the codebase.
