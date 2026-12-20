# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Activate virtual environment (Windows)
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the app
python main.py

# Dev tools (pytest, PyInstaller)
pip install -r requirements-dev.txt

# Run the test suite (~20 s; opens short-lived Tk windows for the gui tests)
python -m pytest
python -m pytest -m "not gui"      # unit tests only, no windows

# Build the Windows distributable (dist\FLUXUS\FLUXUS.exe); --zip to also archive it
python packaging\build.py
python packaging\build.py --installer   # + dist\FLUXUS-Setup-<version>.exe (Inno Setup 6)

# Regenerate README screenshots in docs/screenshots/{es,en} (fake data, opaque white
# backdrop: never captures the desktop). README.md is English, README.es.md Spanish.
python tools\screenshots.py
```

Releases: bump `__version__` in `src/version.py` (PR), merge, then `git tag vX.Y.Z && git push origin vX.Y.Z`;
`.github/workflows/release.yml` checks the tag matches, runs the tests, builds the installer
(`packaging/installer.iss`, per-user, same AppId so a newer setup upgrades in place) and attaches it
to a GitHub Release. User files (.env, commands.json next to the exe; prefs in %LOCALAPPDATA%\FLUXUS)
are never installed by setup, so upgrades and uninstalls keep them.

### Tests

`tests/` covers everything that doesn't need real hardware. `tests/conftest.py` makes every
test hermetic: fake `keyboard` (no global hotkeys or real keystrokes), fake `pyperclip`
(user clipboard untouched) and prefs in a temp dir. GUI/pipeline tests drive the real
Tk app through `tests/helpers.run_scenario`, a generator stepped inside `mainloop()`
(needed because worker threads talk to the UI via `after()`); failed asserts inside
the loop are re-raised to pytest. Never test auto-paste with real keystrokes — Windows
may keep the user's own window in front, and the paste goes there.

CI: `.github/workflows/tests.yml` runs the full suite (GUI tests included) on
`windows-latest` with Python 3.14 for every PR and every push to `main`.

In the packaged build `.env` is read from next to `FLUXUS.exe` (`settings.APP_DIR`), and
stdout/stderr go to `%LOCALAPPDATA%\FLUXUS\fluxus.log` (`src/runtime.py`).

## Architecture

FLUXUS is a layered pipeline. Each layer lives in its own package under `src/` and is independently replaceable.

```
main.py                  ← entry point, boots UI
config/settings.py       ← all runtime config (STT engine, LLM toggle, hotkey, etc.)
src/
  i18n.py    ← every user-facing string in "es" and "en"; t(key, **kw). No literal UI text elsewhere
  ui/        ← CustomTkinter floating widget (borderless, always-on-top, global hotkey)
  audio/     ← sounddevice recording, in-memory buffer, temp file cleanup
  stt/       ← abstract STT interface; local faster-whisper engine + OpenAI API fallback
  llm/       ← rules.clean() always + optional AI polishing (OpenAI-compatible: local auto-detected or cloud)
  commands/  ← "Comando, …" → router.parse() (pure) → actions.Actions (browser, fixed APPS, commands.json
               aliases + music, media keys); unknown → AI rewrites to a canonical command → parse() again
  clipboard/ ← pyperclip copy + visual notification back to UI
