"""Controller managing companion 7-state transitions, inactivity sleep, and adaptive FPS."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from core.event_bus import EventBus, VortexEvent
from core.lifecycle import OperatingMode
from database.repositories.settings_repo import SettingsRepository
from modules.companion.models import DEFAULT_ASSET_MANIFEST, CompanionState

logger = logging.getLogger("vortex.companion")


class CompanionController:
    """Bridges VORTEX runtime events to the lightweight desktop companion state."""

    def __init__(
        self,
        event_bus: EventBus,
        settings_repo: SettingsRepository,
        *,
        inactivity_sleep_seconds: int = 180,
    ) -> None:
        self._bus = event_bus
        self._settings_repo = settings_repo
        self._sleep_timeout_sec = max(10, inactivity_sleep_seconds)
        self._lock = threading.RLock()

        self._state = CompanionState.IDLE
        self._operating_mode = OperatingMode.IDLE
        self._status_message = "Ready"
        self._last_interaction_ts = time.monotonic()
        self._listeners: list[Callable[[CompanionState, str], None]] = []

        self._enabled = bool(settings_repo.get("companion_enabled", True))
        self._animations_enabled = bool(settings_repo.get("companion_animations_enabled", True))
        self._size = int(settings_repo.get("companion_size", 160))
        self._always_on_top = bool(settings_repo.get("companion_always_on_top", True))
        self._visible = self._enabled

        self._bus.subscribe("mode.changed", self._on_mode_changed)
        self._bus.subscribe("monitoring.toggled", self._on_monitoring_toggled)
        self._bus.subscribe("diagnostic.alert", self._on_alert)
        self._bus.subscribe("kill_switch.triggered", self._on_alert)
        self._bus.subscribe("ai.thinking", lambda _e: self.set_state(CompanionState.THINKING, "Thinking..."))
        self._bus.subscribe("ai.speaking", lambda _e: self.set_state(CompanionState.SPEAKING, "Speaking"))
        self._bus.subscribe("task.completed", lambda _e: self.set_state(CompanionState.HAPPY, "Task completed!"))
        self._bus.subscribe("task.working", lambda _e: self.set_state(CompanionState.WORKING, "Working on task"))

    @property
    def state(self) -> CompanionState:
        with self._lock:
            return self._state

    @property
    def status_message(self) -> str:
        with self._lock:
            return self._status_message

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def animations_enabled(self) -> bool:
        with self._lock:
            return self._animations_enabled

    @property
    def size(self) -> int:
        with self._lock:
            return self._size

    @property
    def always_on_top(self) -> bool:
        with self._lock:
            return self._always_on_top

    @property
    def visible(self) -> bool:
        with self._lock:
            return self._visible

    def add_listener(self, cb: Callable[[CompanionState, str], None]) -> None:
        with self._lock:
            if cb not in self._listeners:
                self._listeners.append(cb)

    def reload_settings(self) -> None:
        with self._lock:
            self._enabled = bool(self._settings_repo.get("companion_enabled", True))
            self._animations_enabled = bool(self._settings_repo.get("companion_animations_enabled", True))
            self._size = int(self._settings_repo.get("companion_size", 160))
            self._always_on_top = bool(self._settings_repo.get("companion_always_on_top", True))
            self._sleep_timeout_sec = int(
                self._settings_repo.get("companion_inactivity_sleep_seconds", self._sleep_timeout_sec)
            )
            if not self._enabled:
                self._visible = False
        self._notify()

    def set_visible(self, visible: bool) -> None:
        with self._lock:
            self._visible = visible and self._enabled
        self._notify()

    def touch_activity(self) -> None:
        with self._lock:
            self._last_interaction_ts = time.monotonic()
            if self._state == CompanionState.SLEEPING:
                self._state = CompanionState.IDLE
                self._status_message = "Awake & Ready"
        self._notify()

    def check_inactivity(self, now_monotonic: float | None = None) -> bool:
        """Transition Idle -> Sleeping when no user/task activity occurs within threshold."""
        now = now_monotonic if now_monotonic is not None else time.monotonic()
        with self._lock:
            if self._state == CompanionState.IDLE and (now - self._last_interaction_ts) >= self._sleep_timeout_sec:
                self._state = CompanionState.SLEEPING
                self._status_message = "Sleeping (inactivity)"
                changed = True
            else:
                changed = False
        if changed:
            self._notify()
        return changed

    def set_state(self, state: CompanionState, message: str = "") -> None:
        with self._lock:
            self._state = state
            self._status_message = message or state.value
            if state != CompanionState.SLEEPING:
                self._last_interaction_ts = time.monotonic()
        self._bus.publish(
            "companion.state",
            {"state": state.value, "message": self._status_message},
            source="companion",
        )
        self._notify()

    def effective_fps(self) -> int:
        """Adaptive FPS keeping RTX 3050 GPU idle and CPU < 1%."""
        with self._lock:
            if not self._enabled or not self._animations_enabled or not self._visible:
                return 0
            spec = DEFAULT_ASSET_MANIFEST[self._state]
            if self._operating_mode in (OperatingMode.BATTERY, OperatingMode.HIGH_TEMP):
                return spec.fps_battery
            return spec.fps_active

    def _on_mode_changed(self, event: VortexEvent) -> None:
        mode_str = str(event.payload.get("mode", "IDLE"))
        try:
            mode = OperatingMode(mode_str)
        except ValueError:
            return
        with self._lock:
            self._operating_mode = mode
        if mode == OperatingMode.HIGH_TEMP:
            self.set_state(CompanionState.ALERT, "High GPU temperature detected")

    def _on_monitoring_toggled(self, event: VortexEvent) -> None:
        state_str = str(event.payload.get("state", "STOPPED"))
        if state_str == "RUNNING":
            self.set_state(CompanionState.WORKING, "Monitoring active")
        elif state_str in ("PAUSED", "STOPPED") and self.state != CompanionState.ALERT:
            self.set_state(CompanionState.IDLE, f"Monitoring {state_str.lower()}")

    def _on_alert(self, event: VortexEvent) -> None:
        msg = str(event.payload.get("message") or event.name)
        self.set_state(CompanionState.ALERT, msg)

    def _notify(self) -> None:
        with self._lock:
            listeners = list(self._listeners)
            st = self._state
            msg = self._status_message
        for cb in listeners:
            try:
                cb(st, msg)
            except Exception as exc:
                logger.warning("Companion listener error: %s", exc)
