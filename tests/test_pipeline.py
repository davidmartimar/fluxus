"""End-to-end wiring of main.main(): real UI + pipeline, with the recorder, STT
engine, focus tracker and paste step replaced by fakes."""

import pytest

import src.audio as audio_mod
import src.clipboard as clip_mod
import src.stt as stt_mod
import src.ui.app as app_mod
from src.clipboard import Delivery
from tests.helpers import FakeRecorder, FakeSTT, event, run_scenario

pytestmark = pytest.mark.gui

DEVICES = [(0, "Mic A"), (3, "Mic B")]


@pytest.fixture
def env(monkeypatch):
    """Patch the pipeline's dependencies; returns a handle to drive and inspect them."""
    import main

    class Env:
        stt = None
        recorder_kwargs: dict = {}
        deliveries: list = []
        delivery_result = Delivery.COPIED

    e = Env()
    e.deliveries = []
    FakeRecorder.instances.clear()

    def make_recorder(device=None):
        return FakeRecorder(device=device, **e.recorder_kwargs)

    def make_stt():
        e.stt = FakeSTT()
        return e.stt

    class FakeTracker:
        def start(self):
            pass

        def current_target(self):
            return 4242

    def fake_deliver(text, target, auto_paste):
        e.deliveries.append((text, target, auto_paste))
        return e.delivery_result

    monkeypatch.setattr(audio_mod, "Recorder", make_recorder)
    monkeypatch.setattr(audio_mod, "list_input_devices", lambda: DEVICES)
    monkeypatch.setattr(audio_mod, "default_input_device", lambda: 0)
    monkeypatch.setattr(stt_mod, "create_engine", make_stt)
    monkeypatch.setattr(clip_mod, "ForegroundTracker", FakeTracker)
    monkeypatch.setattr(clip_mod, "deliver", fake_deliver)
    monkeypatch.setattr(app_mod, "_FLASH_MS", 200)

    def run(scenario_fn):
        """Run main.main() with `scenario_fn(app)` driving the UI."""
        monkeypatch.setattr(app_mod.App, "run", lambda self: run_scenario(
            self, scenario_fn(self), mainloop=lambda: app_mod.ctk.CTk.mainloop(self)))
        main.main()

    e.run = run
    return e


def status(app):
    return app._status_label.cget("text")


def recorder():
    return FakeRecorder.instances[-1]


def test_dictation_is_transcribed_and_delivered(env):
    def scenario(app):
        yield 0.2
        assert status(app).startswith("Listo (CPU · small)")
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert app._current_transcript == "hola 1"
        assert env.deliveries == [("hola 1", 4242, app.auto_paste)]
        assert status(app) == "✓ Copiado al portapapeles"
        assert app._state == "idle"

    env.run(scenario)


def test_status_reports_paste(env):
    env.delivery_result = Delivery.PASTED

    def scenario(app):
        yield 0.2
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert status(app) == "✓ Pegado"

    env.run(scenario)


def test_fast_start_stop_never_hangs_or_overlaps(env):
    env.recorder_kwargs = {"start_delay": 0.2}   # stop clicked before start finished

    def scenario(app):
        yield 0.2
        app._toggle_record(); yield 0.02
        app._toggle_record(); yield 0.02
        app._toggle_record(); yield 0.02          # ignored: processing
        yield 1.0
        assert app._state == "idle"
        assert env.stt.calls == 1 and env.stt.max_active == 1

    env.run(scenario)


def test_mic_failure_is_reported_and_recovers(env):
    env.recorder_kwargs = {"fail_start": True, "start_delay": 0.1}

    def scenario(app):
        yield 0.2
        app._toggle_record(); yield 0.02
        app._toggle_record(); yield 0.3            # stop while start is failing
        assert app._state == "idle"
        assert "Micrófono no disponible" in status(app)
        app._toggle_record(); yield 0.3            # fails again, no stop click
        assert app._state == "idle"
        assert env.stt.calls == 0

    env.run(scenario)


def test_mic_that_never_opens_times_out_and_recovers(env, monkeypatch):
    """Windows Audio service stopped: opening the mic blocks forever in PortAudio."""
    import threading

    from config import settings

    monkeypatch.setattr(settings, "MIC_OPEN_TIMEOUT_SECONDS", 0.3)
    release = threading.Event()
    env.recorder_kwargs = {"hang": release}

    def scenario(app):
        yield 0.2
        app._toggle_record(); yield 0.6                       # past the 0.3 s timeout
        assert app._state == "idle"
        assert "El micrófono no responde" in status(app)
        # Retrying while the first open is still stuck must not start another one.
        app._toggle_record(); yield 0.2
        assert app._state == "idle" and recorder().start_calls == 1
        assert "El micrófono no responde" in status(app)
        # The mic finally opens (service back): the orphan recording is discarded…
        release.set(); yield 0.2
        assert not recorder().is_recording and recorder().stop_calls == 1
        # …and the next attempt works normally.
        recorder().hang = None
        app._toggle_record(); yield 0.2
        assert app._state == "recording"
        app._toggle_record(); yield 0.6
        assert app._current_transcript == "hola 1" and env.stt.calls == 1

    try:
        env.run(scenario)
    finally:
        release.set()