```

**Execution flow:**
1. Hotkey / button → `audio` starts recording
2. Stop → raw audio → `stt` (local CUDA or API fallback)
3. Raw transcript → `commands` router (if keyword match → execute locally and stop)
4. If no command → `llm.clean()` (rules, always) → optional AI polishing; the fidelity guard
   (`src/llm/guard.py`) falls back to the rule-cleaned text if the AI answers, refuses, adds or cuts
5. Final text → `clipboard` copy + UI notification
6. Temp audio purged

## Configuration

All tuneable values are in `config/settings.py`, read from environment variables.
Copy `.env.example` to `.env` and fill in API keys — never commit `.env`.

Key settings:
- The ⚙ window (`src/user_settings.py`) overrides HOTKEY, HOLD_SECONDS, MAX_RECORDING_SECONDS, dictation
  language, WHISPER_MODEL, WHISPER_HOTWORDS and LLM_TIMEOUT_SECONDS at start-up and live; read these from
  `settings` at call time, never cache them. Tests restore them (conftest `restore_user_settings`)
- `FLUXUS_STT_ENGINE`: `local` (default) or `api`
- `FLUXUS_UI_LANGUAGE`: `es` | `en`; unset = prefs (☰ → 🌐) else Windows' language. `FLUXUS_LANGUAGE` /
  `FLUXUS_INITIAL_PROMPT` follow it unless set (`settings.apply_language`); AI prompts, command vocabulary
  and guard reasons too. Voice commands are parsed in both languages always. Tests run in "es"
  (conftest `ui_language` fixture; call `ui_language("en")` to switch)
- `FLUXUS_WHISPER_MODEL`: `tiny` | `base` | `small` | `medium` | `large-v3` | `large-v3-turbo` (unset = `large-v3-turbo` on CUDA, `small` on CPU)
- `FLUXUS_HOTWORDS` / `FLUXUS_INITIAL_PROMPT`: vocabulary and punctuation-style hints for Whisper
- `FLUXUS_LLM_ENABLED`: initial state of the "Pulir" switch (default `true`)
- `FLUXUS_COMMANDS_ENABLED` / `FLUXUS_COMMAND_TRIGGERS` (`comando,comandos`): voice commands; user aliases in
  `commands.json` next to `.env` (`settings.APP_DIR`). Dictated text is never executed; tests fake the browser,
  program starts and media keys (conftest `command_effects`)
- `FLUXUS_POLISH_LEVEL`: `suave` | `a fondo` — initial level; each has its own prompt/examples
  (`src/llm/polish.py`) and guard thresholds (`src/llm/guard.py`)
- `FLUXUS_LLM_PROVIDER` (`local` | `openai` | `anthropic` | `gemini` | `custom`) / `FLUXUS_LLM_BASE_URL` (custom) /
  `FLUXUS_LLM_MODEL` / `FLUXUS_LLM_API_KEY`: `local` = auto-detect an OpenAI-compatible server
  (`settings.LLM_LOCAL_CANDIDATES`). Providers live in `src/llm/providers.py`; Claude uses the native Messages
  API (`client._chat_anthropic`: effort low, thinking off when allowed, no temperature), the rest chat completions.
  ⚙ → AI stores keys DPAPI-encrypted in prefs `ai_keys` (`src/secret_store.py`, never plain text, never shown
  back). Tests never probe real servers (conftest); "cloud" tests use FakeLLMServer(anthropic=True)
- `FLUXUS_WHISPER_DEVICE`: `auto` (CUDA → CPU fallback) | `cuda` | `cpu`
- `FLUXUS_HOTKEY`: default `ctrl+shift+space`; tap = toggle, hold > `FLUXUS_HOLD_SECONDS` (0.4) = push-to-talk.
  Same rule for the record button and Space (window focus only) — `App._press/_release`
- `FLUXUS_AUTO_PASTE`: `true` / `false` — initial state of the title-bar "Pegar" switch
- `FLUXUS_MAX_RECORDING_SECONDS`: auto-stop limit (default `120`, `0` = none); enforced by the UI's meter loop via `app.recording_probe`

## Branch / PR strategy

One PR per layer, in dependency order:

| Branch | Scope | Status |
|--------|-------|--------|
| `feat/project-scaffold` | Structure, requirements, config, CLAUDE.md | ✅ #1 |
| `feat/ui-shell` | Floating CustomTkinter window + hotkey | ✅ #2 |
| `feat/audio-capture` | sounddevice recording module | ✅ #4 |
| `feat/stt-local` | faster-whisper integration + STT interface | ✅ #5 (+ #7 CUDA probe, #9 quality) |
| `feat/clipboard-notify` | Auto-copy + auto-paste into previous window, "Pegar" switch | ✅ #10 |
| `feat/packaging` | PyInstaller .exe build (`packaging/build.py`) | ✅ #11 |
| `feat/stt-api-fallback` | OpenAI Whisper API fallback | ⏳ |
| `feat/command-router` | Voice commands: open sites/domains, web & site search, media keys, user aliases in `commands.json`, ⚡ command mode (no trigger word) | ✅ #18 |
| `feat/command-extras` | Music, Windows apps, "busca X en Y", ☰ command menu, AI interpretation of free-form orders | ✅ #19 |
| `feat/llm-layer` | Rule-based cleanup + AI polishing via any OpenAI-compatible server (local auto-detect, LM Studio start, fidelity guard, token logging) | ✅ #16 |

Improvements backlog (not tied to a layer):

| Branch | Scope | Status |
|--------|-------|--------|
| `feat/persist-settings` | Remember mic, compute device, "Pegar" switch and window position between sessions (`src/prefs.py` → `%LOCALAPPDATA%\FLUXUS\prefs.json`) | ✅ #12 |
| `feat/compact-mode` | Collapse the widget to a minimal floating record button (— in the title bar; click = record, drag = move, right-click = menu: mode / ☰ commands / expand); status shown via button colour | ✅ #12 |
| `feat/recording-feedback` | Mic level meter while recording (bar / compact ring), elapsed timer, countdown + configurable max recording length | ✅ #14 |
| `feat/polish-levels` | "Suave" / "A fondo" cleanup levels (prompt + guard per level), toggle next to the 🧠 row | ✅ #17 |
| `chore/tests` | pytest suite for hardware-free parts (AudioData, device resolution, paste decisions, UI state machine) | ✅ #13 |
| `feat/ui-language` | Spanish/English UI (`src/i18n.py`, ☰ → 🌐, live switch), English voice commands, AI prompts per language, Whisper follows the UI language, bilingual README + screenshots (v1.1.0) | ✅ |
| `feat/installer` | Inno Setup installer (per-user, Start menu, optional desktop/autostart, upgrade in place), release workflow, README rewrite with screenshots | ✅ #23 |
| `feat/push-to-talk` | Hold the hotkey / record button / Space (window focused) to talk; tap still toggles | ✅ #20 |
| `feat/curated-commands` | Music plays directly (Lofi Girl live, first 24/7 live stream per style, artist → first video as a mix), Spanish Google News; all built-in sites/apps re-checked | ✅ #22 |
| `feat/autostart-toggle` | ☰ → "🚀 Iniciar con Windows" checkbox (HKCU Run value `FLUXUS`, shared with the installer option; uninstall always removes it; tests use a fake registry) | ✅ #24 |
| `feat/more-commands` | More built-in voice commands | ⏳ |
| `feat/update-check` | Start-up check of GitHub's latest release (`src/updates.py`, one request, `FLUXUS_UPDATE_CHECK`), status notice + ☰ "Descargar"/"Buscar actualizaciones"; never downloads/installs; tests block the network | ✅ #26 |
| `feat/settings-window` | ☰ → ⚙ window (`src/ui/settings_window.py`) for hotkey (captured from Tk key events, global hotkey paused meanwhile), hold time, recording limit, dictation language, Whisper model, vocabulary (Whisper hotwords), AI time limit; `src/user_settings.py` validates/applies live, prefs `settings` holds only changes from the .env defaults (v1.2.0) | ✅ |
| `feat/cloud-ai` | ⚙ → AI page: OpenAI, Claude (Messages API), Gemini or any OpenAI-compatible URL for polishing, API key encrypted with DPAPI, model list + Test; settings window shows the FLUXUS icon (v1.3.0) | ✅ |
| `feat/custom-vocabulary` | Pass the user's vocabulary (`FLUXUS_HOTWORDS` / a list in settings) to AI polishing so names and jargon aren't "corrected" | ⏳ |
| `feat/compact-command-toggle` | Compact right-click menu: ⚡ command mode ↔ dictation, ☰ commands, expand | ✅ #21 |
