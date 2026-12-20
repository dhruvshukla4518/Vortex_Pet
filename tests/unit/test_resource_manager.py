"""Unit tests for hardware detection and thermal/battery operating mode transitions."""

from __future__ import annotations

from app.config import VortexSettings
from core.event_bus import EventBus
from core.lifecycle import LifecycleManager, OperatingMode
from core.resource_manager import ResourceManager


def test_resource_manager_samples_real_host(vortex_settings: VortexSettings) -> None:
    bus = EventBus()
    lifecycle = LifecycleManager(bus)
    rm = ResourceManager(vortex_settings, bus, lifecycle)
    try:
        snap = rm.sample()
        assert snap.ram_total_gb > 0
        assert 0.0 <= snap.ram_percent <= 100.0
        assert 0.0 <= snap.cpu_percent <= 100.0
        assert snap.disk_project_free_gb > 0
        assert snap.thermal_status
    finally:
        rm.stop()


def test_operating_mode_thermal_hysteresis_and_battery(vortex_settings: VortexSettings) -> None:
    bus = EventBus()
    lifecycle = LifecycleManager(bus)
    rm = ResourceManager(vortex_settings, bus, lifecycle)
    try:
        lifecycle.start_monitoring()
        assert rm._evaluate_mode(gpu_temp=50.0, battery_pct=90, power_plugged=True) == OperatingMode.ACTIVE
        # Hit high temp threshold (82C)
        assert rm._evaluate_mode(gpu_temp=83.0, battery_pct=90, power_plugged=True) == OperatingMode.HIGH_TEMP
        # Inside hysteresis zone (78C > 74C resume) stays HIGH_TEMP
        assert rm._evaluate_mode(gpu_temp=78.0, battery_pct=90, power_plugged=True) == OperatingMode.HIGH_TEMP
        # Cooled to resume threshold (73C <= 74C) returns to ACTIVE
        assert rm._evaluate_mode(gpu_temp=73.0, battery_pct=90, power_plugged=True) == OperatingMode.ACTIVE
        # Low battery while unplugged triggers BATTERY mode
        assert rm._evaluate_mode(gpu_temp=55.0, battery_pct=20, power_plugged=False) == OperatingMode.BATTERY
    finally:
        rm.stop()
