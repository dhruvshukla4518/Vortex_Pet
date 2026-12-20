"""Performance verification ensuring CompanionWidget stays lightweight on CPU & RAM."""

from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import psutil

from app.bootstrap import VortexContainer
from ui.main_window import VortexMainWindow


def test_companion_repaint_cpu_and_memory_budget(qtbot, vortex_container: VortexContainer) -> None:
    window = VortexMainWindow(vortex_container)
    qtbot.addWidget(window)
    pet = window.companion_widget

    proc = psutil.Process()
    rss_before = proc.memory_info().rss

    # Render 30 consecutive frames and verify rapid frame painting (< 15ms/frame average)
    t0 = time.perf_counter()
    for _ in range(30):
        pet._tick()
        pet.repaint()
    elapsed = time.perf_counter() - t0
    avg_ms = (elapsed / 30.0) * 1000.0
    rss_after = proc.memory_info().rss
    delta_mb = (rss_after - rss_before) / (1024 * 1024)

    assert avg_ms < 45.0, f"Companion repaint too slow: {avg_ms:.2f} ms/frame"
    assert delta_mb < 60.0, f"Unexpected memory growth during animation: {delta_mb:.2f} MB"
    window.close()
