"""VORTEX 1.0 Neural Command Deck Desktop Shell (NavigationRail, Command Palette & Live EventBridge)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.event_bus import VortexEvent
from core.resource_manager import ResourceSnapshot
from ui.components.command_palette import CommandAction, CommandPaletteDialog
from ui.components.companion_widget import CompanionWidget
from ui.components.monitoring_bar import MonitoringBar
from ui.components.nav_rail import NavigationRail
from ui.components.vortex_core import CoreVisualState
from ui.pages.activity_page import ActivityMonitorPage
from ui.pages.ai_assistant_page import AIAssistantPage
from ui.pages.analytics_page import ProductivityAnalyticsPage
from ui.pages.automation_page import AutomationPage
from ui.pages.goals_page import GoalsDashboardPage
from ui.pages.memory_page import PersonalMemoryPage
from ui.pages.overview_page import OverviewPage
from ui.pages.privacy_page import PrivacyPage
from ui.pages.reports_page import DailyReportsPage
from ui.pages.screen_intelligence_page import ScreenIntelligencePage
from ui.pages.settings_page import SettingsPage
from ui.pages.system_health_page import SystemHealthPage
from ui.themes.tokens import build_stylesheet

if TYPE_CHECKING:
    from app.bootstrap import VortexContainer

NAVIGATION_ITEMS = [
    "Overview",
    "AI Assistant",
    "Activity Monitor",
    "Screen Intelligence",
    "Personal Memory",
    "Projects",
    "Productivity Analytics",
    "Daily Reports",
    "Automation",
    "System Health",
    "Settings",
    "Privacy Centre",
]


class QtEventBridge(QObject):
    """Safely marshals EventBus thread events onto the Qt GUI thread."""

    snapshot_received = Signal(object)
    activity_received = Signal(object)
    companion_changed = Signal()
    lifecycle_changed = Signal(str, str)
    core_event_received = Signal(str, object)

    def handle_event(self, event: VortexEvent) -> None:
        if event.name == "resource.snapshot":
            self.snapshot_received.emit(event.payload)
        elif event.name == "activity.updated":
            self.activity_received.emit(event.payload)
        elif event.name in ("companion.state", "email.status"):
            self.companion_changed.emit()
            if event.name == "companion.state":
                self.core_event_received.emit(event.name, event.payload)
        elif event.name in ("monitoring.toggled", "mode.changed", "kill_switch.triggered"):
            state = str(event.payload.get("state", ""))
            mode = str(event.payload.get("mode", ""))
            self.lifecycle_changed.emit(state, mode)
            self.core_event_received.emit(event.name, event.payload)
        elif event.name in ("ai.thinking", "ai.speaking", "task.completed", "diagnostic.alert", "voice.status"):
            self.core_event_received.emit(event.name, event.payload)


class VortexMainWindow(QMainWindow):
    """Native PySide6 Neural Command Deck window for VORTEX 1.0."""

    def __init__(self, container: VortexContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._container = container
        self._shutdown_called = False
        self.setWindowTitle("VORTEX — Personal AI Desktop Companion")
        self.resize(1260, 820)
        self.setMinimumSize(980, 660)
        self.setStyleSheet(build_stylesheet())

        central = QWidget()
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Collapsible Icon Navigation Rail (defaults expanded 216px, persisted via settings_repo)
        initial_expanded = bool(container.settings_repo.get("nav_rail_expanded", True))
        reduced_motion = bool(container.settings_repo.get("reduced_motion", False))
        self.nav_rail = NavigationRail(
            initial_expanded=initial_expanded,
            app_version=container.settings.app_version,
            reduced_motion=reduced_motion,
        )
        self.nav_rail.page_selected.connect(self.navigate_to)
        self.nav_rail.expanded_changed.connect(self._on_nav_rail_toggled)
        self._nav_buttons = self.nav_rail.buttons
        root_layout.addWidget(self.nav_rail)

        # Right column: Persistent Command Header Bar + Stacked Contextual Pages
        right_col = QWidget()
        right_layout = QVBoxLayout(right_col)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.monitoring_bar = MonitoringBar()
        self.monitoring_bar.start_clicked.connect(self._on_start_clicked)
        self.monitoring_bar.pause_clicked.connect(self._on_pause_clicked)
        self.monitoring_bar.stop_clicked.connect(self._on_stop_clicked)
        self.monitoring_bar.companion_toggle_clicked.connect(self._on_toggle_companion)
        self.monitoring_bar.kill_clicked.connect(self._on_kill_clicked)
        self.monitoring_bar.command_palette_clicked.connect(self.open_command_palette)
        right_layout.addWidget(self.monitoring_bar)

        self.stack = QStackedWidget()
        self._pages: dict[str, QWidget] = {}
        self._build_pages()
        for name in NAVIGATION_ITEMS:
            self.stack.addWidget(self._pages[name])
        right_layout.addWidget(self.stack, 1)

        root_layout.addWidget(right_col, 1)
        self.setCentralWidget(central)

        # Global Ctrl+K Command Palette Shortcut
        self.command_palette_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self.command_palette_shortcut.activated.connect(self.open_command_palette)
        self._last_palette: CommandPaletteDialog | None = None

        # Thread-safe EventBus bridge driving live metrics + genuine Core states
        self._bridge = QtEventBridge(self)
        self._bridge.snapshot_received.connect(self._on_snapshot_payload)
        self._bridge.activity_received.connect(self._on_activity_payload)
        self._bridge.companion_changed.connect(self._on_companion_changed)
        self._bridge.lifecycle_changed.connect(self._on_lifecycle_signal)
        self._bridge.core_event_received.connect(self._on_core_event)
        container.event_bus.subscribe("*", self._bridge.handle_event)

        # Floating 3D Boy Companion window
        self.companion_widget = CompanionWidget(
            container.companion,
            container.settings.assets_dir,
            container.settings_repo,
        )
        self.companion_widget.open_assistant_requested.connect(self._open_from_companion)
        self.companion_widget.hide_requested.connect(self._on_companion_changed)
        self.companion_widget.sync_from_controller()

        # Initial UI sync
        self.monitoring_bar.update_state(
            container.lifecycle.monitoring_state.value,
            container.lifecycle.operating_mode.value,
        )
        self.monitoring_bar.update_companion_toggle(
            container.companion.visible,
            container.companion.enabled,
        )
        if container.voice.get_status().mic_enabled:
            self._apply_core_state(CoreVisualState.LISTENING, "Microphone Active")
        if container.resources.latest_snapshot is not None:
            self._apply_snapshot(container.resources.latest_snapshot)
        self.navigate_to("Overview")

    def _build_pages(self) -> None:
        self.overview_page = OverviewPage(self._container)
        self.overview_page.navigate_requested.connect(self.navigate_to)
        self.overview_page.prompt_submitted.connect(self._ask_from_overview)

        self.ai_page = AIAssistantPage(self._container)
        self.activity_page = ActivityMonitorPage(self._container)
        self.screen_page = ScreenIntelligencePage(self._container)
        self.memory_page = PersonalMemoryPage(self._container)
        self.goals_page = GoalsDashboardPage(self._container)
        self.analytics_page = ProductivityAnalyticsPage(self._container)
        self.reports_page = DailyReportsPage(self._container)
        self.automation_page = AutomationPage(self._container)
        self.system_health_page = SystemHealthPage(self._container)
        self.settings_page = SettingsPage(self._container)
        self.settings_page.settings_saved.connect(self._on_settings_saved)
        self.privacy_page = PrivacyPage(self._container)

        self._pages["Overview"] = self.overview_page
        self._pages["AI Assistant"] = self.ai_page
        self._pages["Activity Monitor"] = self.activity_page
        self._pages["Screen Intelligence"] = self.screen_page
        self._pages["Personal Memory"] = self.memory_page
        self._pages["Projects"] = self.goals_page
        self._pages["Productivity Analytics"] = self.analytics_page
        self._pages["Daily Reports"] = self.reports_page
        self._pages["Automation"] = self.automation_page
        self._pages["System Health"] = self.system_health_page
        self._pages["Settings"] = self.settings_page
        self._pages["Privacy Centre"] = self.privacy_page

    def build_command_actions(self) -> list[CommandAction]:
        """Construct workspace navigation & runtime actions (with confirmation guards on critical ops)."""
        actions: list[CommandAction] = [
            CommandAction(
                action_id=f"nav.{name.lower().replace(' ', '_')}",
                title=f"Go to {name}",
                subtitle=f"Open {name} workspace",
                category="Navigation",
                icon_key=name,
                callback=lambda n=name: self.navigate_to(n),
            )
            for name in NAVIGATION_ITEMS
        ]
        actions.extend(
            [
                CommandAction(
                    "mon.start",
                    "Start Monitoring",
                    "Begin explicit foreground activity & resource logging",
                    "Control",
                    "activity",
                    self._on_start_clicked,
                ),
                CommandAction(
                    "mon.pause",
                    "Pause Monitoring",
                    "Pause observation cleanly while keeping VORTEX open",
                    "Control",
                    "activity",
                    self._on_pause_clicked,
                ),
                CommandAction(
                    "mon.stop",
                    "Stop Monitoring",
                    "Stop active observation loops",
                    "Control",
                    "activity",
                    self._on_stop_clicked,
                ),
                CommandAction(
                    "rail.toggle",
                    "Toggle Navigation Labels",
                    "Collapse or expand the left Navigation Rail",
                    "View",
                    "collapse",
                    self.nav_rail.toggle_expanded,
                ),
                CommandAction(
                    "pet.toggle",
                    "Toggle Floating Companion",
                    "Show or hide the 3D AI Boy Companion window",
                    "View",
                    "ai",
                    self._on_toggle_companion,
                ),
                CommandAction(
                    "report.generate",
                    "Generate Daily Report Now",
                    "Save local HTML/PDF/JSON report and queue Gmail if enabled",
                    "Operations",
                    "reports",
                    lambda: (
                        self.navigate_to("Daily Reports"),
                        self.reports_page._generate_and_queue(),
                    ),
                ),
                CommandAction(
                    "email.flush",
                    "Flush Offline Email Queue",
                    "Attempt sending queued Gmail reports without duplicates",
                    "Operations",
                    "reports",
                    lambda: (
                        self.navigate_to("Daily Reports"),
                        self.reports_page._flush_queue(),
                    ),
                ),
                CommandAction(
                    "db.backup",
                    "Create Verified SQLite Backup",
                    "Run online SQLite backup & PRAGMA integrity_check",
                    "System",
                    "memory",
                    lambda: self.settings_page._create_backup(),
                ),
                # Safety-protected emergency or destructive palette commands
                CommandAction(
                    "mon.kill",
                    "Emergency Stop VORTEX (Kill Switch)",
                    "Halt monitoring, automation & microphone access immediately",
                    "Safety",
                    "privacy",
                    self._on_kill_clicked,
                    requires_confirmation=True,
                    confirmation_prompt="Trigger Emergency Stop (STOP VORTEX)? Active monitoring and voice microphone access will stop immediately.",
                ),
                CommandAction(
                    "cleanup.temp",
                    "Run Manual Temp Cleanup",
                    "Scan & purge temporary evidence files under workspace/temp/",
                    "Safety",
                    "screen",
                    lambda: (
                        self.navigate_to("Screen Intelligence"),
                        self.screen_page._manual_cleanup(),
                    ),
                    requires_confirmation=True,
                    confirmation_prompt="Run temporary cleanup across workspace/temp/? Permanent memories, projects, and reports are untouched.",
                ),
                CommandAction(
                    "email.disconnect",
                    "Disconnect Gmail OAuth Account",
                    "Remove stored Gmail OAuth tokens from Credential Manager",
                    "Safety",
                    "settings",
                    lambda: (
                        self.navigate_to("Settings"),
                        self.settings_page._disconnect_gmail(),
                    ),
                    requires_confirmation=True,
                    confirmation_prompt="Disconnect Gmail account and delete stored OAuth tokens from this device?",
                ),
            ]
        )
        return actions

    def create_command_palette(self) -> CommandPaletteDialog:
        self._last_palette = CommandPaletteDialog(self.build_command_actions(), parent=self)
        return self._last_palette

    def open_command_palette(self) -> None:
        dlg = self.create_command_palette()
        dlg.open_centered()

    def navigate_to(self, page_name: str) -> None:
        if page_name not in self._pages:
            return
        widget = self._pages[page_name]
        self.stack.setCurrentWidget(widget)
        self.nav_rail.set_active(page_name)

        if page_name == "Overview":
            self.overview_page.refresh_state()
        elif page_name == "Activity Monitor":
            self.activity_page.refresh_data()
        elif page_name == "Screen Intelligence":
            self.screen_page.refresh_state()
        elif page_name == "Personal Memory":
            self.memory_page.refresh_memories()
        elif page_name == "Projects":
            self.goals_page.refresh_goals()
        elif page_name == "Productivity Analytics":
            self.analytics_page.refresh_analytics(force=False)
        elif page_name == "Daily Reports":
            self.reports_page.refresh_state()
        elif page_name == "Automation":
            self.automation_page.refresh_state()
        elif page_name == "System Health":
            self.system_health_page.refresh_history()
        elif page_name == "Settings":
            self.settings_page.load_from_repository()
        elif page_name == "Privacy Centre":
            self.privacy_page.reload_exclusions()

    def _ask_from_overview(self, prompt_text: str) -> None:
        self.navigate_to("AI Assistant")
        self.ai_page.prompt_input.setText(prompt_text)
        self.ai_page._send_prompt()

    def _on_nav_rail_toggled(self, expanded: bool) -> None:
        self._container.settings_repo.set("nav_rail_expanded", expanded, "ui")

    def _apply_core_state(self, state: CoreVisualState, detail: str = "") -> None:
        self.monitoring_bar.set_core_state(state, detail)
        self.overview_page.set_core_state(state, detail)

    def _on_core_event(self, event_name: str, payload: object) -> None:
        data = payload if isinstance(payload, dict) else {}
        if event_name == "kill_switch.triggered":
            self._apply_core_state(CoreVisualState.ERROR, "Emergency Stop Active")
            return
        if event_name == "diagnostic.alert":
            self._apply_core_state(CoreVisualState.ERROR, str(data.get("message", "Runtime Error")))
            return
        if event_name == "mode.changed":
            mode = str(data.get("mode", ""))
            if mode == "HIGH_TEMP":
                self._apply_core_state(CoreVisualState.ERROR, "High Temp Throttle")
            elif self.overview_page.hero_core.core_state == CoreVisualState.ERROR:
                self._apply_core_state(
                    CoreVisualState.LISTENING
                    if self._container.voice.get_status().mic_enabled
                    else CoreVisualState.IDLE,
                    mode,
                )
            return
        if event_name == "monitoring.toggled":
            st = str(data.get("state", "STOPPED"))
            if st == "RUNNING":
                self._apply_core_state(
                    CoreVisualState.LISTENING
                    if self._container.voice.get_status().mic_enabled
                    else CoreVisualState.IDLE,
                    "Monitoring Active",
                )
            elif (
                self.overview_page.hero_core.core_state == CoreVisualState.ERROR
                and not self._container.lifecycle.is_emergency_stopped
            ):
                self._apply_core_state(CoreVisualState.IDLE, st.title())
            return
        if event_name == "ai.thinking":
            self._apply_core_state(CoreVisualState.THINKING, "Local AI Reasoning")
        elif event_name == "ai.speaking":
            model = str(data.get("model", "Local AI"))
            self._apply_core_state(CoreVisualState.SPEAKING, f"Responding ({model})")
        elif event_name == "voice.status":
            mic_on = bool(data.get("mic_enabled", False))
            if mic_on:
                self._apply_core_state(CoreVisualState.LISTENING, "Microphone Active")
            else:
                self._apply_core_state(CoreVisualState.IDLE, "Standby")
        elif event_name == "companion.state":
            comp_st = str(data.get("state", ""))
            msg = str(data.get("message", ""))
            if comp_st == "Speaking":
                self._apply_core_state(CoreVisualState.SPEAKING, msg or "Voice Output")
            elif comp_st == "Alert":
                self._apply_core_state(CoreVisualState.ERROR, msg or "System Alert")
            elif comp_st == "Idle" and self.overview_page.hero_core.core_state == CoreVisualState.SPEAKING:
                rest = (
                    CoreVisualState.LISTENING
                    if self._container.voice.get_status().mic_enabled
                    else CoreVisualState.IDLE
                )
                self._apply_core_state(rest, "Standby")
        elif event_name == "task.completed":
            rest = (
                CoreVisualState.LISTENING
                if self._container.voice.get_status().mic_enabled
                else CoreVisualState.IDLE
            )
            self._apply_core_state(rest, "Ready")

    def _on_start_clicked(self) -> None:
        self._container.lifecycle.start_monitoring()
        self._container.audit.record("MONITORING_START", action="monitoring.start", status="success")

    def _on_pause_clicked(self) -> None:
        self._container.lifecycle.pause_monitoring()
        self._container.audit.record("MONITORING_PAUSE", action="monitoring.pause", status="success")

    def _on_stop_clicked(self) -> None:
        self._container.lifecycle.stop_monitoring()
        self._container.audit.record("MONITORING_STOP", action="monitoring.stop", status="success")

    def _on_kill_clicked(self) -> None:
        self._container.lifecycle.trigger_kill_switch()
        self._container.audit.record("KILL_SWITCH", action="vortex.kill_switch", status="success")

    def _on_lifecycle_signal(self, state: str, mode: str) -> None:
        current_state = state or self._container.lifecycle.monitoring_state.value
        current_mode = mode or self._container.lifecycle.operating_mode.value
        self.monitoring_bar.update_state(current_state, current_mode)
        self.overview_page.refresh_state()

    def _on_snapshot_payload(self, _payload: dict) -> None:
        snap = self._container.resources.latest_snapshot
        if snap is not None:
            self._apply_snapshot(snap)

    def _on_activity_payload(self, payload: dict) -> None:
        self.overview_page.update_activity(payload)
        self.activity_page.update_live_activity(payload)

    def _apply_snapshot(self, snap: ResourceSnapshot) -> None:
        self.overview_page.update_snapshot(snap)
        self.system_health_page.update_snapshot(snap)
        if self._container.lifecycle.is_monitoring and self.stack.currentWidget() is self.system_health_page:
            self.system_health_page.refresh_history()

    def _on_settings_saved(self) -> None:
        reduced = bool(self._container.settings_repo.get("reduced_motion", False))
        self.monitoring_bar.core_indicator.set_reduced_motion(reduced)
        self.overview_page.hero_core.set_reduced_motion(reduced)
        self.nav_rail.set_reduced_motion(reduced)
        self._container.companion.reload_settings()
        self.companion_widget.sync_from_controller()
        self.monitoring_bar.update_companion_toggle(
            self._container.companion.visible,
            self._container.companion.enabled,
        )
        self.overview_page.refresh_state()

    def _on_companion_changed(self) -> None:
        self.companion_widget.sync_from_controller()
        self.monitoring_bar.update_companion_toggle(
            self._container.companion.visible,
            self._container.companion.enabled,
        )
        self.overview_page.refresh_state()

    def _on_toggle_companion(self) -> None:
        if not self._container.companion.enabled:
            return
        self._container.companion.set_visible(not self._container.companion.visible)
        self._on_companion_changed()

    def _open_from_companion(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.navigate_to("AI Assistant")

    def closeEvent(self, event) -> None:
        if not self._shutdown_called:
            self._shutdown_called = True
            self._container.event_bus.unsubscribe("*", self._bridge.handle_event)
            self.ai_page.stop_worker()
            self.companion_widget.stop()
            self.companion_widget.close()
            self.monitoring_bar.core_indicator.stop_animation()
            self.overview_page.hero_core.stop_animation()
            self._container.shutdown()
        event.accept()
