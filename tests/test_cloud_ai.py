"""Cloud AI providers (OpenAI, Claude, Gemini, custom): request shapes, encrypted API
keys, the ⚙ AI page and the 🧠 row. Every "cloud" here is a FakeLLMServer on
127.0.0.1 — no real provider is ever contacted (conftest blocks the rest)."""

import dataclasses
import sys

import pytest

from config import settings
from src import secret_store, user_settings
from src.llm import client, providers
from src.llm.polish import Polisher, build_messages
from src.prefs import Prefs
from tests.helpers import FakeLLMServer
from tests.test_llm import fake_llm  # noqa: F401 (fixture)
from tests.test_pipeline import env, status  # noqa: F401 (fixture)

CLAUDE_MODELS = ("claude-opus-5-5", "claude-haiku-5-5", "claude-sonnet-5-5")
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")


@pytest.fixture(autouse=True)
def fresh_anthropic_memory():
    client._ANTHROPIC_DROPPED.clear()
    yield
    client._ANTHROPIC_DROPPED.clear()


@pytest.fixture
def as_cloud(monkeypatch):
    """Treat the 127.0.0.1 fake servers as remote APIs."""
    monkeypatch.setattr(client.LLMServer, "is_local", property(lambda self: False))


def point_provider(monkeypatch, key: str, url: str) -> None:
    """Send a provider's requests to a fake server instead of the real API."""
    patched = dict(providers.PROVIDERS)
    patched[key] = dataclasses.replace(providers.PROVIDERS[key], base_url=url)
    monkeypatch.setattr(providers, "PROVIDERS", patched)


@pytest.fixture
def claude(monkeypatch):
    server = FakeLLMServer(models=CLAUDE_MODELS, anthropic=True, key="sk-ant-test",
                           reply=lambda text: text.replace("súper, súper", "súper"))
    point_provider(monkeypatch, "anthropic", server.url)
    yield server
    server.close()


# ── Encrypted keys ───────────────────────────────────────────────────────────

@windows_only
def test_api_keys_are_stored_encrypted():
    stored = secret_store.protect("sk-ant-test-123")
    assert "sk-ant" not in stored
    assert secret_store.unprotect(stored) == "sk-ant-test-123"
    with pytest.raises(secret_store.SecretError):
        secret_store.unprotect("aGVsbG8=")              # not ours
    with pytest.raises(secret_store.SecretError):
        secret_store.unprotect("not base64!")


# ── Request shapes ───────────────────────────────────────────────────────────

def test_claude_uses_the_messages_api(claude):
    server = client.LLMServer("Claude", claude.url, list(CLAUDE_MODELS), "sk-ant-test", "anthropic")
    content, usage = client.chat(server, "claude-haiku-5-5", build_messages("hola"), timeout=5,
                                 max_tokens=64)
    assert content == "hola"                             # thinking blocks are skipped
    assert usage == {"prompt_tokens": 10, "completion_tokens": 5}
    body = claude.requests[-1]
    assert body["_path"] == "/v1/messages"
    assert body["_headers"]["x-api-key"] == "sk-ant-test" and body["_auth"] is None
    assert body["_headers"]["anthropic-version"] == client.ANTHROPIC_VERSION
    assert "temperature" not in body                     # current Claude models reject it
    assert body["output_config"] == {"effort": "low"} and body["thinking"] == {"type": "disabled"}
    assert body["system"] and all(m["role"] != "system" for m in body["messages"])
    assert body["max_tokens"] > 64                       # room for thinking


def test_claude_model_rejecting_disabled_thinking_is_retried_and_remembered():
    strict = FakeLLMServer(models=CLAUDE_MODELS, anthropic=True, reject_fields=("thinking",))
    try:
        server = client.LLMServer("Claude", strict.url, list(CLAUDE_MODELS), "k", "anthropic")
        assert client.chat(server, "claude-opus-5-5", build_messages("hola"), timeout=5)[0] == "hola"
        assert "thinking" in strict.requests[0] and "thinking" not in strict.requests[1]
        client.chat(server, "claude-opus-5-5", build_messages("otra"), timeout=5)
        assert len(strict.requests) == 3 and "thinking" not in strict.requests[2]
        assert strict.requests[2]["output_config"] == {"effort": "low"}
    finally:
        strict.close()


