# フ FLUXUS

[![Tests](https://github.com/davidmartimar/fluxus/actions/workflows/tests.yml/badge.svg)](https://github.com/davidmartimar/fluxus/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/davidmartimar/fluxus?label=download)](https://github.com/davidmartimar/fluxus/releases/latest)

**Dictate anywhere on Windows, privately.** Press a hotkey, speak, and FLUXUS types it into the window you were working in — transcribed on your own PC, cleaned of "ehs" and stutters, optionally polished by a local AI. Or tell it what to do: *"abre YouTube"*, *"pon música lofi"*.

<p align="center">
  <img src="docs/screenshots/full_done.png" alt="FLUXUS after a dictation" width="340">
  <img src="docs/screenshots/compact.png" alt="Compact mode: ready, recording, command mode" width="300">
</p>

- 🔒 **Private by default** — speech-to-text runs locally (faster-whisper, GPU or CPU). Nothing leaves your PC unless you choose a cloud AI.
- ⌨️ **Works in any app** — the text is copied and pasted where your cursor was.
- 🧹 **Clean text** — fillers and stutters removed for free; optional AI polishing with any local model (Ollama, LM Studio…).
- ⚡ **Voice commands** — open sites and apps, search, play music, control media.
- 🪶 **Out of the way** — a small always-on-top widget that collapses into a single round button.

---

## Install

1. Download **`FLUXUS-Setup-<version>.exe`** from the [latest release](https://github.com/davidmartimar/fluxus/releases/latest).
2. Run it. It installs for your user only (no administrator rights), adds FLUXUS to the Start menu and, optionally, to the desktop and to Windows startup (you can change that later from FLUXUS: *☰ → 🚀 Iniciar con Windows*).
3. Open FLUXUS. The first launch downloads the speech model (~1.6 GB `large-v3-turbo` with an NVIDIA GPU, ~480 MB `small` on CPU), so give it a minute.

**Updating**: FLUXUS tells you when a new version is out (*⬆ FLUXUS x.y.z disponible*; ☰ → *⬆ Descargar…* opens the release page). Run the newer installer over the old one. Your settings, `.env` and `commands.json` are kept. If FLUXUS is open, the installer asks you to close it.
**Uninstalling**: *Settings → Apps → FLUXUS*, or *Desinstalar FLUXUS* in the Start menu.

Requirements: Windows 10/11 (64-bit). An NVIDIA GPU is optional (needs the CUDA 12 runtime + cuDNN 9); without it FLUXUS uses the CPU.

---

## How it works

| 1. Ready | 2. Recording | 3. Done |
|:---:|:---:|:---:|
| <img src="docs/screenshots/full_idle.png" width="250"> | <img src="docs/screenshots/full_recording.png" width="250"> | <img src="docs/screenshots/full_done.png" width="250"> |
| Click **Grabar** or press **`Ctrl+Shift+Space`** from any app | The bar shows your voice is being picked up; the button shows the time | The text is pasted where you were (and copied) |

**Ways to record** — the same rule everywhere: a **tap** starts/stops, **holding** records only while held (push-to-talk).
- The global hotkey `Ctrl+Shift+Space`, from any application.
- **Space**, while the FLUXUS window is active.
- The **Grabar** button.

Recording stops by itself after 2 minutes (configurable), with a countdown during the last 10 seconds.

### The window

| Control | What it does |
|---|---|
| **Pulir** (title bar) | AI polishing on/off. Basic cleanup ("eh", "mmm", "que que") always runs |
| **Pegar** (title bar) | Paste into the previous window on/off. The text is always copied |
| **—** / **✕** | Compact mode / close |
| 🎤 row | Microphone. Click to choose another |
| 🖥 row | Speech recognition on GPU (CUDA), CPU, or Auto |
| 🧠 row | The AI used for polishing (auto-detected) — click to pick another model |
| **Suave / A fondo** | Cleanup level (see below) |
| **⚡** | Command mode: what you say is an order, not text |
| **☰** | Every voice command (click one to run it), **🚀 Iniciar con Windows** on/off, edit your commands, **🔄 Buscar actualizaciones**, version |

Everything you choose (mic, GPU/CPU, switches, level, mode, window position) is remembered.

### Compact mode

<img src="docs/screenshots/compact.png" alt="Compact button: ready, recording with level ring, command mode" width="300">

Click **—** to shrink FLUXUS to a single round button: **click** to record/stop, **drag** to move it, **right-click** for a menu to switch between ⚡ command mode and dictation, run any command, or expand back. The colour tells you the state: red ● ready, dark red ■ recording (the ring follows your voice), blue ⚡ command mode, grey ••• processing, green ✓ done, amber ! error.

---

## Text polishing

1. **Basic cleanup, always on** — free, instant, offline: removes hesitation sounds ("eh", "mmm") and stuttered words ("que que"). It's deliberately conservative: "¿Eh?" as a question, "no no" or names like "Emma" are kept.
2. **AI polishing** (*Pulir* on) — removes fillers and fixes punctuation with **any OpenAI-compatible server**. Local and free servers are found automatically: **Ollama**, **LM Studio** (FLUXUS can start its server for you), **llama.cpp**, **Jan**. A paid API works too (see *Configuration*).
   - **Suave**: only fillers that never mean anything; your words and tone are kept.
   - **A fondo**: also spoken detours ("quiero decir", "¿cómo te lo digo?") and self-corrections ("el lunes, no, perdón, el martes" → "el martes"). Your words are never replaced with synonyms.

**The AI can't hijack your text.** If it answers what you dictated (handy when you're dictating a question to a chatbot), refuses, adds or drops content, or takes longer than 10 s, FLUXUS pastes your text with just the basic cleanup and the status says *· sin pulir*.

---

## Voice commands

<p>
  <img src="docs/screenshots/command_mode.png" alt="Command mode" width="300">
  <img src="docs/screenshots/menu.png" alt="Command menu" width="400">
</p>

Start a dictation with **"Comando"** — *"Comando, abre YouTube"* — or switch on **⚡ command mode** and just say *"abre YouTube"*. Commands are run, never pasted. The ☰ menu lists them all.

| Say | Does |
|---|---|
| "abre YouTube" / "abre Gmail" / "abre WhatsApp" | Opens a site: YouTube, YouTube Music, Google, Gmail, Outlook, WhatsApp Web, Claude, ChatGPT, Gemini, Drive, Calendar, Maps, Noticias, Traductor, GitHub, Wikipedia, Amazon, Netflix, Spotify, Twitch, Reddit, X, Instagram, LinkedIn |
| "abre la calculadora" / "abre descargas" | Opens a Windows app or folder: calculadora, bloc de notas, explorador, descargas, documentos, escritorio, configuración, administrador de tareas |
| "abre elpais.com" / "abre el país punto com" | Opens that domain |
| "pon música lofi" / "…para estudiar" | Plays **Lofi Girl's live stream** |
| "pon música jazz" (a style) | Plays the first 24/7 live stream for it |
| "ponme a Rosalía" (artist or song) | Plays it as a YouTube mix that keeps going |
| "busca recetas de paella" | Google search |
| "busca gatos en YouTube" / "busca en Wikipedia Cervantes" | Search on YouTube, Wikipedia, Amazon, GitHub, Maps or YouTube Music |
| "pausa" · "siguiente" · "anterior" · "sube / baja el volumen" · "silencio" | Media keys |

**Say it your way** (with *Pulir* on): if a request doesn't match a command, the AI translates it into one — *"me apetece algo tranquilo para estudiar"* → pon música lofi, *"qué hora es en Tokio"* → busca…, *"necesito mirar el correo de Outlook"* → abre outlook. The AI only returns text that goes through the same command parser, so it can't run anything outside the list; *"borra mis archivos"* does nothing.

**Your own commands**: *☰ → ✏ Editar mis comandos…* opens `commands.json` (next to `FLUXUS.exe`). Add aliases under `"open"` (a URL opens in the browser; a path opens a program, folder or file) and favourite links under `"music"` ("pon música <alias>" plays it directly). Changes apply immediately. See [`commands.example.json`](commands.example.json).

For safety, FLUXUS only ever opens built-in sites and apps, domains, search pages, or what you wrote in `commands.json`: dictated text is never run as a program.

---

## Configuration

Settings live in a `.env` file next to `FLUXUS.exe` (copy `.env.example`). Choices made in the window are saved to `%LOCALAPPDATA%\FLUXUS\prefs.json` and take precedence; delete that file to go back to the defaults.

| Variable | Default | Description |
|---|---|---|
| `FLUXUS_HOTKEY` | `ctrl+shift+space` | Global hotkey: tap to toggle recording, hold to talk |
| `FLUXUS_HOLD_SECONDS` | `0.4` | Holding the hotkey / record button / Space longer than this records until release |
| `FLUXUS_AUTO_PASTE` | `true` | Initial state of *Pegar* (the text is always copied too) |
| `FLUXUS_MAX_RECORDING_SECONDS` | `120` | Auto-stop limit (countdown in the last 10 s). `0` = no limit |
| `FLUXUS_LANGUAGE` | `es` | `es` · `en` · `auto` |
| `FLUXUS_WHISPER_MODEL` | *(by device)* | `tiny` · `base` · `small` · `medium` · `large-v3` · `large-v3-turbo`. Unset: `large-v3-turbo` on CUDA, `small` on CPU |
| `FLUXUS_WHISPER_DEVICE` | `auto` | `auto` (CUDA if available, else CPU) · `cuda` · `cpu` |
| `FLUXUS_HOTWORDS` | — | Comma-separated names/jargon Whisper should favour |
| `FLUXUS_INITIAL_PROMPT` | *(per language)* | Punctuated sample text Whisper imitates; empty disables |
| `FLUXUS_VAD_THRESHOLD` | `0.35` | Silence filter sensitivity (lower keeps softer speech) |
| `FLUXUS_VAD_SPEECH_PAD_MS` | `600` | Padding kept around speech so word starts aren't clipped |
| `FLUXUS_LLM_ENABLED` | `true` | Initial state of *Pulir* (AI polishing) |
| `FLUXUS_POLISH_LEVEL` | `suave` | `suave` or `a fondo` |
| `FLUXUS_LLM_BASE_URL` | *(auto)* | OpenAI-compatible server. Empty = auto-detect a local one (Ollama `:11434`, LM Studio — port from `lms status` —, llama.cpp `:8080`, Jan `:1337`). E.g. `https://api.openai.com/v1` |
| `FLUXUS_LLM_MODEL` | *(auto)* | Model to use. Empty = the one picked in the 🧠 row, else the server's first model (`gpt-4o-mini` on OpenAI) |
| `FLUXUS_LLM_API_KEY` | — | Key for a paid API (falls back to `OPENAI_API_KEY`) |
| `FLUXUS_LLM_TIMEOUT_SECONDS` | `10` | Paste the basic-cleaned text if the AI takes longer |
| `FLUXUS_COMMANDS_ENABLED` | `true` | Voice commands on/off |
| `FLUXUS_COMMAND_TRIGGERS` | `comando,comandos` | Words that, at the start of a dictation, make it a command |
| `FLUXUS_UPDATE_CHECK` | `true` | On start, ask GitHub (one request: your IP and the FLUXUS version) whether a newer release exists. Nothing is downloaded or installed automatically |

---

## Troubleshooting

**The 🧠 row says "Sin IA local" / "LM Studio apagado".**
No AI server is running. Start Ollama or LM Studio (clicking the row starts LM Studio's server for you), then click the row to search again. Dictation still works without it, with the basic cleanup.

**"El micrófono no responde" / "El audio de Windows no responde", or your mic is missing.**
Windows' audio service is stopped or stuck — it affects every app, not just FLUXUS (a sign: only *WDM-KS* devices are listed). Reboot, or run `Restart-Service Audiosrv -Force` in an **administrator** PowerShell, and check that Windows' Voice Recorder works.

**"FLUXUS ya está abierto" but no window is visible.**
Another FLUXUS process is still running: close it from Task Manager.

**Logs**: `%LOCALAPPDATA%\FLUXUS\fluxus.log`.

---

## Development

```bash
git clone https://github.com/davidmartimar/fluxus.git
cd fluxus
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt     # app + pytest + PyInstaller
python main.py
```

Python 3.14. Configuration from source reads `.env` in the project root.

```bash
python -m pytest                 # full suite (~2 min; briefly opens test windows)
python -m pytest -m "not gui"    # unit tests only
```

Tests never touch your real clipboard, global hotkeys, preferences, AI servers, browser or YouTube, and never send real keystrokes. CI runs the full suite on Windows for every PR.

### Building and releasing

```bash
python packaging\build.py               # → dist\FLUXUS\FLUXUS.exe (one-folder build)
python packaging\build.py --installer   # also dist\FLUXUS-Setup-<version>.exe (needs Inno Setup 6)
python tools\screenshots.py             # regenerate docs/screenshots (fake data, white background)
```

To publish a version: bump `__version__` in [`src/version.py`](src/version.py) in a PR, merge it, then tag `main` with the same version (`git tag v1.0.1 && git push origin v1.0.1`). The [release workflow](.github/workflows/release.yml) runs the tests, builds the installer and attaches it to a GitHub Release.

### Architecture

```
main.py                  ← entry point: wires the pipeline and the UI
config/settings.py       ← all configuration (env vars / .env)
src/
  ui/        ← CustomTkinter floating widget, compact mode, push-to-talk
  audio/     ← microphone recording (sounddevice), level meter
  stt/       ← speech-to-text interface; local faster-whisper engine
  llm/       ← basic cleanup (rules) + optional AI polishing / command interpretation
  commands/  ← voice commands: parse → open site/app, search, music, media keys
  clipboard/ ← copy + paste into the previous window
packaging/   ← PyInstaller build + Inno Setup installer
tools/       ← screenshot generator for this README
```

Planned: UI language selector, more commands, OpenAI Whisper API as an alternative speech engine — see the roadmap in [`CLAUDE.md`](CLAUDE.md).

---

## License

MIT
