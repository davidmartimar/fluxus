import importlib
import sys

import pytest

from src.ui import _screen


# ── Screen clamping ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("pos, expected", [
    ((100, 100), (100, 100)),        # already inside
    ((-500, -500), (0, 0)),          # off the top-left
    ((5000, 5000), (1620, 780)),     # off the bottom-right → flush with the edge
    ((1700, 50), (1620, 50)),        # partly outside on one axis
])
def test_clamp_into_area(pos, expected):
    assert _screen.clamp(*pos, 300, 300, (0, 0, 1920, 1080)) == expected


def test_clamp_without_area_is_noop():
    assert _screen.clamp(-9000, 7, 10, 10, None) == (-9000, 7)


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 monitor API")
def test_work_area_of_nearest_monitor_contains_a_clamped_window():
    area = _screen.work_area(-100000, -100000, 300, 285)  # far off any monitor
    assert area is not None
    x, y = _screen.clamp(-100000, -100000, 300, 285, area)
    left, top, right, bottom = area
    assert left <= x <= right - 300 and top <= y <= bottom - 285


# ── Settings parsing (module reloaded with a controlled environment) ─────────

@pytest.fixture
def reload_settings(monkeypatch):
    import dotenv
    from config import settings

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: None)  # ignore any real .env
    for var in ("FLUXUS_AUTO_PASTE", "FLUXUS_LANGUAGE", "FLUXUS_INITIAL_PROMPT",
                "FLUXUS_WHISPER_MODEL", "FLUXUS_VAD_THRESHOLD", "FLUXUS_MAX_RECORDING_SECONDS",
                "FLUXUS_POLISH_LEVEL"):
        monkeypatch.delenv(var, raising=False)

    def load(**env):
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        return importlib.reload(settings)

    yield load
    monkeypatch.undo()
    importlib.reload(settings)  # restore module state for other tests


def test_defaults(reload_settings):
    s = reload_settings()
    assert s.AUTO_PASTE is True
    assert s.WHISPER_MODEL == ""            # → chosen per device
    assert s.WHISPER_LANGUAGE == "es"
    assert "¿" in s.WHISPER_INITIAL_PROMPT  # built-in Spanish style sample
    assert s.VAD_THRESHOLD == 0.35


def test_auto_paste_parsing(reload_settings):
    assert reload_settings(FLUXUS_AUTO_PASTE="False").AUTO_PASTE is False
    assert reload_settings(FLUXUS_AUTO_PASTE="TRUE").AUTO_PASTE is True


def test_prompt_follows_language_and_can_be_disabled(reload_settings):
    assert "how are you" in reload_settings(FLUXUS_LANGUAGE="en").WHISPER_INITIAL_PROMPT
    assert reload_settings(FLUXUS_LANGUAGE="auto").WHISPER_INITIAL_PROMPT == ""
    assert reload_settings(FLUXUS_INITIAL_PROMPT="").WHISPER_INITIAL_PROMPT == ""


@pytest.mark.parametrize("raw, expected", [
    (None, "suave"), ("A fondo", "a fondo"), ("suave", "suave"), ("máximo", "suave"),
])
def test_polish_level(reload_settings, raw, expected):
    env = {} if raw is None else {"FLUXUS_POLISH_LEVEL": raw}
    assert reload_settings(**env).POLISH_LEVEL == expected


@pytest.mark.parametrize("raw, expected", [
    (None, 120), ("300", 300), ("0", 0), ("-5", 0), ("dos minutos", 120),
])
def test_max_recording_seconds(reload_settings, raw, expected):
    env = {} if raw is None else {"FLUXUS_MAX_RECORDING_SECONDS": raw}
    assert reload_settings(**env).MAX_RECORDING_SECONDS == expected


def test_explicit_model_is_stripped(reload_settings):
    assert reload_settings(FLUXUS_WHISPER_MODEL="  medium ").WHISPER_MODEL == "medium"
