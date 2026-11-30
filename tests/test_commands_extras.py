"""Voice-command extras: music, Windows apps, site-at-the-end searches, the ☰ menu,
and AI interpretation of free-form orders. Browser, program starts and media keys
are fakes (conftest.command_effects); the AI is a fake local server."""

import json

import pytest

from config import settings
from src.commands import Actions, load_user_commands, parse
from src.commands.actions import SITES, STARTER_FILE, catalog, vocabulary_for_ai
from tests.helpers import FakeLLMServer
from tests.test_pipeline import env  # noqa: F401 (fixture)


# ── More commands ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text, kind, arg, where", [
    ("Pon música lofi", "music", "lofi", "genre"),
    ("Ponme a Rosalía", "music", "Rosalía", ""),
    ("Reproduce música de Bad Bunny", "music", "Bad Bunny", "genre"),
    ("Toca algo de jazz", "music", "jazz", "genre"),
    ("Pon música", "media", "play_pause", ""),                   # alone = resume playback
    ("Busca gatos graciosos en YouTube", "search", "gatos graciosos", "youtube"),
    ("Busca en Google recetas de paella", "search", "recetas de paella", "google"),
    ("Busca recetas en Google", "search", "recetas", "google"),
    ("Busca en internet el tiempo en Málaga", "search", "el tiempo en Málaga", ""),
    ("Busca la torre Eiffel en Google Maps", "search", "la torre Eiffel", "maps"),
    ("Busca qué tiempo hará en Málaga", "search", "qué tiempo hará en Málaga", ""),  # not a site
])
def test_parse_extras(text, kind, arg, where):
    cmd = parse(text, require_trigger=False)
    assert (cmd.kind, cmd.arg, cmd.where) == (kind, arg, where)


@pytest.mark.parametrize("text, url", [
    ("Pon música lofi", "https://www.youtube.com/@LofiGirl/live"),
    ("Ponme a Rosalía", "https://www.youtube.com/results?search_query=Rosal%C3%ADa"),
    ("Abre WhatsApp Web", "https://web.whatsapp.com"),
    ("Abre Outlook", "https://outlook.live.com"),
    ("Abre Claude", "https://claude.ai"),
    ("Abre YouTube Music", "https://music.youtube.com"),
    ("Busca en Google recetas", "https://www.google.com/search?q=recetas"),
])
def test_new_sites_and_music(command_effects, text, url):
    out = Actions().run(parse(text, require_trigger=False))
    assert out.ok and command_effects.urls == [url]


@pytest.mark.parametrize("text, target", [
    ("Abre la calculadora", "calc.exe"),
    ("Abre el bloc de notas", "notepad.exe"),
    ("Abre descargas", "shell:Downloads"),
    ("Abre la configuración", "ms-settings:"),
])
def test_windows_apps_from_a_fixed_list(command_effects, text, target):
    assert Actions().run(parse(text, require_trigger=False)).ok
    assert command_effects.started == [target]


def test_music_favourites_play_directly(command_effects):
    actions = Actions()
    actions.user_music = {"lofi": "https://youtu.be/LOFI"}
    out = actions.run(parse("Pon música lofi", require_trigger=False))
    assert out.ok and command_effects.urls == ["https://youtu.be/LOFI"]


def test_understood_flag_tells_when_to_ask_the_ai():
    a = Actions()
    assert a.run(parse("Abre YouTube", require_trigger=False)).understood
    assert not a.run(parse("Abre el cajón mágico", require_trigger=False)).understood
    assert not a.run(parse("hola qué tal", require_trigger=False)).understood


def test_every_menu_entry_runs(command_effects):
    actions = Actions({"intranet": "https://intranet.local"})
    actions.user_music = {"mi lista": "https://youtu.be/LIST"}
    for section, items in catalog(actions.user_commands, actions.user_music):
        for label, say in items:
            out = actions.run(parse(say, require_trigger=False))
            assert out.ok, (section, label, say, out.message)


def test_ai_vocabulary_lists_sites_apps_and_user_aliases():
    vocab = vocabulary_for_ai({"intranet": "x"}, {"mi lista": "y"})
    for word in ("youtube", "whatsapp web", "calculadora", "intranet", "mi lista", "pausa",
                 "busca en <youtube"):
        assert word in vocab


