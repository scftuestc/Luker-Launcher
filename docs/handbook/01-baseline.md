# 项目基线

> `HB-01`，旧 §1。分支、版本与质量数据见[当前状态](../devlog/STATUS.md)，历史版本与提交见[开发索引](../devlog/INDEX.md)。

<a id="sec-1"></a>

## 1. 产品

Luker Launcher 是 Windows 10/11 x64 上的常驻托盘启动器。使用前需安装 Node.js 和所选项目（Luker 或 SillyTavern）。两个项目共用进程启停、日志和页面打开流程。启动器负责单实例控制和子进程清理，只有 Luker 支持版本管理和启动已注册的 Luker 应用。

项目识别、端口优先级、Node.js 启动参数和浏览器选择见[关键流程](02-architecture.md#runtime-flow)。

## 2. 运行环境与依赖

- 源码运行使用 Python 3.12、Tkinter 和 Windows 的 Win32 托盘、Job Object、DWM。CustomTkinter、Pillow、psutil 版本见 [`requirements.txt`](../../requirements.txt)，CustomTkinter 版本限制见 [ADR-13](03-decisions.md#adr-13)。
- ruff、mypy 和 coverage 版本见 [`requirements-dev.txt`](../../requirements-dev.txt)，检查配置见 [`pyproject.toml`](../../pyproject.toml)。
- PyInstaller 安装说明见[根 README](../../README.md)，单文件打包参数（`console=False`）与资源清单见 [`launcher.spec`](../../launcher.spec)。
- 许可证为 [MIT](../../LICENSE)，Copyright (c) 2026 Yaoyao。

## 3. 长期约束

分支分工、变更范围、测试隔离、提交署名与签名、发布授权遵循[工作协议](../../AGENTS.md)。改写历史或重建分支前先确认，不重建旧 `dev` 分支。

远程仓库为 [scftuestc/Luker-Launcher](https://github.com/scftuestc/Luker-Launcher)。

[手册目录](README.md) · [文档地图](../README.md)
