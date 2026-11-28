"""
Audio recorder using sounddevice.

Records microphone input into a numpy array (in-memory).
No audio is written to disk unless explicitly requested via as_wav_bytes().
The recorded buffer is discarded when clear() is called.

Usage:
    recorder = Recorder()
    recorder.start()
    # ... user speaks ...
    audio = recorder.stop()          # returns AudioData
    wav_bytes = audio.as_wav_bytes() # for OpenAI API
    numpy_arr = audio.samples        # for faster-whisper
    audio.clear()                    # purge from memory
"""

from __future__ import annotations

import io
import wave
import threading
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from config import settings

# sounddevice initialises PortAudio on import, and that call can block forever when
# Windows audio is broken (e.g. the Windows Audio service is stopped or wedged).
# Import it lazily, only from code paths that already run off the UI thread with a
# timeout, so FLUXUS itself can always start and show its window.
_sd_module = None


def _sd():
    global _sd_module
    if _sd_module is None:
        import sounddevice

        _sd_module = sounddevice
    return _sd_module


@dataclass
class AudioData:
    """Container for a single recording. Call clear() to purge it from memory."""

    samples: np.ndarray  # float32, shape (n_samples,), mono
    sample_rate: int

    def as_wav_bytes(self) -> bytes:
        """Encode to WAV and return as bytes (for OpenAI Whisper API)."""
        # Clip first: float samples slightly above 1.0 would wrap around in int16.
        pcm = (np.clip(self.samples, -1.0, 1.0) * 32767).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)  # 16-bit
            wf.setframerate(self.sample_rate)
            wf.writeframes(pcm.tobytes())
        return buf.getvalue()

    def as_wav_file_like(self) -> io.BytesIO:
        """Return a named BytesIO suitable for openai.audio.transcriptions.create()."""
        buf = io.BytesIO(self.as_wav_bytes())
        buf.name = "audio.wav"
        return buf

    def duration_seconds(self) -> float:
        return len(self.samples) / self.sample_rate

    def clear(self) -> None:
        """Zero out the buffer and release the numpy array."""
        self.samples[:] = 0
        self.samples = np.array([], dtype=np.float32)


# Level meter range: quieter than _LEVEL_FLOOR_DB shows as empty, louder than
# _LEVEL_CEIL_DB as full. Normal speech close to a mic sits around -35..-15 dBFS.
_LEVEL_FLOOR_DB = -60.0
_LEVEL_CEIL_DB = -10.0


def level_from_rms(rms: float) -> float:
    """Map an RMS amplitude (0..1) to a 0..1 meter value on a dB scale, which
    matches how loud speech *sounds* far better than a linear scale."""
    if rms <= 0:
        return 0.0
    db = 20.0 * np.log10(rms)
    return float(np.clip((db - _LEVEL_FLOOR_DB) / (_LEVEL_CEIL_DB - _LEVEL_FLOOR_DB), 0.0, 1.0))


def list_input_devices() -> list[tuple[int, str]]:
    """Return [(index, name), ...] for every device that supports microphone input."""
    out: list[tuple[int, str]] = []
    for idx, dev in enumerate(_sd().query_devices()):
        if dev.get("max_input_channels", 0) > 0:
            out.append((idx, dev["name"]))
    return out


def default_input_device() -> Optional[int]:
    """Return the system's default input device index, or None if unavailable."""
    try:
        idx = _sd().default.device[0]
        return int(idx) if idx is not None and idx >= 0 else None
    except Exception:
        return None


class Recorder:
    """Starts and stops microphone recording on demand."""

    def __init__(self, device: Optional[int] = None) -> None:
        self._chunks: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._stream = None  # sounddevice.InputStream while recording
        self._recording = False
        self._device: Optional[int] = device
        # Live feedback, written by the audio callback, read by the UI.
        self._level = 0.0
        self._frames = 0

    # ── Public API ────────────────────────────────────────────────────────────

    def set_device(self, device: Optional[int]) -> None:
        """Change the input device. Applies to the *next* start(); ignored mid-recording."""
        self._device = device

    def start(self) -> None:
        """Begin capturing audio from the configured (or default) microphone.
        Raises (sounddevice.PortAudioError etc.) if the device can't be opened;
        in that case the recorder stays idle."""
        if self._recording:
            return
        with self._lock:
            self._chunks.clear()
            self._frames = 0
            self._level = 0.0

        stream = _sd().InputStream(
            device=self._device,
            samplerate=settings.AUDIO_SAMPLE_RATE,
            channels=settings.AUDIO_CHANNELS,
            dtype="float32",
            callback=self._callback,
        )
        try:
            # Flag first so the very first callback buffer isn't dropped.
            self._recording = True
            stream.start()
        except Exception:
            self._recording = False
            stream.close()
            raise
        self._stream = stream

    def stop(self) -> AudioData:
        """
        Stop recording and return the captured audio.
        Raises RuntimeError if called without a prior start().
        """
        if not self._recording:
            raise RuntimeError("Recorder is not currently recording.")

        self._recording = False
        self._level = 0.0
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

        with self._lock:
            if self._chunks:
                samples = np.concatenate(self._chunks, axis=0).flatten()
            else:
                samples = np.array([], dtype=np.float32)
            self._chunks.clear()

        return AudioData(samples=samples, sample_rate=settings.AUDIO_SAMPLE_RATE)

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def level(self) -> float:
        """Loudness of the latest audio block, 0..1 (dB scale). 0 when idle."""
        return self._level if self._recording else 0.0

    @property
    def elapsed_seconds(self) -> float:
        """Seconds of audio captured so far in the current recording."""
        return self._frames / settings.AUDIO_SAMPLE_RATE

    # ── Internal ──────────────────────────────────────────────────────────────

    def _callback(
        self,
        indata: np.ndarray,
        frames: int,
        time,
        status,
    ) -> None:
        if status:
            print(f"[FLUXUS audio] {status}")
        if self._recording:
            with self._lock:
                self._chunks.append(indata.copy())
                self._frames += frames
            self._level = level_from_rms(float(np.sqrt(np.mean(np.square(indata)))))
