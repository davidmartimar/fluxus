"""
Cloud AI providers selectable in the ⚙ window (or FLUXUS_LLM_PROVIDER).

"local" keeps the auto-detection of Ollama / LM Studio / llama.cpp / Jan. The others
use one server, with the user's API key:

  openai     OpenAI's chat completions API
  anthropic  Claude, through Anthropic's native Messages API (the OpenAI-compatible
             layer can't lower thinking effort and rejects `temperature` on current
             models, see client._chat_anthropic)
  gemini     Google's OpenAI-compatible endpoint
  custom     any other OpenAI-compatible URL (OpenRouter, Groq, Mistral, DeepSeek…)

Models aren't hard-coded: the list comes from the provider's /models, and the default
is the first that matches `prefer` (fast, cheap models suit dictation cleanup).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    key: str
    name: str            # shown in the 🧠 row ("Claude · claude-haiku-5-5")
    base_url: str        # "" for custom (the user gives it)
    kind: str            # "openai" (chat completions) | "anthropic" (Messages API)
    prefer: tuple[str, ...] = ()   # substrings, in order, for the default model
    keys_url: str = ""   # where to create an API key


PROVIDERS: dict[str, Provider] = {
    "openai": Provider("openai", "OpenAI", "https://api.openai.com/v1", "openai",
                       prefer=("gpt-5-mini", "gpt-4.1-mini", "gpt-4o-mini", "mini"),
                       keys_url="https://platform.openai.com/api-keys"),
    "anthropic": Provider("anthropic", "Claude", "https://api.anthropic.com/v1", "anthropic",
                          prefer=("claude-haiku-5-5", "haiku"),
                          keys_url="https://platform.claude.com/keys/api-keys"),
    "gemini": Provider("gemini", "Gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
                       "openai", prefer=("flash-lite", "flash"),
                       keys_url="https://aistudio.google.com/apikey"),
    "custom": Provider("custom", "", "", "openai"),
}
# Order in the ⚙ window.
CHOICES = ("local", "openai", "anthropic", "gemini", "custom")


def default_model(provider: str, models: list[str]) -> str:
    """The provider's preferred model among `models`, else the first one."""
    p = PROVIDERS.get(provider)
    for pattern in p.prefer if p else ():
        for m in models:
            if pattern in m.lower():
                return m
    return models[0] if models else ""
