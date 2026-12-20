"""Application dependency container and deterministic startup/shutdown sequence."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from app.config import VortexSettings
from app.logging_setup import configure_logging
from cleanup.manager import CleanupManager
from core.event_bus import EventBus
from core.lifecycle import LifecycleManager
from core.resource_manager import ResourceManager
from core.scheduler import SchedulerManager
from database.engine import DatabaseManager
from database.repositories.activity_repo import ActivityRepository
from database.repositories.settings_repo import HardwareRepository, SettingsRepository
from modules.activity.tracker import ActivityTrackerService
from modules.ai_engine.ollama_client import OllamaClient
from modules.ai_engine.service import AIEngineService
from modules.automation.rollback import RollbackManager
from modules.automation.service import DesktopAutomationService
from modules.automation.verifier import ActionVerifier
from modules.companion.controller import CompanionController
from modules.goals.engine import GoalExecutionEngine
from modules.goals.reporter import GoalReportGenerator
from modules.memory.service import MemoryService
from modules.notifications.service import NotificationService
from modules.productivity.service import ProductivityAnalyticsService
from modules.reporting.email_queue import EmailDeliveryService
from modules.reporting.generator import DailyReportGenerator
from modules.reporting.gmail_oauth import GmailOAuthManager
from modules.screen_intelligence.service import ScreenIntelligenceService
from modules.voice.service import VoiceAssistantService
from security.audit import SecurityAuditLogger
from security.confirmation import ConfirmationGate
from security.policy import SecurityPolicyEngine
from security.privacy_filter import PrivacyFilter
from security.risk_engine import RiskEngine
from security.secrets_manager import SecretsManager

logger = logging.getLogger("vortex.bootstrap")


@dataclass
class VortexContainer:
    """Central service container owning VORTEX core services and clean teardown."""

    settings: VortexSettings
    event_bus: EventBus
    lifecycle: LifecycleManager
    db: DatabaseManager
    settings_repo: SettingsRepository
    hardware_repo: HardwareRepository
    activity_repo: ActivityRepository
    secrets: SecretsManager
    privacy_filter: PrivacyFilter
    audit: SecurityAuditLogger
    resources: ResourceManager
    activity_tracker: ActivityTrackerService
    companion: CompanionController
    cleanup: CleanupManager
    screen_intel: ScreenIntelligenceService
    memory: MemoryService
    ai_engine: AIEngineService
    goal_engine: GoalExecutionEngine
    goal_reporter: GoalReportGenerator
    analytics: ProductivityAnalyticsService
    report_generator: DailyReportGenerator
    gmail_oauth: GmailOAuthManager
    email_delivery: EmailDeliveryService
    risk_engine: RiskEngine
    policy_engine: SecurityPolicyEngine
    confirmation_gate: ConfirmationGate
    action_verifier: ActionVerifier
    rollback_manager: RollbackManager
    automation: DesktopAutomationService
    notifications: NotificationService
    voice: VoiceAssistantService
    scheduler: SchedulerManager

    def run_daily_report_pipeline(self) -> str:
        """Generate & verify local daily report first, then queue/send via Gmail if enabled."""
        bundle = self.report_generator.generate_daily_report()
        email_enabled = bool(self.settings_repo.get("daily_report_email_enabled", True))
        recipient = str(self.settings_repo.get("report_recipient_email", "")).strip()
        if not email_enabled:
            return f"Local report verified at {bundle.pdf_path}; email delivery disabled."
        if not recipient:
            return f"Local report verified at {bundle.pdf_path}; skipped email (no recipient configured)."

        _, created = self.email_delivery.enqueue_daily_report(
            report_id=bundle.report_id,
            report_date=bundle.report_date,
            recipient=recipient,
            subject=bundle.title,
            body_text=bundle.summary_text,
            attachment_path=bundle.pdf_path,
        )
        if not created:
            return f"Local report verified at {bundle.pdf_path}; duplicate email prevented."
        flush_res = self.email_delivery.flush_queue()
        return f"Local report verified at {bundle.pdf_path}. Email status: {flush_res.message}"

    def schedule_daily_jobs(self) -> None:
        sched_time = str(self.settings_repo.get("daily_report_time", self.settings.daily_report_time))
        self.scheduler.schedule_daily_job("daily_report_job", self.run_daily_report_pipeline, sched_time)
        self.scheduler.add_interval_job("email_queue_flush_job", self.email_delivery.flush_queue, seconds=600)

    def shutdown(self) -> None:
        """Stop background workers, scheduler, and database pool safely."""
        logger.info("Shutting down VORTEX services...")
        self.lifecycle.stop_monitoring()
        self.screen_intel.stop()
        self.activity_tracker.stop()
        self.resources.stop()
        self.scheduler.shutdown()
        self.db.close()
        logger.info("VORTEX shutdown complete")


def bootstrap_application(
    settings: VortexSettings | None = None,
    *,
    start_scheduler: bool = True,
    start_resource_polling: bool = True,
    start_activity_polling: bool = True,
    start_screen_polling: bool = True,
    legacy_v01_db: Path | None = None,
    prefer_keyring: bool = True,
) -> VortexContainer:
    """Initialize configuration, logging, DB migrations, security, and hardware monitors."""
    cfg = settings or VortexSettings()
    cfg.ensure_directories()
    configure_logging(cfg.resolved_logs_dir)

    event_bus = EventBus()
    lifecycle = LifecycleManager(event_bus)

    db = DatabaseManager(cfg.db_path, cfg.backups_dir)
    alembic_ini = cfg.root_dir / "alembic.ini"
    db.initialize(legacy_v01_db_path=legacy_v01_db, alembic_ini_path=alembic_ini)

    settings_repo = SettingsRepository(db)
    settings_repo.seed_defaults(cfg)
    hardware_repo = HardwareRepository(db)
    activity_repo = ActivityRepository(db)

    secrets = SecretsManager(cfg.resolved_secrets_dir, prefer_keyring=prefer_keyring)
    exclusions = settings_repo.get("privacy_exclusions", [])
    privacy_filter = PrivacyFilter(exclusions)
    audit = SecurityAuditLogger(cfg.resolved_logs_dir)

    resources = ResourceManager(cfg, event_bus, lifecycle)
    activity_tracker = ActivityTrackerService(event_bus, lifecycle, activity_repo, privacy_filter)
    companion = CompanionController(
        event_bus,
        settings_repo,
        inactivity_sleep_seconds=cfg.companion_inactivity_sleep_seconds,
    )
    cleanup = CleanupManager(cfg.workspace_temp_dir, db, settings_repo)
    screen_intel = ScreenIntelligenceService(event_bus, lifecycle, db, settings_repo, privacy_filter, cleanup)
    memory = MemoryService(db)
    ollama_client = OllamaClient(cfg.ollama_base_url)
    ai_engine = AIEngineService(event_bus, lifecycle, db, settings_repo, memory, ollama_client, resources.profile)
    goal_engine = GoalExecutionEngine(cfg, event_bus, db, audit)
    goal_engine.recover_interrupted_tasks()
    goal_reporter = GoalReportGenerator(cfg, db, goal_engine)
    analytics = ProductivityAnalyticsService(db, activity_repo)
    report_generator = DailyReportGenerator(cfg, db, activity_repo, analytics, cleanup)
    gmail_oauth = GmailOAuthManager(settings_repo, secrets, audit)
    email_delivery = EmailDeliveryService(event_bus, db, settings_repo, gmail_oauth, audit)
    risk_engine = RiskEngine()
    policy_engine = SecurityPolicyEngine(cfg, risk_engine)
    confirmation_gate = ConfirmationGate(audit)
    action_verifier = ActionVerifier(db)
    rollback_manager = RollbackManager(db, cfg.workspace_sandbox_dir, audit)
    automation = DesktopAutomationService(
        cfg,
        event_bus,
        db,
        settings_repo,
        memory,
        policy_engine,
        confirmation_gate,
        action_verifier,
        rollback_manager,
        audit,
    )
    notifications = NotificationService(event_bus, companion)
    voice = VoiceAssistantService(event_bus, settings_repo, companion, audit)
    event_bus.subscribe("kill_switch.triggered", lambda _e: voice.emergency_disable())
    scheduler = SchedulerManager()

    # Record hardware telemetry snapshots locally ONLY when user explicitly starts monitoring
    def _on_snapshot(event) -> None:
        if lifecycle.is_monitoring:
            snap = resources.latest_snapshot
            if snap is not None:
                try:
                    hardware_repo.record_snapshot(snap)
                except Exception as exc:
                    logger.error("Failed to record hardware snapshot: %s", exc)

    event_bus.subscribe("resource.snapshot", _on_snapshot)

    if start_scheduler:
        scheduler.start()
    if start_resource_polling:
        resources.sample()
        resources.start_background_polling()
    else:
        resources.sample()
    if start_activity_polling:
        activity_tracker.start()
    if start_screen_polling:
        screen_intel.start()

    audit.record(
        "APP_STARTED",
        action="bootstrap",
        status="success",
        details={
            "ai_mode": cfg.ai_mode.value,
            "startup_mode": cfg.startup_mode,
            "monitoring_initial_state": lifecycle.monitoring_state.value,
        },
    )

    container = VortexContainer(
        settings=cfg,
        event_bus=event_bus,
        lifecycle=lifecycle,
        db=db,
        settings_repo=settings_repo,
        hardware_repo=hardware_repo,
        activity_repo=activity_repo,
        secrets=secrets,
        privacy_filter=privacy_filter,
        audit=audit,
        resources=resources,
        activity_tracker=activity_tracker,
        companion=companion,
        cleanup=cleanup,
        screen_intel=screen_intel,
        memory=memory,
        ai_engine=ai_engine,
        goal_engine=goal_engine,
        goal_reporter=goal_reporter,
        analytics=analytics,
        report_generator=report_generator,
        gmail_oauth=gmail_oauth,
        email_delivery=email_delivery,
        risk_engine=risk_engine,
        policy_engine=policy_engine,
        confirmation_gate=confirmation_gate,
        action_verifier=action_verifier,
        rollback_manager=rollback_manager,
        automation=automation,
        notifications=notifications,
        voice=voice,
        scheduler=scheduler,
    )
    if start_scheduler:
        container.schedule_daily_jobs()
    return container
