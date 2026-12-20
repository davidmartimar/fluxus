# フ FLUXUS

[![Tests](https://github.com/davidmartimar/fluxus/actions/workflows/tests.yml/badge.svg)](https://github.com/davidmartimar/fluxus/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/davidmartimar/fluxus?label=download)](https://github.com/davidmartimar/fluxus/releases/latest)

**English** · [Español](README.es.md)

**Dictate anywhere on Windows, privately.** Press a hotkey, speak, and FLUXUS types it into the window you were working in: transcribed on your own PC, cleaned of "ums" and stutters, optionally polished by a local AI. Or tell it what to do: *"open YouTube"*, *"play lofi music"*.

<p align="center">
  <img src="docs/screenshots/en/full_done.png" alt="FLUXUS after a dictation" width="340">
  <img src="docs/screenshots/en/compact.png" alt="Compact mode: ready, recording, command mode" width="300">
</p>

- 🔒 **Private by default**: speech-to-text runs locally (faster-whisper, GPU or CPU). Nothing leaves your PC unless you choose a cloud AI.
- ⌨️ **Works in any app**: the text is copied and pasted where your cursor was.
- 🧹 **Clean text**: fillers and stutters removed for free; optional AI polishing with a local model (Ollama, LM Studio…) or your own OpenAI, Claude or Gemini key.
- ⚡ **Voice commands**: open sites and apps, search, play music, control media.
- 🌐 **English or Spanish**: the app, dictation and AI follow the language you pick; commands are understood in both.
- 🪶 **Out of the way**: a small always-on-top widget that collapses into a single round button.

---

## Install

1. Download **`FLUXUS-Setup-<version>.exe`** from the [latest release](https://github.com/davidmartimar/fluxus/releases/latest).
2. Run it. It installs for your user only (no administrator rights), adds FLUXUS to the Start menu and, optionally, to the desktop and to Windows startup (you can change that later from FLUXUS: *☰ → 🚀 Start with Windows*).
3. Open FLUXUS. The first launch downloads the speech model (~1.6 GB `large-v3-turbo` with an NVIDIA GPU, ~480 MB `small` on CPU), so give it a minute.

FLUXUS starts in your Windows language (English or Spanish). To change it: *☰ → 🌐 Idioma / Language*. The change is immediate and is remembered.

**Updating**: FLUXUS tells you when a new version is out (*⬆ FLUXUS x.y.z available*; *☰ → ⬆ Download…* opens the release page). Run the newer installer over the old one. Your settings, `.env` and `commands.json` are kept. If FLUXUS is open, the installer asks you to close it.
**Uninstalling**: *Settings → Apps → FLUXUS*, or *Uninstall FLUXUS* in the Start menu.

Requirements: Windows 10/11 (64-bit). An NVIDIA GPU is optional (needs the CUDA 12 runtime + cuDNN 9); without it FLUXUS uses the CPU.

---

## How it works

| 1. Ready | 2. Recording | 3. Done |
|:---:|:---:|:---:|
| <img src="docs/screenshots/en/full_idle.png" width="250"> | <img src="docs/screenshots/en/full_recording.png" width="250"> | <img src="docs/screenshots/en/full_done.png" width="250"> |
| Click **Record** or press **`Ctrl+Shift+Space`** from any app | The bar shows your voice is being picked up; the button shows the time | The text is pasted where you were (and copied) |

**Ways to record**: the same rule everywhere: a **tap** starts/stops, **holding** records only while held (push-to-talk).
- The global hotkey `Ctrl+Shift+Space`, from any application.
- **Space**, while the FLUXUS window is active.
- The **Record** button.

Recording stops by itself after 2 minutes (configurable), with a countdown during the last 10 seconds.

### The window

| Control | What it does |
|---|---|
| **Polish** (title bar) | AI polishing on/off. Basic cleanup ("um", "uh", "the the") always runs |
| **Paste** (title bar) | Paste into the previous window on/off. The text is always copied |
| **—** / **✕** | Compact mode / close |
| 🎤 row | Microphone. Click to choose another |
| 🖥 row | Speech recognition on GPU (CUDA), CPU, or Auto |
| 🧠 row | The AI used for polishing (auto-detected). Click to pick another model |
| **Light / Deep** | Cleanup level (see below) |
| **⚡** | Command mode: what you say is an order, not text |
| **☰** | Every voice command (click one to run it), edit your commands, **⚙ Settings…**, **🚀 Start with Windows**, **🌐 Idioma / Language**, **🔄 Check for updates**, version |

Everything you choose (language, mic, GPU/CPU, switches, level, mode, window position) is remembered.

### Settings

<img src="docs/screenshots/en/settings.png" alt="Settings window" width="420">

*☰ → ⚙ Settings…* changes what used to need the `.env` file. Nothing changes until you press **Save**, and then it applies straight away, with no restart:

- **Recording hotkey**: click *Change…* and press the new combination (with Ctrl, Alt or Shift; F1–F24 also work alone). While you choose it, the current hotkey doesn't start a recording.
- **Hold to talk after**: how long a press must last to count as push-to-talk.
- **Recording limit**: 30 s to 10 min, or no limit.
- **Dictation language**: the same as the app (default), Spanish, English, or detect it (slower).
- **Speech model**: automatic (by GPU/CPU) or a specific Whisper model. A model you haven't used before is downloaded the first time.
- **Vocabulary**: names and jargon Whisper should recognise ("FLUXUS, Kubernetes…").

<img src="docs/screenshots/en/settings-ai.png" alt="Settings window, AI page" width="380">

The **AI for polishing** page chooses where polishing runs:

- **Provider**: *Local* (default: Ollama, LM Studio, llama.cpp or Jan, found automatically), **OpenAI**, **Anthropic (Claude)**, **Google Gemini**, or any other **OpenAI-compatible** server (OpenRouter, Groq, Mistral, DeepSeek… give its URL).
- **API key**: *Get a key ↗* opens the provider's page. The key is stored **encrypted with Windows (DPAPI)**, readable only by your Windows user on this PC, and never shown again; *Forget* deletes it.
- **Model**: empty = automatic (the provider's fastest: `claude-haiku-5-5`, a GPT *mini*, Gemini *flash-lite*…). *Test* checks the key and loads the model list.
- **AI time limit**: how long to wait for polishing before pasting the basic-cleaned text.

With a cloud provider your dictations are sent to it to be polished, and usage is billed to your account (a dictation costs a tiny fraction of a cent; the tokens used are written to the log). Voice commands that need the AI use it too.

**Defaults** puts back the values from `.env` (or the built-in ones).

### Compact mode

<img src="docs/screenshots/en/compact.png" alt="Compact button: ready, recording with level ring, command mode" width="300">

Click **—** to shrink FLUXUS to a single round button: **click** to record/stop, **drag** to move it, **right-click** for a menu to switch between ⚡ command mode and dictation, run any command, or expand back. The colour tells you the state: red ● ready, dark red ■ recording (the ring follows your voice), blue ⚡ command mode, grey ••• processing, green ✓ done, amber ! error.

---

## Text polishing

1. **Basic cleanup, always on**: free, instant, offline. Removes hesitation sounds ("um", "uh") and stuttered words ("the the"). It's deliberately conservative: "Uh?" as a question, grammatical doubles ("that that", "had had") and names like "Emma" are kept.
2. **AI polishing** (*Polish* on): removes fillers and fixes punctuation with **any OpenAI-compatible server**. Local and free servers are found automatically: **Ollama**, **LM Studio** (FLUXUS can start its server for you), **llama.cpp**, **Jan**. Or a cloud API with your own key: OpenAI, Claude, Gemini… (see *Settings*).
   - **Light**: only fillers that never mean anything; your words and tone are kept.
   - **Deep**: also spoken detours ("I mean", "how do I put it") and self-corrections ("on Monday, no, sorry, on Tuesday" → "on Tuesday"). Your words are never replaced with synonyms.

**The AI can't hijack your text.** If it answers what you dictated (handy when you're dictating a question to a chatbot), refuses, adds or drops content, or takes longer than 10 s, FLUXUS pastes your text with just the basic cleanup and the status says *· not polished*.

---

## Voice commands

<p>
  <img src="docs/screenshots/en/command_mode.png" alt="Command mode" width="300">
  <img src="docs/screenshots/en/menu.png" alt="Command menu" width="400">
</p>

Start a dictation with **"Command"**: *"Command, open YouTube"*. Or switch on **⚡ command mode** and just say *"open YouTube"*. Commands are run, never pasted. The ☰ menu lists them all. Commands work in English and Spanish, whatever the app's language.

| Say | Does |
|---|---|
| "open YouTube" / "open Gmail" / "go to WhatsApp" | Opens a site: YouTube, YouTube Music, Google, Gmail, Outlook, WhatsApp Web, Claude, ChatGPT, Gemini, Drive, Calendar, Maps, News, Translate, GitHub, Wikipedia, Amazon, Netflix, Spotify, Twitch, Reddit, X, Instagram, LinkedIn |
| "open the calculator" / "open downloads" | Opens a Windows app or folder: calculator, notepad, file explorer, downloads, documents, desktop, pictures, settings, task manager |
| "open bbc.com" / "open bbc dot com" | Opens that domain |
| "play lofi music" / "play music to study" | Plays **Lofi Girl's live stream** |
| "play jazz music" (a style) | Plays the first 24/7 live stream for it |
| "play Taylor Swift" (artist or song) | Plays it as a YouTube mix that keeps going |
| "search for chocolate cake recipes" / "look up …" | Google search |
| "search YouTube for cats" / "search Cervantes on Wikipedia" | Search on YouTube, Wikipedia, Amazon, GitHub, Maps or YouTube Music |
| "pause" · "next" · "previous" · "volume up / down" · "mute" | Media keys |

**Say it your way** (with *Polish* on): if a request doesn't match a command, the AI translates it into one: *"I feel like something chill to study to"* → play lofi music, *"what time is it in Tokyo"* → search…, *"I need to check my Outlook email"* → open outlook. The AI only returns text that goes through the same command parser, so it can't run anything outside the list; *"delete my files"* does nothing.

**Your own commands**: *☰ → ✏ Edit my commands…* opens `commands.json` (next to `FLUXUS.exe`). Add aliases under `"open"` (a URL opens in the browser; a path opens a program, folder or file) and favourite links under `"music"` ("play <alias>" plays it directly). Changes apply immediately. See [`commands.example.json`](commands.example.json).

For safety, FLUXUS only ever opens built-in sites and apps, domains, search pages, or what you wrote in `commands.json`: dictated text is never run as a program.

---

## Configuration

Most of this can be changed in *☰ → ⚙ Settings…*. The rest, and the defaults, live in a `.env` file next to `FLUXUS.exe` (copy `.env.example`). Choices made in the window are saved to `%LOCALAPPDATA%\FLUXUS\prefs.json` and take precedence; delete that file to go back to the defaults.

| Variable | Default | Description |
|---|---|---|
| `FLUXUS_UI_LANGUAGE` | *(Windows)* | App language: `en` · `es`. Unset: your Windows language |
| `FLUXUS_LANGUAGE` | *(app language)* | Dictation language: `en` · `es` · `auto`. Unset: the same as the app |
| `FLUXUS_HOTKEY` | `ctrl+shift+space` | Global hotkey: tap to toggle recording, hold to talk |
| `FLUXUS_HOLD_SECONDS` | `0.4` | Holding the hotkey / record button / Space longer than this records until release |
| `FLUXUS_AUTO_PASTE` | `true` | Initial state of *Paste* (the text is always copied too) |
| `FLUXUS_MAX_RECORDING_SECONDS` | `120` | Auto-stop limit (countdown in the last 10 s). `0` = no limit |
| `FLUXUS_WHISPER_MODEL` | *(by device)* | `tiny` · `base` · `small` · `medium` · `large-v3` · `large-v3-turbo`. Unset: `large-v3-turbo` on CUDA, `small` on CPU |
| `FLUXUS_WHISPER_DEVICE` | `auto` | `auto` (CUDA if available, else CPU) · `cuda` · `cpu` |
| `FLUXUS_HOTWORDS` | — | Comma-separated names/jargon Whisper should favour |
| `FLUXUS_INITIAL_PROMPT` | *(per language)* | Punctuated sample text Whisper imitates; empty disables |
| `FLUXUS_VAD_THRESHOLD` | `0.35` | Silence filter sensitivity (lower keeps softer speech) |
| `FLUXUS_VAD_SPEECH_PAD_MS` | `600` | Padding kept around speech so word starts aren't clipped |
| `FLUXUS_LLM_ENABLED` | `true` | Initial state of *Polish* (AI polishing) |
| `FLUXUS_POLISH_LEVEL` | `suave` | `suave` (Light) or `a fondo` (Deep) |
| `FLUXUS_LLM_PROVIDER` | `local` | `local` (auto-detect), `openai`, `anthropic`, `gemini` or `custom` (= `FLUXUS_LLM_BASE_URL`). Usually set in ⚙ |
| `FLUXUS_LLM_BASE_URL` | — | URL of a `custom` OpenAI-compatible server, e.g. `https://openrouter.ai/api/v1`. Local servers are auto-detected (Ollama `:11434`, LM Studio (port from `lms status`), llama.cpp `:8080`, Jan `:1337`) |
| `FLUXUS_LLM_MODEL` | *(auto)* | Model to use. Empty = the one picked in the 🧠 row, else the provider's fastest |
| `FLUXUS_LLM_API_KEY` | — | API key, if not saved (encrypted) in ⚙. `OPENAI_API_KEY` is used for OpenAI/custom only |
| `FLUXUS_LLM_TIMEOUT_SECONDS` | `10` | Paste the basic-cleaned text if the AI takes longer |
| `FLUXUS_COMMANDS_ENABLED` | `true` | Voice commands on/off |
| `FLUXUS_COMMAND_TRIGGERS` | `comando,comandos,command,commands` | Words that, at the start of a dictation, make it a command |
| `FLUXUS_UPDATE_CHECK` | `true` | On start, ask GitHub (one request: your IP and the FLUXUS version) whether a newer release exists. Nothing is downloaded or installed automatically |

---

## Troubleshooting

**The 🧠 row says "No local AI" / "LM Studio is off".**
No AI server is running. Start Ollama or LM Studio (clicking the row starts LM Studio's server for you), then click the row to search again, or choose a cloud provider in ⚙. Dictation still works without it, with the basic cleanup.

**The 🧠 row says "API key missing" / "isn't answering".**
Click it: it opens ⚙ → *AI for polishing*. Paste the key and press *Test*; the error says what's wrong (an invalid key is *HTTP 401*; no credit or too many requests, usually *HTTP 429*).

**"The microphone isn't responding" / "Windows audio isn't responding", or your mic is missing.**
Windows' audio service is stopped or stuck. It affects every app, not just FLUXUS (a sign: only *WDM-KS* devices are listed). Reboot, or run `Restart-Service Audiosrv -Force` in an **administrator** PowerShell, and check that Windows' Voice Recorder works.

**"FLUXUS is already running" but no window is visible.**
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
python tools\screenshots.py             # regenerate docs/screenshots/{en,es} (fake data, white background)
```

To publish a version: bump `__version__` in [`src/version.py`](src/version.py) in a PR, merge it, then tag `main` with the same version (`git tag v1.0.1 && git push origin v1.0.1`). The [release workflow](.github/workflows/release.yml) runs the tests, builds the installer and attaches it to a GitHub Release.

### Architecture

```
main.py                  ← entry point: wires the pipeline and the UI
config/settings.py       ← all configuration (env vars / .env)
src/
  i18n.py    ← every user-facing string, in Spanish and English
  ui/        ← CustomTkinter floating widget, compact mode, push-to-talk
  audio/     ← microphone recording (sounddevice), level meter
  stt/       ← speech-to-text interface; local faster-whisper engine
  llm/       ← basic cleanup (rules) + optional AI polishing / command interpretation
  commands/  ← voice commands: parse → open site/app, search, music, media keys
  clipboard/ ← copy + paste into the previous window
packaging/   ← PyInstaller build + Inno Setup installer
tools/       ← screenshot generator for this README
```

Planned: your own vocabulary for the AI polishing, more commands, OpenAI Whisper API as an alternative speech engine. See the roadmap in [`CLAUDE.md`](CLAUDE.md).

---

## License

MIT
