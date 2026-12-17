"""
UI language: every user-facing string, in Spanish and English.

    from src.i18n import t
    t("status.ready")                      → "Listo" / "Ready"
    t("cmd.opening", name="youtube")       → "⚡ Abriendo youtube" / "⚡ Opening youtube"

The language is chosen from (in order) the saved preference, FLUXUS_UI_LANGUAGE, or
Windows' display language (Spanish → "es", anything else → "en"), and can be changed
live from ☰ → 🌐. Voice commands understand both languages whatever the UI language.
"""

from __future__ import annotations

LANGUAGES = {"es": "Español", "en": "English"}

_language = "es"


def get_language() -> str:
    return _language


def set_language(code: str) -> None:
    """Switch the UI language (unknown codes are ignored). Labels already on screen
    are refreshed by App.set_language."""
    global _language
    if code in LANGUAGES:
        _language = code


def detect_system_language() -> str:
    """Windows' UI language: Spanish (any region) → "es", otherwise "en"."""
    try:
        import ctypes
        import locale

        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        name = locale.windows_locale.get(lang_id, "")
    except Exception:  # not Windows, or no answer
        import locale

        name = (locale.getlocale()[0] or "")
    return "es" if name.lower().startswith("es") else "en"


def t(key: str, **kwargs) -> str:
    """The string for `key` in the current language (Spanish as a fallback)."""
    text = STRINGS[_language].get(key) or STRINGS["es"].get(key) or key
    return text.format(**kwargs) if kwargs else text


