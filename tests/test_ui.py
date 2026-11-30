"""App widget behaviour: record state machine, status messages, dragging,
paste switch and compact mode. Opens short-lived real Tk windows."""

import time

import pytest

import src.ui.app as app_mod
from tests.helpers import event, run_scenario

pytestmark = pytest.mark.gui


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(app_mod, "_ERROR_RESET_MS", 300)
    monkeypatch.setattr(app_mod, "_FLASH_MS", 300)
    a = app_mod.App()
    yield a
    try:
        a.destroy()
    except Exception:
        pass


def status(app):
    return app._status_label.cget("text")


def glyph(app):
    return app._compact_btn.itemcget(app._compact_glyph, "text")


def wire_pipeline(app, work=0.3):
    """Minimal pipeline: stop 'transcribes' for `work` seconds then goes idle."""
    calls = []
    app.on_record_start = lambda: calls.append("start")

    def stop():
        calls.append("stop")
        time.sleep(work)
        app.notify_done("texto")
        app.set_idle()

    app.on_record_stop = stop
    return calls


# ── Record state machine ─────────────────────────────────────────────────────

def test_record_cycle_and_processing_lock(app):
    calls = wire_pipeline(app)

    def scenario():
        app._toggle_record(); yield 0.05
        assert app._state == "recording" and status(app) == "Grabando…"
        app._toggle_record(); yield 0.05
        assert app._state == "processing"
        assert app._record_btn.cget("state") == "disabled"
        app._toggle_record(); app._hotkey_pressed(); yield 0.05   # ignored while busy
        assert app._state == "processing"
        yield 0.5
        assert app._state == "idle" and app._current_transcript == "texto"
        assert calls == ["start", "stop"]

    run_scenario(app, scenario())


def test_uncaught_pipeline_error_returns_to_idle(app):
    app.on_record_start = lambda: None
    app.on_record_stop = lambda: 1 / 0

    def scenario():
        app._toggle_record(); yield 0.05
        app._toggle_record(); yield 0.3
        assert app._state == "idle"
        assert status(app).startswith("✗")

    run_scenario(app, scenario())


def test_error_reset_never_clobbers_recording(app):
    app.on_record_start = lambda: None

    def scenario():
        app.notify_error("algo"); yield 0.05
        app._toggle_record(); yield 0.5          # past the 300 ms reset
        assert status(app) == "Grabando…"

    run_scenario(app, scenario())


def test_error_during_recording_is_not_reset_to_ready(app):
    """An error that arrives while recording (e.g. model warm-up failed) must not
    turn into "Listo" after the timeout: the user is still recording."""
    app.on_record_start = lambda: None

    def scenario():
        app._toggle_record(); yield 0.05
        app.notify_error("Modelo no cargado"); yield 0.5   # past the 300 ms reset
        assert app._state == "recording"
        assert status(app) == "✗ Modelo no cargado"

    run_scenario(app, scenario())


def test_error_resets_to_ready_when_idle(app):
    def scenario():
        app.notify_error("algo"); yield 0.05
        assert status(app) == "✗ algo"
        yield 0.4
        assert status(app) == "Listo"

    run_scenario(app, scenario())


def test_newer_status_survives_old_error_reset(app):
    def scenario():
        app.notify_error("viejo"); yield 0.05
        app.set_status("Nuevo"); yield 0.4
        assert status(app) == "Nuevo"

    run_scenario(app, scenario())


def test_late_calls_from_worker_threads_after_close_are_ignored(app):
    """E.g. closing FLUXUS while the model is still loading: warm-up finishes later."""
    import threading

    errors = []

    def late_worker():
        try:
            app.set_status("Listo (CPU · small)")
            app.notify_error("x")
            app.notify_done("x")
            app.set_idle()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    app.destroy()
    t = threading.Thread(target=late_worker)
    t.start(); t.join(5)
    assert errors == []
    app.destroy()  # closing twice is harmless


def test_close_exits_mainloop_with_pending_timers(app):
    """Regression: cancelling timers on close must not break destroy() (it hung mainloop)."""
    app.after(10_000, lambda: None)            # a timer still pending at close
    app.notify_error("x")                      # schedules the 300 ms status reset

    def scenario():
        yield 0.05

    run_scenario(app, scenario(), timeout=5)   # returns only if mainloop exited


def test_serial_worker_runs_in_order_on_a_daemon_thread():
    import threading

    w = app_mod._SerialWorker("t")
    assert w._thread.daemon                      # never keeps the process alive
    out, done = [], threading.Event()
    for i in range(5):
        w.submit(lambda i=i: out.append(i))
    w.submit(done.set)
    assert done.wait(2) and out == [0, 1, 2, 3, 4]


def test_serial_worker_shutdown_drops_pending_and_never_blocks():
    import threading
    import time

    w = app_mod._SerialWorker("t")
    gate, ran = threading.Event(), []
    w.submit(gate.wait)                          # current job: stuck
    w.submit(lambda: ran.append("late"))
    t = time.monotonic()
    w.shutdown()
    assert time.monotonic() - t < 0.5
    w.submit(lambda: ran.append("after"))        # ignored after shutdown
    gate.set(); time.sleep(0.2)
    assert ran == []


# ── Hotkey, drag, paste switch ───────────────────────────────────────────────

