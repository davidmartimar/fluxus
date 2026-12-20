"""
Central configuration for FLUXUS.
Override values via a .env file or environment variables.
"""

import os
import sys
from pathlib import Path

# Packaged build (PyInstaller): user files (.env) live next to FLUXUS.exe.
# Source checkout: project root.
FROZEN = getattr(sys, "frozen", False)
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent.parent
# Per-user writable data (logs, future persisted settings).
DATA_DIR = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "FLUXUS"

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover — dependency missing, fall back to OS env only
    print("[FLUXUS] python-dotenv not installed; .env file will be ignored.")
else:
    # Real environment variables take precedence over the file.
    load_dotenv(APP_DIR / ".env", override=False)

# --- STT ---
STT_ENGINE = os.getenv("FLUXUS_STT_ENGINE", "local")  # "local" | "api"
# Model size: tiny | base | small | medium | large-v3 | large-v3-turbo.
# Empty (default) = pick by device: large-v3-turbo on CUDA, small on CPU.
WHISPER_MODEL = os.getenv("FLUXUS_WHISPER_MODEL", "").strip()
WHISPER_MODEL_CUDA_DEFAULT = "large-v3-turbo"
WHISPER_MODEL_CPU_DEFAULT = "small"
# Device for local STT: "auto" tries CUDA first, then falls back to CPU.
# NVIDIA users: "cuda" | AMD/Intel GPU users: "cpu" (ROCm builds not bundled)
WHISPER_DEVICE = os.getenv("FLUXUS_WHISPER_DEVICE", "auto")  # "auto" | "cuda" | "cpu"
# Language hint for transcription. "auto" lets Whisper detect (slower, error-prone on short clips).
WHISPER_LANGUAGE = os.getenv("FLUXUS_LANGUAGE", "es")  # "es" | "en" | "auto"

# Style hint: Whisper imitates the punctuation/casing of this text. A well-punctuated
# sample sentence in the target language noticeably improves commas, accents and "¿?".
# Unset → built-in sample for the selected language; set to empty to disable.
_DEFAULT_PROMPTS = {
    "es": "Hola, ¿qué tal? Te escribo para confirmar la reunión del martes: revisaremos el informe, los próximos pasos y el presupuesto.",
    "en": "Hi, how are you? I'm writing to confirm Tuesday's meeting: we'll review the report, next steps and the budget.",
}
WHISPER_INITIAL_PROMPT = os.getenv(
    "FLUXUS_INITIAL_PROMPT", _DEFAULT_PROMPTS.get(WHISPER_LANGUAGE, "")
).strip()

# UI language: "es" | "en" | "" (= the saved choice, else Windows' display language).
UI_LANGUAGE = os.getenv("FLUXUS_UI_LANGUAGE", "").strip().lower()
# Unless set explicitly in .env, speech recognition and its style sample follow the
# UI language (apply_language below).
_LANGUAGE_EXPLICIT = "FLUXUS_LANGUAGE" in os.environ
_PROMPT_EXPLICIT = "FLUXUS_INITIAL_PROMPT" in os.environ


def set_dictation_language(choice: str, ui_language: str) -> None:
    """Dictation language from the ⚙ window: "es" | "en" | "auto", or "" to follow the
    UI language. The style sample follows it unless FLUXUS_INITIAL_PROMPT is set."""
    global _LANGUAGE_EXPLICIT, WHISPER_LANGUAGE
    _LANGUAGE_EXPLICIT = bool(choice)
    if choice:
        WHISPER_LANGUAGE = choice
    apply_language(ui_language)      # also the style sample ("auto" → none)


def apply_language(code: str) -> None:
    """Make Whisper's language and punctuation sample follow the UI language."""
    global WHISPER_LANGUAGE, WHISPER_INITIAL_PROMPT
    if code not in _DEFAULT_PROMPTS:
        return
    if not _LANGUAGE_EXPLICIT:
        WHISPER_LANGUAGE = code
    if not _PROMPT_EXPLICIT:
        WHISPER_INITIAL_PROMPT = _DEFAULT_PROMPTS.get(WHISPER_LANGUAGE, "")
# Comma-separated words Whisper should favour (names, jargon): "FLUXUS, Kubernetes, Marcasombra"
WHISPER_HOTWORDS = os.getenv("FLUXUS_HOTWORDS", "").strip()

# Voice-activity filter (drops silence → avoids hallucinated text on quiet clips).
# Lower threshold = keeps softer speech; more padding = doesn't clip word starts/ends.
VAD_THRESHOLD = float(os.getenv("FLUXUS_VAD_THRESHOLD", "0.35"))
VAD_SPEECH_PAD_MS = int(os.getenv("FLUXUS_VAD_SPEECH_PAD_MS", "600"))
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# --- Updates ---
# On start, ask GitHub (one request) whether a newer FLUXUS was released, and say so.
# Nothing is downloaded or installed automatically.
UPDATE_CHECK = os.getenv("FLUXUS_UPDATE_CHECK", "true").lower() == "true"
UPDATE_CHECK_DELAY_SECONDS = 15.0   # after start-up, so it doesn't compete with the model load

