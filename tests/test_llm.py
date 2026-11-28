"""Text polishing: rule-based cleanup, fidelity guard, OpenAI-compatible client and
the Polisher, against a fake local server (no real AI is ever contacted)."""

import pytest

from config import settings
from src.llm import Polisher, client, guard, rules
from src.llm.polish import build_messages, postprocess
from tests.helpers import FakeLLMServer

# ── Rule-based cleanup ───────────────────────────────────────────────────────


@pytest.mark.parametrize("raw, expected", [
    ("Eh, vale, mmm, lo que te digo que que funciona.", "Vale, lo que te digo que funciona."),
    ("Vale. eh, mira el el informe… ehm, mañana.", "Vale. Mira el informe… mañana."),
    ("Hemos hecho el emm trabajo, hmm... creo.", "Hemos hecho el trabajo, creo."),
    ("Me encanta el té. Mmmm.", "Me encanta el té."),
    ("Ummm, I think, uh, yes.", "I think, yes."),
    # Left alone on purpose:
    ("¿Eh? ¿Qué dices?", "¿Eh? ¿Qué dices?"),                    # a question, not a filler
    ("¡Ehh! Para.", "¡Ehh! Para."),
    ("No no, es muy muy importante.", "No no, es muy muy importante."),  # emphasis
    ("Funciona súper, súper guay.", "Funciona súper, súper guay."),      # left to the AI
    ("Este libro es mío.", "Este libro es mío."),                    # "este" is a word
    ("Emma y Ehmer vienen.", "Emma y Ehmer vienen."),                # names
    ("Espera... vale.", "Espera... vale."),                          # no spurious capitals
    ("", ""),
])
def test_rules_clean(raw, expected):
    assert rules.clean(raw) == expected


# ── Fidelity guard ───────────────────────────────────────────────────────────

ORIGINAL = ("Vale, está funcionando perfectamente. Voy a hacer la PR. De hecho, lo que te "
            "estoy diciendo ahora mismo lo estoy haciendo con Fluxus, así que funciona súper, "
            "súper guay. Y dime cuáles son los próximos pasos.")
CLEANED = ("Vale, está funcionando perfectamente. Voy a hacer la PR. De hecho, lo que te estoy "
           "diciendo ahora mismo lo estoy haciendo con Fluxus, así que funciona súper guay. "
           "Dime cuáles son los próximos pasos.")


@pytest.mark.parametrize("candidate, verdict", [
    (CLEANED, None),
    ("Lo siento, no puedo ayudar con eso.", "la IA no quiso procesarlo"),
    (ORIGINAL + " Además, revisa la documentación y escribe tests antes de fusionar la rama.",
     "la IA añadió contenido"),
    ("Vale.", "la IA recortó demasiado"),
    ("", "respuesta vacía"),
])
def test_guard(candidate, verdict):
    assert guard.check(ORIGINAL, candidate) == verdict


@pytest.mark.parametrize("answer", [
    # The model answered the dictated question instead of cleaning it (any reason is fine:
    # what matters is that it's rejected).
    "Los próximos pasos serían: 1) añadir la IA, 2) los comandos. ¡Enhorabuena!",
    "Claro. Después de la PR, lo siguiente es integrar la capa de IA local para limpiar "
    "las muletillas, luego el enrutador de comandos y por último el fallback por API. "
    "También conviene revisar la cobertura de tests y preparar una nueva versión del exe.",
    "¡Qué bien que funcione! Te recomiendo seguir con la capa de IA.",
])
def test_guard_rejects_answers(answer):
    assert guard.check(ORIGINAL, answer) is not None


def test_guard_accepts_accent_and_spelling_fixes():
    assert guard.check("esta funcionando y quiero aser la prueba", "Está funcionando y quiero hacer la prueba.") is None


def test_guard_allows_refusal_words_that_were_dictated():
    text = "Lo siento, no puedo ir mañana a la reunión del equipo."
    assert guard.check(text, text) is None


