"""VORTEX 1.0 Host Preflight Diagnostic Utility (read-only checks, zero downloads)."""

from __future__ import annotations

import platform
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def main() -> int:
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))

    from app.config import VortexSettings
    from core.event_bus import EventBus
    from core.lifecycle import LifecycleManager
    from core.resource_manager import ResourceManager
    from modules.ai_engine.ollama_client import OllamaClient
    from modules.screen_intelligence.service import locate_tesseract_binary

    cfg = VortexSettings()
    bus = EventBus()
    lifecycle = LifecycleManager(bus)
    rm = ResourceManager(cfg, bus, lifecycle)
    profile = rm.profile
    snap = rm.sample()

    ollama = OllamaClient(cfg.ollama_base_url)
    ollama_ok, models, ollama_err = ollama.check_health(profile)
    tess_bin = locate_tesseract_binary()
    client_json = cfg.gmail_oauth_client_path

    print("=== VORTEX 1.0 HOST PREFLIGHT CHECK ===")
    print(f"OS           : {profile.os_caption} | Build {profile.os_build} ({platform.machine()})")
    print(f"Python       : {sys.version.split()[0]} ({sys.executable})")
    print(f"CPU          : {profile.cpu_name} ({profile.physical_cores}C / {profile.logical_cores}T)")
    print(f"RAM          : {profile.ram_total_gb:.2f} GB")
    print(f"GPU / VRAM   : {profile.gpu_name} ({profile.gpu_vram_total_mib} MiB)")
    print(f"GPU Temp     : {snap.gpu_temp_c if snap.gpu_temp_c is not None else 'N/A'} C | {snap.thermal_status}")
    print(f"Disk Free    : {snap.disk_project_free_gb:.2f} GB ({cfg.root_dir})")
    print(f"Tesseract    : {tess_bin or 'NOT INSTALLED (optional for OCR; install UB-Mannheim Tesseract)'}")
    print(f"Ollama Daemon: {'ONLINE' if ollama_ok else 'OFFLINE'} | Models: {len(models)} | Note: {ollama_err}")
    print(f"Ollama CLI   : {shutil.which('ollama') or 'NOT IN PATH'}")
    print(f"Gmail OAuth  : {client_json or 'NOT CONFIGURED (upload Desktop client_secret.json in Settings)'}")
    print(f"Default Email: {cfg.default_report_recipient}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
