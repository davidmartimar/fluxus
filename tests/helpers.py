"""Helpers for driving the Tk app from tests.

Pipeline callbacks talk to the UI through `app.after()` from worker threads,
which only works while `mainloop()` runs. So scenarios are generators stepped
from inside the real main loop: each `yield <seconds>` lets Tk (and the worker
threads) run for that long before the next step.

Exceptions raised in a step (failed asserts included) would otherwise be
swallowed by Tk's callback error handler; they are captured, the app is
destroyed, and the exception is re-raised to pytest after the loop ends.
"""

from __future__ import annotations

import re
import threading
import time
import types
from typing import Callable, Generator

import numpy as np

from src.audio.recorder import AudioData

Scenario = Generator[float, None, None]


def run_scenario(app, scenario: Scenario, timeout: float = 30.0, mainloop: Callable | None = None) -> None:
    error: list[BaseException] = []
    deadline = time.monotonic() + timeout

    def step() -> None:
        try:
            if time.monotonic() > deadline:
                raise TimeoutError("scenario did not finish in time")
            delay = next(scenario)
        except StopIteration:
            _destroy(app)
            return
        except BaseException as exc:  # noqa: BLE001 — re-raised below
            error.append(exc)
            _destroy(app)
            return
        app.after(int(delay * 1000), step)

    # CTk's first mainloop() call runs a one-off update() (titlebar setup) that would
    # already process our steps; a short scenario could then destroy the window
    # inside it and crash CTk. Doing that first update() here avoids it.
    app.update()
    app.after(0, step)
    (mainloop or app.mainloop)()
    if error:
        raise error[0]


def _destroy(app) -> None:
    try:
        app.destroy()
    except Exception:
        pass


def event(x: int, y: int):
    """Minimal stand-in for a Tk mouse event (screen coordinates)."""
    return types.SimpleNamespace(x_root=x, y_root=y)


class FakeRecorder:
    """Recorder stand-in: no audio device; returns 1 s of signal."""

    instances: list["FakeRecorder"] = []

    def __init__(self, device=None, fail_start: bool = False, start_delay: float = 0.0,
                 hang: "threading.Event | None" = None) -> None:
        self.device = device
        self.fail_start = fail_start
        self.start_delay = start_delay
        # If given, start() blocks until the event is set — like PortAudio when the
        # Windows Audio service is stopped.
        self.hang = hang
        self.start_calls = 0
        self.stop_calls = 0
        self._rec = False
        FakeRecorder.instances.append(self)

    def set_device(self, device) -> None:
        self.device = device

    @property
    def is_recording(self) -> bool:
        return self._rec

    @property
    def level(self) -> float:
        return 0.6 if self._rec else 0.0

    @property
    def elapsed_seconds(self) -> float:
        return time.monotonic() - self._started if self._rec else 0.0

    def start(self) -> None:
        self.start_calls += 1
        time.sleep(self.start_delay)
        if self.hang is not None:
            self.hang.wait()
        if self.fail_start:
            raise RuntimeError("PortAudio: device unavailable")
        self._started = time.monotonic()
        self._rec = True

    def stop(self) -> AudioData:
        if not self._rec:
            raise RuntimeError("Recorder is not currently recording.")
        self._rec = False
        self.stop_calls += 1
        return AudioData(np.full(16000, 0.1, dtype=np.float32), 16000)


class FakeSTT:
    """STT engine stand-in that records concurrency and returns numbered text."""

    def __init__(self, delay: float = 0.3) -> None:
        self.user_choice = "auto"
        self.device = "cpu"
        self.model_name = "small"
        self.delay = delay
        self.text: str | None = None   # fixed transcript; default "hola <n>"
        self.calls = 0
        self.active = 0
        self.max_active = 0

    def set_device(self, choice: str) -> None:
        self.user_choice = choice

    def warmup(self) -> None:
        pass

    def transcribe(self, audio) -> str:
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        time.sleep(self.delay)
        self.active -= 1
        self.calls += 1
        return self.text if self.text is not None else f"hola {self.calls}"


class FakeLLMServer:
    """A local OpenAI-compatible chat server for tests (127.0.0.1, random port).

    `reply` decides each chat answer: a string (returned as content), a callable
    (user dictation → content), or ("status", code) / ("sleep", seconds, content).
    Every request body is recorded in `requests` (with `_auth` / `_headers`).
    With anthropic=True it speaks Anthropic's Messages API instead (POST /v1/messages,
    x-api-key), so Claude support is tested without the real API.
    """

    def __init__(self, models=("model-a", "text-embedding-x", "model-b"), reply=None,
                 reject_fields=(), anthropic=False, key=""):
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        self.models = list(models)
        self.reply = reply if reply is not None else (lambda text: text)
        self.requests: list[dict] = []
        # Body fields this server refuses with HTTP 400 (like a strict server would).
        self.reject_fields = tuple(reject_fields)
        self.anthropic = anthropic
        self.key = key            # if set, requests without it get HTTP 401
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, payload):
                body = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _authorized(self):
                if not server.key:
                    return True
                given = (self.headers.get("x-api-key") if server.anthropic
                         else (self.headers.get("Authorization") or "").removeprefix("Bearer "))
                return given == server.key

            def do_GET(self):
                if not self._authorized():
                    return self._send(401, {"error": {"message": "invalid api key"}})
                if self.path == "/v1/models":
                    self._send(200, {"data": [{"id": m} for m in server.models]})
                else:
                    self._send(404, {"error": "not found"})

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                body["_auth"] = self.headers.get("Authorization")
                body["_headers"] = {k.lower(): v for k, v in self.headers.items()}
                body["_path"] = self.path
                server.requests.append(body)
                if not self._authorized():
                    return self._send(401, {"error": {"message": "invalid api key"}})
                rejected = [f for f in server.reject_fields if f in body]
                if rejected:
                    hint = (" Use 'max_completion_tokens' instead."     # OpenAI's wording
                            if rejected[0] == "max_tokens" else "")
                    return self._send(400, {"error": {
                        "message": f"Unsupported parameter: '{rejected[0]}'.{hint}"}})
                dictation = body["messages"][-1]["content"]
                dictation = re.sub(r"</?(dictado|dictation)>", "", dictation)
                reply = server.reply
                if callable(reply):
                    reply = reply(dictation)
                if isinstance(reply, tuple) and reply[0] == "status":
                    return self._send(reply[1], {"error": "boom"})
                if isinstance(reply, tuple) and reply[0] == "sleep":
                    time.sleep(reply[1])
                    reply = reply[2]
                if server.anthropic:
                    return self._send(200, {
                        "content": [{"type": "thinking", "thinking": "…"},
                                    {"type": "text", "text": reply}],
                        "usage": {"input_tokens": 10, "output_tokens": 5},
                    })
                self._send(200, {
                    "choices": [{"message": {"role": "assistant", "content": reply}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                })

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._httpd.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._httpd.server_address[1]}/v1"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    @property
    def chats(self) -> list[dict]:
        return [r for r in self.requests if "messages" in r and r.get("max_tokens") != 1]

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
