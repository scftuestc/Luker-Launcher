# 测试与验证手册

> `HB-06`，旧 §8。当前测试数和覆盖率只记录在 [`../devlog/STATUS.md`](../devlog/STATUS.md)，本文件不复制易变计数。

<a id="sec-8"></a>

## 8.1 日常选跑与完整门禁

修改更新流程时，可先选跑第一组单元测试，快速验证渠道、更新计划、安装参数与协调器状态，无需创建 Git 仓库。涉及 Git 命令、引用或工作区时，再运行第二组本地 Git 集成测试。

```bat
python -m unittest -q tests.test_core_version tests.test_version_sources tests.test_version_update tests.test_npm tests.test_application_update_coordinator tests.test_application_update_execution
python -m unittest -q tests.test_update_channels
```

日常也可运行 `python -m unittest discover -s tests -q`。单独运行 unittest 时，缺 Git、Node 或 npm 会跳过相应用例。完整门禁预检 Git 和 Node，仍需查看 `skipped` 确认离线 npm 用例已执行。

按 [工作协议](../../AGENTS.md) 在 `ai-gijika` 运行完整门禁。合入 `main` 前确认待合并提交已通过检查。

```bat
check.bat
```

脚本依次检查格式、lint、mypy、Git 与 Node 可用性，再用 coverage 运行 unittest 并检查覆盖率。任一步失败返回非零。覆盖率门槛见 `pyproject.toml` 的 `fail_under`，结果写入已忽略的 `.coverage`。文档结构变化时另跑 `python docs/tools/check_docs.py`。

## 8.2 自动化覆盖与测试入口

在 `tests/` 下按被测模块补用例。架构与文档检查均属于完整门禁。

| 范围 | 主要测试文件 | 覆盖边界 |
|---|---|---|
| 架构与文档 | `test_architecture.py`、`test_docs.py` | 静态检查分层、子模块导入、循环依赖与标准库约束，调用文档结构校验器 |
| 进程与会话 | `test_process_managers.py`、`test_runtime_integration.py`、`test_application_process_coordinator.py` | 临时 Node 服务验证双项目启停、端口覆盖与日志排空，协调器用例核对重启、会话替换和退出 |
| 地址与就绪 | `test_config.py`、`test_readiness.py` | 环境变量、探测与浏览器地址、直连回环 HTTP 和重定向。HTTPS 证书错误由替身模拟 |
| 浏览器 | `test_browser.py`、`test_application_browser_coordinator.py` | 模拟 APPX 和 Edge 配置，拦截浏览器启动，核对目标、回退、手动取消与超时 |
| Git 工作区 | `test_update_channels.py` | 真实本地 Git 验证仓库隔离、标签检出、分支快进、文件冲突和失败恢复，模拟 GitHub 与 npm |
| 依赖安装 | `test_npm.py` | 真实 npm 在独立配置和空缓存下离线安装本地依赖，验证跳过自动安装脚本、显式运行存储脚本。用例用标记文件代替原生模块编译 |
| 更新流程 | `test_version_update.py`、`test_process_instances.py`、`test_application_update_*.py` | 模拟安装与进程状态，核对检查缓存、外部实例、项目身份变化、回滚和重启就绪 |
| 界面与打包 | `test_log_*.py`、`test_settings_*.py`、`test_tray_*.py`、`test_packaging.py` | 日志重放与搜索、控件交互、托盘消息、打包资源路径与图片解码、批处理失败传播 |

### 同机性能复测

- 运行 `python -m tests.benchmark_logs`。每组向隐藏窗口投递一万条定长日志，排空有界队列，检查重放后的搜索 ID 和显示容量。记录 21 次重放、21 次搜索和 100 批实时追加的中位数与 P95。长中文组额外关闭渲染器自动滚动作为对照。
- 脚本使用隐藏的 880×380 像素 Tk Text，直接执行排队回调。耗时不含轮询间隔和屏幕绘制。可见窗口的交互延迟需单独实测。时间随机器负载变化，不设固定毫秒门槛。
- Git 查询使用同一临时 Luker 仓库，在默认分支和同一提交的分离标签上分别测量。预热一次后交替调用 `read_local_version` 和 `read_update_baseline`，各采样 21 次。核对提交、分支和工作区状态，同时记录 Git 进程数和耗时。对比历史版本时只在临时目录导出源码。

<a id="manual-smoke"></a>
## 8.3 手工冒烟清单

