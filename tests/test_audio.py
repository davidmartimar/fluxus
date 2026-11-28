import io
import wave

import numpy as np
import pytest

import src.audio.recorder as rec_mod
from src.audio.recorder import AudioData, Recorder


# ── AudioData ────────────────────────────────────────────────────────────────

def test_duration():
    assert AudioData(np.zeros(8000, np.float32), 16000).duration_seconds() == 0.5


def test_wav_bytes_are_16bit_mono_and_clipped():
    audio = AudioData(np.array([1.5, -1.5, 0.5, 0.0], np.float32), 16000)
    with wave.open(io.BytesIO(audio.as_wav_bytes())) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
        pcm = np.frombuffer(w.readframes(4), np.int16)
    # Out-of-range samples saturate instead of wrapping around.
    assert pcm.tolist() == [32767, -32767, 16383, 0]


def test_wav_file_like_has_name_for_openai_upload():
    buf = AudioData(np.zeros(10, np.float32), 16000).as_wav_file_like()
    assert buf.name == "audio.wav"


def test_clear_zeroes_and_releases_buffer():
    samples = np.ones(100, np.float32)
    audio = AudioData(samples, 16000)
    audio.clear()
    assert not samples.any()          # original memory zeroed
    assert len(audio.samples) == 0


# ── Recorder (sounddevice faked) ─────────────────────────────────────────────

class FakeStream:
    fail_on_start = False
    last: "FakeStream | None" = None

    def __init__(self, device, samplerate, channels, dtype, callback):
        self.device, self.callback = device, callback
        self.started = self.closed = False
        FakeStream.last = self

    def start(self):
        if FakeStream.fail_on_start:
            raise RuntimeError("Error opening InputStream")
        self.started = True

    def stop(self):
        self.started = False

    def close(self):
        self.closed = True

    def feed(self, values):
        self.callback(np.array(values, np.float32).reshape(-1, 1), len(values), None, None)


@pytest.fixture
def fake_sd(monkeypatch):
    import types

    FakeStream.fail_on_start = False
    FakeStream.last = None
    monkeypatch.setattr(rec_mod, "_sd", lambda: types.SimpleNamespace(InputStream=FakeStream))
    return FakeStream


def test_importing_fluxus_does_not_initialise_portaudio():
    """sounddevice's import initialises PortAudio, which can hang when Windows
    audio is broken; FLUXUS must be able to start (and show why) regardless."""
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    code = "import sys; import main, src.audio; print('sounddevice' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True,
                         text=True, timeout=60)
    assert out.stdout.strip() == "False", out.stderr


def test_records_chunks_in_order(fake_sd):
    r = Recorder(device=7)
    r.start()
    assert r.is_recording and fake_sd.last.device == 7
    fake_sd.last.feed([0.1, 0.2])
    fake_sd.last.feed([0.3])
    audio = r.stop()
    assert np.allclose(audio.samples, [0.1, 0.2, 0.3])
    assert not r.is_recording and fake_sd.last.closed


def test_failed_start_leaves_recorder_idle(fake_sd):
    fake_sd.fail_on_start = True
    r = Recorder()
    with pytest.raises(RuntimeError):
        r.start()
    assert not r.is_recording
    assert fake_sd.last.closed       # stream not leaked


def test_stop_without_start_raises(fake_sd):
    with pytest.raises(RuntimeError):
        Recorder().stop()


def test_new_recording_starts_empty(fake_sd):
    r = Recorder()
    r.start(); fake_sd.last.feed([0.5]); r.stop()
    r.start()
    assert len(r.stop().samples) == 0


def test_level_and_elapsed_follow_the_audio(fake_sd):
    r = Recorder()
    assert r.level == 0 and r.elapsed_seconds == 0
    r.start()
    fake_sd.last.feed([0.0] * 1600)                 # 0.1 s of silence
    assert r.level == 0
    fake_sd.last.feed([0.1, -0.1] * 800)            # 0.1 s of speech-level signal
    assert 0.7 < r.level < 0.9
    assert r.elapsed_seconds == pytest.approx(0.2)
    r.stop()
    assert r.level == 0                              # meter drops when stopped
    r.start()
    assert r.elapsed_seconds == 0                    # timer restarts per recording


@pytest.mark.parametrize("rms, expected", [
    (0.0, 0.0), (1e-4, 0.0), (0.001, 0.0),          # silence / noise floor
    (0.01, 0.4), (0.1, 0.8), (0.32, 1.0), (1.0, 1.0),
])
def test_level_scale_is_logarithmic_and_bounded(rms, expected):
    assert rec_mod.level_from_rms(rms) == pytest.approx(expected, abs=0.01)


def test_device_change_applies_to_next_start(fake_sd):
    r = Recorder(device=1)
    r.set_device(4)
    r.start()
    assert fake_sd.last.device == 4
