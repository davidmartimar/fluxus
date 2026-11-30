"""
What each voice command does.

Only three kinds of side effects exist, all injectable for tests:
  - open a URL in the default browser (fixed sites, domains, search templates);
  - start a program/folder from a fixed list (APPS) or one the user listed in
    commands.json (os.startfile);
  - press a media key (play/pause, next, volume…).
Nothing from the dictation is ever passed to a shell: an "open" target must be a
built-in site or app, a plain domain name, or an entry the user wrote in commands.json.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from src.commands.router import Command, fold

SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "correo": "https://mail.google.com",
    "drive": "https://drive.google.com",
    "google drive": "https://drive.google.com",
    "calendario": "https://calendar.google.com",
    "google calendar": "https://calendar.google.com",
    "maps": "https://www.google.com/maps",
    "google maps": "https://www.google.com/maps",
    "mapas": "https://www.google.com/maps",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "wikipedia": "https://es.wikipedia.org",
    "amazon": "https://www.amazon.es",
    "netflix": "https://www.netflix.com",
    "spotify": "https://open.spotify.com",
    "twitch": "https://www.twitch.tv",
    "reddit": "https://www.reddit.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "linkedin": "https://www.linkedin.com",
    "whatsapp": "https://web.whatsapp.com",
    "whatsapp web": "https://web.whatsapp.com",
    "outlook": "https://outlook.live.com",
    "hotmail": "https://outlook.live.com",
    "traductor": "https://translate.google.com",
    "google traductor": "https://translate.google.com",
    "chat gpt": "https://chatgpt.com",
    "claude ai": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    "youtube music": "https://music.youtube.com",
    "noticias": "https://news.google.com/?hl=es&gl=ES&ceid=ES:es",
    "google noticias": "https://news.google.com/?hl=es&gl=ES&ceid=ES:es",
    "google docs": "https://docs.google.com",
    "fotos": "https://photos.google.com",
    "google fotos": "https://photos.google.com",
}

# Windows programs and folders: a fixed, harmless list (opened with os.startfile).
APPS = {
    "calculadora": "calc.exe",
    "bloc de notas": "notepad.exe",
    "notepad": "notepad.exe",
    "paint": "mspaint.exe",
    "explorador": "explorer.exe",
    "explorador de archivos": "explorer.exe",
    "archivos": "explorer.exe",
    "descargas": "shell:Downloads",
    "documentos": "shell:Personal",
    "escritorio": "shell:Desktop",
    "imagenes": "shell:My Pictures",
    "papelera": "shell:RecycleBinFolder",
    "configuracion": "ms-settings:",
    "ajustes": "ms-settings:",
    "administrador de tareas": "taskmgr.exe",
}

# What the ☰ menu shows (label, what to say); also the vocabulary given to the AI.
MENU_SITES = [
    ("YouTube", "abre youtube"), ("YouTube Music", "abre youtube music"), ("Google", "abre google"),
    ("Gmail", "abre gmail"), ("Outlook", "abre outlook"), ("WhatsApp Web", "abre whatsapp web"),
    ("Claude", "abre claude"), ("ChatGPT", "abre chatgpt"), ("Gemini", "abre gemini"),
    ("Google Drive", "abre drive"), ("Google Calendar", "abre calendario"), ("Google Maps", "abre maps"),
    ("Google Noticias", "abre noticias"), ("Traductor", "abre traductor"), ("GitHub", "abre github"),
    ("Wikipedia", "abre wikipedia"), ("Amazon", "abre amazon"), ("Netflix", "abre netflix"),
    ("Spotify", "abre spotify"), ("Twitch", "abre twitch"), ("Reddit", "abre reddit"),
    ("X / Twitter", "abre x"), ("Instagram", "abre instagram"), ("LinkedIn", "abre linkedin"),
]
MENU_APPS = [
    ("Calculadora", "abre calculadora"), ("Bloc de notas", "abre bloc de notas"),
    ("Explorador de archivos", "abre explorador"), ("Descargas", "abre descargas"),
    ("Documentos", "abre documentos"), ("Escritorio", "abre escritorio"),
    ("Configuración", "abre configuracion"), ("Administrador de tareas", "abre administrador de tareas"),
]
MENU_MEDIA = [
    ("⏯ Pausa / reanudar", "pausa"), ("⏭ Siguiente", "siguiente"), ("⏮ Anterior", "anterior"),
    ("🔊 Subir volumen", "sube el volumen"), ("🔉 Bajar volumen", "baja el volumen"),
    ("🔇 Silencio", "silencio"),
]
MENU_MUSIC = [
    ("Música lofi", "pon musica lofi"), ("Jazz", "pon musica jazz"),
    ("Música clásica", "pon musica clasica"), ("Música para concentrarse", "pon musica para concentrarse"),
]
# Said with your own words, so they can't be run from the menu: shown as examples.
SEARCH_EXAMPLES = [
    "busca <lo que sea>  (Google)",
    "busca en YouTube <…>  ·  busca <…> en YouTube",
    "busca en Wikipedia / Amazon / GitHub / Maps <…>",
    "pon música <estilo o artista>",
]

SEARCH = {
    "": "https://www.google.com/search?q={}",
    "google": "https://www.google.com/search?q={}",
    "youtube": "https://www.youtube.com/results?search_query={}",
    "wikipedia": "https://es.wikipedia.org/w/index.php?search={}",
    "amazon": "https://www.amazon.es/s?k={}",
    "github": "https://github.com/search?q={}",
    "maps": "https://www.google.com/maps/search/{}",
    "youtube music": "https://music.youtube.com/search?q={}",
}

_MEDIA_LABELS = {
    "play_pause": "⏯ Pausa / reproducir",
    "next": "⏭ Siguiente",
    "previous": "⏮ Anterior",
    "volume_up": "🔊 Subir volumen",
    "volume_down": "🔉 Bajar volumen",
    "mute": "🔇 Silencio",
}
# Windows virtual-key codes; volume keys move ~2 % per press.
_MEDIA_KEYS = {
    "play_pause": (0xB3, 1), "next": (0xB0, 1), "previous": (0xB1, 1),
    "volume_up": (0xAF, 5), "volume_down": (0xAE, 5), "mute": (0xAD, 1),
}
_DOMAIN_RE = re.compile(r"^(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?$")
# "cmd.exe" looks like a domain; file extensions are never opened as web sites.
_FILE_EXTENSIONS = {"exe", "bat", "cmd", "msi", "ps1", "vbs", "lnk", "scr", "dll", "reg", "jar"}


@dataclass
class Outcome:
    ok: bool
    message: str        # short, for the status line
    understood: bool = True   # False = not a known command/target (worth asking the AI)


def _press_media_key(vk: int) -> None:
    if sys.platform != "win32":
        raise OSError("media keys are only supported on Windows")
    import ctypes

    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, 0x1, 0)        # KEYEVENTF_EXTENDEDKEY, key down
    user32.keybd_event(vk, 0, 0x1 | 0x2, 0)  # … key up


# Music that should just start playing. A channel's /live URL always points at its
# current live stream, so it doesn't go stale when the stream is restarted.
LOFI_GIRL = ("el directo de Lofi Girl", "https://www.youtube.com/@LofiGirl/live")
MUSIC_CURATED = {
    "lofi": LOFI_GIRL, "lo fi": LOFI_GIRL, "lo-fi": LOFI_GIRL, "lofi hip hop": LOFI_GIRL,
    "para estudiar": LOFI_GIRL, "estudiar": LOFI_GIRL,
    "para concentrarse": LOFI_GIRL, "para concentrarme": LOFI_GIRL, "concentrarse": LOFI_GIRL,
    "para trabajar": LOFI_GIRL,
}
_VIDEO_ID_RE = re.compile(r'"videoId":"([A-Za-z0-9_-]{11})"')
# YouTube search filter "Live" (sp=EgJAAQ==, URL-encoded).
_LIVE_FILTER = "&sp=EgJAAQ%253D%253D"


def _fetch_html(url: str, timeout: float = 5.0) -> str:
    """GET a YouTube page. The consent cookie skips the EU cookie wall."""
    import urllib.request

    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
        "Accept-Language": "es-ES,es;q=0.9",
        "Cookie": "SOCS=CAI; CONSENT=YES+",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def _start_file(target: str) -> None:
    import os

    os.startfile(target)  # type: ignore[attr-defined]  # Windows only


def load_user_commands(path: Path, section: str = "open") -> dict[str, str]:
    """A section of commands.json → {folded alias: target}:
        "open":  {"alias": "url or program path"}   ("abre <alias>")
        "music": {"alias": "url"}                   ("pon música <alias>")
    A missing or broken file just means no user commands."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        print(f"[FLUXUS commands] ignoring {path}: {exc}")
        return {}
    entries = data.get(section, {}) if isinstance(data, dict) else {}
    if not isinstance(entries, dict):
        return {}
    return {fold(k): v for k, v in entries.items()
            if isinstance(k, str) and not k.startswith("_") and isinstance(v, str) and v}


