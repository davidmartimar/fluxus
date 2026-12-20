"""
Settings changed from the ⚙ window, applied live on top of config/settings.py.

The .env / environment values are the defaults; what the user saves in the window
goes to prefs.json ("settings") and wins over them, like every other UI choice.

    values = current()               # what the window shows
    problem = validate(values)       # None, or the field that's wrong
    apply(values)                    # sets config.settings.* (call on the UI thread)

The hotkey and the Whisper model also need the caller to act (re-register the
hotkey, reload the model): see main.save_settings.
"""

from __future__ import annotations

from typing import Any, Optional

from config import settings

WHISPER_MODELS = ("", "tiny", "base", "small", "medium", "large-v3", "large-v3-turbo")
DICTATION_LANGUAGES = ("", "es", "en", "auto")      # "" = same as the app
MAX_RECORDING_CHOICES = (30, 60, 120, 300, 600, 0)   # seconds; 0 = no limit
HOLD_RANGE = (0.2, 1.5)
TIMEOUT_RANGE = (3.0, 60.0)
HOTWORDS_MAX_CHARS = 500
AI_PROVIDERS = ("local", "openai", "anthropic", "gemini", "custom")

def current() -> dict[str, Any]:
    """What is in effect now (defaults + saved changes)."""
    return {
        "hotkey": settings.HOTKEY,
        "hold_seconds": settings.HOLD_SECONDS,
        "max_recording_seconds": settings.MAX_RECORDING_SECONDS,
        "dictation_language": settings.WHISPER_LANGUAGE if settings._LANGUAGE_EXPLICIT else "",
        "whisper_model": settings.WHISPER_MODEL,
        "hotwords": settings.WHISPER_HOTWORDS,
        "llm_timeout_seconds": settings.LLM_TIMEOUT_SECONDS,
        "ai_provider": settings.LLM_PROVIDER,
        "ai_base_url": settings.LLM_BASE_URL,
        "ai_model": settings.LLM_MODEL,
    }


# The .env / environment values, before any saved change.
DEFAULTS = current()

KEYS = ("hotkey", "hold_seconds", "max_recording_seconds", "dictation_language",
        "whisper_model", "hotwords", "llm_timeout_seconds",
        "ai_provider", "ai_base_url", "ai_model")
# What decides which AI server is used: changing any of these re-runs the AI search.
AI_KEYS = ("ai_provider", "ai_base_url", "ai_model")



def _ok(key: str, value: Any) -> bool:
    if key == "hotkey":
        return isinstance(value, str) and bool(value.strip()) and len(value) <= 60
    if key == "hold_seconds":
        return _number(value) and HOLD_RANGE[0] <= value <= HOLD_RANGE[1]
    if key == "max_recording_seconds":
        return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 3600
    if key == "dictation_language":
        return value in DICTATION_LANGUAGES
    if key == "whisper_model":
        return value in WHISPER_MODELS
    if key == "ai_provider":
        return value in AI_PROVIDERS
    if key == "ai_base_url":
        return isinstance(value, str) and len(value) <= 300 and (
            not value or value.startswith(("http://", "https://")))
    if key == "ai_model":
        return isinstance(value, str) and len(value) <= 120
    if key == "hotwords":
        return isinstance(value, str) and len(value) <= HOTWORDS_MAX_CHARS
    if key == "llm_timeout_seconds":
        return _number(value) and TIMEOUT_RANGE[0] <= value <= TIMEOUT_RANGE[1]
    return False


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def clean(saved: Any) -> dict[str, Any]:
    """Only the known, valid entries of a saved settings dict."""
    if not isinstance(saved, dict):
        return {}
    return {k: v for k, v in saved.items() if k in KEYS and _ok(k, v)}


def validate(values: dict[str, Any]) -> Optional[str]:
    """None if every value is acceptable, else the first wrong key."""
    for key in KEYS:
        if key in values and not _ok(key, values[key]):
            return key
    return None


def changes(values: dict[str, Any]) -> dict[str, Any]:
    """The entries of `values` that differ from the .env defaults (what to save)."""
    return {k: v for k, v in values.items() if k in KEYS and v != DEFAULTS.get(k)}


def apply(values: dict[str, Any], ui_language: str) -> None:
    """Put the valid entries of `values` into config.settings; the rest stay as they are
    (at start-up, the .env values)."""
    values = clean(values)
    if "hotkey" in values:
        settings.HOTKEY = values["hotkey"].strip().lower()
    if "hold_seconds" in values:
        settings.HOLD_SECONDS = float(values["hold_seconds"])
    if "max_recording_seconds" in values:
        settings.MAX_RECORDING_SECONDS = int(values["max_recording_seconds"])
    if "whisper_model" in values:
        settings.WHISPER_MODEL = values["whisper_model"]
    if "hotwords" in values:
        settings.WHISPER_HOTWORDS = values["hotwords"].strip()
    if "llm_timeout_seconds" in values:
        settings.LLM_TIMEOUT_SECONDS = float(values["llm_timeout_seconds"])
    if "ai_provider" in values:
        settings.LLM_PROVIDER = values["ai_provider"]
    if "ai_base_url" in values:
        settings.LLM_BASE_URL = values["ai_base_url"].strip().rstrip("/")
    if "ai_model" in values:
        settings.LLM_MODEL = values["ai_model"].strip()
    if "dictation_language" in values:
        settings.set_dictation_language(values["dictation_language"], ui_language)
