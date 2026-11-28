"""Voice commands: parsing, actions, and wiring through main(). The browser,
program starts and media keys are fakes (conftest.command_effects)."""

import json

import pytest

from config import settings
from src.commands import Actions, Command, load_user_commands, parse
from src.commands.actions import SITES

# ── Parsing ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("text, expected", [
    ("Comando, abre YouTube.", Command("open", "youtube", spoken="abre YouTube", raw="youtube")),
    ("Comando: ábreme el Gmail", Command("open", "gmail", spoken="ábreme el Gmail", raw="el gmail")),
    ("comando abre github.com", Command("open", "github.com", spoken="abre github.com", raw="github.com")),
    ("Comando, por favor abre Spotify", Command("open", "spotify", spoken="por favor abre Spotify",
                                                raw="spotify")),
    ("Comando, busca recetas de paella valenciana.",
     Command("search", "recetas de paella valenciana", spoken="busca recetas de paella valenciana")),
    ("Comando, busca en YouTube tutoriales de Python",
     Command("search", "tutoriales de Python", where="youtube",
             spoken="busca en YouTube tutoriales de Python")),
    ("Comando, busca qué tiempo hará en Málaga",       # "en" inside the query isn't a site
     Command("search", "qué tiempo hará en Málaga", spoken="busca qué tiempo hará en Málaga")),
    ("Comando: pausa.", Command("media", "play_pause", spoken="pausa")),
    ("Comando, sube el volumen.", Command("media", "volume_up", spoken="sube el volumen")),
    ("Comando, siguiente canción", Command("media", "next", spoken="siguiente canción")),
    ("Comandos, silencio", Command("media", "mute", spoken="silencio")),
    ("Comando, haz la cena", Command("unknown", spoken="haz la cena")),
    ("Comando.", Command("unknown")),
])
def test_parse(text, expected):
    assert parse(text, ("comando", "comandos")) == expected


@pytest.mark.parametrize("text", [
    "Te mando el comando mañana.",           # trigger word not at the start
    "Comandante, abre fuego.",               # a longer word that starts like it
    "Abre YouTube.",                         # no trigger: ordinary dictation
    "",
])
def test_ordinary_dictation_is_not_a_command(text):
    assert parse(text, ("comando", "comandos")) is None


def test_custom_trigger_word():
    assert parse("Fluxus, abre YouTube", ("fluxus",)).arg == "youtube"
    assert parse("Comando, abre YouTube", ("fluxus",)) is None


# ── Actions ──────────────────────────────────────────────────────────────────

def run(text, actions=None):
    return (actions or Actions()).run(parse(text, ("comando",)))


def test_open_builtin_site(command_effects):
    out = run("Comando, abre YouTube")
    assert out.ok and out.message == "⚡ Abriendo youtube"
    assert command_effects.urls == [SITES["youtube"]]


@pytest.mark.parametrize("text, url", [
    ("Comando, abre elpais.com", "https://elpais.com"),
    ("Comando, abre el país punto com", "https://elpais.com"),   # article is part of it
    ("Comando, abre github punto com", "https://github.com"),
])
def test_open_spoken_domain(command_effects, text, url):
    assert run(text).ok and command_effects.urls == [url]


@pytest.mark.parametrize("text, url", [
    ("Comando, busca recetas de paella", "https://www.google.com/search?q=recetas+de+paella"),
    ("Comando, busca en YouTube lo-fi & jazz",
     "https://www.youtube.com/results?search_query=lo-fi+%26+jazz"),   # query is URL-encoded
    ("Comando, busca en Wikipedia Cervantes", "https://es.wikipedia.org/w/index.php?search=Cervantes"),
])
def test_search(command_effects, text, url):
    assert run(text).ok and command_effects.urls == [url]


@pytest.mark.parametrize("text, keys", [
    ("Comando, pausa", [0xB3]),
    ("Comando, siguiente", [0xB0]),
    ("Comando, anterior", [0xB1]),
    ("Comando, sube el volumen", [0xAF] * 5),
    ("Comando, baja el volumen", [0xAE] * 5),
    ("Comando, silencio", [0xAD]),
])
def test_media_keys(command_effects, text, keys):
    assert run(text).ok and command_effects.keys == keys


def test_unknown_target_and_command_do_nothing(command_effects):
    out = run("Comando, abre el cajón mágico")
    assert not out.ok and "commands.json" in out.message
    out = run("Comando, haz la cena")
    assert not out.ok and out.message == "Comando no reconocido: «haz la cena»"
    assert command_effects.urls == command_effects.started == command_effects.keys == []


def test_dictated_text_is_never_run_as_a_program(command_effects):
    # Without a commands.json entry, a program-looking target is just "unknown".
    for text in ("Comando, abre cmd.exe", "Comando, abre C:/Windows/System32/cmd.exe",
                 "Comando, abre powershell"):
        assert not run(text).ok
    assert command_effects.started == [] and command_effects.urls == []


def test_user_aliases(tmp_path, command_effects):
    f = tmp_path / "commands.json"
    f.write_text(json.dumps({"open": {
        "Spotify": "C:/Spotify/Spotify.exe",          # overrides the built-in web site
        "Mi Intranet": "https://intranet.local",
        "roto": 42,                                   # invalid → ignored
    }}), encoding="utf-8")
    aliases = load_user_commands(f)
    assert aliases == {"spotify": "C:/Spotify/Spotify.exe", "mi intranet": "https://intranet.local"}
    actions = Actions(aliases)
    assert run("Comando, abre Spotify", actions).ok
    assert run("Comando, abre mi intranet", actions).ok
    assert command_effects.started == ["C:/Spotify/Spotify.exe"]
    assert command_effects.urls == ["https://intranet.local"]


