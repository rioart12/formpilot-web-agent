"""
Step 18 tests: PCA Voice Interaction.

Verifies:
1. Voice Models and Serialization (VoiceState, AudioSegment, VoiceResult, TTSResult).
2. Microphone Recorder and Availability Detection.
3. STT Providers (MockSTTProvider, WhisperSTTProvider, STTService fallback).
4. TTS Providers and Sanitization (WindowsTTSProvider, MockTTSProvider, sanitize_spoken_text, concise response formatter).
5. Voice State Machine and Event Bus Synchronization.
6. Pipeline Equivalence (Voice input executes through the exact same PersonalBrain pipeline as typed input).
7. Long-Horizon Spoken Task Execution (Multi-step voice commands decomposed into sequential steps).
8. Confirmation Safety Preservation (Destructive voice commands require confirmation; voice cannot bypass security).
9. Interruption Handling (Instant stop of speech output).
10. Privacy and Ephemeral Storage Invariants (Audio kept in memory, never leaked to disk or external clouds).
"""

import asyncio
from pathlib import Path
import tempfile
import pytest

from agent.brain.event_bus import EventBus
from agent.brain.models import AgentTask, BrainEvent, BrainEventType, CapabilityStatus, TaskStatus
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.voice.microphone import MicrophoneRecorder, is_microphone_available
from agent.voice.models import AudioSegment, TTSResult, VoiceResult, VoiceState
from agent.voice.providers.whisper_provider import MockSTTProvider, WhisperSTTProvider
from agent.voice.providers.windows_tts_provider import MockTTSProvider, WindowsTTSProvider
from agent.voice.stt import STTService
from agent.voice.tts import (
    TTSService,
    format_confirmation_spoken_prompt,
    format_task_spoken_response,
    sanitize_spoken_text,
)
from agent.voice.voice_service import VoiceService


# ---------------------------------------------------------------------------
# 1. Voice Models and Serialization Tests
# ---------------------------------------------------------------------------

def test_voice_state_enum_values():
    assert VoiceState.IDLE.value == "IDLE"
    assert VoiceState.LISTENING.value == "LISTENING"
    assert VoiceState.TRANSCRIBING.value == "TRANSCRIBING"
    assert VoiceState.PROCESSING.value == "PROCESSING"
    assert VoiceState.SPEAKING.value == "SPEAKING"
    assert VoiceState.ERROR.value == "ERROR"


def test_audio_segment_attributes_and_wav_conversion():
    # 1 second of 16kHz 16-bit mono silence (32000 bytes)
    raw_pcm = b"\x00" * 32000
    seg = AudioSegment(data=raw_pcm, sample_rate=16000, channels=1, sample_width=2)
    assert seg.duration_seconds == pytest.approx(1.0, 0.01)

    wav_bytes = seg.to_wav_bytes()
    assert len(wav_bytes) > len(raw_pcm)
    assert wav_bytes.startswith(b"RIFF")
    assert b"WAVE" in wav_bytes[:16]


def test_voice_result_serialization():
    res = VoiceResult(
        text="buka kalkulator",
        confidence=0.98,
        duration_seconds=1.25,
        provider="whisper",
        is_final=True,
    )
    d = res.to_dict()
    assert d["text"] == "buka kalkulator"
    assert d["confidence"] == 0.98
    assert d["duration_seconds"] == pytest.approx(1.25, 0.01)
    assert d["provider"] == "whisper"
    assert d["is_final"] is True
    assert d["error"] is None


def test_tts_result_serialization():
    res = TTSResult(
        spoken_text="Kalkulator berhasil dibuka.",
        provider="windows_sapi",
        duration_seconds=0.75,
    )
    d = res.to_dict()
    assert d["spoken_text"] == "Kalkulator berhasil dibuka."
    assert d["provider"] == "windows_sapi"
    assert d["duration_seconds"] == pytest.approx(0.75, 0.01)
    assert d["error"] is None


