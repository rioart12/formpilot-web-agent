"""
Unified Voice Interaction Service for PCA.
Bridges voice input/output to the existing PersonalBrain architecture.
"""

import asyncio
import logging
from typing import Any, Dict, Optional, Union

from agent.brain.event_bus import EventBus
from agent.brain.models import AgentTask, BrainEvent, BrainEventType, TaskStatus
from agent.brain.personal_brain import PersonalBrain
from agent.voice.microphone import MicrophoneRecorder, is_microphone_available
from agent.voice.models import AudioSegment, TTSResult, VoiceResult, VoiceState
from agent.voice.stt import STTService
from agent.voice.tts import TTSService

logger = logging.getLogger("PCA.VoiceService")


class VoiceService:
    """
    Central orchestration service for voice input, recognition, and synthesized output.
    Enforces the core principle: Voice is strictly an I/O interface to PersonalBrain.
    """

    def __init__(
        self,
        brain: Optional[PersonalBrain] = None,
        event_bus: Optional[EventBus] = None,
        stt_service: Optional[STTService] = None,
        tts_service: Optional[TTSService] = None,
        auto_speak: bool = True,
    ) -> None:
        self.brain = brain
        self.event_bus = event_bus or (brain.event_bus if brain else EventBus())
        self.stt = stt_service or STTService()
        self.tts = tts_service or TTSService()
        self.recorder = MicrophoneRecorder()
        self.auto_speak = auto_speak

        self._state = VoiceState.IDLE
        self._last_result: Optional[VoiceResult] = None

    @property
    def state(self) -> VoiceState:
        return self._state

    def set_state(self, new_state: VoiceState, extra_data: Optional[Dict[str, Any]] = None) -> None:
        """Updates internal state and emits an event for UI synchronization."""
        self._state = new_state
        payload = {"state": new_state.value}
        if extra_data:
            payload.update(extra_data)
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(
                self.event_bus.emit(BrainEvent(
                    task_id="VOICE_SESSION",
                    type=BrainEventType.VOICE_STATE_CHANGED if hasattr(BrainEventType, "VOICE_STATE_CHANGED") else "VOICE_STATE_CHANGED",
                    data=payload,
                ))
            )
        except RuntimeError:
            pass

    def get_status(self) -> Dict[str, Any]:
        """Returns health and capability status of the voice subsystem."""
        return {
            "enabled": self.stt.enabled or self.tts.enabled,
            "state": self._state.value,
            "stt_available": self.stt.is_available,
            "stt_provider": self.stt.provider.name,
            "tts_available": self.tts.is_available,
            "tts_provider": self.tts.provider.name,
            "microphone_available": is_microphone_available(),
        }

    # ------------------------------------------------------------------
    # Push-to-Talk Microphone Recording
    # ------------------------------------------------------------------

    def start_listening(self) -> bool:
        """
        Begins push-to-talk microphone audio recording.
        Transitions state to LISTENING.
        """
        if not is_microphone_available():
            self.set_state(VoiceState.ERROR, {"error": "Microphone is unavailable."})
            return False

        # Stop any active speech before listening
        self.tts.stop()

        started = self.recorder.start_recording()
        if started:
            self.set_state(VoiceState.LISTENING)
            return True
        else:
            self.set_state(VoiceState.ERROR, {"error": "Failed to start microphone recording."})
            return False

    async def stop_listening(self, language: Optional[str] = None) -> VoiceResult:
        """
        Stops push-to-talk recording, captures audio, and transcribes via STT.
        Transitions state to TRANSCRIBING, then to IDLE or PROCESSING.
        """
        self.set_state(VoiceState.TRANSCRIBING)
        audio = self.recorder.stop_recording()

        if not audio or len(audio.raw_bytes) == 0:
            self.set_state(VoiceState.IDLE)
            res = VoiceResult(text="", error="No speech detected.")
            self._last_result = res
            return res

        # Run transcription in thread to avoid blocking event loop
        loop = asyncio.get_running_loop()
        res = await loop.run_in_executor(None, self.stt.transcribe, audio, language)
        self._last_result = res

        if res.error:
            self.set_state(VoiceState.ERROR, {"error": res.error})
        else:
            self.set_state(VoiceState.IDLE, {"text": res.text})

        return res

    def transcribe_audio_bytes(self, audio_bytes: bytes, language: Optional[str] = None) -> VoiceResult:
        """
        Transcribes external audio bytes (e.g. uploaded from frontend).
        """
        self.set_state(VoiceState.TRANSCRIBING)
        res = self.stt.transcribe(audio_bytes, language=language)
        self._last_result = res

        if res.error:
            self.set_state(VoiceState.ERROR, {"error": res.error})
        else:
            self.set_state(VoiceState.IDLE, {"text": res.text})
        return res

    # ------------------------------------------------------------------
    # Voice Command Execution
    # ------------------------------------------------------------------

    async def execute_voice_command(
        self,
        command_text: str,
        context: Optional[Dict[str, Any]] = None,
        await_completion: bool = True,
    ) -> AgentTask:
        """
        Submits transcribed text to the PersonalBrain pipeline.
        TextInput and Voice STT use the exact same normalization, planning,
        and execution flow.
        """
        clean_text = command_text.strip()
        if not clean_text:
            raise ValueError("Voice command text cannot be empty.")

        if not self.brain:
            raise RuntimeError("PersonalBrain is not configured on VoiceService.")

        self.set_state(VoiceState.PROCESSING, {"command": clean_text})

        # Submit task through standard PersonalBrain pipeline
        task_context = dict(context or {})
        task_context["source"] = "voice"
        task_context["is_spoken"] = True

        task = await self.brain.submit_task(clean_text, context=task_context)

        # Spoken acknowledgment
        if self.auto_speak and self.tts.is_available:
            subgoals_count = len(task.subgoals) if task.subgoals else 1
            ack_message = self.tts.format_task_start_response(subgoals_count)
            self.speak(ack_message)

        if await_completion:
            # Poll task completion
            while task.status in (
                TaskStatus.CREATED,
                TaskStatus.UNDERSTANDING,
                TaskStatus.PLANNING,
                TaskStatus.SELECTING_CAPABILITY,
                TaskStatus.EXECUTING,
                TaskStatus.VERIFYING,
            ):
                await asyncio.sleep(0.1)

            # Speak completion or status update
            if self.auto_speak and self.tts.is_available:
                if task.status == TaskStatus.COMPLETED:
                    spoken_done = self.tts.format_task_completion_response(
                        user_input=clean_text,
                        success=True,
                    )
                    self.speak(spoken_done)
                elif task.status == TaskStatus.AWAITING_USER:
                    if task.clarification_request:
                        q = task.clarification_request.get("question", "Mohon pilih salah satu opsi.")
                        self.speak(q)
                    elif task.confirmation_request:
                        warn = task.confirmation_request.get("warning", "Operasi memerlukan konfirmasi. Lanjut?")
                        self.speak(warn)
                elif task.status in (TaskStatus.FAILED, TaskStatus.BLOCKED):
                    spoken_fail = self.tts.format_task_completion_response(
                        user_input=clean_text,
                        success=False,
                        error_msg=task.error,
                    )
                    self.speak(spoken_fail)

        self.set_state(VoiceState.IDLE)
        return task

    # ------------------------------------------------------------------
    # Spoken Output & Interruption
    # ------------------------------------------------------------------

    def speak(self, text: str, interruptible: bool = True) -> TTSResult:
        """
        Synthesizes text aloud via the TTS provider and tracks state.
        """
        if not text.strip():
            return TTSResult(spoken_text="")

        self.set_state(VoiceState.SPEAKING, {"text": text})
        res = self.tts.speak(text, interruptible=interruptible)
        self.set_state(VoiceState.IDLE)
        return res

    def stop_speaking(self) -> None:
        """
        Immediately interrupts any currently speaking voice output.
        """
        self.tts.stop()
        self.set_state(VoiceState.IDLE)

    def stop(self) -> None:
        """
        Interrupts ongoing speech and halts any active microphone recording.
        """
        self.stop_speaking()
        if self.recorder.is_recording:
            self.recorder.stop_recording()
        self.set_state(VoiceState.IDLE)

    async def process_audio_command(
        self,
        audio_bytes: bytes,
        language: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        await_completion: bool = True,
    ) -> Dict[str, Any]:
        """
        Transcribes audio bytes and submits to the PersonalBrain pipeline.
        Returns execution summary dictionary.
        """
        transcription_res = self.transcribe_audio_bytes(audio_bytes, language=language)
        if transcription_res.error or not transcription_res.text:
            return {
                "status": "error",
                "error": transcription_res.error or "No speech detected in audio.",
                "transcription": "",
                "task_id": None,
            }

        task = await self.execute_voice_command(
            command_text=transcription_res.text,
            context=context,
            await_completion=await_completion,
        )
        return {
            "status": "success",
            "transcription": transcription_res.text,
            "task_id": task.task_id,
            "task": task,
        }
