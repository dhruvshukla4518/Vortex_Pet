"""Repository for activity sessions, daily aggregates, and user corrections."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import desc

from database.engine import DatabaseManager
from database.models.entities import ActivitySession, AppUsageDaily, Project
from modules.activity.categorizer import PRODUCTIVE_CATEGORIES


@dataclass(slots=True)
class ActivitySummary:
    target_date: date
    total_active_seconds: int
    total_idle_seconds: int
    productive_seconds: int
    switch_count: int
    by_category: dict[str, int]
    by_app: dict[str, int]


class ActivityRepository:
    """Persists and queries local desktop activity sessions and daily rollups."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def list_active_projects(self) -> list[tuple[int, str, str]]:
        with self._db.session() as session:
            rows = session.query(Project).filter(Project.status == "ACTIVE").all()
            return [(r.id, r.name, r.workspace_path) for r in rows]

    def create_session(
        self,
        *,
        started_at: datetime,
        process_name: str,
        window_title: str,
        category: str,
        project_id: int | None,
        is_excluded: bool,
        confidence: float,
    ) -> int:
        row = ActivitySession(
            started_at=started_at,
            ended_at=started_at,
            duration_seconds=0,
            idle_seconds=0,
            process_name=process_name,
            window_title=window_title,
            category=category,
            project_id=project_id,
            is_excluded=is_excluded,
            evidence_source="foreground_window",
            confidence=confidence,
        )
        with self._db.session() as session:
            session.add(row)
            session.flush()
            return int(row.id)

    def extend_session(
        self,
        session_id: int,
        *,
        ended_at: datetime,
        add_active_seconds: int,
        add_idle_seconds: int,
        is_switch: bool = False,
    ) -> None:
        with self._db.session() as session:
            row = session.get(ActivitySession, session_id)
            if row is None:
                return
            row.ended_at = ended_at
            row.duration_seconds += max(0, add_active_seconds)
            row.idle_seconds += max(0, add_idle_seconds)

            effective_cat = row.user_corrected_category or row.category
            usage_day = row.started_at.astimezone().date()
            daily = (
                session.query(AppUsageDaily)
                .filter(
                    AppUsageDaily.usage_date == usage_day,
                    AppUsageDaily.process_name == row.process_name,
                    AppUsageDaily.category == effective_cat,
                )
                .first()
            )
            if daily is None:
                daily = AppUsageDaily(
                    usage_date=usage_day,
                    process_name=row.process_name,
                    category=effective_cat,
                    active_seconds=max(0, add_active_seconds),
                    idle_seconds=max(0, add_idle_seconds),
                    switch_count=1 if is_switch else 0,
                )
                session.add(daily)
            else:
                daily.active_seconds += max(0, add_active_seconds)
                daily.idle_seconds += max(0, add_idle_seconds)
                if is_switch:
                    daily.switch_count += 1

    def record_switch(self, usage_day: date, process_name: str, category: str) -> None:
        with self._db.session() as session:
            daily = (
                session.query(AppUsageDaily)
                .filter(
                    AppUsageDaily.usage_date == usage_day,
                    AppUsageDaily.process_name == process_name,
                    AppUsageDaily.category == category,
                )
                .first()
            )
            if daily is None:
                session.add(
                    AppUsageDaily(
                        usage_date=usage_day,
                        process_name=process_name,
                        category=category,
                        active_seconds=0,
                        idle_seconds=0,
                        switch_count=1,
                    )
                )
            else:
                daily.switch_count += 1

    def correct_session_category(self, session_id: int, new_category: str) -> bool:
        """Apply explicit user category correction and update daily rollup."""
        with self._db.session() as session:
            row = session.get(ActivitySession, session_id)
            if row is None:
                return False
            old_effective = row.user_corrected_category or row.category
            if old_effective == new_category:
                return True
            row.user_corrected_category = new_category
            usage_day = row.started_at.astimezone().date()

            old_daily = (
                session.query(AppUsageDaily)
                .filter(
                    AppUsageDaily.usage_date == usage_day,
                    AppUsageDaily.process_name == row.process_name,
                    AppUsageDaily.category == old_effective,
                )
                .first()
            )
            if old_daily is not None:
                old_daily.active_seconds = max(0, old_daily.active_seconds - row.duration_seconds)
                old_daily.idle_seconds = max(0, old_daily.idle_seconds - row.idle_seconds)

            new_daily = (
                session.query(AppUsageDaily)
                .filter(
                    AppUsageDaily.usage_date == usage_day,
                    AppUsageDaily.process_name == row.process_name,
                    AppUsageDaily.category == new_category,
                )
                .first()
            )
            if new_daily is None:
                session.add(
                    AppUsageDaily(
                        usage_date=usage_day,
                        process_name=row.process_name,
                        category=new_category,
                        active_seconds=row.duration_seconds,
                        idle_seconds=row.idle_seconds,
                        switch_count=1,
                    )
                )
            else:
                new_daily.active_seconds += row.duration_seconds
                new_daily.idle_seconds += row.idle_seconds
            return True

    def recent_sessions(self, limit: int = 50) -> list[ActivitySession]:
        with self._db.session() as session:
            return (
                session.query(ActivitySession)
                .order_by(desc(ActivitySession.started_at), desc(ActivitySession.id))
                .limit(limit)
                .all()
            )

    def get_summary_for_date(self, target_date: date | None = None) -> ActivitySummary:
        day = target_date or datetime.now().astimezone().date()
        by_category: dict[str, int] = {}
        by_app: dict[str, int] = {}
        total_active = 0
        total_idle = 0
        productive = 0
        switches = 0

        with self._db.session() as session:
            rows = session.query(AppUsageDaily).filter(AppUsageDaily.usage_date == day).all()
            for r in rows:
                total_active += r.active_seconds
                total_idle += r.idle_seconds
                switches += r.switch_count
                by_category[r.category] = by_category.get(r.category, 0) + r.active_seconds
                by_app[r.process_name] = by_app.get(r.process_name, 0) + r.active_seconds
                if r.category in PRODUCTIVE_CATEGORIES:
                    productive += r.active_seconds

        return ActivitySummary(
            target_date=day,
            total_active_seconds=total_active,
            total_idle_seconds=total_idle,
            productive_seconds=productive,
            switch_count=switches,
            by_category=by_category,
            by_app=by_app,
        )
