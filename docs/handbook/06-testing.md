# 测试与验证手册

> `HB-06`，旧 §8。当前测试数和覆盖率只记录在 [`../devlog/STATUS.md`](../devlog/STATUS.md)，本文件不复制易变计数。

<a id="sec-8"></a>

## 8.1 测试布局与门禁

`tests/` 按被测模块命名：进程/配置/版本、Coordinator、日志管线与搜索、UI/主题/DPI、托盘、打包和架构边界。新增代码在相邻测试文件补用例；`test_architecture.py` 和 `test_docs.py` 不是可选检查。

架构检查静态解析绝对和相对导入。对 `from 包 import 名称`，按项目模块清单补入实际子模块，再检查分层与循环依赖。普通成员和别名不产生额外的模块依赖。`theme.py` 和 `paths.py` 的导入按 Python 标准库顶层模块名检查。

修改版本或更新流程时，可先快速验证渠道判断、更新计划、安装参数和协调器状态。下列单元测试不创建 Git 仓库。

```bat
python -m unittest -q tests.test_core_version tests.test_version_sources tests.test_version_update tests.test_npm tests.test_application_update_coordinator tests.test_application_update_execution
```

涉及 Git 命令、引用或工作区时，再用 `python -m unittest -q tests.test_update_channels` 单独验证真实 Git。需要本机 Git，缺失时该组会跳过。日常选跑不替代下列完整门禁。

```bat
check.bat
```

合入 `main` 前，在 `ai-gijika` 的待合并提交上运行完整的 `check.bat`。依次执行格式检查、lint、mypy、Git 和 Node 可用性检查、coverage 下的 unittest 和覆盖率报告。任一步失败返回非零。覆盖率门槛见 `pyproject.toml` 的 `fail_under`，文档校验由 `tests/test_docs.py` 调用 `docs/tools/check_docs.py`。

日常可单独运行 `python -m unittest discover -s tests -q`。缺 Git 或 Node 时会跳过相应集成用例，查看输出中的 `skipped` 数量。合并前需在工具齐全的环境完成检查。

`build.bat` 使用 `pyinstaller launcher.spec --noconfirm --distpath .`，失败返回非零且不打印 `Done!`。两个 bat 末尾有 `pause`；自动化提供输入或调用底层命令。`check.bat` 会写已忽略的 `.coverage`。

## 8.2 自动化覆盖之外

- 完整 PyInstaller 构建后的 `_MEIPASS` 资源读取和实际启动。
- 真实 Windows 高 DPI 设备观感、多显示器热插拔、托盘与 Explorer 重启。
- 真实 npm 更新、强杀进程后的 Job Object、托盘极端退出路径。

历史人工验证只证明当时结果，不替代发布前检查；验证记录从 `devlog/INDEX.md` 定位。

## 8.3 手工冒烟清单

