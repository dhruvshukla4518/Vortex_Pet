"""Deterministic 5-level permission & risk contracts (LLM cannot alter permissions)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class PermissionLevel(StrEnum):
    """Access classes from VORTEX Security & Access Control spec."""

    SAFE = "SAFE"
    READ_ONLY = "READ_ONLY"
    REVERSIBLE = "REVERSIBLE"
    SENSITIVE = "SENSITIVE"
    HIGH_IMPACT = "HIGH_IMPACT"


class RiskLevel(StrEnum):
    """Independent deterministic risk levels."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class PolicyAction(StrEnum):
    ALLOW = "ALLOW"
    CONFIRM = "CONFIRM"
    DENY = "DENY"


@dataclass(frozen=True, slots=True)
class SecurityDecision:
    """Auditable authorization outcome produced strictly by Python security layer."""

    allowed: bool
    policy_action: PolicyAction
    permission_level: PermissionLevel
    risk_level: RiskLevel
    requires_confirmation: bool
    allowed_scope: str | None
    reason: str
