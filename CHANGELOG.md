# Changelog

All notable changes to **VORTEX** are documented here.

## [1.1.0] - 2026-12-10 (Neural Command Deck UI/UX Redesign)
### Added / Changed
- Adopted **Neural Command Deck** design tokens (`#090D16` background, `#151C29` surface, `#35D9F5` cyan accent, `#9875FF` violet accent, `#E8EDF5`/`#8995A8` typography with `"Inter", "Space Grotesk", "Segoe UI Variable", "Segoe UI"` system stack) in [tokens.py](file:///d:/Projects/VORTEX/ui/themes/tokens.py) and procedural monochrome vector glyphs in [icons.py](file:///d:/Projects/VORTEX/ui/themes/icons.py).
- Upgraded `VortexCoreWidget` ([vortex_core.py](file:///d:/Projects/VORTEX/ui/components/vortex_core.py)) with distinct `IDLE`, `LISTENING`, `THINKING`, `SPEAKING`, and `ERROR` states wired strictly to genuine `EventBus` runtime signals (`ai.thinking`, `ai.speaking`, `voice.status`, `diagnostic.alert`, `kill_switch.triggered`, `mode.changed`) with full `reduced_motion` support.
- Built collapsible `NavigationRail` ([nav_rail.py](file:///d:/Projects/VORTEX/ui/components/nav_rail.py), defaulting to `216px` expanded with persisted user state), `Ctrl+K` `CommandPaletteDialog` ([command_palette.py](file:///d:/Projects/VORTEX/ui/components/command_palette.py)) with explicit confirmations on emergency/destructive actions, `ThinSparklineWidget` & `ActivityTimelineWidget` ([telemetry_charts.py](file:///d:/Projects/VORTEX/ui/components/telemetry_charts.py)), and translucent `GlassPanel`/`StatusRowWidget` containers ([panels.py](file:///d:/Projects/VORTEX/ui/components/panels.py)).
- Redesigned [overview_page.py](file:///d:/Projects/VORTEX/ui/pages/overview_page.py), [main_window.py](file:///d:/Projects/VORTEX/ui/main_window.py), and all 11 workspace panels cleanly using dynamically detected host hardware profile values (removing hardcoded hardware labels) and honest Gmail queue/delivery status formatting.

## [1.0.1] - 2026-12-09 (Gmail OAuth 2.0 Hardening & Zero-Cost Setup Documentation)
### Added / Changed
- Added strict local Desktop App `'installed'` JSON validation (`GmailOAuthManager.validate_client_secrets_file`) rejecting mismatched `'web'` client credentials with clear setup guidance, wired into **Settings -> Email Configuration** (`Browse JSON...` and `Save Email Settings`).
- Hardened `GmailOAuthManager.load_credentials()` to detect corrupt/revoked (`invalid_grant`) tokens cleanly, wipe dead tokens, audit secret-redacted events, and transition status to `REAUTHORIZATION_REQUIRED` while preserving offline refresh-token retry capability on transient network errors.
- Added `TEST_EMAIL_SENT` / `TEST_EMAIL_FAILED` secret-redacted audit events and empty message ID rejection in `EmailDeliveryService.send_test_email()`.
- Extended `app/logging_setup.py` redaction patterns for JSON `"token"`, `"id_token"`, `"client_secret"`, and Google `1//...` refresh tokens; added `prefer_keyring` fixture isolation in `bootstrap_application()` + `conftest.py` so tests never pollute Windows Credential Manager.
- Updated `docs/INSTALLATION.md`, `docs/USER_GUIDE.md`, `docs/SECURITY.md`, and `docs/PRIVACY_POLICY.md` with the zero-cost Google Cloud / Google Auth Platform setup workflow.

## [1.0.0] - 2026-12-09 (Phases 2–9 — Full VORTEX 1.0 Release)
### Added
- **Phase 2 (Activity Intelligence)**: Zero-keylogging Win32 foreground window & idle duration tracker, deterministic categorizer, project linker, manual classification corrections, and `ActivityMonitorPage`.
- **Phase 3 (Animated 3D Boy Companion)**: Decoupled 7-state RGBA mascot sprites (`ui/assets/companion/`), `CompanionController` (inactivity sleep, thermal/battery FPS scaling), and translucent draggable/resizable `CompanionWidget`.
- **Phase 4 (Screen Intelligence & Cleanup)**: User-controlled screen capture (`mss`, OpenCV contrast prep, Tesseract OCR wrapper), pre-capture sensitive window exclusion, secret redaction, and temp-only verified `CleanupManager`.
- **Phase 5 (Local AI & Permanent Memory)**: Hardware-aware Ollama client (4 GB RTX 3050 VRAM Q4 sizing, loopback `trust_env=False`, streaming chat, thermal pause), 10-category SQLite + NumPy vector memory with `Candidate -> Confirmed` promotion, `AIAssistantPage`, and `PersonalMemoryPage`.
- **Phase 6 (Goal-Based Execution Engine)**: Natural-language goal planner, Kahn DAG validation, `GUIDED`/`ASSISTED`/`AUTOMATION` modes, `GoalCheckpoint` shutdown recovery, `GoalReportGenerator` (`PDF`, `Markdown`, `JSON`), and `GoalsDashboardPage`.
- **Phase 7 (Productivity Analytics, Daily Reports & Gmail OAuth 2.0)**: Transparent formula engine (`ProductivityAnalyticsService`), HTML/PDF/JSON `DailyReportGenerator`, `GmailOAuthManager` + idempotent offline `EmailDeliveryService` defaulted to `dhruvdatascience18@gmail.com`, `ProductivityAnalyticsPage`, and `DailyReportsPage`.
- **Phase 8 (Security Automation, Sandbox, Rollback & Optional Voice)**: `SecurityPolicyEngine`, `RiskEngine`, single-use `ConfirmationGate`, AST `PythonSandboxExecutor`, `ActionVerifier`, LIFO `RollbackManager`, `NotificationService`, privacy-gated `VoiceAssistantService` (mic off by default), and `AutomationPage`.
- **Phase 9 (E2E Verification, Performance Benchmarks, Packaging & Docs)**: Complete offline E2E test suite, host startup/CPU/RSS/SQLite benchmark suite, `scripts/preflight_check.py`, `scripts/backup_db.py`, `scripts/build_windows.ps1`, `scripts/vortex_installer.iss`, and full documentation suite (`SECURITY.md`, `PRIVACY_POLICY.md`, `INSTALLATION.md`, `USER_GUIDE.md`, `DEVELOPMENT_ROADMAP.md`, `TESTING_REPORT.md`).

## [0.2.0] - 2026-12-08 (Phase 1 — Foundation & Docs Baseline)
### Added
- Created modular Python 3.11 + PySide6 architecture at `d:\Projects\VORTEX` with isolated `.venv`, SQLAlchemy 2.0 + Alembic WAL database (20 tables), NVML/psutil `ResourceManager`, security baseline, and Midnight/Cyan/Violet 12-page UI shell.
