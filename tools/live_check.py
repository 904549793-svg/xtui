"""真实链路冒烟：不开窗口，用 headless 驱动完整界面 + 真实 API。

覆盖完整启动流程：拉真实模型列表 → 选模型 → 欢迎页 → 真问一句 → 收 usage。

用法：
    python tools/live_check.py            # 当前默认供应商（读 ~/.config/xtui/.env）
    python tools/live_check.py ark        # 指定供应商

会真的消耗少量 token（约 100 以内）。
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from textual.widgets import Input, OptionList  # noqa: E402

from xtui.app import Bubble, XTui  # noqa: E402
from xtui.config import build_config, load_env_files  # noqa: E402
from xtui.picker import ModelPickerScreen  # noqa: E402

QUESTION = "只回答两个字：你叫什么名字？"


async def wait_for(pilot, predicate, rounds=300, delay=0.05) -> bool:
    for _ in range(rounds):
        await pilot.pause(delay)
        if predicate():
            return True
    return False


async def main() -> int:
    load_env_files()
    provider = sys.argv[1] if len(sys.argv) > 1 else None
    cfg = build_config(provider=provider)
    print(f"provider={cfg.provider}  默认模型={cfg.model}")

    app = XTui(cfg)  # ask_model=None → 没给 -m 就先弹引导
    async with app.run_test(size=(100, 30)) as pilot:
        is_picker = await wait_for(
            pilot, lambda: isinstance(app.screen, ModelPickerScreen), rounds=40
        )
        print(f"启动引导页: {'出现' if is_picker else '未出现（已指定 -m）'}")

        if is_picker:
            lst = app.screen.query_one("#picker-list", OptionList)
            filled = await wait_for(pilot, lambda: lst.option_count > 0, rounds=200)
            print(f"拉取模型列表: {'成功 · ' + str(lst.option_count) + ' 个' if filled else '失败 · 回退手输'}")
            # 用默认模型：Enter 确认高亮项（= 当前默认）
            await pilot.press("enter")
            await wait_for(pilot, lambda: not isinstance(app.screen, ModelPickerScreen), rounds=100)

        has_welcome = await wait_for(
            pilot, lambda: any(b.role == "welcome" for b in app.query(Bubble)), rounds=100
        )
        print(f"欢迎页: {'已渲染' if has_welcome else '未出现'}")
        print(f"当前模型: {app.cfg.model}")

        inp = app.query_one(Input)
        inp.value = QUESTION
        app.post_message(Input.Submitted(inp, QUESTION))
        done = await wait_for(
            pilot, lambda: not app._busy and bool(app._usage), rounds=600
        )

        print("\n--- 界面气泡 ---")
        for b in app.query(Bubble):
            text = str(b.content).replace("\n", "\n    ")
            print(f"[{b.role}] {text[:260]}")
        print("\n--- 状态 ---")
        print("usage:", app._usage)
        print("turns:", app._turns, "| busy:", app._busy)

        ok = (
            has_welcome
            and done
            and any(b.role == "assistant" for b in app.query(Bubble))
        )
        print("\n" + ("✓ 全链路 OK" if ok else "✗ 失败"))
        return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
