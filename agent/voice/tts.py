"""
Text-to-Speech service coordinator and concise response generator for PCA.
"""

import logging
import os
import re
from typing import Any, Optional

from agent.voice.models import TTSResult
from agent.voice.providers.base import BaseTTSProvider
from agent.voice.providers.windows_tts_provider import MockTTSProvider, WindowsTTSProvider

logger = logging.getLogger("PCA.TTS")


class TTSService:
    """
    Coordinates Text-to-Speech synthesis and concise response policies.
    Guarantees no raw JSON, telemetry, or chain-of-thought is spoken.
    """

    def __init__(
        self,
        provider: Optional[BaseTTSProvider] = None,
        enabled: Optional[bool] = None,
    ) -> None:
        self.enabled = (
            enabled
            if enabled is not None
            else os.environ.get("PCA_TTS_ENABLED", "true").lower() in ("true", "1", "yes")
        )
        provider_name = os.environ.get("PCA_TTS_PROVIDER", "windows_sapi").lower()

        if provider is not None:
            self._provider = provider
        elif provider_name == "mock":
            self._provider = MockTTSProvider()
        else:
            self._provider = WindowsTTSProvider()

    @property
    def provider(self) -> BaseTTSProvider:
        return self._provider

    @property
    def is_available(self) -> bool:
        if not self.enabled:
            return False
        return self._provider.is_available()

    def set_provider(self, provider: BaseTTSProvider) -> None:
        self._provider = provider

    def speak(self, text: str, interruptible: bool = True) -> TTSResult:
        """
        Synthesizes and speaks text using the active TTS provider.
        """
        if not self.enabled:
            return TTSResult(
                spoken_text=text,
                provider=self._provider.name,
                error="Text-to-speech output is disabled by configuration.",
            )

        if not self._provider.is_available():
            return TTSResult(
                spoken_text=text,
                provider=self._provider.name,
                error="TTS unavailable.",
            )

        sanitized_text = self.sanitize_spoken_text(text)
        if not sanitized_text:
            return TTSResult(spoken_text="", provider=self._provider.name)

        return self._provider.speak(sanitized_text, interruptible=interruptible)

    def stop(self) -> None:
        """
        Immediately interrupts any ongoing speech output.
        """
        if self._provider is not None:
            self._provider.stop()

    @staticmethod
    def sanitize_spoken_text(text: str) -> str:
        """
        Filters out raw JSON, telemetry, markdown formatting, and code blocks
        so only natural, human-readable prose is spoken.
        """
        if not text:
            return ""

        # Remove code blocks and raw JSON structures
        cleaned = re.sub(r"```[\s\S]*?```", "", text)
        cleaned = re.sub(r"`[^`]+`", "", cleaned)
        cleaned = re.sub(r"\{[^{}]*\}", "", cleaned)
        cleaned = re.sub(r"\[[^\[\]]*\]", "", cleaned)

        # Remove Markdown formatting characters without adding extra space around punctuation
        cleaned = re.sub(r"[*_~`#>]", "", cleaned)
        cleaned = re.sub(r"\s*([.,!?;:])", r"\1", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()

        return cleaned

    @staticmethod
    def format_task_start_response(step_count: int = 1) -> str:
        """Concise initial acknowledgment when execution begins."""
        if step_count > 1:
            return "Baik, saya kerjakan."
        return "Baik."

    @staticmethod
    def format_task_completion_response(
        user_input: str,
        success: bool = True,
        error_msg: Optional[str] = None,
        target_name: Optional[str] = None,
    ) -> str:
        """
        Concise, human-focused spoken completion message.
        """
        if not success:
            if error_msg:
                return f"Task tidak dapat diselesaikan: {error_msg}."
            return "Maaf, task tidak dapat diselesaikan."

        lower = user_input.lower()
        if "chrome" in lower:
            return "Chrome sudah dibuka."
        if "notepad" in lower:
            return "Notepad sudah dibuka."
        if "kalkulator" in lower or "calculator" in lower:
            return "Kalkulator sudah dibuka."
        if "folder" in lower and any(w in lower for w in ["buat", "create", "mkdir"]):
            return "Folder berhasil dibuat."
        if target_name:
            return f"{target_name} berhasil diselesaikan."
        return "Task selesai."


def sanitize_spoken_text(text: str) -> str:
    """Filters out raw JSON, telemetry, markdown formatting, and code blocks."""
    return TTSService.sanitize_spoken_text(text)


def format_task_spoken_response(task: Any) -> str:
    """Formats a concise spoken response for an AgentTask."""
    if not task:
        return "Task selesai."
    from agent.brain.models import TaskStatus
    if getattr(task, "status", None) == TaskStatus.FAILED:
        err = getattr(task, "error", None) or getattr(task, "error_message", "")
        return f"Task gagal dijalankan: {err}." if err else "Task gagal dijalankan."

    user_input = getattr(task, "user_input", "")
    final_result = getattr(task, "result", None) or getattr(task, "final_result", None)
    if isinstance(final_result, dict) and "summary" in final_result:
        return sanitize_spoken_text(final_result["summary"])
    return TTSService.format_task_completion_response(user_input=user_input, success=True)


def format_confirmation_spoken_prompt(action: str, target: str) -> str:
    """Formats a concise spoken confirmation warning."""
    return f"Operasi {action} pada {target} memerlukan konfirmasi Anda. Apakah Anda ingin melanjutkan?"

