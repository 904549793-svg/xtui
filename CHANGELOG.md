# 更新日志

本项目的所有重要改动都记录在这里。
格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### Added
- **启动引导**：直接运行且未用 `-m` 指定模型时，先拉 `/models` 弹出选择屏（↑↓ 选、Enter 确认、Esc 用默认）。
  端点不支持 `/models`（ollama、自建网关）时自动回退成手输模型名，不会卡死。
- **欢迎页**：选完模型后显示大字 logo + 欢迎语 + 当前模型/端点，`/new` 重置时重现。
- `Config.model_explicit`：标记模型名是否由用户显式指定，决定要不要弹引导。
- `load_env_files()`：把 `.env` 三级查找从 `__main__` 抽成公共函数，工具脚本也能复用。
- `tools/shots.py`：用 Textual 内置导出生成引导页/欢迎页的真实渲染截图。
- **输入条美化**：圆角边框 + `›` 提示符 + 实时字数，聚焦时边框与提示符变亮。
  字数用固定宽度右对齐，所以数字多少都不会让输入区宽度跳动。

### Fixed
- **引导页收不到 Esc**：App 的 `escape` 是 `priority=True` 的 binding，会在 `Screen` 之前消费按键，
  导致 `ModalScreen` 的 Esc 绑定永不触发。去掉 priority 后主屏中断依然正常（主屏没有其他 widget 绑定 Esc）。
- `tools/live_check.py` 未加载 `.env`，导致默认跑了 deepseek 而不是配置里的 ark。
- `tools/preview.py` 也弹出了选模型引导，导致预览图拍成浮层。

---

## [0.1.0] - 2026-12-17

第一个可用版本：能在终端里和任意 OpenAI 兼容模型进行多轮流式对话。
作为面试实操项目，代码刻意保持小而完整 —— 三个模块、30 个测试、一份测试手册。

### Added

- **配置层**（`xtui/config.py`）：5 个供应商预设（deepseek / ark / openai / siliconflow / ollama），
  支持 `--base-url` 接任意兼容端点；配置优先级 `命令行 > 环境变量 > .env > 预设默认`，
  `.env` 只填补空缺、不覆盖已存在的环境变量。
- **客户端层**（`xtui/client.py`）：仅用标准库 `urllib` 实现 `/chat/completions` 的 SSE 流式解析，
  支持 `reasoning_content`（思考流）、usage 统计、`should_stop` 中断；
  另带 `ping()` 连通性检查与 `list_models()` 模型发现。
- **界面层**（`xtui/app.py`）：Textual 单屏聊天界面，消息气泡、流式刷新、Esc 中断、
  `/clear` `/new` `/help` `/exit` 命令、底部状态栏显示模型与 token。
- **命令行入口**（`xtui/__main__.py`）：`--check` 连通性检查、`--models` 列出可用模型、
  `-p/-m/-b/-s/-t` 覆盖配置。
- **启动脚本**：`xtui.cmd`，在任意目录都能启动（不依赖 Scripts 是否在 PATH）。
- **测试**：30 个测试，分四层 —— 配置解析、SSE 解析（含畸形数据）、本地 HTTP mock 的端到端集成、
  Textual headless 界面驱动。
- **配套工具**：`tools/preview.py` 生成界面 SVG 截图（不调真实 API）；
  `tools/live_check.py` 真实 API + headless 全链路冒烟。
- **文档**：`README.md`（用法与设计）、`TESTING.md`（分层测试手册与面试讲法）。

### Fixed

- **配置项隐含耦合**：`XTUI_MODEL` 是全局的，切换 `XTUI_PROVIDER` 时模型名不跟着换，
  会出现「端点 deepseek.com + 模型 doubao-seed」这种荒谬组合。
  改为默认模型由**供应商预设**管理，`.env` 只写 provider。
- **ollama 预设误报缺 key**：`require_key` 原先按 `key_env` 是否非空判断，
  导致无需鉴权的本地端点也被要求提供 API key。改为按预设自带的 key 环境变量判断。
- **Windows 控制台中文乱码**：入口处把 stdout/stderr 重设为 UTF-8；
  `xtui.cmd` 内注释改为纯 ASCII —— cmd.exe 按 GBK 读 UTF-8 注释会把中文当命令执行。

### Known Issues

- 上下文原样累积，没有自动裁剪，超长会被服务端截断或直接报错。
- 只实现 OpenAI 的 `/chat/completions` 协议，Anthropic Messages API 需要额外适配层。
- 会话不持久化，关掉窗口上下文就没了。
- DeepSeek 官方 key 在开发时余额不足（HTTP 402），实际验证走的是火山方舟上的 DeepSeek 模型。
