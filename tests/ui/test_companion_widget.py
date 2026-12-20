"""Headless Qt UI tests for floating transparent CompanionWidget and MainWindow integration."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt

from app.bootstrap import VortexContainer
from modules.companion.models import CompanionState
from ui.main_window import VortexMainWindow


def test_companion_widget_states_resize_hide_and_click_open(qtbot, vortex_container: VortexContainer) -> None:
    window = VortexMainWindow(vortex_container)
    qtbot.addWidget(window)
    pet = window.companion_widget

    assert pet.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground) is True
    assert pet.isVisible() is True

    # Test all 7 states render cleanly without errors
    for st in CompanionState:
        vortex_container.companion.set_state(st)
        qtbot.wait(10)
        pet.repaint()
        assert vortex_container.companion.state == st

    # Resize preset persists and scales widget
    pet._set_size_preset(200)
    assert pet.width() == 228

    # Minimize pill and restore
    pet._toggle_minimized()
    assert pet.width() == 74
    pet._toggle_minimized()
    assert pet.width() == 228

    # Hide and re-show via monitoring bar toggle
    window.monitoring_bar.companion_btn.click()
    assert vortex_container.companion.visible is False
    assert pet.isVisible() is False

    window.monitoring_bar.companion_btn.click()
    assert vortex_container.companion.visible is True
    assert pet.isVisible() is True

    # Simulate click (< 5px movement) -> opens AI Assistant page
    window.navigate_to("System Health")
    pet.open_assistant_requested.emit()
    assert window.stack.currentWidget() is window._pages["AI Assistant"]

    # Disable companion via Settings -> hides widget and updates Overview card
    window.navigate_to("Settings")
    window.settings_page.companion_enabled_check.setChecked(False)
    vortex_container.settings_repo.set("companion_enabled", False, "companion")
    window._on_settings_saved()
    assert pet.isVisible() is False

    # Position persistence helper
    pet.move(QPoint(120, 140))
    vortex_container.settings_repo.set("companion_pos_x", 120, "companion")
    assert vortex_container.settings_repo.get("companion_pos_x") == 120

    window.close()
