"""UI language (☰ → 🌐): the Spanish/English catalogs, English voice commands, the
AI prompts per language, Whisper following the UI language, and the live switch."""

import re
import string

import pytest

from config import settings
from src import i18n
from src.commands import Actions, Command, parse
from src.commands.actions import catalog, search_examples, vocabulary_for_ai
from src.i18n import t
from src.llm import guard
from src.llm.polish import build_command_messages, build_messages, postprocess
from src.prefs import Prefs
from tests.test_pipeline import env, status  # noqa: F401 (fixture)

# ── Catalogs ─────────────────────────────────────────────────────────────────


def _fields(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_both_languages_have_the_same_keys_and_placeholders():
    es, en = i18n.STRINGS["es"], i18n.STRINGS["en"]
    assert set(es) == set(en)
    for key in es:
        assert _fields(es[key]) == _fields(en[key]), key


def test_t_formats_and_falls_back(ui_language):
    assert t("status.ready") == "Listo"
    ui_language("en")
    assert t("status.ready") == "Ready"
    assert t("cmd.opening", name="youtube") == "⚡ Opening youtube"
    assert t("no.such.key") == "no.such.key"


def test_unknown_language_is_ignored():
    i18n.set_language("fr")
    assert i18n.get_language() == "es"


def test_system_language_detection_returns_a_known_code():
    import importlib

    real = importlib.reload(i18n)       # undo conftest's stub for this one call
    try:
        assert real.detect_system_language() in i18n.LANGUAGES
    finally:
        importlib.reload(i18n)


def test_prefs_store_only_known_languages(data_dir):
    prefs = Prefs()
    prefs.update(ui_language="en")
    assert Prefs().get("ui_language") == "en"
    prefs.update(ui_language="fr")
    assert Prefs().get("ui_language") == "en"


# ── Whisper follows the UI language ──────────────────────────────────────────


def test_whisper_follows_the_ui_language(ui_language, monkeypatch):
    monkeypatch.setattr(settings, "_LANGUAGE_EXPLICIT", False)
    monkeypatch.setattr(settings, "_PROMPT_EXPLICIT", False)
    ui_language("en")
    assert settings.WHISPER_LANGUAGE == "en"
    assert settings.WHISPER_INITIAL_PROMPT == settings._DEFAULT_PROMPTS["en"]
    ui_language("es")
    assert settings.WHISPER_LANGUAGE == "es"


def test_explicit_dictation_language_wins(ui_language, monkeypatch):
    monkeypatch.setattr(settings, "_LANGUAGE_EXPLICIT", True)
    monkeypatch.setattr(settings, "_PROMPT_EXPLICIT", True)
    monkeypatch.setattr(settings, "WHISPER_LANGUAGE", "auto")
    monkeypatch.setattr(settings, "WHISPER_INITIAL_PROMPT", "")
    ui_language("en")
    assert settings.WHISPER_LANGUAGE == "auto" and settings.WHISPER_INITIAL_PROMPT == ""


# ── English voice commands (understood whatever the UI language) ─────────────


@pytest.mark.parametrize("text, kind, arg, where", [
    ("Command, open YouTube.", "open", "youtube", ""),
    ("Commands: please open Gmail", "open", "gmail", ""),
    ("Command, open the calculator", "open", "calculator", ""),
    ("Command, go to github.com", "open", "github.com", ""),
    ("Command, search for chocolate cake recipes", "search", "chocolate cake recipes", ""),
    ("Command, look up the weather in London", "search", "the weather in London", ""),
    ("Command, search YouTube for Python tutorials", "search", "Python tutorials", "youtube"),
    ("Command, search cats on YouTube", "search", "cats", "youtube"),
    ("Command, play lofi music", "music", "lofi", "genre"),
    ("Command, play some jazz", "music", "jazz", "genre"),
    ("Command, play Bohemian Rhapsody", "music", "Bohemian Rhapsody", ""),
    ("Command, put on some music by Taylor Swift", "music", "Taylor Swift", "genre"),
    ("Command, pause", "media", "play_pause", ""),
    ("Command, play music", "media", "play_pause", ""),
    ("Command, next song", "media", "next", ""),
    ("Command, turn the volume down please", "media", "volume_down", ""),
    ("Command, mute", "media", "mute", ""),
])
def test_parse_english(text, kind, arg, where):
    command = parse(text, settings.COMMAND_TRIGGERS)
    assert (command.kind, command.arg, command.where) == (kind, arg, where)


def test_english_dictation_is_not_a_command():
    assert parse("Commanding officers were there", settings.COMMAND_TRIGGERS) is None
    assert parse("Tell me a joke", settings.COMMAND_TRIGGERS) is None


def test_english_outcomes_and_localised_sites(command_effects, ui_language):
    ui_language("en")
    actions = Actions()
    assert actions.run(Command("open", "calculator")).message == "⚡ Opening calculator"
    assert command_effects.started[-1] == "calc.exe"
    out = actions.run(Command("search", "Cervantes", where="wikipedia"))
    assert out.message == "🔎 Searching Wikipedia: Cervantes"
    assert command_effects.urls[-1].startswith("https://en.wikipedia.org/")
    assert actions.run(Command("music", "to study", where="genre")).message == \
        "🎵 Playing the Lofi Girl live stream"
    assert actions.run(Command("media", "next")).message == "⏭ Next"
    out = actions.run(Command("open", "nonexistent thing"))
    assert not out.ok and "commands.json" in out.message and "know" in out.message


def test_spanish_sites_stay_spanish(command_effects):
    Actions().run(Command("search", "Cervantes", where="wikipedia"))
    assert command_effects.urls[-1].startswith("https://es.wikipedia.org/")


def test_menu_and_ai_vocabulary_in_english(ui_language):
    ui_language("en")
    sections = dict(catalog({"intranet": "https://x"}, {}))
    assert "💻 Apps and folders" in sections and "⭐ My commands" in sections
    assert ("Calculator", "abre calculadora") in sections["💻 Apps and folders"]
    assert ("⏭ Next", "siguiente") in sections["⏯ Media"]
    assert search_examples()[0].startswith("search <anything>")
    vocabulary = vocabulary_for_ai({"intranet": "https://x"}, {})
    assert vocabulary.startswith("open <site or app>") and "intranet" in vocabulary
    # Every English form the AI is told about is something the parser accepts.
    for line in ("open calculator", "search how tall is everest",
                 "search youtube for cat videos", "play lofi music", "volume down"):
        assert parse(line, require_trigger=False).kind != "unknown", line


# ── AI prompts per language ──────────────────────────────────────────────────


def test_polish_prompt_in_english(ui_language):
    ui_language("en")
    msgs = build_messages("what time is it?", "a fondo")
    assert "<dictation>" in msgs[0]["content"] and "Monday" in msgs[1]["content"]
    assert msgs[-1] == {"role": "user", "content": "<dictation>what time is it?</dictation>"}
    assert postprocess("<dictation>Hi.</dictation>") == "Hi."
    assert postprocess("Corrected text: Hi.") == "Hi."


def test_command_prompt_in_english(ui_language):
    ui_language("en")
    msgs = build_command_messages("I need to check my email", "VOCAB")
    assert "NONE" in msgs[0]["content"] and "VOCAB" in msgs[0]["content"]
    assert {"role": "assistant", "content": "open gmail"} in msgs


def test_guard_reasons_in_english(ui_language):
    ui_language("en")
    assert guard.check("Hello there, how are you?", "I'm sorry, I can't help with that.") == \
        "the AI refused"
    assert guard.check("x", "") == "empty answer"


def test_guard_ignores_english_fillers(ui_language):
    ui_language("en")
    original = "Well, basically, I actually think the meeting is on Tuesday, you know, honestly."
    assert guard.check(original, "I think the meeting is on Tuesday.", "a fondo") is None


def test_rules_keep_grammatical_english_doubles():
    from src.llm import clean

    assert clean("I know that that works") == "I know that that works"
    assert clean("she had had enough") == "she had had enough"
    assert clean("the the meeting") == "the meeting"


# ── Live switch in the window ────────────────────────────────────────────────


def _cascade(menu, label):
    i = next(i for i in range(menu.index("end") + 1)
             if menu.type(i) == "cascade" and menu.entrycget(i, "label") == label)
    return menu.nametowidget(menu.entrycget(i, "menu"))


@pytest.mark.gui
def test_menu_switches_language_live_and_saves_it(env, data_dir):
    def scenario(app):
        yield 0.3
        assert app._record_btn.cget("text") == "● Grabar"
        menu = app._build_command_menu()
        languages = _cascade(menu, "🌐  Idioma / Language")
        english = next(i for i in range(languages.index("end") + 1)
                       if languages.entrycget(i, "label") == "English")
        languages.invoke(english); yield 0.1
        assert i18n.get_language() == "en"
        assert app._record_btn.cget("text") == "● Record"
        assert app._paste_switch.cget("text") == "Paste"
        assert app._polish_switch.cget("text") == "Polish"
        assert app._copy_btn.cget("text") == "Copy"
        assert status(app) == "Language: English"
        menu.destroy()
        menu = app._build_command_menu()                          # rebuilt in English
        assert menu.entrycget(menu.index("end"), "label").startswith("FLUXUS v")
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)
                  if menu.type(i) not in ("separator",)]
        assert "🔄  Check for updates" in labels or "🚀  Start with Windows" in labels
        menu.destroy()
        assert Prefs().get("ui_language") == "en"

    env.run(scenario)


@pytest.mark.gui
def test_saved_english_starts_in_english(env, data_dir):
    Prefs().update(ui_language="en")

    def scenario(app):
        yield 0.3
        assert app._record_btn.cget("text") == "● Record"
        assert status(app).startswith("Ready (CPU · small)")
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert status(app) == "✓ Copied to clipboard"

    env.run(scenario)
