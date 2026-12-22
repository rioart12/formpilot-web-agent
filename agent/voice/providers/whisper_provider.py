"""
Local Whisper STT provider using faster-whisper and deterministic MockSTTProvider.
"""

import io
import logging
import os
from pathlib import Path
import tempfile
import time
from typing import Optional, Union
import wave

from agent.voice.models import AudioSegment, VoiceResult
from agent.voice.providers.base import BaseSTTProvider

logger = logging.getLogger("PCA.WhisperProvider")


class WhisperSTTProvider(BaseSTTProvider):
    """
    Offline local speech recognition provider based on faster-whisper.
    Processes audio on-device without external API calls or network transmission.
    """

    def __init__(
        self,
        model_size: Optional[str] = None,
        device: Optional[str] = None,
        compute_type: Optional[str] = None,
        default_language: Optional[str] = None,
        initial_prompt: Optional[str] = None,
    ) -> None:
        self._model_size = model_size or os.environ.get("PCA_STT_MODEL", "base")
        self._device = device or os.environ.get("PCA_STT_DEVICE", "cpu")
        self._compute_type = compute_type or os.environ.get("PCA_STT_COMPUTE_TYPE", "int8")
        self._default_language = default_language or os.environ.get("PCA_STT_LANGUAGE", "id")
        self._initial_prompt = initial_prompt or os.environ.get(
            "PCA_STT_INITIAL_PROMPT",
            "Buka Notepad, buka Chrome, buka kalkulator, cari berita di Google, buat folder, jalankan terminal."
        )
        self._model = None
        self._init_error = None

    @property
    def name(self) -> str:
        return "whisper"

    @property
    def model_size(self) -> str:
        return self._model_size

    def is_available(self) -> bool:
        if self._init_error:
            return False
        try:
            import faster_whisper
            return True
        except ImportError as exc:
            self._init_error = str(exc)
            return False

    def _get_model(self):
        """Lazy-loads the faster-whisper model on first transcription request."""
        if self._model is not None:
            return self._model

        if not self.is_available():
            raise RuntimeError(f"faster-whisper is not available: {self._init_error}")

        from faster_whisper import WhisperModel
        logger.info(
            "Loading faster-whisper model '%s' (device=%s, compute_type=%s)",
            self._model_size,
            self._device,
            self._compute_type,
        )
        try:
            self._model = WhisperModel(
                self._model_size,
                device=self._device,
                compute_type=self._compute_type,
            )
            return self._model
        except Exception as exc:
            self._init_error = str(exc)
            logger.error("Failed to load faster-whisper model: %s", exc)
            raise

    def transcribe(
        self,
        audio: Union[bytes, Path, str, AudioSegment],
        language: Optional[str] = None,
    ) -> VoiceResult:
        """
        Transcribes speech audio into normalized text.
        Never fabricates results if recognition fails or audio is empty.
        """
        if not self.is_available():
            return VoiceResult(
                text="",
                provider=self.name,
                error="Voice input unavailable (faster-whisper not installed or model missing).",
            )

        start_time = time.perf_counter()
        temp_audio_path = None

        try:
            if isinstance(audio, (str, Path)):
                input_source = str(audio)
            elif isinstance(audio, AudioSegment):
                # Write WAV bytes to ephemeral temp file
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                    temp_audio_path = tf.name
                    with wave.open(tf.name, "wb") as wf:
                        wf.setnchannels(audio.channels)
                        wf.setsampwidth(audio.sample_width)
                        wf.setframerate(audio.sample_rate)
                        wf.writeframes(audio.raw_bytes)
                input_source = temp_audio_path
            elif isinstance(audio, bytes):
                # Detect container: WebM/MKV starts with \x1a\x45\xdf\xa3, RIFF starts with RIFF
                suffix = ".webm" if (audio and audio[:4] == b"\x1a\x45\xdf\xa3") else ".wav"
                with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tf:
                    temp_audio_path = tf.name
                    tf.write(audio)
                input_source = temp_audio_path
            else:
                return VoiceResult(text="", provider=self.name, error="Invalid audio input format.")

            model = self._get_model()
            lang_param = language or self._default_language or os.environ.get("PCA_STT_LANGUAGE", "id")
            if lang_param and lang_param.lower() in ("auto", "none"):
                lang_param = None

            # Transcription parameters to eliminate repetitive hallucination loops
            transcribe_kwargs = {
                "language": lang_param,
                "initial_prompt": self._initial_prompt,
                "beam_size": 5,
                "condition_on_previous_text": False,
                "repetition_penalty": 1.2,
                "no_repeat_ngram_size": 3,
                "hallucination_silence_threshold": 1.5,
            }

            try:
                segments, info = model.transcribe(
                    input_source,
                    vad_filter=True,
                    **transcribe_kwargs,
                )
                text_parts = [seg.text.strip() for seg in segments if seg.text.strip()]
            except Exception as vad_err:
                logger.warning(
                    "Whisper VAD filter unavailable or failed (%s); retrying with vad_filter=False",
                    vad_err,
                )
                segments, info = model.transcribe(
                    input_source,
                    vad_filter=False,
                    **transcribe_kwargs,
                )
                text_parts = [seg.text.strip() for seg in segments if seg.text.strip()]

            full_text = " ".join(text_parts).strip()
            detected_lang = getattr(info, "language", lang_param or "id")
            probability = getattr(info, "language_probability", 1.0)
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0

            # Reject non-Latin Asian script hallucinations (kana/kanji/hangul) if target is id or en
            if lang_param in ("id", "en") and full_text:
                has_cjk_or_kana = any(
                    '\u3040' <= char <= '\u30ff' or  # Hiragana and Katakana
                    '\u4e00' <= char <= '\u9fff' or  # CJK Ideographs
                    '\uac00' <= char <= '\ud7af'     # Hangul
                    for char in full_text
                )
                if has_cjk_or_kana:
                    logger.warning(
                        "Rejected non-Latin hallucinated transcript ('%s') for target language=%s",
                        full_text,
                        lang_param,
                    )
                    full_text = ""

            return VoiceResult(
                text=full_text,
                language=detected_lang,
                confidence=float(probability),
                duration_ms=elapsed_ms,
                provider=self.name,
            )

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            logger.warning("Whisper transcription error: %s", exc)
            return VoiceResult(
                text="",
                duration_ms=elapsed_ms,
                provider=self.name,
                error=f"Transcription failure: {exc}",
            )
        finally:
            if temp_audio_path and os.path.exists(temp_audio_path):
                try:
                    os.unlink(temp_audio_path)
                except OSError:
                    pass


class MockSTTProvider(BaseSTTProvider):
    """Deterministic mock provider for unit tests and offline testing."""

    def __init__(
        self,
        canned_text: str = "Buka Chrome lalu buka Google",
        language: str = "id",
        confidence: float = 0.98,
        available: bool = True,
        default_transcription: Optional[str] = None,
    ) -> None:
        self.canned_text = default_transcription if default_transcription is not None else canned_text
        self.canned_language = language
        self.confidence = confidence
        self._available = available
        self.transcribe_calls = []

    @property
    def name(self) -> str:
        return "mock"

    def is_available(self) -> bool:
        return self._available

    def set_available(self, available: bool) -> None:
        self._available = available

    def set_canned_text(self, text: str) -> None:
        self.canned_text = text

    def transcribe(
        self,
        audio: Union[bytes, Path, str, AudioSegment],
        language: Optional[str] = None,
    ) -> VoiceResult:
        self.transcribe_calls.append({"audio": audio, "language": language})
        if not self._available:
            return VoiceResult(
                text="",
                provider=self.name,
                error="Voice input unavailable.",
            )

        return VoiceResult(
            text=self.canned_text,
            language=language or self.canned_language,
            confidence=self.confidence,
            duration_ms=15.0,
            provider=self.name,
        )
