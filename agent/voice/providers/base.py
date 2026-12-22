"""
Abstract base classes for Speech-to-Text (STT) and Text-to-Speech (TTS) providers.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, Union

from agent.voice.models import AudioSegment, TTSResult, VoiceResult


class BaseSTTProvider(ABC):
    """Abstract interface for speech transcription providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the STT provider."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Returns True if the provider and its dependencies/models are operational."""
        pass

    @abstractmethod
    def transcribe(
        self,
        audio: Union[bytes, Path, str, AudioSegment],
        language: Optional[str] = None,
    ) -> VoiceResult:
        """
        Transcribes audio data or an audio file into structured text.
        """
        pass


class BaseTTSProvider(ABC):
    """Abstract interface for speech synthesis providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the TTS provider."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Returns True if the provider is operational."""
        pass

    @abstractmethod
    def speak(self, text: str, interruptible: bool = True) -> TTSResult:
        """
        Synthesizes and speaks text aloud.
        """
        pass

    @abstractmethod
    def stop(self) -> None:
        """
        Immediately halts any active speech output.
        """
        pass
