"""xtui 的界面层：一个 Textual App，只负责"聊天"这一件事。

三条硬规则（Textual 的通病）：
  1. 网络 IO 会阻塞事件循环 → 必须跑在 thread worker 里
  2. 非主线程不能碰控件 → 用 queue.Queue 交给主线程消费
  3. 每个 token 都重绘会闪烁 → 50ms 定时批量 flush
"""

from __future__ import annotations

import queue
import time

from rich.markup import escape
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, VerticalScroll
from textual.widgets import Footer, Header, Input, Static

from .client import ApiError, Cancelled, stream_chat
from .config import Config
from .picker import ModelPickerScreen
from .welcome import render_welcome

FLUSH_INTERVAL = 0.05  # 秒，流式刷新节流

HELP_TEXT = """可用命令：
  /clear   清空屏幕（不删上下文）
  /new     清空上下文，重新开始
  /help    显示这份帮助
  /exit    退出

快捷键：
  Esc      中断正在生成的回答
  Ctrl+L   清屏
  Ctrl+C   退出
"""


class Bubble(Static):
    """一条消息气泡。"""

    def __init__(self, role: str, content: str = "", markup: bool = True) -> None:
        super().__init__(content, markup=markup, classes=f"bubble {role}")
        self.role = role


class ChatLog(VerticalScroll):
    """可滚动的消息列表。"""

    def add(self, role: str, content: str = "", markup: bool = True) -> Bubble:
        bubble = Bubble(role, content, markup=markup)
        self.mount(bubble)
        self.scroll_end(animate=False)
        return bubble

    def clear_all(self) -> None:
        for child in list(self.children):
            child.remove()


