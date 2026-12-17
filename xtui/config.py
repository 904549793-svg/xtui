"""xtui 的配置层：环境变量 / .env / 命令行参数 → Config。

刻意保持很薄：只认 OpenAI 兼容接口，不引入配置文件格式。
优先级：命令行参数 > 进程环境变量 > .env 文件 > 供应商预设默认值。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# 常见供应商预设：(base_url, api_key 环境变量名, 默认模型)
PRESETS: dict[str, tuple[str, str, str]] = {
    "deepseek": ("https://api.deepseek.com/v1", "DEEPSEEK_API_KEY", "deepseek-chat"),
    "ark": ("https://ark.cn-beijing.volces.com/api/v3", "ARK_API_KEY", "doubao-seed-2-2-turbo-261215"),
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY", "gpt-4o-mini"),
    "siliconflow": ("https://api.siliconflow.cn/v1", "SILICONFLOW_API_KEY", "deepseek-ai/DeepSeek-V3"),
    "ollama": ("http://127.0.0.1:11434/v1", "", "qwen2.5:7b"),
}

# 没指定 --provider 时的探测顺序
_AUTODETECT = ("deepseek", "ark", "openai", "siliconflow", "ollama")

DEFAULT_SYSTEM = "你是一个乐于助人的助手，回答简洁准确，默认使用中文。"


def load_dotenv(path: Path | str = ".env") -> None:
    """极简 .env 读取：只认 KEY=VALUE 和 # 注释，不覆盖已有环境变量。"""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


def load_env_files(files: tuple[Path, ...] | None = None) -> list[Path]:
    """按优先级加载 .env：当前目录 → 家目录 → ~/.config/xtui/.env。

    先加载的优先——因为 load_dotenv 只填补空缺，不覆盖已存在的变量。
    返回实际加载到的文件列表（供 --verbose 或测试断言用）。
    """
    order = files or (
        Path.cwd() / ".env",
        Path.home() / ".env",
        Path.home() / ".config" / "xtui" / ".env",
    )
    loaded: list[Path] = []
    for path in order:
        if Path(path).is_file():
            load_dotenv(path)
            loaded.append(Path(path))
    return loaded


@dataclass
class Config:
    base_url: str
    model: str
    api_key: str = ""
    api_key_env: str = ""
    provider: str = ""
    system: str = DEFAULT_SYSTEM
    temperature: float = 0.7
    max_tokens: int | None = None
    timeout: float = 120.0
    require_key: bool = True
    # 模型名是否由用户显式指定（命令行 -m）。False 时界面会先弹选模型引导。
    model_explicit: bool = False

    @property
    def endpoint(self) -> str:
        return self.base_url.rstrip("/") + "/chat/completions"

    @property
    def has_key(self) -> bool:
        return bool(self.api_key) or not self.require_key

    def masked_key(self) -> str:
        if not self.api_key:
            return "(无需 key)"
        k = self.api_key
        return k[:4] + "…" + k[-4:] if len(k) > 12 else "…"


def detect_provider() -> str:
    for name in _AUTODETECT:
        _, key_env, _ = PRESETS[name]
        if not key_env or os.environ.get(key_env):
            return name
    return "deepseek"


def build_config(
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    system: str | None = None,
    temperature: float | None = None,
    timeout: float | None = None,
) -> Config:
    name = (provider or os.environ.get("XTUI_PROVIDER") or detect_provider()).strip().lower()
    preset = PRESETS.get(name)
    if preset is None and not base_url:
        raise SystemExit(
            f"未知供应商 {name!r}。可选：{', '.join(PRESETS)}\n"
            f"或者用 --base-url 直接指定 OpenAI 兼容端点。"
        )
    p_url, p_key_env, p_model = preset or ("", "", "")

    custom_endpoint = bool(base_url) and not (provider or os.environ.get("XTUI_PROVIDER"))
    if custom_endpoint:
        # 显式给了自定义端点：可能是免 key 的本地/代理服务，不强制要 key
        preset, p_key_env, p_model = None, "", ""

    final_url = base_url or os.environ.get("OPENAI_BASE_URL") or p_url
    if not final_url:
        raise SystemExit("缺少 --base-url（该供应商没有内置地址）")

    key_env = p_key_env or "OPENAI_API_KEY"
    final_key = api_key or os.environ.get(key_env, "") or os.environ.get("OPENAI_API_KEY", "")

    # 只有"已知供应商自带 key 环境变量"的情况才强制要有 key
    require_key = preset is not None and bool(p_key_env)

    cfg = Config(
        base_url=final_url,
        model=model or os.environ.get("XTUI_MODEL") or p_model or "gpt-4o-mini",
        api_key=final_key,
        api_key_env=key_env,
        provider=name,
        system=system or os.environ.get("XTUI_SYSTEM") or DEFAULT_SYSTEM,
        temperature=float(
            temperature if temperature is not None else os.environ.get("XTUI_TEMPERATURE", 0.7)
        ),
        timeout=float(timeout if timeout is not None else os.environ.get("XTUI_TIMEOUT", 120)),
        require_key=require_key,
        model_explicit=model is not None,
    )
    if not cfg.has_key:
        raise SystemExit(
            f"没找到 API key。请设置环境变量 {key_env}，或用 --api-key 传入。"
        )
    return cfg
