"""Deterministic risk scoring engine (LLM outputs cannot adjust scores)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from security.permissions import PermissionLevel, RiskLevel

DANGEROUS_PATTERNS = [
    (
        re.compile(r"\b(os\.system|subprocess|popen|eval\s*\(|exec\s*\(|__import__|ctypes|winreg)\b", re.I),
        75,
        "Arbitrary process/FFI primitive",
    ),
    (
        re.compile(r"(powershell\s+-enc|cmd\s+/c|rm\s+-rf|del\s+/[sqf]|format\s+[a-z]:)", re.I),
        90,
        "Destructive or encoded shell command",
    ),
    (
        re.compile(r"(\.\.[\\/]|[\\/]secrets[\\/]|vortex\.db|keyring)", re.I),
        70,
        "Sensitive path or traversal token",
    ),
    (
        re.compile(r"(https?://|invoke-webrequest|curl\s+|wget\s+)", re.I),
        40,
        "Network egress pattern in arguments",
    ),
]


@dataclass(frozen=True, slots=True)
class RiskAssessment:
    score: int
    risk_level: RiskLevel
    factors: list[str] = field(default_factory=list)


class RiskEngine:
    """Computes objective risk scores from tool class, arguments, and provenance."""

    BASE_WEIGHT = {
        PermissionLevel.SAFE: 5,
        PermissionLevel.READ_ONLY: 10,
        PermissionLevel.REVERSIBLE: 25,
        PermissionLevel.SENSITIVE: 55,
        PermissionLevel.HIGH_IMPACT: 85,
    }

    TRUST_PENALTY = {
        "USER_DIRECT": 0,
        "LLM_SUGGESTION": 20,
        "SCREEN_OCR": 30,
        "UNTRUSTED_WEB": 40,
    }

    def evaluate(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        permission_level: PermissionLevel,
        source_trust: str,
    ) -> RiskAssessment:
        score = self.BASE_WEIGHT.get(permission_level, 50)
        factors = [f"Base permission weight ({permission_level.value}): {score}"]

        penalty = self.TRUST_PENALTY.get(source_trust, 35)
        if penalty > 0:
            score += penalty
            factors.append(f"Untrusted origin '{source_trust}' (+{penalty})")

        serialized = " ".join(f"{k}={v}" for k, v in sorted(arguments.items()))
        for pattern, bump, desc in DANGEROUS_PATTERNS:
            if pattern.search(serialized):
                score += bump
                factors.append(f"{desc} (+{bump})")

        # Extra caution for sandbox code size
        if tool_name == "python.sandbox" and len(str(arguments.get("code", ""))) > 4000:
            score += 20
            factors.append("Oversized sandbox snippet (+20)")

        bounded = max(0, min(100, score))
        if bounded >= 85:
            level = RiskLevel.CRITICAL
        elif bounded >= 60:
            level = RiskLevel.HIGH
        elif bounded >= 30:
            level = RiskLevel.MEDIUM
        else:
            level = RiskLevel.LOW

        return RiskAssessment(score=bounded, risk_level=level, factors=factors)
