"""
FLUXUS — entry point.
Wires together all pipeline layers and launches the UI widget.
"""

import threading

from config import settings  # noqa: F401 — ensures env vars are loaded first
from src import runtime

# Before anything else imports libraries that write to stdout/stderr.
runtime.setup_logging()


_MIN_AUDIO_SECONDS = 0.3
_MIC_NOT_RESPONDING = "El micrófono no responde (¿servicio Audio de Windows detenido?)"
_AUDIO_NOT_RESPONDING = "El audio de Windows no responde"
_AUDIO_FIX_HINT = "Reinicia el PC o el servicio Audio"


def main() -> None:
    from src.clipboard import ClipboardError, Delivery, ForegroundTracker, copy_text, deliver
    from src.ui import App
    from src.audio import Recorder, default_input_device, list_input_devices
    from src.stt import create_engine
    from src.prefs import Prefs

    # Choices made in the UI last time; they override .env defaults.
    prefs = Prefs()

    app = App()
    # Uses the system default mic until the device list arrives (see find_mics below).
    recorder = Recorder(device=None)
    device_names: dict[int, str] = {}
    stt = create_engine()

    saved_compute = prefs.get("compute")
    if saved_compute and saved_compute != stt.user_choice and hasattr(stt, "set_device"):
        try:
            stt.set_device(saved_compute)
        except Exception as exc:
            print(f"[FLUXUS] saved compute '{saved_compute}' not applied: {exc}")

    app.set_compute_device(stt.user_choice)

    # Listing mics initialises PortAudio, which can hang when Windows audio is broken.
    # Do it off the UI thread: the window always appears, and the user is told if
    # audio doesn't answer in time.
    mics_found = threading.Event()

    def find_mics() -> None:
        try:
            devices = list_input_devices()
            current = default_input_device()
        except Exception as exc:
            mics_found.set()
            app.notify_error(f"No se pudieron listar los micrófonos: {exc}")
            return
        saved_mic = prefs.get("mic_name")
        if saved_mic:  # saved by name: indices change when devices are plugged/unplugged
            current = next((i for i, n in devices if n == saved_mic), current)
        device_names.update(devices)
        recorder.set_device(current)
        mics_found.set()
        app.call_soon(lambda: app.set_input_devices(devices, current=current))

    def warn_if_audio_stuck() -> None:
        if not mics_found.wait(settings.MIC_OPEN_TIMEOUT_SECONDS):
            app.notify_error(_AUDIO_NOT_RESPONDING)
            # Keep it visible in the mic picker; the status message fades after a while.
            app.call_soon(lambda: mics_found.is_set() or app.set_mic_unavailable(
                "Audio de Windows no responde", hint=_AUDIO_FIX_HINT))

    threading.Thread(target=find_mics, name="fluxus-find-mics", daemon=True).start()
    threading.Thread(target=warn_if_audio_stuck, name="fluxus-audio-watchdog", daemon=True).start()

    def change_device(index: int) -> None:
        recorder.set_device(index)
        prefs.update(mic_name=device_names.get(index))

    app.on_device_change = change_device
    # Polled by the UI while recording: drives the level meter, timer and max length.
    app.recording_probe = lambda: (recorder.level, recorder.elapsed_seconds)
    app.on_ui_change = lambda changes: prefs.update(**changes)
    app.apply_ui_prefs(
        auto_paste=prefs.get("auto_paste"),
        compact=prefs.get("compact"),
        full_pos=prefs.get("full_pos"),
        compact_pos=prefs.get("compact_pos"),
    )

    # Remembers the window you were in, so the transcript can be pasted back there.
    focus = ForegroundTracker()
    focus.start()
    paste_target: list[int | None] = [None]  # set per recording, read by on_record_stop

    def copy_to_clipboard(text: str) -> None:
        try:
            copy_text(text)
        except ClipboardError as exc:
            app.notify_error(f"Copia fallida: {exc}")

    app.on_copy = copy_to_clipboard

    # Warm up the model in the background so the first transcribe doesn't pay model load cost.
    def warmup() -> None:
        model = getattr(stt, "model_name", "modelo")
        app.set_status(f"Cargando {model}…")
        try:
            stt.warmup()
            # Re-read after warmup: auto mode may have fallen back from CUDA to CPU.
            device = getattr(stt, "device", "?")
            model = getattr(stt, "model_name", "")
            app.set_status(f"Listo ({device.upper()} · {model})" if model else f"Listo ({device.upper()})")
        except Exception as exc:
            app.notify_error(f"Modelo no cargado: {exc}")

    def change_compute(choice: str) -> None:
        try:
            stt.set_device(choice)
        except Exception as exc:
            app.notify_error(f"Cambio de compute fallido: {exc}")
            return
        prefs.update(compute=choice)
        threading.Thread(target=warmup, daemon=True).start()

    app.on_compute_change = change_compute

    threading.Thread(target=warmup, daemon=True).start()

    # Both callbacks run in order on the UI's single pipeline worker.
    # Opening the mic can block forever inside PortAudio (e.g. the Windows Audio
    # service is stopped). The open runs on its own daemon thread with a timeout so
    # the UI recovers; while it's still stuck, new attempts are refused instead of
    # piling up behind it.
    mic_open_pending = threading.Event()

    def on_record_start() -> None:
        paste_target[0] = focus.current_target()
        if mic_open_pending.is_set():
            app.notify_error(_MIC_NOT_RESPONDING)
            app.set_idle()
            return

        error: list[Exception] = []
        opened = threading.Event()
        lock = threading.Lock()
        abandoned = [False]  # set only if we stopped waiting before the open finished

        def open_mic() -> None:
            try:
                recorder.start()
            except Exception as exc:
                error.append(exc)
            finally:
                with lock:
                    opened.set()
                    late = abandoned[0]
                if late:
                    # We already told the user it failed: discard a recording that
                    # started too late, and allow new attempts again.
                    if recorder.is_recording:
                        recorder.stop().clear()
                    mic_open_pending.clear()

        mic_open_pending.set()
        threading.Thread(target=open_mic, name="fluxus-mic-open", daemon=True).start()
        opened.wait(settings.MIC_OPEN_TIMEOUT_SECONDS)
        with lock:
            if not opened.is_set():
                abandoned[0] = True
        if abandoned[0]:
            app.notify_error(_MIC_NOT_RESPONDING)
            app.set_idle()
            return
        mic_open_pending.clear()
        if error:
            app.notify_error(f"Micrófono no disponible: {error[0]}")
            app.set_idle()

    def on_record_stop() -> None:
        if not recorder.is_recording:
            # start() failed and already reported the error.
            app.set_idle()
            return

        audio = recorder.stop()
        try:
            if audio.duration_seconds() < _MIN_AUDIO_SECONDS:
                app.notify_error("Audio demasiado corto")
                return

            app.set_status("Transcribiendo…")
            try:
                text = stt.transcribe(audio)
            except Exception as exc:
                app.notify_error(str(exc))
                return

            if not text:
                app.notify_error("Sin texto")
                return

            app.notify_done(text)
            try:
                result = deliver(text, paste_target[0], auto_paste=app.auto_paste)
            except ClipboardError as exc:
                app.notify_error(f"Copia fallida: {exc}")
                return
            app.set_status(
                "✓ Pegado" if result is Delivery.PASTED else "✓ Copiado al portapapeles"
            )
        finally:
            audio.clear()
            app.set_idle()

    app.on_record_start = on_record_start
    app.on_record_stop = on_record_stop

    app.run()


def run(single_instance: bool = True) -> int:
    """Start FLUXUS and return the exit code once the window is closed."""
    if single_instance and not runtime.acquire_single_instance():
        runtime.show_error("FLUXUS", "FLUXUS ya está abierto.")
        return 0
    try:
        main()
    except Exception as exc:
        runtime.report_fatal(exc)
        return 1
    return 0


if __name__ == "__main__":
    # Closing the window must end the process, even if a native library (PortAudio,
    # CUDA, keyboard hooks) left a thread stuck in C code: otherwise a windowless
    # FLUXUS lingers and the single-instance guard blocks the next launch.
    runtime.hard_exit(run())
