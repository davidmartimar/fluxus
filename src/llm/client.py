"""
Minimal client for the OpenAI-compatible chat API — the de-facto standard spoken by
Ollama, LM Studio, llama.cpp's llama-server, Jan, vLLM… and the cloud providers.
Uses only the standard library (no SDK), so any of them works by changing a URL.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Optional

# Model ids that aren't chat models (embeddings, speech…), hidden from the picker.
_NON_CHAT = ("embed", "whisper", "tts", "rerank", "clip")


class LLMError(Exception):
    """The server couldn't be reached or returned something unusable."""


@dataclass
class LLMServer:
    name: str                     # "Ollama", "LM Studio", "OpenAI"…
    base_url: str                 # …/v1
    models: list[str] = field(default_factory=list)
    api_key: str = ""

    @property
    def is_local(self) -> bool:
        host = urllib.parse.urlparse(self.base_url).hostname or ""
        return host in ("127.0.0.1", "localhost", "::1")


def server_name_for(url: str) -> str:
    host = urllib.parse.urlparse(url).hostname or url
    if "openai.com" in host:
        return "OpenAI"
    return host


def list_models(base_url: str, api_key: str = "", timeout: float = 1.0) -> list[str]:
    """Chat model ids offered by the server at `base_url` (raises LLMError)."""
    data = _request("GET", f"{base_url}/models", api_key, None, timeout)
    try:
        ids = [m["id"] for m in data["data"]]
    except (KeyError, TypeError) as exc:
        raise LLMError(f"unexpected /models response: {str(data)[:120]}") from exc
    return [i for i in ids if not any(tag in i.lower() for tag in _NON_CHAT)]


def discover(
    candidates: list[tuple[str, str]],
    explicit_url: str = "",
    api_key: str = "",
    timeout: float = 0.8,
) -> list[LLMServer]:
    """Servers that answer, with their chat models. With `explicit_url`, only that
    one is tried; otherwise all `candidates` (name, url) are probed in parallel."""
    targets = [(server_name_for(explicit_url), explicit_url)] if explicit_url else candidates
    found: dict[int, LLMServer] = {}

    def probe(i: int, name: str, url: str) -> None:
        try:
            models = list_models(url, api_key, timeout)
        except LLMError:
            return
        if models:
            found[i] = LLMServer(name, url, models, api_key)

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
    body: dict = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if server.is_local:
        # Reasoning ("thinking") models would otherwise spend the whole token budget
        # thinking (and return empty content) before every cleanup. LM Studio honours
        # `reasoning_effort: "none"` (measured: 16 s & empty → 1.4 s); llama.cpp/vLLM
        # use `chat_template_kwargs`. Never sent to cloud APIs, which reject unknown
        # or unsupported fields.
        body["reasoning_effort"] = "none"
        body["chat_template_kwargs"] = {"enable_thinking": False}
    url = f"{server.base_url}/chat/completions"
    try:
        data = _request("POST", url, server.api_key, body, timeout)
    except LLMError as exc:
        if not (server.is_local and "HTTP 400" in str(exc)):
            raise
        # A server that rejects those optional fields: retry once without them.
        body.pop("reasoning_effort", None)
        body.pop("chat_template_kwargs", None)
        data = _request("POST", url, server.api_key, body, timeout)
    try:
        content = data["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"unexpected chat response: {str(data)[:120]}") from exc
    return content, data.get("usage") or {}


def _request(method: str, url: str, api_key: str, body: Optional[dict], timeout: float):
    headers = {"Content-Type": "application/json"}
    if api_key:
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
