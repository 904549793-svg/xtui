"""生成引导页/欢迎页的真实渲染截图（Textual 内置 SVG 导出）。

    python tools/shots.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from xtui import picker as picker_mod
from xtui.app import XTui
from xtui.config import Config
from xtui.picker import ModelPickerScreen

FAKE = [
    "doubao-seed-2-2-turbo-261215",
    "deepseek-v4-1-flash-261214",
    "kimi-k3-1-pro-261024",
    "glm-5-4-261123",
    "doubao-seed-2-1-pro-260915",
    "qwen3-32b-20250429",
]

CFG = Config(
    base_url="https://ark.cn-beijing.volces.com/api/v3",
    model="doubao-seed-2-2-turbo-261215",
    api_key="ark-demo-1234567890",
    api_key_env="ARK_API_KEY",
    provider="ark",
    model_explicit=False,
)

OUT = ROOT / "docs"


async def main() -> None:
    picker_mod.list_models = lambda cfg, timeout=30.0: FAKE

    app = XTui(CFG, ask_model=True)
    async with app.run_test(size=(84, 26)) as pilot:
        for _ in range(100):
            await pilot.pause(0.02)
            if isinstance(app.screen, ModelPickerScreen):
                break
        for _ in range(100):
            await pilot.pause(0.02)
            lst = app.screen.query_one("#picker-list")
            if getattr(lst, "option_count", 0) == len(FAKE):
                break
        app.save_screenshot("picker.svg", str(OUT))

        await pilot.press("enter")
        for _ in range(100):
            await pilot.pause(0.02)
            if not isinstance(app.screen, ModelPickerScreen):
                break
        await pilot.pause(0.3)
        app.save_screenshot("welcome.svg", str(OUT))

    print("saved:", OUT / "picker.svg", OUT / "welcome.svg")


if __name__ == "__main__":
    asyncio.run(main())
