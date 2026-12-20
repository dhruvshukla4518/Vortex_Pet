<div align="center">

<img src="docs/assets/vortex-banner.svg" alt="VORTEX — Neural Command Deck Animated Banner" width="100%"/>

<br/><br/>

[![Author](https://img.shields.io/badge/Author-Dhruv%20Shukla-35D9F5?style=for-the-badge&logo=github&logoColor=white&labelColor=090D16)](https://github.com)
[![Python](https://img.shields.io/badge/Python-3.11-9875FF?style=for-the-badge&logo=python&logoColor=white&labelColor=090D16)](https://www.python.org/)
[![UI](https://img.shields.io/badge/UI-PySide6%20Neural%20Deck-35D9F5?style=for-the-badge&logo=qt&logoColor=white&labelColor=090D16)](https://doc.qt.io/qtforpython-6/)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6?style=for-the-badge&logo=windows&logoColor=white&labelColor=090D16)](https://www.microsoft.com/windows)
[![Architecture](https://img.shields.io/badge/Mode-Local--First%20%26%20Offline-22C55E?style=for-the-badge&labelColor=090D16)](#architecture)
[![License](https://img.shields.io/badge/License-Attribution%20%26%20Non--Commercial-F59E0B?style=for-the-badge&labelColor=090D16)](LICENSE)

> **Observe. Understand. Remember. Analyse. Assist.**
>
> **VORTEX** is a local-first, privacy-first, offline-capable Personal AI Desktop Companion built by **Dhruv Shukla** for Windows 10/11.

</div>

---

## Neural Command Deck Highlights

- **Signature VORTEX Core Orb & Neural Command Deck UI (`ui/`)**:
  Deep slate/midnight palette (`#090D16` background, `#151C29` surfaces, `#35D9F5` electric cyan, `#9875FF` neural violet), expandable `216px ↔ 62px` animated `NavigationRail`, `Ctrl+K` Command Palette with confirmation guards, and event-driven **VORTEX Core** orb states (`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`, `ERROR`).
- **Animated 3D Boy AI Companion (`modules/companion/`, `ui/components/companion_widget.py`)**:
  Translucent, draggable, resizable always-on-top desktop pet with 7 live states (`Idle`, `Thinking`, `Working`, `Happy`, `Sleeping`, `Speaking`, `Alert`), adaptive CPU-only FPS (`24 → 6 → 2 → 0 FPS`), battery/thermal throttling, and click-to-open Assistant.
- **Win32 Activity Intelligence (`modules/activity/`)**:
  Zero-keylogging foreground window & idle duration tracking, activity categorization, project linking, and user category corrections.
- **Privacy-First Screen Intelligence & Cleanup (`modules/screen_intelligence/`, `cleanup/`)**:
  Disabled by default; automatically excludes sensitive/banking/private windows via `PrivacyFilter`, preprocesses locally via MSS + OpenCV + Tesseract OCR (optional), redacts secrets, and verifies post-processing deletion of `workspace/temp/`.
- **Permanent AI Memory & Local Ollama Engine (`modules/memory/`, `modules/ai_engine/`)**:
  10-category SQLite + deterministic NumPy vector retrieval with strict `Candidate → Confirmed` promotion, dynamic VRAM-aware Q4 model selection, context isolation, offline memory fallback, and zero automatic model downloads.
- **Goal-Based Execution Engine (`modules/goals/`, `ui/pages/goals_page.py`)**:
  Converts natural-language goals into milestones and weighted DAG tasks, supports `GUIDED`, `ASSISTED`, and `AUTOMATION` modes, checkpoints/recovers interrupted tasks cleanly, and exports verified `PDF`, `Markdown`, and `JSON` final reports.
- **Transparent Productivity Analytics & Daily Reports + Gmail OAuth 2.0 (`modules/productivity/`, `modules/reporting/`)**:
  Exact mathematical metric formulas, local HTML/PDF/JSON reports verified prior to queueing, official zero-cost Google OAuth 2.0 Desktop App flow (`openid`, `userinfo.email`, `gmail.send`), Windows Credential Manager token storage, idempotent offline retry queue without duplicates, and explicit Send Test Email verification gate.
- **Security-Gated Desktop Automation & Optional Local Voice (`security/`, `modules/automation/`, `modules/voice/`, `modules/notifications/`)**:
  Allowlists, path-traversal protection, deterministic risk scoring, single-use action-bound confirmations, AST-isolated `python.sandbox`, independent side-effect verification, LIFO rollback, and opt-in offline SAPI/STT voice controls (microphone off by default).

---

## Animated Companion States

| Idle | Thinking | Working | Happy | Sleeping | Speaking | Alert |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| <img src="ui/assets/companion/idle.png" width="84"/> | <img src="ui/assets/companion/thinking.png" width="84"/> | <img src="ui/assets/companion/working.png" width="84"/> | <img src="ui/assets/companion/happy.png" width="84"/> | <img src="ui/assets/companion/sleeping.png" width="84"/> | <img src="ui/assets/companion/speaking.png" width="84"/> | <img src="ui/assets/companion/alert.png" width="84"/> |

---

## Architecture

```mermaid
flowchart LR
    UI["PySide6 Neural Command Deck\n(VORTEX Core • Ctrl+K • NavRail • Companion)"] --> Bus["Core EventBus & Lifecycle"]
    Bus --> Act["Activity Monitor\n(Win32 Foreground/Idle)"]
    Bus --> Scr["Screen Intelligence\n(MSS + PrivacyFilter + OCR)"]
    Bus --> AI["Local AI Engine\n(Ollama + Memory Retrieval)"]
    Bus --> Goals["Goal Execution Engine\n(DAG Tasks + Checkpoints)"]
    Bus --> Rep["Daily Reports & Gmail OAuth 2.0\n(HTML/PDF/JSON + Offline Queue)"]
    AI --> DB[("SQLite + Vector Store")]
    Goals --> DB
    Act --> DB
    Rep --> DB
    Sec["Security & Permissions\n(Allowlists • Keyring • Sandbox)"] -.-> Goals
    Sec -.-> Rep
    Sec -.-> Scr
```

---

## Setup & Manual Launch (Windows PowerShell)

```powershell
cd D:\Projects\VORTEX
uv venv .venv --python 3.11
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe scripts\preflight_check.py
.\.venv\Scripts\python.exe -m app.main
```

> **Tip:** To launch VORTEX **without** keeping a terminal or VS Code window open, use `pythonw.exe`:
> ```powershell
> D:\Projects\VORTEX\.venv\Scripts\pythonw.exe -m app.main
> ```

---

## Windows Auto-Start on PC Boot (Shortcut Setup)

Run VORTEX automatically every time you sign into Windows — **no VS Code or terminal window required**.

### Option 1: One-Command PowerShell Setup (Recommended)

Open PowerShell and run:

```powershell
$ws = New-Object -ComObject WScript.Shell
$startup = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\VORTEX.lnk"
$s = $ws.CreateShortcut($startup)
$s.TargetPath = "D:\Projects\VORTEX\.venv\Scripts\pythonw.exe"
$s.Arguments = "-m app.main"
$s.WorkingDirectory = "D:\Projects\VORTEX"
$s.Description = "VORTEX Personal AI Desktop Companion"
$s.Save()
```

*(Optional)* To also add a **Desktop shortcut**, replace `$startup` with `Join-Path ([Environment]::GetFolderPath("Desktop")) "VORTEX.lnk"`.

### Option 2: Manual GUI Setup (`shell:startup`)

1. Press `Win + R`, type `shell:startup`, and press **Enter**.
2. Right-click inside the folder → **New → Shortcut**.
3. Paste this target:
   ```text
   "D:\Projects\VORTEX\.venv\Scripts\pythonw.exe" -m app.main
   ```
4. Click **Next**, name it `VORTEX`, and click **Finish**.
5. Right-click the new `VORTEX` shortcut → **Properties** → set **Start in** to:
   ```text
   D:\Projects\VORTEX
   ```
6. Click **OK**.

### Disable Auto-Start Anytime
- Open **Task Manager → Startup apps** and **Disable** `VORTEX`, **or**
- Open `Win + R` → `shell:startup` and delete `VORTEX.lnk`.

---

<details>
<summary><b>Linter, Tests & Windows Packaging Commands</b></summary>

```powershell
cd D:\Projects\VORTEX
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe scripts\backup_db.py --label pre_release
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Clean
```

</details>

<details>
<summary><b>Complete Documentation Suite</b></summary>

- [Product Requirements Document (PRD)](docs/PRD.md)
- [Technical Architecture](docs/ARCHITECTURE.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [Security Architecture](docs/SECURITY.md)
- [Privacy Policy](docs/PRIVACY_POLICY.md)
- [Installation & Troubleshooting Guide](docs/INSTALLATION.md)
- [User Guide](docs/USER_GUIDE.md)
- [Development Roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Testing & Verification Report](docs/TESTING_REPORT.md)
- [Development Status](DEVELOPMENT_STATUS.md)
- [Changelog](CHANGELOG.md)

</details>

---

## Attribution, License & Ownership

**Created & Copyright © 2026 [Dhruv Shukla](NOTICE).**

VORTEX is shared **free for personal and educational use** under the [VORTEX Source-Available Attribution & Non-Commercial License](LICENSE) and [NOTICE](NOTICE):

- **Mandatory Attribution:** Anyone using, forking, or sharing this project **must credit `Dhruv Shukla`** as the original creator and keep [LICENSE](LICENSE) and [NOTICE](NOTICE) intact.
- **No Rebranding / False Authorship:** Removing author attribution or redistributing VORTEX under another person's or organization's name as an original product is strictly prohibited.
- **No Commercial Resale:** Commercial distribution or paid hosting requires prior written permission from **Dhruv Shukla**.
