"""集成测试：起一个真实的本地 HTTP 服务，跑通 urllib → SSE → Chunk 全链路。

不依赖任何外部 API key，但也比单测更接近真实：真发 HTTP 请求、真读分块响应。
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from xtui.client import ApiError, Chunk, ping, stream_chat
from xtui.config import Config


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    fail_with: int | None = None
    received: dict = {}

    def log_message(self, *args):  # 别把访问日志打到测试输出里
        pass

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(length) or b"{}")
        type(self).received = {"path": self.path, "body": req, "auth": self.headers.get("Authorization")}

        if type(self).fail_with:
            body = json.dumps({"error": {"message": "boom"}}).encode()
            self.send_response(type(self).fail_with)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if not req.get("stream"):
            body = json.dumps(
                {"model": "mock-model", "choices": [{"message": {"content": "hi"}}]}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def send(obj: dict) -> None:
            data = f"data: {json.dumps(obj)}\n\n".encode()
            self.wfile.write(f"{len(data):X}\r\n".encode() + data + b"\r\n")
            self.wfile.flush()

        for word in ["你", "好", "呀"]:
            send({"choices": [{"delta": {"content": word}}]})
        send({"choices": [{"delta": {}, "finish_reason": "stop"}]})
        send({"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 3}})
        done = b"data: [DONE]\n\n"
        self.wfile.write(f"{len(done):X}\r\n".encode() + done + b"\r\n")
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()

    def do_GET(self):  # noqa: N802
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()


@pytest.fixture
def server():
    Handler.fail_with = None
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{port}/v1"
    httpd.shutdown()
    httpd.server_close()


def cfg_for(base_url: str, **kw) -> Config:
    base = dict(base_url=base_url, model="mock-model", api_key="sk-mock")
    base.update(kw)
    return Config(**base)  # type: ignore[arg-type]


def test_end_to_end_stream(server):
    chunks = list(stream_chat(cfg_for(server), [{"role": "user", "content": "hi"}]))

    assert "".join(c.text for c in chunks) == "你好呀"
    assert any(c.finish_reason == "stop" for c in chunks)
    assert chunks[-1].usage == {"prompt_tokens": 9, "completion_tokens": 3}

    got = Handler.received
    assert got["path"] == "/v1/chat/completions"
    assert got["auth"] == "Bearer sk-mock"
    assert got["body"]["model"] == "mock-model"
    assert got["body"]["stream"] is True
    assert got["body"]["messages"][0]["content"] == "hi"


def test_end_to_end_http_error(server):
    Handler.fail_with = 500
    with pytest.raises(ApiError) as ei:
        list(stream_chat(cfg_for(server), []))
    assert "500" in str(ei.value)
    assert "boom" in str(ei.value)


def test_ping_against_real_server(server):
    ok, msg = ping(cfg_for(server))
    assert ok is True
    assert "mock-model" in msg


def test_ping_reports_failure(server):
    Handler.fail_with = 401
    ok, msg = ping(cfg_for(server))
    assert ok is False
    assert "401" in msg


def test_connection_refused_is_friendly():
    cfg = cfg_for("http://127.0.0.1:1/v1")
    with pytest.raises(ApiError, match="连不上"):
        list(stream_chat(cfg, []))
