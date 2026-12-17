"""界面层 headless 测试：用 Textual 的 run_test 驱动真实的 App，但不真发网络请求。

注意：App 退出后 DOM 会被卸载，所以所有断言都在 run_test 上下文内部完成。
"""

from __future__ import annotations

import asyncio
import time

from xtui import app as app_mod
from xtui.app import Bubble, XTui
from xtui.client import ApiError, Cancelled, Chunk
from xtui.config import Config


def make_cfg() -> Config:
    return Config(
        base_url="https://example.test/v1",
        model="test-model",
        api_key="sk-test",
        api_key_env="TEST_KEY",
        provider="deepseek",
    )


def fake_stream(text: str = "你好呀"):
    def _gen(cfg, messages, should_stop=None):
        for ch in text:
            yield Chunk(text=ch)
        yield Chunk(usage={"prompt_tokens": 7, "completion_tokens": len(text)})

    return _gen


def run(coro):
    return asyncio.run(coro)


def snapshot(app: XTui) -> tuple[list[str], str]:
    """当前屏幕上的气泡角色列表 + 拼起来的正文。"""
    nodes = list(app.query(Bubble))
    return [b.role for b in nodes], " ".join(str(b.content) for b in nodes)


async def send(app: XTui, pilot, text: str) -> None:
    """把文字直接塞进输入框再回车（Pilot 没有 type()，中文也没法逐键按）。"""
    from textual.widgets import Input

    inp = app.query_one(Input)
    inp.value = text
    pilot.app.post_message(Input.Submitted(inp, text))
    await pilot.pause(0.02)


async def settle(pilot, rounds: int = 20, delay: float = 0.05) -> None:
    for _ in range(rounds):
        await pilot.pause(delay)


def test_send_message_and_receive_reply(monkeypatch):
    monkeypatch.setattr(app_mod, "stream_chat", fake_stream())
    captured = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=False)
        async with app.run_test() as pilot:
            await send(app, pilot, "hi")
            await settle(pilot)
            captured["roles"], captured["text"] = snapshot(app)
            captured["messages"] = list(app.messages)
            captured["turns"] = app._turns
            captured["usage"] = dict(app._usage)
        return app

    run(scenario())
    assert [m["role"] for m in captured["messages"]] == ["system", "user", "assistant"]
    assert captured["messages"][-1]["content"] == "你好呀"
    assert captured["turns"] == 1
    assert captured["roles"].count("assistant") == 1
    assert captured["roles"].count("user") == 1
    assert "error" not in captured["roles"]
    assert "你好呀" in captured["text"]
    assert captured["usage"]["completion_tokens"] == 3


def test_api_error_shows_error_bubble_and_drops_turn(monkeypatch):
    def boom(cfg, messages, should_stop=None):
        raise ApiError("HTTP 401 Unauthorized\ninvalid api key")

    monkeypatch.setattr(app_mod, "stream_chat", boom)
    captured = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=False)
        async with app.run_test() as pilot:
            await send(app, pilot, "hi")
            await settle(pilot)
            captured["roles"], captured["text"] = snapshot(app)
            captured["messages"] = list(app.messages)
            captured["busy"] = app._busy
        return app

    run(scenario())
    assert captured["messages"] == [{"role": "system", "content": make_cfg().system}]
    assert "error" in captured["roles"]
    assert "invalid api key" in captured["text"]
    assert captured["busy"] is False


def test_cancel_stops_generation(monkeypatch):
    def slow(cfg, messages, should_stop=None):
        for i in range(500):
            if should_stop and should_stop():
                raise Cancelled
            time.sleep(0.01)
            yield Chunk(text="x")

    monkeypatch.setattr(app_mod, "stream_chat", slow)
    captured = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=False)
        async with app.run_test() as pilot:
            await send(app, pilot, "hi")
            await pilot.pause(0.1)
            await pilot.press("escape")
            await settle(pilot, rounds=40)
            captured["roles"], captured["text"] = snapshot(app)
            captured["busy"] = app._busy
        return app

    run(scenario())
    assert captured["busy"] is False
    assert "已中断" in captured["text"]


