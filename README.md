# xtui

在终端里和**任意 OpenAI 兼容模型**聊天的小工具。一个 Textual App，除 `textual` / `rich` 外零依赖（HTTP 用标准库 `urllib`）。

启动时先让你挑模型，确认后出一张欢迎页：

```
 ⭘ xtui — ark · doubao-seed-2-2-turbo-261215

          ██  ██   ███    ██  ██    ██
           ████     █     ██  ██     █
            ██      █     ██  ██     █
           ████     █     ██  ██     █
          ██  ██    █      ████     ██

    欢迎回来，雪宝宝 ✨

    模型  doubao-seed-2-2-turbo-261215
    服务  火山方舟 · 可用 54 个模型 · 已就绪
    端点  https://ark.cn-beijing.volces.com/api/v3

    /help 看命令 · Esc 中断生成 · Ctrl+Q 退出
```

界面预览（浏览器可直接打开）：

- `docs/welcome.svg` — 欢迎页（真实 Textual 渲染）
- `docs/picker.svg` — 启动时的选模型引导
- `docs/preview-chat.svg` — 对话中
- `docs/preview-start.svg` — 启动提示

```
 ⭘ xtui — ark · doubao-seed-2-2-turbo-261215
 doubao-seed-2-2-turbo-261215 · ark · 上下文 2 条 · ↑128 ↓96 · 已对话 1 轮
 █ 你 ❯ Textual 的界面是怎么做到不卡住的？
 █ AI ❯ Textual 的核心是「消息驱动 + 响应式布局」：
 █      1. compose() 里声明静态骨架；
 █      2. @work 把阻塞任务丢到线程；
 █      3. 主线程只消费队列、刷新控件。
 ┌──────────────────────────────────────────────┐
 │ 说点什么…（/help 看命令）                      │
 └──────────────────────────────────────────────┘
  ^q 退出  ^l 清屏
```

## 安装

```bash
cd ~/xtui
pip install -e .            # 可选：装好后命令行直接敲 xtui
# 或者不装，直接：python -m xtui
```

只需要 Python ≥ 3.10 和 `textual>=8`（`rich` 随之而来）。

## 快速开始

```bash
export DEEPSEEK_API_KEY=sk-xxxxxx      # 或用 .env 文件
python -m xtui                          # 自动探测 key → 默认 deepseek
```

支持 `.env`：会依次读取 `./.env`、`~/.env`、`~/.config/xtui/.env`，**不覆盖**已存在的环境变量。

## 常用参数

```bash
python -m xtui                            # 自动：DEEPSEEK → ARK → OPENAI → SiliconFlow → ollama
python -m xtui deepseek                   # 指定供应商预设
python -m xtui ark -m ep-2025xxxx         # 火山方舟也接受 endpoint id
python -m xtui -b https://my-proxy/v1 -m gpt-4o-mini   # 任意兼容端点
python -m xtui -s "你是严格的代码审查员"    # 换系统提示
python -m xtui -t 0.2 --timeout 60
python -m xtui --check                    # 只测连通，不进界面
python -m xtui ark --models               # 列出该 key 能用的所有模型
```

内置预设（`-b` 可覆盖 base_url）：

| 预设 | base_url | key 环境变量 |
| --- | --- | --- |
| `deepseek` | https://api.deepseek.com/v1 | `DEEPSEEK_API_KEY` |
| `ark` | https://ark.cn-beijing.volces.com/api/v3 | `ARK_API_KEY` |
| `openai` | https://api.openai.com/v1 | `OPENAI_API_KEY` |
| `siliconflow` | https://api.siliconflow.cn/v1 | `SILICONFLOW_API_KEY` |
| `ollama` | http://127.0.0.1:11434/v1 | （无需） |

## 启动引导与欢迎页

直接 `python -m xtui` 时，会先弹一个选择屏：

