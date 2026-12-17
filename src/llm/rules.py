"""
Rule-based cleanup: free, instant and always on (no AI involved).

Deliberately conservative — a rule that's wrong mangles correct text, so only
things that are never meaningful are removed:
  - hesitation sounds: "eh", "ehm", "em", "mmm", "hmm", "um", "uh", "ahm"…
    (plus the comma / ellipsis Whisper puts after them);
  - stuttered words: "que que" → "que", "el el" → "el".
Not touched: words that are fillers only in some contexts ("este", "o sea",
"bueno", "pues"), emphatic doubles ("no no", "muy muy", "sí sí") and comma-separated
repeats ("súper, súper") — those are left to the optional AI polishing.
"""

from __future__ import annotations

import re

# Whole-word hesitation sounds, any length of the repeated letters.
_HESITATION = r"(?:e+h+m*|e+m+|m{2,}|h+m+|u+m+|u+h+|a+h+m+)"
# Not when it's a question/exclamation of its own ("¿Eh?", "¡Ehh!"): that's meaning.
_FILLER_RE = re.compile(
    rf"(?<![\w¿¡-]){_HESITATION}(?![\w-])(?!\s*[?!])\s*(?:,|\.\.\.|…)?",
    re.IGNORECASE,
)

_MARK = "\x00"  # placeholder for a removed filler while fixing capitalisation

# The same word twice in a row (no punctuation in between).
_STUTTER_RE = re.compile(r"\b(\w+)(?:\s+\1\b)+", re.IGNORECASE)
# Doubles that are usually intentional: emphasis in Spanish, grammar in English
# ("I know that that works", "she had had enough", "what it is is…").
_EMPHATIC = {"no", "sí", "si", "ya", "muy", "más", "bien", "nada", "ay", "ja",
             "that", "had", "is", "very", "so"}


def clean(text: str) -> str:
    """Remove hesitation sounds and stutters, then tidy spaces/punctuation."""
    if not text:
        return text
    # Mark removals, so capitalisation is only fixed where a filler opened a sentence
    # ("Eh, vale" → "Vale", "Vale. eh, mira" → "Vale. Mira") and nowhere else.
    out = _FILLER_RE.sub(f" {_MARK} ", text)
    out = re.sub(
        rf"(^|[.!?]\s*)(?:{_MARK}\s*)+([a-záéíóúñ])",
        lambda m: m.group(1) + m.group(2).upper(),
        out.strip(),
        flags=re.IGNORECASE,
    )
    out = out.replace(_MARK, " ")
    out = _STUTTER_RE.sub(_collapse, out)
    return _tidy(out)


def _collapse(match: re.Match) -> str:
    word = match.group(1)
    return match.group(0) if word.lower() in _EMPHATIC else word


def _tidy(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([,.;:!?…])", r"\1", s)        # no space before punctuation
    s = re.sub(r",\s*,+", ",", s)                    # ", ," left by a removal
    s = re.sub(r",\s*([.!?])", r"\1", s)             # "dije, ." → "dije."
    s = re.sub(r"(?<!\.)\.\s*\.(?!\.)", ".", s)      # "té. ." / "té.." → "té." (keeps "...")
    s = re.sub(r"([¿¡])\s+", r"\1", s)               # "¿ vienes" → "¿vienes"
    s = re.sub(r"^[,;:.…\s]+", "", s)                # leading punctuation
    return s
