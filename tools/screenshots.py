"""
Regenerate the README screenshots, in both UI languages:
    python tools/screenshots.py          →  docs/screenshots/{es,en}/*.png
    python tools/screenshots.py en       →  only docs/screenshots/en/

Privacy by design: FLUXUS is semi-transparent, so a naive capture shows whatever is
behind it. This script
  - puts an opaque white window behind FLUXUS and turns its transparency off;
  - runs the real UI with fake data only: a fake "USB" microphone, a fake STT and a
    fake local AI server, sample text, preferences in a temp folder;
  - never opens a browser, presses keys, pastes, touches the real clipboard or the
    registry ("Iniciar con Windows").
Capture is limited to FLUXUS's own rectangle plus a white margin.
"""

from __future__ import annotations

import ctypes
import os
import sys
import tempfile
import threading
import time
import subprocess
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANG = sys.argv[1] if len(sys.argv) > 1 else ""
if __name__ == "__main__" and LANG not in ("es", "en"):
    # One process per language: main.main() runs once per process.
    for code in ("es", "en"):
        subprocess.run([sys.executable, __file__, code], check=True)
    sys.exit(0)
OUT = ROOT / "docs" / "screenshots" / LANG
MARGIN = 24

# ── Isolation: no real hotkeys, clipboard, prefs, browser, keys, AI or audio ──
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="fluxus-shots-")
os.environ["FLUXUS_AUTO_PASTE"] = "true"
os.environ["FLUXUS_UI_LANGUAGE"] = LANG
sys.path.insert(0, str(ROOT))
sys.modules["keyboard"] = types.SimpleNamespace(
    add_hotkey=lambda *a, **k: None, unhook_all_hotkeys=lambda: None,
    is_pressed=lambda k: False, send=lambda c: None)
sys.modules["pyperclip"] = types.SimpleNamespace(copy=lambda t: None, paste=lambda: "")
ctypes.windll.shcore.SetProcessDpiAwareness(2)

import webbrowser  # noqa: E402

from PIL import Image, ImageGrab  # noqa: E402

webbrowser.open = lambda url, *a, **k: True
from config import settings  # noqa: E402
from src.commands import actions  # noqa: E402

actions._start_file = lambda path: None
actions._press_media_key = lambda vk: None
actions._fetch_html = lambda url: ""
from src import autostart  # noqa: E402

autostart._registry = types.SimpleNamespace(get=lambda: None, set=lambda c: None, delete=lambda: None)
settings.UPDATE_CHECK = False   # no request to GitHub while taking screenshots
settings.DATA_DIR = Path(os.environ["LOCALAPPDATA"]) / "FLUXUS"
settings.APP_DIR = Path(tempfile.mkdtemp(prefix="fluxus-shots-app-"))

import main  # noqa: E402
import src.audio as audio_mod  # noqa: E402
import src.clipboard as clip_mod  # noqa: E402
import src.stt as stt_mod  # noqa: E402
import src.ui.app as app_mod  # noqa: E402
from tests.helpers import FakeLLMServer, FakeRecorder, FakeSTT  # noqa: E402

EN = LANG == "en"
SAMPLE = ("Hi, I'm writing to confirm Tuesday's meeting at ten. I'll bring the "
          "updated report and the project's next steps." if EN else
          "Hola, te escribo para confirmar la reunión del martes a las diez. "
          "Llevaré el informe actualizado y los próximos pasos del proyecto.")
MIC = "Microphone" if EN else "Micrófono"

llm = FakeLLMServer(models=["qwen3-4b-instruct"], reply=lambda text: SAMPLE)
settings.LLM_LOCAL_CANDIDATES = [("LM Studio", llm.url)]
main._lms_path = lambda: ""


class DemoSTT(FakeSTT):
    def __init__(self):
        super().__init__(delay=0.2)
        self.device, self.model_name, self.text = "cuda", "large-v3-turbo", SAMPLE


audio_mod.Recorder = lambda device=None: FakeRecorder(device)
audio_mod.list_input_devices = lambda: [(0, f"{MIC} (USB)"),
                                        (1, f"{MIC} ({'Headset' if EN else 'Auriculares'})")]
audio_mod.default_input_device = lambda: 0
stt_mod.create_engine = DemoSTT


class Tracker:
    def start(self):
        pass

    def current_target(self):
        return None


clip_mod.ForegroundTracker = Tracker
clip_mod.deliver = lambda text, target, auto_paste: clip_mod.Delivery.PASTED


def grab(app, name: str, extra: int = 0, top: int = 0) -> Path:
    app.update()
    x, y = app.winfo_rootx(), app.winfo_rooty()
    w, h = app.winfo_width(), app.winfo_height()
    box = (x - MARGIN, y - MARGIN - top, x + w + MARGIN, y + h + MARGIN + extra)
    path = OUT / f"{name}.png"
    ImageGrab.grab(box, all_screens=True).save(path)
    print("saved", path.relative_to(ROOT))
    return path


def crop_to_content(path: Path, pad: int = MARGIN) -> None:
    """Trim the white around whatever was captured, keeping a white margin."""
    from PIL import ImageChops

    im = Image.open(path).convert("RGB")
    bbox = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
    if bbox:
        l, t, r, b = bbox
        im.crop((max(0, l - pad), max(0, t - pad), min(im.width, r + pad),
                 min(im.height, b + pad))).save(path)


