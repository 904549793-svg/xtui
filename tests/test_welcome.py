"""欢迎页是纯函数：给配置，出字符串。测它不需要 App、不需要网络。"""

from __future__ import annotations

import re

from xtui.config import Config
from xtui.welcome import LOGO, provider_label, render_welcome


def make_cfg(**kw) -> Config:
    base = dict(
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        model="doubao-seed-2-2-turbo-261215",
        api_key="ark-test",
        api_key_env="ARK_API_KEY",
        provider="ark",
    )
    base.update(kw)
    return Config(**base)


def test_welcome_greets_xuebaobao():
    text = render_welcome(make_cfg())
    assert "雪宝宝" in text


def test_welcome_shows_model_and_provider():
    text = render_welcome(make_cfg())
    assert "doubao-seed-2-2-turbo-261215" in text
    assert "火山方舟" in text


def test_welcome_shows_model_count_when_known():
    assert "可用 54 个模型" in render_welcome(make_cfg(), model_count=54)
    assert "可用" not in render_welcome(make_cfg(), model_count=None)


def test_welcome_escapes_model_name():
    # 模型名里的方括号不能当成 Rich 标记，否则渲染会出错或被吞掉
    text = render_welcome(make_cfg(model="weird[bold]name"))
    assert r"\[bold]" in text


def test_logo_lines_are_equal_width():
    # 大字 logo 一旦不等宽，终端里就会歪
    widths = {len(line) for line in LOGO}
    assert len(widths) == 1, f"logo 各行宽度不一致: {widths}"


def test_logo_has_no_markup_characters():
    # logo 会被拼进 Rich markup，出现 [ 或 ] 会被当成标记
    assert not re.search(r"[\[\]]", "".join(LOGO))


def test_provider_label_falls_back_to_raw_name():
    assert provider_label("ark") == "火山方舟"
    assert provider_label("mystery") == "mystery"
    assert provider_label("") == "自定义端点"
