"""Privacy filter for sensitive applications, window titles, and credential screens."""

from __future__ import annotations

import re
import threading
from collections.abc import Iterable


class PrivacyFilter:
    """Evaluates whether an application or window title must be excluded from observation."""

    def __init__(self, exclusions: Iterable[str] | None = None) -> None:
        self._lock = threading.RLock()
        self._terms: list[str] = []
        self._patterns: list[re.Pattern[str]] = []
        self.set_exclusions(exclusions or [])

    def set_exclusions(self, exclusions: Iterable[str]) -> None:
        cleaned = [item.strip().lower() for item in exclusions if item and item.strip()]
        with self._lock:
            self._terms = list(dict.fromkeys(cleaned))
            self._patterns = [re.compile(re.escape(term), re.IGNORECASE) for term in self._terms]

    def get_exclusions(self) -> list[str]:
        with self._lock:
            return list(self._terms)

    def add_exclusion(self, term: str) -> list[str]:
        normalized = term.strip().lower()
        if not normalized:
            return self.get_exclusions()
        with self._lock:
            if normalized not in self._terms:
                self._terms.append(normalized)
                self._patterns.append(re.compile(re.escape(normalized), re.IGNORECASE))
            return list(self._terms)

    def remove_exclusion(self, term: str) -> list[str]:
        normalized = term.strip().lower()
        with self._lock:
            self._terms = [t for t in self._terms if t != normalized]
            self._patterns = [re.compile(re.escape(t), re.IGNORECASE) for t in self._terms]
            return list(self._terms)

    def is_sensitive(self, process_name: str = "", window_title: str = "") -> tuple[bool, str | None]:
        """Return (True, matched_rule) if either process or title matches an exclusion."""
        proc_lower = (process_name or "").lower()
        title_lower = (window_title or "").lower()
        with self._lock:
            for term, pattern in zip(self._terms, self._patterns, strict=True):
                if pattern.search(proc_lower) or pattern.search(title_lower):
                    return True, term
        return False, None

    def sanitize_window_title(self, process_name: str, window_title: str) -> tuple[str, bool]:
        """Redact sensitive window titles cleanly while preserving non-sensitive visibility."""
        sensitive, rule = self.is_sensitive(process_name, window_title)
        if sensitive:
            return f"[EXCLUDED: {rule}]", True
        return window_title, False
