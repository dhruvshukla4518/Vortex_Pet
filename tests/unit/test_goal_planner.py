"""Unit tests for natural-language GoalPlanner and DAG cycle detection."""

from __future__ import annotations

from datetime import date

import pytest

from modules.goals.engine import validate_task_dag
from modules.goals.planner import GoalPlanner


def test_goal_planner_builds_structured_plan() -> None:
    planner = GoalPlanner()
    plan = planner.build_plan(
        "Complete my Python project within 7 days.",
        goal_uid="goal_test1",
        start=date(2026, 12, 8),
    )
    assert plan.domain == "coding"
    assert plan.target_date == date(2026, 12, 15)
    assert len(plan.milestones) == 3
    assert len(plan.tasks) >= 4
    order = validate_task_dag([(t.task_uid, t.dependencies) for t in plan.tasks])
    assert len(order) == len(plan.tasks)


def test_validate_task_dag_rejects_cycles_and_missing_deps() -> None:
    with pytest.raises(ValueError, match="Circular dependency"):
        validate_task_dag([("t1", ["t2"]), ("t2", ["t1"])])
    with pytest.raises(ValueError, match="missing task"):
        validate_task_dag([("t1", ["nonexistent"])])
