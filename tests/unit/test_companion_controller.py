"""Unit tests for CompanionController 7-state transitions, inactivity sleep, and adaptive FPS."""

from __future__ import annotations

from app.bootstrap import VortexContainer
from core.lifecycle import OperatingMode
from modules.companion.models import CompanionState


def test_companion_7_states_and_inactivity_sleep(vortex_container: VortexContainer) -> None:
    ctrl = vortex_container.companion
    assert ctrl.state == CompanionState.IDLE
    assert ctrl.effective_fps() > 0

    for st in CompanionState:
        ctrl.set_state(st, f"State {st.value}")
        assert ctrl.state == st

    # Return to IDLE and verify inactivity timer transitions to SLEEPING
    ctrl.set_state(CompanionState.IDLE)
    assert ctrl.check_inactivity(now_monotonic=0.0) is False
    ctrl._last_interaction_ts = 10.0
    assert ctrl.check_inactivity(now_monotonic=10.0 + ctrl._sleep_timeout_sec + 5.0) is True
    assert ctrl.state == CompanionState.SLEEPING

    # Touch activity wakes companion cleanly
    ctrl.touch_activity()
    assert ctrl.state == CompanionState.IDLE


def test_companion_battery_and_disable_throttling(vortex_container: VortexContainer) -> None:
    ctrl = vortex_container.companion
    ctrl.set_state(CompanionState.WORKING)
    normal_fps = ctrl.effective_fps()

    vortex_container.lifecycle.set_operating_mode(OperatingMode.BATTERY, "battery test")
    battery_fps = ctrl.effective_fps()
    assert 0 < battery_fps < normal_fps

    # Disable animations -> 0 FPS
    vortex_container.settings_repo.set("companion_animations_enabled", False, "companion")
    ctrl.reload_settings()
    assert ctrl.effective_fps() == 0

    # Re-enable animations and hide widget -> 0 FPS
    vortex_container.settings_repo.set("companion_animations_enabled", True, "companion")
    ctrl.reload_settings()
    ctrl.set_visible(False)
    assert ctrl.effective_fps() == 0
