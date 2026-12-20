"""
Shared fixtures. Every test runs isolated from the real machine:
  - `keyboard` is replaced by a fake: no global hotkeys, no real keystrokes.
  - `pyperclip` is replaced by a fake: the user's clipboard is never touched.
  - Preferences are written to a temp dir, never to %LOCALAPPDATA%\\FLUXUS.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class FakeKeyboard(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("keyboard")
        self.hotkeys: list[str] = []
        self.sent: list[str] = []
        self.held: set[str] = set()
        self.callbacks: dict = {}

    def add_hotkey(self, combo, callback, *a, **kw):
        if not combo or "unknownkey" in combo:     # what the real library rejects
            raise ValueError(f"Key {combo!r} is not mapped to any known key.")
        self.hotkeys.append(combo)
        self.callbacks[combo] = callback
        return combo                                # the handle

    def remove_hotkey(self, handle):
        self.hotkeys.remove(handle)
        self.callbacks.pop(handle, None)

    def unhook_all_hotkeys(self):
        self.hotkeys.clear()

    def is_pressed(self, key):
        return key in self.held

    def send(self, combo):
        self.sent.append(combo)


class FakeClipboard(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("pyperclip")
        self.text = ""

    def copy(self, text):
        self.text = text

    def paste(self):
        return self.text


@pytest.fixture(autouse=True)
def fake_keyboard(monkeypatch) -> FakeKeyboard:
    kb = FakeKeyboard()
    monkeypatch.setitem(sys.modules, "keyboard", kb)
    return kb


@pytest.fixture(autouse=True)
def fake_clipboard(monkeypatch) -> FakeClipboard:
    clip = FakeClipboard()
    monkeypatch.setitem(sys.modules, "pyperclip", clip)
    return clip


@pytest.fixture(autouse=True)
def no_real_ai_servers(monkeypatch):
    """Never probe the user's real local AI servers (or the cloud), and never offer
    to start LM Studio. Tests that need a server pass a fake one explicitly."""
    from config import settings

    monkeypatch.setattr(settings, "LLM_LOCAL_CANDIDATES", [])
    monkeypatch.setattr(settings, "LLM_BASE_URL", "")
    monkeypatch.setattr(settings, "LLM_MODEL", "")
    monkeypatch.setattr(settings, "LLM_API_KEY", "")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "local")
    import main

    monkeypatch.setattr(main, "_lms_path", lambda: "")


class SideEffects:
    """Records what voice commands would have done."""

    def __init__(self) -> None:
        self.urls: list[str] = []
        self.started: list[str] = []
        self.keys: list[int] = []
        self.fetches: list[str] = []
        # YouTube lookups: {text in the search URL: video id}; no match → no result.
        self.youtube: dict[str, str] = {}

    def fetch(self, url: str) -> str:
        self.fetches.append(url)
        for needle, video in self.youtube.items():
            if needle in url:
                return '{"videoId":"%s"}' % video
        return ""


@pytest.fixture(autouse=True)
def command_effects(monkeypatch, tmp_path) -> SideEffects:
    """Voice commands never open a browser, start a program, press media keys or
    query YouTube in tests, and never read the user's real commands.json."""
    import webbrowser

    from config import settings
    from src.commands import actions

    fx = SideEffects()
    monkeypatch.setattr(webbrowser, "open", lambda url, *a, **k: fx.urls.append(url) or True)
    monkeypatch.setattr(actions, "_start_file", fx.started.append)
    monkeypatch.setattr(actions, "_press_media_key", fx.keys.append)
    monkeypatch.setattr(actions, "_fetch_html", fx.fetch)          # never hit YouTube
    app_dir = tmp_path / "appdir"
    app_dir.mkdir()
    monkeypatch.setattr(settings, "APP_DIR", app_dir)
    return fx


class FakeRunKey:
    """Stand-in for the HKCU Run value "FLUXUS": tests never touch the real registry."""

    def __init__(self) -> None:
        self.value = None

    def get(self):
        return self.value

    def set(self, command):
        self.value = command

    def delete(self):
        self.value = None


@pytest.fixture(autouse=True)
def run_key(monkeypatch) -> FakeRunKey:
    from src import autostart

    fake = FakeRunKey()
    monkeypatch.setattr(autostart, "_registry", fake)
    return fake


@pytest.fixture(autouse=True)
def no_update_check(monkeypatch):
    """Never ask GitHub for releases in tests: no start-up check, and any lookup
    fails unless a test provides a fake answer."""
    from config import settings
    from src import updates

    monkeypatch.setattr(settings, "UPDATE_CHECK", False)
    monkeypatch.setattr(settings, "UPDATE_CHECK_DELAY_SECONDS", 0.0)

    def offline(url, timeout=6.0):
        raise OSError("network disabled in tests")

    monkeypatch.setattr(updates, "_fetch_json", offline)


@pytest.fixture(autouse=True)
def data_dir(monkeypatch, tmp_path) -> Path:
    from config import settings

    d = tmp_path / "FLUXUS"
    monkeypatch.setattr(settings, "DATA_DIR", d)
    return d


def _tk_available() -> bool:
    try:
        import tkinter

        root = tkinter.Tk()
        root.destroy()
        return True
    except Exception:
        return False


_TK = _tk_available()


def pytest_collection_modifyitems(config, items):
    if _TK:
        return
    skip = pytest.mark.skip(reason="no display / Tk unavailable")
    for item in items:
        if "gui" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def ui_language(monkeypatch):
    """Spanish UI by default whatever the machine's language; tests switch with
    `ui_language("en")`. The language is global state, so it's reset after each test."""
    from config import settings
    from src import i18n

    monkeypatch.setattr(settings, "UI_LANGUAGE", "")
    monkeypatch.setattr(i18n, "detect_system_language", lambda: "es")
    saved = (settings.WHISPER_LANGUAGE, settings.WHISPER_INITIAL_PROMPT)

    def use(code: str) -> None:
        i18n.set_language(code)
        settings.apply_language(code)

    use("es")
    yield use
    i18n._language = "es"
    settings.WHISPER_LANGUAGE, settings.WHISPER_INITIAL_PROMPT = saved


@pytest.fixture(autouse=True)
def restore_user_settings(monkeypatch):
    """Saving in the ⚙ window changes config.settings: undo it after each test."""
    from config import settings

    for name in ("HOTKEY", "HOLD_SECONDS", "MAX_RECORDING_SECONDS", "WHISPER_MODEL",
                 "WHISPER_HOTWORDS", "LLM_TIMEOUT_SECONDS", "_LANGUAGE_EXPLICIT",
                 "WHISPER_LANGUAGE", "WHISPER_INITIAL_PROMPT", "LLM_PROVIDER", "LLM_BASE_URL",
                 "LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.setattr(settings, name, getattr(settings, name))