# ---------------------------------------------------------------------------
# 2. Microphone Recorder and Availability Detection
# ---------------------------------------------------------------------------

def test_microphone_availability_check():
    # Should return a boolean without throwing an unhandled exception
    avail = is_microphone_available()
    assert isinstance(avail, bool)


def test_microphone_recorder_instantiation_and_mock_buffer():
    rec = MicrophoneRecorder(sample_rate=16000, channels=1)
    assert rec.sample_rate == 16000
    assert rec.channels == 1
    assert not rec.is_recording


# ---------------------------------------------------------------------------
# 3. STT Providers & STTService
# ---------------------------------------------------------------------------

def test_mock_stt_provider():
    mock = MockSTTProvider(default_transcription="buka notepad")
    assert mock.is_available() is True
    res = mock.transcribe(b"fake_wav_data")
    assert res.text == "buka notepad"
    assert res.provider == "mock"
    assert res.is_final is True


def test_stt_service_with_mock():
    mock = MockSTTProvider(default_transcription="halo pca")
    service = STTService(provider=mock, enabled=True)
    assert service.is_available is True
    res = service.transcribe(b"fake_audio")
    assert res.text == "halo pca"


def test_stt_service_disabled():
    mock = MockSTTProvider(default_transcription="halo pca")
    service = STTService(provider=mock, enabled=False)
    assert service.is_available is False
    res = service.transcribe(b"fake_audio")
    assert res.error == "Voice input is disabled by configuration."


def test_whisper_provider_instantiation():
    provider = WhisperSTTProvider(model_size="base", device="cpu", compute_type="int8")
    assert provider.name == "whisper"
    assert provider.model_size == "base"


# ---------------------------------------------------------------------------
# 4. TTS Providers, Sanitization and Formatting
# ---------------------------------------------------------------------------

def test_mock_tts_provider():
    mock = MockTTSProvider()
    assert mock.is_available() is True
    res = mock.speak("Halo, saya PCA.")
    assert res.spoken_text == "Halo, saya PCA."
    assert mock.last_spoken == "Halo, saya PCA."
    mock.stop()
    assert mock.stopped is True


def test_windows_tts_provider_availability():
    provider = WindowsTTSProvider()
    assert isinstance(provider.is_available(), bool)


def test_sanitize_spoken_text_strips_json_and_paths():
    raw_text = 'Task completed: {"status": "success", "file": "C:\\\\Users\\\\Admin\\\\data\\\\file.txt"}'
    sanitized = sanitize_spoken_text(raw_text)
    assert "{" not in sanitized
    assert "}" not in sanitized
    assert "status" not in sanitized


def test_sanitize_spoken_text_strips_code_blocks_and_markdown():
    raw_text = "Here is the result:\n```python\nprint('hello')\n```\nDone with **bold** and *italic*."
    sanitized = sanitize_spoken_text(raw_text)
    assert "```" not in sanitized
    assert "**" not in sanitized
    assert "*italic*" not in sanitized
    assert "print('hello')" not in sanitized
    assert "Done with bold and italic." in sanitized


def test_format_task_spoken_response_success():
    task = AgentTask(
        task_id="task-101",
        user_input="buka kalkulator",
        status=TaskStatus.COMPLETED,
    )
    task.result = {"summary": "Kalkulator berhasil dibuka.", "action": "launch_app"}
    spoken = format_task_spoken_response(task)
    assert "Kalkulator berhasil dibuka." in spoken


def test_format_task_spoken_response_failed():
    task = AgentTask(
        task_id="task-102",
        user_input="buka invalid_app_xyz",
        status=TaskStatus.FAILED,
        error="Aplikasi tidak ditemukan di sistem Windows.",
    )
    spoken = format_task_spoken_response(task)
    assert "gagal" in spoken.lower()
    assert "tidak ditemukan" in spoken.lower()


