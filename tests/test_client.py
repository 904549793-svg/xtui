"""client 层单测：不发真实网络请求，验证 SSE 解析。"""

from __future__ import annotations

import json
import urllib.error

import pytest

from xtui import client
from xtui.client import ApiError, Chunk, stream_chat
from xtui.config import Config


def make_cfg(**kw) -> Config:
    base = dict(
        base_url="https://example.test/v1",
        model="test-model",
        api_key="sk-test-123456789",
        api_key_env="TEST_KEY",
    )
    base.update(kw)
    return Config(**base)  # type: ignore[arg-type]


class FakeResp:
    """模拟 urllib 的响应对象：可迭代、可做上下文管理器。"""

    def __init__(self, lines: list[bytes]) -> None:
        self._lines = lines
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True
        return False

    def __iter__(self):
        return iter(self._lines)


def sse(*objs) -> list[bytes]:
    out = []
    for o in objs:
        out.append(b"data: " + json.dumps(o).encode() + b"\n\n")
    out.append(b"data: [DONE]\n\n")
    return out


@pytest.fixture
def fake_urlopen(monkeypatch):
    def install(resp):
        captured = {}

        def _urlopen(req, **kw):
            captured["req"] = req
            captured["url"] = req.full_url
            captured["headers"] = dict(req.header_items())
            captured["body"] = json.loads(req.data.decode())
            return resp

        monkeypatch.setattr(client.urllib.request, "urlopen", _urlopen)
        return captured

    return install


def test_stream_collects_text(fake_urlopen):
    resp = FakeResp(
        sse(
            {"choices": [{"delta": {"role": "assistant", "content": "你"}}]},
            {"choices": [{"delta": {"content": "好"}}]},
            {"choices": [{"delta": {"content": "呀"}, "finish_reason": "stop"}]},
            {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 3}},
        )
    )
    cap = fake_urlopen(resp)

    chunks = list(stream_chat(make_cfg(), [{"role": "user", "content": "hi"}]))

    assert "".join(c.text for c in chunks) == "你好呀"
    assert chunks[-1].usage["completion_tokens"] == 3
    assert any(c.finish_reason == "stop" for c in chunks)
    assert cap["url"] == "https://example.test/v1/chat/completions"
    assert cap["headers"]["Authorization"] == "Bearer sk-test-123456789"
    assert cap["body"]["stream"] is True
    assert cap["body"]["model"] == "test-model"
    assert resp.closed is True


def test_stream_reasoning_field(fake_urlopen):
    fake_urlopen(
        FakeResp(sse({"choices": [{"delta": {"reasoning_content": "想一下…"}}]}))
    )
    chunks = list(stream_chat(make_cfg(), []))
    assert "".join(c.reasoning for c in chunks) == "想一下…"
    assert "".join(c.text for c in chunks) == ""


def test_stream_ignores_comments_and_junk(fake_urlopen):
    fake_urlopen(
        FakeResp(
            [
                b": heartbeat\n\n",
                b"\n",
                b"data: not-json\n\n",
                b"data: " + json.dumps({"choices": [{"delta": {"content": "ok"}}]}).encode() + b"\n\n",
            ]
        )
    )
    assert "".join(c.text for c in stream_chat(make_cfg(), [])) == "ok"


def test_should_stop_raises_cancelled(fake_urlopen):
    events = [{"choices": [{"delta": {"content": str(i)}}]} for i in range(50)]
    fake_urlopen(FakeResp(sse(*events)))
    it = stream_chat(make_cfg(), [], should_stop=lambda: True)
    with pytest.raises(client.Cancelled):
        next(it)


def _boom_with(status: int, reason: str, body: bytes, monkeypatch):
    def _boom(req, **kw):
        raise urllib.error.HTTPError(
            req.full_url, status, reason, {}, __import__("io").BytesIO(body)
        )

    monkeypatch.setattr(client.urllib.request, "urlopen", _boom)


def test_http_error_becomes_api_error(monkeypatch):
    _boom_with(401, "Unauthorized", b'{"error": {"message": "invalid api key"}}', monkeypatch)
    with pytest.raises(ApiError) as ei:
        list(stream_chat(make_cfg(), []))
    msg = str(ei.value)
    assert "401" in msg
    assert "invalid api key" in msg
    assert "API key" in msg  # 401 的友好提示


def test_http404_hint(monkeypatch):
    _boom_with(404, "Not Found", b'{"error": "nope"}', monkeypatch)
    with pytest.raises(ApiError) as ei:
        list(stream_chat(make_cfg(), []))
    assert "404" in str(ei.value)
    assert "base_url" in str(ei.value)


def test_error_in_stream_body(fake_urlopen):
    fake_urlopen(FakeResp([b'data: {"error": {"message": "quota exceeded"}}\n\n']))
    with pytest.raises(ApiError, match="quota exceeded"):
        list(stream_chat(make_cfg(), []))
