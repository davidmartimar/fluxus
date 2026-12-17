"""
Voice-command parsing: turns "Comando, abre YouTube." into Command("open", "youtube").

A dictation is a command only if it *starts* with a trigger word ("comando" by
default). Everything else is ordinary dictation and goes to cleanup + paste.

Parsing is pure (no side effects) so it can be tested exhaustively; actions.py
decides what each command does. Dictated text is never executed: commands can only
open a URL built from a fixed template or an entry the user wrote in commands.json.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

# Commands are understood in Spanish AND English, whatever the UI language.

# Media actions and the phrases that trigger them (accent-folded, lowercase).
_MEDIA = {
    "play_pause": ("pausa", "pausar", "para la musica", "reanuda", "reanudar", "continua",
                   "play", "reproduce", "dale al play", "pon la musica", "pon musica",
                   "quita la pausa",
                   "pause", "pause the music", "resume", "unpause", "continue", "play music",
                   "play the music", "play some music", "stop the music"),
    "next": ("siguiente", "siguiente cancion", "pasa de cancion", "salta", "next",
             "next song", "next track", "skip", "skip song", "skip this song"),
    "previous": ("anterior", "cancion anterior", "vuelve a la anterior", "previous",
                 "previous song", "previous track", "last song", "go back"),
    "volume_up": ("sube volumen", "sube el volumen", "mas volumen", "subir volumen", "volumen arriba",
                  "volume up", "turn it up", "turn up the volume", "turn the volume up", "louder"),
    "volume_down": ("baja volumen", "baja el volumen", "menos volumen", "bajar volumen",
                    "volumen abajo",
                    "volume down", "turn it down", "turn down the volume", "turn the volume down",
                    "quieter"),
    "mute": ("silencio", "silencia", "mutea", "mute", "quita el sonido", "pon el sonido",
             "activa el sonido",
             "unmute", "silence", "mute the sound"),
}

_OPEN_VERBS = ("abre", "abreme", "abrir", "ve a", "vete a", "entra en", "lanza", "inicia",
               "open", "open up", "launch", "start", "go to", "take me to")
_SEARCH_VERBS = ("busca", "buscame", "buscar", "googlea",
                 "search", "search for", "look up", "look for", "google", "find")
_MUSIC_VERBS = ("pon", "ponme", "reproduce", "reproduceme", "toca", "escucha", "quiero escuchar",
                "quiero oir", "me apetece escuchar",
                "play", "play me", "put on", "listen to", "i want to listen to")
# What people say between the verb and the music itself.
_MUSIC_FILLERS = ("un poco de musica", "algo de musica", "musica de", "musica", "canciones de",
                  "la cancion", "una cancion de", "algo de", "un poco de", "a",
                  "some music by", "some music", "music by", "music", "songs by", "the song", "some")
_POLITE = ("por favor", "oye", "eh", "venga", "vale",
           "please", "hey", "ok", "okay", "can you", "could you")
# Sites you can search in; "internet" means a plain web search.
_SEARCH_SITES = ("youtube music", "youtube", "google maps", "google", "internet", "wikipedia",
                 "amazon", "github", "maps")
_SITE_ALT = "|".join(_SEARCH_SITES)


@dataclass(frozen=True)
class Command:
    kind: str           # "open" | "search" | "music" | "media" | "unknown"
    arg: str = ""       # open: target (folded) · search/music: query · media: action
    where: str = ""     # search: site ("" = web) · music: "genre" if "música …" was said
    spoken: str = ""    # what followed the trigger word, as dictated (for messages)
    raw: str = ""       # open: target before dropping articles ("el pais punto com")


def fold(text: str) -> str:
    """lowercase, no accents, punctuation → spaces, single spaces."""
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = re.sub(r"[^\w\s.:/-]", " ", text)          # keep "github.com", "localhost:8080"
    text = re.sub(r"(?<!\w)[.:]+|[.:]+(?!\w)", " ", text)  # but drop sentence dots
    return re.sub(r"\s+", " ", text).strip()


def _strip_prefix(folded: str, words: tuple[str, ...]) -> Optional[str]:
    for word in sorted(words, key=len, reverse=True):
        if folded == word:
            return ""
        if folded.startswith(word + " "):
            return folded[len(word) + 1:]
    return None


def _original_tail(original: str, n_folded_words_dropped: int) -> str:
    """The original text minus its first N words (keeps case/accents for queries)."""
    words = re.findall(r"\S+", original)
    tail = " ".join(words[n_folded_words_dropped:])
    return tail.strip(" .,;:!?¡¿\"'«»")


def parse(
    text: str,
    triggers: tuple[str, ...] = ("comando",),
    require_trigger: bool = True,
) -> Optional[Command]:
    """Command if `text` starts with a trigger word, else None (ordinary dictation).
    With require_trigger=False (command mode) every non-empty text is a command and a
    leading trigger word, if said anyway, is ignored."""
    folded = fold(text)
    rest = _strip_prefix(folded, tuple(fold(t) for t in triggers))
    if rest is None:
        if require_trigger or not folded:
            return None
        rest = folded
    n_trigger = len(folded.split()) - len(rest.split()) if rest else len(folded.split())
    spoken = _original_tail(text, n_trigger)
    # Polite / filler words people say before the verb.
    rest = _strip_prefix(rest, _POLITE) or rest
    if rest.endswith(" please"):
        rest = rest[: -len(" please")]

    for action, phrases in _MEDIA.items():
        if rest in phrases or any(rest == p + " por favor" for p in phrases):
            return Command("media", action, spoken=spoken)

    after = _strip_prefix(rest, _SEARCH_VERBS)
    if after is not None:
        where, n_tail = "", 0
        # "busca en YouTube gatos" / "search YouTube for cats" / "search on YouTube cats"
        m = re.match(rf"(?:(?:en|por|on|in) )?({_SITE_ALT}) (?:for )?(.+)", after)
        # "busca gatos en YouTube" / "search cats on YouTube"
        m_end = re.match(rf"(.+?) (?:en|por|on|in) ({_SITE_ALT})$", after)
        if m:                                      # "busca en YouTube gatos"
            where, after = m.group(1), m.group(2)
        elif m_end:                                # "busca gatos en YouTube"
            where, n_tail = m_end.group(2), len(m_end.group(2).split()) + 1
            after = m_end.group(1)
        where = {"google maps": "maps", "internet": ""}.get(where, where)
        n_prefix = len(fold(spoken).split()) - len(after.split()) - n_tail
        query = _drop_last_words(_drop_words(spoken, n_prefix), n_tail)
        if query:
            return Command("search", query, where=where, spoken=spoken)
        return Command("unknown", spoken=spoken)

    after = _strip_prefix(rest, _MUSIC_VERBS)
    if after is not None:
        genre = bool(re.match(r"(un poco de |algo de |some )|musica\b|music\b", after))
        after = _strip_prefix(after, _MUSIC_FILLERS) or after
        n_tail = 0
        if after.endswith(" music") and len(after.split()) > 1:   # "lofi music" → lofi
            genre, n_tail = True, 1
            after = after[: -len(" music")]
        if after:
            n_prefix = len(fold(spoken).split()) - len(after.split()) - n_tail
            query = _drop_last_words(_drop_words(spoken, n_prefix), n_tail)
            if query:
                return Command("music", query, where="genre" if genre else "", spoken=spoken)

    after = _strip_prefix(rest, _OPEN_VERBS)
    if after is not None:
        target = re.sub(r"^(el|la|los|las|mi|un|una|the|my|a|an) ", "", after).strip()
        if target:
            return Command("open", target, spoken=spoken, raw=after.strip())

    return Command("unknown", spoken=spoken)


def _drop_last_words(text: str, n: int) -> str:
    """`text` minus its last `n` words ("gatos en YouTube", 2 → "gatos")."""
    if n <= 0:
        return text
    tokens = re.findall(r"\S+", text)
    return " ".join(tokens[:-n]).strip(" .,;:!?¡¿\"'«»") if len(tokens) > n else ""


def _drop_words(original: str, n: int) -> str:
    """`original` minus its first `n` words, keeping accents, case and symbols in the
    rest ("busca en YouTube lo-fi & jazz", n=3 → "lo-fi & jazz"). Tokens that are only
    punctuation don't count as words."""
    tokens = re.findall(r"\S+", original)
    seen = 0
    for i, tok in enumerate(tokens):
        if seen == n:
            return " ".join(tokens[i:]).strip(" .,;:!?¡¿\"'«»")
        if fold(tok):
            seen += 1
    return ""
