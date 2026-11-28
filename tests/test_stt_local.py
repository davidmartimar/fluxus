import types

import numpy as np
import pytest

import src.stt.local as local
from config import settings
from src.audio.recorder import AudioData
from src.stt.base import STTError


def seg(text, no_speech=0.0, logprob=-0.2):
    return types.SimpleNamespace(text=text, no_speech_prob=no_speech, avg_logprob=logprob)


class FakeModel:
    def __init__(self, segments):
        self.segments = segments
        self.kwargs = None

    def transcribe(self, samples, **kwargs):
        self.kwargs = kwargs
        return iter(self.segments), None


@pytest.fixture
def no_cuda(monkeypatch):
    monkeypatch.setattr(local, "_cuda_runtime_available", lambda: False)


@pytest.fixture
def with_cuda(monkeypatch):
    monkeypatch.setattr(local, "_cuda_runtime_available", lambda: True)


AUDIO = AudioData(np.zeros(16000, np.float32), 16000)


# ── Model choice ─────────────────────────────────────────────────────────────

def test_model_defaults_by_device(monkeypatch):
    monkeypatch.setattr(settings, "WHISPER_MODEL", "")
    assert local._model_for("cuda") == "large-v3-turbo"
    assert local._model_for("cpu") == "small"


def test_explicit_model_wins(monkeypatch):
    monkeypatch.setattr(settings, "WHISPER_MODEL", "base")
    assert local._model_for("cuda") == local._model_for("cpu") == "base"


# ── Device resolution ────────────────────────────────────────────────────────

def test_auto_uses_cuda_when_available(monkeypatch, with_cuda):
    monkeypatch.setattr(settings, "WHISPER_DEVICE", "auto")
    e = local.LocalWhisperEngine()
    assert e.device == "cuda" and e.user_choice == "auto"


def test_auto_falls_back_to_cpu(monkeypatch, no_cuda):
    monkeypatch.setattr(settings, "WHISPER_DEVICE", "auto")
    assert local.LocalWhisperEngine().device == "cpu"


def test_set_device_validates_and_drops_model(no_cuda):
    e = local.LocalWhisperEngine()
    e._model = object()
    e.set_device("cpu")
    assert e._model is None and e.user_choice == "cpu"
    with pytest.raises(ValueError):
        e.set_device("gpu")


def test_explicit_cuda_without_runtime_raises_clean_error(monkeypatch, no_cuda):
    e = local.LocalWhisperEngine()
    e.set_device("cuda")  # _resolve_device keeps the explicit choice
    with pytest.raises(STTError, match="cublas"):
        e.warmup()


def test_auto_cuda_load_failure_falls_back_to_cpu(monkeypatch, with_cuda):
    monkeypatch.setattr(settings, "WHISPER_DEVICE", "auto")
    monkeypatch.setattr(settings, "WHISPER_MODEL", "")
    loaded = []

    class FakeWhisper:
        def __init__(self, name, device, compute_type):
            if device == "cuda":
                raise RuntimeError("CUDA out of memory")
            loaded.append((name, device, compute_type))

    monkeypatch.setattr(local, "WhisperModel", FakeWhisper)
    e = local.LocalWhisperEngine()
    e.warmup()
    assert loaded == [("small", "cpu", "int8")]   # CPU default model, not the CUDA one
    assert e.device == "cpu" and e.model_name == "small"


# ── Transcription ────────────────────────────────────────────────────────────

def test_empty_audio_returns_empty_without_loading(no_cuda):
    e = local.LocalWhisperEngine()
    assert e.transcribe(AudioData(np.array([], np.float32), 16000)) == ""
    assert e._model is None


def test_transcribe_passes_quality_options(monkeypatch, no_cuda):
    monkeypatch.setattr(settings, "WHISPER_LANGUAGE", "es")
    monkeypatch.setattr(settings, "WHISPER_INITIAL_PROMPT", "Hola, ¿qué tal?")
    monkeypatch.setattr(settings, "WHISPER_HOTWORDS", "GitHub, FLUXUS")
    monkeypatch.setattr(settings, "VAD_THRESHOLD", 0.35)
    monkeypatch.setattr(settings, "VAD_SPEECH_PAD_MS", 600)
    e = local.LocalWhisperEngine()
    e._model = model = FakeModel([seg(" Hola "), seg(" mundo.")])
    assert e.transcribe(AUDIO) == "Hola mundo."
    kw = model.kwargs
    assert kw["language"] == "es"
    assert kw["initial_prompt"] == "Hola, ¿qué tal?"
    assert kw["hotwords"] == "GitHub, FLUXUS"
    assert kw["condition_on_previous_text"] is False
    assert kw["vad_filter"] is True
    assert kw["vad_parameters"] == {"threshold": 0.35, "speech_pad_ms": 600}


def test_empty_hints_are_not_sent_and_auto_language(monkeypatch, no_cuda):
    monkeypatch.setattr(settings, "WHISPER_LANGUAGE", "auto")
    monkeypatch.setattr(settings, "WHISPER_INITIAL_PROMPT", "")
    monkeypatch.setattr(settings, "WHISPER_HOTWORDS", "")
    e = local.LocalWhisperEngine()
    e._model = model = FakeModel([seg("x")])
    e.transcribe(AUDIO)
    assert model.kwargs["language"] is None
    assert model.kwargs["initial_prompt"] is None
    assert model.kwargs["hotwords"] is None


def test_hallucinated_segments_are_dropped(no_cuda):
    e = local.LocalWhisperEngine()
    e._model = FakeModel([
        seg("Texto real."),
        seg("Subtítulos realizados por la comunidad de Amara.org"),
        seg("Gracias por ver.", no_speech=0.9, logprob=-1.5),  # silence + low confidence
        seg("Seguro.", no_speech=0.9, logprob=-0.3),            # confident → kept
        seg("   "),
    ])
    assert e.transcribe(AUDIO) == "Texto real. Seguro."


def test_model_errors_become_stt_error(no_cuda):
    class Boom:
        def transcribe(self, *a, **k):
            raise RuntimeError("kaboom")

    e = local.LocalWhisperEngine()
    e._model = Boom()
    with pytest.raises(STTError, match="kaboom"):
        e.transcribe(AUDIO)


def test_transcribe_survives_concurrent_device_change(no_cuda):
    """set_device() drops self._model; an in-flight transcribe keeps its own reference."""
    e = local.LocalWhisperEngine()

    class DropsModel(FakeModel):
        def transcribe(self, samples, **kw):
            e.set_device("cpu")          # simulates the UI changing device mid-call
            return super().transcribe(samples, **kw)

    e._model = DropsModel([seg("ok")])
    assert e.transcribe(AUDIO) == "ok"