STRINGS: dict[str, dict[str, str]] = {
    "es": {
        # Title bar / buttons
        "ui.polish": "Pulir",
        "ui.paste": "Pegar",
        "ui.copy": "Copiar",
        "ui.record": "● Grabar",
        "ui.order": "⚡ Ordenar",
        "ui.stop": "■ Detener",
        "ui.stop_time": "■ Detener  {time}",
        "ui.stop_countdown": "■ Detener  ⏱ {seconds}",
        "ui.processing_btn": "… Procesando",
        "ui.level_light": "Suave",
        "ui.level_deep": "A fondo",
        # Rows
        "mic.searching": "🎤 Buscando micrófonos… ▾",
        "mic.none": "🎤 (sin micrófono)",
        "mic.none_found": "No se encontró ningún micrófono",
        "ai.searching": "Buscando IA local…",
        "ai.none": "Sin IA local · clic para buscar",
        "ai.lms_off": "LM Studio apagado · clic para encender",
        "ai.lms_starting": "Encendiendo LM Studio…",
        # Status line
        "status.ready": "Listo",
        "status.ready_device": "Listo ({device})",
        "status.ready_device_model": "Listo ({device} · {model})",
        "status.loading_model": "Cargando {model}…",
        "status.recording": "Grabando…",
        "status.processing": "Procesando…",
        "status.transcribing": "Transcribiendo…",
        "status.polishing": "Puliendo…",
        "status.interpreting": "🧠 Interpretando…",
        "status.done": "Transcripción lista",
        "status.pasted": "✓ Pegado",
        "status.copied": "✓ Copiado al portapapeles",
        "status.not_polished": " · sin pulir",
        "status.limit_reached": "⏱ Límite de {time} alcanzado",
        "status.polish_on": "Pulido con IA activado",
        "status.polish_off": "Solo limpieza básica",
        "status.paste_on": "Auto-pegar activado",
        "status.paste_off": "Solo copiar",
        "status.level_deep": "Limpieza a fondo: también rodeos",
        "status.level_light": "Limpieza suave: solo muletillas",
        "status.command_mode_on": "Modo Comando: lo que digas se ejecuta",
        "status.command_mode_off": "Modo dictado: lo que digas se pega",
        "status.autostart_on": "Se iniciará con Windows",
        "status.autostart_off": "No se iniciará con Windows",
        "status.update_available": "⬆ FLUXUS {version} disponible · ☰ para descargar",
        "status.up_to_date": "✓ Tienes la última versión ({version})",
        "status.lms_starting": "Encendiendo el servidor de LM Studio…",
        "status.language": "Idioma: Español",
        # Errors
        "err.too_short": "Audio demasiado corto",
        "err.no_text": "Sin texto",
        "err.copy_failed": "Copia fallida: {error}",
        "err.model_not_loaded": "Modelo no cargado: {error}",
        "err.compute_change": "Cambio de compute fallido: {error}",
        "err.mic_unavailable": "Micrófono no disponible: {error}",
        "err.mic_not_responding": "El micrófono no responde (¿servicio Audio de Windows detenido?)",
        "err.audio_not_responding": "El audio de Windows no responde",
        "err.audio_short": "Audio de Windows no responde",
        "err.audio_hint": "Reinicia el PC o el servicio Audio",
        "err.mic_list": "No se pudieron listar los micrófonos: {error}",
        "err.lms_start": "No se pudo encender LM Studio",
        "err.commands_file": "No se pudo abrir commands.json: {error}",
        "err.update_check": "No se pudo comprobar si hay actualizaciones",
        "err.autostart": "No se pudo cambiar el inicio: {error}",
        "err.empty_command": "Comando vacío",
        # Menus
        "menu.download": "⬆  Descargar FLUXUS {version}",
        "menu.also_say": "También puedes decir:",
        "menu.edit_commands": "✏  Editar mis comandos…",
        "menu.autostart": "🚀  Iniciar con Windows",
        "menu.check_updates": "🔄  Buscar actualizaciones",
        "menu.language": "🌐  Idioma / Language",
        "menu.to_dictation": "●  Cambiar a dictado",
        "menu.to_command": "⚡  Cambiar a modo Comando",
        "menu.commands": "☰  Comandos",
        "menu.expand": "⤢  Expandir",
        "menu.sec_sites": "🌐 Webs",
        "menu.sec_apps": "💻 Programas y carpetas",
        "menu.sec_music": "🎵 Música",
        "menu.sec_media": "⏯ Multimedia",
        "menu.sec_mine": "⭐ Mis comandos",
        "menu.ex_search": "busca <lo que sea>  (Google)",
        "menu.ex_youtube": "busca en YouTube <…>  ·  busca <…> en YouTube",
        "menu.ex_sites": "busca en Wikipedia / Amazon / GitHub / Maps <…>",
        "menu.ex_music": "pon música <estilo o artista>",
        # Command outcomes
        "cmd.opening": "⚡ Abriendo {name}",
        "cmd.cant_open": "No sé abrir «{name}» (añádelo a commands.json)",
        "cmd.searching": "🔎 Buscando{place}: {query}",
        "cmd.search_place": " en {site}",
        "cmd.playing": "🎵 Poniendo {what}",
        "cmd.playing_style": "🎵 Poniendo música {what}",
        "cmd.playing_lofi": "🎵 Poniendo el directo de Lofi Girl",
        "cmd.youtube_search": "🎵 Buscando en YouTube: {query}",
        "cmd.unknown": "Comando no reconocido{heard}",
        "cmd.failed": "No se pudo: {what}",
        "media.play_pause": "⏯ Pausa / reproducir",
        "media.next": "⏭ Siguiente",
        "media.previous": "⏮ Anterior",
        "media.volume_up": "🔊 Subir volumen",
        "media.volume_down": "🔉 Bajar volumen",
        "media.mute": "🔇 Silencio",
        # Fidelity guard reasons (logged / shown as "sin pulir")
        "guard.empty": "respuesta vacía",
        "guard.refused": "la IA no quiso procesarlo",
        "guard.added": "la IA añadió contenido",
        "guard.cut": "la IA recortó demasiado",
        "guard.different": "respuesta demasiado distinta",
        "guard.changed": "la IA cambió el contenido",
        "guard.slow": "la IA tardó demasiado",
        "guard.no_answer": "la IA no respondió",
        # Dialogs
        "dlg.already_open": "FLUXUS ya está abierto.",
        "dlg.start_error": "FLUXUS — error al arrancar",
        "dlg.details": "Detalles en:",
    },
    "en": {
        "ui.polish": "Polish",
        "ui.paste": "Paste",
        "ui.copy": "Copy",
        "ui.record": "● Record",
        "ui.order": "⚡ Command",
        "ui.stop": "■ Stop",
        "ui.stop_time": "■ Stop  {time}",
        "ui.stop_countdown": "■ Stop  ⏱ {seconds}",
        "ui.processing_btn": "… Processing",
        "ui.level_light": "Light",
        "ui.level_deep": "Deep",
        "mic.searching": "🎤 Looking for microphones… ▾",
        "mic.none": "🎤 (no microphone)",
        "mic.none_found": "No microphone found",
        "ai.searching": "Looking for a local AI…",
        "ai.none": "No local AI · click to search",
        "ai.lms_off": "LM Studio is off · click to start it",
        "ai.lms_starting": "Starting LM Studio…",
        "status.ready": "Ready",
        "status.ready_device": "Ready ({device})",
        "status.ready_device_model": "Ready ({device} · {model})",
        "status.loading_model": "Loading {model}…",
        "status.recording": "Recording…",
        "status.processing": "Processing…",
        "status.transcribing": "Transcribing…",
        "status.polishing": "Polishing…",
        "status.interpreting": "🧠 Interpreting…",
        "status.done": "Transcript ready",
        "status.pasted": "✓ Pasted",
        "status.copied": "✓ Copied to clipboard",
        "status.not_polished": " · not polished",
        "status.limit_reached": "⏱ {time} limit reached",
        "status.polish_on": "AI polishing on",
        "status.polish_off": "Basic cleanup only",
        "status.paste_on": "Auto-paste on",
        "status.paste_off": "Copy only",
        "status.level_deep": "Deep cleanup: detours too",
        "status.level_light": "Light cleanup: fillers only",
        "status.command_mode_on": "Command mode: what you say is done",
        "status.command_mode_off": "Dictation mode: what you say is pasted",
        "status.autostart_on": "Will start with Windows",
        "status.autostart_off": "Won't start with Windows",
        "status.update_available": "⬆ FLUXUS {version} available · ☰ to download",
        "status.up_to_date": "✓ You have the latest version ({version})",
        "status.lms_starting": "Starting the LM Studio server…",
        "status.language": "Language: English",
        "err.too_short": "Audio too short",
        "err.no_text": "No text",
        "err.copy_failed": "Copy failed: {error}",
        "err.model_not_loaded": "Model not loaded: {error}",
        "err.compute_change": "Couldn't switch compute: {error}",
        "err.mic_unavailable": "Microphone unavailable: {error}",
        "err.mic_not_responding": "The microphone isn't responding (Windows Audio service stopped?)",
        "err.audio_not_responding": "Windows audio isn't responding",
        "err.audio_short": "Windows audio isn't responding",
        "err.audio_hint": "Restart the PC or the Audio service",
        "err.mic_list": "Couldn't list microphones: {error}",
        "err.lms_start": "Couldn't start LM Studio",
        "err.commands_file": "Couldn't open commands.json: {error}",
        "err.update_check": "Couldn't check for updates",
        "err.autostart": "Couldn't change start-up: {error}",
        "err.empty_command": "Empty command",
        "menu.download": "⬆  Download FLUXUS {version}",
        "menu.also_say": "You can also say:",
        "menu.edit_commands": "✏  Edit my commands…",
        "menu.autostart": "🚀  Start with Windows",
        "menu.check_updates": "🔄  Check for updates",
        "menu.language": "🌐  Idioma / Language",
        "menu.to_dictation": "●  Switch to dictation",
        "menu.to_command": "⚡  Switch to command mode",
        "menu.commands": "☰  Commands",
        "menu.expand": "⤢  Expand",
        "menu.sec_sites": "🌐 Websites",
        "menu.sec_apps": "💻 Apps and folders",
        "menu.sec_music": "🎵 Music",
        "menu.sec_media": "⏯ Media",
        "menu.sec_mine": "⭐ My commands",
        "menu.ex_search": "search <anything>  (Google)",
        "menu.ex_youtube": "search YouTube for <…>  ·  search <…> on YouTube",
        "menu.ex_sites": "search Wikipedia / Amazon / GitHub / Maps for <…>",
        "menu.ex_music": "play <style or artist> music",
        "cmd.opening": "⚡ Opening {name}",
        "cmd.cant_open": "I don't know how to open “{name}” (add it to commands.json)",
        "cmd.searching": "🔎 Searching{place}: {query}",
        "cmd.search_place": " {site}",
        "cmd.playing": "🎵 Playing {what}",
        "cmd.playing_style": "🎵 Playing {what} music",
        "cmd.playing_lofi": "🎵 Playing the Lofi Girl live stream",
        "cmd.youtube_search": "🎵 Searching YouTube: {query}",
        "cmd.unknown": "Command not recognised{heard}",
        "cmd.failed": "Couldn't do it: {what}",
        "media.play_pause": "⏯ Pause / play",
        "media.next": "⏭ Next",
        "media.previous": "⏮ Previous",
        "media.volume_up": "🔊 Volume up",
        "media.volume_down": "🔉 Volume down",
        "media.mute": "🔇 Mute",
        "guard.empty": "empty answer",
        "guard.refused": "the AI refused",
        "guard.added": "the AI added content",
        "guard.cut": "the AI cut too much",
        "guard.different": "answer too different",
        "guard.changed": "the AI changed the content",
        "guard.slow": "the AI took too long",
        "guard.no_answer": "the AI didn't answer",
        "dlg.already_open": "FLUXUS is already running.",
        "dlg.start_error": "FLUXUS — start-up error",
        "dlg.details": "Details in:",
    },
}
