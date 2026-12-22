"""
Data models and state definitions for the PCA Voice Interaction subsystem.
"""

from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union


class VoiceState(str, Enum):
    """Lifecycle states for voice interaction."""
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    PROCESSING = "PROCESSING"
    SPEAKING = "SPEAKING"
    ERROR = "ERROR"


class VoiceResult:
    """Structured representation of speech-to-text transcription output."""

    def __init__(
        self,
        text: str,
        language: str = "id",
        confidence: float = 1.0,
        duration_ms: float = 0.0,
        provider: str = "whisper",
        error: Optional[str] = None,
        duration_seconds: Optional[float] = None,
        is_final: bool = True,
    ) -> None:
        self.text = text.strip()
        self.language = language
        self.confidence = float(confidence)
        if duration_seconds is not None:
            self.duration_ms = float(duration_seconds * 1000.0)
        else:
            self.duration_ms = float(duration_ms)
        self.provider = provider
        self.error = error
        self.is_final = is_final

    @property
    def duration_seconds(self) -> float:
        return self.duration_ms / 1000.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "language": self.language,
            "confidence": self.confidence,
            "duration_ms": self.duration_ms,
            "duration_seconds": self.duration_seconds,
            "provider": self.provider,
            "error": self.error,
            "is_final": self.is_final,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "VoiceResult":
        return cls(
            text=data.get("text", ""),
            language=data.get("language", "id"),
            confidence=data.get("confidence", 1.0),
            duration_ms=data.get("duration_ms", 0.0),
            provider=data.get("provider", "whisper"),
            error=data.get("error"),
            is_final=data.get("is_final", True),
        )

    def __repr__(self) -> str:
        return f"<VoiceResult text='{self.text}' lang='{self.language}' conf={self.confidence:.2f}>"


class AudioSegment:
    """In-memory representation of recorded audio data."""

    def __init__(
        self,
        raw_bytes: Optional[bytes] = None,
        sample_rate: int = 16000,
        channels: int = 1,
        sample_width: int = 2,
        data: Optional[bytes] = None,
    ) -> None:
        self.raw_bytes = data if data is not None else (raw_bytes or b"")
        self.sample_rate = sample_rate
        self.channels = channels
        self.sample_width = sample_width

    @property
    def duration_seconds(self) -> float:
        bytes_per_sample = self.sample_width * self.channels
        if bytes_per_sample == 0 or self.sample_rate == 0:
            return 0.0
        return len(self.raw_bytes) / (self.sample_rate * bytes_per_sample)

    @property
    def duration_ms(self) -> float:
        return self.duration_seconds * 1000.0

    def to_wav_bytes(self) -> bytes:
        import io
        import wave
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(self.sample_width)
            wf.setframerate(self.sample_rate)
            wf.writeframes(self.raw_bytes)
        return buf.getvalue()


class TTSResult:
    """Result metadata for text-to-speech output."""

    def __init__(
        self,
        spoken_text: str,
        duration_ms: float = 0.0,
        interrupted: bool = False,
        provider: str = "windows_sapi",
        error: Optional[str] = None,
        duration_seconds: Optional[float] = None,
    ) -> None:
        self.spoken_text = spoken_text
        if duration_seconds is not None:
            self.duration_ms = float(duration_seconds * 1000.0)
        else:
            self.duration_ms = duration_ms
        self.interrupted = interrupted
        self.provider = provider
        self.error = error

    @property
    def duration_seconds(self) -> float:
        return self.duration_ms / 1000.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "spoken_text": self.spoken_text,
            "duration_ms": self.duration_ms,
            "duration_seconds": self.duration_seconds,
            "interrupted": self.interrupted,
            "provider": self.provider,
            "error": self.error,
        }