# --- Voice commands ---
# A dictation that *starts* with one of these words is run as a command
# ("Comando, abre YouTube") instead of being pasted. Comma-separated.
COMMANDS_ENABLED = os.getenv("FLUXUS_COMMANDS_ENABLED", "true").lower() == "true"
COMMAND_TRIGGERS = tuple(
    t.strip() for t in os.getenv("FLUXUS_COMMAND_TRIGGERS", "comando,comandos,command,commands").split(",") if t.strip()
) or ("comando",)

# --- Text polishing ---
# Basic cleanup (filler sounds like "eh"/"mmm", stuttered words) always runs: free,
# instant, no AI. On top of that, optional AI polishing through any server that
# speaks the OpenAI chat API: local (Ollama, LM Studio, llama.cpp, Jan…) or cloud.

# Initial state of the "Pulir" switch in the title bar (AI polishing on/off).
LLM_ENABLED = os.getenv("FLUXUS_LLM_ENABLED", "true").lower() == "true"
# Initial cleanup level (toggle next to the 🧠 row):
#   suave   — only fillers that never mean anything; keeps your words and tone
#   a fondo — also spoken detours ("quiero decir", "¿cómo te lo digo?") and self-corrections
POLISH_LEVEL = os.getenv("FLUXUS_POLISH_LEVEL", "suave").strip().lower()
if POLISH_LEVEL not in ("suave", "a fondo"):
    POLISH_LEVEL = "suave"
# Empty = auto-detect a local server on the usual ports (LLM_LOCAL_CANDIDATES).
# Cloud example: https://api.openai.com/v1 (then set FLUXUS_LLM_API_KEY).
LLM_BASE_URL = os.getenv("FLUXUS_LLM_BASE_URL", "").strip().rstrip("/")
# Empty = first chat model the server offers (cloud OpenAI: gpt-4o-mini).
LLM_MODEL = os.getenv("FLUXUS_LLM_MODEL", "").strip()
LLM_API_KEY = os.getenv("FLUXUS_LLM_API_KEY", "").strip() or OPENAI_API_KEY
LLM_API_KEY_ENV = LLM_API_KEY                       # .env's, before ⚙ picks a saved one
LLM_API_KEY_EXPLICIT = bool(os.getenv("FLUXUS_LLM_API_KEY", "").strip())
# Where AI polishing runs: local (auto-detect) | openai | anthropic | gemini | custom
# (custom = LLM_BASE_URL). Normally chosen in ⚙ Settings, where the API key is stored
# encrypted (src/secret_store.py) instead of in .env.
LLM_PROVIDER = os.getenv("FLUXUS_LLM_PROVIDER", "").strip().lower() or (
    "custom" if LLM_BASE_URL else "local")
if LLM_PROVIDER not in ("local", "openai", "anthropic", "gemini", "custom"):
    LLM_PROVIDER = "local"
# Give up on the AI (and paste the basic-cleaned text) after this long.
try:
    LLM_TIMEOUT_SECONDS = max(1.0, float(os.getenv("FLUXUS_LLM_TIMEOUT_SECONDS", "10")))
except ValueError:
    LLM_TIMEOUT_SECONDS = 10.0
# (name, base URL) of local servers probed when LLM_BASE_URL is empty, in order.
LLM_LOCAL_CANDIDATES = [
    ("Ollama", "http://127.0.0.1:11434/v1"),
    ("LM Studio", "http://127.0.0.1:1234/v1"),
    ("llama.cpp", "http://127.0.0.1:8080/v1"),
    ("Jan", "http://127.0.0.1:1337/v1"),
]

# --- Audio ---
AUDIO_SAMPLE_RATE = 16000  # Hz — optimal for Whisper
AUDIO_CHANNELS = 1
# Recording stops by itself (and is transcribed) after this many seconds, in case
# you forget to stop it. 0 = no limit.
try:
    MAX_RECORDING_SECONDS = max(0, int(os.getenv("FLUXUS_MAX_RECORDING_SECONDS", "120")))
except ValueError:
    MAX_RECORDING_SECONDS = 120
# The record button counts down during the last seconds before the limit.
RECORDING_WARN_SECONDS = 10
# Give up (and tell the user) if the mic hasn't opened after this long. Opening can
# hang indefinitely when the Windows Audio service is stopped.
MIC_OPEN_TIMEOUT_SECONDS = 5.0

# --- UI ---
HOTKEY = os.getenv("FLUXUS_HOTKEY", "ctrl+shift+space")
# Push-to-talk: holding the hotkey, the record button or Space (while FLUXUS has
# focus) longer than this records until released. A shorter press toggles as usual.
try:
    HOLD_SECONDS = max(0.1, float(os.getenv("FLUXUS_HOLD_SECONDS", "0.4")))
except ValueError:
    HOLD_SECONDS = 0.4
_HOLD_POLL_MS = 30  # how often a held hotkey is checked for release
# After transcribing, paste into the window you were in (text is always copied too).
# Initial state of the "Pegar" switch in the title bar.
AUTO_PASTE = os.getenv("FLUXUS_AUTO_PASTE", "true").lower() == "true"
WINDOW_OPACITY = 0.92
