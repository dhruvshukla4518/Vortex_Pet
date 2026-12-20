"""Integration tests for verified desktop automation execution, isolated sandbox, and LIFO rollback."""

from __future__ import annotations

from app.bootstrap import VortexContainer
from modules.automation.service import DesktopAutomationService


def test_reminder_verification_and_lifo_rollback(vortex_container: VortexContainer) -> None:
    auto = vortex_container.automation

    req_out = auto.request_action("reminder.create", {"text": "Prepare VORTEX demo", "due": "18:00"})
    assert req_out.status == "AWAITING_CONFIRMATION"
    assert req_out.confirmation_request is not None

    exec_out = auto.confirm_and_execute(req_out.confirmation_request.token_id)
    assert exec_out.status == "EXECUTED"
    assert exec_out.verification is not None and exec_out.verification.verified is True
    assert vortex_container.rollback_manager.pending_depth() == 1

    # Confirm reminder exists in persistent MemoryService
    hits = vortex_container.memory.search("Prepare VORTEX demo")
    assert len(hits) >= 1

    # LIFO rollback soft-deletes it and updates AutomationAction status
    rb = auto.rollback_last()
    assert rb.success is True
    assert vortex_container.rollback_manager.pending_depth() == 0
    hits_after = vortex_container.memory.search("Prepare VORTEX demo")
    assert all("Prepare VORTEX demo" not in h.content for h in hits_after)


def test_python_sandbox_executes_safe_math_and_allowlisted_launcher_mock(
    vortex_container: VortexContainer,
) -> None:
    auto = vortex_container.automation

    # Safe Python sandbox snippet
    s_req = auto.request_action(
        "python.sandbox",
        {"code": "import math, json\nprint(json.dumps({'root': int(math.sqrt(144))}))"},
    )
    assert s_req.confirmation_request is not None
    s_exec = auto.confirm_and_execute(s_req.confirmation_request.token_id)
    assert s_exec.status == "EXECUTED"
    assert s_exec.result is not None
    assert '{"root": 12}' in s_exec.result["stdout"]

    # Mock launcher avoids spawning external Notepad GUI during tests while still exercising Verification
    launched: list[list[str]] = []

    def mock_launcher(argv: list[str]) -> int:
        launched.append(argv)
        return 4242

    mocked_service = DesktopAutomationService(
        vortex_container.settings,
        vortex_container.event_bus,
        vortex_container.db,
        vortex_container.settings_repo,
        vortex_container.memory,
        vortex_container.policy_engine,
        vortex_container.confirmation_gate,
        vortex_container.action_verifier,
        vortex_container.rollback_manager,
        vortex_container.audit,
        process_launcher=mock_launcher,
    )
    app_req = mocked_service.request_action("app.launch_allowlisted", {"app_id": "notepad"})
    assert app_req.confirmation_request is not None
    app_exec = mocked_service.confirm_and_execute(app_req.confirmation_request.token_id)
    assert app_exec.status == "EXECUTED"
    assert launched == [["notepad.exe"]]
    assert app_exec.verification is not None and app_exec.verification.verified is True