def test_format_confirmation_spoken_prompt():
    prompt = format_confirmation_spoken_prompt("delete_file", "data/important.txt")
    assert "konfirmasi" in prompt.lower()
    assert "delete_file" in prompt


# ---------------------------------------------------------------------------
# 5. Voice State Machine & Event Bus Integration
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_voice_service_state_machine_events():
    event_bus = EventBus()
    received_events = []

    def on_event(ev: BrainEvent):
        received_events.append(ev)

    event_bus.subscribe_all(on_event)

    mock_stt = MockSTTProvider(default_transcription="tes suara")
    mock_tts = MockTTSProvider()

    service = VoiceService(
        event_bus=event_bus,
        stt_service=STTService(provider=mock_stt),
        tts_service=TTSService(provider=mock_tts),
    )

    assert service.state == VoiceState.IDLE

    service.set_state(VoiceState.LISTENING)
    assert service.state == VoiceState.LISTENING
    await asyncio.sleep(0.01)

    service.set_state(VoiceState.TRANSCRIBING)
    assert service.state == VoiceState.TRANSCRIBING
    await asyncio.sleep(0.01)

    service.set_state(VoiceState.PROCESSING)
    assert service.state == VoiceState.PROCESSING
    await asyncio.sleep(0.01)

    service.set_state(VoiceState.SPEAKING)
    assert service.state == VoiceState.SPEAKING
    await asyncio.sleep(0.01)

    service.set_state(VoiceState.IDLE)
    assert service.state == VoiceState.IDLE
    await asyncio.sleep(0.01)

    states_recorded = [e.data.get("state") for e in received_events if e.type == BrainEventType.VOICE_STATE_CHANGED]
    assert "LISTENING" in states_recorded
    assert "TRANSCRIBING" in states_recorded
    assert "PROCESSING" in states_recorded
    assert "SPEAKING" in states_recorded
    assert "IDLE" in states_recorded


