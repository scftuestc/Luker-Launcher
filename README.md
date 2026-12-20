<div align="center">

# 🍀 Luker Launcher

常驻系统托盘的 Luker 启动器：**一键启停**、**实时日志**、**自动打开页面**。

**已发布 v5.0** · [下载最新版](../../releases/latest) · [版本对比](../../compare/v4.0...v5.0)

</div>

> 本页同时介绍 `ai-gijika` 分支的开发进展。标有「开发版」的功能尚未随 v5.0 发布。使用下载的 exe 时，请参阅 [v5.0 使用说明](https://github.com/scftuestc/Luker-Launcher/blob/v5.0/README.md)。

---

## ✨ v5.0 更新

- Material 界面：统一海拔、阴影和按钮反馈，设置页与托盘菜单同步更新。
- 主题视觉：四套主题卡图重做，仅保留底部自然渐隐。
- 日志性能：有界显示窗口与增量搜索，长时间运行更流畅。

详见 [v5.0 Release](../../releases/tag/v5.0)。

---

## 🍀 关于 Luker

[Luker](https://github.com/funnycups/Luker) 是基于 SillyTavern 的 LLM 前端，兼容角色卡、世界书、预设和聊天记录。本仓库只提供 Windows 托盘启动器，不包含 Luker 本体；使用前请先安装 Luker 和 Node.js。项目主页：<https://luker.cups.moe/>。

---

## 📥 下载

从 [Releases](../../releases/latest) 下载最新 **v5.0** 的 `Luker-Launcher.exe`。

> **建议**：放到 Luker 根目录（与 `Start.bat` 同级）。首次运行会自动识别；已有有效配置时优先使用配置。

- 双击运行，无需安装；配置 `launcher_config.json` 生成在 exe 同目录（模板见 `launcher_config.example.json`）。
- 被 SmartScreen 拦截时，点“更多信息” → “仍要运行”。

**v5.0 运行要求**为 Windows 10 / 11、Node.js 和 [Luker](https://github.com/funnycups/Luker)。开发版还支持 SillyTavern。

---

## 🚀 使用

启动后会自动拉起 Luker 并缩到托盘。

| 操作 | 效果 |
| :--- | :--- |
| 单击托盘图标 | 显示 / 隐藏日志窗口 |
| 右键托盘图标 | 启动、停止、重启、打开 Luker 页面、设置、退出 |
| 最小化日志窗口（─） | 收进系统托盘，Luker 继续运行 |
| 关闭日志窗口（×） | 按“关闭窗口行为”设置：每次询问 / 隐藏到托盘 / 退出程序（默认询问） |
| 托盘菜单 / 日志窗口的 Luker logo | 服务就绪后播放呼吸效果；启动中或已停止时显示为灰色 |

托盘菜单支持 `↑` / `↓` 或 `Tab` / `Shift+Tab` 移动高亮，`Home` / `End` 跳首尾，`Enter` 执行，`Esc` 关闭并恢复原窗口焦点。`Ctrl+F` 聚焦日志搜索，`Enter` / `Shift+Enter` 或 `F3` / `Shift+F3` 切换结果；只匹配正文，实时日志到达时保留结果和视口。

托盘创建失败时，最小化按钮会被禁用；关闭窗口会按设置退出，或弹出仅含“退出程序/取消”的选择框。Luker 端口会自动读取 `config.yaml` 中的 `port`。

---

## ⚙️ 设置

右键托盘 → **设置**：

- 🎨 主题切换
- 🪟 毛玻璃效果开关（万象白主题不提供）
- 🌐 沉浸应用模式
- 🚪 关闭日志窗口时的行为
- 📁 Luker 管理（启动路径与版本）

### 使用 SillyTavern（开发版）

在设置的 **Luker 管理** 中选择含 `Start.bat` 和 `server.js` 的 SillyTavern 根目录，重启服务后生效。首次使用如提示缺少启动依赖，请在该目录运行一次 `Start.bat`，等安装完成后关闭它启动的服务，再从启动器启动。

- 支持启动、停止、重启、查看日志和打开页面。
- 沉浸模式使用 Edge 应用窗口，失败时用默认浏览器。已注册的 Luker 应用只用于 Luker。
- 版本管理仅适用于 `package.json` 包名为 `@funnycups/luker` 的项目。SillyTavern 请使用自身的更新方式，启动器不会为其安装 Luker 的 SQLite 扩展。

### 服务端口与浏览器地址（开发版）

Luker 优先使用 `LUKER_PORT`，其次使用 `SILLYTAVERN_PORT`。SillyTavern 只读取后者。未设置适用的环境变量时，两者都使用 `config.yaml` 的顶层 `port`。

两个项目均支持 HTTPS 和 IPv6 回环探测。启动器按项目默认的块式 `config.yaml` 读取 `ssl.enabled` 和 `protocol`。可用 `browserLaunch.hostname` 和 `browserLaunch.port` 单独指定浏览器地址，启动器仍在本机服务端口检查就绪。HTTPS 证书需受信任并匹配探测地址。

### Luker 版本管理

v5.0 和开发版均可在 **设置 → Luker 管理** 中检查并切换到正式版或默认分支的最新提交。

- 更新要求 Git 克隆的安装目录、Git 和 npm。点击“检查更新”后可查看当前版本和两个更新目标，完整哈希写入日志窗口。检查结果在本次运行期间保留。
- 更新前请保存本地改动。已跟踪文件有未提交修改时会中止更新。
- 代码版本变化时按 `Start.bat` 的 npm 参数安装依赖。若 `better-sqlite3` 原生模块缺失，再执行 `npm run storage:install-sqlite`。成功后按原运行状态重启，安装失败会尝试回滚。

#### 更新渠道与恢复保护（开发版）

- 确认更新时再次核对所选标签或分支。若当前提交、分支或目标已变化，请重新检查。
- 与 Luker 内置更新器一样，启动器支持从默认分支或带有效版本标签的分离头更新。如果当前在自定义分支或没有版本标签的分离头，请先保留本地改动和提交，再手动切回默认分支。领先远端或历史分叉时会暂停自动更新。
- 选择正式版会检出对应标签，保留本地分支。选择最新提交会切回并快进默认分支，缺少时会创建该分支并跟踪 `origin`。如果当前标签已经指向最新提交，只切换分支，跳过依赖安装。
- 如果通过 `Start.bat` 等方式另行启动了 Luker，请先停止该实例。启动器只会停止自己管理的进程。发现外部进程占用目标端口或同目录有外部服务时会中止更新。
- 安装失败会在工作区仍干净、版本与进程状态可确认时尝试恢复原代码和依赖。启动器不会强制重置工作区或清理未跟踪文件。若提示需手动检查，请先保留本地改动，核对版本、依赖和运行状态后再启动。

### 配置文件

大部分选项可在设置窗口修改；手动调整时编辑 exe 同目录的 `launcher_config.json`，参考 [`launcher_config.example.json`](launcher_config.example.json)。

| 键 | 说明 |
| :--- | :--- |
| `luker_path` | 含 `Start.bat` 和 `server.js` 的 Luker 根目录，开发版也可选择 SillyTavern 根目录 |
| `use_pwa_mode` | 沉浸应用模式（PWA） |
| `blur_enabled` | 毛玻璃效果（万象白主题固定关闭） |
| `close_behavior` | `ask` 询问 / `tray` 隐藏到托盘 / `exit` 退出 |
| `theme` | 主题 ID |
| `pwa_app_id` | Edge PWA App ID（可选） |
| `pwa_appx_family_name` | 已安装 PWA 的 PackageFamilyName（可选） |

---

## ❓ 常见问题

### 沉浸应用模式（PWA）是什么？

用 Edge 的 PWA 独立窗口打开 Luker，隐藏地址栏和标签页，标题栏颜色跟随主题；未安装 PWA 时回退到 Edge 应用窗口或默认浏览器。

### 托盘图标不见了？

点任务栏右下角的 `^` 展开隐藏图标。

### 启动失败或提示找不到 node？

先在 Luker 目录运行 `Start.bat` 确认 Luker 能启动，再检查 `node -v`；仍失败时查看 exe 同目录的 `launcher.log`，目录不可写时写到 `%TEMP%\launcher.log`。

---

## 🛠️ 从源码运行 / 打包

### 环境要求

- Windows 10 / 11 x64（依赖 Win32 托盘与窗口接口）
- Python 3.12
- 运行依赖：`pip install -r requirements.txt`；开发检查：`pip install -r requirements-dev.txt`；打包：`pip install pyinstaller==6.22.2`

### 运行

```bash
pip install -r requirements.txt
python main.py
```

### 代码结构

```text
main.py                 薄入口
luker_launcher/         启动入口、Coordinator、服务、进程、日志、UI 与托盘
```

入口/组装根 → Coordinator → 服务/进程/UI/托盘 → 配置/主题/基础设施；`tests/test_architecture.py` 校验依赖方向与导入环。

### 开发文档

长期开发记录、架构决策、可复用组件、开放问题与交接日志见 [`docs/`](docs/README.md)：

- 架构手册（稳定知识）：从 [`docs/handbook/README.md`](docs/handbook/README.md) 开始。
- 日常状态/待办/日志：读 [`docs/devlog/STATUS.md`](docs/devlog/STATUS.md) 和 [`docs/devlog/current.md`](docs/devlog/current.md)。
- 历史细节：按版本段查 [`docs/devlog/archive/`](docs/devlog/archive/README.md)。

### 打包

```bash
pyinstaller launcher.spec --noconfirm --distpath .
```

也可直接运行 `build.bat`，两种方式都会在项目根目录生成 exe。

### 测试与检查

```bash
check.bat
```

合并到 `main` 前运行完整检查，需安装 Git 和 Node.js。脚本检查格式、lint、类型、工具可用性、测试和覆盖率。

日常可单独运行 `python -m unittest discover -s tests -q`、`mypy .` 或 `ruff check .`。修改更新功能时可先[快速验证版本和更新逻辑](docs/handbook/06-testing.md#sec-8)。单独运行 unittest 时，缺少 Git 或 Node.js 会跳过相关集成测试。

---

## 📄 License

[MIT](LICENSE)
