"""Unit tests for transparent ProductivityAnalyticsService formulas and user overrides."""

from __future__ import annotations

from datetime import datetime

from app.bootstrap import VortexContainer


def test_productivity_analytics_exposes_exact_formulas_and_overrides(
    vortex_container: VortexContainer,
) -> None:
    now = datetime.now().astimezone()
    sid = vortex_container.activity_repo.create_session(
        started_at=now,
        process_name="Code.exe",
        window_title="VORTEX",
        category="Programming",
        project_id=None,
        is_excluded=False,
        confidence=0.92,
    )
    vortex_container.activity_repo.extend_session(
        sid, ended_at=now, add_active_seconds=1800, add_idle_seconds=300, is_switch=True
    )

    res = vortex_container.analytics.analyze_day(now.date())
    assert res.metrics["productive_minutes"] == 30.0
    assert res.metrics["focus_ratio_percent"] == 100.0
    assert "1800s productive" in res.formulas["focus_ratio_percent"]

    vortex_container.analytics.save_user_correction(
        now.date(),
        went_well="User-corrected: shipped Phase 7 cleanly",
        improvements="Take short breaks",
        priorities_tomorrow="Run E2E verification",
    )
    reloaded = vortex_container.analytics.analyze_day(now.date(), force_recompute=False)
    assert reloaded.user_corrected is True
    assert "shipped Phase 7" in reloaded.went_well
