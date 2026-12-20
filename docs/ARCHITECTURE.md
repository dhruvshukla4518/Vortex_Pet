# VORTEX 1.0 — Technical Architecture

## 1. Layered Architecture Overview

```mermaid
flowchart TD
    UI["PySide6 Desktop UI + Floating CompanionWidget"] --> Bus["Thread-Safe EventBus & QtEventBridge"]
    Bus --> Lifecycle["LifecycleManager (STOPPED/PAUSED/RUNNING + 6 Modes)"]
    Bus --> Resource["ResourceManager (psutil + NVML + Battery + Thermal)"]
    Bus --> Scheduler["SchedulerManager (APScheduler)"]
    Lifecycle --> DB["SQLite (WAL) + SQLAlchemy + Alembic + Online Backup"]
    Security["Security Layer (SecretsManager, PrivacyFilter, Policy/Risk, Audit)"] --> UI
    Security --> Modules["Feature Modules (Activity, Screen, Memory, AI, Goals, Reporting, Automation, Companion, Voice)"]
    Modules --> DB
```

## 2. Host Hardware & Telemetry Design (Audited Baseline)
- **Host**: ASUS TUF Gaming A15 (`FA506NCQ_FA506NCQ`), Windows 11 Build `26300` (64-bit)
- **CPU**: AMD Ryzen 7 170 (8 cores / 16 threads)
- **RAM**: 16 GB physical
- **GPU**: NVIDIA GeForce RTX 3050 Laptop GPU (`4096 MiB` VRAM, NVML temperature + VRAM telemetry)
- **Storage Allocation**: Application, Python 3.11 `.venv`, SQLite DB, and local reports on `D:\Projects\VORTEX`; Ollama model storage on `C:\Users\<user>\.ollama\models`.
- **Thermal Sensor Fallback**: Standard Windows user mode blocks `MSAcpi_ThermalZoneTemperature` (`Access denied`). `ResourceManager` uses reliable NVML GPU temperature + battery + CPU/RAM metrics and explicitly reports CPU thermal sensor status rather than fabricating values.

## 3. Companion Animation Technology Decision
Selected **Hybrid Pre-Rendered 3D Cartoon Assets + PySide6 `QPainter` Compositor** over `QWebEngineView` (Chromium ~300 MB RAM + continuous GPU) and `QtQuick3D` (continuous 3D scene context):
- Assets remain decoupled in `ui/assets/companion/`.
- Uses adaptive FPS (`24 FPS` active -> `6 FPS` idle -> `2 FPS` sleep -> `0 FPS` disabled) and pauses/throttles cleanly in `BATTERY` and `HIGH_TEMP` modes.

## 4. Gmail OAuth 2.0 Security Architecture
- Uses `google-auth-oauthlib` (`InstalledAppFlow`) with PKCE loopback redirect and least-privilege scopes (`gmail.send`, `openid`, `userinfo.email`).
- Passwords are never requested or stored; OAuth tokens live in Windows Credential Manager (`keyring` service `VORTEX_1_0`).
- Local report files (`HTML`/`PDF`/`JSON`) are written and SHA-256 verified before queueing an `email_delivery_queue` record keyed by unique `idempotency_key` to prevent duplicates across retries and offline periods.

## 5. Goal-Based Execution Engine Architecture
- **Goal Understanding & Planner** (`modules/goals/`): Transforms natural language into structured `Goal` -> `GoalMilestone` -> `GoalTask` DAG with topological cycle detection and weighted progress formulas.
- **Execution Modes**: `GUIDED`, `ASSISTED`, `AUTOMATION` gated by `security/permissions.py` and explicit user confirmations.
- **Reliability**: Saves `GoalCheckpoint` records at state transitions for recovery after unexpected shutdowns; prevents duplicate task generation; verifies deliverable criteria before finalizing `ReportRecord` exports (`PDF`, `Markdown`, `JSON`).

## 6. Security-Gated Desktop Automation, Sandbox & Voice (Phase 8)
- **5-Gate Execution Pipeline** (`security/policy.py`, `security/risk_engine.py`, `security/confirmation.py`, `modules/automation/`): Every operation crosses deterministic allowlist/path-traversal validation, risk scoring (`0–100`), single-use action-bound human confirmation tokens (`cfm_*` tied to `session_id`, `task_uid`, `action_uid`, `args_hash`), AST-restricted `python -I` sandbox execution inside `workspace/sandbox/`, independent side-effect verification (`ActionVerifier`), and SQLite-backed LIFO rollback (`RollbackManager`).
- **Optional Local Voice** (`modules/voice/service.py`): Microphone and wake interactions default strictly to `False`, couple with `CompanionState.SPEAKING` during local SAPI speech synthesis, and disable immediately when **STOP VORTEX** (`kill_switch.triggered`) fires.
