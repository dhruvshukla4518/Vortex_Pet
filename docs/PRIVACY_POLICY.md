# VORTEX 1.0 — Privacy Policy & Data Handling Commitment

**Effective Scope:** VORTEX 1.0 Desktop Application (Windows 10 / Windows 11)

---

## 1. Local-First Ownership
All personal telemetry, activity logs, goals, memories, analytics, and productivity reports remain **100% locally on your computer** inside `D:\Projects\VORTEX\`:
- Structured Database: `data/vortex.db`
- Offline Backups: `data/backups/`
- Generated Reports: `reports/`
- Application Audit Logs (with automatic secret redaction): `logs/`

VORTEX operates completely offline by default. No background analytics, crash telemetry, or cloud synchronization runs automatically.

## 2. Strictly Opt-In Capture & Zero Keylogging
- **Manual Startup**: VORTEX starts manually and boots with monitoring set to `STOPPED`. Monitoring never starts secretly.
- **No Keystroke Logging**: Activity Monitor reads only the foreground application process name, sanitized window title, and OS idle duration (`GetLastInputInfo`). Keystrokes and form contents are **never** logged.
- **Screen Intelligence Disabled by Default**: `screen_monitoring_enabled` is `False` by default. Even when enabled by the user:
  - Continuous video recording is disabled.
  - Sensitive windows matching `PrivacyFilter` rules (password managers, banking portals, InPrivate/Incognito tabs, or user-configured exclusion patterns) are **skipped prior to screenshot capture**.
  - Screenshots are written solely inside `workspace/temp/screenshots/` and automatically deleted immediately after OCR processing (`CleanupManager`) and verification.
- **Voice Microphone Disabled by Default**: `voice_mic_enabled` and `voice_wake_enabled` start `False` and automatically revert to `False` if Emergency Stop is triggered.

## 3. Temporary Data Cleanup Guarantees (`cleanup/manager.py`)
`CleanupManager` deletes only files inside `workspace/temp/` and records every cleanup in SQLite `cleanup_logs`. It explicitly **refuses** any path outside `workspace/temp/`, preserves files still required by pending failed-processing retries, and **never** deletes:
- `data/vortex.db` or Permanent Memory (`memories` table)
- User project files (`workspace/projects/`)
- Generated reports (`reports/`)

## 4. Optional Network Features
Internet access is used **only** when explicitly initiated by the user:
1. **Gmail Daily Report Delivery**: Requires you to select your own local Google Cloud Desktop `client_secret.json` (never shared externally or uploaded outside your computer), authorize explicitly via Google browser consent using minimum scopes (`openid`, `userinfo.email`, `gmail.send`), verify via **Send Test Email**, and leave `daily_report_email_enabled` enabled. Emails contain only generated daily productivity reports sent to your configured recipient (default: `dhruvdatascience18@gmail.com`), and all OAuth credentials remain locally secured inside Windows Credential Manager / `secrets/`.
2. **Optional Cloud Fallback**: Disabled (`cloud_fallback = False`) by default; local Ollama inference (`127.0.0.1:11434`) is always preferred.

## 5. User Rights: Inspect, Correct, Export & Delete
- **Correct Data**: Manually reclassify inaccurate activity categories (`Activity Monitor`) or override analytics insights (`Productivity Analytics`).
- **Manage Memory**: View unconfirmed candidate inferences vs. verified memories, edit or delete entries inside `Personal Memory`.
- **Inspect Logs & Clear Temp Data**: Trigger immediate temporary file sweeps, edit privacy exclusions, or review recent security audit events in `Privacy Centre`.
