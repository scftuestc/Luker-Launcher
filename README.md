<div align="center">

# 🍀 Luker Launcher

为 [Luker](https://github.com/funnycups/Luker) 与 [SillyTavern](https://github.com/SillyTavern/SillyTavern) 打造的 Windows 托盘启动器。

一键启停 · 实时日志 · 自动打开页面 · 双项目管理

[![Release](https://img.shields.io/github/v/release/scftuestc/Luker-Launcher?style=flat-square&color=2ea44f)](../../releases/latest)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0078d4?style=flat-square&logo=windows11&logoColor=white)](../../releases/latest)
[![License](https://img.shields.io/badge/license-MIT-64748b?style=flat-square)](LICENSE)

**v5.1 已发布** · [下载最新版](../../releases/latest) · [更新说明](../../releases/tag/v5.1) · [版本对比](../../compare/v5.0...v5.1) · [问题反馈](../../issues)

</div>

---

## 🎉 v5.1 更新

- **支持 SillyTavern**：自动识别 Luker 与 SillyTavern，按项目使用端口与启动方式；版本管理仅作用于 Luker。
- **更稳的 Luker 更新**：停服前复核目标与基线，保护本地改动；失败时按条件恢复原版本与依赖。
- **HTTPS 与 IPv6**：支持 HTTPS 探测与 IPv6 回环，本机探测地址和浏览器地址可分别配置。
- **更可靠的进程与日志**：退出时回收进程树，长日志分页与跨页搜索高亮更稳定。

详见 [v5.1 Release](../../releases/tag/v5.1) · [v5.0 → v5.1 对比](../../compare/v5.0...v5.1)。

## ✨ 能做什么

- **一键启停**：启动、停止、重启服务；窗口收进托盘，服务继续运行。
- **实时日志**：自动滚动、暂停阅读、关键词搜索与高亮；长日志自动分页，不丢位置。
- **自动打开页面**：服务就绪后打开浏览器；沉浸模式使用 Edge 独立窗口。
- **双项目管理**：自动识别 Luker 与 SillyTavern，按项目使用端口与启动方式，更新仅作用于 Luker。
- **安心更新**：Luker 支持正式版与默认分支最新提交，失败自动回滚并保护本地改动。
- **四套主题**：克己橙、哈基紫、万象白、DeepSeek 无忧蓝，适配高 DPI。

## 🚀 快速开始

1. 从 [Releases](../../releases/latest) 下载 **v5.1** 的 `Luker-Launcher.exe`。
2. 放到 Luker 或 SillyTavern 根目录（与 `Start.bat` 同级），也可以启动后在设置里选择目录。
3. 双击运行。首次启动会自动识别项目并拉起服务，窗口缩到系统托盘。

> [!TIP]
> 被 Windows SmartScreen 拦截时，点击“更多信息”→“仍要运行”。

**运行要求**：Windows 10 / 11 x64、[Node.js](https://nodejs.org/)，以及已安装的 [Luker](https://github.com/funnycups/Luker) 或 [SillyTavern](https://github.com/SillyTavern/SillyTavern)。

## 🖱️ 日常使用

| 操作 | 效果 |
| :--- | :--- |
| 单击托盘图标 | 显示 / 隐藏日志窗口 |
| 右键托盘图标 | 启动、停止、重启、打开页面、设置、退出 |
| 最小化日志窗口 | 收进托盘，服务继续运行 |
| 关闭日志窗口 | 按设置执行：每次询问 / 隐藏到托盘 / 退出程序 |

- 日志搜索：`Ctrl+F` 聚焦，`Enter` / `Shift+Enter` 或 `F3` / `Shift+F3` 切换结果。
- 托盘菜单：`↑` / `↓` 或 `Tab` / `Shift+Tab` 移动，`Home` / `End` 跳首尾，`Enter` 执行，`Esc` 关闭。
- 服务就绪时 Luker logo 呼吸提示，启动中或已停止时显示灰色。

## ⚙️ 设置

右键托盘 → **设置**：

- **主题颜色**：克己橙、哈基紫、万象白、DeepSeek 无忧蓝。
- **毛玻璃**：万象白主题固定关闭。
- **沉浸应用模式**：使用 Edge PWA 独立窗口打开页面；未安装 PWA 时回退到 Edge 应用窗口或默认浏览器。
- **关闭行为**：每次询问 / 隐藏到托盘 / 退出程序。
- **Luker 管理**：选择项目目录，检查并更新 Luker 版本。

### SillyTavern 与进阶配置

- 在 **设置 → Luker 管理** 选择含 `Start.bat` 和 `server.js` 的 SillyTavern 目录，重启服务后生效；版本管理仅适用于 Luker。
- 首次使用若提示缺少启动依赖，先在项目目录运行一次 `Start.bat`，等待安装完成后关闭它启动的服务，再从启动器启动。
- 端口读取项目 `config.yaml` 的顶层 `port`。Luker 优先使用 `LUKER_PORT`，其次 `SILLYTAVERN_PORT`；SillyTavern 只读取 `SILLYTAVERN_PORT`。
- 支持 HTTPS 与 IPv6 回环探测；`ssl.enabled`、`protocol`、`browserLaunch.hostname`、`browserLaunch.port` 可在项目配置中调整，HTTPS 证书需受信任。
- Luker 更新需要 Git 克隆的安装目录、Git 和 npm；有未提交改动或检测到外部实例占用端口时会中止，失败时在条件允许下恢复原代码与依赖。

### 配置文件

大部分选项可在界面修改；手动调整时编辑 exe 同目录的 `launcher_config.json`，字段示例见 [`launcher_config.example.json`](launcher_config.example.json)。

## ❓ 常见问题

**托盘图标不见了？**
点击任务栏右下角的 `^` 展开隐藏图标。

**启动失败或提示找不到 node？**
先在项目目录运行 `Start.bat` 确认能启动，再检查 `node -v`；仍失败时查看 exe 同目录的 `launcher.log`（目录不可写时位于 `%TEMP%\launcher.log`）。

**更新无法继续？**
先停止通过 `Start.bat` 等方式另行启动的实例，并保存本地改动；自定义分支或无版本标签的分离头请先切回默认分支，再重新检查。若提示需手动检查，请核对版本、依赖和运行状态后再启动。

## 🛠️ 从源码运行 / 打包

环境：Windows 10 / 11 x64、Python 3.12。运行依赖 `pip install -r requirements.txt`，开发检查另装 `pip install -r requirements-dev.txt`，打包需 `pip install pyinstaller==6.22.2`。

```bash
python main.py       # 从源码运行
build.bat            # 在项目根目录生成 exe
check.bat            # 格式、lint、类型、测试与覆盖率检查
```

开发文档见 [`docs/`](docs/README.md)：[架构手册](docs/handbook/README.md) · [当前状态](docs/devlog/STATUS.md) · [开发日志](docs/devlog/current.md)。

## 📄 License

[MIT](LICENSE)
