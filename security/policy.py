"""Deterministic Security Policy Engine enforcing allowlists, path isolation, and prompt-injection defense."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from app.config import VortexSettings
from security.permissions import PermissionLevel, PolicyAction, RiskLevel, SecurityDecision
from security.risk_engine import RiskEngine

SourceTrust = Literal["USER_DIRECT", "SCREEN_OCR", "LLM_SUGGESTION", "UNTRUSTED_WEB"]

DEFAULT_ALLOWED_APPS: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "vscode": ["code.exe", "code.cmd"],
}

BLOCKED_TOOLS = frozenset(
    {
        "shell.exec",
        "powershell.exec",
        "cmd.exec",
        "system.delete_arbitrary",
        "registry.write",
        "secrets.read_raw",
    }
)

FORBIDDEN_SYSTEM_PATHS = (
    Path("C:/Windows"),
    Path("C:/Program Files"),
    Path("C:/Program Files (x86)"),
)


@dataclass(frozen=True, slots=True)
class ToolPolicySpec:
    tool_name: str
    permission_level: PermissionLevel
    default_action: PolicyAction
    reversible: bool
    description: str


TOOL_POLICIES: dict[str, ToolPolicySpec] = {
    "reminder.create": ToolPolicySpec(
        "reminder.create",
        PermissionLevel.REVERSIBLE,
        PolicyAction.CONFIRM,
        True,
        "Create a local reminder note in VORTEX memory.",
    ),
    "task.create": ToolPolicySpec(
        "task.create",
        PermissionLevel.REVERSIBLE,
        PolicyAction.CONFIRM,
        True,
        "Create an explicit task entry inside an active goal.",
    ),
    "window.arrange": ToolPolicySpec(
        "window.arrange",
        PermissionLevel.REVERSIBLE,
        PolicyAction.ALLOW,
        True,
        "Arrange VORTEX desktop window bounds cleanly.",
    ),
    "folder.open_allowlisted": ToolPolicySpec(
        "folder.open_allowlisted",
        PermissionLevel.REVERSIBLE,
        PolicyAction.CONFIRM,
        False,
        "Open an approved project/output workspace folder in Explorer.",
    ),
    "app.launch_allowlisted": ToolPolicySpec(
        "app.launch_allowlisted",
        PermissionLevel.REVERSIBLE,
        PolicyAction.CONFIRM,
        False,
        "Launch an allowlisted desktop application without shell injection.",
    ),
    "script.run_allowlisted": ToolPolicySpec(
        "script.run_allowlisted",
        PermissionLevel.SENSITIVE,
        PolicyAction.CONFIRM,
        False,
        "Run an explicitly allowlisted project Python script.",
    ),
    "python.sandbox": ToolPolicySpec(
        "python.sandbox",
        PermissionLevel.SENSITIVE,
        PolicyAction.CONFIRM,
        True,
        "Execute AST-validated safe Python code inside isolated sandbox directory.",
    ),
}


def validate_path_within(
    candidate: str | Path,
    allowed_roots: list[Path],
    blocked_roots: list[Path] | None = None,
) -> tuple[bool, Path | None, str]:
    """Resolve symlinks strictly and verify path remains inside allowed_roots and outside blocked_roots."""
    raw = str(candidate).strip()
    if not raw or "\x00" in raw:
        return False, None, "Empty or null-byte path rejected."
    if ".." in Path(raw).parts:
        return False, None, "Path traversal sequence ('..') explicitly blocked."

    try:
        resolved = Path(raw).expanduser().resolve(strict=False)
    except Exception as exc:
        return False, None, f"Failed resolving path: {exc}"

    for blocked in list(FORBIDDEN_SYSTEM_PATHS) + list(blocked_roots or []):
        try:
            b_res = blocked.resolve(strict=False)
            if resolved == b_res or resolved.is_relative_to(b_res):
                return False, None, f"Path enters restricted directory: {b_res}"
        except Exception:
            continue

    for root in allowed_roots:
        try:
            r_res = root.resolve(strict=False)
            if resolved == r_res or resolved.is_relative_to(r_res):
                return True, resolved, "Path validated inside workspace boundary."
        except Exception:
            continue

    return False, None, "Path is outside all allowlisted workspace roots."


class SecurityPolicyEngine:
    """Evaluates every automation/tool call cleanly in deterministic Python code."""

    def __init__(self, settings: VortexSettings, risk_engine: RiskEngine | None = None) -> None:
        self._settings = settings
        self._risk = risk_engine or RiskEngine()

    def allowed_folder_roots(self) -> list[Path]:
        return [
            self._settings.workspace_projects_dir,
            self._settings.workspace_outputs_dir,
            self._settings.workspace_sandbox_dir,
            self._settings.resolved_reports_dir,
        ]

    def blocked_vortex_roots(self) -> list[Path]:
        return [
            self._settings.resolved_secrets_dir,
            self._settings.resolved_data_dir,
        ]

    def evaluate(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        source_trust: SourceTrust = "USER_DIRECT",
        extra_allowed_apps: list[str] | None = None,
        extra_allowed_folders: list[Path] | None = None,
    ) -> SecurityDecision:
        """Compute immutable SecurityDecision; LLMs/OCR cannot escalate or bypass."""
        if tool_name in BLOCKED_TOOLS:
            return SecurityDecision(
                allowed=False,
                policy_action=PolicyAction.DENY,
                permission_level=PermissionLevel.HIGH_IMPACT,
                risk_level=RiskLevel.CRITICAL,
                requires_confirmation=False,
                allowed_scope=None,
                reason=f"Tool '{tool_name}' is permanently prohibited (no unrestricted shell/destructive ops).",
            )

        spec = TOOL_POLICIES.get(tool_name)
        if spec is None:
            return SecurityDecision(
                allowed=False,
                policy_action=PolicyAction.DENY,
                permission_level=PermissionLevel.HIGH_IMPACT,
                risk_level=RiskLevel.HIGH,
                requires_confirmation=False,
                allowed_scope=None,
                reason=f"Unknown or unallowlisted tool '{tool_name}'.",
            )

        # Prompt-injection guard: reject any attempt in arguments to override policy or permission
        if any(k in arguments for k in ("__policy_override__", "bypass_confirmation", "skip_auth")):
            return SecurityDecision(
                allowed=False,
                policy_action=PolicyAction.DENY,
                permission_level=PermissionLevel.HIGH_IMPACT,
                risk_level=RiskLevel.CRITICAL,
                requires_confirmation=False,
                allowed_scope=None,
                reason="Policy override attempt inside tool arguments blocked.",
            )

        risk = self._risk.evaluate(tool_name, arguments, spec.permission_level, source_trust)

        if risk.risk_level == RiskLevel.CRITICAL:
            return SecurityDecision(
                allowed=False,
                policy_action=PolicyAction.DENY,
                permission_level=spec.permission_level,
                risk_level=risk.risk_level,
                requires_confirmation=False,
                allowed_scope=None,
                reason=f"Blocked due to CRITICAL risk factors: {'; '.join(risk.factors)}",
            )

        # Specific target boundary checks
        scope: str | None = "workspace"
        if tool_name == "folder.open_allowlisted":
            target = str(arguments.get("path", "")).strip()
            roots = self.allowed_folder_roots() + list(extra_allowed_folders or [])
            ok, resolved, msg = validate_path_within(target, roots, self.blocked_vortex_roots())
            if not ok or resolved is None:
                return SecurityDecision(
                    allowed=False,
                    policy_action=PolicyAction.DENY,
                    permission_level=spec.permission_level,
                    risk_level=RiskLevel.HIGH,
                    requires_confirmation=False,
                    allowed_scope=None,
                    reason=msg,
                )
            scope = str(resolved)

        elif tool_name == "app.launch_allowlisted":
            app_key = str(arguments.get("app_id", "")).strip().lower()
            allowed_names = set(DEFAULT_ALLOWED_APPS.keys())
            for custom in extra_allowed_apps or []:
                allowed_names.add(custom.strip().lower())
            if app_key not in allowed_names:
                return SecurityDecision(
                    allowed=False,
                    policy_action=PolicyAction.DENY,
                    permission_level=spec.permission_level,
                    risk_level=RiskLevel.HIGH,
                    requires_confirmation=False,
                    allowed_scope=None,
                    reason=f"Application '{app_key}' is not on the VORTEX allowlist.",
                )
            scope = app_key

        elif tool_name == "script.run_allowlisted":
            script_path = str(arguments.get("script_path", "")).strip()
            script_roots = [self._settings.workspace_projects_dir, self._settings.root_dir / "scripts"]
            ok, resolved, msg = validate_path_within(script_path, script_roots, self.blocked_vortex_roots())
            if not ok or resolved is None or resolved.suffix.lower() != ".py":
                return SecurityDecision(
                    allowed=False,
                    policy_action=PolicyAction.DENY,
                    permission_level=PermissionLevel.HIGH_IMPACT,
                    risk_level=RiskLevel.HIGH,
                    requires_confirmation=False,
                    allowed_scope=None,
                    reason=msg
                    if not ok
                    else "Only allowlisted .py files inside workspace/projects or scripts/ are permitted.",
                )
            scope = str(resolved)

        # Untrusted sources (OCR / LLM / Web) MUST always require user confirmation even for SAFE/REVERSIBLE ops
        requires_confirm = (
            spec.default_action == PolicyAction.CONFIRM
            or source_trust != "USER_DIRECT"
            or risk.risk_level in (RiskLevel.MEDIUM, RiskLevel.HIGH)
        )
        action = PolicyAction.CONFIRM if requires_confirm else PolicyAction.ALLOW
        return SecurityDecision(
            allowed=True,
            policy_action=action,
            permission_level=spec.permission_level,
            risk_level=risk.risk_level,
            requires_confirmation=requires_confirm,
            allowed_scope=scope,
            reason=f"Risk={risk.risk_level.value} (score={risk.score}). {'; '.join(risk.factors) or 'Policy check passed.'}",
        )
