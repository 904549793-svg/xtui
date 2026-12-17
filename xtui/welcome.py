"""启动时的欢迎页。

单独一个模块，是因为它是**纯函数**：给定配置，返回一段 Rich markup 字符串。
没有 App、没有控件、没有网络 —— 所以能直接单测，也能在 `--check` 里复用。
"""

from __future__ import annotations

from rich.markup import escape

from .config import Config

# 手写的大字 logo。只用 5 行，且每行等宽 —— 终端字体对 █ 的宽度处理不一致，
# 行数越多越容易错位。宁可小一点，也不要糊成一片。
LOGO = (
    " ██  ██   ███    ██  ██    ██ ",
    "  ████     █     ██  ██     █ ",
    "   ██      █     ██  ██     █ ",
    "  ████     █     ██  ██     █ ",
    " ██  ██    █      ████     ██ ",
)

PROVIDER_LABEL = {
    "ark": "火山方舟",
    "deepseek": "DeepSeek",
    "openai": "OpenAI",
    "siliconflow": "硅基流动",
    "ollama": "本地 ollama",
}


def provider_label(provider: str) -> str:
    return PROVIDER_LABEL.get(provider, provider or "自定义端点")


def render_welcome(cfg: Config, model_count: int | None = None) -> str:
    """返回欢迎页的 Rich markup。调用方负责 escape 之外的渲染。"""
    logo = "\n".join(f"[bold cyan]{line}[/]" for line in LOGO)

    bits = [f"[dim]{escape(provider_label(cfg.provider))}[/]"]
    if model_count:
        bits.append(f"[dim]可用 {model_count} 个模型[/]")
    bits.append("[green]已就绪[/]")

    name = escape(cfg.model)
    return (
        f"\n{logo}\n\n"
        f"    [bold]欢迎回来，雪宝宝 ✨[/]\n\n"
        f"    [dim]模型[/]  [cyan]{name}[/]\n"
        f"    [dim]服务[/]  {' · '.join(bits)}\n"
        f"    [dim]端点[/]  [dim]{escape(cfg.base_url)}[/]\n\n"
        f"    [dim]/help 看命令 · Esc 中断生成 · Ctrl+Q 退出[/]\n"
    )
