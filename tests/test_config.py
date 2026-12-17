"""config 层单测：预设解析、环境变量优先级、缺 key 报错。"""

from __future__ import annotations

import pytest

from xtui import config
from xtui.config import PRESETS, build_config


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    for name in list(config.PRESETS):
        monkeypatch.delenv(config.PRESETS[name][1], raising=False)
    for name in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "XTUI_PROVIDER", "XTUI_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    yield


def test_preset_defaults():
    cfg = build_config(provider="deepseek", api_key="sk-abc")
    assert cfg.base_url == PRESETS["deepseek"][0]
    assert cfg.model == PRESETS["deepseek"][2]
    assert cfg.base_url.startswith("https://")
    assert cfg.endpoint.endswith("/chat/completions")
    assert cfg.provider == "deepseek"


def test_endpoint_no_double_slash():
    cfg = build_config(base_url="https://proxy.test/v1/", model="m", api_key="k")
    assert cfg.endpoint == "https://proxy.test/v1/chat/completions"


def test_cli_overrides_env(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "from-env")
    cfg = build_config(provider="deepseek", model="cli-model", api_key="cli-key")
    assert cfg.model == "cli-model"
    assert cfg.api_key == "cli-key"


def test_key_from_env(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-from-env")
    cfg = build_config(provider="deepseek")
    assert cfg.api_key == "sk-from-env"
    assert cfg.has_key
    assert "…" in cfg.masked_key()


def test_detect_skips_providers_without_key(monkeypatch):
    monkeypatch.setenv("ARK_API_KEY", "ark-key")
    assert config.detect_provider() == "ark"


def test_missing_key_exits():
    with pytest.raises(SystemExit) as ei:
        build_config(provider="deepseek")
    assert "DEEPSEEK_API_KEY" in str(ei.value.code)


def test_ollama_needs_no_key():
    cfg = build_config(provider="ollama")
    assert cfg.has_key is True
    assert cfg.model == "qwen2.5:7b"


def test_custom_base_url_needs_no_key():
    cfg = build_config(base_url="http://127.0.0.1:8000/v1", model="local")
    assert cfg.has_key is True
    assert cfg.masked_key() == "(无需 key)"


def test_unknown_provider_exits():
    with pytest.raises(SystemExit):
        build_config(provider="nope", api_key="k")


def test_load_dotenv_does_not_override(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# comment\nFOO=bar\nexport BAZ='qux'\nBAD LINE\n", encoding="utf-8")
    monkeypatch.setenv("FOO", "keep-me")
    monkeypatch.delenv("BAZ", raising=False)
    config.load_dotenv(env)
    import os

    assert os.environ["FOO"] == "keep-me"
    assert os.environ["BAZ"] == "qux"


def test_temperature_and_timeout(monkeypatch):
    monkeypatch.setenv("XTUI_TEMPERATURE", "0.2")
    monkeypatch.setenv("XTUI_TIMEOUT", "30")
    cfg = build_config(provider="deepseek", api_key="k")
    assert cfg.temperature == 0.2
    assert cfg.timeout == 30.0
