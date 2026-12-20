"""Optional privacy-first local voice assistant (offline TTS/STT, mic opt-in)."""

from __future__ import annotations

import importlib.util
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass

from core.event_bus import EventBus
from database.repositories.settings_repo import SettingsRepository
from modules.companion.controller import CompanionController
from modules.companion.models import CompanionState
from security.audit import SecurityAuditLogger

logger = logging.getLogger("vortex.voice")


@dataclass(frozen=True, slots=True)
class VoiceStatus:
    mic_enabled: bool
    wake_word_enabled: bool
    is_speaking: bool
    tts_backend: str
    stt_backend: str


def _default_tts_speak(text: str) -> tuple[bool, str]:
    """Use local Windows SAPI (no internet, no cloud upload) when available."""
    try:
        import win32com.client  # type: ignore[import-untyped]

        voice = win32com.client.Dispatch("SAPI.SpVoice")
        voice.Speak(text)
        return True, "windows_sapi"
    except Exception as exc:
        logger.info("Windows SAPI TTS unavailable: %s", exc)
        return False, "unavailable"


class VoiceAssistantService:
    """Privacy-gated optional voice module (never opens mic silently)."""

    def __init__(
        self,
        event_bus: EventBus,
        settings_repo: SettingsRepository,
        companion: CompanionController,
        audit: SecurityAuditLogger,
        tts_backend: Callable[[str], tuple[bool, str]] | None = None,
    ) -> None:
        self._bus = event_bus
        self._settings_repo = settings_repo
        self._companion = companion
        self._audit = audit
        self._tts = tts_backend or _default_tts_speak
        self._lock = threading.Lock()
        self._is_speaking = False

        # Ensure mic and wake listening default strictly OFF unless user opted in
        self._mic_enabled = bool(settings_repo.get("voice_mic_enabled", False))
        self._wake_enabled = bool(settings_repo.get("voice_wake_enabled", False)) and self._mic_enabled

    def detect_backends(self) -> tuple[str, str]:
        has_sapi = importlib.util.find_spec("win32com") is not None
        has_whisper = importlib.util.find_spec("faster_whisper") is not None
        has_sd = importlib.util.find_spec("sounddevice") is not None
        tts = "windows_sapi_offline" if has_sapi else "text_fallback"
        stt = "faster_whisper_local" if (has_whisper and has_sd) else "push_to_talk_text_only"
        return tts, stt

    def get_status(self) -> VoiceStatus:
        tts, stt = self.detect_backends()
        return VoiceStatus(
            mic_enabled=self._mic_enabled,
            wake_word_enabled=self._wake_enabled,
            is_speaking=self._is_speaking,
            tts_backend=tts,
            stt_backend=stt,
        )

    def set_microphone_enabled(self, enabled: bool) -> VoiceStatus:
        with self._lock:
            self._mic_enabled = bool(enabled)
            if not self._mic_enabled:
                self._wake_enabled = False
            self._settings_repo.set("voice_mic_enabled", self._mic_enabled, "voice")
            self._settings_repo.set("voice_wake_enabled", self._wake_enabled, "voice")
        self._audit.record(
            "VOICE_MIC_TOGGLED",
            action="voice.mic",
            status="enabled" if enabled else "disabled",
        )
        self._bus.publish("voice.status", {"mic_enabled": self._mic_enabled}, source="voice")
        return self.get_status()

    def set_wake_enabled(self, enabled: bool) -> VoiceStatus:
        with self._lock:
            if enabled and not self._mic_enabled:
                raise PermissionError("Enable microphone access explicitly before enabling wake interaction.")
            self._wake_enabled = bool(enabled)
            self._settings_repo.set("voice_wake_enabled", self._wake_enabled, "voice")
        return self.get_status()

    def emergency_disable(self) -> None:
        self.set_microphone_enabled(False)

    def speak_summary(self, text: str) -> tuple[bool, str]:
        """Speak text locally while animating Companion Speaking state cleanly."""
        clean = text.strip()
        if not clean:
            return False, "Nothing to speak."

        with self._lock:
            self._is_speaking = True
        self._companion.set_state(CompanionState.SPEAKING, clean[:80])
        try:
            ok, backend = self._tts(clean)
            if ok:
                return True, f"Spoken locally via {backend}."
            return False, "Local TTS speech output unavailable; summary displayed as text."
        finally:
            with self._lock:
                self._is_speaking = False
            self._companion.set_state(CompanionState.IDLE, "Voice standby")

    def process_push_to_talk_text(self, spoken_text: str) -> tuple[str, str]:
        """Parse an explicit push-to-talk instruction conservatively (no hidden execution)."""
        if not self._mic_enabled:
            return (
                "BLOCKED",
                "Microphone access is disabled. Enable Voice Mic Access in Settings or Automation first.",
            )
        clean = spoken_text.strip()
        if not clean:
            return "EMPTY", "No voice command received."
        lower = clean.lower()
        if any(w in lower for w in ("summary", "status", "progress", "how am i doing")):
            return "SUMMARY_QUERY", clean
        if any(w in lower for w in ("remind me", "create reminder")):
            return "REMINDER_INTENT", clean
        return "AI_QUERY", clean