使用临时目录和独立的启动器配置。涉及项目识别、启动和浏览器行为时，先按 [临时 Node 项目](#node-fixture) 准备假服务。

1. 窗口/托盘/日志/按钮/主题/设置。
   - 用假日志反复隐藏和恢复窗口。核对历史计数、搜索结果与当前页，清空后计数应归零。混合长中文、表情符号、多行文本和跨分钟日志，验证加载前文、跨页搜索、最近错误与回到最新的定位。
2. 假 Luker 启动/停止/重启/端口占用提示。
   - 用本机假代理与尚未监听的目标端口验证就绪探测不会误认代理的 503。再直连返回 401、503 或跳转的服务，确认只访问目标一次，证书验证失败时保持未就绪。
   - 分别设置 `LUKER_SSL_ENABLED` 和 `SILLYTAVERN_SSL_ENABLED`，用 `1`、`0`、`false` 和空值核对探测与浏览器的协议。双栈下分别检查两套环境对 `browserLaunch.avoidLocalhost` 的覆盖，确认浏览器主机变化不影响回环探测。
   - 本机有 Node 时，门禁用临时 HTTP 服务验证改端口前后的会话、就绪与打开地址，并检查端口占用导致启动失败时不会自动打开。同时验证 SillyTavern 忽略 Luker 端口覆盖，运行中改路径或项目不会改变打开目标，重启后才应用。以独立浏览器主机和端口验证就绪探测仍指向临时服务。实际浏览器调用由测试替身记录。
   - 手工复核首次 PWA 打开、手动取消和 30 秒超时，分别检查已安装应用的注册启动页和普通浏览器的访问地址。
   - Edge 路由测试把 `LOCALAPPDATA` 指向临时目录，模拟应用仅安装在 `Profile 1`、多处安装、相似 ID、未安装和目录不可读。核对最终启动参数中的应用 ID、配置文件和回退地址，拦截实际进程创建。
   - 本机有 Node 时，门禁用临时 `server.js` 验证提前停止、异步写入、末尾日志、自行退出、非零退出和超时强制回收。打包后还需确认预加载脚本可读，并验证重启前上一次写入已完成。
3. 关闭行为 ask/tray/exit 与记住选择。
4. 版本检查：无网络、非 Git、dirty、缺 npm、ahead/behind/diverged。
   - 向进程环境注入指向另一临时仓库的 Git 路径，确认读取及切换发生在所选仓库，另一仓库的分支、提交和文件保持原状。
   - 在一次性 Git 副本验证目标引用变化、同提交换分支、切换时文件冲突及安装失败。检查原分支和 detached HEAD 两种恢复路径，确认并发修改和忽略文件保留。
   - 覆盖轻量与附注标签，检查分离头上的多个标签、无标签分离头、自定义分支及本地领先。模拟停服后或安装时标签漂移，禁止覆盖标签或误报更新成功。
   - 用假 Luker 验证同端口外部监听、同目录不同端口、停服后出现新实例。拒绝更新时不代杀外部进程，不继续切换或安装。
   - 更新和回滚恢复时分别验证进程提前退出、等待就绪超时和就绪后退出。确保界面不会把已创建进程误报为服务已就绪，超时不重复拉起服务。
   - 模拟同一路径在刷新启动参数时或最后一次外部实例检查期间变为 SillyTavern 或无法识别的项目，验证保留更新或回滚结果并跳过自动启动。
5. 100/125/150% 的日志窗口（四主题全宽日志区）、设置、托盘菜单。
6. 双屏不同 DPI 的窗口/设置/托盘位置与尺寸。
7. 托盘左键/双击/右键键盘导航/Explorer 恢复。
8. 正常退出、托盘不可用降级、更新中阻止。
   - 在旧进程清理中、切换目录接管前后分别请求退出，确认不会再次启动。用临时启动器进程验证异常退出后 Job 回收假服务和继承管道的后代。

## 8.4 测试数据规则

- 配置读写使用临时目录。入口与窗口测试在访问配置前替换被测模块的全局 `config`，测试发现和执行期间均不得读写用户的 `launcher_config.json`。
- 版本测试按职责分到 `test_core_version.py`（本地版本与渠道）、`test_version_sources.py`（Git 与 GitHub）、`test_version_update.py`（检出与恢复）和 `test_npm.py`（安装与进程清理）。`tests.support.versions` 每次构造独立的本地版本、远端版本或双渠道目标。
- `test_update_channels.py` 只通过本地文件协议访问临时仓库。每个测试复制独立工作区和 Git 元数据，模板只读。GitHub 响应和 npm 安装使用替身。
- 项目目录边界、本地版本、多标签分离头、分支分叉和工作树占用可直接验证对应的读取或快进检查。标签检出、默认分支快进、接回分支和仓库隔离保留完整的检查、准备与执行流程。
- 只验证停服后异常的用例从当前副本读取真实基线与分支状态，直接构造更新计划，验证并发改动、文件冲突和安装失败恢复。涉及远端引用、渠道准入或停服前变化时仍需运行对应的检查和准备步骤。
- 协调器测试从 `tests.support.runners` 选用记录任务的 `RecordingRunner`、同步执行的 `ImmediateRunner` 和分开记录普通与控制回调的 `FakePoster`。每个场景独立创建，测试按需调用 `run_controls()`。
- 更新检查与缓存见 `test_application_update_coordinator.py`。停服、更新、恢复与重启见 `test_application_update_execution.py`，用真实进程协调器和模拟的进程管理器控制会话就绪及 PID 复用。两组共用 `tests.support.updates` 的设置窗口替身和版本检查结果。
- 地址解析与假服务测试使用 `tests.support.projects.isolated_project_environment()` 隔离 `LUKER_*` 和 `SILLYTAVERN_*`，通过关键字参数注入用例所需值。保留 `PATH` 等系统变量，退出后恢复原环境。
- UI 单元测试优先用 `tests.support.widgets` 记录控件配置和文本标签。`test_log_display.py` 需要真实 Tk Text 验证标签范围与增量渲染，创建隐藏的 Tk 根窗口并在用例结束时销毁。
- 设置页用 `tests.support.settings.make_settings_window()` 执行真实构造流程，只构建 Luker 区域。用例通过控件的 `invoke()` 验证回调、文案和禁用状态，配置、控件和显示器信息由测试替身提供。
- 批处理测试在临时目录放假命令。验证 `check.bat` 时将子进程的 `PATH` 限定在临时目录，分别模拟 Git 和 Node 缺失。
- 不断言易漂移的精确像素/截图，优先断言行为和尺寸关系。

<a id="node-fixture"></a>
### 临时 Node 项目

按 [会话集成测试](../../tests/test_runtime_integration.py) 准备启停和地址冒烟环境。

1. 用临时目录作为项目根目录 `root`。创建独立的 `Config(root / "launcher_config.json")`，把 `luker_path` 设为 `str(root)`。用 [`isolated_project_environment()`](../../tests/support/projects.py) 隔离两个项目的环境变量。
2. 调用 `tests.support.projects.prepare_node_project(root)` 模拟 Luker，或传入 `name="sillytavern"` 模拟 SillyTavern。它创建 `Start.bat`、含完整包名与 `type: module` 的 `package.json`，并为 `yargs`、`ip-regex`、`env-paths` 创建依赖占位。
3. 将 [假服务脚本](../../tests/fixtures/server.js) 复制为根目录的 `server.js`，在同目录的 `config.yaml` 写一行 `port: <空闲端口号>`，冒号后保留一个空格。脚本独立读取配置与环境变量。将临时配置的 `use_pwa_mode` 设为 `True`，脚本会断言收到 `--browserLaunchEnabled false`。自动化测试用替身拦截浏览器调用。
4. 启动前用 `detect_project(root)` 核对项目身份。缺少清单时会得到 `UNKNOWN`，跳过已知项目的入口依赖预检，也无法验证 Luker 更新。测试缺依赖时保留有效清单，单独构造缺项场景，确认 Node 和 npm 均未启动。

此脚本仅在 `127.0.0.1` 提供 HTTP 服务。HTTPS、IPv6 和更新测试分别需要相应的临时服务或一次性 Git 副本。

[手册目录](README.md) · [文档地图](../README.md)
