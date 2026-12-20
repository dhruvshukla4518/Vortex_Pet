"""Application lifecycle, explicit monitoring states, and operating modes."""

from __future__ import annotations

import logging
import threading
from enum import StrEnum

from core.event_bus import EventBus

logger = logging.getLogger("vortex.lifecycle")


class MonitoringState(StrEnum):
    """Explicit user-controlled monitoring state (never runs secretly)."""

    STOPPED = "STOPPED"
    PAUSED = "PAUSED"
    RUNNING = "RUNNING"


class OperatingMode(StrEnum):
    """Hardware- and context-aware VORTEX operating modes."""

    IDLE = "IDLE"
    ACTIVE = "ACTIVE"
    ANALYSIS = "ANALYSIS"
    NIGHT = "NIGHT"
    BATTERY = "BATTERY"
    HIGH_TEMP = "HIGH_TEMP"


class LifecycleManager:
    """Coordinates explicit Start/Pause/Stop controls, operating modes, and kill switch."""

    def __init__(self, event_bus: EventBus) -> None:
        self._lock = threading.RLock()
        self._bus = event_bus
        self._monitoring_state = MonitoringState.STOPPED
        self._operating_mode = OperatingMode.IDLE
        self._emergency_stopped = False

    @property
    def monitoring_state(self) -> MonitoringState:
        with self._lock:
            return self._monitoring_state

    @property
    def operating_mode(self) -> OperatingMode:
        with self._lock:
            return self._operating_mode

    @property
    def is_monitoring(self) -> bool:
        with self._lock:
            return self._monitoring_state == MonitoringState.RUNNING and not self._emergency_stopped

    @property
    def is_emergency_stopped(self) -> bool:
        with self._lock:
            return self._emergency_stopped

    def start_monitoring(self) -> MonitoringState:
        """Begin transparent monitoring on explicit user command."""
        with self._lock:
            self._emergency_stopped = False
            self._monitoring_state = MonitoringState.RUNNING
            if self._operating_mode == OperatingMode.IDLE:
                self._operating_mode = OperatingMode.ACTIVE
        logger.info("Monitoring started by user")
        self._bus.publish(
            "monitoring.toggled",
            {"state": MonitoringState.RUNNING.value, "mode": self._operating_mode.value},
            source="lifecycle",
        )
        return MonitoringState.RUNNING

    def pause_monitoring(self) -> MonitoringState:
        """Pause activity/screen capture while keeping the UI and manual assistant open."""
        with self._lock:
            self._monitoring_state = MonitoringState.PAUSED
            self._operating_mode = OperatingMode.IDLE
        logger.info("Monitoring paused by user")
        self._bus.publish(
            "monitoring.toggled",
            {"state": MonitoringState.PAUSED.value, "mode": OperatingMode.IDLE.value},
            source="lifecycle",
        )
        return MonitoringState.PAUSED

    def stop_monitoring(self) -> MonitoringState:
        """Stop monitoring services cleanly."""
        with self._lock:
            self._monitoring_state = MonitoringState.STOPPED
            self._operating_mode = OperatingMode.IDLE
        logger.info("Monitoring stopped by user")
        self._bus.publish(
            "monitoring.toggled",
            {"state": MonitoringState.STOPPED.value, "mode": OperatingMode.IDLE.value},
            source="lifecycle",
        )
        return MonitoringState.STOPPED

    def set_operating_mode(self, mode: OperatingMode, reason: str = "") -> OperatingMode:
        """Transition hardware/schedule operating mode and notify listeners."""
        with self._lock:
            if self._operating_mode == mode:
                return mode
            previous = self._operating_mode
            self._operating_mode = mode
        logger.info("Operating mode changed: %s -> %s (%s)", previous.value, mode.value, reason)
        self._bus.publish(
            "mode.changed",
            {"previous": previous.value, "mode": mode.value, "reason": reason},
            source="lifecycle",
        )
        return mode

    def trigger_kill_switch(self) -> None:
        """Emergency local stop for all active monitoring, automation, and audio."""
        with self._lock:
            self._emergency_stopped = True
            self._monitoring_state = MonitoringState.STOPPED
            self._operating_mode = OperatingMode.IDLE
        logger.warning("EMERGENCY KILL SWITCH ACTIVATED")
        self._bus.publish(
            "kill_switch.triggered",
            {"state": MonitoringState.STOPPED.value, "mode": OperatingMode.IDLE.value},
            source="lifecycle",
        )
        self._bus.publish(
            "monitoring.toggled",
            {"state": MonitoringState.STOPPED.value, "mode": OperatingMode.IDLE.value},
            source="lifecycle",
        )
