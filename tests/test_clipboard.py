"""Auto-paste decisions. Foreground window, ownership and focus switching are
simulated; the fake `keyboard` from conftest records Ctrl+V instead of sending it."""

import sys
import types

import pytest

import src.clipboard as clip
from src.clipboard import Delivery, focus

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="auto-paste is Windows-only")

OWN, A, B = 1, 100, 200


@pytest.fixture
def desk(monkeypatch, fake_keyboard):
    """A fake desktop: `fg` is the foreground window; FLUXUS owns window OWN."""
    state = types.SimpleNamespace(fg=A, allow_switch=True, kb=fake_keyboard)

    def set_fg(hwnd):
        if state.allow_switch:
            state.fg = hwnd
        return 1

    monkeypatch.setattr(focus, "_foreground", lambda: state.fg)
    monkeypatch.setattr(focus, "_is_own", lambda h: h == OWN)
    monkeypatch.setattr(focus, "_is_valid", lambda h: h in (A, B))
    monkeypatch.setattr(focus, "_user32", types.SimpleNamespace(
        IsIconic=lambda h: 0, ShowWindow=lambda h, n: 1, SetForegroundWindow=set_fg))
    return state


def pasted_into(desk):
    return [(combo, desk.fg) for combo in desk.kb.sent]


def test_hotkey_flow_pastes_into_foreground_app(desk, fake_clipboard):
    target = focus.ForegroundTracker().current_target()
    assert target == A
    assert clip.deliver("hola", target, auto_paste=True) is Delivery.PASTED
    assert fake_clipboard.text == "hola"
    assert pasted_into(desk) == [("ctrl+v", A)]


def test_click_flow_hands_focus_back_then_pastes(desk):
    tracker = focus.ForegroundTracker()
    tracker.current_target()          # user was in A …
    desk.fg = OWN                     # … then clicked the widget
    target = tracker.current_target()
    assert target == A
    assert clip.deliver("hola", target, auto_paste=True) is Delivery.PASTED
    assert pasted_into(desk) == [("ctrl+v", A)]


def test_no_paste_if_user_moved_to_another_app(desk):
    target = focus.ForegroundTracker().current_target()
    desk.fg = B
    assert clip.deliver("hola", target, auto_paste=True) is Delivery.COPIED
    assert desk.kb.sent == []


def test_no_paste_if_windows_refuses_focus(desk):
    desk.fg, desk.allow_switch = OWN, False
    assert clip.deliver("hola", A, auto_paste=True) is Delivery.COPIED
    assert desk.kb.sent == []


def test_waits_for_modifiers_and_gives_up(desk, monkeypatch):
    # Shift still held from the stop hotkey → Ctrl+V would become Ctrl+Shift+V.
    clock = iter(range(1000))
    monkeypatch.setattr(focus, "time", types.SimpleNamespace(time=lambda: next(clock), sleep=lambda s: None))
    desk.kb.held = {"shift"}
    assert clip.deliver("hola", A, auto_paste=True) is Delivery.COPIED
    assert desk.kb.sent == []


def test_pastes_once_modifiers_released(desk, monkeypatch):
    calls = {"n": 0}

    def is_pressed(key):
        calls["n"] += 1
        return calls["n"] <= 3        # released after a few polls

    monkeypatch.setattr(desk.kb, "is_pressed", is_pressed)
    monkeypatch.setattr(focus, "time", types.SimpleNamespace(time=lambda: 0, sleep=lambda s: None))
    assert clip.deliver("hola", A, auto_paste=True) is Delivery.PASTED


def test_switch_off_copies_only(desk, fake_clipboard):
    assert clip.deliver("hola", A, auto_paste=False) is Delivery.COPIED
    assert fake_clipboard.text == "hola" and desk.kb.sent == []


def test_no_known_target_copies_only(desk):
    desk.fg = OWN                     # fresh start, FLUXUS focused, nothing remembered
    target = focus.ForegroundTracker().current_target()
    assert target is None
    assert clip.deliver("hola", target, auto_paste=True) is Delivery.COPIED


def test_clipboard_failure_raises(desk, fake_clipboard, monkeypatch):
    def boom(_):
        raise OSError("clipboard locked")

    monkeypatch.setattr(fake_clipboard, "copy", boom)
    with pytest.raises(clip.ClipboardError):
        clip.deliver("hola", A, auto_paste=True)
    assert desk.kb.sent == []