@pytest.mark.parametrize("content", ["{not json", "[1, 2]", '{"open": "x"}'])
def test_broken_commands_file_is_ignored(tmp_path, content):
    f = tmp_path / "commands.json"
    f.write_text(content, encoding="utf-8")
    assert load_user_commands(f) == {}
    assert load_user_commands(tmp_path / "missing.json") == {}


def test_action_failure_is_reported_not_raised(command_effects, monkeypatch):
    from src.commands import actions as actions_mod

    def boom(path):
        raise OSError("not found")

    monkeypatch.setattr(actions_mod, "_start_file", boom)
    out = run("Comando, abre calculadora", Actions({"calculadora": "calc.exe"}))
    assert not out.ok and out.message.startswith("No se pudo")


def test_example_file_is_valid():
    from pathlib import Path

    example = Path(__file__).resolve().parent.parent / "commands.example.json"
    aliases = load_user_commands(example)
    assert "calculadora" in aliases and "bloc de notas" in aliases


# ── Through main(): commands are run, never pasted ───────────────────────────

from tests.test_pipeline import env  # noqa: E402,F401 (fixture)


@pytest.mark.gui
def test_command_runs_instead_of_pasting(env, command_effects):
    def scenario(app):
        yield 0.3
        env.stt.text = "Comando, abre YouTube."
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert command_effects.urls == [SITES["youtube"]]
        assert env.deliveries == []                                   # nothing pasted/copied
        assert app._status_label.cget("text") == "⚡ Abriendo youtube"
        assert app._current_transcript == "Comando, abre YouTube."   # shown for reference
        assert app._state == "idle"

    env.run(scenario)


@pytest.mark.gui
def test_unrecognised_command_is_not_pasted_either(env, command_effects):
    def scenario(app):
        yield 0.3
        env.stt.text = "Comando, haz la cena."
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert env.deliveries == [] and command_effects.urls == []
        assert app._status_label.cget("text") == "✗ Comando no reconocido: «haz la cena»"

    env.run(scenario)


@pytest.mark.gui
def test_user_commands_file_is_read_live(env, command_effects):
    def scenario(app):
        yield 0.3
        (settings.APP_DIR / "commands.json").write_text(
            json.dumps({"open": {"notas": "notepad.exe"}}), encoding="utf-8")
        env.stt.text = "Comando, abre notas"                          # added while running
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert command_effects.started == ["notepad.exe"]

    env.run(scenario)


@pytest.mark.gui
def test_ordinary_dictation_still_pasted_and_commands_can_be_disabled(env, command_effects, monkeypatch):
    def scenario(app):
        yield 0.3
        env.stt.text = "Te mando el comando mañana."
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert env.deliveries[-1][0] == "Te mando el comando mañana."
        monkeypatch.setattr(settings, "COMMANDS_ENABLED", False)
        env.stt.text = "Comando, abre YouTube."
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert env.deliveries[-1][0] == "Comando, abre YouTube."      # pasted as text
        assert command_effects.urls == []

    env.run(scenario)


# ── ⚡ Command mode: every dictation is an order ─────────────────────────────

@pytest.mark.parametrize("text, kind, arg", [
    ("Abre YouTube.", "open", "youtube"),
    ("Pausa.", "media", "play_pause"),
    ("Busca en YouTube tutoriales de Python", "search", "tutoriales de Python"),
    ("Comando, abre Gmail", "open", "gmail"),          # saying the trigger anyway is fine
    ("Hola, ¿qué tal?", "unknown", ""),
])
def test_parse_without_trigger_in_command_mode(text, kind, arg):
    cmd = parse(text, ("comando",), require_trigger=False)
    assert (cmd.kind, cmd.arg) == (kind, arg)


def test_empty_text_is_never_a_command():
    assert parse("", ("comando",), require_trigger=False) is None


@pytest.mark.gui
def test_command_mode_runs_orders_without_trigger_and_persists(env, command_effects, data_dir):
    from src.prefs import Prefs

    def first(app):
        yield 0.3
        app._toggle_command_mode()
        assert app.command_mode and app._record_btn.cget("text") == "⚡ Ordenar"
        env.stt.text = "Abre YouTube."
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert command_effects.urls == [SITES["youtube"]] and env.deliveries == []
        env.stt.text = "Hola, ¿qué tal?"                 # not an order → reported, not pasted
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert env.deliveries == []
        assert app._status_label.cget("text").startswith("✗ Comando no reconocido")

    env.run(first)
    assert Prefs().get("command_mode") is True

    def second(app):
        yield 0.3
        assert app.command_mode and app._record_btn.cget("text") == "⚡ Ordenar"
        app._toggle_command_mode()                       # back to dictation
        env.stt.text = "Abre YouTube."
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.6
        assert env.deliveries[-1][0] == "Abre YouTube."  # pasted as text again
        assert app._record_btn.cget("text") == "● Grabar"

    env.run(second)
    assert Prefs().get("command_mode") is False


@pytest.mark.gui
def test_command_mode_recolours_both_views(env):
    import src.ui.app as app_mod

    def scenario(app):
        yield 0.2
        app.set_command_mode(True)
        assert app._record_btn.cget("fg_color") == app_mod._CLR_COMMAND
        assert app._compact_look()[2] == "⚡"
        app._toggle_record(); yield 0.05
        assert app._record_btn.cget("fg_color") == app_mod._CLR_COMMAND_REC
        assert app._compact_look()[2] == "■"
        app._toggle_record(); yield 0.8
        app.set_command_mode(False)
        assert app._record_btn.cget("fg_color") == app_mod._CLR_IDLE
        assert app._compact_look()[2] == "●"

    env.run(scenario)
