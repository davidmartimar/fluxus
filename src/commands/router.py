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

# Media actions and the phrases that trigger them (accent-folded, lowercase).
_MEDIA = {
    "play_pause": ("pausa", "pausar", "para la musica", "reanuda", "reanudar", "continua",
                   "play", "reproduce", "dale al play", "pon la musica", "quita la pausa"),
    "next": ("siguiente", "siguiente cancion", "pasa de cancion", "salta", "next"),
    "previous": ("anterior", "cancion anterior", "vuelve a la anterior", "previous"),
    "volume_up": ("sube volumen", "sube el volumen", "mas volumen", "subir volumen", "volumen arriba"),
    "volume_down": ("baja volumen", "baja el volumen", "menos volumen", "bajar volumen",
                    "volumen abajo"),
    "mute": ("silencio", "silencia", "mutea", "mute", "quita el sonido", "pon el sonido",
             "activa el sonido"),
}

_OPEN_VERBS = ("abre", "abreme", "abrir", "ve a", "vete a", "entra en", "lanza", "inicia")
_SEARCH_VERBS = ("busca", "buscame", "buscar", "googlea", "search")


@dataclass(frozen=True)
class Command:
    kind: str           # "open" | "search" | "media" | "unknown"
    arg: str = ""       # open: target name (folded) · search: query · media: action
    where: str = ""     # search: site to search in ("" = web search)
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
    rest = _strip_prefix(rest, ("por favor", "oye", "eh", "venga", "vale")) or rest

    for action, phrases in _MEDIA.items():
        if rest in phrases or any(rest == p + " por favor" for p in phrases):
            return Command("media", action, spoken=spoken)

    after = _strip_prefix(rest, _SEARCH_VERBS)
    if after is not None:
        where = ""
        m = re.match(r"(?:en|por) (youtube|google|wikipedia|amazon|github|maps|google maps) (.+)", after)
        if m:
            where, after = m.group(1).replace("google maps", "maps"), m.group(2)
        n_prefix = len(fold(spoken).split()) - len(after.split())
        query = _drop_words(spoken, n_prefix)
        if query:
            return Command("search", query, where=where, spoken=spoken)
        return Command("unknown", spoken=spoken)

    after = _strip_prefix(rest, _OPEN_VERBS)
    if after is not None:
        target = re.sub(r"^(el|la|los|las|mi|un|una) ", "", after).strip()
        if target:
            return Command("open", target, spoken=spoken, raw=after.strip())

    return Command("unknown", spoken=spoken)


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
