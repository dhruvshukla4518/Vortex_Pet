"""APScheduler coordinator for periodic, report, cleanup, and goal recovery jobs."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger("vortex.scheduler")


class SchedulerManager:
    """Thin, safe wrapper around APScheduler BackgroundScheduler."""

    def __init__(self) -> None:
        self._scheduler = BackgroundScheduler()
        self._started = False

    def start(self) -> None:
        if not self._started:
            self._scheduler.start()
            self._started = True
            logger.info("Background scheduler started")

    def shutdown(self) -> None:
        if self._started:
            self._scheduler.shutdown(wait=False)
            self._started = False
            logger.info("Background scheduler shut down")

    def add_interval_job(
        self,
        job_id: str,
        func: Callable[..., Any],
        seconds: int,
        replace_existing: bool = True,
    ) -> None:
        self._scheduler.add_job(
            func,
            trigger=IntervalTrigger(seconds=seconds),
            id=job_id,
            replace_existing=replace_existing,
            coalesce=True,
            max_instances=1,
        )

    def schedule_daily_job(
        self,
        job_id: str,
        func: Callable[..., Any],
        hh_mm: str,
    ) -> datetime | None:
        hour_str, min_str = hh_mm.split(":", 1)
        job = self._scheduler.add_job(
            func,
            trigger=CronTrigger(hour=int(hour_str), minute=int(min_str)),
            id=job_id,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        return getattr(job, "next_run_time", None)

    def remove_job(self, job_id: str) -> None:
        if self._scheduler.get_job(job_id) is not None:
            self._scheduler.remove_job(job_id)

    def get_next_run_time(self, job_id: str) -> datetime | None:
        job = self._scheduler.get_job(job_id)
        return getattr(job, "next_run_time", None) if job else None

    def list_jobs(self) -> list[dict[str, str]]:
        return [
            {
                "id": job.id,
                "next_run_time": job.next_run_time.isoformat() if job.next_run_time else "Paused",
            }
            for job in self._scheduler.get_jobs()
        ]
