"""Closing the window must always end the process.

Regression for a real incident: with the Windows Audio service stopped, opening
the mic blocked forever inside PortAudio; on close, Python waited for that
(non-daemon) worker thread, so a windowless FLUXUS stayed alive and the
single-instance guard refused every new launch with "FLUXUS ya está abierto".

Each test runs FLUXUS in a fresh subprocess with a mic that never opens, clicks
Grabar, then the ✕ button, and checks the process exits on its own.
"""

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

pytestmark = pytest.mark.gui

ROOT = Path(__file__).resolve().parent.parent

LAUNCHER = textwrap.dedent(r'''
    import sys, threading, types
    sys.path.insert(0, sys.argv[1])
    hard = sys.argv[2] == "hard"

    # Hermetic: no real global hotkey hook, no real clipboard.
    sys.modules["keyboard"] = types.SimpleNamespace(
        add_hotkey=lambda *a, **k: None, unhook_all_hotkeys=lambda: None,
        is_pressed=lambda k: False, send=lambda c: None)
    sys.modules["pyperclip"] = types.SimpleNamespace(copy=lambda t: None, paste=lambda: "")

    from config import settings
    settings.MIC_OPEN_TIMEOUT_SECONDS = 0.3
    import src.audio as audio_mod, src.stt as stt_mod, src.clipboard as clip_mod
    import src.ui.app as app_mod
    from tests.helpers import FakeRecorder, FakeSTT

    never = threading.Event()                        # mic open never returns
    audio_mod.Recorder = lambda device=None: FakeRecorder(device, hang=never)
    if sys.argv[3] == "stuck-listing":               # PortAudio init never returns
        audio_mod.list_input_devices = lambda: never.wait()
    else:
        audio_mod.list_input_devices = lambda: [(0, "Mic")]
    audio_mod.default_input_device = lambda: 0
    stt_mod.create_engine = FakeSTT
    class Tracker:
        def start(self): pass
        def current_target(self): return None
    clip_mod.ForegroundTracker = Tracker

    orig_run = app_mod.App.run
    def run(self):
        def report():
            print("STATUS:", self._status_label.cget("text"), flush=True)
        self.after(300, self._toggle_record)          # Grabar → hangs opening the mic
        self.after(900, report)
        self.after(1100, self._close_btn.invoke)      # ✕
        orig_run(self)
    app_mod.App.run = run

    import main
    from src import runtime
    code = main.run(single_instance=False)
    print("RUN RETURNED", code, flush=True)
    if hard:
        runtime.hard_exit(code)                       # what `python main.py` does
''')


@pytest.mark.parametrize("audio", ["stuck-open", "stuck-listing"])
@pytest.mark.parametrize("mode", ["hard", "plain"])
def test_process_exits_after_close_even_with_a_stuck_mic(tmp_path, mode, audio):
    script = tmp_path / "launch.py"
    script.write_text(LAUNCHER, encoding="utf-8")
    env = {**__import__("os").environ, "LOCALAPPDATA": str(tmp_path), "PYTHONIOENCODING": "utf-8",
           "FLUXUS_UI_LANGUAGE": "es"}   # the assert below is the Spanish message
    try:
        proc = subprocess.run(
            [sys.executable, str(script), str(ROOT), mode, audio],
            cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
    except subprocess.TimeoutExpired as exc:
        pytest.fail(f"FLUXUS process did not exit after closing the window ({mode}):\n{exc.stdout}")
    assert "El micrófono no responde" in proc.stdout, proc.stdout + proc.stderr
    assert "RUN RETURNED 0" in proc.stdout, proc.stdout + proc.stderr
    assert proc.returncode == 0, proc.stdout + proc.stderr
