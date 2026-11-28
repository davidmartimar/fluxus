"""Level meter, elapsed timer, countdown and max recording length.
The recorder is replaced by a probe returning controlled (level, elapsed) values."""

import pytest

import src.ui.app as app_mod
from config import settings
from tests.helpers import run_scenario

pytestmark = pytest.mark.gui


class Probe:
    def __init__(self):
        self.level = 0.0
        self.elapsed = 0.0
        self.fail = False

    def __call__(self):
        if self.fail:
            raise RuntimeError("device gone")
        return self.level, self.elapsed


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(settings, "MAX_RECORDING_SECONDS", 120)
    monkeypatch.setattr(settings, "RECORDING_WARN_SECONDS", 10)
    a = app_mod.App()
    a.recording_probe = probe = Probe()
    a.stops = []
    a.on_record_start = lambda: None
    a.on_record_stop = lambda: a.stops.append("stop")   # stays "processing" (no set_idle)
    a.probe = probe
    yield a
    try:
        a.destroy()
    except Exception:
        pass


def btn(app):
    return app._record_btn.cget("text")


def glyph(app):
    return app._compact_btn.itemcget(app._compact_glyph, "text")


def ring_visible(app):
    return app._compact_btn.itemcget(app._compact_ring, "state") == "normal"


def test_meter_follows_level_and_decays(app):
    def scenario():
        app._toggle_record(); yield 0.02
        app.probe.level = 0.8; yield 0.12
        assert app._level_bar.get() == pytest.approx(0.8, abs=0.01)
        assert ring_visible(app)
        app.probe.level = 0.0; yield 0.12
        assert 0 < app._level_bar.get() < 0.8                 # falls smoothly, not instantly
        yield 1.0
        assert app._level_bar.get() < 0.05 and not ring_visible(app)

    run_scenario(app, scenario())


def test_ring_grows_with_level(app):
    def ring_width():
        x0, _, x1, _ = app._compact_btn.coords(app._compact_ring)
        return x1 - x0

    def scenario():
        app.set_compact(True)
        app._toggle_record(); yield 0.02
        app.probe.level = 0.3; yield 0.1
        quiet = ring_width()
        app.probe.level = 1.0; yield 0.1
        loud = ring_width()
        assert loud > quiet
        # Never larger than the compact window (would be clipped).
        assert loud <= int(app._compact_btn.cget("width"))

    run_scenario(app, scenario())


def test_button_shows_elapsed_time(app):
    def scenario():
        app._toggle_record(); yield 0.02
        app.probe.elapsed = 72.4; yield 0.1
        assert btn(app) == "■ Detener  1:12"

    run_scenario(app, scenario())


def test_countdown_then_auto_stop(app):
    def scenario():
        app.set_compact(True)
        app._toggle_record(); yield 0.02
        app.probe.elapsed = 109.0; yield 0.1                  # 11 s left: no warning yet
        assert "⏱" not in btn(app) and glyph(app) == "■"
        app.probe.elapsed = 112.3; yield 0.1                  # 7.7 s left
        assert btn(app) == "■ Detener  ⏱ 8"
        assert glyph(app) == "8"
        assert app.stops == []
        app.probe.elapsed = 120.0; yield 0.15                 # limit reached
        assert app.stops == ["stop"]                          # same path as clicking Detener
        assert app._state == "processing"
        assert app._status_label.cget("text") == "⏱ Límite de 2:00 alcanzado"
        assert app._level_bar.get() == 0 and not ring_visible(app)

    run_scenario(app, scenario())


def test_no_limit_when_zero(app, monkeypatch):
    monkeypatch.setattr(settings, "MAX_RECORDING_SECONDS", 0)

    def scenario():
        app._toggle_record(); yield 0.02
        app.probe.elapsed = 10_000.0; yield 0.15
        assert app._state == "recording" and app.stops == []
        assert btn(app) == "■ Detener  166:40"

    run_scenario(app, scenario())


def test_meter_stops_and_resets_after_stop(app):
    def scenario():
        app._toggle_record(); yield 0.02
        app.probe.level, app.probe.elapsed = 0.9, 5.0; yield 0.1
        app._toggle_record(); yield 0.15
        assert app._state == "processing"
        assert app._level_bar.get() == 0 and not ring_visible(app)
        assert btn(app) == "… Procesando"
        app.probe.elapsed = 500.0; yield 0.15                 # no more ticks → no auto-stop
        assert app.stops == ["stop"]

    run_scenario(app, scenario())


def test_probe_errors_fall_back_to_wall_clock(app):
    def scenario():
        app.probe.fail = True
        app._toggle_record(); yield 0.3
        assert app._state == "recording"
        assert btn(app) == "■ Detener  0:00"
        assert app._level_bar.get() == 0

    run_scenario(app, scenario())


def test_each_recording_restarts_cleanly(app):
    app.on_record_stop = lambda: (app.stops.append("stop"), app.set_idle())

    def scenario():
        app._toggle_record(); yield 0.02
        app.probe.elapsed = 115.0; yield 0.1                  # in the countdown
        app._toggle_record(); yield 0.15                      # user stops → idle
        assert btn(app) == "● Grabar"
        app.probe.elapsed = 0.0
        app._toggle_record(); yield 0.1                       # new recording: no stale countdown
        assert btn(app) == "■ Detener  0:00"
        assert app._record_btn.cget("fg_color") == app_mod._CLR_RECORDING

    run_scenario(app, scenario())
