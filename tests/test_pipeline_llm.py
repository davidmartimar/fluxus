"""AI polishing wired through main(): real UI + pipeline, fake STT/recorder and a
fake OpenAI-compatible server. No real AI server is ever contacted (conftest)."""

import pytest

import main
from config import settings
from src.prefs import Prefs
from tests.helpers import FakeLLMServer
from tests.test_pipeline import env, recorder, status  # noqa: F401 (fixture + helpers)

pytestmark = pytest.mark.gui

DICTATED = "Eh, funciona súper, súper guay, que que lo sepas."
RULES_ONLY = "Funciona súper, súper guay, que lo sepas."      # after basic cleanup
POLISHED = "Funciona súper guay, que lo sepas."


@pytest.fixture
def llm(monkeypatch):
    server = FakeLLMServer(reply=lambda text: text.replace("súper, súper", "súper"))
    monkeypatch.setattr(settings, "LLM_LOCAL_CANDIDATES", [("Fake", server.url)])
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 1.0)
    yield server
    server.close()


def ai_text(app):
    return app._ai_btn.cget("text")


def dictate(app, env):
    env.stt.text = DICTATED
    app._toggle_record()
    yield 0.1
    app._toggle_record()
    yield 0.9


def test_dictation_is_cleaned_then_polished(env, llm):
    def scenario(app):
        yield 0.4
        assert ai_text(app) == "🧠 Fake · model-a ▾"
        yield from dictate(app, env)
        assert app._current_transcript == POLISHED
        assert env.deliveries[-1][0] == POLISHED
        assert status(app) == "✓ Copiado al portapapeles"
        # The AI received the rule-cleaned text, marked as dictation.
        assert llm.chats[-1]["messages"][-1]["content"] == f"<dictado>{RULES_ONLY}</dictado>"

    env.run(scenario)


def test_model_is_warmed_up_at_start(env, llm):
    def scenario(app):
        yield 0.5
        assert any(r.get("max_tokens") == 1 for r in llm.requests)

    env.run(scenario)


def test_ai_answering_instead_of_cleaning_is_discarded(env, llm):
    llm.reply = "¡Me alegro de que funcione! ¿Quieres que te explique los siguientes pasos?"

    def scenario(app):
        yield 0.4
        yield from dictate(app, env)
        assert app._current_transcript == RULES_ONLY                  # your words, not its answer
        assert status(app) == "✓ Copiado al portapapeles · sin pulir"

    env.run(scenario)


def test_slow_ai_falls_back_in_time(env, llm):
    llm.reply = ("sleep", 2.0, POLISHED)

    def scenario(app):
        yield 0.4
        env.stt.text = DICTATED
        app._toggle_record(); yield 0.1
        app._toggle_record(); yield 1.6                               # 1 s timeout + margin
        assert app._current_transcript == RULES_ONLY and app._state == "idle"

    env.run(scenario)


def test_polish_switch_off_skips_ai(env, llm):
    def scenario(app):
        yield 0.4
        app._polish_switch.deselect(); app._on_polish_toggled()
        before = len(llm.chats)
        yield from dictate(app, env)
        assert app._current_transcript == RULES_ONLY                  # basic cleanup still on
        assert len(llm.chats) == before                               # no AI call

    env.run(scenario)


def test_model_choice_and_switch_persist(env, llm, data_dir):
    def first(app):
        yield 0.4
        app._on_ai_chosen("Fake · model-b")
        app._polish_switch.deselect(); app._on_polish_toggled()
        yield 0.1

    env.run(first)
    assert Prefs().get("llm_choice") == ["Fake", "model-b"]
    assert Prefs().get("polish") is False

    def second(app):
        yield 0.4
        assert ai_text(app) == "🧠 Fake · model-b ▾"
        assert app.polish is False and not app._polish_switch.get()

    env.run(second)


def test_no_ai_found_then_click_searches_again(env, monkeypatch):
    def scenario(app):
        yield 0.4
        assert ai_text(app) == "🧠 Sin IA local · clic para buscar"
        server = FakeLLMServer()
        try:
            monkeypatch.setattr(settings, "LLM_LOCAL_CANDIDATES", [("Fake", server.url)])
            app._expand_ai_picker(); yield 0.5                        # click → rescan
            assert ai_text(app) == "🧠 Fake · model-a ▾"
            assert not app._ai_combo.winfo_ismapped()
            app._expand_ai_picker(); yield 0.05                       # now it opens the list
            assert app._ai_combo.winfo_ismapped()
            assert app._ai_combo.cget("values") == ["Fake · model-a", "Fake · model-b"]
        finally:
            server.close()

    env.run(scenario)


def test_lm_studio_on_a_non_default_port_is_found_via_lms_status(env, monkeypatch):
    """Bionic's LM Studio server listens on 1235, not 1234: the port must come from
    `lms status`, not from the default candidate list."""
    server = FakeLLMServer()
    monkeypatch.setattr(main, "_lms_path", lambda: "C:/lms.exe")
    monkeypatch.setattr(main, "_lmstudio_url", lambda: server.url)   # "Server: ON (port: N)"
    monkeypatch.setattr(settings, "LLM_LOCAL_CANDIDATES",
                        [("LM Studio", "http://127.0.0.1:9/v1")])      # default port: nothing

    def scenario(app):
        yield 0.5
        assert ai_text(app) == "🧠 LM Studio · model-a ▾"

    try:
        env.run(scenario)
    finally:
        server.close()


def test_lm_studio_off_is_offered_and_started_on_click(env, monkeypatch):
    started = []
    server_box = {}

    def fake_start():
        server_box["s"] = FakeLLMServer()           # comes up on a random port…
        started.append(True)
        return True

    # …which only `lms status` knows about, once the server is on.
    monkeypatch.setattr(main, "_lmstudio_url", lambda: server_box["s"].url if started else "")
    monkeypatch.setattr(main, "_lms_path", lambda: "C:/lms.exe")
    monkeypatch.setattr(main, "_start_lmstudio_server", fake_start)

    def scenario(app):
        yield 0.4
        assert ai_text(app) == "🧠 LM Studio apagado · clic para encender"
        assert started == []                                          # never without a click
        app._expand_ai_picker(); yield 0.6
        assert started == [True]
        assert ai_text(app) == "🧠 LM Studio · model-a ▾"

    try:
        env.run(scenario)
    finally:
        if "s" in server_box:
            server_box["s"].close()


def test_cleanup_level_toggle_is_used_and_persisted(env, llm, data_dir):
    def first(app):
        yield 0.4
        assert app._level_btn.cget("text") == "Suave"
        yield from dictate(app, env)
        assert "corrector" in llm.chats[-1]["messages"][0]["content"]
        app._toggle_polish_level()
        assert app._level_btn.cget("text") == "A fondo"
        yield from dictate(app, env)
        assert "QUITAR" in llm.chats[-1]["messages"][0]["content"]

    env.run(first)
    assert Prefs().get("polish_level") == "a fondo"

    def second(app):
        yield 0.3
        assert app.polish_level == "a fondo" and app._level_btn.cget("text") == "A fondo"

    env.run(second)