class XTui(App):
    CSS = """
    Screen { background: $surface; }

    Header { background: $primary-darken-2; }

    #status {
        height: 1;
        padding: 0 2;
        color: $text-muted;
        background: $panel;
    }

    #log {
        height: 1fr;
        padding: 1 2;
        scrollbar-size: 1 1;
    }

    Bubble {
        width: 100%;
        height: auto;
        padding: 0 1;
        margin: 0 0 1 0;
    }

    Bubble.user {
        border-left: thick $accent;
        color: $text;
        background: $boost;
    }

    Bubble.assistant {
        border-left: thick $success-darken-1;
    }

    Bubble.notice {
        color: $text-muted;
        border-left: thick $warning;
    }

    Bubble.error {
        color: $error;
        border-left: thick $error;
    }

    Bubble.welcome {
        color: $text;
        background: $panel;
        border-left: thick $accent;
        padding: 0 2;
        margin-bottom: 1;
    }

    /*
    输入条：Round 边框只能画在容器上，Input 自身必须去边框、背景透明，
    否则会出现「框中框」和一块底色。字数用固定宽度右对齐，这样
    数字多少都不会让输入区宽度跳动。
    */
    #promptbar {
        dock: bottom;
        height: 3;
        margin: 0 1 1 1;
        padding: 0 1;
        layout: horizontal;
        border: round $accent 30%;
        background: $surface;
    }

    #promptbar:focus-within {
        border: round $accent;
    }

    #prompt-mark {
        width: 3;
        height: 1;
        color: $text-muted;
    }

    #promptbar:focus-within #prompt-mark {
        color: $accent;
        text-style: bold;
    }

    #prompt {
        width: 1fr;
        height: 1;
        border: none;
        padding: 0;
        background: transparent;
    }

    #prompt-count {
        width: 6;
        height: 1;
        padding: 0 0 0 1;
        color: $text-muted;
        text-align: right;
    }

    Footer { background: $panel; }
    """

    BINDINGS = [
        Binding("ctrl+c", "interrupt", "退出/中断", priority=True, show=False),
        # escape 不能用 priority：priority binding 会抢在 Screen 之前消费按键，
        # 导致启动引导页（ModalScreen）收不到 Esc。主屏没有其他 widget 绑定 Esc，
        # 所以普通 binding 依然能中断生成。
        Binding("escape", "cancel", "中断", show=False),
        Binding("ctrl+l", "clear_screen", "清屏", show=True),
        Binding("ctrl+q", "quit", "退出", show=True),
    ]

    def __init__(self, cfg: Config, ask_model: bool | None = None) -> None:
        super().__init__()
        self.cfg = cfg
        # None → 看配置：命令行没给 -m 就先弹选模型引导
        self._ask_model = (not cfg.model_explicit) if ask_model is None else ask_model
        self.model_count: int | None = None
        self.title = "xtui"
        self.sub_title = f"{cfg.provider} · {cfg.model}"
        self.messages: list[dict] = [{"role": "system", "content": cfg.system}]
        self._q: queue.Queue[tuple[str, object]] = queue.Queue()
        self._busy = False
        self._cancel = False
        self._turns = 0
        self._t0 = 0.0
        self._usage: dict = {}
        self._live: Bubble | None = None
        self._text_parts: list[str] = []
        self._reason_parts: list[str] = []
        self._dirty = False

    # ---------------------------------------------------------------- 布局

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("", id="status")
        yield ChatLog(id="log")
        with Container(id="promptbar"):
            yield Static("›", id="prompt-mark")
            yield Input(placeholder="说点什么…（/help 看命令）", id="prompt")
            yield Static("0", id="prompt-count")
        yield Footer()

    def on_mount(self) -> None:
        self._update_status()
        self.set_interval(FLUSH_INTERVAL, self._pump)
        if self._ask_model:
            self.push_screen(ModelPickerScreen(self.cfg), self._model_chosen)
        else:
            self._show_welcome()

    def _model_chosen(self, model: str | None) -> None:
        if model:
            self.cfg.model = model
        self.sub_title = f"{self.cfg.provider} · {self.cfg.model}"
        self._update_status()
        self._show_welcome()

    def _show_welcome(self) -> None:
        log = self.query_one(ChatLog)
        log.clear_all()
        log.add("welcome", render_welcome(self.cfg, self.model_count), markup=True)
        self.query_one(Input).focus()

    def _update_status(self) -> None:
        up = self._usage.get("prompt_tokens")
        down = self._usage.get("completion_tokens")
        bits = [f"[cyan]{escape(self.cfg.model)}[/]"]
        bits.append(f"[dim]{escape(self.cfg.provider)}[/]")
        bits.append(f"上下文 {len(self.messages) - 1} 条")
        if up or down:
            bits.append(f"↑{up or 0} ↓{down or 0}")
        else:
            bits.append("↑- ↓-")
        if self._busy:
            elapsed = time.perf_counter() - self._t0
            n = len("".join(self._text_parts))
            speed = n / elapsed if elapsed > 0.05 else 0
            bits.append(f"[yellow]生成中 {elapsed:.1f}s · {speed:.0f} 字/秒[/]")
        else:
            bits.append(f"[dim]已对话 {self._turns} 轮[/]")
        self.query_one("#status", Static).update(" · ".join(bits))

    # ---------------------------------------------------------------- 输入

    def on_input_changed(self, event: Input.Changed) -> None:
        """实时把字数送到右边的计数器。"""
        if event.input.id != "prompt":
            return
        self.query_one("#prompt-count", Static).update(str(len(event.value)))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        event.input.value = ""
        if not text:
            return
        if text.startswith("/"):
            self._run_command(text)
            return
        if self._busy:
            self.query_one(ChatLog).add(
                "notice", "[yellow]还在生成中[/] · 等它说完，或按 Esc 中断"
            )
            return

        self.messages.append({"role": "user", "content": text})
        self.query_one(ChatLog).add(
            "user", f"[bold cyan]你 ❯[/] {escape(text)}"
        )
        self._start_turn()

    def _run_command(self, raw: str) -> None:
        cmd = raw[1:].split()[0].lower() if raw[1:].strip() else ""
        log = self.query_one(ChatLog)
        if cmd in ("exit", "quit", "q"):
            self.exit()
        elif cmd == "clear":
            log.clear_all()
        elif cmd == "new":
            self._cancel = True
            self.messages = [{"role": "system", "content": self.cfg.system}]
            self._turns = 0
            self._usage = {}
            self._update_status()
            self._show_welcome()
        elif cmd in ("help", "?"):
            log.add("notice", f"[dim]{escape(HELP_TEXT)}[/]")
        else:
            log.add("notice", f"[yellow]未知命令[/] [bold]/{escape(cmd)}[/] · 试试 /help")

    # ---------------------------------------------------------------- 生成

    def _start_turn(self) -> None:
        self._busy = True
        self._cancel = False
        self._usage = {}
        self._text_parts = []
        self._reason_parts = []
        self._dirty = False
        self._t0 = time.perf_counter()
        self._live = self.query_one(ChatLog).add(
            "assistant", "[bold green]AI ❯[/] [dim]▌[/]", markup=True
        )
        self._update_status()
        self._stream_turn()

    @work(thread=True, exclusive=True, group="chat")
    def _stream_turn(self) -> None:
        """在后台线程里跑 HTTP 流，结果全部丢进队列。"""
        try:
            for chunk in stream_chat(self.cfg, self.messages, should_stop=lambda: self._cancel):
                if chunk.reasoning:
                    self._q.put(("reason", chunk.reasoning))
                if chunk.text:
                    self._q.put(("text", chunk.text))
                if chunk.usage:
                    self._q.put(("usage", chunk.usage))
            self._q.put(("done", None))
        except Cancelled:
            self._q.put(("cancelled", None))
        except ApiError as e:
            self._q.put(("error", str(e)))
        except Exception as e:  # noqa: BLE001
            self._q.put(("error", f"{type(e).__name__}: {e}"))

    # ---------------------------------------------------------------- 主线程消费

    def _pump(self) -> None:
        if not self._busy or not self.is_running:
            return
        finished: tuple[str, object] | None = None
        while True:
            try:
                kind, value = self._q.get_nowait()
            except queue.Empty:
                break
            if kind == "text":
                self._text_parts.append(str(value))
                self._dirty = True
            elif kind == "reason":
                self._reason_parts.append(str(value))
                self._dirty = True
            elif kind == "usage":
                self._usage = dict(value)  # type: ignore[arg-type]
            else:  # done / cancelled / error
                finished = (kind, value)
                break
        if self._dirty:
            self._render_live()
            self._dirty = False
        if finished and self.is_running:
            self._finish(*finished)
        else:
            self._update_status()

    def _render_live(self) -> None:
        if self._live is None:
            return
        body = escape("".join(self._text_parts))
        head = ""
        if self._reason_parts:
            thought = escape("".join(self._reason_parts))
            head = f"[dim italic]💭 {thought}[/]\n\n"
        self._live.update(f"[bold green]AI ❯[/] {head}{body} [dim]▌[/]")
        self.query_one(ChatLog).scroll_end(animate=False)

    def _finish(self, kind: str, value: object) -> None:
        self._busy = False
        text = "".join(self._text_parts)
        elapsed = max(time.perf_counter() - self._t0, 1e-6)
        log = self.query_one(ChatLog)

        if kind == "done" and text.strip():
            self.messages.append({"role": "assistant", "content": text})
            self._turns += 1
            head = ""
            if self._reason_parts:
                head = f"[dim italic]💭 {escape(''.join(self._reason_parts))}[/]\n\n"
            if self._live is not None:
                self._live.update(f"[bold green]AI ❯[/] {head}{escape(text)}")
        elif kind == "cancelled":
            if self._live is not None:
                self._live.remove()
            if text.strip():
                self.messages.append({"role": "assistant", "content": text})
                log.add("assistant", f"[bold green]AI ❯[/] {escape(text)}")
            log.add("notice", f"[yellow]已中断[/] · {len(text)} 字 · {elapsed:.1f}s")
        else:  # error
            if self._live is not None:
                self._live.remove()
            log.add("error", f"[bold red]✗ 出错了[/]\n{escape(str(value))}")
            if len(self.messages) > 1 and self.messages[-1]["role"] == "user":
                self.messages.pop()  # 失败的这一轮不留在上下文里

        self._live = None
        self._cancel = False
        self._update_status()
        if self.is_running:
            self.query_one(Input).focus()
        log.scroll_end(animate=False)

    # ---------------------------------------------------------------- 快捷键

    def action_cancel(self) -> None:
        if not self._busy:
            return
        self._cancel = True
        self.query_one(ChatLog).add("notice", "[yellow]正在中断…[/]")

    def action_interrupt(self) -> None:
        if self._busy:
            self.action_cancel()
        else:
            self.exit()

    def action_clear_screen(self) -> None:
        self.query_one(ChatLog).clear_all()

    def action_quit(self) -> None:
        self.exit()

    def on_unmount(self) -> None:
        self._cancel = True
