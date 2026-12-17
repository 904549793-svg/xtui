"""启动引导页（选模型）的 headless 测试。

要点：
  - 拉列表在 thread worker 里，测试必须等它落地，不能假设 on_mount 之后就绪。
  - 用 monkeypatch 换掉 list_models，测试不碰网络。
"""

from __future__ import annotations

import asyncio

from textual.widgets import Input, OptionList

from xtui import picker as picker_mod
from xtui.app import Bubble, XTui
from xtui.client import ApiError
from xtui.config import Config
from xtui.picker import ModelPickerScreen

MODELS = ["alpha-model", "bravo-model", "charlie-model"]


def make_cfg(model: str = "bravo-model") -> Config:
    return Config(
        base_url="https://example.test/v1",
        model=model,
        api_key="sk-test",
        api_key_env="TEST_KEY",
        provider="ark",
        model_explicit=False,
    )


async def wait_for(pilot, predicate, rounds: int = 100, delay: float = 0.02) -> bool:
    for _ in range(rounds):
        await pilot.pause(delay)
        if predicate():
            return True
    return False


def run(coro):
    return asyncio.run(coro)


def test_picker_appears_when_model_not_given(monkeypatch):
    monkeypatch.setattr(picker_mod, "list_models", lambda cfg, timeout=30.0: MODELS)
    state = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=True)
        async with app.run_test() as pilot:
            state["is_picker"] = await wait_for(
                pilot, lambda: isinstance(app.screen, ModelPickerScreen)
            )

    run(scenario())
    assert state["is_picker"] is True


def test_picker_lists_models_and_highlight_default(monkeypatch):
    monkeypatch.setattr(picker_mod, "list_models", lambda cfg, timeout=30.0: MODELS)
    state = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=True)
        async with app.run_test() as pilot:
            await wait_for(pilot, lambda: isinstance(app.screen, ModelPickerScreen))
            screen = app.screen
            ol = screen.query_one("#picker-list", OptionList)
            state["filled"] = await wait_for(pilot, lambda: ol.option_count == 3)
            state["highlighted"] = ol.highlighted
            state["model_count"] = app.model_count

    run(scenario())
    assert state["filled"] is True
    assert state["highlighted"] == 1  # 默认模型 bravo-model 排第二个
    assert state["model_count"] == 3


def test_choosing_model_switches_model_and_shows_welcome(monkeypatch):
    monkeypatch.setattr(picker_mod, "list_models", lambda cfg, timeout=30.0: MODELS)
    state = {}

    async def scenario():
        app = XTui(make_cfg(model="alpha-model"), ask_model=True)
        async with app.run_test() as pilot:
            await wait_for(pilot, lambda: isinstance(app.screen, ModelPickerScreen))
            ol = app.screen.query_one("#picker-list", OptionList)
            await wait_for(pilot, lambda: ol.option_count == 3)
            await pilot.press("down")   # alpha(0) -> bravo(1)
            await pilot.press("enter")
            await wait_for(pilot, lambda: not isinstance(app.screen, ModelPickerScreen))
            await pilot.pause(0.05)
            state["model"] = app.cfg.model
            state["roles"], state["text"] = (
                [b.role for b in app.query(Bubble)],
                " ".join(str(b.content) for b in app.query(Bubble)),
            )

    run(scenario())
    assert state["model"] == "bravo-model"
    assert "welcome" in state["roles"]
    assert "雪宝宝" in state["text"]
    assert "bravo-model" in state["text"]


def test_escape_uses_default_model(monkeypatch):
    monkeypatch.setattr(picker_mod, "list_models", lambda cfg, timeout=30.0: MODELS)
    state = {}

    async def scenario():
        app = XTui(make_cfg(model="charlie-model"), ask_model=True)
        async with app.run_test() as pilot:
            await wait_for(pilot, lambda: isinstance(app.screen, ModelPickerScreen))
            await pilot.press("escape")
            await wait_for(pilot, lambda: not isinstance(app.screen, ModelPickerScreen))
            # dismiss 的回调、clear_all 后重新 mount 气泡都是异步的，多等几轮
            await wait_for(pilot, lambda: any(b.role == "welcome" for b in app.query(Bubble)))
            state["model"] = app.cfg.model
            state["roles"] = [b.role for b in app.query(Bubble)]

    run(scenario())
    assert state["model"] == "charlie-model"
    assert "welcome" in state["roles"]


def test_falls_back_to_manual_input_when_list_unavailable(monkeypatch):
    def boom(cfg, timeout=30.0):
        raise ApiError("该端点不支持 /models")

    monkeypatch.setattr(picker_mod, "list_models", boom)
    state = {}

    async def scenario():
        app = XTui(make_cfg(), ask_model=True)
        async with app.run_test() as pilot:
            await wait_for(pilot, lambda: isinstance(app.screen, ModelPickerScreen))
            screen = app.screen
            manual = screen.query_one("#picker-manual", Input)
            state["shown"] = await wait_for(pilot, lambda: manual.display)
            manual.value = "my-local-model"
            await pilot.press("enter")
            await wait_for(pilot, lambda: not isinstance(app.screen, ModelPickerScreen))
            await pilot.pause(0.05)
            state["model"] = app.cfg.model

    run(scenario())
    assert state["shown"] is True
    assert state["model"] == "my-local-model"


def test_no_picker_when_model_explicit(monkeypatch):
    called = {"n": 0}

    def spy(cfg, timeout=30.0):
        called["n"] += 1
        return MODELS

    monkeypatch.setattr(picker_mod, "list_models", spy)
    state = {}

    async def scenario():
        cfg = make_cfg()
        cfg.model_explicit = True
        app = XTui(cfg)  # ask_model=None → 跟随 cfg.model_explicit
        async with app.run_test() as pilot:
            await pilot.pause(0.1)
            state["is_picker"] = isinstance(app.screen, ModelPickerScreen)
            state["roles"] = [b.role for b in app.query(Bubble)]

    run(scenario())
    assert state["is_picker"] is False
    assert called["n"] == 0  # 不弹引导就不该白拉一次模型列表
    assert "welcome" in state["roles"]
