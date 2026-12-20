"""Event-driven local notification service coordinating companion alerts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from core.event_bus import EventBus
from modules.companion.controller import CompanionController
from modules.companion.models import CompanionState


@dataclass(frozen=True, slots=True)
class NotificationItem:
    title: str
    message: str
    severity: str
    created_at: datetime


class NotificationService:
    """Stores recent local alerts and triggers non-intrusive Companion state notifications."""

    def __init__(self, event_bus: EventBus, companion: CompanionController) -> None:
        self._bus = event_bus
        self._companion = companion
        self._items: list[NotificationItem] = []

    def notify(self, title: str, message: str, *, severity: str = "info") -> NotificationItem:
        item = NotificationItem(title=title, message=message, severity=severity, created_at=datetime.now(UTC))
        self._items.append(item)
        if len(self._items) > 100:
            self._items = self._items[-100:]

        if severity in ("warning", "alert", "error"):
            self._companion.set_state(CompanionState.ALERT, f"{title}: {message}")
        elif severity == "success":
            self._companion.set_state(CompanionState.HAPPY, f"{title}: {message}")

        self._bus.publish(
            "notification.created",
            {"title": title, "message": message, "severity": severity},
            source="notifications",
        )
        return item

    def list_recent(self, limit: int = 20) -> list[NotificationItem]:
        return list(reversed(self._items[-limit:]))