def test_cloud_openai_compatible_requests_send_no_local_only_fields(fake_llm, as_cloud):
    server = client.LLMServer("OpenAI", fake_llm.url, ["model-a"], "sk-test")
    client.chat(server, "model-a", build_messages("hola"), timeout=5)
    body = fake_llm.requests[-1]
    assert body["_auth"] == "Bearer sk-test"
    for field in ("temperature", "reasoning_effort", "chat_template_kwargs"):
        assert field not in body


def test_reasoning_models_get_max_completion_tokens(as_cloud):
    strict = FakeLLMServer(reject_fields=("max_tokens",))
    try:
        server = client.LLMServer("OpenAI", strict.url, ["model-a"], "k")
        client.chat(server, "model-a", build_messages("hola"), timeout=5, max_tokens=50)
        assert strict.requests[-1]["max_completion_tokens"] == 50
        assert "max_tokens" not in strict.requests[-1]
    finally:
        strict.close()


def test_model_lists_drop_prefixes_and_non_chat_models():
    server = FakeLLMServer(models=("models/gemini-3-flash", "gemini-2.5-flash-image",
                                   "imagen-4", "text-embedding-004", "gemini-3.1-flash-lite"))
    try:
        assert client.list_models(server.url) == ["gemini-3-flash", "gemini-3.1-flash-lite"]
    finally:
        server.close()


def test_provider_names_and_default_models():
    assert client.server_name_for("https://api.anthropic.com/v1") == "Claude"
    assert client.server_name_for(providers.PROVIDERS["gemini"].base_url) == "Gemini"
    assert providers.default_model("anthropic", list(CLAUDE_MODELS)) == "claude-haiku-5-5"
    assert providers.default_model("gemini", ["gemini-3-pro", "gemini-3-flash",
                                              "gemini-3.1-flash-lite"]) == "gemini-3.1-flash-lite"
    assert providers.default_model("openai", ["gpt-5", "gpt-5-mini"]) == "gpt-5-mini"
    assert providers.default_model("custom", ["x", "y"]) == "x"
    assert providers.default_model("openai", []) == ""


# ── Polisher with a provider ─────────────────────────────────────────────────

def test_polisher_uses_the_chosen_provider(claude, monkeypatch, as_cloud):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(settings, "LLM_API_KEY", "sk-ant-test")
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 5.0)
    p = Polisher()
    p.refresh()
    assert p.label == "Claude · claude-haiku-5-5"
    p.warmup()
    assert claude.requests == []                         # cloud: no billed warm-up
    result = p.polish("Funciona súper, súper guay.")
    assert result.used_ai and result.text == "Funciona súper guay."
    assert p.tokens_in == 10 and p.tokens_out == 5


