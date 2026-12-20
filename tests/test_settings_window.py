"""⚙ Settings window: values saved to prefs and applied live (hotkey, hold time,
recording limit, dictation language, Whisper model, vocabulary, AI time limit)."""

import pytest

from config import settings
from src import user_settings
from src.prefs import Prefs
from src.ui.settings_window import combo_from_event, needs_modifier
from tests.test_pipeline import env, status  # noqa: F401 (fixture)

# ── Pure parts ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("keysym, keycode, state, combo", [
    ("space", 0x20, 0x4 | 0x1, "ctrl+shift+space"),
    ("R", 0x52, 0x4 | 0x1, "ctrl+shift+r"),             # Shift makes the keysym upper case
    ("exclam", 0x31, 0x4 | 0x1, "ctrl+shift+1"),        # …and "1" into "!": use the key code
    ("d", 0x44, 0x20000, "alt+d"),
    ("F9", 0x78, 0, "f9"),
    ("Return", 0x0D, 0x4, "ctrl+enter"),
    ("Prior", 0x21, 0x4, "ctrl+page up"),
    ("Control_L", 0x11, 0x4, None),                     # a modifier alone: keep waiting
])
def test_combo_from_event(keysym, keycode, state, combo):
    assert combo_from_event(keysym, keycode, state) == combo


@pytest.mark.parametrize("combo, needs", [
    ("a", True), ("space", True), ("f9", False), ("f12", False), ("ctrl+a", False),
])
def test_bare_keys_need_a_modifier(combo, needs):
    assert needs_modifier(combo) is needs


def test_clean_keeps_only_valid_entries():
    saved = {"hotkey": "ctrl+alt+d", "hold_seconds": 9.0, "max_recording_seconds": 300,
             "whisper_model": "huge", "dictation_language": "en", "unknown": 1}
    assert user_settings.clean(saved) == {"hotkey": "ctrl+alt+d", "max_recording_seconds": 300,
                                          "dictation_language": "en"}
    assert user_settings.clean("nonsense") == {}


def test_only_changes_from_the_defaults_are_saved():
    values = {**user_settings.DEFAULTS, "hold_seconds": 0.8}
    assert user_settings.changes(values) == {"hold_seconds": 0.8}


def test_apply_and_back_to_defaults():
    user_settings.apply({"hotkey": "Ctrl+Alt+D", "max_recording_seconds": 60,
                         "dictation_language": "auto", "hotwords": " Marcasombra "}, "es")
    assert settings.HOTKEY == "ctrl+alt+d" and settings.MAX_RECORDING_SECONDS == 60
    assert settings.WHISPER_LANGUAGE == "auto" and settings.WHISPER_INITIAL_PROMPT == ""
    assert settings.WHISPER_HOTWORDS == "Marcasombra"
    user_settings.apply(user_settings.DEFAULTS, "es")       # "Defaults" + Save
    assert settings.HOTKEY == user_settings.DEFAULTS["hotkey"]
    assert settings.MAX_RECORDING_SECONDS == user_settings.DEFAULTS["max_recording_seconds"]


def test_fixed_dictation_language_survives_a_ui_language_change(monkeypatch):
    monkeypatch.setattr(settings, "_PROMPT_EXPLICIT", False)
    user_settings.apply({"dictation_language": "en"}, "es")
    settings.apply_language("es")                       # ☰ → 🌐 Español
    assert settings.WHISPER_LANGUAGE == "en"
    assert settings.WHISPER_INITIAL_PROMPT == settings._DEFAULT_PROMPTS["en"]
    user_settings.apply({"dictation_language": ""}, "es")    # back to "same as the app"
    assert settings.WHISPER_LANGUAGE == "es"


def test_prefs_store_the_settings_dict(data_dir):
    Prefs().update(settings={"hold_seconds": 0.8})
    assert Prefs().get("settings") == {"hold_seconds": 0.8}
    Prefs().update(settings="nonsense")
    assert Prefs().get("settings") == {"hold_seconds": 0.8}


# ── The window, driving the real app ─────────────────────────────────────────


def _menu_labels(menu):
    return [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)
            if menu.type(i) not in ("separator",)]


