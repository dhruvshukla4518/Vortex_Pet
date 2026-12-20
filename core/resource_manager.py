"""Hardware detection, live resource monitoring, and thermal/battery-aware throttling."""

from __future__ import annotations

import logging
import platform
import threading
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

import psutil

from app.config import VortexSettings
from core.event_bus import EventBus
from core.lifecycle import LifecycleManager, OperatingMode

logger = logging.getLogger("vortex.resource_manager")

HEAVY_APP_PROCESS_NAMES = {
    "code.exe",
    "devenv.exe",
    "pycharm64.exe",
    "blender.exe",
    "obs64.exe",
    "davinci_resolve.exe",
}


@dataclass(slots=True)
class HardwareProfile:
    """Static hardware & OS profile discovered on startup."""

    os_caption: str
    os_version: str
    os_build: str
    architecture: str
    cpu_name: str
    physical_cores: int
    logical_cores: int
    ram_total_gb: float
    gpu_available: bool
    gpu_name: str
    gpu_vram_total_mib: int
    gpu_driver_version: str
    cpu_thermal_available: bool
    gpu_thermal_available: bool


@dataclass(slots=True)
class ResourceSnapshot:
    """Point-in-time hardware telemetry snapshot."""

    timestamp: str
    cpu_percent: float
    ram_percent: float
    ram_used_gb: float
    ram_total_gb: float
    gpu_available: bool
    gpu_name: str
    gpu_util_percent: float | None
    gpu_vram_used_mib: int | None
    gpu_vram_total_mib: int | None
    gpu_temp_c: float | None
    cpu_temp_c: float | None
    thermal_status: str
    disk_project_free_gb: float
    disk_project_percent: float
    disk_system_free_gb: float
    battery_percent: int | None
    power_plugged: bool | None
    operating_mode: str
    heavy_app_detected: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _read_windows_os_details() -> tuple[str, str, str]:
    """Read accurate Windows version/build without blocking external shells."""
    caption = f"{platform.system()} {platform.release()}"
    version = platform.version()
    build = platform.version().split(".")[-1] if "." in platform.version() else ""
    if platform.system() == "Windows":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
            ) as key:
                prod, _ = winreg.QueryValueEx(key, "ProductName")
                disp, _ = winreg.QueryValueEx(key, "DisplayVersion")
                curr_build, _ = winreg.QueryValueEx(key, "CurrentBuildNumber")
                caption = f"{prod} ({disp})"
                build = str(curr_build)
        except OSError:
            pass
    return caption, version, build


def _read_cpu_name() -> str:
    """Read human-readable CPU brand string from Windows registry or platform."""
    if platform.system() == "Windows":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                return str(name).strip()
        except OSError:
            pass
    return platform.processor() or "Unknown CPU"


