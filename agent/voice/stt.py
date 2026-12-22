"""
Speech-to-Text service coordinator for PCA.
"""

import logging
import os
from pathlib import Path
from typing import Optional, Union

from agent.voice.models import AudioSegment, VoiceResult
from agent.voice.providers.base import BaseSTTProvider
from agent.voice.providers.whisper_provider import MockSTTProvider, WhisperSTTProvider

logger = logging.getLogger("PCA.STT")


class STTService:
    """
    Coordinates STT transcription requests across configured providers.
    Enforces privacy by ensuring all transcription occurs locally.
    """

    def __init__(
        self,
        provider: Optional[BaseSTTProvider] = None,
        enabled: Optional[bool] = None,
    ) -> None:
        self.enabled = (
            enabled
            if enabled is not None
            else os.environ.get("PCA_STT_ENABLED", "true").lower() in ("true", "1", "yes")
        )
        provider_name = os.environ.get("PCA_STT_PROVIDER", "whisper").lower()

        if provider is not None:
            self._provider = provider
        elif provider_name == "mock":
            self._provider = MockSTTProvider()
        else:
            self._provider = WhisperSTTProvider()

    @property
    def provider(self) -> BaseSTTProvider:
        return self._provider

    @property
    def is_available(self) -> bool:
        if not self.enabled:
            return False
        return self._provider.is_available()

    def set_provider(self, provider: BaseSTTProvider) -> None:
        self._provider = provider

    def transcribe(
        self,
        audio: Union[bytes, Path, str, AudioSegment],
        language: Optional[str] = None,
    ) -> VoiceResult:
        """
        Transcribes speech audio into normalized text.
        Never fabricates transcription when speech recognition is unavailable.
        """
        if not self.enabled:
            return VoiceResult(
                text="",
                provider=self._provider.name,
                error="Voice input is disabled by configuration.",
            )

        if not self._provider.is_available():
            return VoiceResult(
                text="",
                provider=self._provider.name,
                error="Voice input unavailable.",
            )

        return self._provider.transcribe(audio=audio, language=language)