def test_window_appears_even_if_listing_mics_hangs(env, monkeypatch):
    """PortAudio init blocking forever must not keep the window from appearing."""
    import threading

    from config import settings

    monkeypatch.setattr(settings, "MIC_OPEN_TIMEOUT_SECONDS", 0.3)
    never = threading.Event()

    def hung_listing():
        never.wait()
        return DEVICES

    monkeypatch.setattr(audio_mod, "list_input_devices", hung_listing)

    def scenario(app):
        yield 0.1
        assert app.winfo_ismapped()
        assert "Buscando micrófonos" in app._mic_btn.cget("text")
        yield 0.5
        assert "El audio de Windows no responde" in status(app)
        # The reason stays in the picker (the status message fades), and the picker
        # explains instead of opening an empty list.
        assert "Audio de Windows no responde" in app._mic_btn.cget("text")
        app._expand_mic_picker(); yield 0.05
        assert not app._mic_combo.winfo_ismapped() and app._mic_btn.winfo_ismapped()
        assert status(app) == "Reinicia el PC o el servicio Audio"
        # Recording is still possible with the system default mic.
        app._toggle_record(); yield 0.2
        assert app._state == "recording" and recorder().device is None
        app._toggle_record(); yield 0.6
        assert app._current_transcript == "hola 1"

    try:
        env.run(scenario)
    finally:
        never.set()


def test_mic_list_arrives_after_startup(env):
    def scenario(app):
        yield 0.3
        assert "Mic A" in app._mic_btn.cget("text")
        assert recorder().device == 0
        assert "no responde" not in status(app)
        app._expand_mic_picker(); yield 0.05            # with mics, the list opens
        assert app._mic_combo.winfo_ismapped()
        assert app._mic_combo.cget("values") == ["Mic A", "Mic B"]

    env.run(scenario)


def test_no_mics_at_all_is_explained(env, monkeypatch):
    monkeypatch.setattr(audio_mod, "list_input_devices", lambda: [])
    monkeypatch.setattr(audio_mod, "default_input_device", lambda: None)

    def scenario(app):
        yield 0.3
        assert app._mic_btn.cget("text") == "🎤 (sin micrófono)"
        app._expand_mic_picker(); yield 0.05
        assert not app._mic_combo.winfo_ismapped()
        assert status(app) == "No se encontró ningún micrófono"

    env.run(scenario)


def test_mic_opening_slowly_but_in_time_is_not_cut(env, monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "MIC_OPEN_TIMEOUT_SECONDS", 1.0)
    env.recorder_kwargs = {"start_delay": 0.3}

    def scenario(app):
        yield 0.2
        app._toggle_record(); yield 0.6
        assert app._state == "recording" and recorder().is_recording
        app._toggle_record(); yield 0.6
        assert app._current_transcript == "hola 1"

    env.run(scenario)


def test_recording_stops_by_itself_at_the_limit(env, monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "MAX_RECORDING_SECONDS", 1)

    def scenario(app):
        yield 0.2
        app._toggle_record(); yield 0.3
        assert app._level_bar.get() > 0.5                    # real recorder probe is wired
        yield 1.5                                             # no second click
        assert env.stt.calls == 1
        assert env.deliveries and env.deliveries[0][0] == "hola 1"
        assert app._state == "idle"

    env.run(scenario)


def test_choices_persist_across_restarts(env, data_dir):
    saved = {}

    def first_run(app):
        yield 0.2
        app._on_mic_chosen("Mic B")
        app._on_compute_chosen("CPU")
        app._paste_switch.deselect(); app._on_paste_toggled()
        x0, y0 = app._full_pos
        app._on_drag_start(event(x0, y0)); app._on_drag_motion(event(x0 - 40, y0 - 30))
        app._on_drag_end(None)
        app.set_compact(True); yield 0.2
        cx, cy = app._compact_pos
        app._on_compact_press(event(cx, cy)); app._on_compact_motion(event(cx - 100, cy - 100))
        app._on_compact_release(None); yield 0.1
        assert recorder().device == 3
        saved.update(full=[x0 - 40, y0 - 30], compact=[cx - 100, cy - 100])

    env.run(first_run)
    assert (data_dir / "prefs.json").exists()

    def second_run(app):
        yield 0.3
        assert recorder().device == 3                      # Mic B, found by name
        assert env.stt.user_choice == "cpu"
        assert app.auto_paste is False and not app._paste_switch.get()
        assert app.compact and [app.winfo_x(), app.winfo_y()] == saved["compact"]
        m = app._build_compact_menu(); m.invoke(m.index("end")); m.destroy(); yield 0.2  # ⤢ Expandir
        assert [app.winfo_x(), app.winfo_y()] == saved["full"]

    env.run(second_run)


def test_saved_mic_that_disappeared_falls_back_to_default(env, data_dir, monkeypatch):
    from src.prefs import Prefs

    Prefs().update(mic_name="USB mic unplugged")

    def scenario(app):
        yield 0.1
        assert recorder().device == 0

    env.run(scenario)
