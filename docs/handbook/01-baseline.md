# 项目基线

> `HB-01`，旧 §1。只记录稳定的产品、环境和长期约束；分支、版本、质量数据见 [`../devlog/STATUS.md`](../devlog/STATUS.md)。

<a id="sec-1"></a>

## 1. 产品

Luker Launcher 是 Windows 10/11 x64 上管理 Luker（`node server.js`）的常驻托盘启动器，不包含 Luker 本体。负责进程启停、日志、PWA/浏览器、托盘与关闭行为、主题与窗口、版本更新、单实例和子进程清理。Luker 目录需含 `Start.bat`、`server.js`，端口从 `config.yaml` 读取。

## 2. 运行环境与依赖

| 项目 | 当前值 |
|---|---|
| 操作系统 | Windows 10/11 x64；依赖 Win32 托盘、Job Object、DWM |
| Python | 3.12 |
| GUI | Tkinter + CustomTkinter `>=5.2,<6.1`（6.0 已实测） |
| 其他依赖 | Pillow `>=10`、psutil `>=5.9` |
| 打包 | PyInstaller `6.22.2`（onefile，`console=False`） |
| 质量工具 | ruff `0.16.10`、mypy `2.4.0`、coverage `7.16.2` |
| 许可证 | MIT，Copyright (c) 2026 Yaoyao |

依赖版本以 `pyproject.toml` / 构建配置为最终依据。

## 3. 长期约束

- 不推送、不打标签、不发布，除非用户明确确认。
- 作者/提交者只能是 `Yaoyao <jiayinyao24@outlook.com>`；不要 AI 或其他共同署名。
- 提交必须 GPG 签名，`git log --format='%G?'` 为 `G`。
- 不修改用户的 `launcher_config.json`；测试使用临时目录或假 Luker。
- 不改变 UI 行为、npm 参数、配置格式、窗口尺寸策略，除非任务明确要求。
- 不把架构抽取和包文件搬家混在一个大提交里。
- 开发与发布的分支分工、合并方向和授权要求见根 [`AGENTS.md`](../../AGENTS.md)。需要改写历史或重建分支时先确认。历史 `dev` 分支已合并且删除，不要重建。
- 远程仓库：`https://github.com/scftuestc/Luker-Launcher.git`。

## 4. 状态边界

当前分支、远程同步、发布状态、测试数和覆盖率统一由 [`../devlog/STATUS.md`](../devlog/STATUS.md) 记录；Git 历史、发布提交和版本坐标由 [`../devlog/INDEX.md`](../devlog/INDEX.md) 导航。本文件不复制这些易变值。

[手册目录](README.md) · [文档地图](../README.md)
