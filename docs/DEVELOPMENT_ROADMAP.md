# VORTEX 1.0 — Development Roadmap

## Completed in VORTEX 1.0
- **Phase 0 — Hardware & Legacy Audit**: Audited host ASUS TUF A15 (Ryzen 7 / 16 GB RAM / RTX 3050 4096 MiB), Python 3.11.15 runtime, and `VORTEX_v0_1_starter.zip`.
- **Phase 1 — Foundation**: Modular `app/`, `core/`, `database/` (20 tables via SQLAlchemy 2.0 + Alembic WAL), `security/`, and Midnight/Cyan/Violet 12-section PySide6 UI.
- **Phase 2 — Activity Intelligence**: Zero-keylogging Win32 foreground app & idle tracker, categorizer, project linker, manual classification overrides.
- **Phase 3 — Animated 3D Boy Companion**: Decoupled 7-state RGBA assets + translucent PySide6 floating compositor with adaptive FPS and zero GPU waste.
- **Phase 4 — Screen Intelligence & Cleanup**: Sensitive-window `PrivacyFilter`, MSS + OpenCV + Tesseract OCR (graceful uninstalled detection), temp-only verified `CleanupManager`.
- **Phase 5 — Local AI & Permanent Memory**: Ollama 4 GB VRAM Q4 selector, streaming AI chat, offline fallback, 10-category SQLite + NumPy cosine vector memory with Candidate -> Confirmed promotion.
- **Phase 6 — Goal-Based Execution Engine**: Natural-language planner, Kahn DAG validator, weighted progress tracking, `GUIDED`/`ASSISTED`/`AUTOMATION` modes, checkpoints & shutdown recovery, Goal Dashboard UI, PDF/MD/JSON final reports.
- **Phase 7 — Productivity Analytics, Daily Reports & Gmail OAuth 2.0**: Exact formula auditability, HTML/PDF/JSON generator, Google OAuth 2.0 PKCE (`dhruvdatascience18@gmail.com`), idempotent offline queue, test email verification gate.
- **Phase 8 — Security-Gated Automation & Voice**: 5-gate security pipeline (`PolicyEngine`, `RiskEngine`, single-use `ConfirmationGate`, `ActionVerifier`, LIFO `RollbackManager`), AST-isolated `python.sandbox`, Notification coordinator, optional local voice assistant (mic disabled by default).
- **Phase 9 — E2E Verification, Performance Benchmarks, Packaging & Docs**: Offline E2E suite, real host RSS/CPU/SQLite performance benchmarks, PyInstaller + Inno Setup packaging templates, full 12-document suite.

## Future Roadmap (VORTEX 1.1+)
- **Whisper Audio Transcriber Bundle**: Optional one-click local `faster-whisper` + `sounddevice` integration for continuous spoken push-to-talk audio capture.
- **Rich QtCharts / Interactive Timeline**: Multi-day interactive Gantt zoom across `Goal` milestones and activity sessions.
- **Multi-Monitor Capture Selection**: Per-display target chooser inside Screen Intelligence settings.
- **Pluggable Local Embeddings**: Optional Ollama `nomic-embed-text` dense vectors paired alongside current zero-GPU deterministic hashing embeddings.
