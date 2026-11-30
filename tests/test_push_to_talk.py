"""Push-to-talk: a short press toggles, holding longer than HOLD_SECONDS records
until release. Same rule for the global hotkey, Space (window focused) and the
record button. The keyboard is the conftest fake: nothing real is pressed."""

import pytest

import src.ui.app as app_mod
from config import settings
from tests.helpers import run_scenario

pytestmark = pytest.mark.gui


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(settings, "HOLD_SECONDS", 0.2)
    a = app_mod.App()
    a.stops = []
    a.on_record_start = lambda: None
    a.on_record_stop = lambda: a.stops.append("stop")   # stays "processing" (no set_idle)
    yield a
    try:
        a.destroy()
    except Exception:
        pass


@pytest.mark.parametrize("source", ["space", "mouse"])
def test_hold_records_until_release(app, source):
    def scenario():
        app._press(source); yield 0.3                     # held past the threshold
        assert app._state == "recording"
        app._release(source); yield 0.05
        assert app._state == "processing" and app.stops == ["stop"]

    run_scenario(app, scenario())


@pytest.mark.parametrize("source", ["space", "mouse"])
def test_short_press_toggles(app, source):
    def scenario():
        app._press(source); yield 0.05
        app._release(source); yield 0.3                   # short: keeps recording
        assert app._state == "recording" and app.stops == []
        app._press(source); yield 0.05                    # next press stops
        assert app._state == "processing"
        app._release(source); yield 0.05
        assert app.stops == ["stop"]

    run_scenario(app, scenario())


def test_key_auto_repeat_is_ignored_while_held(app):
    def scenario():
        app._press("space")
        for _ in range(5):                                # auto-repeat KeyPress events
            app._press("space")
        yield 0.3
        assert app._state == "recording"
        app._release("space"); yield 0.05
        assert app._state == "processing" and app.stops == ["stop"]

    run_scenario(app, scenario())


def test_presses_while_processing_are_ignored(app):
    def scenario():
        app._press("mouse"); yield 0.3
        app._release("mouse"); yield 0.05                 # → processing
        app._press("space"); app._release("space"); yield 0.05
        assert app._state == "processing" and app.stops == ["stop"]

    run_scenario(app, scenario())


def test_release_from_another_source_doesnt_stop(app):
    def scenario():
        app._press("space"); yield 0.3
        app._release("mouse"); yield 0.05                 # not the held key
        assert app._state == "recording"
        app._release("space"); yield 0.05
        assert app._state == "processing"

    run_scenario(app, scenario())


def test_hotkey_hold_is_detected_by_polling(app, fake_keyboard):
    def scenario():
        fake_keyboard.held = {settings.HOTKEY}
        app._hotkey_pressed()
        app._hotkey_pressed(); app._hotkey_pressed()      # auto-repeat from the hook
        yield 0.35
        assert app._state == "recording"
        fake_keyboard.held = set()                        # let go
        yield 0.15
        assert app._state == "processing" and app.stops == ["stop"]

    run_scenario(app, scenario())


def test_hotkey_tap_toggles(app, fake_keyboard):
    def scenario():
        fake_keyboard.held = {settings.HOTKEY}
        app._hotkey_pressed(); yield 0.05
        fake_keyboard.held = set(); yield 0.3             # quick tap: keeps recording
        assert app._state == "recording"
        fake_keyboard.held = {settings.HOTKEY}
        app._hotkey_pressed(); yield 0.05                 # tap again: stop
        fake_keyboard.held = set(); yield 0.1
        assert app._state == "processing" and app.stops == ["stop"]

    run_scenario(app, scenario())


def test_losing_focus_while_holding_space_counts_as_release(app):
    def scenario():
        app._press("space"); yield 0.3
        app.event_generate("<FocusOut>"); yield 0.05
        assert app._state == "processing"
        assert app._hold is None                          # not stuck waiting for a release

    run_scenario(app, scenario())


def test_space_and_mouse_are_bound(app):
    assert app.bind("<KeyPress-space>") and app.bind("<KeyRelease-space>")
    assert app._record_btn._canvas.bind("<ButtonPress-1>")


@pytest.mark.parametrize("raw, expected", [(None, 0.4), ("1.5", 1.5), ("0", 0.1), ("x", 0.4)])
def test_hold_seconds_setting(monkeypatch, raw, expected):
    import importlib

    import dotenv

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: None)
    if raw is None:
        monkeypatch.delenv("FLUXUS_HOLD_SECONDS", raising=False)
    else:
        monkeypatch.setenv("FLUXUS_HOLD_SECONDS", raw)
    try:
        assert importlib.reload(settings).HOLD_SECONDS == expected
    finally:
        monkeypatch.undo()
        importlib.reload(settings)
