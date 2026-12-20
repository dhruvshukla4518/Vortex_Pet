"""Integration tests for GoalExecutionEngine weighted progress, modes, recovery & final reports."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.bootstrap import VortexContainer


def test_goal_lifecycle_weighted_progress_and_final_report(
    vortex_container: VortexContainer,
) -> None:
    engine = vortex_container.goal_engine
    reporter = vortex_container.goal_reporter

    goal = engine.create_goal(
        "Complete my Python project within 5 days.",
        execution_mode="ASSISTED",
        start=date(2026, 12, 8),
    )
    assert goal.status == "ACTIVE"
    assert len(goal.tasks) == 5

    # Cannot complete without evidence
    first_uid = goal.tasks[0].task_uid
    with pytest.raises(ValueError, match="evidence"):
        engine.complete_task(first_uid, actual_result="", evidence=[])

    # Assisted mode requires explicit user approval before workspace modification
    outcome_unapproved = engine.execute_task(first_uid, approved_by_user=False)
    assert outcome_unapproved.executed is False
    assert outcome_unapproved.requires_confirmation is True

    outcome_approved = engine.execute_task(first_uid, approved_by_user=True)
    assert outcome_approved.executed is True
    assert outcome_approved.new_status == "Completed"

    # Weighted progress reflects exact completed task weight / total weight
    prog = engine.compute_progress(goal.goal_uid, today=date(2026, 12, 8))
    expected_pct = round((goal.tasks[0].weight / sum(t.weight for t in goal.tasks)) * 100.0, 1)
    assert prog.overall_percent == expected_pct
    assert prog.completed_tasks == 1
    assert prog.remaining_tasks == 4

    # Incomplete goal cannot be falsely verified as complete
    ver_incomplete = reporter.verify_goal_completion(goal.goal_uid)
    assert ver_incomplete.verified is False
    assert len(ver_incomplete.unmet_tasks) == 4

    # Complete remaining tasks sequentially with evidence
    for t in goal.tasks[1:]:
        engine.complete_task(
            t.task_uid,
            actual_result=f"Completed {t.title}",
            evidence=[f"verified:{t.task_uid}"],
            time_spent_minutes=20,
        )

    ver_done = reporter.verify_goal_completion(goal.goal_uid)
    assert ver_done.verified is True

    report = reporter.generate_final_report(goal.goal_uid)
    assert report.final_status == "COMPLETED"
    assert report.pdf_path is not None and report.pdf_path.exists()
    assert report.markdown_path is not None and report.markdown_path.exists()
    assert report.json_path is not None and report.json_path.exists()
    assert "Complete my Python project" in report.markdown_path.read_text(encoding="utf-8")


def test_goal_adaptive_schedule_and_shutdown_recovery(vortex_container: VortexContainer) -> None:
    engine = vortex_container.goal_engine
    goal = engine.create_goal("Learn SQL and practice daily within 4 days.", start=date(2026, 12, 1))
    first_uid = goal.tasks[0].task_uid
    engine.start_task(first_uid)

    # Simulate unexpected shutdown recovery
    recovered = engine.recover_interrupted_tasks()
    assert recovered == 1

    # Detect delays without silently changing target deadline
    orig_deadline = goal.target_date
    prop = engine.propose_schedule_adjustment(goal.goal_uid, today=date(2026, 12, 10))
    assert prop is not None and prop.suggested_shift_days >= 1

    with pytest.raises(PermissionError):
        engine.apply_schedule_adjustment(goal.goal_uid, 2, "unapproved", approved_by_user=False)

    engine.apply_schedule_adjustment(goal.goal_uid, 2, "User approved delay shift", approved_by_user=True)
    refreshed = engine.get_goal(goal.goal_uid)
    assert refreshed is not None
    assert refreshed.target_date == orig_deadline
    assert refreshed.tasks[0].deadline == goal.tasks[0].deadline + timedelta(days=2)
