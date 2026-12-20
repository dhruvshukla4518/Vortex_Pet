# VORTEX 1.0 — Installation, Setup & Recovery Guide

**Target System:** Windows 10 / Windows 11 (64-bit) — tuned for ASUS TUF Gaming A15 (AMD Ryzen 7, 16 GB RAM, NVIDIA RTX 3050 4 GB VRAM).

---

## 1. Prerequisites
- **Python 3.11** (installed cleanly via `uv` or python.org)
- **uv package manager** (optional, recommended for fast `.venv` management)
- **Optional Runtimes** (VORTEX runs fully offline without them; install only if you need these features):
  1. **Tesseract OCR** (for Screen Intelligence text extraction): Install UB-Mannheim Tesseract for Windows (`C:\Program Files\Tesseract-OCR\tesseract.exe`) or put `tesseract.exe` on `PATH`.
  2. **Ollama** (for Local AI Assistant streaming): Install Ollama for Windows, start `ollama serve`, and pull compact Q4 models sized for 4 GB VRAM after confirming storage:
     - General chat: `ollama pull qwen2.5:3b` or `ollama pull llama3.2:3b` (~2.0 GB)
     - Optional vision: `ollama pull moondream` (~1.7 GB)
     - Note: VORTEX never pulls models silently in the background.
  3. **Google Cloud OAuth 2.0 Desktop Client JSON** (for Gmail daily report emails): Download `client_secret*.json` from Google Cloud Console with the Gmail API enabled and Desktop App OAuth credentials.

---

## 2. Source Setup (PowerShell)

```powershell
cd d:\Projects\VORTEX
uv venv .venv --python 3.11
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe scripts\preflight_check.py
.\.venv\Scripts\python.exe -m app.main
```

## 3. Standalone Windows Bundle & Installer Build
To package `VORTEX.exe` cleanly into `dist\VORTEX\` (without bundling personal `data/`, `secrets/`, or `logs/`):

```powershell
cd d:\Projects\VORTEX
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Clean
```
If Inno Setup 6 (`ISCC.exe`) is installed, compile `scripts\vortex_installer.iss` to produce `dist\installer\VORTEX-Setup-1.0.0.exe`. VORTEX deliberately does **not** add Windows auto-start registry keys; launch manually via desktop/Start Menu shortcut.

## 4. Zero-Cost Google Cloud & Gmail OAuth 2.0 Configuration

VORTEX sends daily productivity reports cleanly using **Google's free-tier Gmail API** and **OAuth 2.0 Desktop App** authorization. No paid billing plan and **no `$300` Google Cloud Free Trial activation** are required for personal Desktop OAuth Gmail usage within standard daily quotas.

### Step A — Google Cloud Project & Gmail API (Zero Cost)
1. Open [Google Cloud Console](https://console.cloud.google.com/) signed in as `dhruvdatascience18@gmail.com`.
2. Create a new project named **`VORTEX Desktop Assistant`**. Do **not** activate a paid billing account or enable unrelated cloud APIs unless Google explicitly requires identity verification in the future.
3. Go to **APIs & Services -> Library**, search for **Gmail API**, and click **Enable**.

### Step B — Google Auth Platform (Branding, Audience, Scopes & Test User)
1. In the left navigation, open **Google Auth Platform** (or **APIs & Services -> OAuth consent screen**):
   - **Branding**: App name = **`VORTEX Desktop Assistant`**, User support email = `dhruvdatascience18@gmail.com`, Developer contact = `dhruvdatascience18@gmail.com`.
   - **Audience**: Choose **External** and keep Publishing Status strictly in **Testing** mode (avoids paid third-party verification).
   - **Test users**: Click **Add users** and add **`dhruvdatascience18@gmail.com`**.
   - **Data Access (Scopes)**: Add only the minimum required scopes:
     - `openid`
     - `https://www.googleapis.com/auth/userinfo.email`
     - `https://www.googleapis.com/auth/gmail.send`

### Step C — Create Desktop OAuth Client ID
1. Open **Google Auth Platform -> Clients** (or **APIs & Services -> Credentials -> Create Credentials -> OAuth client ID**).
2. Set **Application type** to **`Desktop app`** (never `Web application`). Name it **`VORTEX Windows Desktop`**.
3. Click **Create**, download the JSON file (e.g., `client_secret_*.json`), and keep it in a private local folder outside version control (for example `D:\Projects\VORTEX\secrets\` or a protected user folder; `.gitignore` already excludes `*client_secret*.json`, `*token*.json`, and `secrets/`).
4. **Never upload** `client_secret.json` or tokens to git, cloud AI prompts, or chat windows.

### Step D — Authorize Inside VORTEX
1. Open **Settings -> Email Configuration (Gmail)**.
2. Confirm Recipient Gmail Address (`dhruvdatascience18@gmail.com` by default, editable anytime).
3. Click **Browse JSON...** and select your downloaded `client_secret_*.json` (VORTEX validates locally that it is a valid `'installed'` Desktop client JSON).
4. Click **Authorize Gmail (OAuth 2.0)** and sign in interactively in your browser.
5. Click **Send Test Email**. VORTEX captures the returned Gmail API message ID, records a secret-redacted `TEST_EMAIL_SENT` audit entry, and updates Connection Status strictly to **VERIFIED & READY** only after Gmail API confirms delivery. If authorization is later revoked, status cleanly shifts to **REAUTHORIZATION REQUIRED**.

## 5. Database Backup, Migration & Troubleshooting
- **Manual Backup**: Run `.\.venv\Scripts\python.exe scripts\backup_db.py --label manual` (uses SQLite online backup + `PRAGMA integrity_check`). Backups save under `data\backups\`.
- **Automatic Alembic Migrations**: Schema upgrades run cleanly at app startup (`alembic upgrade head`).
- **Tesseract Not Found**: Screen Intelligence automatically displays a clean diagnostic message instead of crashing if `tesseract.exe` is absent.
- **Ollama Offline / 400 Loopback Proxy Conflict**: Ensure `ollama serve` is active on `127.0.0.1:11434`. VORTEX automatically falls back to persistent-memory offline responses when Ollama is unavailable.
- **CPU Thermal Sensor Shows Restricted**: Standard unprivileged Windows accounts deny `MSAcpi_ThermalZoneTemperature`; VORTEX monitors NVIDIA NVML GPU temperature (`RTX 3050`) reliably without elevation.