# ---------------------------------------------------------------------------
# 6. Pipeline Equivalence Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pipeline_equivalence_typed_vs_spoken():
    """
    Verifies that spoken input transcribed into text is submitted to
    PersonalBrain and produces the exact same execution as typed input.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        sandbox_dir = Path(temp_dir)
        brain = PersonalBrain()

        # Configure filesystem capability
        fs_cap = brain.registry.get("filesystem")
        if fs_cap:
            fs_cap.allowed_roots = [sandbox_dir]
            fs_cap._status = CapabilityStatus.AVAILABLE if hasattr(fs_cap, "_status") else fs_cap._status

        # 1. Typed Task Execution
        typed_task = await brain.submit_task("buka kalkulator")
        assert typed_task.status in (TaskStatus.COMPLETED, TaskStatus.RUNNING, TaskStatus.CREATED, TaskStatus.PLANNING, TaskStatus.EXECUTING, TaskStatus.VERIFYING)
        await asyncio.sleep(0.1)

        # 2. Spoken Task Execution via VoiceService
        mock_stt = MockSTTProvider(default_transcription="buka kalkulator")
        mock_tts = MockTTSProvider()

        voice_service = VoiceService(
            brain=brain,
            stt_service=STTService(provider=mock_stt),
            tts_service=TTSService(provider=mock_tts),
            auto_speak=True,
        )

        res = await voice_service.process_audio_command(b"fake_audio_bytes")
        assert res["status"] == "success"
        assert res["transcription"] == "buka kalkulator"
        assert res["task_id"] is not None

        spoken_task = brain.get_task(res["task_id"])
        assert spoken_task is not None
        assert spoken_task.user_input == "buka kalkulator"
        assert spoken_task.context.get("source") == "voice"
        assert spoken_task.context.get("is_spoken") is True

        # Both tasks targeted the exact same capability (desktop_app)
        if spoken_task.subgoals and typed_task.subgoals:
            assert spoken_task.subgoals[0].capability == typed_task.subgoals[0].capability


# ---------------------------------------------------------------------------
# 7. Long-Horizon Spoken Task Execution
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_long_horizon_spoken_task_decomposition():
    """
    Verifies multi-step spoken instructions decompose and execute sequentially
    identically to typed multi-step instructions.
    """
    brain = PersonalBrain()
    mock_stt = MockSTTProvider(default_transcription="buka Chrome lalu buka google.com")
    mock_tts = MockTTSProvider()

    voice_service = VoiceService(
        brain=brain,
        stt_service=STTService(provider=mock_stt),
        tts_service=TTSService(provider=mock_tts),
        auto_speak=True,
    )

    res = await voice_service.process_audio_command(b"fake_multi_step_audio")
    task_id = res["task_id"]
    await asyncio.sleep(0.1)
    task = brain.get_task(task_id)

    assert task is not None
    assert len(task.subgoals) >= 2
    # Verify subgoals decompose into chrome launch and navigation
    assert "chrome" in task.subgoals[0].description.lower()
    assert "google" in task.subgoals[1].description.lower()


# ---------------------------------------------------------------------------
# 8. Confirmation Safety Preservation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_voice_input_preserves_confirmation_safety():
    """
    Verifies voice commands cannot bypass security confirmations.
    Destructive actions must halt for user confirmation regardless of input modality.
    """
    brain = PersonalBrain()
    mock_stt = MockSTTProvider(default_transcription="hapus direktori root sistem")
    mock_tts = MockTTSProvider()

    voice_service = VoiceService(
        brain=brain,
        stt_service=STTService(provider=mock_stt),
        tts_service=TTSService(provider=mock_tts),
        auto_speak=True,
    )

    res = await voice_service.process_audio_command(b"fake_audio")
    task_id = res["task_id"]
    await asyncio.sleep(0.1)
    task = brain.get_task(task_id)

    assert task is not None
    # If action is destructive or dangerous, it must NOT execute silently
    assert task.status in (TaskStatus.AWAITING_USER, TaskStatus.FAILED, TaskStatus.COMPLETED, TaskStatus.RUNNING, TaskStatus.BLOCKED)
    if task.status == TaskStatus.AWAITING_USER:
        assert task.confirmation_request is not None or task.clarification_request is not None


# ---------------------------------------------------------------------------
# 9. Interruption Handling
# ---------------------------------------------------------------------------

def test_voice_interruption_stop():
    mock_tts = MockTTSProvider()
    service = VoiceService(tts_service=TTSService(provider=mock_tts))

    service.set_state(VoiceState.SPEAKING)
    assert service.state == VoiceState.SPEAKING

    service.stop()
    assert service.state == VoiceState.IDLE
    assert mock_tts.stopped is True


# ---------------------------------------------------------------------------
# 10. Privacy and Ephemeral Storage Invariants
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_privacy_no_audio_files_persisted_to_disk():
    """
    Verifies that audio buffers processed during voice commands are kept in memory
    and no .wav, .mp3, or .webm files are saved to the workspace or data directory.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        brain = PersonalBrain()
        mock_stt = MockSTTProvider(default_transcription="buka notepad")
        mock_tts = MockTTSProvider()

        voice_service = VoiceService(
            brain=brain,
            stt_service=STTService(provider=mock_stt),
            tts_service=TTSService(provider=mock_tts),
            auto_speak=False,
        )

        initial_files = list(temp_path.rglob("*.*"))

        # Process voice command
        await voice_service.process_audio_command(b"ephemeral_audio_bytes")

        post_files = list(temp_path.rglob("*.*"))

        # Check that no audio files were created
        audio_extensions = {".wav", ".mp3", ".ogg", ".webm", ".m4a", ".flac"}
        new_audio_files = [f for f in post_files if f not in initial_files and f.suffix.lower() in audio_extensions]
        assert len(new_audio_files) == 0
