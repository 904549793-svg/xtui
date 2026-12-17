"""生成界面预览截图（SVG），不需要真的调 API。

用法：python tools/preview.py
产物：docs/preview-start.svg 和 docs/preview-chat.svg
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import xtui.app as app_mod  # noqa: E402
from xtui.app import XTui  # noqa: E402
from xtui.client import Chunk  # noqa: E402
from xtui.config import Config  # noqa: E402

CFG = Config(
    base_url="https://ark.cn-beijing.volces.com/api/v3",
    model="doubao-seed-2-2-turbo-261215",
    api_key="ark-demo-1234567890",
    api_key_env="ARK_API_KEY",
    provider="ark",
)

REPLY = (
    "Textual 的核心是「消息驱动 + 响应式布局」：\n\n"
    "1. compose() 里声明静态骨架；\n"
    "2. @work 把阻塞任务丢到线程；\n"
    "3. 主线程只消费队列、刷新控件。\n\n"
    "这样界面永远不会被网络请求冻住。"
)


def fake_stream(cfg, messages, should_stop=None):
    for ch in REPLY:
        yield Chunk(text=ch)
    yield Chunk(usage={"prompt_tokens": 128, "completion_tokens": 96})


async def main() -> None:
    out = ROOT / "docs"
    out.mkdir(exist_ok=True)
    app_mod.stream_chat = fake_stream

    app = XTui(CFG, ask_model=False)  # 预览图只要主界面，跳过选模型引导
    async with app.run_test(size=(96, 28)) as pilot:
        await pilot.pause(0.1)
        app.save_screenshot(str(out / "preview-start.svg"))

        from textual.widgets import Input

        inp = app.query_one(Input)
        inp.value = "Textual 的界面是怎么做到不卡住的？"
        app.post_message(Input.Submitted(inp, inp.value))
        for _ in range(60):
            await pilot.pause(0.05)
        app.save_screenshot(str(out / "preview-chat.svg"))

    print("saved:", out / "preview-start.svg", out / "preview-chat.svg")


if __name__ == "__main__":
    asyncio.run(main())
