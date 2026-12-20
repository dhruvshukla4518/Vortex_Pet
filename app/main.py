"""VORTEX 1.0 Desktop Application Entry Point (manual startup)."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.bootstrap import bootstrap_application
from ui.main_window import VortexMainWindow


def main() -> int:
    """Launch VORTEX desktop companion manually."""
    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("VORTEX")
    qt_app.setOrganizationName("VORTEX")

    # Optional migration if legacy v0.1 database exists in workspace root
    legacy_db = Path(__file__).resolve().parent.parent / "data" / "vortex_local.db"
    container = bootstrap_application(legacy_v01_db=legacy_db if legacy_db.exists() else None)
    window = VortexMainWindow(container)
    window.show()

    exit_code = qt_app.exec()
    if not window._shutdown_called:
        container.shutdown()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
