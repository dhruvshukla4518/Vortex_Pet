# VORTEX 1.0 — Real-World End-to-End Acceptance Report

**Audit Date:** 2026-12-09  
**Target Machine:** ASUS TUF Gaming A15 (`FA506NCQ`), AMD Ryzen 7 170 (`8C / 16T`), `15.32 GB` RAM, NVIDIA GeForce RTX 3050 Laptop GPU (`4096 MiB` VRAM), Windows 11 Home Single Language (`Build 26300`), Python `3.11.15` (`.venv`).

---

## Executive Acceptance Matrix

| Category | Capability | Status | Measured Evidence & Real Host Result |
| :--- | :--- | :--- | :--- |
| **1. Desktop App** | Actual Windows entry point (`python -m app.main`) launch & `WM_CLOSE` shutdown | **PASS** | Main Window (`1254×838`, `HWND=526426`) appeared in `7.37s` on real Windows Qt QPA (`windows`); exited cleanly (`rc=0`). |
| | Complete 12-page UI navigation | **PASS** | All 12 pages (`Overview`, `AI Assistant`, `Activity Monitor`, `Screen Intelligence`, `Personal Memory`, `Projects`, `Productivity Analytics`, `Daily Reports`, `Automation`, `System Health`, `Settings`, `Privacy Centre`) rendered natively. |
| | Start / Pause / Stop / `STOP VORTEX` controls | **PASS** | Explicit state transitions verified; `STOP VORTEX` triggers immediate emergency stop and disables monitoring + mic. |
| | Manual startup (no secret auto-start) | **PASS** | Checked `HKCU:\Software\Microsoft\Windows\CurrentVersion\Run`: zero VORTEX keys; boots strictly `STOPPED`. |
| | Floating 3D Boy Companion & all 7 animation states | **PASS** | Translucent always-on-top window visible (`188×214`); all 7 RGBA sprites (`Idle`, `Thinking`, `Working`, `Happy`, `Sleeping`, `Speaking`, `Alert`) verified; native repaint `3.45–4.20 ms/frame`. |
| | Companion drag, resize, minimize pill, hide/restore & click-to-open | **PASS** | Drag `(1319,573)->(1379,618)`, resize `248->188px`, pill `74×74`, hide/restore, and click-to-open Assistant verified live. |
| **2. AI Engine** | Ollama detection & existing model inventory (`qwen3.5:2b`) | **PASS** | Headless `ollama serve` (`0.40.21`) discovered existing `qwen3.5:2b` (`1.9B`, `Q8_0`, `2.5 GB`) with zero unauthorized downloads. |
| | Real local GPU inference & persistent memory citation | **PASS** | `AIEngineService` responded with real output (`VORTEX runs on an ASUS TUF A15 with an RTX 3050 4GB GPU.`, `cited=[1]`); cold load `69.83s`, warm `89.28s` (`qwen3.5:2b` thinking chain); read timeout raised to `150s` to handle cold loads reliably. |
| | Offline AI chat & persistent memory fallback | **PASS** | Verified graceful offline fallback citing stored confirmed memories cleanly when Ollama port unreachable (`WinError 10061`). |
| | Compact non-thinking Q4 model (`qwen2.5:3b`) | **PENDING** | Recommended (`~1.9 GB Q4_K_M`) for faster daily replies vs existing `qwen3.5:2b` (`Q8_0` thinking model); NOT pulled without explicit permission. |
| **3. Screen Intelligence** | Disabled by default (`screen_monitoring_enabled = False`) | **PASS** | Verified `False` on fresh bootstrap & UI defaults. |
| | Live desktop capture + OpenCV prep + temporary PNG cleanup | **PASS** | Hybrid GPU Windows 11 blocked GDI `BitBlt`, triggering the new thread-safe Qt `QScreen.grabWindow(0)` fallback (`1920×1080`), writing & purging temp PNGs (`temp_leftover=0`). |
| | Sensitive-window pre-capture exclusion | **PASS** | `1Password.exe` / password titles returned `SKIPPED_SENSITIVE` before capture; mocked OCR test suite also passed (`MOCKED`). |
| | Real live Tesseract OCR text extraction | **PENDING** | `locate_tesseract_binary()` cleanly reported `NOT INSTALLED`; install UB-Mannheim Tesseract (`tesseract.exe`) to enable live text recognition. OCR extraction tests passed using mocks (`MOCKED`). |
| **4. Gmail Integration** | Default recipient `dhruvdatascience18@gmail.com` configured | **PASS** | Confirmed in config, SQLite `user_settings`, and Settings UI. |
| | Local-first HTML/PDF/JSON report saving + offline queue & dedup | **PASS** | Live local files written; duplicate enqueue suppressed (`q1.id == q2.id`); queue persists cleanly when unconfigured/offline. |
| | End-to-end OAuth & retry test suite (`mock_sender`) | **MOCKED** | Verified token wipe on disconnect, offline retry backoff, dedup, and test-email verification gate with simulated credentials/sender. |
| | Live Google Cloud Desktop OAuth & real test email send | **PENDING** | Requires your Google Cloud Desktop `client_secret.json`, interactive consent login, and clicking **Send Test Email** (`Status = NOT CONFIGURED`). |
| **5. Goal Engine** | Harmless demo goal planning, weighted progress, checkpoints, final PDF/MD/JSON | **PASS** | Created `"Review Python fundamentals and organize notes within 3 days"`, completed tasks, tested shutdown checkpoint recovery (`recovered=1`), verified criteria, and exported final PDF/MD/JSON bundle. |
| **6. Performance** | Measured real host resource footprint | **PASS** | Idle desktop (`python -m app.main`): `0.12%` CPU, `270.4 MB` RSS RAM, `0.0%` GPU util, `414 MiB` VRAM, `40 °C`. Live `qwen3.5:2b` inference: `+2504 MiB` VRAM (`2918 MiB` total), `43.0%` GPU util, `51 °C` (no overheating). Disk total: `1,072.83 MB` (`3.06 MB` app/assets + `1,069.76 MB` `.venv`). |
| **7. Failures** | Unresolved critical failures in core software | **NONE** | `FAILED = 0`. Two live-host bugs discovered during acceptance (`BitBlt` hybrid-GPU fail -> Qt fallback; `60s` Ollama cold-load timeout -> `150s` read timeout) were fixed cleanly and re-verified. |
