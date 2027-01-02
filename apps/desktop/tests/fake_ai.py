"""An AI provider on this computer that writes down what it was sent. No real one is ever called."""

import contextlib
import json
import threading
import time
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from polanon_desktop import provider as ai

#: An invented key. The fake refuses every other one.
KEY = "test-key-for-nobody-0123456789abcdWXYZ"
MODELS = [{"id": "model-a", "max_tokens": 9000}, {"id": "model-b"}, {"id": "text-embedding-x"}]


class FakeAI:
    """Speaks as OpenAI, OpenRouter and Anthropic do, and badly when it is told to."""

    def __init__(self):
        self.requests = []
        self.key = KEY
        self.reset()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._server.daemon_threads = True
        self._server.fake = self
        self.port = self._server.server_port
        self.base = f"http://127.0.0.1:{self.port}/v1"
        threading.Thread(target=self._server.serve_forever, args=(0.05,), daemon=True).start()

    def reset(self):
        self.reply = lambda said: f"Rozumiem: {said}"
        self.pieces = lambda text: [text[i : i + 3] for i in range(0, len(text), 3)]
        self.status = 200
        self.headers = {}
        self.error = {"error": {"message": "an invented error", "type": "invented"}}
        self.streams = True
        self.cut_after = None
        self.delay = 0.0
        self.error_after = None
        self.end = None
        self.hold = threading.Event()
        self.hold.set()

    def close(self):
        self.hold.set()
        self._server.shutdown()
        self._server.server_close()

    def asked(self):
        """The bodies of the requests for an answer."""
        return [json.loads(body) for method, _, _, body in self.requests if method == "POST"]

    def everything(self):
        """All that arrived, as one text: addresses, headers and bodies, also as JSON escapes."""
        texts = []
        for method, path, headers, body in self.requests:
            texts += [method, path, json.dumps(headers, ensure_ascii=False), body.decode("utf-8")]
            if body:
                texts.append(json.dumps(json.loads(body), ensure_ascii=False))
        return "\n".join(texts)


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *arguments):
        pass

    def _begin(self):
        fake = self.server.fake
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        fake.requests.append((self.command, self.path, dict(self.headers), body))
        given = self.headers.get("Authorization") or self.headers.get("x-api-key")
        if fake.status == 200 and fake.key and given not in (f"Bearer {fake.key}", fake.key):
            self._json(401, {"error": {"message": f"wrong key {given}"}})
            return None
        if fake.status != 200:
            self._json(fake.status, fake.error, fake.headers)
            return None
        return body

    def _json(self, status, value, headers=None):
        body = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        for name, text in (headers or {}).items():
            self.send_header(name, text)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self._begin() is None:
            return
        if self.path.startswith("/v1/models"):
            self._json(200, {"data": MODELS, "has_more": False, "last_id": "x"})
        else:
            self._json(200, {"data": {}})

    def do_POST(self):
        fake = self.server.fake
        body = self._begin()
        if body is None:
            return
        asked = json.loads(body)
        text = fake.reply(asked["messages"][-1]["content"])
        anthropic = self.path.partition("?")[0].endswith("/messages")
        if not fake.streams:
            block = {"type": "text", "text": text}
            whole = {"type": "message", "content": [block], "stop_reason": "end_turn"}
            choice = {"message": {"content": text}, "finish_reason": "stop"}
            self._json(200, whole if anthropic else {"choices": [choice]})
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.end_headers()
        with contextlib.suppress(OSError):
            self._stream(text, anthropic)

    def _event(self, value, name=""):
        line = f"event: {name}\n" if name else ""
        data = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        self.wfile.write(f"{line}data: {data}\n\n".encode())
        self.wfile.flush()

    def _stream(self, text, anthropic):
        fake = self.server.fake
        self.wfile.write(b": OPENROUTER PROCESSING\n\n")
        if anthropic:
            self._event({"type": "message_start", "message": {}}, "message_start")
            self._event({"type": "ping"}, "ping")
        for number, piece in enumerate(fake.pieces(text)):
            if number == fake.cut_after:
                return
            if number == fake.error_after:
                self._event({"type": "error", "error": {"message": "overloaded"}})
                return
            fake.hold.wait(30)
            time.sleep(fake.delay)
            if anthropic:
                delta = {"type": "text_delta", "text": piece}
                self._event({"type": "content_block_delta", "delta": delta}, "content_block_delta")
            else:
                self._event({"choices": [{"delta": {"content": piece}, "finish_reason": None}]})
        if fake.cut_after is not None:
            return
        if anthropic:
            end = {"stop_reason": fake.end or "end_turn"}
            self._event({"type": "message_delta", "delta": end}, "message_delta")
            self._event({"type": "message_stop"}, "message_stop")
        else:
            self._event({"choices": [{"delta": {}, "finish_reason": fake.end or "stop"}]})
            self._event({"choices": [], "usage": {"total_tokens": 3}})
            self._event("[DONE]")


def redirected(monkeypatch, fake):
    """Point every provider at the fake, for one test."""
    table = {
        name: replace(provider, base=fake.base if provider.base else "")
        for name, provider in ai.PROVIDERS.items()
    }
    monkeypatch.setattr(ai, "PROVIDERS", table)


class MemoryStore:
    """A credential store of the system that outlives a server, as the real one does."""

    def __init__(self):
        self.secrets = {}
        self.broken = False

    def _check(self):
        if self.broken:
            raise OSError("the store said no")

    def get_password(self, service, username):
        self._check()
        return self.secrets.get((service, username))

    def set_password(self, service, username, password):
        self._check()
        self.secrets[service, username] = password

    def delete_password(self, service, username):
        self._check()
        del self.secrets[service, username]
