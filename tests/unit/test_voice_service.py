"""Unit tests for optional privacy-first local voice service and kill-switch coupling."""

from __future__ import annotations

import pytest

from app.bootstrap import VortexContainer
from modules.companion.models import CompanionState
from modules.voice.service import VoiceAssistantService


def test_voice_mic_off_by_default_tts_companion_sync_and_kill_switch(
    vortex_container: VortexContainer,
) -> None:
    spoken_phrases: list[str] = []
    states_observed: list[CompanionState] = []

    def fake_tts(text: str) -> tuple[bool, str]:
        states_observed.append(vortex_container.companion.state)
        spoken_phrases.append(text)
        return True, "mock_sapi"

    voice = VoiceAssistantService(
        vortex_container.event_bus,
        vortex_container.settings_repo,
        vortex_container.companion,
        vortex_container.audit,
        tts_backend=fake_tts,
    )
    vortex_container.event_bus.subscribe("kill_switch.triggered", lambda _e: voice.emergency_disable())

    # Mic & wake are OFF by default
    st = voice.get_status()
    assert st.mic_enabled is False
    assert st.wake_word_enabled is False

    # Wake word cannot be enabled without explicit mic opt-in
    with pytest.raises(PermissionError):
        voice.set_wake_enabled(True)

    # Push-to-talk blocked while mic OFF
    kind, _ = voice.process_push_to_talk_text("Summarize my daily progress")
    assert kind == "BLOCKED"

    # Explicit opt-in enables PTT parsing
    voice.set_microphone_enabled(True)
    kind2, _ = voice.process_push_to_talk_text("Summarize my daily progress")
    assert kind2 == "SUMMARY_QUERY"

    # Local TTS animates Companion Speaking -> returns to IDLE
    ok, _info = voice.speak_summary("You completed 3 milestones today.")
    assert ok is True
    assert spoken_phrases == ["You completed 3 milestones today."]
    assert states_observed == [CompanionState.SPEAKING]
    assert vortex_container.companion.state == CompanionState.IDLE

    # Emergency Kill Switch disables mic immediately
    vortex_container.lifecycle.trigger_kill_switch()
    assert voice.get_status().mic_enabled is False
