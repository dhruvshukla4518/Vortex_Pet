"""Safe online SQLite backup CLI wrapper for VORTEX 1.0."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def main() -> int:
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))

    from app.config import VortexSettings
    from database.engine import DatabaseManager

    parser = argparse.ArgumentParser(description="Create an online SQLite backup of VORTEX database.")
    parser.add_argument("--label", default="", help="Optional backup label")
    args = parser.parse_args()

    cfg = VortexSettings()
    if not cfg.db_path.exists():
        print(f"Database file not found at {cfg.db_path}. Launch VORTEX once first.")
        return 1

    db = DatabaseManager(cfg.db_path, cfg.backups_dir)
    dest = db.backup(label=args.label or None)
    print(f"Backup created cleanly: {dest} ({dest.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
