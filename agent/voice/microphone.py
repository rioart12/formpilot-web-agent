"""
Native microphone capture and device detection for PCA desktop application.
Strictly in-memory ephemeral buffer: audio is never persisted to disk.
"""

import ctypes
import io
import logging
import sys
import threading
import time
from typing import List, Optional
import wave

from agent.voice.models import AudioSegment

logger = logging.getLogger("PCA.Microphone")


def is_microphone_available() -> bool:
    """
    Checks if a physical or virtual audio recording device is available on Windows.
    """
    if sys.platform == "win32":
        try:
            num_devs = ctypes.windll.winmm.waveInGetNumDevs()
            if num_devs > 0:
                return True
        except Exception:
            pass

    try:
        import sounddevice as sd
        devices = sd.query_devices()
        input_devices = [d for d in devices if d.get("max_input_channels", 0) > 0]
        return len(input_devices) > 0
    except Exception:
        return False


class MicrophoneRecorder:
    """
    Manages push-to-talk microphone audio recording.
    Stores audio samples in an ephemeral in-memory buffer.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        channels: int = 1,
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self._is_recording = False
        self._buffer: List[bytes] = []
        self._lock = threading.Lock()
        self._stream = None
        self._start_time: Optional[float] = None

    @property
    def is_recording(self) -> bool:
        return self._is_recording

    def start_recording(self) -> bool:
        """
        Begins push-to-talk recording from the default input device.
        Returns True if recording started, False if microphone is unavailable.
        """
        if self._is_recording:
            return True

        if not is_microphone_available():
            logger.warning("Microphone is not available on this system.")
            return False

        try:
            import numpy as np
            import sounddevice as sd

            with self._lock:
                self._buffer.clear()
                self._start_time = time.perf_counter()

            def audio_callback(indata, frames, time_info, status):
                if status:
                    logger.debug("Audio stream status: %s", status)
                # Convert float32 to int16 PCM bytes
                int16_data = (indata * 32767).astype(np.int16).tobytes()
                with self._lock:
                    self._buffer.append(int16_data)

            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype="float32",
                callback=audio_callback,
            )
            self._stream.start()
            self._is_recording = True
            logger.info("Microphone recording started.")
            return True

        except Exception as exc:
            logger.error("Failed to start microphone recording: %s", exc)
            self._is_recording = False
            return False

    def stop_recording(self) -> Optional[AudioSegment]:
        """
        Stops active recording and returns the AudioSegment.
        Clears internal buffer immediately.
        """
        if not self._is_recording:
            return None

        self._is_recording = False
        try:
            if self._stream is not None:
                self._stream.stop()
                self._stream.close()
                self._stream = None
        except Exception as exc:
            logger.warning("Error stopping audio stream: %s", exc)

        with self._lock:
            all_pcm = b"".join(self._buffer)
            self._buffer.clear()

        if not all_pcm:
            return None

        # Build WAV in memory
        wav_io = io.BytesIO()
        with wave.open(wav_io, "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)  # 16-bit
            wf.setframerate(self.sample_rate)
            wf.writeframes(all_pcm)

        wav_bytes = wav_io.getvalue()
        logger.info("Microphone recording stopped. Captured %d bytes.", len(wav_bytes))
        return AudioSegment(
            raw_bytes=wav_bytes,
            sample_rate=self.sample_rate,
            channels=self.channels,
            sample_width=2,
        )
