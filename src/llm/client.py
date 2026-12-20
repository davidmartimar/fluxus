"""
Minimal client for the OpenAI-compatible chat API — the de-facto standard spoken by
Ollama, LM Studio, llama.cpp's llama-server, Jan, vLLM… and the cloud providers —
plus Anthropic's native Messages API for Claude (LLMServer.kind == "anthropic").
Uses only the standard library (no SDK).
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Optional

# Model ids that aren't chat models (embeddings, speech, images…), hidden from the picker.
_NON_CHAT = ("embed", "whisper", "tts", "rerank", "clip", "dall-e", "image", "imagen", "veo",
             "sora", "audio", "realtime", "transcribe", "moderation", "live", "computer-use",
             "aqa")
ANTHROPIC_VERSION = "2023-06-01"
# Fields a Claude model rejected (HTTP 400), so later requests don't send them again.
_ANTHROPIC_DROPPED: dict[str, set[str]] = {}


class LLMError(Exception):
    """The server couldn't be reached or returned something unusable."""


@dataclass
class LLMServer:
    name: str                     # "Ollama", "LM Studio", "OpenAI"…
    base_url: str                 # …/v1
    models: list[str] = field(default_factory=list)
    api_key: str = ""
    kind: str = "openai"          # "openai" (chat completions) | "anthropic" (Messages API)

    @property
    def is_local(self) -> bool:
        host = urllib.parse.urlparse(self.base_url).hostname or ""
        return host in ("127.0.0.1", "localhost", "::1")


def server_name_for(url: str) -> str:
    host = urllib.parse.urlparse(url).hostname or url
    if "openai.com" in host:
        return "OpenAI"
    if "anthropic.com" in host:
        return "Claude"
    if "googleapis.com" in host:
        return "Gemini"
    return host


def list_models(base_url: str, api_key: str = "", timeout: float = 1.0,
                kind: str = "openai") -> list[str]:
    """Chat model ids offered by the server at `base_url` (raises LLMError)."""
    data = _request("GET", f"{base_url}/models", api_key, None, timeout, kind=kind)
    try:
        ids = [m["id"].removeprefix("models/") for m in data["data"]]
    except (KeyError, TypeError, AttributeError) as exc:
        raise LLMError(f"unexpected /models response: {str(data)[:120]}") from exc
    return [i for i in ids if not any(tag in i.lower() for tag in _NON_CHAT)]


def discover(
    candidates: list[tuple[str, str]],
    explicit_url: str = "",
    api_key: str = "",
    timeout: float = 0.8,
    kind: str = "openai",
    name: str = "",
    errors: Optional[list[str]] = None,
) -> list[LLMServer]:
    """Servers that answer, with their chat models. With `explicit_url`, only that
    one is tried (a cloud API: `kind`, `name`); otherwise all `candidates` (name, url)
    are probed in parallel. Why an explicit server failed is appended to `errors`."""
    if explicit_url:
        targets = [(name or server_name_for(explicit_url), explicit_url)]
        timeout = max(timeout, 8.0)                    # a cloud API, not localhost
    else:
        targets, kind = candidates, "openai"
    found: dict[int, LLMServer] = {}

    def probe(i: int, name: str, url: str) -> None:
        try:
            models = list_models(url, api_key, timeout, kind)
        except LLMError as exc:
            if explicit_url and errors is not None:
                errors.append(str(exc))
            return
        if models:
            found[i] = LLMServer(name, url, models, api_key, kind)

    threads = [threading.Thread(target=probe, args=(i, n, u), daemon=True)
               for i, (n, u) in enumerate(targets)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout + 0.5)
    return [found[i] for i in sorted(found)]


