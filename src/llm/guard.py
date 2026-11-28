"""
Fidelity guard: decides whether the AI's output is still *your* dictation.

The main risk of AI polishing is the model doing something else than cleaning:
answering a question you dictated (e.g. while dictating to a chatbot), following an
instruction inside the text, refusing ("Lo siento, no puedo…"), or embellishing.
Anything that doesn't look like a cleaned version of the input is rejected, and the
caller pastes the basic-cleaned text instead.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

# Typical refusal / meta openings, in Spanish and English.
_REFUSALS = (
    "lo siento", "no puedo", "como modelo de lenguaje", "como ia", "no me es posible",
    "i'm sorry", "i am sorry", "i can't", "i cannot", "as an ai", "as a language model",
)
_WORD = re.compile(r"\w+", re.UNICODE)


def _fold(s: str) -> str:
    """lowercase + strip accents, so "esta"/"está" corrections count as the same word."""
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _words(s: str) -> list[str]:
    return _WORD.findall(_fold(s))


# Discourse markers / filler words: removing them is the whole point, so they don't
# count as "content" the AI must keep (accent-folded, as compared below).
_FILLER_WORDS = {
    "bueno", "pues", "mira", "oye", "vale", "quiero", "decir", "digo", "cuento",
    "verdad", "perdon", "plan", "osea", "entonces", "nada", "vamos", "sabes",
    "basicamente", "literalmente", "tipo", "rollo", "diria", "dicho",
}

# "A fondo" removes whole spoken detours, so it may legitimately cut more.
_MIN_LENGTH_RATIO = {"suave": 0.45, "a fondo": 0.30}
_MIN_CONTENT_KEPT = {"suave": 0.70, "a fondo": 0.65}


def check(original: str, candidate: str, level: str = "suave") -> Optional[str]:
    """None if `candidate` is acceptable, otherwise a short reason (Spanish, for the UI)."""
    min_ratio = _MIN_LENGTH_RATIO.get(level, _MIN_LENGTH_RATIO["suave"])
    min_kept = _MIN_CONTENT_KEPT.get(level, _MIN_CONTENT_KEPT["suave"])
    cand = candidate.strip()
    if not cand:
        return "respuesta vacía"

    folded_orig, folded_cand = _fold(original), _fold(cand)
    for marker in _REFUSALS:
        if marker in folded_cand and marker not in folded_orig:
            return "la IA no quiso procesarlo"

    n_orig, n_cand = len(original.strip()), len(cand)
    # Cleaning hardly ever lengthens a dictation (only accents/punctuation do).
    if n_cand > n_orig * 1.15 + 20:
        return "la IA añadió contenido"
    if n_cand < n_orig * min_ratio - 10:
        return "la IA recortó demasiado"

    orig_words, cand_words = _words(original), _words(cand)
    orig_set = set(orig_words)
    # New words: corrections and punctuation are fine, new content isn't.
    new = [w for w in cand_words if w not in orig_set]
    if len(new) > max(3, 0.15 * len(cand_words)):
        return "respuesta demasiado distinta"
    # Content kept: longer words of the dictation should survive the cleanup.
    content = [w for w in set(orig_words) if len(w) >= 5 and w not in _FILLER_WORDS]
    if content:
        cand_set = set(cand_words)
        kept = sum(1 for w in content if w in cand_set)
        if kept < min_kept * len(content):
            return "la IA cambió el contenido"
    return None
