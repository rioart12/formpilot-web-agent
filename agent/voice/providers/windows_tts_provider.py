"""
Windows native SAPI.SpVoice TTS provider and MockTTSProvider.
"""

import logging
import sys
import threading
import time
from typing import Optional

from agent.voice.models import TTSResult
from agent.voice.providers.base import BaseTTSProvider

import queue

logger = logging.getLogger("PCA.WindowsTTSProvider")


class WindowsTTSProvider(BaseTTSProvider):
    """
    Windows native Speech API (SAPI.SpVoice) TTS provider.
    Runs locally offline with zero external network dependencies.
    Supports asynchronous speech output and immediate user interruption.
    Uses a dedicated worker thread to maintain COM apartment isolation.
    """

    # SAPI SVSpeechVoiceFlags constants
    SVSFDefault = 0
    SVSFlagsAsync = 1
    SVSFPurgeBeforeSpeak = 2

    def __init__(self, rate: int = 1, volume: int = 100) -> None:
        self.rate = rate
        self.volume = volume
        self._queue: queue.Queue = queue.Queue()
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._speaking = False
        self._current_text = ""
        self._init_worker()

    @property
    def name(self) -> str:
        return "windows_sapi"

    def is_available(self) -> bool:
        if sys.platform != "win32":
            return False
        try:
            import win32com.client
            return True
        except ImportError:
            return False

    def _init_worker(self) -> None:
        if sys.platform != "win32" or not self.is_available():
            return
        if self._worker_thread is not None and self._worker_thread.is_alive():
            return
        self._stop_event.clear()
        self._worker_thread = threading.Thread(
            target=self._worker_loop,
            daemon=True,
            name="PCA-WindowsSAPIWorker",
        )
        self._worker_thread.start()

    def _worker_loop(self) -> None:
        """Dedicated COM worker thread for SAPI.SpVoice operations."""
        speaker = None
        has_pythoncom = False
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            has_pythoncom = True
            speaker = win32com.client.Dispatch("SAPI.SpVoice")
            speaker.Rate = self.rate
            speaker.Volume = self.volume
        except Exception as e:
            logger.warning("Failed to initialize SAPI in worker thread: %s", e)
            return

        while not self._stop_event.is_set():
            try:
                cmd, text = self._queue.get(timeout=0.15)
            except queue.Empty:
                continue

            try:
                if cmd == "speak":
                    with self._lock:
                        self._speaking = True
                        self._current_text = text
                    speaker.Speak(text, self.SVSFlagsAsync | self.SVSFPurgeBeforeSpeak)
                elif cmd == "stop":
                    with self._lock:
                        self._speaking = False
                        self._current_text = ""
                    speaker.Speak("", self.SVSFPurgeBeforeSpeak)
            except Exception as exc:
                logger.debug("SAPI error in worker: %s", exc)
                with self._lock:
                    self._speaking = False

        try:
            if speaker is not None:
                speaker.Speak("", self.SVSFPurgeBeforeSpeak)
                speaker = None
            if has_pythoncom:
                pythoncom.CoUninitialize()
        except Exception:
            pass

    def speak(self, text: str, interruptible: bool = True) -> TTSResult:
        """
        Synthesizes and speaks text using the Windows Speech API.
        Concise, human-focused spoken output.
        """
        clean_text = text.strip()
        if not clean_text:
            return TTSResult(spoken_text="", duration_ms=0.0, provider=self.name)

        if not self.is_available():
            return TTSResult(
                spoken_text=clean_text,
                duration_ms=0.0,
                provider=self.name,
                error="Windows TTS is unavailable.",
            )

        self._init_worker()
        start_time = time.perf_counter()
        self._queue.put(("speak", clean_text))
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        return TTSResult(
            spoken_text=clean_text,
            duration_ms=elapsed_ms,
            interrupted=False,
            provider=self.name,
        )

    def stop(self) -> None:
        """
        Immediately interrupts any currently speaking voice output.
        """
        self._queue.put(("stop", ""))


class MockTTSProvider(BaseTTSProvider):
    """Deterministic mock TTS provider for testing and headless execution."""

    def __init__(self, available: bool = True) -> None:
        self._available = available
        self.spoken_log = []
        self._stopped = False

    @property
    def name(self) -> str:
        return "mock"

    def is_available(self) -> bool:
        return self._available

    def set_available(self, available: bool) -> None:
        self._available = available

    def speak(self, text: str, interruptible: bool = True) -> TTSResult:
        self.spoken_log.append(text)
        self._stopped = False
        if not self._available:
            return TTSResult(
                spoken_text=text,
                duration_ms=0.0,
                provider=self.name,
                error="TTS unavailable.",
            )

        return TTSResult(
            spoken_text=text,
            duration_ms=10.0,
            interrupted=False,
            provider=self.name,
        )

    def stop(self) -> None:
        self._stopped = True

    @property
    def stopped(self) -> bool:
        return self._stopped

    @property
    def last_spoken(self) -> Optional[str]:
        return self.spoken_log[-1] if self.spoken_log else None
