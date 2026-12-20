# VORTEX 1.0 — Automated Testing, Security & Performance Report

**Verification Date:** 2026-12-09  
**Host Under Test:** ASUS TUF Gaming A15 (`FA506NCQ`), Windows 11 Home Single Language (`Build 26300`), AMD Ryzen 7 170 (`8C / 16T`), `15.32 GB` physical RAM, NVIDIA GeForce RTX 3050 Laptop GPU (`4096 MiB` VRAM, NVML active, `44.0 °C`–`46.0 °C` idle), Python `3.11.15` (`.venv`).

---

## 1. Static Analysis & Formatting
- `ruff format --check .`: **133 files already formatted** (Exit Code `0`).
- `ruff check .`: **All checks passed** (`0` warnings/errors).

---

## 2. Automated Test Suite Results (`pytest -v`)
**Result:** **38 passed, 0 failed** in `34.12s` across all categories:

| Suite Category | Test Files Executed | Verified Capabilities |
| :--- | :--- | :--- |
| **Unit Tests (12)** | `test_config_and_logging.py`, `test_resource_manager.py`, `test_activity_categorizer.py`, `test_companion_controller.py`, `test_cleanup_manager.py`, `test_memory_engine.py`, `test_goal_planner.py`, `test_productivity_analytics.py`, `test_voice_service.py` | Settings & regex validation, log secret redaction, NVML + battery/thermal hysteresis, activity categorization & project attribution, Companion 7 states & battery/temp FPS throttling, temp-bounded cleanup safety, memory deduplication & candidate blocking, Kahn DAG cycle detection, exact analytics formulas & user overrides, voice mic off-by-default & kill switch |
| **Integration Tests (10)** | `test_database_and_migration.py`, `test_activity_tracker.py`, `test_screen_intelligence.py`, `test_ai_engine.py`, `test_goal_execution.py`, `test_reporting_and_email_queue.py`, `test_sandbox_and_rollback.py`, `test_e2e_vortex_workflow.py` | Alembic initial schema upgrade & WAL online backup/restore, v0.1 `vortex_local.db` snapshot migration, pause/stop/exclusion enforcement, sensitive window skip prior to OCR + verified screenshot deletion, Ollama 4 GB VRAM selection & thermal pause + prompt isolation, Goal weighted progress + shutdown recovery + PDF/MD/JSON final reports, local-first report saving + offline Gmail retry queue + idempotent duplicate suppression + test email gate, AST-isolated `python.sandbox` + LIFO rollback, full offline E2E workflow |
| **Security Tests (6)** | `test_security_baseline.py`, `test_automation_security_gates.py` | Encrypted vault storage, `PrivacyFilter`, secret redaction in audit log, permanent block of unrestricted `shell.exec`, `..`/secrets/`C:\Windows\System32` traversal blocks, `__policy_override__` & OCR-origin injection blocks, confirmation anti-tamper & anti-replay single-use enforcement, AST sandbox breakout rejection |
| **UI Tests (`pytest-qt` offscreen) (4)** | `test_main_window.py`, `test_companion_widget.py`, `test_goals_dashboard.py`, `test_phase7_and_8_pages.py` | 12-page navigation, Start/Pause/Stop & Kill Switch transitions, default `dhruvdatascience18@gmail.com` in Settings, Companion resize/hide/click-open, Goal Dashboard UI flow, Productivity Analytics formula rendering, Daily Reports preview table, Automation mic opt-in & kill-switch disable |
| **Performance Tests (2)** | `test_companion_overhead.py`, `test_idle_and_db_perf.py` | 30-frame Companion repaint budget (`< 45 ms/frame` & `< 60 MB` delta), startup latency, idle CPU/RAM, and SQLite 100-record throughput |

---

## 3. Real Host Measurements (`scripts/preflight_check.py` & Performance Benchmarks)
Executed directly on the ASUS TUF A15 host (not mocked telemetry):
- **Bootstrap + Alembic Init Time:** `0.540s` (subsequent warm fixture run) / `1.023s` (first cold process run)
- **Idle CPU Utilization (`STOPPED` state):** `0.0%`
- **Process RSS Delta across Full Bootstrap + Idle + DB Batch:** `+1.1 MiB` (after module warmup; `+45.1 MiB` cold import delta)
- **SQLite Batch Write + Read (`100` activity session records):** `0.139s`
- **NVML Telemetry (`RTX 3050`):** `4096 MiB` VRAM, `44.0 °C`–`46.0 °C` GPU temp; Windows CPU WMI thermal correctly detected as restricted (`Access denied` under standard user permissions) and explicitly reported without fabrication.

---

## 4. External Runtime Boundaries & Unverified Live Flows
Per VORTEX honesty and security rules, live integration is reported accurately below:
1. **Gmail Live OAuth 2.0 & Real Email Delivery (`dhruvdatascience18@gmail.com`)**: Default recipient is preconfigured and tested end-to-end with mock OAuth credentials/senders in pytest (offline retry queue, duplicate suppression, credential wipe on disconnect, and Send Test Email verification gate). Live interactive Google OAuth consent and real email delivery **remain pending** because no user Google Cloud Desktop `client_secret.json` exists yet on disk (`Gmail OAuth Status: NOT CONFIGURED`).
2. **Tesseract OCR Live Extraction**: Cleanly skipped with clear diagnostic notice when absent (`tesseract.exe` is not currently installed on host); OCR preprocessing, sensitive-window skip, redaction, and temp cleanup are verified via mocked OCR callbacks.
3. **Ollama Live Model Streaming**: Daemon currently offline (`[WinError 10061]`) with `0` models pulled; 4 GB VRAM selection, thermal throttling, prompt isolation, and offline fallback are verified without silently pulling models.