def test_hotkey_registered_and_released(fake_keyboard, monkeypatch):
    a = app_mod.App()
    assert fake_keyboard.hotkeys == [app_mod.settings.HOTKEY]
    a.destroy()
    assert fake_keyboard.hotkeys == []


def test_only_title_bar_drags_and_position_is_reported(app):
    assert not app.bind("<B1-Motion>")                 # not on the whole window
    assert not app.bind_all("<B1-Motion>")
    changes = []
    app.on_ui_change = changes.append

    def scenario():
        yield 0.1
        x0, y0 = app._full_pos
        app._on_drag_start(event(x0 + 50, y0 + 10))
        app._on_drag_motion(event(x0 - 70, y0 - 90))
        app._on_drag_end(None); yield 0.1
        assert (app.winfo_x(), app.winfo_y()) == (x0 - 120, y0 - 100)
        assert changes == [{"full_pos": [x0 - 120, y0 - 100]}]

    run_scenario(app, scenario())


def test_click_on_title_without_move_saves_nothing(app):
    changes = []
    app.on_ui_change = changes.append
    x0, y0 = app._full_pos
    app._on_drag_start(event(x0 + 5, y0 + 5))
    app._on_drag_end(None)
    assert changes == []


def test_paste_switch(app):
    changes = []
    app.on_ui_change = changes.append
    app._paste_switch.deselect(); app._on_paste_toggled()
    assert app.auto_paste is False
    app._paste_switch.select(); app._on_paste_toggled()
    assert app.auto_paste is True
    assert changes == [{"auto_paste": False}, {"auto_paste": True}]


# ── Compact mode ─────────────────────────────────────────────────────────────

def test_compact_mode_full_cycle(app):
    changes = []
    app.on_ui_change = changes.append
    wire_pipeline(app, work=0.2)
    s = app._get_window_scaling()

    def scenario():
        yield 0.1
        fx, fy = app._full_pos
        app.set_compact(True); yield 0.2
        assert app.compact and app.winfo_width() == round(64 * s)
        # Appears where the full view's record button was.
        expected = (fx + round((app_mod._FULL_RECORD_CX - app_mod._COMPACT_W / 2) * s),
                    fy + round((app_mod._FULL_RECORD_CY - app_mod._COMPACT_H / 2) * s))
        assert (app.winfo_x(), app.winfo_y()) == expected
        assert changes[-1]["compact"] is True and glyph(app) == "●"

        cx, cy = expected[0] + 30, expected[1] + 30
        app._on_compact_press(event(cx, cy)); app._on_compact_release(None); yield 0.05
        assert app._state == "recording" and glyph(app) == "■"
        # Jitter under the threshold is still a click.
        app._on_compact_press(event(cx, cy)); app._on_compact_motion(event(cx + 2, cy + 1))
        app._on_compact_release(None); yield 0.05
        assert app._state == "processing" and glyph(app) == "•••"
        yield 0.3
        assert app._state == "idle" and glyph(app) == "✓"      # success flash
        yield 0.4
        assert glyph(app) == "●"

        # A real drag moves the button and doesn't toggle recording.
        app._on_compact_press(event(cx, cy)); app._on_compact_motion(event(cx - 200, cy - 150))
        app._on_compact_release(None); yield 0.1
        assert app._state == "idle"
        assert (app.winfo_x(), app.winfo_y()) == (expected[0] - 200, expected[1] - 150)
        assert changes[-1] == {"compact_pos": [expected[0] - 200, expected[1] - 150]}

        # Right-click menu → "⤢ Expandir": back to the full view at its own position.
        m = app._build_compact_menu(); m.invoke(m.index("end")); m.destroy(); yield 0.2  # ⤢ Expandir
        assert not app.compact and (app.winfo_x(), app.winfo_y()) == (fx, fy)
        assert app.winfo_width() == round(app_mod._FULL_W * s)
        assert changes[-1]["compact"] is False

    run_scenario(app, scenario())


def test_error_flashes_compact_button(app):
    def scenario():
        app.set_compact(True); yield 0.1
        app.notify_error("x"); yield 0.05
        assert glyph(app) == "!"
        yield 0.4
        assert glyph(app) == "●"

    run_scenario(app, scenario())


def test_new_recording_cancels_flash(app):
    app.on_record_start = lambda: None

    def scenario():
        app.set_compact(True); yield 0.1
        app.notify_done("x"); yield 0.05
        assert glyph(app) == "✓"
        app._toggle_record(); yield 0.05
        assert glyph(app) == "■"

    run_scenario(app, scenario())


def test_apply_prefs_restores_and_clamps_offscreen(app):
    changes = []
    app.on_ui_change = changes.append

    def scenario():
        app.apply_ui_prefs(auto_paste=False, compact=True,
                           full_pos=[99999, 99999], compact_pos=[-99999, -99999])
        yield 0.2
        sw, sh = app.winfo_screenwidth(), app.winfo_screenheight()
        assert app.compact and app.auto_paste is False
        assert -50 < app.winfo_x() < sw and -50 < app.winfo_y() < sh
        assert changes == []                                   # restoring isn't a change
        app.set_compact(False); yield 0.2
        assert -50 < app.winfo_x() < sw and -50 < app.winfo_y() < sh

    run_scenario(app, scenario())
