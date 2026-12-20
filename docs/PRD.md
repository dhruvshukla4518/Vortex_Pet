# VORTEX 1.0 — Product Requirements Document (PRD)

**Status:** VORTEX 1.0 Implemented & Verified (Phases 0–9 Complete; Live OAuth & Optional Runtimes Tracked in `DEVELOPMENT_STATUS.md`)  
**Target OS:** Windows 10 / Windows 11  
**Primary Language / UI:** Python 3.11 + PySide6  
**Target Hardware Profile:** ASUS TUF Gaming A15 (AMD Ryzen 7 170, 16 GB RAM, NVIDIA RTX 3050 Laptop GPU 4096 MiB VRAM)

---

## 1. Core Vision & Philosophy
VORTEX is a local-first, privacy-first, offline-capable Personal AI Desktop Companion built around:
> **"Observe. Understand. Remember. Analyse. Assist."**

VORTEX operates manually on startup, never runs hidden monitoring, never logs keystrokes or passwords, and never grants an AI model unrestricted OS or filesystem access.

## 2. Core System Modules
- **Module A — Desktop Interface**: 12-section native PySide6 dashboard (`Overview`, `AI Assistant`, `Activity Monitor`, `Screen Intelligence`, `Personal Memory`, `Projects / Goals`, `Productivity Analytics`, `Daily Reports`, `Automation`, `System Health`, `Settings`, `Privacy Centre`) in Midnight Black (`#060913`), Electric Cyan (`#00E5FF`), and Violet (`#8B5CF6`).
- **Module B — Activity Monitor**: Foreground window tracking, idle detection, session duration, app switching, project attribution, manual category correction, and editable exclusions. Zero keylogging.
- **Module C — Screen Intelligence**: User-controlled capture (`mss`, Pillow, OpenCV, Tesseract OCR, optional local VLM), automatic exclusion of sensitive apps/passwords/banking, no default continuous video, temporary-only screenshots.
- **Module D — Permanent AI Memory**: SQLite + local vector search across 10 categories with strict **Candidate -> Confirmed** validation before promoting uncertain inferences.
- **Module E — Local AI Engine**: Local-first Ollama integration sized dynamically to detected VRAM/RAM/storage (no silent downloads), optional opt-in cloud fallback.
- **Module F — Productivity Intelligence**: Transparent daily/weekly metrics exposing exact formulas and supporting user corrections.
- **Module G — Daily Report Generator & Gmail OAuth 2.0**: Scheduled HTML/PDF/JSON local reports + optional official Google OAuth 2.0 delivery (`gmail.send` scope, Windows Credential Manager token storage, default recipient `dhruvdatascience18@gmail.com`, offline queue, idempotent duplicate prevention, test email verification gate).
- **Module H — Automatic Temporary Data Cleanup**: Verified lifecycle ensuring temporary screenshots/OCR artifacts are purged only after processing & report verification without ever touching permanent memory, projects, or reports.
- **Module I — System Resource Manager**: CPU, RAM, NVIDIA GPU/VRAM/Temp (NVML), disk, battery, and 6 operating modes (`IDLE`, `ACTIVE`, `ANALYSIS`, `NIGHT`, `BATTERY`, `HIGH_TEMP`).
- **Module J — Controlled Desktop Automation**: Deterministic Security Engine (5 permission levels, independent risk score, action-bound confirmation, prompt-injection isolation, sandboxed code execution, independent verification, LIFO rollback).
- **Module K — Optional Voice Assistant**: Local STT/TTS, push-to-talk / opt-in wake activation, barge-in, mic kill switch.
- **Module L — Hybrid Connectivity**: Full offline capability; internet used solely for optional online services.

## 3. Feature Enhancements (Integrated 2026-12-08)
### 3.1 Animated 3D Boy-Style AI Companion
- Floating, transparent, always-on-top, draggable, resizable 3D cartoon boy character with subtle blue/cyan glowing accents and separate asset directory (`ui/assets/companion/`).
- Required animations: `Idle`, `Thinking`, `Working`, `Happy`, `Sleeping`, `Speaking`, `Alert`.
- Lightweight PySide6 layered compositor (~0% dedicated GPU load, adaptive frame rate, full disable toggles).
- Click character to focus/open the VORTEX assistant interface; minimize/hide/show controls.

### 3.2 Gmail Daily Report Configuration & Dashboard Status
- Settings section with default recipient `dhruvdatascience18@gmail.com` (editable), official Google OAuth 2.0 authorization & disconnect, connection status badge, Send Test Email button, delivery schedule/preferences, and delivery error logs.
- Dashboard cards for Companion Status, Email Connection Status, Last Report Delivery Status, and Next Scheduled Report.
- Email configuration is marked verified only after OAuth authorization and test email delivery succeed.

### 3.3 Goal-Based Execution Engine
- Natural-language goal intake -> goal understanding (outcome, assumptions, essential clarifications, achievability, resources, milestones, weighted tasks, completion criteria).
- Execution Modes: `GUIDED`, `ASSISTED`, `AUTOMATION` (explicit confirmation required for destructive, financial, account-sensitive, or externally visible actions).
- Continuous weighted-task progress tracking, dependency validation, adaptive replanning with change explanation (never altering main goal/deadline silently), checkpoints & shutdown recovery, verification before completion, Goal Dashboard (Add Goal, Active/Completed Goals, Progress Cards, Milestone Timeline, Task Board, Calendar View, Goal History, Final Reports), and PDF/Markdown/JSON export + optional Gmail delivery.
