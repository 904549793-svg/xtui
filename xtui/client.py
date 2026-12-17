"""OpenAI 兼容 /chat/completions 的流式客户端（只用标准库）。

对外只有一个 generator：stream_chat()。
它边读边 yield 增量事件，调用方决定怎么展示；UI 线程不用管 HTTP 细节。
"""

from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Iterator

from .config import Config


class ApiError(RuntimeError):
    """API 返回了非 2xx，或响应体不是预期的 JSON。"""


class Cancelled(Exception):
    """调用方通过 should_stop 主动中断了流。"""


@dataclass
class Chunk:
    """流式过程中的一次增量。"""

    text: str = ""
    reasoning: str = ""
    usage: dict = field(default_factory=dict)
    finish_reason: str | None = None


def _ssl_context() -> ssl.SSLContext | None:
    """Windows 上优先用 certifi 的证书链，没有就交给系统默认。"""
    try:
        import certifi  # type: ignore

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return None


def _error_message(raw: bytes) -> str:
    body = raw.decode("utf-8", "replace").strip()
    try:
        obj = json.loads(body)
        err = obj.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err)
        if err:
            return str(err)
        if obj.get("message"):
            return str(obj["message"])
    except Exception:
        pass
    return body[:500] or "(空响应体)"


def _iter_lines(resp) -> Iterator[bytes]:
    for raw in resp:
        if raw:
            yield raw


def stream_chat(
    cfg: Config,
    messages: list[dict],
    should_stop=None,
) -> Iterator[Chunk]:
    """向 /chat/completions 发流式请求，逐块 yield Chunk。

    should_stop: 可选回调，返回 True 时立刻中断（用户按了 ctrl+c）。
    """
    payload: dict = {
        "model": cfg.model,
        "messages": messages,
        "stream": True,
        "stream_options": {"include_usage": True},
        "temperature": cfg.temperature,
    }
    if cfg.max_tokens:
        payload["max_tokens"] = cfg.max_tokens

    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "User-Agent": "xtui/0.1",
    }
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"

    req = urllib.request.Request(
        cfg.endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    ctx = _ssl_context()
    try:
        resp = urllib.request.urlopen(req, timeout=cfg.timeout, context=ctx)
    except urllib.error.HTTPError as e:
        hint = ""
        if e.code in (401, 403):
            hint = f"\n提示：检查 API key（{cfg.api_key_env or 'Authorization'}）是否正确、是否有该模型权限。"
        elif e.code == 404:
            hint = "\n提示：base_url 或 model 名称可能写错了。"
        raise ApiError(f"HTTP {e.code} {e.reason}\n{_error_message(e.read())}{hint}") from e
    except urllib.error.URLError as e:
        raise ApiError(f"连不上 {cfg.base_url}\n{e.reason}") from e

    with resp:
        for raw in _iter_lines(resp):
            if should_stop and should_stop():
                raise Cancelled
            line = raw.decode("utf-8", "replace").strip()
            if not line or line.startswith(":"):
                continue
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                return
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                continue

            if obj.get("error"):
                raise ApiError(_error_message(json.dumps(obj).encode()))

            usage = obj.get("usage") or {}
            choices = obj.get("choices") or []
            if not choices:
                if usage:
                    yield Chunk(usage=usage)
                continue

            choice = choices[0]
            delta = choice.get("delta") or {}
            text = delta.get("content") or ""
            reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
            finish = choice.get("finish_reason")
            if text or reasoning or finish or usage:
                yield Chunk(text=text, reasoning=reasoning, usage=usage, finish_reason=finish)


def list_models(cfg: Config, timeout: float = 30.0) -> list[str]:
    """GET /models，返回模型 id 列表（OpenAI 兼容端点大多支持）。"""
    url = cfg.base_url.rstrip("/") + "/models"
    headers = {"Accept": "application/json", "User-Agent": "xtui/0.1"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
            body = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise ApiError(f"HTTP {e.code}: {_error_message(e.read())}") from e
    except urllib.error.URLError as e:
        raise ApiError(f"连不上 {cfg.base_url}: {e.reason}") from e

    items = body.get("data") or body.get("models") or []
    ids = []
    for item in items:
        mid = item.get("id") or item.get("name") if isinstance(item, dict) else str(item)
        if mid:
            ids.append(mid)
    return sorted(ids)


def ping(cfg: Config, timeout: float = 20.0) -> tuple[bool, str]:
    """轻量连通性检查：发一条 1 token 的非流式请求。"""
    payload = {
        "model": cfg.model,
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": 1,
        "stream": False,
    }
    headers = {"Content-Type": "application/json", "User-Agent": "xtui/0.1"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    req = urllib.request.Request(
        cfg.endpoint, data=json.dumps(payload).encode(), headers=headers, method="POST"
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
            body = json.loads(resp.read().decode("utf-8", "replace"))
        model = body.get("model") or cfg.model
        return True, f"OK · {model} · {(time.perf_counter() - t0) * 1000:.0f} ms"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}: {_error_message(e.read())}"
    except urllib.error.URLError as e:
        return False, f"连不上 {cfg.base_url}: {e.reason}"
    except Exception as e:  # noqa: BLE001 - 这里就是要吞掉所有网络异常
        return False, f"{type(e).__name__}: {e}"
