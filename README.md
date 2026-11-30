# フ FLUXUS

[![Tests](https://github.com/davidmartimar/fluxus/actions/workflows/tests.yml/badge.svg)](https://github.com/davidmartimar/fluxus/actions/workflows/tests.yml)

A privacy-oriented, minimalist desktop widget for voice-to-text transcription with optional AI refinement.

Press a hotkey → speak → text is transcribed and copied to your clipboard, ready to paste anywhere.

---

## Features

- **Floating widget** — borderless, always-on-top window that stays out of the way
- **Compact mode** — click **—** in the title bar to shrink FLUXUS to a single round record button. Click to record/stop, drag to move, **right-click** for a small menu: switch between ⚡ command mode and dictation, run any command (☰), or expand back to the full view. The colour shows the state: red = ready, dark red ■ = recording, grey ••• = processing, green ✓ = done, amber ! = error
- **Remembers your choices** — microphone, CPU/GPU, *Pegar* switch, compact mode and window positions are restored on the next launch
- **Recording feedback** — a level meter (bar, or a ring around the compact button) shows the mic is picking you up, and the record button shows the elapsed time. Recording stops and is transcribed automatically after 2 minutes (configurable), with a countdown during the last 10 seconds
- **Global hotkey** — trigger recording from any application (`Ctrl+Shift+Space` by default)
- **Push-to-talk** — tap the hotkey, the record button or Space (while FLUXUS has focus) to start/stop; **hold** any of them to record only while held
- **Local STT** — transcription via [faster-whisper](https://github.com/SYSTRAN/faster-whisper); runs on NVIDIA (CUDA), or CPU on any machine
- **API fallback** — OpenAI Whisper API when local inference is not desired
- **Text polishing** — a free, offline basic cleanup always removes hesitation sounds ("eh", "mmm") and stuttered words. With the *Pulir* switch on, an AI also removes fillers and fixes punctuation, using **any OpenAI-compatible server**: local and free (Ollama, LM Studio, llama.cpp, Jan… detected automatically, pick the model in the 🧠 row) or a paid API. If the AI is slow, fails, or answers instead of cleaning, your basic-cleaned text is pasted instead. Two levels, toggled next to the 🧠 row: **Suave** (only fillers that never mean anything) and **A fondo** (also spoken detours like "quiero decir" or "¿cómo te lo digo?", and self-corrections), always keeping your own words
- **Voice commands** — start a dictation with "Comando" and FLUXUS acts instead of pasting: "Comando, abre YouTube", "Comando, busca recetas de paella", "Comando, busca en YouTube…", "Comando, pausa / siguiente / sube el volumen". Or switch on **⚡ command mode** (button left of *Grabar*) and just say "abre YouTube" — every dictation is an order. Add your own programs and sites in `commands.json`
- **Auto-clipboard & auto-paste** — result is copied automatically and, with the *Pegar* switch on, pasted straight into the window you were working in
- **Portable** — distributed as a self-contained folder with `FLUXUS.exe` (PyInstaller); no Python needed

---

## Requirements

- Python 3.14+
- Windows 10/11 (primary target)
- GPU acceleration is optional — the app runs on CPU on any machine

---

## Setup

```bash
# 1. Clone the repository
git clone https://github.com/<your-org>/fluxus.git
cd fluxus

# 2. Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure (optional)
copy .env.example .env
# Edit .env with your API keys and preferences

# 5. Run
python main.py
```

---

## Running the tests

```bash
pip install -r requirements-dev.txt
python -m pytest                 # full suite, ~20 s (briefly opens test windows)
python -m pytest -m "not gui"    # unit tests only
```

Tests never touch your real clipboard, global hotkeys or saved preferences, and never send real keystrokes.

## Building the .exe

```bash
pip install -r requirements-dev.txt
python packaging\build.py          # → dist\FLUXUS\FLUXUS.exe
python packaging\build.py --zip    # also creates dist\FLUXUS-<date>.zip to share
```

Distribute the whole `dist\FLUXUS` folder (or the zip). Notes:

- **Config**: copy `.env.example` (next to `FLUXUS.exe`) to `.env` in that same folder.
- **Models** are not bundled: the first launch downloads the Whisper model (~480 MB `small` on CPU, ~1.6 GB `large-v3-turbo` on GPU) to `%USERPROFILE%\.cache\huggingface`.
- **GPU**: needs the CUDA 12 runtime + cuDNN 9 on `PATH`, same as from source; otherwise *Auto* uses the CPU.
- **Logs**: the windowed build writes to `%LOCALAPPDATA%\FLUXUS\fluxus.log`.
- Only one FLUXUS runs at a time (a second launch shows a notice and exits).

## Configuration

All settings are driven by environment variables. Copy `.env.example` to `.env` and adjust.

Choices you make in the widget (microphone, CPU/GPU, *Pegar*, compact mode, window positions) are saved to `%LOCALAPPDATA%\FLUXUS\prefs.json` and take precedence over the `.env` defaults. Delete that file to go back to the defaults.

| Variable | Default | Description |
|---|---|---|
| `FLUXUS_STT_ENGINE` | `local` | `local` (faster-whisper) or `api` (OpenAI Whisper) |
| `FLUXUS_WHISPER_MODEL` | *(by device)* | `tiny` · `base` · `small` · `medium` · `large-v3` · `large-v3-turbo`. Unset: `large-v3-turbo` on CUDA, `small` on CPU |
| `FLUXUS_LANGUAGE` | `es` | `es` · `en` · `auto` |
| `FLUXUS_HOTWORDS` | — | Comma-separated names/jargon Whisper should favour |
| `FLUXUS_INITIAL_PROMPT` | *(per language)* | Punctuated sample text Whisper imitates; empty disables |
| `FLUXUS_VAD_THRESHOLD` | `0.35` | Silence filter sensitivity (lower keeps softer speech) |
| `FLUXUS_VAD_SPEECH_PAD_MS` | `600` | Padding kept around speech so word starts aren't clipped |
| `FLUXUS_WHISPER_DEVICE` | `auto` | `auto` (CUDA if available, else CPU) · `cuda` · `cpu` |
| `FLUXUS_LLM_ENABLED` | `true` | Initial state of the *Pulir* switch (AI polishing) |
| `FLUXUS_COMMANDS_ENABLED` | `true` | Voice commands on/off |
| `FLUXUS_COMMAND_TRIGGERS` | `comando,comandos` | Words that, at the start of a dictation, make it a command |
| `FLUXUS_POLISH_LEVEL` | `suave` | Initial cleanup level: `suave` or `a fondo` (toggle next to the 🧠 row) |
| `FLUXUS_LLM_BASE_URL` | *(auto)* | OpenAI-compatible server. Empty = auto-detect a local one (Ollama `:11434`, LM Studio `:1234`, llama.cpp `:8080`, Jan `:1337`). E.g. `https://api.openai.com/v1` |
| `FLUXUS_LLM_MODEL` | *(auto)* | Model to use. Empty = the one picked in the 🧠 row, else the server's first model (`gpt-4o-mini` on OpenAI) |
| `FLUXUS_LLM_API_KEY` | — | Key for a paid API (falls back to `OPENAI_API_KEY`) |
| `FLUXUS_LLM_TIMEOUT_SECONDS` | `10` | Paste the basic-cleaned text if the AI takes longer |
| `FLUXUS_HOTKEY` | `ctrl+shift+space` | Global hotkey: tap to toggle recording, hold to talk |
| `FLUXUS_HOLD_SECONDS` | `0.4` | Holding the hotkey / record button / Space longer than this records until release |
| `FLUXUS_AUTO_PASTE` | `true` | Initial state of the *Pegar* switch: paste the transcript into the previous window (it is always copied too) |
| `FLUXUS_MAX_RECORDING_SECONDS` | `120` | Recording stops and is transcribed automatically after this many seconds (countdown in the last 10 s). `0` = no limit |
| `OPENAI_API_KEY` | — | Required for the `api` STT engine |

### GPU support

| Hardware | Setting | Notes |
|---|---|---|
| NVIDIA (CUDA) | `FLUXUS_WHISPER_DEVICE=cuda` | Best performance |
| Any GPU / no GPU | `FLUXUS_WHISPER_DEVICE=cpu` | Works on all machines |
| Auto-detect | `FLUXUS_WHISPER_DEVICE=auto` | Default — tries CUDA, falls back to CPU |

---

## Voice commands

Start the dictation with **"Comando"** (configurable). It is run, never pasted; anything else is dictation as usual.

**⚡ Command mode**: the ⚡ button left of *Grabar* turns every dictation into an order, no "Comando" needed ("abre YouTube", "pausa"). The record button turns blue (*⚡ Ordenar*), and so does the compact button, so it can't be mistaken for dictation; nothing is ever pasted in this mode. It is remembered between sessions.

| Say | Does |
|---|---|
| "Comando, abre YouTube" / "…abre Gmail" | Opens a built-in site (YouTube, YouTube Music, Google, Gmail, Outlook, WhatsApp Web, Claude, ChatGPT, Gemini, Drive, Maps, Noticias, GitHub, Wikipedia, Amazon, Netflix, Spotify…) |
| "Comando, abre la calculadora" / "…descargas" / "…configuración" | Opens a Windows app or folder from a fixed list (calculadora, bloc de notas, explorador, descargas, documentos, escritorio, configuración, administrador de tareas) |
| "Comando, pon música lofi" / "…ponme a Rosalía" | **Plays it**: "lofi" / "para estudiar" / "para concentrarme" → Lofi Girl's live stream; a style ("pon música jazz") → the first 24/7 live stream for it; an artist or song → its first video as a YouTube mix. Your favourite links in `commands.json` take priority; if YouTube can't be reached, the search page opens instead |
| "Comando, abre elpais.com" / "…abre el país punto com" | Opens that domain |
| "Comando, busca recetas de paella" | Google search |
| "Comando, busca en YouTube / Wikipedia / Amazon / GitHub / Maps …" | Search on that site |
| "Comando, pausa" · "siguiente" · "anterior" · "sube / baja el volumen" · "silencio" | Media keys |

The site can go first or last: "busca en YouTube gatos" and "busca gatos en YouTube" both search YouTube; "busca en Google…" is Google.

**☰ menu** (next to ⚡): every command grouped by type; click one to run it. It also shows your own aliases and **✏ Editar mis comandos…**, which opens `commands.json` (created on first use).

**AI interpretation** (with *Pulir* on and an AI server found): when a request doesn't match any command, the AI translates it into one — "me apetece algo tranquilo para estudiar" → *pon música lofi*, "qué hora es en Tokio" → *busca qué hora es en Tokio*, "necesito mirar el correo de Outlook" → *abre outlook*. The AI only returns text, which goes through the same parser as anything you say, so it can't run anything the command list doesn't allow; requests outside the list ("borra mis archivos") are answered with *NINGUNA* and nothing happens. The status shows 🧠 when the AI was used.

**Your own commands**: copy `commands.example.json` to `commands.json` (next to `.env`, or next to `FLUXUS.exe`) and add aliases under `"open"` (and favourite music links under `"music"`: "pon música <alias>" opens it directly). An `http(s)` value opens in the browser; anything else (a program, a folder, a file) is opened by Windows. Your aliases win over the built-in sites, and the file is re-read on every command, so no restart is needed. For safety, FLUXUS only ever opens built-in sites, domains, search URLs, or what you listed in this file: dictated text is never run as a program.

## Troubleshooting

**The 🧠 row says "Sin IA local" / "LM Studio apagado".**
No AI server is running. Start Ollama, or LM Studio's server (click the row and FLUXUS starts it with `lms server start`, or run it yourself), then click the row to search again. Dictation still works without it: you get the basic cleanup.

**"El micrófono no responde" / "El audio de Windows no responde", or your mic is missing from the list.**
Windows' audio service is stopped or stuck; every app that opens a mic is affected, not just FLUXUS. A quick sign: only *WDM-KS* devices are listed. Reboot, or in an **administrator** PowerShell run `Restart-Service Audiosrv -Force`. Check with Windows' Voice Recorder that recording works again.

**"FLUXUS ya está abierto" but no window is visible.**
Another FLUXUS process is still running. Close it from Task Manager (`python.exe main.py` or `FLUXUS.exe`). Since #15 a closed window always ends its process, so this should no longer happen.

## Architecture

```
main.py                  ← entry point
config/settings.py       ← central configuration via env vars
src/
  ui/        ← CustomTkinter floating widget
  audio/     ← sounddevice recording & temp buffer management
  stt/       ← STT interface; faster-whisper (local) + OpenAI (fallback)
  llm/       ← basic cleanup (rules) + optional AI polishing via any OpenAI-compatible server
  commands/  ← voice commands: parse "Comando, …" → open site / search / media key / user alias
  clipboard/ ← pyperclip copy + UI notification
```

---

## License

MIT
