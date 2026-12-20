"""Performance benchmarks measuring actual cold-start latency, idle RSS/CPU, and SQLite throughput."""

from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path

import psutil

from app.bootstrap import bootstrap_application
from app.config import VortexSettings


def test_real_host_startup_idle_overhead_and_sqlite_throughput(tmp_path: Path) -> None:
    proc = psutil.Process(os.getpid())
    rss_before = proc.memory_info().rss

    settings = VortexSettings(
        root_dir=Path(__file__).resolve().parents[2],
        data_dir=tmp_path / "data",
        reports_dir=tmp_path / "reports",
        logs_dir=tmp_path / "logs",
        secrets_dir=tmp_path / "secrets",
        workspace_dir=tmp_path / "workspace",
    )

    t0 = time.perf_counter()
    container = bootstrap_application(
        settings,
        start_scheduler=False,
        start_resource_polling=False,
        start_activity_polling=False,
        start_screen_polling=False,
    )
    startup_sec = time.perf_counter() - t0

    try:
        # Idle CPU & RSS sample while STOPPED
        proc.cpu_percent(interval=None)
        time.sleep(0.25)
        idle_cpu_pct = proc.cpu_percent(interval=None)
        rss_after = proc.memory_info().rss
        rss_delta_mb = (rss_after - rss_before) / (1024 * 1024)

        # SQLite throughput: write & query 100 activity records + search memory
        t_db0 = time.perf_counter()
        now = datetime.now().astimezone()
        for i in range(100):
            container.activity_repo.create_session(
                started_at=now,
                process_name="Code.exe",
                window_title=f"Module_{i}.py",
                category="Programming",
                project_id=None,
                is_excluded=False,
                confidence=0.9,
            )
        rows = container.activity_repo.recent_sessions(limit=100)
        db_elapsed_sec = time.perf_counter() - t_db0

        print(
            f"[PERF MEASURED] startup={startup_sec:.3f}s | idle_cpu={idle_cpu_pct:.1f}% | "
            f"rss_delta={rss_delta_mb:.1f} MiB | db_100_ops={db_elapsed_sec:.3f}s"
        )

        assert len(rows) == 100
        assert startup_sec < 10.0
        assert rss_delta_mb < 300.0
        assert db_elapsed_sec < 5.0
    finally:
        container.shutdown()
