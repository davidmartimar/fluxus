"""
FLUXUS — entry point.
Wires together all pipeline layers and launches the UI widget.
"""

import threading

from config import settings  # noqa: F401 — ensures env vars are loaded first
from src import runtime
from src import i18n
from src.i18n import t

# Before anything else imports libraries that write to stdout/stderr.
runtime.setup_logging()


_MIN_AUDIO_SECONDS = 0.3


def main() -> None:
    from src.clipboard import ClipboardError, Delivery, ForegroundTracker, copy_text, deliver
    from src.ui import App
    from src.audio import Recorder, default_input_device, list_input_devices
    from src.stt import create_engine
    from src.prefs import Prefs
    from src import secret_store, user_settings
    from src.llm import Polisher, clean, providers
    from src.llm import client as llm_client
    from src.commands import Actions, Outcome, load_user_commands, parse as parse_command
    from src.commands.actions import STARTER_FILE, catalog, search_examples, vocabulary_for_ai

    # Choices made in the UI last time; they override .env defaults.
    prefs = Prefs()

    # Language before any widget exists: saved choice → .env → Windows' language.
    language = prefs.get("ui_language") or settings.UI_LANGUAGE or i18n.detect_system_language()
    i18n.set_language(language)
    settings.apply_language(i18n.get_language())
    # Changes saved in the ⚙ window win over .env (before the hotkey is registered).
    user_settings.apply(user_settings.clean(prefs.get("settings")), i18n.get_language())

    # API keys: the one saved (encrypted) in ⚙ for the chosen provider, else .env's.
    env_key = settings.LLM_API_KEY_ENV

    def api_key_for(provider: str) -> str:
        stored = (prefs.get("ai_keys") or {}).get(provider)
        if stored:
            try:
                return secret_store.unprotect(stored)
            except secret_store.SecretError as exc:      # e.g. prefs copied from another PC
                print(f"[FLUXUS] saved {provider} API key unusable: {exc}")
        if settings.LLM_API_KEY_EXPLICIT or provider in ("openai", "custom"):
            return env_key        # OPENAI_API_KEY never goes to Claude or Gemini
        return ""

    settings.LLM_API_KEY = api_key_for(settings.LLM_PROVIDER)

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
            app.notify_error(t("err.mic_list", error=exc))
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
            app.notify_error(t("err.audio_not_responding"))
            # Keep it visible in the mic picker; the status message fades after a while.
            app.call_soon(lambda: mics_found.is_set() or app.set_mic_unavailable(
                t("err.audio_short"), hint=t("err.audio_hint")))

    threading.Thread(target=find_mics, name="fluxus-find-mics", daemon=True).start()
    threading.Thread(target=warn_if_audio_stuck, name="fluxus-audio-watchdog", daemon=True).start()

    def change_device(index: int) -> None:
        recorder.set_device(index)
        prefs.update(mic_name=device_names.get(index))

    app.on_device_change = change_device
    # Polled by the UI while recording: drives the level meter, timer and max length.
    app.recording_probe = lambda: (recorder.level, recorder.elapsed_seconds)
    # ── AI polishing: find a server in the background, never block the UI ─────
    polisher = Polisher()
    ai_busy = threading.Lock()          # one scan / server start at a time
    ai_action = ["scan"]                # what clicking the AI row does when empty

    def warm_up() -> None:
        if app.polish and polisher.available:
            threading.Thread(target=polisher.warmup, name="fluxus-llm-warmup", daemon=True).start()

    def find_ai() -> None:
        if not ai_busy.acquire(blocking=False):
            return
        try:
            app.call_soon(lambda: app.set_ai_message(t("ai.searching")))
            saved = prefs.get("llm_choice")
            # LM Studio's server port is configurable (Bionic uses 1235, not 1234):
            # ask `lms status` instead of guessing.
            lm_url = _lmstudio_url() if _lms_path() else ""
            polisher.refresh(
                preferred=tuple(saved) if saved else None,
                extra=[("LM Studio", lm_url)] if lm_url else None,
            )
            if polisher.available:
                labels = [f"{name} · {model}" for name, model in polisher.choices()]
                current = polisher.label
                app.call_soon(lambda: app.set_ai_choices(labels, current))
                warm_up()
            elif settings.LLM_PROVIDER != "local":
                # A cloud provider that didn't answer: the row opens ⚙ to fix it.
                ai_action[0] = "settings"
                name = providers.PROVIDERS[settings.LLM_PROVIDER].name or "API"
                why = polisher.last_error
                message = (t("ai.no_key", provider=name) if why == "no_key"
                           else t("ai.no_url") if why == "no_url"
                           else t("ai.cloud_error", provider=name))
                if why not in ("no_key", "no_url"):
                    print(f"[FLUXUS llm] {name}: {why}")
                app.call_soon(lambda: app.set_ai_message(message, warn=True))
            elif _lms_path():
                ai_action[0] = "start"
                app.call_soon(lambda: app.set_ai_message(
                    t("ai.lms_off"), warn=True))
            else:
                ai_action[0] = "scan"
                app.call_soon(lambda: app.set_ai_message(t("ai.none")))
        finally:
            ai_busy.release()

    def start_lmstudio_then_find() -> None:
        app.call_soon(lambda: app.set_ai_message(t("ai.lms_starting")))
        app.set_status(t("status.lms_starting"))
        ok = _start_lmstudio_server()
        if not ok:
            app.notify_error(t("err.lms_start"))
        find_ai()

    def on_ai_action() -> None:
        if ai_action[0] == "settings":
            app.open_settings()
            return
        target = start_lmstudio_then_find if ai_action[0] == "start" else find_ai
        threading.Thread(target=target, name="fluxus-llm-find", daemon=True).start()

    def on_ai_change(label: str) -> None:
        name, _, model = label.partition(" · ")
        if polisher.select(name, model):
            prefs.update(llm_choice=[name, model])
            warm_up()

    def on_ui_change(changes: dict) -> None:
        prefs.update(**changes)
        if changes.get("polish"):
            warm_up()

    app.on_ai_action = on_ai_action
    app.on_ai_change = on_ai_change
    app.on_ui_change = on_ui_change
    threading.Thread(target=find_ai, name="fluxus-llm-find", daemon=True).start()
    app.apply_ui_prefs(
        auto_paste=prefs.get("auto_paste"),
        compact=prefs.get("compact"),
        full_pos=prefs.get("full_pos"),
        compact_pos=prefs.get("compact_pos"),
        polish=prefs.get("polish"),
        polish_level=prefs.get("polish_level"),
        command_mode=prefs.get("command_mode"),
    )

    # Remembers the window you were in, so the transcript can be pasted back there.
    focus = ForegroundTracker()
    focus.start()
    paste_target: list[int | None] = [None]  # set per recording, read by on_record_stop

    def copy_to_clipboard(text: str) -> None:
        try:
            copy_text(text)
        except ClipboardError as exc:
            app.notify_error(t("err.copy_failed", error=exc))

    app.on_copy = copy_to_clipboard

    # Warm up the model in the background so the first transcribe doesn't pay model load cost.
    def warmup() -> None:
        model = getattr(stt, "model_name", "modelo")
        app.set_status(t("status.loading_model", model=model))
        try:
            stt.warmup()
            # Re-read after warmup: auto mode may have fallen back from CUDA to CPU.
            device = getattr(stt, "device", "?")
            model = getattr(stt, "model_name", "")
            app.set_status(t("status.ready_device_model", device=device.upper(), model=model)
                           if model else t("status.ready_device", device=device.upper()))
        except Exception as exc:
            app.notify_error(t("err.model_not_loaded", error=exc))

    def change_compute(choice: str) -> None:
        try:
            stt.set_device(choice)
        except Exception as exc:
            app.notify_error(t("err.compute_change", error=exc))
            return
        prefs.update(compute=choice)
        threading.Thread(target=warmup, daemon=True).start()

    app.on_compute_change = change_compute

    def save_settings(values: dict) -> str | None:
        """⚙ window → Save. Returns None, or the error to show in the window."""
        new_key = values.pop("ai_api_key", "").strip()        # "" = keep the saved one
        forget_key = values.pop("ai_api_key_forget", False)
        values = {**user_settings.current(), **values}
        values["hotkey"] = values["hotkey"].strip().lower()
        wrong = user_settings.validate(values)
        if wrong:
            return t("settings.err_invalid", field=t(f"settings.{wrong}"))
        before = user_settings.current()
        provider = values["ai_provider"]
        if new_key or forget_key:
            keys = dict(prefs.get("ai_keys") or {})
            if forget_key:
                keys.pop(provider, None)
            if new_key:
                try:
                    keys[provider] = secret_store.protect(new_key)
                except secret_store.SecretError as exc:
                    return t("settings.err_key_store", error=exc)
            prefs.update(ai_keys=keys)
        if values["hotkey"] != before["hotkey"]:
            error = app.set_hotkey(values["hotkey"])
            if error:
                return t("settings.err_hotkey", hotkey=values["hotkey"], error=error)
        ai_changed = (new_key or forget_key
                      or any(values[k] != before[k] for k in user_settings.AI_KEYS))
        user_settings.apply(values, i18n.get_language())
        prefs.update(settings=user_settings.changes(values))
        settings.LLM_API_KEY = new_key or api_key_for(provider)
        if ai_changed:
            prefs.remove("llm_choice")           # the 🧠 pick was for the old server
            threading.Thread(target=find_ai, name="fluxus-llm-find", daemon=True).start()
        if values["whisper_model"] != before["whisper_model"] and hasattr(stt, "set_device"):
            stt.set_device(stt.user_choice)       # drops the model; warmup loads the new one
            threading.Thread(target=warmup, daemon=True).start()
        else:
            app.set_status(t("settings.saved"))
        return None

    app.settings_values = user_settings.current

    def test_ai(provider: str, url: str, key: str) -> tuple[list[str], str]:
        """⚙ → Test: (models, "") or ([], error). Runs on a background thread."""
        p = providers.PROVIDERS.get(provider)
        if p is None:
            return [], ""
        url = (url.strip().rstrip("/") if provider == "custom" else p.base_url)
        key = key.strip() or api_key_for(provider)
        if not url:
            return [], t("ai.no_url")
        if not key and provider != "custom":
            return [], t("ai.no_key", provider=p.name)
        try:
            return llm_client.list_models(url, key, timeout=10.0, kind=p.kind), ""
        except llm_client.LLMError as exc:
            return [], str(exc)

    app.on_ai_test = test_ai
    app.ai_key_saved = lambda provider: bool((prefs.get("ai_keys") or {}).get(provider))
    app.settings_defaults = lambda: dict(user_settings.DEFAULTS)
    app.on_settings_save = save_settings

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
            app.notify_error(t("err.mic_not_responding"))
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
            app.notify_error(t("err.mic_not_responding"))
            app.set_idle()
            return
        mic_open_pending.clear()
        if error:
            app.notify_error(t("err.mic_unavailable", error=error[0]))
            app.set_idle()

    commands = Actions()
    commands_file = settings.APP_DIR / "commands.json"

    def reload_user_commands() -> None:
        # Re-read on every use, so edits to commands.json apply without a restart.
        commands.user_commands = load_user_commands(commands_file)
        commands.user_music = load_user_commands(commands_file, "music")

    def interpret_and_run(request: str):
        """With "Pulir" on, let the AI translate a free-form request into one of the
        known commands ("quiero escuchar lofi" → "pon musica lofi"). The AI only
        returns text, which goes through the normal parser: nothing else can run."""
        if not (app.polish and polisher.available):
            return None
        app.set_status(t("status.interpreting"))
        canonical = polisher.interpret_command(
            request, vocabulary_for_ai(commands.user_commands, commands.user_music))
        command = parse_command(canonical, require_trigger=False) if canonical else None
        if command is None or command.kind == "unknown":
            return None
        outcome = commands.run(command)
        return Outcome(outcome.ok, f"🧠 {outcome.message}") if outcome.understood else None

    def run_command_text(say: str) -> None:
        """A command picked from the ☰ menu."""
        reload_user_commands()
        command = parse_command(say, require_trigger=False)
        outcome = commands.run(command) if command else Outcome(False, t("err.empty_command"))
        app.notify_command(say, outcome.message, outcome.ok)

    def edit_user_commands() -> None:
        """Open commands.json in the default editor, creating it on first use from a
        starter that explains the format (no placeholder aliases that would shadow
        built-in sites)."""
        try:
            if not commands_file.exists():
                commands_file.write_text(STARTER_FILE, encoding="utf-8")
            commands.start_file(str(commands_file))  # same opener as the commands (faked in tests)
        except OSError as exc:
            app.notify_error(t("err.commands_file", error=exc))

    def command_menu():
        reload_user_commands()
        return catalog(commands.user_commands, commands.user_music), search_examples()

    app.command_menu = command_menu
    from src import autostart

    if autostart.supported():
        app.autostart_state = autostart.is_enabled
        app.on_autostart_change = autostart.set_enabled

    # ── Updates: one request to GitHub; nothing is downloaded or installed ──
    from src import updates

    def check_updates(manual: bool) -> None:
        try:
            release = updates.check()
        except updates.UpdateError as exc:
            print(f"[FLUXUS] update check failed: {exc}")
            if manual:
                app.notify_error(t("err.update_check"))
            return
        if release is not None:
            app.call_soon(lambda: app.set_update_available(release.version, release.url))
        elif manual:
            from src.version import __version__

            app.set_status(t("status.up_to_date", version=__version__))

    def check_updates_later() -> None:
        import time

        time.sleep(settings.UPDATE_CHECK_DELAY_SECONDS)
        check_updates(manual=False)

    import webbrowser

    app.on_open_url = lambda url: webbrowser.open(url)
    app.on_check_updates = lambda: threading.Thread(
        target=check_updates, args=(True,), name="fluxus-update-check", daemon=True).start()
    if settings.UPDATE_CHECK:
        threading.Thread(target=check_updates_later, name="fluxus-update-check", daemon=True).start()
    app.on_run_command = run_command_text
    app.on_edit_commands = lambda: threading.Thread(target=edit_user_commands, daemon=True).start()

    def on_record_stop() -> None:
        if not recorder.is_recording:
            # start() failed and already reported the error.
            app.set_idle()
            return

        audio = recorder.stop()
        try:
            if audio.duration_seconds() < _MIN_AUDIO_SECONDS:
                app.notify_error(t("err.too_short"))
                return

            app.set_status(t("status.transcribing"))
            try:
                text = stt.transcribe(audio)
            except Exception as exc:
                app.notify_error(str(exc))
                return

            # "Comando, abre YouTube" → run it locally instead of pasting anything.
            # In ⚡ command mode every dictation is an order, no trigger word needed.
            command = (
                parse_command(text, settings.COMMAND_TRIGGERS, require_trigger=not app.command_mode)
                if settings.COMMANDS_ENABLED or app.command_mode else None
            )
            if command is not None:
                reload_user_commands()
                outcome = commands.run(command)
                if not outcome.understood:      # free-form request? ask the AI (if on)
                    outcome = interpret_and_run(command.spoken or text) or outcome
                app.notify_command(text, outcome.message, outcome.ok)
                return

            text = clean(text)  # basic cleanup: always on, free, instant
            if not text:
                app.notify_error(t("err.no_text"))
                return

            note = ""
            if app.polish and polisher.available:
                app.set_status(t("status.polishing"))
                polished = polisher.polish(text, app.polish_level)
                text = polished.text
                if polished.reason:  # AI unavailable/slow/rejected → basic-cleaned text
                    note = t("status.not_polished")
                    print(f"[FLUXUS llm] not polished: {polished.reason}")

            app.notify_done(text)
            try:
                result = deliver(text, paste_target[0], auto_paste=app.auto_paste)
            except ClipboardError as exc:
                app.notify_error(t("err.copy_failed", error=exc))
                return
            app.set_status(
                (t("status.pasted") if result is Delivery.PASTED else t("status.copied")) + note
            )
        finally:
            audio.clear()
            app.set_idle()

    app.on_record_start = on_record_start
    app.on_record_stop = on_record_stop

    app.run()