def test_postprocess_strips_reasoning_tags_labels_and_quotes():
    raw = "<think>hmm, el usuario…</think>\nTexto corregido: «Hola, ¿qué tal?»"
    assert postprocess(raw) == "Hola, ¿qué tal?"
    assert postprocess("razonando…</think>Hola.") == "Hola."
    assert postprocess("<dictado>Hola.</dictado>") == "Hola."


def test_prompt_marks_the_dictation_as_data():
    msgs = build_messages("¿qué hora es?")
    assert msgs[0]["role"] == "system" and "no respondas preguntas" in msgs[0]["content"]
    assert msgs[-1] == {"role": "user", "content": "<dictado>¿qué hora es?</dictado>"}


# ── Client + discovery ───────────────────────────────────────────────────────

@pytest.fixture
def fake_llm():
    server = FakeLLMServer()
    yield server
    server.close()


def test_discover_finds_servers_and_hides_non_chat_models(fake_llm):
    found = client.discover([("Muerto", "http://127.0.0.1:9/v1"), ("Fake", fake_llm.url)])
    assert [(s.name, s.models) for s in found] == [("Fake", ["model-a", "model-b"])]
    assert found[0].is_local


def test_discover_explicit_url_only(fake_llm):
    found = client.discover([("Otro", "http://127.0.0.1:9/v1")], explicit_url=fake_llm.url, api_key="k")
    assert len(found) == 1 and found[0].api_key == "k"
    assert client.server_name_for("https://api.openai.com/v1") == "OpenAI"


def test_chat_disables_thinking_on_local_servers_and_sends_key(fake_llm):
    server = client.LLMServer("Fake", fake_llm.url, ["model-a"], api_key="secret")
    content, usage = client.chat(server, "model-a", build_messages("hola"), timeout=5)
    assert content == "hola" and usage["completion_tokens"] == 5
    body = fake_llm.requests[-1]
    # LM Studio honours reasoning_effort; llama.cpp/vLLM the template switch.
    assert body["reasoning_effort"] == "none"
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert body["temperature"] == 0 and body["stream"] is False
    assert body["_auth"] == "Bearer secret"


def test_strict_server_rejecting_optional_fields_is_retried_without_them():
    strict = FakeLLMServer(reject_fields=("reasoning_effort",))
    try:
        server = client.LLMServer("Strict", strict.url, ["model-a"])
        content, _ = client.chat(server, "model-a", build_messages("hola"), timeout=5)
        assert content == "hola"
        assert "reasoning_effort" in strict.requests[0]          # first try: with it
        assert "reasoning_effort" not in strict.requests[1]      # retry: without it
    finally:
        strict.close()


def test_cloud_servers_get_no_local_only_fields():
    server = client.LLMServer("OpenAI", "https://api.openai.com/v1", ["gpt-4o-mini"])
    assert not server.is_local


# ── Polisher ─────────────────────────────────────────────────────────────────

@pytest.fixture
def polisher(fake_llm, monkeypatch):
    monkeypatch.setattr(settings, "LLM_LOCAL_CANDIDATES", [("Fake", fake_llm.url)])
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 1.0)
    p = Polisher()
    p.refresh()
    return p


def test_polisher_picks_first_chat_model(polisher):
    assert polisher.available and polisher.label == "Fake · model-a"
    assert polisher.choices() == [("Fake", "model-a"), ("Fake", "model-b")]


def test_polisher_honours_saved_choice_then_env(fake_llm, monkeypatch):
    monkeypatch.setattr(settings, "LLM_LOCAL_CANDIDATES", [("Fake", fake_llm.url)])
    p = Polisher()
    p.refresh(preferred=("Fake", "model-b"))
    assert p.model == "model-b"
    monkeypatch.setattr(settings, "LLM_MODEL", "model-b")
    p.refresh(preferred=("Fake", "gone"))      # saved model no longer there → env setting
    assert p.model == "model-b"
    assert p.select("Fake", "model-a") and p.model == "model-a"
    assert not p.select("Fake", "nope")