class Actions:
    def __init__(
        self,
        user_commands: Optional[dict[str, str]] = None,
        open_url: Optional[Callable[[str], object]] = None,
        start_file: Optional[Callable[[str], None]] = None,
        press_key: Optional[Callable[[int], None]] = None,
        fetch_html: Optional[Callable[[str], str]] = None,
    ) -> None:
        self.user_commands = user_commands or {}
        self.user_music: dict[str, str] = {}
        # Defaults are looked up at call time (not bound here), so they can be
        # replaced module-wide — tests never open a browser or press real keys.
        self._open_url = open_url or (lambda url: webbrowser.open(url))
        self._start_file = start_file or (lambda path: _start_file(path))
        self._press_key = press_key or (lambda vk: _press_media_key(vk))
        self._fetch_html = fetch_html or (lambda url: _fetch_html(url))

    def start_file(self, path: str) -> None:
        """Open a file/program with its default app (e.g. commands.json in the editor)."""
        self._start_file(path)

    def run(self, command: Command) -> Outcome:
        try:
            if command.kind == "open":
                return self._open(command.arg, command.raw)
            if command.kind == "search":
                return self._search(command.arg, command.where)
            if command.kind == "music":
                return self._music(command.arg, command.where == "genre")
            if command.kind == "media":
                vk, times = _MEDIA_KEYS[command.arg]
                for _ in range(times):
                    self._press_key(vk)
                return Outcome(True, _MEDIA_LABELS[command.arg])
        except Exception as exc:  # opening/starting can fail in many OS-specific ways
            print(f"[FLUXUS commands] {command}: {exc!r}")
            return Outcome(False, f"No se pudo: {command.spoken or command.arg}")
        heard = f": «{command.spoken}»" if command.spoken else ""
        return Outcome(False, f"Comando no reconocido{heard}", understood=False)

    def _open(self, target: str, raw: str = "") -> Outcome:
        name = target.strip()
        # As said first ("mi intranet"), then without the article ("intranet").
        alias = next((n for n in (raw.strip(), name) if n and n in self.user_commands), None)
        # User aliases win over built-in sites (e.g. "spotify" → the desktop app).
        if alias is not None:
            name = alias
            dest = self.user_commands[name]
            if dest.startswith(("http://", "https://")):
                self._open_url(dest)
            else:
                self._start_file(dest)
            return Outcome(True, f"⚡ Abriendo {name}")
        if name in SITES:
            self._open_url(SITES[name])
            return Outcome(True, f"⚡ Abriendo {name}")
        if name in APPS:
            self._start_file(APPS[name])
            return Outcome(True, f"⚡ Abriendo {name}")
        # A spoken domain: "el país punto com" → elpais.com (articles can be part of it).
        spoken_domain = raw or name
        compact = spoken_domain.replace(" punto ", ".").replace(" ", "") if " punto " in spoken_domain             else name.replace(" ", "")
        if _DOMAIN_RE.match(compact) and compact.split("/")[0].rsplit(".", 1)[-1] not in _FILE_EXTENSIONS:
            self._open_url(f"https://{compact}")
            return Outcome(True, f"⚡ Abriendo {compact}")
        return Outcome(False, f"No sé abrir «{name}» (añádelo a commands.json)", understood=False)

    def _music(self, query: str, genre: bool) -> Outcome:
        """Start the music playing, not just a search page:
        1. your favourite link from commands.json ("music");
        2. a curated live stream ("lofi" → Lofi Girl's live);
        3. a style ("pon música jazz") → the first 24/7 live stream for it;
        4. an artist/song → its first video as a YouTube mix (keeps playing);
        5. YouTube unreachable → the search page, as before."""
        alias = fold(query)
        if alias in self.user_music:
            self._open_url(self.user_music[alias])
            return Outcome(True, f"🎵 Poniendo {query}")
        if alias in MUSIC_CURATED:
            label, url = MUSIC_CURATED[alias]
            self._open_url(url)
            return Outcome(True, f"🎵 Poniendo {label}")
        terms = f"{query} music" if genre and "music" not in alias else query
        if genre:
            video = self._first_video(terms, live=True) or self._first_video(terms)
            if video:
                self._open_url(f"https://www.youtube.com/watch?v={video}")
                return Outcome(True, f"🎵 Poniendo música {query}")
        else:
            video = self._first_video(terms)
            if video:
                self._open_url(f"https://www.youtube.com/watch?v={video}&list=RD{video}")
                return Outcome(True, f"🎵 Poniendo {query}")
        self._open_url(SEARCH["youtube"].format(urllib.parse.quote_plus(terms)))
        return Outcome(True, f"🎵 Buscando en YouTube: {terms}")

    def _first_video(self, query: str, live: bool = False) -> Optional[str]:
        """ID of the first YouTube result for `query` (live streams only if `live`)."""
        url = SEARCH["youtube"].format(urllib.parse.quote_plus(query)) + (_LIVE_FILTER if live else "")
        try:
            html = self._fetch_html(url)
        except Exception as exc:  # offline, timeout, blocked…
            print(f"[FLUXUS commands] YouTube lookup failed: {exc!r}")
            return None
        match = _VIDEO_ID_RE.search(html or "")
        return match.group(1) if match else None

    def _search(self, query: str, where: str) -> Outcome:
        template = SEARCH.get(where, SEARCH[""])
        self._open_url(template.format(urllib.parse.quote_plus(query)))
        place = f" en {where.capitalize()}" if where else ""
        return Outcome(True, f"🔎 Buscando{place}: {query}")