def _lms_path() -> str:
    """LM Studio's CLI, if installed (used to offer starting its local server)."""
    import os

    path = os.path.join(os.path.expanduser("~"), ".lmstudio", "bin", "lms.exe")
    return path if os.path.isfile(path) else ""


def _lmstudio_url() -> str:
    """Base URL of LM Studio's server if `lms status` says it's on, else ""."""
    import re
    import subprocess

    lms = _lms_path()
    if not lms:
        return ""
    try:
        out = subprocess.run(
            [lms, "status"], capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    match = re.search(r"Server:\s*ON\s*\(port:\s*(\d+)\)", out)
    return f"http://127.0.0.1:{match.group(1)}/v1" if match else ""


def _start_lmstudio_server() -> bool:
    """`lms server start` (only on the user's click). True if it reported success."""
    import subprocess

    lms = _lms_path()
    if not lms:
        return False
    try:
        result = subprocess.run(
            [lms, "server", "start"], capture_output=True, text=True, timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"[FLUXUS llm] lms server start failed: {exc}")
        return False
    print(f"[FLUXUS llm] lms server start → {result.returncode}: {result.stdout.strip()[:200]}")
    return result.returncode == 0


def run(single_instance: bool = True) -> int:
    """Start FLUXUS and return the exit code once the window is closed."""
    if single_instance and not runtime.acquire_single_instance():
        runtime.show_error("FLUXUS", t("dlg.already_open"))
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