def test_polisher_explains_why_a_provider_gave_nothing(claude, monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic")
    p = Polisher()
    p.refresh()
    assert not p.available and p.last_error == "no_key"
    monkeypatch.setattr(settings, "LLM_API_KEY", "wrong")
    p.refresh()
    assert not p.available and "401" in p.last_error
    monkeypatch.setattr(settings, "LLM_PROVIDER", "custom")
    p.refresh()
    assert p.last_error == "no_url"


def test_custom_server_uses_its_url_and_model(fake_llm, monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "custom")
    monkeypatch.setattr(settings, "LLM_BASE_URL", fake_llm.url)
    monkeypatch.setattr(settings, "LLM_MODEL", "model-b")
    p = Polisher()
    p.refresh()
    assert p.model == "model-b"


def test_ai_settings_are_validated():
    ok = {"ai_provider": "gemini", "ai_base_url": "https://openrouter.ai/api/v1", "ai_model": "x"}
    assert user_settings.clean(ok) == ok
    assert user_settings.clean({"ai_provider": "skynet", "ai_base_url": "ftp://x"}) == {}


# ── ⚙ AI page + 🧠 row (real UI) ─────────────────────────────────────────────

def ai_text(app):
    return app._ai_btn.cget("text")


@windows_only
@pytest.mark.gui
def test_choose_claude_in_settings(env, data_dir, claude, as_cloud):
    def scenario(app):
        yield 0.4
        assert ai_text(app) == "🧠 Sin IA local · clic para buscar"
        app.open_settings(); yield 0.3
        win = app._settings_window
        win._tabs.set("IA para pulir"); win._show_page("IA para pulir")
        assert not win._key_row[1].winfo_ismapped()          # local: no key row
        win._provider.set("Anthropic (Claude)"); win._render_provider(); yield 0.05
        assert win._key_row[1].winfo_ismapped() and not win._url_row[1].winfo_ismapped()
        assert "Claude" in win._privacy.cget("text")

        win._api_key.insert(0, "sk-ant-test")
        win._test_ai(); yield 0.6                              # lists the models
        assert win._test_label.cget("text") == "✓ Conectado · 3 modelos"
        assert win._ai_model.get() == "claude-haiku-5-5"
        win._ai_model.set("")                                  # keep "automatic"
        win.save(); yield 0.8

        assert app._settings_window is None
        assert settings.LLM_PROVIDER == "anthropic" and settings.LLM_API_KEY == "sk-ant-test"
        stored = Prefs().get("ai_keys")["anthropic"]
        assert "sk-ant" not in stored and secret_store.unprotect(stored) == "sk-ant-test"
        assert Prefs().get("settings") == {"ai_provider": "anthropic"}
        assert ai_text(app) == "🧠 Claude · claude-haiku-5-5 ▾"

        app.open_settings(); yield 0.3                        # the key is never shown back
        win = app._settings_window
        assert win._api_key.get() == ""
        assert win._key_hint.cget("text") == "Guardada y cifrada · escribe para cambiarla"
        win._forget_key(); win.save(); yield 0.6
        assert "anthropic" not in Prefs().get("ai_keys")
        assert ai_text(app) == "🧠 Claude: falta la clave de API · clic para ajustes"
        app._expand_ai_picker(); yield 0.2                     # the row opens ⚙
        assert app._settings_window is not None
        app._settings_window.close(); yield 0.1

    env.run(scenario)


@windows_only
@pytest.mark.gui
def test_saved_key_is_used_at_start(env, data_dir, claude, as_cloud):
    Prefs().update(settings={"ai_provider": "anthropic"},
                   ai_keys={"anthropic": secret_store.protect("sk-ant-test")})

    def scenario(app):
        yield 0.6
        assert settings.LLM_API_KEY == "sk-ant-test"
        assert ai_text(app) == "🧠 Claude · claude-haiku-5-5 ▾"

    env.run(scenario)


@pytest.mark.gui
def test_provider_that_rejects_the_key_says_so(env, data_dir, claude, monkeypatch):
    monkeypatch.setattr(settings, "LLM_API_KEY_ENV", "wrong")
    monkeypatch.setattr(settings, "LLM_API_KEY_EXPLICIT", True)
    Prefs().update(settings={"ai_provider": "anthropic"})

    def scenario(app):
        yield 0.6
        assert ai_text(app) == "🧠 Claude no responde · clic para ajustes"

    env.run(scenario)


def test_gemini_asks_for_little_thinking_and_drops_it_if_refused(as_cloud):
    strict = FakeLLMServer(reject_fields=("reasoning_effort",))
    try:
        server = client.LLMServer("Gemini", strict.url, ["model-a"], "k")
        client.chat(server, "model-a", build_messages("hola"), timeout=5)
        assert strict.requests[0]["reasoning_effort"] == "low"
        assert "reasoning_effort" not in strict.requests[-1]
    finally:
        strict.close()