def white_backdrop(app):
    """Opaque white window right behind FLUXUS (FLUXUS stays on top)."""
    import tkinter as tk

    bg = tk.Toplevel(app)
    bg.overrideredirect(True)
    bg.configure(bg="white")
    sw, sh = app.winfo_screenwidth(), app.winfo_screenheight()
    bg.geometry(f"{sw}x{sh}+0+0")
    bg.lower(app)
    return bg


def scenario(app):
    app.wm_attributes("-alpha", 1.0)                 # no transparency → nothing leaks
    backdrop = white_backdrop(app)
    probe = {"level": 0.0, "elapsed": 0.0}
    app.recording_probe = lambda: (probe["level"], probe["elapsed"])
    yield 1.0
    grab(app, "full_idle")

    app._toggle_record(); probe.update(level=0.75, elapsed=12); yield 0.4
    grab(app, "full_recording")
    app._toggle_record(); yield 1.2
    grab(app, "full_done")

    app.set_command_mode(True)
    from src.i18n import t

    app.notify_command("Play lofi music" if EN else "Pon música lofi", t("cmd.playing_lofi"), True)
    yield 2.0
    grab(app, "command_mode")
    app.set_command_mode(False); app.clear_transcript(); app.set_status(t("status.ready")); yield 0.3

    # Compact button: idle, recording (with level ring), command mode.
    app.set_compact(True); yield 0.4
    shots = [grab(app, "compact_idle")]
    app._toggle_record(); probe.update(level=0.9, elapsed=5); yield 0.4
    shots.append(grab(app, "compact_recording"))
    app._toggle_record(); yield 2.0
    app.set_command_mode(True); yield 0.3
    shots.append(grab(app, "compact_command"))
    ims = [Image.open(p) for p in shots]
    strip = Image.new("RGB", (sum(i.width for i in ims) + 20 * (len(ims) - 1), ims[0].height), "white")
    x = 0
    for im in ims:
        strip.paste(im, (x, 0)); x += im.width + 20
    strip.save(OUT / "compact.png")
    for p in shots:
        p.unlink()
    print(f"saved docs/screenshots/{LANG}/compact.png")
    app.set_command_mode(False); app.set_compact(False); yield 0.4

    # ⚙ Settings window, with a sample vocabulary.
    app.open_settings(); yield 0.6
    win = app._settings_window
    win.attributes("-alpha", 1.0)
    win._hotwords.insert(0, "FLUXUS, Kubernetes")
    # Well clear of FLUXUS (its edge would show in the margin) and of the taskbar.
    win.update_idletasks()
    w, ax = win.winfo_width(), app.winfo_rootx()
    wx = ax - w - 100 if ax - w - 100 >= 0 else ax + app.winfo_width() + 100
    win.geometry(f"+{wx}+60")
    win.lift(); yield 0.4
    grab(win, "settings", top=32)          # + its native title bar

    # Its AI page, with fixed sample values (never the user's saved provider or key).
    app.ai_key_saved = lambda provider: False
    ai_page = "AI for polishing" if EN else "IA para pulir"
    win._tabs.set(ai_page); win._show_page(ai_page)
    win._provider.set("Anthropic (Claude)")
    win._base_url.delete(0, "end"); win._api_key.delete(0, "end")
    win._ai_model.set("claude-haiku-5-5")
    win._render_provider()
    win.update_idletasks(); yield 0.4
    grab(win, "settings-ai", top=32)
    win.close(); yield 0.3

    # ☰ menu: Windows shows popup menus in a modal loop, so capture it from a thread
    # and then close it with Escape sent to *our* menu window only.
    def capture_menu():
        time.sleep(1.2)
        u = ctypes.windll.user32
        x, y = app.winfo_rootx(), app.winfo_rooty()
        box = (x - MARGIN, y - 340, x + app.winfo_width() + 260, y + app.winfo_height() + MARGIN)
        ImageGrab.grab(box, all_screens=True).save(OUT / "menu.png")
        crop_to_content(OUT / "menu.png")
        print(f"saved docs/screenshots/{LANG}/menu.png")
        u.FindWindowW.restype = ctypes.c_void_p
        menu_hwnd = u.FindWindowW("#32768", None)
        if menu_hwnd:
            u.PostMessageW(ctypes.c_void_p(menu_hwnd), 0x0100, 0x1B, 0)   # WM_KEYDOWN Esc
            u.PostMessageW(ctypes.c_void_p(menu_hwnd), 0x0100, 0x1B, 0)

    threading.Thread(target=capture_menu, daemon=True).start()
    menu = app._build_command_menu()
    webs = menu.nametowidget(menu.entrycget(0, "menu"))
    x, y = app._menu_btn.winfo_rootx(), app._menu_btn.winfo_rooty()
    app.after(300, lambda: webs.post(x + 230, y - 300))
    menu.tk_popup(x, y - 300)
    yield 0.5
    backdrop.destroy()


def main_() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    from tests.helpers import run_scenario

    orig = app_mod.App.run
    app_mod.App.run = lambda self: run_scenario(self, scenario(self), timeout=60,
                                                mainloop=lambda: orig(self))
    try:
        main.main()
    finally:
        llm.close()


if __name__ == "__main__":
    main_()
    os._exit(0)