@pytest.mark.gui
def test_save_applies_live_and_persists(env, data_dir, fake_keyboard):
    def scenario(app):
        yield 0.3
        menu = app._build_command_menu()
        assert "⚙  Ajustes…" in _menu_labels(menu)
        menu.destroy()
        app.open_settings(); yield 0.3
        win = app._settings_window
        assert win.values() == user_settings.current()

        win._hotkey = "ctrl+alt+d"
        win._hold.set(0.8)
        win._max.set("5 min")
        win._lang.set("English")
        win._hotwords.insert(0, "Marcasombra, Kubernetes")
        win._timeout.set(20)
        win.save(); yield 0.2

        assert app._settings_window is None              # closed on success
        assert fake_keyboard.hotkeys == ["ctrl+alt+d"]   # the old one was removed
        assert settings.HOTKEY == "ctrl+alt+d"
        assert settings.HOLD_SECONDS == 0.8
        assert settings.MAX_RECORDING_SECONDS == 300
        assert settings.WHISPER_LANGUAGE == "en"
        assert settings.WHISPER_HOTWORDS == "Marcasombra, Kubernetes"
        assert settings.LLM_TIMEOUT_SECONDS == 20.0
        assert status(app) == "✓ Ajustes guardados"
        saved = Prefs().get("settings")
        assert saved["hotkey"] == "ctrl+alt+d" and saved["max_recording_seconds"] == 300
        assert "whisper_model" not in saved               # unchanged → not saved

        # The new hotkey records; the old one is gone.
        fake_keyboard.callbacks["ctrl+alt+d"](); yield 0.1
        assert app._state == "recording"
        app._toggle_record(); yield 0.6

    env.run(scenario)


@pytest.mark.gui
def test_saved_settings_apply_at_start(env, data_dir, fake_keyboard):
    Prefs().update(settings={"hotkey": "ctrl+alt+d", "max_recording_seconds": 60})

    def scenario(app):
        yield 0.3
        assert fake_keyboard.hotkeys == ["ctrl+alt+d"]
        assert settings.MAX_RECORDING_SECONDS == 60

    env.run(scenario)


@pytest.mark.gui
def test_rejected_hotkey_keeps_the_window_open_and_the_old_hotkey(env, data_dir, fake_keyboard):
    def scenario(app):
        yield 0.3
        old = settings.HOTKEY
        app.open_settings(); yield 0.3
        win = app._settings_window
        win._hotkey = "ctrl+unknownkey"
        win.save(); yield 0.1
        assert app._settings_window is win and win.winfo_exists()
        assert win._error.cget("text").startswith("✗ No se pudo usar «ctrl+unknownkey»")
        assert fake_keyboard.hotkeys == [old] and settings.HOTKEY == old
        assert Prefs().get("settings") is None
        win.close(); yield 0.1

    env.run(scenario)


@pytest.mark.gui
def test_hotkey_capture_pauses_the_global_hotkey(env, fake_keyboard):
    def scenario(app):
        yield 0.3
        app.open_settings(); yield 0.3
        win = app._settings_window
        win._start_capture()
        assert app.hotkey_paused
        fake_keyboard.callbacks[settings.HOTKEY](); yield 0.1    # pressing it here…
        assert app._state == "idle"                               # …doesn't record
        win._on_key(type("E", (), {"keysym": "a", "keycode": 0x41, "state": 0})())
        assert "Ctrl" in win._error.cget("text")                  # bare key refused
        win._on_key(type("E", (), {"keysym": "a", "keycode": 0x41, "state": 0x4 | 0x20000})())
        assert win._hotkey == "ctrl+alt+a" and not app.hotkey_paused
        win.close(); yield 0.1
        assert settings.HOTKEY != "ctrl+alt+a"                    # cancelled: nothing saved

    env.run(scenario)


@pytest.mark.gui
def test_changing_the_model_reloads_it(env, data_dir):
    def scenario(app):
        yield 0.3
        app.open_settings(); yield 0.3
        win = app._settings_window
        win._model.set("medium")
        win.save(); yield 0.3
        assert settings.WHISPER_MODEL == "medium"
        assert status(app).startswith("Listo")                    # reloaded by warmup()

    env.run(scenario)


@pytest.mark.gui
def test_defaults_button_and_english_labels(env, data_dir, ui_language):
    def scenario(app):
        yield 0.3
        app.set_language("en"); yield 0.1
        app.open_settings(); yield 0.3
        win = app._settings_window
        assert win.title() == "FLUXUS settings"
        win._max.set("10 min"); win._hold.set(1.2)
        win._load_defaults()
        assert win.values() == user_settings.DEFAULTS
        win.close(); yield 0.1

    env.run(scenario)
