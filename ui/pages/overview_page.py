"""Overview Neural Command Center surfacing Core orb, sparklines, timeline & ops readiness."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.resource_manager import ResourceSnapshot
from database.models.entities import EmailDeliveryQueue, Goal, GoalTask, MemoryEntry, Project, ReportRecord
from ui.components.panels import GlassPanel, StatusRowWidget
from ui.components.telemetry_charts import ActivityTimelineWidget, ThinSparklineWidget
from ui.components.vortex_core import CoreVisualState, VortexCoreWidget
from ui.pages.base_page import BasePage
from ui.themes.tokens import PALETTE

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer


class OverviewPage(BasePage):
    """Primary Neural Command Deck summarizing Core state, telemetry sparklines, timeline & ops."""

    navigate_requested = Signal(str)
    prompt_submitted = Signal(str)

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(
            "Overview",
            "Observe. Understand. Remember. Analyse. Assist. — Local-first Personal AI Command Center.",
            parent,
            eyebrow="COMMAND CENTER",
        )
        self._container = container
        prof = container.resources.profile

        # 1. Signature Hero Command Stage
        hero = QFrame()
        hero.setObjectName("heroStage")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(20, 16, 20, 16)
        hero_layout.setSpacing(20)

        core_col = QVBoxLayout()
        core_col.setAlignment(Qt.AlignmentFlag.AlignCenter)
        core_col.setSpacing(6)
        self.hero_core = VortexCoreWidget(size=108)
        self.core_state_pill = QLabel("CORE · IDLE")
        self.core_state_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.core_state_pill.setStyleSheet(
            f"background: rgba(53, 217, 245, 0.10); border: 1px solid rgba(53, 217, 245, 0.30); "
            f"border-radius: 9px; padding: 2px 8px; font-size: 10px; font-weight: 700; color: {PALETTE['accent_cyan']};"
        )
        core_col.addWidget(self.hero_core, alignment=Qt.AlignmentFlag.AlignCenter)
        core_col.addWidget(self.core_state_pill, alignment=Qt.AlignmentFlag.AlignCenter)
        hero_layout.addLayout(core_col)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(6)

        self.hero_heading = QLabel("VORTEX Personal AI Command Center")
        self.hero_heading.setStyleSheet(
            f"font-size: 17px; font-weight: 700; color: {PALETTE['text_primary']}; background: transparent;"
        )
        gpu_summary = (
            f"{prof.gpu_name} ({prof.gpu_vram_total_mib} MiB VRAM)"
            if prof.gpu_available
            else "No discrete GPU telemetry"
        )
        self.hero_hw = QLabel(
            f"{prof.os_caption}  ·  {prof.cpu_name}  ·  {prof.ram_total_gb:.1f} GB RAM  ·  {gpu_summary}"
        )
        self.hero_hw.setObjectName("pageSubtitle")
        self.hero_hw.setWordWrap(True)

        self.hero_hint = QLabel(
            "Manual launch active · Monitoring starts stopped · Press Start above or Ctrl+K for Command Palette."
        )
        self.hero_hint.setObjectName("cardCaption")
        self.hero_hint.setWordWrap(True)

        # Contextual quick ask launcher -> navigates cleanly to AI Assistant
        ask_row = QHBoxLayout()
        ask_row.setSpacing(8)
        self.quick_prompt_input = QLineEdit()
        self.quick_prompt_input.setPlaceholderText("Ask VORTEX locally or search confirmed memory...")
        self.quick_prompt_input.returnPressed.connect(self._emit_quick_prompt)
        ask_btn = QPushButton("Ask VORTEX")
        ask_btn.setObjectName("primaryBtn")
        ask_btn.clicked.connect(self._emit_quick_prompt)
        ask_row.addWidget(self.quick_prompt_input, 1)
        ask_row.addWidget(ask_btn)

        hero_text.addWidget(self.hero_heading)
        hero_text.addWidget(self.hero_hw)
        hero_text.addWidget(self.hero_hint)
        hero_text.addLayout(ask_row)
        hero_layout.addLayout(hero_text, 1)
        self.body_layout.addWidget(hero)

        # 2. Live Hardware Telemetry & Thin Sparklines Band (Strictly Genuine Metrics)
        hw_panel = GlassPanel("LIVE SYSTEM TELEMETRY", f"Detected: {prof.cpu_name}")
        hw_metrics_row = QHBoxLayout()
        hw_metrics_row.setSpacing(18)

        self.card_cpu_ram = StatusRowWidget(
            "CPU & Physical Memory",
            "--",
            f"{prof.physical_cores}C/{prof.logical_cores}T · {prof.ram_total_gb:.1f} GB",
        )
        gpu_sub = f"{prof.gpu_name} ({prof.gpu_vram_total_mib} MiB)" if prof.gpu_available else "NVML inactive"
        self.card_gpu = StatusRowWidget("GPU & VRAM Load", "--", gpu_sub)

        hw_metrics_row.addWidget(self.card_cpu_ram, 1)
        hw_metrics_row.addWidget(self.card_gpu, 1)
        hw_panel.main_layout.addLayout(hw_metrics_row)

        spark_row = QHBoxLayout()
        spark_row.setSpacing(14)
        self.cpu_spark = ThinSparklineWidget(
            "CPU Usage %", "%", PALETTE["accent_cyan"], max_samples=36, y_max=100.0
        )
        self.ram_spark = ThinSparklineWidget(
            "Memory Usage %", "%", PALETTE["accent_violet"], max_samples=36, y_max=100.0
        )
        self.gpu_spark = ThinSparklineWidget("GPU Util %", "%", PALETTE["success"], max_samples=36, y_max=100.0)
        spark_row.addWidget(self.cpu_spark, 1)
        spark_row.addWidget(self.ram_spark, 1)
        spark_row.addWidget(self.gpu_spark, 1)
        hw_panel.main_layout.addLayout(spark_row)
        self.body_layout.addWidget(hw_panel)

        # 3. Asymmetric Split Workspace (Focus/Timeline/Goals vs Operational Readiness)
        split_row = QHBoxLayout()
        split_row.setSpacing(14)

        # Left column (~58%)
        left_col = QVBoxLayout()
        left_col.setSpacing(14)

        activity_panel = GlassPanel("ACTIVITY & DAILY FOCUS TIMELINE", "Zero Keylogging")
        self.card_activity = StatusRowWidget(
            "Foreground Activity", "Stopped", "Press Start above to observe windows"
        )
        self.card_productive = StatusRowWidget(
            "Productive Focus Today", "0s", "Programming, Learning, Research, Documentation"
        )
        self.activity_timeline = ActivityTimelineWidget()
        activity_panel.main_layout.addWidget(self.card_activity)
        activity_panel.main_layout.addWidget(self.card_productive)
        activity_panel.main_layout.addWidget(self.activity_timeline)
        left_col.addWidget(activity_panel)

        goals_panel = GlassPanel("ACTIVE GOALS, TASKS & MEMORY INSIGHTS", "Local SQLite")
        self.card_projects = StatusRowWidget(
            "Active Goals & Projects", "0 Goals | 0 Projects", "Plan goals in Projects workspace"
        )
        self.card_tasks = StatusRowWidget("Pending Goal Tasks", "0 Pending", "Verified completion required")
        self.card_learning = StatusRowWidget(
            "Learning Progress", "0 sessions", "Confirmed study & learning milestones"
        )
        self.card_recs = StatusRowWidget(
            "AI Recommendations", "0 Saved", "Review verified entries in Personal Memory"
        )

        self.goal_progress_bar = QProgressBar()
        self.goal_progress_bar.setRange(0, 100)
        self.goal_progress_bar.setValue(0)
        self.goal_progress_bar.setFormat("No active goals selected")
        self.goal_progress_bar.setVisible(False)

        for w in (self.card_projects, self.card_tasks, self.card_learning, self.card_recs, self.goal_progress_bar):
            goals_panel.main_layout.addWidget(w)
        left_col.addWidget(goals_panel)
        left_col.addStretch(1)

        # Right column (~42%)
        right_col = QVBoxLayout()
        right_col.setSpacing(14)

        ops_panel = GlassPanel("OPERATIONAL READINESS · COMPANION & GMAIL", "Verified Status Only")
        self.card_companion = StatusRowWidget("AI Boy Companion", "Ready", "Floating desktop character")
        self.card_email_conn = StatusRowWidget(
            "Gmail OAuth Status",
            "Not Configured",
            f"Recipient: {self._container.settings.default_report_recipient}",
        )
        self.card_last_report = StatusRowWidget(
            "Last Report Delivery",
            "None yet",
            "Local HTML/PDF/JSON saved before delivery attempt",
        )
        self.card_next_report = StatusRowWidget(
            "Daily Report Schedule",
            "Daily @ 21:30",
            "Offline queue active if internet unavailable",
        )
        for w in (self.card_companion, self.card_email_conn, self.card_last_report, self.card_next_report):
            ops_panel.main_layout.addWidget(w)

        quick_nav_row = QHBoxLayout()
        quick_nav_row.setSpacing(8)
        for label, key in (
            ("Email & Companion Settings", "Settings"),
            ("System Health", "System Health"),
            ("Privacy Centre", "Privacy Centre"),
        ):
            btn = QPushButton(label)
            btn.clicked.connect(lambda _checked=False, k=key: self.navigate_requested.emit(k))
            quick_nav_row.addWidget(btn)
        ops_panel.main_layout.addLayout(quick_nav_row)
        right_col.addWidget(ops_panel)
        right_col.addStretch(1)

        split_row.addLayout(left_col, 58)
        split_row.addLayout(right_col, 42)
        self.body_layout.addLayout(split_row)

        self._seed_sparklines_from_history()
        self.finalize()
        self.refresh_state()

    def _emit_quick_prompt(self) -> None:
        text = self.quick_prompt_input.text().strip()
        if not text:
            self.navigate_requested.emit("AI Assistant")
            return
        self.quick_prompt_input.clear()
        self.prompt_submitted.emit(text)

    def _seed_sparklines_from_history(self) -> None:
        rows = self._container.hardware_repo.recent_snapshots(limit=24)
        if not rows:
            return
        ordered = list(reversed(rows))
        self.cpu_spark.set_series([r.cpu_percent for r in ordered])
        self.ram_spark.set_series([r.ram_percent for r in ordered])
        gpu_vals = [float(r.gpu_util_percent) for r in ordered if r.gpu_util_percent is not None]
        if gpu_vals:
            self.gpu_spark.set_series(gpu_vals)

    def set_core_state(self, state: CoreVisualState | str, detail: str = "") -> None:
        self.hero_core.set_core_state(state, detail)
        resolved = self.hero_core.core_state
        color = (
            PALETTE["danger"]
            if resolved == CoreVisualState.ERROR
            else PALETTE["accent_violet"]
            if resolved == CoreVisualState.THINKING
            else PALETTE["success"]
            if resolved == CoreVisualState.SPEAKING
            else PALETTE["accent_cyan"]
        )
        suffix = f" · {detail}" if detail else ""
        self.core_state_pill.setText(f"CORE · {resolved.value}{suffix}")
        self.core_state_pill.setStyleSheet(
            f"background: rgba(21, 28, 41, 0.9); border: 1px solid {color}; "
            f"border-radius: 9px; padding: 2px 8px; font-size: 10px; font-weight: 700; color: {color};"
        )

    def update_snapshot(self, snap: ResourceSnapshot) -> None:
        """Refresh hardware telemetry & thin sparklines strictly from real sampled snapshot."""
        self.card_cpu_ram.set_value(
            f"{snap.cpu_percent:.1f}% CPU  |  {snap.ram_percent:.1f}% RAM",
            f"RAM {snap.ram_used_gb:.1f} / {snap.ram_total_gb:.1f} GB  ·  Disk Free {snap.disk_project_free_gb:.1f} GB",
        )
        self.cpu_spark.push_sample(snap.cpu_percent)
        self.ram_spark.push_sample(snap.ram_percent)

        if snap.gpu_available and snap.gpu_vram_total_mib:
            util_str = f"{snap.gpu_util_percent:.0f}%" if snap.gpu_util_percent is not None else "--"
            temp_str = f"{snap.gpu_temp_c:.0f}°C" if snap.gpu_temp_c is not None else "N/A"
            vram_used = snap.gpu_vram_used_mib or 0
            self.card_gpu.set_value(
                f"{util_str}  |  {vram_used}/{snap.gpu_vram_total_mib} MiB",
                f"{snap.gpu_name}  ·  Temp {temp_str}",
            )
            if snap.gpu_util_percent is not None:
                self.gpu_spark.push_sample(snap.gpu_util_percent)
        else:
            self.card_gpu.set_value("No NVML", "GPU telemetry unavailable on host", PALETTE["text_muted"])

    def update_activity(self, payload: dict) -> None:
        proc = str(payload.get("process_name", "unknown"))
        title = str(payload.get("window_title", ""))
        cat = str(payload.get("category", "Other"))
        idle = bool(payload.get("is_idle", False))
        prod_secs = int(payload.get("productive_seconds", 0))
        mins, secs = divmod(prod_secs, 60)
        hrs, mins = divmod(mins, 60)
        prod_str = f"{hrs}h {mins}m" if hrs else (f"{mins}m {secs}s" if mins else f"{secs}s")
        self.card_activity.set_value(
            f"{proc} ({'Idle' if idle else cat})",
            title or "Active foreground window",
            PALETTE["warning"] if idle else PALETTE["success"],
        )
        self.card_productive.set_value(
            prod_str,
            f"Window switches today: {int(payload.get('switch_count', 0))}",
        )
        summary = self._container.activity_repo.get_summary_for_date()
        self.activity_timeline.set_distribution(summary.by_category)

    def refresh_state(self) -> None:
        """Reload monitoring, companion, genuine Gmail status, goals & activity timeline."""
        state = self._container.lifecycle.monitoring_state.value
        mode = self._container.lifecycle.operating_mode.value
        self.hero_core.set_runtime_state(state, mode)
        self.hero_core.set_reduced_motion(bool(self._container.settings_repo.get("reduced_motion", False)))
        if self.hero_core.core_state == CoreVisualState.ERROR or mode == "HIGH_TEMP":
            self.set_core_state(self.hero_core.core_state, self.hero_core.status_detail)

        if state == "RUNNING":
            self.card_activity.set_value("Monitoring Active", f"Operating mode: {mode}", PALETTE["success"])
        elif state == "PAUSED":
            self.card_activity.set_value("Paused", "Telemetry paused by user", PALETTE["warning"])
        else:
            self.card_activity.set_value(
                "Stopped", "Monitoring off — press Start above", PALETTE["text_secondary"]
            )

        act_summary = self._container.activity_repo.get_summary_for_date()
        mins, secs = divmod(act_summary.productive_seconds, 60)
        hrs, mins = divmod(mins, 60)
        prod_str = f"{hrs}h {mins}m" if hrs else (f"{mins}m {secs}s" if mins else f"{secs}s")
        self.card_productive.set_value(
            prod_str,
            f"Active {act_summary.total_active_seconds // 60}m  ·  Switches: {act_summary.switch_count}",
        )
        self.activity_timeline.set_distribution(act_summary.by_category)

        # Companion status
        comp_enabled = self._container.companion.enabled
        comp_anim = self._container.companion.animations_enabled
        comp_state = self._container.companion.state.value
        comp_msg = self._container.companion.status_message
        if not comp_enabled:
            self.card_companion.set_value("Disabled", "Enable floating AI pet in Settings", PALETTE["text_muted"])
        elif not comp_anim:
            self.card_companion.set_value(
                f"Static ({comp_state})",
                "Animations disabled in Settings",
                PALETTE["warning"],
            )
        else:
            vis_label = "Floating" if self._container.companion.visible else "Hidden"
            self.card_companion.set_value(
                f"{comp_state} · {vis_label}",
                comp_msg,
                PALETTE["accent_cyan"],
            )

        # Email OAuth & Delivery Status (strictly accurate; never displays QUEUED as delivered)
        recipient = self._container.settings_repo.get(
            "report_recipient_email", self._container.settings.default_report_recipient
        )
        oauth_st = self._container.gmail_oauth.get_status()
        conn_status = oauth_st.status
        verified = oauth_st.test_email_verified
        schedule_time = self._container.settings_repo.get("daily_report_time", "21:30")
        email_enabled = bool(self._container.settings_repo.get("daily_report_email_enabled", True))

        if conn_status == "VERIFIED" and verified:
            self.card_email_conn.set_value(
                "Verified & Ready", f"Gmail OAuth verified -> {recipient}", PALETTE["success"]
            )
        elif conn_status == "AUTHORIZED_UNVERIFIED":
            self.card_email_conn.set_value(
                "Authorized (Test Pending)",
                f"Click Send Test Email in Settings -> {recipient}",
                PALETTE["warning"],
            )
        elif conn_status == "REAUTHORIZATION_REQUIRED":
            self.card_email_conn.set_value(
                "Reauthorization Required",
                f"Token expired or revoked -> Reauthorize for {recipient}",
                PALETTE["danger"],
            )
        elif conn_status == "NEEDS_AUTHORIZATION":
            self.card_email_conn.set_value(
                "Needs OAuth Sign-In", f"Desktop JSON configured -> {recipient}", PALETTE["warning"]
            )
        else:
            self.card_email_conn.set_value(
                "Not Configured", f"Default recipient: {recipient or 'Unconfigured'}", PALETTE["text_secondary"]
            )

        self.card_next_report.set_value(
            f"Daily @ {schedule_time}",
            f"Email delivery: {'Enabled (offline queue on disconnect)' if email_enabled else 'Local save only'}",
        )

        with self._container.db.session() as session:
            active_goal_rows = session.query(Goal).filter(Goal.status == "ACTIVE").order_by(Goal.id.desc()).all()
            pending_tasks = session.query(GoalTask).filter(GoalTask.status != "Completed").count()
            active_projects = session.query(Project).filter(Project.status == "ACTIVE").count()
            learning_count = (
                session.query(MemoryEntry)
                .filter(
                    MemoryEntry.category == "learning_progress",
                    MemoryEntry.deleted_at.is_(None),
                )
                .count()
            )
            recs_count = (
                session.query(MemoryEntry)
                .filter(
                    MemoryEntry.memory_type == "recommendation",
                    MemoryEntry.deleted_at.is_(None),
                )
                .count()
            )
            latest_report = session.query(ReportRecord).order_by(ReportRecord.id.desc()).first()
            latest_mail = session.query(EmailDeliveryQueue).order_by(EmailDeliveryQueue.id.desc()).first()

        active_goals = len(active_goal_rows)
        self.card_projects.set_value(
            f"{active_goals} Goals | {active_projects} Projects",
            "Open Projects workspace to inspect milestones" if active_goals else "Create a goal in Projects",
        )
        if active_goal_rows:
            top_goal = active_goal_rows[0]
            self.goal_progress_bar.setVisible(True)
            self.goal_progress_bar.setValue(int(round(top_goal.progress_percent)))
            self.goal_progress_bar.setFormat(f"{top_goal.title[:48]} — {top_goal.progress_percent:.0f}%")
        else:
            self.goal_progress_bar.setVisible(False)

        self.card_tasks.set_value(
            f"{pending_tasks} Pending",
            "Tasks require explicit evidence before completion",
        )
        self.card_learning.set_value(
            f"{learning_count} Notes",
            "Tracked from confirmed goals & learning memories",
        )
        self.card_recs.set_value(
            f"{recs_count} Saved" if recs_count > 0 else "None yet",
            "Review saved items in Personal Memory",
        )

        if latest_mail is not None:
            if latest_mail.status == "SENT":
                self.card_last_report.set_value(
                    "Sent (Confirmed)",
                    f"To: {latest_mail.recipient} · ID: {latest_mail.gmail_message_id or '--'}",
                    PALETTE["success"],
                )
            elif latest_mail.status in ("QUEUED", "RETRY_SCHEDULED"):
                self.card_last_report.set_value(
                    f"{latest_mail.status.replace('_', ' ').title()} (Not Sent)",
                    f"To: {latest_mail.recipient} · Attempts: {latest_mail.attempts}",
                    PALETTE["warning"],
                )
            else:
                self.card_last_report.set_value(
                    f"Failed ({latest_mail.status})",
                    latest_mail.last_error[:80] or f"Recipient: {latest_mail.recipient}",
                    PALETTE["danger"],
                )
        elif latest_report is not None:
            self.card_last_report.set_value(
                "Saved Locally Only",
                f"{latest_report.report_date.isoformat()} ({latest_report.status})",
                PALETTE["accent_cyan"],
            )
        else:
            self.card_last_report.set_value("None yet", "Local reports are saved before email send")