def test_slash_help_and_unknown_command(monkeypatch):
    monkeypatch.setattr(app_mod, "stream_chat", fake_stream())
    captured = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=False)
        async with app.run_test() as pilot:
            await send(app, pilot, "/help")
            await pilot.pause(0.1)
            await send(app, pilot, "/nope")
            await pilot.pause(0.1)
            captured["roles"], captured["text"] = snapshot(app)
            captured["messages"] = list(app.messages)
            captured["turns"] = app._turns
        return app

    run(scenario())
    assert captured["messages"] == [{"role": "system", "content": make_cfg().system}]
    assert captured["turns"] == 0
    assert "/clear" in captured["text"]  # help 正文
    assert "未知命令" in captured["text"]


def test_new_command_resets_context():
    cfg = make_cfg()
    captured = {}

    async def scenario():
        app = XTui(cfg, ask_model=False)
        app.messages.append({"role": "user", "content": "旧消息"})
        app._turns = 3
        async with app.run_test() as pilot:
            await send(app, pilot, "/new")
            await pilot.pause(0.1)
            captured["messages"] = list(app.messages)
            captured["turns"] = app._turns
        return app

    run(scenario())
    assert captured["messages"] == [{"role": "system", "content": cfg.system}]
    assert captured["turns"] == 0


def test_busy_input_is_ignored(monkeypatch):
    """生成中再发消息，不应该污染上下文。"""
    def slow(cfg, messages, should_stop=None):
        for _ in range(60):
            if should_stop and should_stop():
                raise Cancelled
            time.sleep(0.01)
            yield Chunk(text="x")

    monkeypatch.setattr(app_mod, "stream_chat", slow)
    captured = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=False)
        async with app.run_test() as pilot:
            await send(app, pilot, "first")
            await pilot.pause(0.05)
            await send(app, pilot, "second")
            await pilot.pause(0.05)
            captured["messages"] = list(app.messages)
            captured["roles"], captured["text"] = snapshot(app)
            await pilot.press("escape")
            await settle(pilot, rounds=30)
        return app

    run(scenario())
    assert [m["content"] for m in captured["messages"] if m["role"] == "user"] == ["first"]
    assert "还在生成中" in captured["text"]


def test_ctrl_c_cancels_when_busy(monkeypatch):
    """生成中 Ctrl+C 应该是"中断"，而不是直接退出整个程序。"""
    def slow(cfg, messages, should_stop=None):
        for _ in range(300):
            if should_stop and should_stop():
                raise Cancelled
            time.sleep(0.01)
            yield Chunk(text="x")

    monkeypatch.setattr(app_mod, "stream_chat", slow)
    captured = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=False)
        async with app.run_test() as pilot:
            await send(app, pilot, "hi")
            await pilot.pause(0.1)
            await pilot.press("ctrl+c")
            await settle(pilot, rounds=40)
            captured["roles"], captured["text"] = snapshot(app)
            captured["busy"] = app._busy
        return app

    run(scenario())
    assert captured["busy"] is False
    assert "已中断" in captured["text"]


# ---------------------------------------------------------------- 输入条


def test_prompt_bar_has_marker_and_counter():
    """结构：› 提示符 + 输入框 + 字数计数 同在一个容器里。"""
    state = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=False)
        async with app.run_test() as pilot:
            bar = app.query_one("#promptbar")
            state["mark"] = str(app.query_one("#prompt-mark").content)
            state["count"] = str(app.query_one("#prompt-count").content)
            state["input_inside"] = app.query_one("#prompt").parent is bar

    run(scenario())
    assert state["mark"] == "›"
    assert state["count"] == "0"
    assert state["input_inside"] is True


def test_prompt_counter_follows_input():
    """字数要实时跟着输入走，提交后归零。"""
    from textual.widgets import Input as TInput

    captured = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=False)
        async with app.run_test() as pilot:
            inp = app.query_one("#prompt", TInput)
            cnt = app.query_one("#prompt-count")
            inp.value = "雪宝宝你好"
            await pilot.pause(0.05)
            captured["typed"] = str(cnt.content)
            inp.value = ""
            await pilot.pause(0.05)
            captured["cleared"] = str(cnt.content)

    run(scenario())
    assert captured["typed"] == "5"
    assert captured["cleared"] == "0"


def test_prompt_counter_ignores_other_inputs():
    """多行输入框（比如别处冒出来的 Input）不该搅乱主输入框的计数。"""
    from textual.widgets import Input as TInput

    captured = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=False)
        async with app.run_test() as pilot:
            cnt = app.query_one("#prompt-count")
            app.query_one("#prompt", TInput).value = "abc"
            await pilot.pause(0.05)
            captured["count"] = str(cnt.content)

    run(scenario())
    assert captured["count"] == "3"