def test_starter_file_is_valid_and_adds_no_aliases(tmp_path):
    f = tmp_path / "commands.json"
    f.write_text(STARTER_FILE, encoding="utf-8")
    json.loads(STARTER_FILE)
    assert load_user_commands(f) == {} and load_user_commands(f, "music") == {}


def test_underscore_keys_are_comments(tmp_path):
    f = tmp_path / "commands.json"
    f.write_text(json.dumps({"open": {"_info": "x", "notas": "notepad.exe"}}), encoding="utf-8")
    assert load_user_commands(f) == {"notas": "notepad.exe"}


# ── AI interpretation of free-form orders (Pulir on) ─────────────────────────

ANSWERS = {
    "me apetece algo tranquilo para estudiar": "pon musica lofi",
    "me apetece ver tutoriales de cocina": "<think>…</think>busca en youtube tutoriales de cocina",
    "abre lo que sea peligroso": "abre cmd.exe",
    "dime un chiste": "NINGUNA",
}


@pytest.fixture
def ai_server(monkeypatch):
    server = FakeLLMServer(reply=lambda text: ANSWERS.get(text.lower().rstrip("."), "NINGUNA"))
    monkeypatch.setattr(settings, "LLM_LOCAL_CANDIDATES", [("Fake", server.url)])
    yield server
    server.close()


def test_polisher_interpret_command(ai_server):
    from src.llm import Polisher

    p = Polisher()
    p.refresh()
    assert p.interpret_command("me apetece algo tranquilo para estudiar", "VOCAB") == "pon musica lofi"
    assert p.interpret_command("me apetece ver tutoriales de cocina", "VOCAB") == \
        "busca en youtube tutoriales de cocina"                          # <think> stripped
    assert p.interpret_command("dime un chiste", "VOCAB") == ""
    system = ai_server.chats[-1]["messages"][0]["content"]
    assert "NINGUNA" in system and "VOCAB" in system


@pytest.mark.gui
def test_free_form_order_is_interpreted_by_the_ai(env, command_effects, ai_server):
    # The normal parser can't map this request to any command; the AI can.
    assert not Actions().run(parse("Me apetece algo tranquilo para estudiar",
                                   require_trigger=False)).understood

    def scenario(app):
        yield 0.4
        app.set_command_mode(True)
        env.stt.text = "Me apetece algo tranquilo para estudiar."
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.8
        assert command_effects.urls == ["https://www.youtube.com/@LofiGirl/live"]
        assert app._status_label.cget("text") == "🧠 🎵 Poniendo el directo de Lofi Girl"
        assert env.deliveries == []

    env.run(scenario)


@pytest.mark.gui
def test_ai_cannot_make_fluxus_run_anything_unsafe(env, command_effects, ai_server):
    def scenario(app):
        yield 0.4
        app.set_command_mode(True)
        env.stt.text = "Abre lo que sea peligroso."          # AI answers "abre cmd.exe"
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.8
        assert command_effects.urls == command_effects.started == []
        assert app._status_label.cget("text").startswith("✗")

    env.run(scenario)


@pytest.mark.gui
def test_no_ai_interpretation_when_polish_is_off(env, command_effects, ai_server):
    def scenario(app):
        yield 0.4
        app.set_command_mode(True)
        app._polish_switch.deselect(); app._on_polish_toggled()
        before = len(ai_server.chats)
        env.stt.text = "Me apetece algo tranquilo para estudiar."
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 0.8
        assert len(ai_server.chats) == before and command_effects.urls == []

    env.run(scenario)


# ── ☰ menu ───────────────────────────────────────────────────────────────────

