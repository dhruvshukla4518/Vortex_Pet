"""Unit tests for CleanupManager safety boundaries and verified-cycle lifecycle."""

from __future__ import annotations

import pytest

from app.bootstrap import VortexContainer


def test_cleanup_refuses_paths_outside_temp_and_preserves_unverified(
    vortex_container: VortexContainer,
) -> None:
    mgr = vortex_container.cleanup
    report_file = vortex_container.settings.resolved_reports_dir / "keep_me.html"
    report_file.write_text("<html>report</html>", encoding="utf-8")

    # Never allow registering or deleting reports / permanent data
    with pytest.raises(PermissionError):
        mgr.register_artifact("cyc_bad", report_file)
    assert report_file.exists()

    # Failed processing preserves temp evidence for retry
    temp_fail = mgr.temp_dir / "screenshots" / "fail_1.png"
    temp_fail.parent.mkdir(parents=True, exist_ok=True)
    temp_fail.write_bytes(b"pngdata")
    mgr.register_artifact("cyc_fail", temp_fail)
    mgr.mark_cycle_verified("cyc_fail", verified=False, verification_ref="ocr_error")
    res_fail = mgr.purge_verified_cycle("cyc_fail")
    assert res_fail["status"] == "PRESERVED_FOR_RETRY"
    assert temp_fail.exists()

    # Verified processing deletes temp artifact and logs cleanup
    temp_ok = mgr.temp_dir / "screenshots" / "ok_1.png"
    temp_ok.write_bytes(b"pngdata123")
    mgr.register_artifact("cyc_ok", temp_ok)
    mgr.mark_cycle_verified("cyc_ok", verified=True, verification_ref="verified_ok")
    res_ok = mgr.purge_verified_cycle("cyc_ok")
    assert res_ok["status"] == "COMPLETED"
    assert res_ok["files_deleted"] == 1
    assert not temp_ok.exists()
    assert report_file.exists()

    logs = mgr.recent_logs()
    assert len(logs) >= 2
