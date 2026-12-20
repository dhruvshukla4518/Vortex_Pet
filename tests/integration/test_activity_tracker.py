"""Integration tests for ActivityTrackerService, privacy exclusions, idle detection, and corrections."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.bootstrap import VortexContainer
from modules.activity.tracker import ActivityTrackerService
from modules.activity.win32_tracker import ForegroundWindowInfo


def test_activity_tracker_respects_stop_pause_exclusions_and_corrections(
    vortex_container: VortexContainer,
) -> None:
    samples = [
        ForegroundWindowInfo("Code.exe", "main.py - VORTEX", 1001, idle_seconds=2),
        ForegroundWindowInfo("Code.exe", "main.py - VORTEX", 1001, idle_seconds=5),
        ForegroundWindowInfo("1Password.exe", "Master Bank Password", 1002, idle_seconds=3),
        ForegroundWindowInfo("chrome.exe", "Netflix - Movie", 1003, idle_seconds=90),
    ]
    idx = {"i": 0}

    def fake_probe() -> ForegroundWindowInfo:
        val = samples[idx["i"]]
        idx["i"] = min(idx["i"] + 1, len(samples) - 1)
        return val

    tracker = ActivityTrackerService(
        vortex_container.event_bus,
        vortex_container.lifecycle,
        vortex_container.activity_repo,
        vortex_container.privacy_filter,
        idle_threshold_sec=60,
        window_probe=fake_probe,
    )

    t0 = datetime.now().astimezone().replace(hour=10, minute=0, second=0, microsecond=0)

    # Stopped initially -> must NOT record anything
    assert tracker.poll_once(now=t0) is None
    assert len(vortex_container.activity_repo.recent_sessions()) == 0

    # Start monitoring -> records Code.exe active seconds
    vortex_container.lifecycle.start_monitoring()
    p1 = tracker.poll_once(now=t0)
    assert p1 is not None and p1["category"] == "Programming"
    p2 = tracker.poll_once(now=t0 + timedelta(seconds=10))
    assert p2 is not None and p2["productive_seconds"] == 10

    # Excluded app -> title redacted and flagged
    p3 = tracker.poll_once(now=t0 + timedelta(seconds=15))
    assert p3 is not None and p3["is_excluded"] is True
    assert "Master Bank Password" not in p3["window_title"]

    # Idle window (> 60s) -> accrues idle time instead of productive active time
    p4 = tracker.poll_once(now=t0 + timedelta(seconds=25))
    assert p4 is not None and p4["is_idle"] is True

    # Pause immediately halts tracking
    vortex_container.lifecycle.pause_monitoring()
    assert tracker.poll_once(now=t0 + timedelta(seconds=30)) is None

    sessions = vortex_container.activity_repo.recent_sessions()
    assert len(sessions) == 3
    excluded_row = [s for s in sessions if s.is_excluded][0]
    assert "Master Bank Password" not in excluded_row.window_title

    # Correct category of entertainment session to Research and verify summary updates
    netflix_row = [s for s in sessions if s.process_name == "chrome.exe"][0]
    assert vortex_container.activity_repo.correct_session_category(netflix_row.id, "Research") is True
    refreshed = [s for s in vortex_container.activity_repo.recent_sessions() if s.id == netflix_row.id][0]
    assert refreshed.user_corrected_category == "Research"