@pytest.mark.gui
def test_command_menu_lists_and_runs_commands(env, command_effects):
    def scenario(app):
        yield 0.3
        (settings.APP_DIR / "commands.json").write_text(
            json.dumps({"open": {"intranet": "https://intranet.local"}}), encoding="utf-8")
        menu = app._build_command_menu()
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)
                  if menu.type(i) in ("cascade", "command")]
        assert "🌐 Webs" in labels and "⭐ Mis comandos" in labels
        assert "✏  Editar mis comandos…" in labels
        assert any("busca en YouTube" in lbl for lbl in labels)        # examples shown
        webs_index = next(i for i in range(menu.index("end") + 1)
                          if menu.type(i) == "cascade" and menu.entrycget(i, "label") == "🌐 Webs")
        webs = menu.nametowidget(menu.entrycget(webs_index, "menu"))
        webs.invoke(0)                                                 # "YouTube"
        yield 0.3
        assert command_effects.urls == [SITES["youtube"]]
        assert app._status_label.cget("text") == "⚡ Abriendo youtube"
        menu.destroy()

    env.run(scenario)


@pytest.mark.gui
def test_edit_my_commands_creates_starter_and_opens_it(env, command_effects):
    def scenario(app):
        yield 0.3
        f = settings.APP_DIR / "commands.json"
        assert not f.exists()
        app.on_edit_commands(); yield 0.3
        assert f.exists() and command_effects.started == [str(f)]
        assert load_user_commands(f) == {}

    env.run(scenario)


# ── Music that plays, not just a search page ─────────────────────────────────

@pytest.mark.parametrize("text", ["Pon música lofi", "Pon música para estudiar",
                                  "Ponme algo de lofi", "Pon música para concentrarme"])
def test_curated_live_streams(command_effects, text):
    out = Actions().run(parse(text, require_trigger=False))
    assert out.ok and out.message == "🎵 Poniendo el directo de Lofi Girl"
    assert command_effects.urls == ["https://www.youtube.com/@LofiGirl/live"]
    assert command_effects.fetches == []                      # no lookup needed


def test_style_plays_first_live_stream(command_effects):
    command_effects.youtube = {"sp=EgJAAQ": "LIVEJAZZ001"}      # live-filtered search
    out = Actions().run(parse("Pon música jazz", require_trigger=False))
    assert out.message == "🎵 Poniendo música jazz"
    assert command_effects.urls == ["https://www.youtube.com/watch?v=LIVEJAZZ001"]
    assert "jazz+music" in command_effects.fetches[0]


def test_style_without_live_stream_plays_first_video(command_effects):
    fetched = []

    def fetch(url):                                            # no live stream for it
        fetched.append(url)
        return "" if "sp=EgJAAQ" in url else '{"videoId":"JAZZVIDEO01"}'

    Actions(fetch_html=fetch).run(parse("Pon música jazz", require_trigger=False))
    assert command_effects.urls == ["https://www.youtube.com/watch?v=JAZZVIDEO01"]
    assert len(fetched) == 2 and "sp=EgJAAQ" in fetched[0]     # live tried first


def test_artist_plays_first_video_as_a_mix(command_effects):
    command_effects.youtube = {"Rosal%C3%ADa": "ROSALIA0001"}
    out = Actions().run(parse("Ponme a Rosalía", require_trigger=False))
    assert out.message == "🎵 Poniendo Rosalía"
    assert command_effects.urls == ["https://www.youtube.com/watch?v=ROSALIA0001&list=RDROSALIA0001"]


def test_youtube_unreachable_falls_back_to_search(command_effects):
    def offline(url):
        raise OSError("no network")
    out = Actions(fetch_html=offline).run(parse("Ponme a Rosalía", require_trigger=False))
    assert out.ok and out.message.startswith("🎵 Buscando en YouTube")
    assert command_effects.urls == ["https://www.youtube.com/results?search_query=Rosal%C3%ADa"]


def test_favourite_link_beats_curated_stream(command_effects):
    actions = Actions()
    actions.user_music = {"lofi": "https://youtu.be/MYLOFI"}
    actions.run(parse("Pon música lofi", require_trigger=False))
    assert command_effects.urls == ["https://youtu.be/MYLOFI"]


def test_news_opens_the_spanish_edition(command_effects):
    Actions().run(parse("Abre noticias", require_trigger=False))
    assert command_effects.urls == ["https://news.google.com/?hl=es&gl=ES&ceid=ES:es"]
