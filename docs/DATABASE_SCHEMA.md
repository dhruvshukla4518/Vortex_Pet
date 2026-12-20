# VORTEX 1.0 — Database Schema (`data/vortex.db`)

Engine: **SQLite 3** (`PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`) managed by **SQLAlchemy 2.0** and **Alembic** (`database/migrations/versions/0e3d32037764_initial_schema.py`).

## Tables

| Table | Purpose | Key Indexes / Constraints |
| :--- | :--- | :--- |
| `user_settings` | Typed JSON settings (AI mode, recipient `dhruvdatascience18@gmail.com`, companion, privacy exclusions) | PK `key`, `ix_user_settings_category` |
| `hardware_snapshots` | Local CPU, RAM, RTX 3050 GPU/VRAM/Temp, disk, battery, mode history | `ix_hardware_snapshots_timestamp` |
| `projects` & `project_milestones` | Long-term projects and milestone tracking | `projects.name` UNIQUE, `ix_projects_status` |
| `activity_sessions` & `app_usage_daily` | Foreground process, sanitized window title, category, user corrections, daily aggregates | `uq_app_usage_day(usage_date, process_name, category)` |
| `memories` & `memory_links` | Persistent memory entries (`confirmed` flag gates Candidate -> Semantic promotion) + vector blobs + links | `ix_memories_type_confirmed`, `ix_memories_content_hash` |
| `goals`, `goal_milestones`, `goal_tasks`, `goal_checkpoints` | Goal-Based Execution Engine plans, weighted tasks, DAG dependencies, expected/actual evidence, shutdown recovery checkpoints | `goals.goal_uid` UNIQUE, `goal_tasks.task_uid` UNIQUE, `ix_goal_tasks_goal_status` |
| `daily_insights` | Daily productivity analysis metrics + explicit calculation formulas + user override flag | `insight_date` UNIQUE |
| `reports` | Local HTML, PDF, JSON, and Markdown reports + SHA-256 checksums | `ix_reports_report_date`, `ix_reports_goal_uid` |
| `email_delivery_queue` | Offline-resilient Gmail delivery queue with retry tracking & error logs | `uq_email_idempotency(idempotency_key)` UNIQUE |
| `automation_actions` & `rollback_records` | Auditable tool executions, permission/risk decisions, confirmation flags, LIFO undo payloads | `action_uid` UNIQUE |
| `cleanup_logs` | Verified-cycle temporary data purge history and bytes reclaimed | `ix_cleanup_logs_cycle_id` |
| `conversations` & `messages` | Local AI chat sessions and message history with cited memory IDs | `session_uid` UNIQUE |

## Backup & Legacy Migration
- Online backups use `sqlite3.Connection.backup()` followed by `PRAGMA integrity_check`.
- If a legacy VORTEX v0.1 `vortex_local.db` (`system_snapshots`) is provided at startup, snapshots are imported idempotently into `hardware_snapshots`.
