"""State models and decoupled asset manifest schemas for the AI Boy Companion."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class CompanionState(StrEnum):
    """All seven required animated companion states."""

    IDLE = "Idle"
    THINKING = "Thinking"
    WORKING = "Working"
    HAPPY = "Happy"
    SLEEPING = "Sleeping"
    SPEAKING = "Speaking"
    ALERT = "Alert"


@dataclass(frozen=True, slots=True)
class CompanionAssetSpec:
    """Metadata describing an external character sprite asset."""

    state: CompanionState
    filename: str
    fps_active: int
    fps_battery: int
    eye_region_norm: tuple[float, float, float, float]
    mouth_region_norm: tuple[float, float]


DEFAULT_ASSET_MANIFEST: dict[CompanionState, CompanionAssetSpec] = {
    CompanionState.IDLE: CompanionAssetSpec(
        CompanionState.IDLE,
        "idle.png",
        fps_active=12,
        fps_battery=4,
        eye_region_norm=(0.39, 0.25, 0.22, 0.08),
        mouth_region_norm=(0.50, 0.37),
    ),
    CompanionState.THINKING: CompanionAssetSpec(
        CompanionState.THINKING,
        "thinking.png",
        fps_active=16,
        fps_battery=4,
        eye_region_norm=(0.39, 0.25, 0.22, 0.08),
        mouth_region_norm=(0.50, 0.37),
    ),
    CompanionState.WORKING: CompanionAssetSpec(
        CompanionState.WORKING,
        "working.png",
        fps_active=20,
        fps_battery=5,
        eye_region_norm=(0.39, 0.25, 0.22, 0.08),
        mouth_region_norm=(0.50, 0.37),
    ),
    CompanionState.HAPPY: CompanionAssetSpec(
        CompanionState.HAPPY,
        "happy.png",
        fps_active=24,
        fps_battery=6,
        eye_region_norm=(0.39, 0.25, 0.22, 0.08),
        mouth_region_norm=(0.50, 0.37),
    ),
    CompanionState.SLEEPING: CompanionAssetSpec(
        CompanionState.SLEEPING,
        "sleeping.png",
        fps_active=4,
        fps_battery=2,
        eye_region_norm=(0.39, 0.25, 0.22, 0.08),
        mouth_region_norm=(0.50, 0.37),
    ),
    CompanionState.SPEAKING: CompanionAssetSpec(
        CompanionState.SPEAKING,
        "speaking.png",
        fps_active=20,
        fps_battery=5,
        eye_region_norm=(0.39, 0.25, 0.22, 0.08),
        mouth_region_norm=(0.50, 0.37),
    ),
    CompanionState.ALERT: CompanionAssetSpec(
        CompanionState.ALERT,
        "alert.png",
        fps_active=24,
        fps_battery=6,
        eye_region_norm=(0.39, 0.25, 0.22, 0.08),
        mouth_region_norm=(0.50, 0.37),
    ),
}


def resolve_asset_path(assets_dir: Path, state: CompanionState) -> Path | None:
    """Locate decoupled character asset on disk, falling back to idle sprite if specialized pose omitted."""
    companion_dir = Path(assets_dir) / "companion"
    spec = DEFAULT_ASSET_MANIFEST[state]
    candidate = companion_dir / spec.filename
    if candidate.exists():
        return candidate
    idle_fallback = companion_dir / "idle.png"
    if idle_fallback.exists():
        return idle_fallback
    return None
