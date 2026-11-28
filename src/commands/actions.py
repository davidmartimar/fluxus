"""
What each voice command does.

Only three kinds of side effects exist, all injectable for tests:
  - open a URL in the default browser (fixed sites, domains, search templates);
  - start a program/file the user listed in commands.json (os.startfile);
  - press a media key (play/pause, next, volume…).
Nothing from the dictation is ever passed to a shell: an "open" target must be a
built-in site, a plain domain name, or an entry the user wrote in commands.json.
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
    "outlook": "https://outlook.live.com",
    "traductor": "https://translate.google.com",
}

SEARCH = {
    "": "https://www.google.com/search?q={}",
    "google": "https://www.google.com/search?q={}",
    "youtube": "https://www.youtube.com/results?search_query={}",
    "wikipedia": "https://es.wikipedia.org/w/index.php?search={}",
    "amazon": "https://www.amazon.es/s?k={}",
    "github": "https://github.com/search?q={}",
    "maps": "https://www.google.com/maps/search/{}",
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


def _press_media_key(vk: int) -> None:
    if sys.platform != "win32":
        raise OSError("media keys are only supported on Windows")
    import ctypes

    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, 0x1, 0)        # KEYEVENTF_EXTENDEDKEY, key down
    user32.keybd_event(vk, 0, 0x1 | 0x2, 0)  # … key up


def _start_file(target: str) -> None:
    import os

    os.startfile(target)  # type: ignore[attr-defined]  # Windows only


def load_user_commands(path: Path) -> dict[str, str]:
    """{"open": {"alias": "url or program path"}} from commands.json → {folded alias: target}.
    A missing or broken file just means no user commands."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        print(f"[FLUXUS commands] ignoring {path}: {exc}")
        return {}
    entries = data.get("open", {}) if isinstance(data, dict) else {}
    if not isinstance(entries, dict):
        return {}
    return {fold(k): v for k, v in entries.items() if isinstance(k, str) and isinstance(v, str) and v}


class Actions:
    def __init__(
        self,
        user_commands: Optional[dict[str, str]] = None,
        open_url: Optional[Callable[[str], object]] = None,
        start_file: Optional[Callable[[str], None]] = None,
        press_key: Optional[Callable[[int], None]] = None,
    ) -> None:
        self.user_commands = user_commands or {}
        # Defaults are looked up at call time (not bound here), so they can be
        # replaced module-wide — tests never open a browser or press real keys.
        self._open_url = open_url or (lambda url: webbrowser.open(url))
        self._start_file = start_file or (lambda path: _start_file(path))
        self._press_key = press_key or (lambda vk: _press_media_key(vk))

    def run(self, command: Command) -> Outcome:
        try:
            if command.kind == "open":
                return self._open(command.arg, command.raw)
            if command.kind == "search":
                return self._search(command.arg, command.where)
            if command.kind == "media":
                vk, times = _MEDIA_KEYS[command.arg]
                for _ in range(times):
                    self._press_key(vk)
                return Outcome(True, _MEDIA_LABELS[command.arg])
        except Exception as exc:  # opening/starting can fail in many OS-specific ways
            print(f"[FLUXUS commands] {command}: {exc!r}")
            return Outcome(False, f"No se pudo: {command.spoken or command.arg}")
        heard = f": «{command.spoken}»" if command.spoken else ""
        return Outcome(False, f"Comando no reconocido{heard}")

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
        # A spoken domain: "el país punto com" → elpais.com (articles can be part of it).
        spoken_domain = raw or name
        compact = spoken_domain.replace(" punto ", ".").replace(" ", "") if " punto " in spoken_domain             else name.replace(" ", "")
        if _DOMAIN_RE.match(compact) and compact.split("/")[0].rsplit(".", 1)[-1] not in _FILE_EXTENSIONS:
            self._open_url(f"https://{compact}")
            return Outcome(True, f"⚡ Abriendo {compact}")
        return Outcome(False, f"No sé abrir «{name}» (añádelo a commands.json)")

    def _search(self, query: str, where: str) -> Outcome:
        template = SEARCH.get(where, SEARCH[""])
        self._open_url(template.format(urllib.parse.quote_plus(query)))
        place = f" en {where.capitalize()}" if where else ""
        return Outcome(True, f"🔎 Buscando{place}: {query}")
