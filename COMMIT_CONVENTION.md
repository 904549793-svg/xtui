# 提交规范

沿用 [Conventional Commits](https://www.conventionalcommits.org/zh-hans/)，
标题用中文写清楚「改了什么、为什么」。

## 格式

```
<type>(<scope>): <中文简述>

<可选正文：为什么改、怎么改、踩了什么坑>
```

## type

| type | 用途 |
| --- | --- |
| `feat` | 新功能 |
| `fix` | 修 bug（**正文要写清触发条件和根因**） |
| `refactor` | 重构，对外行为不变 |
| `test` | 测试相关 |
| `docs` | 文档 |
| `chore` | 构建、依赖、脚本、配置 |

## scope（可选，按本项目模块）

`config` / `client` / `ui` / `cli` / `test` / `docs`

## 举例

```
feat(client): SSE 流式客户端，支持 reasoning_content 与 usage

fix(config): 切 provider 时模型名不跟着换

XTUI_MODEL 是全局配置，切换 XTUI_PROVIDER 后模型仍是旧值，
报出「端点 deepseek.com + 模型 doubao」的荒谬组合。
改为默认模型由供应商预设管理。
```

## 约定

- 一个提交只做一件事，能单独 revert。
- 修 bug 的正文必须写**根因**，不写"修复了一些问题"。
- 不提交 `.env`、API key、`__pycache__`、`*.egg-info`。
- 提交前跑一遍 `python -m pytest tests -q`。