使用临时目录、独立配置和[假服务](#node-fixture)。发布前按[发布检查](../devlog/STATUS.md#release-check)复核本次构建。历史结果只证明当时的版本与环境。

<a id="dpi-acceptance"></a>
### Windows 实机显示与跨屏

- 分别在 100%、125%、150% 实机缩放下切换四套主题。检查全宽日志区、长文本与搜索高亮、设置页底部按钮和托盘菜单，确认文字无裁切、控件不重叠且可点击。
- 在不同 DPI 的双屏之间移动窗口，在两屏分别打开设置与托盘菜单。检查位置、尺寸、焦点及显示器断开后的可见性。
- 按版本、实际缩放比例和显示器组合记录通过、失败或未测，失败时附复现步骤。模拟截图单独标明，不能代替实机结论。

### 系统集成与发布构建

- **托盘与窗口**　检查单击、双击、右键菜单键盘导航和关闭行为记忆。确认 Explorer 重启后图标恢复，托盘不可用时仍可退出。反复隐藏和恢复日志窗口，检查翻页、搜索定位和清空后的显示。
- **浏览器**　核对首次自动打开与手动打开的实际窗口。已注册的 Luker 应用使用注册启动页，Edge 应用窗口和默认浏览器应访问配置地址。HTTPS 或 IPv6 使用相应临时服务实测。
- **打包与退出**　获准构建后，在隔离目录启动 exe，检查 `_MEIPASS` 中的图像和 `shutdown.cjs` 可用。重启时检查旧服务末尾日志和写入已完成，退出后确认端口释放。用临时启动器验证异常退出后 Job Object 回收假服务及其后代。
- **真实更新**　仅对一次性 Luker 副本执行。核对 npm 安装、更新期间阻止退出、最终代码版本、依赖和服务就绪状态。失败时核对恢复提示和用户文件保留情况。

`build.bat` 调用 `pyinstaller launcher.spec --noconfirm --distpath .`，失败返回非零。它与 `check.bat` 末尾都有 `pause`，自动化运行需提供输入。

合并前可将 `launcher.spec` 的 `datas` 按目标目录复制到临时目录，在独立 Python 进程内模拟 `sys.frozen` 和 `sys._MEIPASS`。在首次导入进程管理器前完成设置，以便 `SHUTDOWN_HOOK` 指向副本。核对图片加载、假服务退出写入和末尾日志。正式构建后仍需用本次 exe 重测。

## 8.4 测试数据与隔离

- 配置读写使用临时目录。入口与窗口测试在访问配置前替换被测模块的全局 `config`，测试发现和执行期间均不得读写用户的 `launcher_config.json`。
- Git 集成测试只允许本地文件协议。模板只读，每个用例复制独立工作区与 Git 元数据。停服后的异常用例可从真实基线和分支状态构造更新计划。涉及远端引用、渠道准入或停服前变化时保留检查和准备步骤。
- 协调器用例按场景独立创建 `tests.support.runners` 中的执行器和回调替身。用 `tests.support.versions` 构造版本数据，`tests.support.updates` 复用设置窗口替身与检查结果。
- UI 用例优先复用 `tests.support.widgets` 和 `tests.support.settings`，断言行为与尺寸关系。需要真实 Tk Text 时使用隐藏根窗口，结束后销毁。Edge 配置测试将 `LOCALAPPDATA` 指向临时目录，并拦截进程创建。
- 批处理测试在临时目录放置假命令。模拟 Git 或 Node 缺失时，仅将测试子进程的 `PATH` 限定在临时目录。
- 地址与假服务测试用 [`isolated_project_environment()`](../../tests/support/projects.py) 隔离 `LUKER_*` 和 `SILLYTAVERN_*`，按需注入变量，保留 `PATH` 等系统变量并在结束后恢复环境。

<a id="node-fixture"></a>
### 临时 Node 项目

按 [会话集成测试](../../tests/test_runtime_integration.py) 准备启停和地址冒烟环境。

1. 在上述隔离环境中，用临时目录作为项目根目录 `root`。创建独立的 `Config(root / "launcher_config.json")`，把 `luker_path` 设为 `str(root)`。
2. 调用 `tests.support.projects.prepare_node_project(root)` 模拟 Luker，或传入 `name="sillytavern"` 模拟 SillyTavern。它创建 `Start.bat`、含完整包名与 `type: module` 的 `package.json`，并为 `yargs`、`ip-regex`、`env-paths` 创建依赖占位。
3. 将 [假服务脚本](../../tests/fixtures/server.js) 复制为根目录的 `server.js`，在同目录的 `config.yaml` 写一行 `port: <空闲端口号>`，冒号后保留一个空格。脚本独立读取配置与环境变量。将临时配置的 `use_pwa_mode` 设为 `True`，脚本会断言收到 `--browserLaunchEnabled false`。自动化测试用替身拦截浏览器调用。
4. 启动前用 `detect_project(root)` 核对项目身份。缺少清单时会得到 `UNKNOWN`，跳过已知项目的入口依赖预检，也无法验证 Luker 更新。测试缺依赖时保留有效清单，单独构造缺项场景，确认 Node 和 npm 均未启动。

此脚本仅在 `127.0.0.1` 提供 HTTP 服务。HTTPS、IPv6 和更新测试分别需要相应的临时服务或一次性 Git 副本。

### 真实服务与更新回归

1. 从可信提交创建临时副本，使用独立数据目录和项目默认配置。仅监听回环地址，禁用浏览器自启、插件自动更新和启动时检查更新。需要依赖时复制已安装依赖或用独立缓存按锁文件离线安装。
2. 测试 HTTPS 时使用含回环 IP 的临时证书。先确认未受信时探测失败，再仅对测试进程设 `SSL_CERT_FILE`。分别验证 IPv6 和 IPv4，重启后核对旧端口释放、新会话地址和 `GET /version` 的 200 响应。将 Luker 的 `lukerVersion`、SillyTavern 的 `pkgVersion` 与各自清单比对。Luker 的 `pkgVersion` 表示兼容版本。
3. 测试 Luker 更新时将副本的 `origin` 指向临时本地仓库，限制 Git 使用文件协议，按目标提交提供 GitHub 版本信息。仅给首次安装的 npm 子进程指定不存在的工作区，检查失败提示、原提交、依赖恢复及服务重新就绪。去掉故障后重新检查并更新，核对分支、提交、版本接口和测试数据。SillyTavern 不进入此流程。

[手册目录](README.md) · [文档地图](../README.md)
