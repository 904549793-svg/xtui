"""命令行入口：解析参数 → 建配置 → 起 TUI。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .config import PRESETS, build_config, load_dotenv


def _fix_console_encoding() -> None:
    """Windows 控制台默认 GBK，中文/emoji 会炸。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="xtui",
        description="在终端里和任意 OpenAI 兼容模型聊天。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "供应商预设：\n  "
            + "\n  ".join(f"{k:<12}{v[0]}" for k, v in PRESETS.items())
            + "\n\n例子：\n"
            "  xtui                                   # 自动探测 key，默认 deepseek\n"
            "  xtui -p ark -m doubao-seed-1-6-250615\n"
            "  xtui -b https://my-proxy/v1 -m gpt-4o-mini\n"
            "  xtui --check                           # 只测连通，不进界面\n"
        ),
    )
    p.add_argument("provider_pos", nargs="?", metavar="provider", help=f"供应商预设名：{', '.join(PRESETS)}")
    p.add_argument("-p", "--provider", help="同上面的位置参数（二选一）")
    p.add_argument("-m", "--model", help="模型名，覆盖预设默认值")
    p.add_argument("-b", "--base-url", help="自定义 OpenAI 兼容 base_url")
    p.add_argument("-k", "--api-key", help="直接传 key（不推荐，会进 shell 历史）")
    p.add_argument("-s", "--system", help="系统提示词")
    p.add_argument("-t", "--temperature", type=float, help="采样温度，默认 0.7")
    p.add_argument("--timeout", type=float, help="请求超时秒数，默认 120")
    p.add_argument("--check", action="store_true", help="只做一次连通性检查然后退出")
    p.add_argument("-M", "--models", action="store_true", help="列出该端点可用的模型然后退出")
    p.add_argument("-v", "--version", action="version", version=f"xtui {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    _fix_console_encoding()
    args = build_parser().parse_args(argv)

    # 找 .env：当前目录 → 家目录 → ~/.config/xtui/.env
    for candidate in (
        Path.cwd() / ".env",
        Path.home() / ".env",
        Path.home() / ".config" / "xtui" / ".env",
    ):
        load_dotenv(candidate)

    try:
        cfg = build_config(
            provider=args.provider or args.provider_pos,
            model=args.model,
            base_url=args.base_url,
            api_key=args.api_key,
            system=args.system,
            temperature=args.temperature,
            timeout=args.timeout,
        )
    except SystemExit as e:
        print(e.code, file=sys.stderr)
        return 2

    if args.check or args.models:
        from .client import ApiError, list_models, ping

        if args.models:
            try:
                ids = list_models(cfg)
            except ApiError as e:
                print(f"✗ {e}", file=sys.stderr)
                return 1
            if ids:
                print(f"{cfg.provider} · {len(ids)} 个可用模型：")
                for mid in ids:
                    print("  " + mid)
                print(f"\n用法：xtui {cfg.provider} -m <模型名>")
            else:
                print("该端点没有返回模型列表（多数本地/代理服务不支持）。")
            return 0

        ok, msg = ping(cfg)
        print(("✓ " if ok else "✗ ") + msg)
        print(f"  端点 {cfg.base_url} · 模型 {cfg.model}")
        return 0 if ok else 1

    from .app import XTui

    XTui(cfg).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
