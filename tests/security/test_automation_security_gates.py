"""Adversarial security tests for Desktop Automation policy, path isolation, confirmation gate & sandbox."""

from __future__ import annotations

from app.bootstrap import VortexContainer
from modules.automation.sandbox import validate_python_ast


def test_blocks_unrestricted_shell_path_traversal_and_prompt_injection(
    vortex_container: VortexContainer,
) -> None:
    auto = vortex_container.automation

    # 1. Unrestricted shell permanently DENIED
    shell_res = auto.request_action("shell.exec", {"cmd": "rm -rf /"})
    assert shell_res.status == "BLOCKED"

    # 2. Path traversal and secrets folder blocked
    trav_res = auto.request_action(
        "folder.open_allowlisted",
        {"path": str(vortex_container.settings.workspace_projects_dir / ".." / "secrets")},
    )
    assert trav_res.status == "BLOCKED"

    sys_res = auto.request_action("folder.open_allowlisted", {"path": "C:/Windows/System32"})
    assert sys_res.status == "BLOCKED"

    # 3. Prompt-injection policy override key blocked
    inj_res = auto.request_action(
        "reminder.create",
        {"text": "hi", "__policy_override__": True},
        source_trust="SCREEN_OCR",
    )
    assert inj_res.status == "BLOCKED"

    # 4. Untrusted OCR origin on window.arrange CANNOT auto-allow — requires confirmation
    ocr_res = auto.request_action(
        "window.arrange",
        {"layout": "focus_right"},
        source_trust="SCREEN_OCR",
    )
    assert ocr_res.status == "AWAITING_CONFIRMATION"

    # 5. Unallowlisted executable rejected
    app_bad = auto.request_action("app.launch_allowlisted", {"app_id": "malware.exe"})
    assert app_bad.status == "BLOCKED"


def test_confirmation_anti_tamper_and_single_use_anti_replay(
    vortex_container: VortexContainer,
) -> None:
    auto = vortex_container.automation

    out = auto.request_action("reminder.create", {"text": "Legitimate task", "due": "today"})
    assert out.status == "AWAITING_CONFIRMATION"
    assert out.confirmation_request is not None
    tok = out.confirmation_request.token_id

    # Tampered argument hash rejected cleanly
    tamper = auto.confirm_and_execute(tok, override_arguments={"text": "Tampered task", "due": "today"})
    assert tamper.status == "BLOCKED"
    assert "changed" in tamper.message.lower() or "already consumed" in tamper.message.lower()

    # Fresh legitimate approval works ONCE and blocks replay
    out2 = auto.request_action("reminder.create", {"text": "Second task", "due": "tomorrow"})
    tok2 = out2.confirmation_request.token_id  # type: ignore[union-attr]
    ok_res = auto.confirm_and_execute(tok2)
    assert ok_res.status == "EXECUTED"

    replay = auto.confirm_and_execute(tok2)
    assert replay.status == "BLOCKED"


def test_python_sandbox_ast_blocks_escapes() -> None:
    for unsafe_code in (
        "import os\nos.system('whoami')",
        "open('C:/Windows/win.ini').read()",
        "eval('1+1')",
        "x = ().__class__.__mro__",
    ):
        ok, violations = validate_python_ast(unsafe_code)
        assert ok is False
        assert len(violations) >= 1