class ResourceManager:
    """Probes CPU, RAM, NVIDIA RTX GPU/VRAM/Temp, disk, and battery off the UI thread."""

    def __init__(
        self,
        settings: VortexSettings,
        event_bus: EventBus,
        lifecycle: LifecycleManager,
    ) -> None:
        self._settings = settings
        self._bus = event_bus
        self._lifecycle = lifecycle
        self._nvml_initialized = False
        self._nvml_module: Any = None
        self._nvml_handle: Any = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._latest_snapshot: ResourceSnapshot | None = None

        self._init_nvml()
        self._profile = self._build_hardware_profile()
        # Prime psutil cpu_percent non-blocking baseline
        psutil.cpu_percent(interval=None)

    def _init_nvml(self) -> None:
        try:
            import pynvml

            pynvml.nvmlInit()
            count = pynvml.nvmlDeviceGetCount()
            if count > 0:
                self._nvml_module = pynvml
                self._nvml_handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                self._nvml_initialized = True
                logger.info("NVML initialized for GPU index 0")
        except Exception as exc:
            logger.info("NVML unavailable; falling back without NVIDIA telemetry: %s", exc)
            self._nvml_initialized = False

    def _build_hardware_profile(self) -> HardwareProfile:
        caption, version, build = _read_windows_os_details()
        mem = psutil.virtual_memory()
        gpu_name = "Unavailable"
        vram_total_mib = 0
        driver_ver = "N/A"
        gpu_temp_ok = False

        if self._nvml_initialized and self._nvml_module and self._nvml_handle:
            try:
                raw_name = self._nvml_module.nvmlDeviceGetName(self._nvml_handle)
                gpu_name = raw_name.decode("utf-8") if isinstance(raw_name, bytes) else str(raw_name)
                mem_info = self._nvml_module.nvmlDeviceGetMemoryInfo(self._nvml_handle)
                vram_total_mib = int(mem_info.total // (1024 * 1024))
                raw_drv = self._nvml_module.nvmlSystemGetDriverVersion()
                driver_ver = raw_drv.decode("utf-8") if isinstance(raw_drv, bytes) else str(raw_drv)
                _ = self._nvml_module.nvmlDeviceGetTemperature(
                    self._nvml_handle,
                    self._nvml_module.NVML_TEMPERATURE_GPU,
                )
                gpu_temp_ok = True
            except Exception as exc:
                logger.warning("NVML profile query error: %s", exc)

        cpu_thermal_ok = self._probe_cpu_temp_c() is not None
        return HardwareProfile(
            os_caption=caption,
            os_version=version,
            os_build=build,
            architecture=platform.machine(),
            cpu_name=_read_cpu_name(),
            physical_cores=psutil.cpu_count(logical=False) or 1,
            logical_cores=psutil.cpu_count(logical=True) or 1,
            ram_total_gb=round(mem.total / (1024**3), 2),
            gpu_available=self._nvml_initialized,
            gpu_name=gpu_name,
            gpu_vram_total_mib=vram_total_mib,
            gpu_driver_version=driver_ver,
            cpu_thermal_available=cpu_thermal_ok,
            gpu_thermal_available=gpu_temp_ok,
        )

    def _probe_cpu_temp_c(self) -> float | None:
        """Read CPU temperature only when OS sensors allow unprivileged access."""
        sensors_fn = getattr(psutil, "sensors_temperatures", None)
        if not sensors_fn:
            return None
        try:
            temps = sensors_fn()
            for entries in temps.values():
                if entries:
                    return float(entries[0].current)
        except Exception:
            return None
        return None

    def _detect_heavy_foreground_or_dev_app(self) -> str | None:
        """Quick check for heavy apps so VORTEX yields CPU/GPU cleanly."""
        try:
            for proc in psutil.process_iter(["name"]):
                name = (proc.info.get("name") or "").lower()
                if name in HEAVY_APP_PROCESS_NAMES:
                    return name
        except Exception:
            pass
        return None

    @property
    def profile(self) -> HardwareProfile:
        return self._profile

    @property
    def latest_snapshot(self) -> ResourceSnapshot | None:
        with self._lock:
            return self._latest_snapshot

    def sample(self) -> ResourceSnapshot:
        """Collect a fresh hardware snapshot and evaluate operating mode transitions."""
        mem = psutil.virtual_memory()
        cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)

        proj_drive = str(self._settings.root_dir.anchor or self._settings.root_dir)
        proj_disk = psutil.disk_usage(proj_drive)
        sys_disk = psutil.disk_usage("C:\\")

        gpu_util: float | None = None
        vram_used: int | None = None
        vram_total: int | None = self._profile.gpu_vram_total_mib or None
        gpu_temp: float | None = None
        gpu_name = self._profile.gpu_name

        if self._nvml_initialized and self._nvml_module and self._nvml_handle:
            try:
                util = self._nvml_module.nvmlDeviceGetUtilizationRates(self._nvml_handle)
                gpu_util = float(util.gpu)
                mem_info = self._nvml_module.nvmlDeviceGetMemoryInfo(self._nvml_handle)
                vram_used = int(mem_info.used // (1024 * 1024))
                vram_total = int(mem_info.total // (1024 * 1024))
                gpu_temp = float(
                    self._nvml_module.nvmlDeviceGetTemperature(
                        self._nvml_handle,
                        self._nvml_module.NVML_TEMPERATURE_GPU,
                    )
                )
            except Exception as exc:
                logger.warning("NVML telemetry read failed: %s", exc)

        cpu_temp = self._probe_cpu_temp_c()
        if gpu_temp is not None and cpu_temp is not None:
            thermal_status = f"GPU {gpu_temp:.0f}°C | CPU {cpu_temp:.0f}°C"
        elif gpu_temp is not None:
            thermal_status = f"GPU {gpu_temp:.0f}°C (CPU WMI restricted)"
        else:
            thermal_status = "Unavailable (OS sensor restricted)"

        battery_pct: int | None = None
        power_plugged: bool | None = None
        try:
            bat = psutil.sensors_battery()
            if bat is not None:
                battery_pct = int(round(bat.percent))
                power_plugged = bool(bat.power_plugged)
        except Exception:
            pass

        heavy_app = self._detect_heavy_foreground_or_dev_app()
        mode = self._evaluate_mode(gpu_temp=gpu_temp, battery_pct=battery_pct, power_plugged=power_plugged)

        snapshot = ResourceSnapshot(
            timestamp=datetime.now().astimezone().isoformat(timespec="seconds"),
            cpu_percent=cpu_pct,
            ram_percent=round(float(mem.percent), 1),
            ram_used_gb=round(mem.used / (1024**3), 2),
            ram_total_gb=round(mem.total / (1024**3), 2),
            gpu_available=self._nvml_initialized,
            gpu_name=gpu_name,
            gpu_util_percent=gpu_util,
            gpu_vram_used_mib=vram_used,
            gpu_vram_total_mib=vram_total,
            gpu_temp_c=gpu_temp,
            cpu_temp_c=cpu_temp,
            thermal_status=thermal_status,
            disk_project_free_gb=round(proj_disk.free / (1024**3), 2),
            disk_project_percent=round(float(proj_disk.percent), 1),
            disk_system_free_gb=round(sys_disk.free / (1024**3), 2),
            battery_percent=battery_pct,
            power_plugged=power_plugged,
            operating_mode=mode.value,
            heavy_app_detected=heavy_app,
        )
        with self._lock:
            self._latest_snapshot = snapshot
        self._bus.publish("resource.snapshot", snapshot.to_dict(), source="resource_manager")
        return snapshot

    def _evaluate_mode(
        self,
        *,
        gpu_temp: float | None,
        battery_pct: int | None,
        power_plugged: bool | None,
    ) -> OperatingMode:
        """Apply thermal hysteresis and battery rules cleanly."""
        current_mode = self._lifecycle.operating_mode
        if gpu_temp is not None:
            if gpu_temp >= self._settings.gpu_temp_high_c:
                return self._lifecycle.set_operating_mode(
                    OperatingMode.HIGH_TEMP,
                    reason=f"GPU temperature {gpu_temp:.0f}C >= {self._settings.gpu_temp_high_c:.0f}C",
                )
            if current_mode == OperatingMode.HIGH_TEMP and gpu_temp > self._settings.gpu_temp_resume_c:
                return current_mode

        if (
            power_plugged is False
            and battery_pct is not None
            and battery_pct <= self._settings.battery_low_percent
        ):
            return self._lifecycle.set_operating_mode(
                OperatingMode.BATTERY,
                reason=f"On battery at {battery_pct}% <= {self._settings.battery_low_percent}%",
            )

        if not self._lifecycle.is_monitoring:
            return self._lifecycle.set_operating_mode(OperatingMode.IDLE, reason="Monitoring not running")

        if current_mode in (OperatingMode.HIGH_TEMP, OperatingMode.BATTERY, OperatingMode.IDLE):
            return self._lifecycle.set_operating_mode(OperatingMode.ACTIVE, reason="Nominal monitoring")
        return current_mode

    def start_background_polling(self) -> None:
        """Start the lightweight background telemetry loop."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="VortexResourceMonitor", daemon=True)
        self._thread.start()

    def _run_loop(self) -> None:
        interval_sec = max(1.0, self._settings.polling_interval_ms / 1000.0)
        while not self._stop_event.is_set():
            try:
                self.sample()
            except Exception as exc:
                logger.exception("Resource sampling failure: %s", exc)
            self._stop_event.wait(interval_sec)

    def stop(self) -> None:
        """Stop background polling and release NVML cleanly."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        if self._nvml_initialized and self._nvml_module:
            try:
                self._nvml_module.nvmlShutdown()
            except Exception:
                pass
            self._nvml_initialized = False
