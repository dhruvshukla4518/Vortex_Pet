"""Thread-safe internal event bus for decoupled VORTEX communication."""

from __future__ import annotations

import logging
import threading
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

logger = logging.getLogger("vortex.event_bus")


@dataclass(frozen=True, slots=True)
class VortexEvent:
    """Structured domain event circulated across VORTEX services."""

    name: str
    payload: dict[str, Any] = field(default_factory=dict)
    source: str = "core"
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: str = field(default_factory=lambda: datetime.now().astimezone().isoformat(timespec="milliseconds"))


EventHandler = Callable[[VortexEvent], None]


class EventBus:
    """Lightweight synchronous & thread-safe pub/sub event bus."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)
        self._wildcard_subscribers: list[EventHandler] = []

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        """Register a handler for a specific event name or '*' for all events."""
        with self._lock:
            if event_name == "*":
                if handler not in self._wildcard_subscribers:
                    self._wildcard_subscribers.append(handler)
            elif handler not in self._subscribers[event_name]:
                self._subscribers[event_name].append(handler)

    def unsubscribe(self, event_name: str, handler: EventHandler) -> None:
        """Remove a previously registered handler."""
        with self._lock:
            if event_name == "*":
                if handler in self._wildcard_subscribers:
                    self._wildcard_subscribers.remove(handler)
            elif handler in self._subscribers.get(event_name, []):
                self._subscribers[event_name].remove(handler)

    def publish(self, event_name: str, payload: dict[str, Any] | None = None, source: str = "core") -> VortexEvent:
        """Emit a structured event to all matching subscribers safely."""
        event = VortexEvent(name=event_name, payload=payload or {}, source=source)
        with self._lock:
            handlers = list(self._subscribers.get(event_name, [])) + list(self._wildcard_subscribers)
        for handler in handlers:
            try:
                handler(event)
            except Exception as exc:
                logger.exception("Event handler failed for %s: %s", event_name, exc)
        return event