```
╭──────────────────────────────────────────────────────────────╮
│ 选个模型                                                     │
│ 共 54 个模型 · 当前 doubao-seed-2-2-turbo-261215              │
│ ▊ doubao-seed-2-2-turbo-261215                               │
│   deepseek-v4-1-flash-261214                                 │
│   kimi-k3-1-pro-261024                                       │
│   glm-5-4-261123                                             │
│ ↑↓ 选择 · Enter 确认 · Esc 用默认模型                         │
╰──────────────────────────────────────────────────────────────╯
```

行为：

| 场景 | 结果 |
| --- | --- |
| 直接运行 | 先拉 `/models`，↑↓ 选择，Enter 确认 |
| 已用 `-m` 指定模型 | **跳过**引导，直接进主界面 |
| 端点不支持 `/models`（ollama、自建网关） | 自动回退成手输模型名 |
| 按 `Esc` | 用默认模型继续，**不会**退出程序 |

选完（或跳过）后显示欢迎页，`/new` 重置上下文时会重新显示。

## 界面内的操作

| 操作 | 说明 |
| --- | --- |
| `Enter` | 发送 |
| `Esc` | 中断正在生成的回答 |
| `Ctrl+L` | 清屏（上下文保留） |
| `Ctrl+C` | 生成中 = 中断；空闲 = 退出 |
| `Ctrl+Q` | 退出 |
| `/clear` | 清屏 |
| `/new` | 清空上下文重新开始 |
| `/help` | 命令列表 |
| `/exit` | 退出 |

支持 DeepSeek-R1 / 豆包深度思考的 `reasoning_content`：思考过程用 💭 灰色斜体显示在正文上方。

火山方舟（ark）的模型名可以直接从 `--models` 里挑，例如：

```bash
python -m xtui ark --models                       # 列出 50+ 个模型
python -m xtui ark -m deepseek-v4-1-flash-261214  # 走火山上的 DeepSeek
python -m xtui ark -m kimi-k3-1-pro-261024
python -m xtui ark -m doubao-seed-2-2-turbo-261215
```

## 本机默认设置

`~/.config/xtui/.env` 里可以放默认值（不覆盖已存在的环境变量）：

```ini
XTUI_PROVIDER=ark
```

注意：**模型名不写在这里**。默认模型属于供应商预设（`config.py` 里的 `PRESETS`），
写在 `.env` 里会导致切供应商时模型名对不上（真实踩过的坑，见 CHANGELOG）。

这样直接 `python -m xtui` 就走火山方舟，启动时再用引导页挑模型。

## 代码结构

```
xtui/
  config.py     环境变量/.env/命令行 → Config（预设、key 校验、.env 查找）
  client.py     OpenAI 兼容 SSE 流式客户端 + ping + list_models
  welcome.py    欢迎页（纯函数：配置 → Rich markup）
  picker.py     启动引导：拉模型列表、↑↓ 选择、失败回退手输
  app.py        Textual 界面：气泡列表、流式刷新、中断、命令
  __main__.py   argparse 入口
tests/          43 个测试，四层：配置 / SSE 解析 / 本地 HTTP 集成 / headless 界面
tools/preview.py     生成界面 SVG 截图（不调真实 API）
tools/shots.py       用 Textual 内置导出渲染引导页/欢迎页
TESTING.md     分层测试手册（含面试讲法）
```

关键实现点（Textual 的坑）：

1. 网络 IO 跑在 `@work(thread=True)` 的 worker 线程，否则界面冻死；
2. 跨线程不碰控件，全部塞 `queue.Queue`，主线程每 50 ms 批量 flush；
3. 流式文本更新同一个 `Static`，完成后才落定为消息气泡，避免 RichLog 逐 token 刷屏；
4. `Esc` 不能用 `priority=True` —— priority binding 会抢在 `Screen` 之前消费按键，
   导致启动引导页收不到 Esc。

## 运行测试

```bash
python -m pytest tests -q
```

## 已知限制

- 只管聊天，**没有**工具调用 / 文件读写 / 会话持久化（需要的话另说）；
- 上下文是原样累积的，超长会被服务端截断或报错，没有自动裁剪；
- 只有 OpenAI 的 `/chat/completions` 协议，Anthropic Messages API 需要加一层适配。
