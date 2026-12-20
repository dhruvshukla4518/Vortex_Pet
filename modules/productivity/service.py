"""Transparent daily & weekly Productivity Intelligence with explicit formulas (never fabricated)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from database.engine import DatabaseManager
from database.models.entities import DailyInsight, Goal, GoalTask, MemoryEntry
from database.repositories.activity_repo import ActivityRepository, ActivitySummary


@dataclass(slots=True)
class DailyAnalysisResult:
    target_date: date
    metrics: dict[str, float | int]
    formulas: dict[str, str]
    went_well: str
    completed_summary: str
    incomplete_summary: str
    improvements: str
    goals_attention: list[str]
    patterns_noticed: list[str]
    priorities_tomorrow: str
    user_corrected: bool = False


class ProductivityAnalyticsService:
    """Computes transparent productivity analyses from observed sessions, goals, and learning logs."""

    def __init__(self, db: DatabaseManager, activity_repo: ActivityRepository) -> None:
        self._db = db
        self._activity_repo = activity_repo

    def analyze_day(
        self, target_date: date | None = None, *, force_recompute: bool = False
    ) -> DailyAnalysisResult:
        day = target_date or datetime.now().astimezone().date()

        if not force_recompute:
            with self._db.session() as session:
                existing = session.query(DailyInsight).filter(DailyInsight.insight_date == day).first()
                if existing is not None and existing.user_corrected:
                    return DailyAnalysisResult(
                        target_date=day,
                        metrics=json.loads(existing.metrics_json),
                        formulas=json.loads(existing.formulas_json),
                        went_well=existing.went_well,
                        completed_summary=existing.completed_summary,
                        incomplete_summary=existing.incomplete_summary,
                        improvements=existing.improvements,
                        goals_attention=[],
                        patterns_noticed=[],
                        priorities_tomorrow=existing.priorities_tomorrow,
                        user_corrected=True,
                    )

        act: ActivitySummary = self._activity_repo.get_summary_for_date(day)
        active_min = round(act.total_active_seconds / 60.0, 1)
        idle_min = round(act.total_idle_seconds / 60.0, 1)
        prod_min = round(act.productive_seconds / 60.0, 1)
        learning_min = round(act.by_category.get("Learning", 0) / 60.0, 1)
        focus_ratio_pct = (
            round((act.productive_seconds / act.total_active_seconds) * 100.0, 1)
            if act.total_active_seconds > 0
            else 0.0
        )
        active_hours = act.total_active_seconds / 3600.0
        switch_rate = round(act.switch_count / active_hours, 1) if active_hours >= 0.1 else float(act.switch_count)

        with self._db.session() as session:
            active_goals = session.query(Goal).filter(Goal.status == "ACTIVE").all()
            completed_today = session.query(GoalTask).filter(GoalTask.status == "Completed").all()
            completed_today = [
                t
                for t in completed_today
                if t.completed_at is not None and t.completed_at.astimezone().date() == day
            ]
            pending_tasks = session.query(GoalTask).filter(GoalTask.status != "Completed").all()
            learning_mems = (
                session.query(MemoryEntry)
                .filter(MemoryEntry.category == "learning_progress", MemoryEntry.deleted_at.is_(None))
                .all()
            )

        total_goal_tasks = len(completed_today) + len(pending_tasks)
        task_completion_pct = (
            round((len(completed_today) / total_goal_tasks) * 100.0, 1) if total_goal_tasks > 0 else 0.0
        )

        metrics = {
            "productive_minutes": prod_min,
            "active_minutes": active_min,
            "idle_minutes": idle_min,
            "learning_minutes": learning_min,
            "focus_ratio_percent": focus_ratio_pct,
            "app_switches": act.switch_count,
            "switches_per_hour": switch_rate,
            "tasks_completed_today": len(completed_today),
            "tasks_pending": len(pending_tasks),
            "task_completion_rate_percent": task_completion_pct,
            "learning_notes_count": len(learning_mems),
        }
        formulas = {
            "focus_ratio_percent": (
                f"({act.productive_seconds}s productive / {max(1, act.total_active_seconds)}s active) * 100"
                if act.total_active_seconds > 0
                else "0.0% (no active foreground time logged today)"
            ),
            "switches_per_hour": f"{act.switch_count} switches / max(0.1h, {active_hours:.2f}h active)",
            "task_completion_rate_percent": f"{len(completed_today)} completed today / {max(1, total_goal_tasks)} tracked tasks * 100",
        }

        went_well = (
            f"Logged {prod_min:.1f} productive minutes ({focus_ratio_pct:.1f}% focus ratio) and completed {len(completed_today)} goal task(s)."
            if (prod_min > 0 or completed_today)
            else "No monitored work sessions or task completions logged yet today."
        )
        completed_summary = (
            "; ".join(t.title for t in completed_today) if completed_today else "No tasks marked Completed today."
        )
        incomplete_summary = (
            "; ".join(f"{t.title} [{t.status}]" for t in pending_tasks[:5])
            if pending_tasks
            else "No pending goal tasks."
        )

        patterns: list[str] = []
        if act.switch_count > 30 and focus_ratio_pct < 60.0:
            patterns.append(
                f"Elevated context switching ({act.switch_count} switches) paired with {focus_ratio_pct:.1f}% focus ratio."
            )
        if idle_min > active_min and active_min > 0:
            patterns.append(f"Idle duration ({idle_min:.1f}m) exceeded active duration ({active_min:.1f}m).")
        if not patterns:
            patterns.append(
                "Steady work pattern with balanced session continuity."
                if active_min > 0
                else "Insufficient session volume for pattern detection."
            )

        improvements = (
            "Batch communication/entertainment tabs into dedicated breaks to lower context switching."
            if act.switch_count > 25
            else "Keep Monitoring running during focused coding/study blocks for deeper insight."
        )
        goals_attention = [f"{g.title} ({g.progress_percent:.1f}%)" for g in active_goals]
        priorities_tomorrow = (
            "; ".join(
                f"{t.title} (due {t.deadline.isoformat() if t.deadline else 'unscheduled'})"
                for t in pending_tasks[:3]
            )
            if pending_tasks
            else "Define tomorrow's primary goal in Goals & Projects."
        )

        with self._db.session() as session:
            row = session.query(DailyInsight).filter(DailyInsight.insight_date == day).first()
            if row is None:
                row = DailyInsight(
                    insight_date=day,
                    metrics_json=json.dumps(metrics),
                    formulas_json=json.dumps(formulas),
                    went_well=went_well,
                    completed_summary=completed_summary,
                    incomplete_summary=incomplete_summary,
                    improvements=improvements,
                    priorities_tomorrow=priorities_tomorrow,
                    user_corrected=False,
                )
                session.add(row)
            else:
                row.metrics_json = json.dumps(metrics)
                row.formulas_json = json.dumps(formulas)
                row.went_well = went_well
                row.completed_summary = completed_summary
                row.incomplete_summary = incomplete_summary
                row.improvements = improvements
                row.priorities_tomorrow = priorities_tomorrow

        return DailyAnalysisResult(
            target_date=day,
            metrics=metrics,
            formulas=formulas,
            went_well=went_well,
            completed_summary=completed_summary,
            incomplete_summary=incomplete_summary,
            improvements=improvements,
            goals_attention=goals_attention,
            patterns_noticed=patterns,
            priorities_tomorrow=priorities_tomorrow,
            user_corrected=False,
        )

    def save_user_correction(
        self,
        target_date: date,
        *,
        went_well: str,
        improvements: str,
        priorities_tomorrow: str,
    ) -> DailyInsight:
        with self._db.session() as session:
            row = session.query(DailyInsight).filter(DailyInsight.insight_date == target_date).first()
            if row is None:
                raise ValueError(f"No insight generated yet for {target_date.isoformat()}")
            row.went_well = went_well.strip()
            row.improvements = improvements.strip()
            row.priorities_tomorrow = priorities_tomorrow.strip()
            row.user_corrected = True
            return row

    def analyze_weekly(self, end_date: date | None = None) -> dict[str, object]:
        end = end_date or datetime.now().astimezone().date()
        days = [end - timedelta(days=offset) for offset in range(6, -1, -1)]
        daily_rows = []
        tot_prod = 0
        tot_act = 0
        tot_switches = 0
        for d in days:
            s = self._activity_repo.get_summary_for_date(d)
            tot_prod += s.productive_seconds
            tot_act += s.total_active_seconds
            tot_switches += s.switch_count
            daily_rows.append(
                {
                    "date": d.isoformat(),
                    "productive_min": round(s.productive_seconds / 60.0, 1),
                    "active_min": round(s.total_active_seconds / 60.0, 1),
                    "switches": s.switch_count,
                }
            )
        return {
            "start_date": days[0].isoformat(),
            "end_date": end.isoformat(),
            "total_productive_minutes": round(tot_prod / 60.0, 1),
            "total_active_minutes": round(tot_act / 60.0, 1),
            "total_switches": tot_switches,
            "weekly_focus_ratio_percent": round((tot_prod / tot_act) * 100.0, 1) if tot_act > 0 else 0.0,
            "formula": f"({tot_prod}s productive / {max(1, tot_act)}s active) * 100",
            "days": daily_rows,
        }
