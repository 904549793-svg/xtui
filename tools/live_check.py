"""真实链路冒烟：不开窗口，用 headless 驱动完整界面 + 真实 API 跑一轮对话。

用法：
    python tools/live_check.py                 # 用 ARK_API_KEY + 默认 ark 模型
    python tools/live_check.py deepseek        # 换成别的预设

会真的消耗少量 token（约 100 以内）。
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from textual.widgets import Input  # noqa: E402

from xtui.app import Bubble, XTui  # noqa: E402
from xtui.config import build_config  # noqa: E402

QUESTION = "只回答两个字：你叫什么名字？"


async def main() -> int:
    provider = sys.argv[1] if len(sys.argv) > 1 else "ark"
    cfg = build_config(provider=provider)
    print(f"provider={cfg.provider} model={cfg.model}")
    print(f"问题：{QUESTION}")

    app = XTui(cfg)
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause(0.1)
        inp = app.query_one(Input)
        inp.value = QUESTION
        app.post_message(Input.Submitted(inp, QUESTION))

        # 最多等 60 秒，等 usage 出现（= 这一轮真的结束了）
        for _ in range(600):
            await pilot.pause(0.1)
            if not app._busy and app._usage:
                break

        bubbles = list(app.query(Bubble))
        print("\n--- 界面气泡 ---")
        for b in bubbles:
            text = str(b.content).replace("\n", "\n    ")
            print(f"[{b.role}] {text[:300]}")
        print("\n--- 状态 ---")
        print("usage:", app._usage)
        print("turns:", app._turns, "| busy:", app._busy)

        ok = bool(app._usage) and any(b.role == "assistant" for b in bubbles)
        print("\n" + ("✓ 全链路 OK" if ok else "✗ 失败"))
        return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