# Written the first time the user picks "Editar mis comandos…": explains the format
# without placeholder aliases that would shadow built-in sites.
STARTER_FILE = """{
  "_info": "Tus comandos. 'open': di «abre <alias>» (una URL se abre en el navegador; una ruta, como programa o carpeta). 'music': di «pon música <alias>» para abrir ese enlace. Ejemplos en commands.example.json.",
  "open": {
    "_ejemplo": "C:/ruta/a/programa.exe"
  },
  "music": {
    "_ejemplo": "https://www.youtube.com/watch?v=..."
  }
}
"""


def catalog(user_open: dict[str, str], user_music: dict[str, str]) -> list[tuple[str, list[tuple[str, str]]]]:
    """Commands grouped for the ☰ menu: [(section, [(label, what to say)])]."""
    sections = [
        ("🌐 Webs", MENU_SITES),
        ("💻 Programas y carpetas", MENU_APPS),
        ("🎵 Música", MENU_MUSIC + [(f"★ {a}", f"pon musica {a}") for a in sorted(user_music)]),
        ("⏯ Multimedia", MENU_MEDIA),
    ]
    if user_open:
        sections.append(("⭐ Mis comandos", [(a, f"abre {a}") for a in sorted(user_open)]))
    return sections


def vocabulary_for_ai(user_open: dict[str, str], user_music: dict[str, str]) -> str:
    """The commands the AI may translate a free-form request into (one per line)."""
    sites = ", ".join(sorted({say.removeprefix("abre ") for _, say in MENU_SITES + MENU_APPS}
                             | set(user_open)))
    return "\n".join([
        f"abre <sitio o programa>   (disponibles: {sites})",
        "busca <consulta>   (en Google)",
        "busca en <youtube|wikipedia|amazon|github|maps|youtube music> <consulta>",
        "pon musica <estilo, artista o canción>"
        + (f"   (favoritos: {', '.join(sorted(user_music))})" if user_music else ""),
        "pausa | siguiente | anterior | sube el volumen | baja el volumen | silencio",
    ])
