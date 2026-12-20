"""Lightweight user-controlled Activity Monitor service."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import datetime

from core.event_bus import EventBus, VortexEvent
from core.lifecycle import LifecycleManager
from database.repositories.activity_repo import ActivityRepository, ActivitySummary
from modules.activity.categorizer import ActivityCategorizer
from modules.activity.win32_tracker import ForegroundWindowInfo, get_foreground_window_info
from security.privacy_filter import PrivacyFilter

logger = logging.getLogger("vortex.activity")


class ActivityTrackerService:
    """Tracks foreground application usage & idle periods strictly when monitoring is RUNNING."""

    def __init__(
        self,
        event_bus: EventBus,
        lifecycle: LifecycleManager,
        repo: ActivityRepository,
        privacy_filter: PrivacyFilter,
        *,
        poll_interval_sec: float = 2.0,
        idle_threshold_sec: int = 60,
        window_probe: Callable[[], ForegroundWindowInfo] = get_foreground_window_info,
    ) -> None:
        self._bus = event_bus
        self._lifecycle = lifecycle
        self._repo = repo
        self._privacy = privacy_filter
        self._categorizer = ActivityCategorizer()
        self._poll_interval_sec = max(1.0, poll_interval_sec)
        self._idle_threshold_sec = max(10, idle_threshold_sec)
        self._probe = window_probe

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._current_session_id: int | None = None
        self._current_signature: tuple[str, str, bool] | None = None
        self._current_category: str = "Other"
        self._last_tick_time: datetime | None = None

        self._bus.subscribe("monitoring.toggled", self._on_monitoring_toggled)

    def _on_monitoring_toggled(self, _event: VortexEvent) -> None:
        if not self._lifecycle.is_monitoring:
            self.reset_active_session()

    def reset_active_session(self) -> None:
        """Close the active tracking window immediately when paused or stopped."""
        with self._lock:
            self._current_session_id = None
            self._current_signature = None
            self._last_tick_time = None

    def poll_once(self, now: datetime | None = None) -> dict | None:
        """Sample foreground window once if monitoring is active; returns public event payload."""
        if not self._lifecycle.is_monitoring:
            self.reset_active_session()
            return None

        ts = now or datetime.now().astimezone()
        info = self._probe()
        sanitized_title, is_excluded = self._privacy.sanitize_window_title(info.process_name, info.window_title)
        projects = self._repo.list_active_projects()
        cat_res = self._categorizer.categorize(
            info.process_name,
            "" if is_excluded else sanitized_title,
            is_excluded=is_excluded,
            projects=projects,
        )

        is_idle = info.idle_seconds >= self._idle_threshold_sec
        signature = (info.process_name, sanitized_title, is_excluded)

        with self._lock:
            elapsed = 0
            if self._last_tick_time is not None:
                elapsed = max(1, min(int((ts - self._last_tick_time).total_seconds()), 30))
            self._last_tick_time = ts

            if self._current_session_id is None or self._current_signature != signature:
                if self._current_session_id is not None and elapsed > 0:
                    self._repo.extend_session(
                        self._current_session_id,
                        ended_at=ts,
                        add_active_seconds=0 if is_idle else elapsed,
                        add_idle_seconds=elapsed if is_idle else 0,
                        is_switch=False,
                    )
                self._current_session_id = self._repo.create_session(
                    started_at=ts,
                    process_name=info.process_name,
                    window_title=sanitized_title,
                    category=cat_res.category,
                    project_id=cat_res.matched_project_id,
                    is_excluded=is_excluded,
                    confidence=cat_res.confidence,
                )
                self._current_signature = signature
                self._current_category = cat_res.category
                self._repo.record_switch(ts.date(), info.process_name, cat_res.category)
            elif elapsed > 0:
                self._repo.extend_session(
                    self._current_session_id,
                    ended_at=ts,
                    add_active_seconds=0 if is_idle else elapsed,
                    add_idle_seconds=elapsed if is_idle else 0,
                    is_switch=False,
                )

        summary: ActivitySummary = self._repo.get_summary_for_date(ts.date())
        payload = {
            "process_name": info.process_name,
            "window_title": sanitized_title,
            "category": cat_res.category,
            "is_excluded": is_excluded,
            "is_idle": is_idle,
            "idle_seconds": info.idle_seconds,
            "productive_seconds": summary.productive_seconds,
            "total_active_seconds": summary.total_active_seconds,
            "switch_count": summary.switch_count,
        }
        self._bus.publish("activity.updated", payload, source="activity_tracker")
        return payload

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="VortexActivityMonitor", daemon=True)
        self._thread.start()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                if self._lifecycle.is_monitoring:
                    self.poll_once()
            except Exception as exc:
                logger.exception("Activity polling error: %s", exc)
            self._stop_event.wait(self._poll_interval_sec)

    def stop(self) -> None:
        self._stop_event.set()
        self.reset_active_session()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
