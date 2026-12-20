# VORTEX 1.0 — User Guide

Welcome to **VORTEX**, your local-first AI Desktop Companion designed around the core loop:
> *"Observe. Understand. Remember. Analyse. Assist."*

---

## 1. Persistent Top Monitoring Bar & Kill Switch
At the top of the window, VORTEX always displays transparent monitoring status:
- **VORTEX Core Indicator**: Visualizes current state (`STOPPED`, `PAUSED`, `RUNNING`).
- **Start / Pause / Stop**: Monitoring always boots `STOPPED`. Nothing runs until you click **Start**.
- **Companion Toggle**: Hide or show the floating animated 3D Boy Companion (`CompanionWidget`).
- **STOP VORTEX (Emergency Kill Switch)**: Immediately halts Activity Monitor, Screen Intelligence, AI/background inference, and Voice Microphone access cleanly.

## 2. Animated 3D Boy Companion
- Appears as a transparent, draggable, always-on-top desktop companion with 7 expressive states: `Idle`, `Thinking`, `Working`, `Happy`, `Sleeping`, `Speaking`, `Alert`.
- **Click the character**: Brings the VORTEX desktop window forward and opens **AI Assistant**.
- **Hover / Buttons**: Resize slider (in Settings), hide/minimize to pill, and automatic battery/`HIGH_TEMP` FPS throttling (`24 -> 6 -> 2 -> 0 FPS`).

## 3. Navigation Sections (12 Modules)
1. **Overview**: Live metrics, active activity & project summary, Animated Companion Status card, Gmail Connection Status, Last Report Delivery Status, and Next Scheduled Report schedule.
2. **AI Assistant**: Chat with local Ollama models (dynamically sized for RTX 3050 4 GB VRAM) augmented with verified Permanent Memory citations; works offline via memory search when Ollama is offline.
3. **Activity Monitor**: Inspect foreground app durations, active vs. idle seconds, switch counts, project links, and manually reclassify inaccurate categories.
4. **Screen Intelligence**: Disabled by default. Enable or trigger **Capture Now** to extract redacted OCR summaries while sensitive apps (password managers, banks, private browsers) skip automatically and screenshots auto-delete immediately.
5. **Personal Memory**: Browse 10 categories (`personal_goal`, `project`, `learning_progress`, etc.), search semantically offline, and confirm or delete unverified AI/OCR candidate memories.
6. **Projects (Goal Execution Engine)**:
   - Enter any natural-language goal (e.g., *"Complete my Python project within 5 days"* or *"Learn SQL and practice daily"*).
   - Inspect generated assumptions, milestones, weighted tasks, DAG dependencies, and completion criteria.
   - Switch between `GUIDED`, `ASSISTED`, and `AUTOMATION` modes, complete tasks with evidence, inspect adaptive schedule change logs, verify deliverables, and export Final Reports (`PDF`, `Markdown`, `JSON`).
7. **Productivity Analytics**: Review Focus Ratio, Productive vs. Active Time, Context Switching Rate, and Task Completion alongside the **exact mathematical formula** for every number, plus editable daily insights.
8. **Daily Reports**: Generate HTML/PDF/JSON daily reports locally at any time or automatically at `21:30`, preview Markdown/JSON summaries, and flush queued offline emails safely without duplicates.
9. **Automation**: Execute allowlisted desktop tasks (`reminder.create`, `folder.open_allowlisted`, `app.launch_allowlisted`, `window.arrange`, AST-isolated `python.sandbox`), review Confirmation prompts, undo via **Rollback Last Action (LIFO)**, and use optional Voice controls.
10. **System Health**: Monitor real Ryzen 7 CPU, 16 GB RAM, RTX 3050 VRAM/Temperature, disk headroom, battery mode, and operating mode transitions (`IDLE`, `ACTIVE`, `ANALYSIS`, `NIGHT`, `BATTERY`, `HIGH_TEMP`).
11. **Settings -> Email Configuration (Gmail)**: Defaults Recipient Gmail Address to `dhruvdatascience18@gmail.com`. Provides **Browse JSON...** (validates Google Desktop OAuth `client_secret.json` locally), **Authorize Gmail (OAuth 2.0)**, live **Connection Status** (`NOT CONFIGURED` / `NEEDS AUTHORIZATION` / `AUTHORIZED (SEND TEST EMAIL PENDING)` / `REAUTHORIZATION REQUIRED` / `VERIFIED & READY`), **Authorized Account** display, **Send Test Email**, **Disconnect Account**, and the Report Delivery Status & Error Log table. Also configures general thresholds, AI Companion toggles, and DB backups.
12. **Privacy Centre**: Manage excluded applications/titles, inspect security audit logs, clean temporary screen files manually, and trigger online SQLite database backups.