def chat(
    server: LLMServer,
    model: str,
    messages: list[dict],
    timeout: float,
    max_tokens: int = 1024,
) -> tuple[str, dict]:
    """One non-streaming chat completion → (content, usage)."""
    if server.kind == "anthropic":
        return _chat_anthropic(server, model, messages, timeout, max_tokens)
    body: dict = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if server.is_local:
        body["temperature"] = 0     # cloud reasoning models (o-series, GPT-5…) reject it
        # Reasoning ("thinking") models would otherwise spend the whole token budget
        # thinking (and return empty content) before every cleanup. LM Studio honours
        # `reasoning_effort: "none"` (measured: 16 s & empty → 1.4 s); llama.cpp/vLLM
        # use `chat_template_kwargs`. Never sent to cloud APIs, which reject unknown
        # or unsupported fields.
        body["reasoning_effort"] = "none"
        body["chat_template_kwargs"] = {"enable_thinking": False}
    elif server.name == "Gemini" or "googleapis.com" in server.base_url:
        body["reasoning_effort"] = "low"     # Gemini 3 thinks by default and can't turn it off
    url = f"{server.base_url}/chat/completions"
    try:
        data = _request("POST", url, server.api_key, body, timeout)
    except LLMError as exc:
        if "HTTP 400" not in str(exc):
            raise
        if server.is_local:
            # A server that rejects those optional fields: retry once without them.
            body.pop("reasoning_effort", None)
            body.pop("chat_template_kwargs", None)
        elif "reasoning_effort" in body:
            body.pop("reasoning_effort")         # a model without that setting
        elif "max_completion_tokens" in str(exc):
            # OpenAI reasoning models want max_completion_tokens instead.
            body["max_completion_tokens"] = body.pop("max_tokens")
        else:
            raise
        data = _request("POST", url, server.api_key, body, timeout)
    try:
        content = data["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"unexpected chat response: {str(data)[:120]}") from exc
    return content, data.get("usage") or {}


def _chat_anthropic(server: LLMServer, model: str, messages: list[dict], timeout: float,
                    max_tokens: int) -> tuple[str, dict]:
    """Claude via the Messages API. Cleanup is a simple task, so ask for the lowest
    effort and no up-front thinking; a model that rejects either (HTTP 400) is retried
    without it, and remembered. No `temperature`: current Claude models reject it."""
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    body: dict = {
        "model": model,
        # Thinking, when a model can't turn it off, counts towards max_tokens.
        "max_tokens": max_tokens + 1024,
        "messages": [m for m in messages if m["role"] in ("user", "assistant")],
        "output_config": {"effort": "low"},
        "thinking": {"type": "disabled"},
    }
    if system:
        body["system"] = system
    dropped = _ANTHROPIC_DROPPED.setdefault(f"{server.base_url}|{model}", set())
    for field_name in dropped:
        body.pop(field_name, None)
    url = f"{server.base_url}/messages"
    for _ in range(3):
        try:
            data = _request("POST", url, server.api_key, body, timeout, kind="anthropic")
            break
        except LLMError as exc:
            error, culprit = str(exc), None
            if "HTTP 400" in error:
                if "thinking" in body and "thinking" in error:
                    culprit = "thinking"
                elif "output_config" in body and ("effort" in error or "output_config" in error):
                    culprit = "output_config"
            if culprit is None:
                raise
            body.pop(culprit)
            dropped.add(culprit)
    else:
        raise LLMError("Claude rejected the request")
    try:
        text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
    except (KeyError, TypeError, AttributeError) as exc:
        raise LLMError(f"unexpected Messages response: {str(data)[:120]}") from exc
    usage = data.get("usage") or {}
    return text, {"prompt_tokens": usage.get("input_tokens", 0),
                  "completion_tokens": usage.get("output_tokens", 0)}


def _request(method: str, url: str, api_key: str, body: Optional[dict], timeout: float,
             kind: str = "openai"):
    headers = {"Content-Type": "application/json"}
    if kind == "anthropic":
        headers["anthropic-version"] = ANTHROPIC_VERSION
        if api_key:
            headers["x-api-key"] = api_key
    elif api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:160]
        raise LLMError(f"HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise LLMError(str(getattr(exc, "reason", exc))) from exc
