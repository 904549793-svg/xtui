"""启动引导：从供应商的可用模型里挑一个。

设计取舍：
  - 拉列表要发 HTTP，所以放在 thread worker 里，UI 先显示"正在拉取…"。
  - 拉到 → 显示可选项，默认高亮当前预设模型，Enter 确认。
  - 拉不到（本地端点/代理不支持 /models）→ 自动回退成手输输入框，
    这样 ollama、自建网关也能用，不会因为一个可选接口不可用就卡死。
  - Esc 一律回到默认模型，不退出程序 —— 误按 Esc 就把人踢出去太粗暴。
"""

from __future__ import annotations

from textual import work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from .client import ApiError, list_models
from .config import Config


class ModelPickerScreen(ModalScreen[str]):
    """返回选中的模型名；Esc 返回配置里当前的默认模型。"""

    BINDINGS = [Binding("escape", "use_default", "用默认模型")]

    CSS = """
    ModelPickerScreen {
        align: center middle;
        background: $surface 60%;
    }

    #picker {
        width: 78;
        height: auto;
        max-height: 90%;
        border: round $accent;
        background: $surface;
        padding: 1 2;
    }

    #picker-title {
        text-style: bold;
        color: $accent;
        margin-bottom: 1;
    }

    #picker-status {
        color: $text-muted;
        margin-bottom: 1;
    }

    #picker-list {
        height: auto;
        max-height: 14;
        scrollbar-size: 1 1;
    }

    #picker-manual {
        display: none;
        border: tall $accent 40%;
    }

    #picker-hint {
        color: $text-muted;
        margin-top: 1;
    }
    """

    def __init__(self, cfg: Config) -> None:
        super().__init__()
        self.cfg = cfg
        self._ids: list[str] = []

    def compose(self) -> ComposeResult:
        with Container(id="picker"):
            yield Static("选个模型", id="picker-title")
            yield Static("正在拉取可用模型…", id="picker-status")
            yield OptionList(id="picker-list")
            yield Input(
                placeholder="模型名，例如 doubao-seed-2-2-turbo-261215",
                id="picker-manual",
            )
            yield Static(
                "↑↓ 选择 · Enter 确认 · Esc 用默认模型",
                id="picker-hint",
            )

    def on_mount(self) -> None:
        self.query_one("#picker-list", OptionList).display = False
        self._load()

    # ------------------------------------------------------------ 拉列表

    @work(thread=True, group="models")
    def _load(self) -> None:
        try:
            ids = list_models(self.cfg)
        except ApiError:
            ids = []
        self.app.call_from_thread(self._fill, ids)

    def _fill(self, ids: list[str]) -> None:
        status = self.query_one("#picker-status", Static)
        optlist = self.query_one("#picker-list", OptionList)

        # 顺手把数量告诉 App，欢迎页要用
        self.app.model_count = len(ids) or None

        if not ids:
            status.update("[yellow]这个端点没有返回模型列表[/] · 直接输入模型名")
            manual = self.query_one("#picker-manual", Input)
            manual.display = True
            manual.focus()
            return

        status.update(f"[dim]共 {len(ids)} 个模型 · 当前[/] [cyan]{self.cfg.model}[/]")
        self._ids = ids
        optlist.display = True
        optlist.add_options([Option(m, id=m) for m in ids])
        if self.cfg.model in ids:
            optlist.highlighted = ids.index(self.cfg.model)
        optlist.focus()

    # ------------------------------------------------------------ 交互

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.dismiss(str(event.option.id or self.cfg.model))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.dismiss(event.value.strip() or self.cfg.model)

    def action_use_default(self) -> None:
        self.dismiss(self.cfg.model)