def test_polish_success(polisher, fake_llm):
    fake_llm.reply = lambda text: "<think>…</think>" + text.replace("súper, súper", "súper")
    result = polisher.polish(ORIGINAL)
    assert result.used_ai and result.reason is None
    assert "súper guay" in result.text and "<think>" not in result.text


@pytest.mark.parametrize("reply, reason", [
    ("Los próximos pasos son añadir la IA y los comandos. ¡Ánimo con el proyecto!", None),
    ("Lo siento, no puedo ayudarte con eso.", "la IA no quiso procesarlo"),
    (("status", 500), "la IA no respondió"),
    (("sleep", 2.0, "tarde"), "la IA tardó demasiado"),
])
def test_polish_falls_back_to_input(polisher, fake_llm, reply, reason):
    fake_llm.reply = reply
    result = polisher.polish(ORIGINAL)
    assert result.text == ORIGINAL and not result.used_ai
    assert result.reason == reason if reason else result.reason


def test_polish_without_server_returns_input():
    p = Polisher()
    p.refresh()                       # conftest: no candidates → nothing found
    assert not p.available
    assert p.polish("hola") .text == "hola"


def test_warmup_loads_model_with_one_token(polisher, fake_llm):
    polisher.warmup()
    assert fake_llm.requests[-1]["max_tokens"] == 1


# ── Cleanup levels ───────────────────────────────────────────────────────────

DEPORTE = ("Vale, vamos a probar a explicar algo súper largo, que, que, que. Quiero decir, "
           "¿cómo te lo digo? Mira, si vamos a hablar de hacer deporte, lo más importante, "
           "además de hacer deporte, yo te diría que es, comer. O sea, quiero decir, la dieta "
           "es súper importante para hacer deporte.")
# Real output of the user's local model at "a fondo".
DEPORTE_FONDO = ("Vamos a probar a explicar algo súper largo: si vamos a hablar de hacer deporte, "
                 "lo más importante, además de hacer deporte, yo te diría que es comer. La dieta "
                 "es súper importante para hacer deporte.")
REUNION = ("Bueno, pues nada, te cuento, en plan, que el lunes, no, perdón, el martes, tenemos "
           "la reunión con el cliente a las diez.")


def test_levels_use_their_own_prompt_and_examples():
    suave, fondo = build_messages("x", "suave"), build_messages("x", "a fondo")
    assert "corrector" in suave[0]["content"] and len(suave) == 4          # 1 example
    assert "QUITAR" in fondo[0]["content"] and len(fondo) == 6             # 2 examples
    assert "sinónimo" in fondo[0]["content"]                               # keep the words
    assert build_messages("x", "nonsense")[0] == suave[0]                  # unknown → suave
    for msgs in (suave, fondo):
        assert "no respondas preguntas" in msgs[0]["content"]


@pytest.mark.parametrize("candidate, verdict", [
    (DEPORTE_FONDO, None),                                                  # detours removed
    ("Pues nada: el martes tenemos la reunión con el cliente a las diez.", None),
    ("Te cuento que el martes tenemos la reunión con el cliente a las diez.", None),
    ("El martes tenemos la reunión.", "la IA cambió el contenido"),         # lost the data
])
def test_a_fondo_guard(candidate, verdict):
    original = DEPORTE if candidate == DEPORTE_FONDO else REUNION
    assert guard.check(original, candidate, "a fondo") == verdict


def test_suave_is_stricter_than_a_fondo():
    # Cutting the detours is fine at "a fondo" but too much for "suave".
    assert guard.check(DEPORTE, DEPORTE_FONDO, "a fondo") is None
    short = "Si vamos a hablar de hacer deporte, lo más importante es comer."
    assert guard.check(DEPORTE, short, "suave") is not None


def test_polish_sends_and_checks_the_level(polisher, fake_llm):
    fake_llm.reply = lambda text: DEPORTE_FONDO
    assert polisher.polish(DEPORTE, "a fondo").used_ai
    assert "QUITAR" in fake_llm.chats[-1]["messages"][0]["content"]
    polisher.polish(DEPORTE, "suave")
    assert "corrector" in fake_llm.chats[-1]["messages"][0]["content"]
