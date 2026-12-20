# 当前架构

> `HB-02`，旧 §2。组件位置查 [`04-components.md`](04-components.md)，设计约束查 [`03-decisions.md`](03-decisions.md)。

<a id="sec-2"></a>

## 2.1 分层与依赖

```text
main.py → bootstrap.entrypoint → application.launcher（组装根）
  ├─ application：5 个 Coordinator、TaskRunner、LifecycleState
  ├─ services：runtime / readiness / browser / version / version_models / git / github / npm
  ├─ process / log / tray / ui / infrastructure
  └─ config / project / endpoints / theme / paths / ui.tokens
```

`tests/test_architecture.py` 强制：

- `services/`、`log/`、`infrastructure/`、`process/` 不导入 `application/`、`ui/`、`tray/` 或 Tk/CTk。
- `config` 不导入 `application/`、`ui/`、`tray/`；`ui/` 不导入 `application/`。
- `theme.py`、`paths.py` 只依赖标准库；不允许 import cycle。
- 只有根 `main.py` 与 `luker_launcher.__main__` 可导入 `bootstrap`；根目录只有 `main.py` 一个 Python 文件。

## 2.2 启动顺序

1. `bootstrap.entrypoint.main()` 配置日志，在主线程首次读取并缓存配置、报告读取错误，再设置 Per-Monitor DPI。导入模块时不访问用户配置。
2. 设置 CTk dark 主题并获取单实例；构造 `LukerLauncher`、`UiDispatcher`、`LifecycleState`、`TaskRunner` 和 Coordinator。
3. `run()`：路径引导 → 日志窗口 → UI 泵 → 进程管理器 → 状态探测 → 托盘 → 排队首次启动 → `mainloop()`。首次启动成功后在主线程登记 PWA 自动打开。
4. 主循环返回后由 `LifecycleCoordinator.shutdown()` 幂等清理。

<a id="runtime-flow"></a>
## 2.3 关键流程

**进程启停**

- 目录校验要求 `Start.bat` 和 `server.js` 均为普通文件。`detect_project()` 按根目录 `package.json` 的 `name` 区分 `@funnycups/luker` 和 `sillytavern`。清单缺失、不可读、格式错误或包名不匹配时归为 `UNKNOWN`，不启用 Luker 版本管理。
- `ProcessCoordinator` 在主线程创建或复用管理器，后台执行启停。重启先停旧进程，成功后经 `post_control` 回主线程核对路径并接管管理器，然后排队启动。路径再次变化、投递失败或开始退出时取消重启。
- 普通启动、重启和更新恢复共用 `start_manager()`。获得存活 PID 后发布新的 `RuntimeSession`，固定启动代次、项目、路径、PID、端口、探测地址、浏览器地址和 PWA 偏好。运行期间重复启动保留当前实例，配置变更到下次启动才应用。停服后即使路径没变也重新识别项目。SillyTavern 只用 `SILLYTAVERN_PORT` 覆盖顶层配置，Luker 优先使用 `LUKER_PORT`，其次使用 `SILLYTAVERN_PORT`。
- 对已识别的两个项目，启动前检查 `src/command-line.js` 依赖的 `yargs`、`ip-regex` 和 `env-paths`，允许上级目录安装。缺项时提示用户用项目自己的 `Start.bat` 修复。普通启动不执行 npm，不要求 SQLite 原生模块，不改 Node 环境变量。
- `LukerProcessManager` 直接运行 `node --require <shutdown.cjs> server.js`，PWA 加 `--browserLaunchEnabled false`。预加载文件由启动器提供，服务目录和应用参数保持原样。
- 停止、重启、更新停服和退出均通过关闭专用 stdin 触发服务自己的 `SIGINT` 清理。等待上限 5 秒，超时则强制回收。非零退出或强制回收会记录警告并中止本次自动重启和更新。
- 每次启动独占一个启用 `KILL_ON_JOB_CLOSE` 的 Job。监视线程等待主进程退出后关闭句柄，回收仍持有管道的后代。加入 Job 失败时，停止前用 psutil 记录后代身份，停止后核对回收结果。
- 读线程持续排空日志并独占 stdout 的关闭。停止时限时等待监视线程和读线程，未确认回收时保留引用并取消重启。

**三态就绪**

- `RuntimeSession.url` 用于本机探测。端口预检和就绪探测使用服务端口及 IPv4 回环地址，关闭 IPv4 时使用 IPv6 回环地址。启用 `ssl.enabled` 后走 HTTPS 并保留证书校验。
- Luker 和 SillyTavern 对 `ssl.enabled` 与 `browserLaunch.avoidLocalhost` 的环境变量使用相同的 `toBoolean` 规则。空字符串及去掉两端空白后等于 `false` 的字符串（忽略大小写）为假，其他非空字符串（包括 `0`、`1`、`off`）为真。`protocol.ipv4` 和 `protocol.ipv6` 沿用独立的协议选项解析。
- `STOPPED/STARTING/READY`。探测直连回环服务，绕开系统和环境代理，不跟随重定向。连续两次收到服务本身的 HTTP 响应才进入 READY，3xx/4xx/5xx 均说明已监听。
- 每个会话独享就绪事件。切换会话清零连续成功次数，HTTP 返回后复核当前会话身份，旧请求无法将新进程标记为 READY。READY 保持到进程退出。探测线程只投递 `refresh`，主线程重新读取当前会话。`StatusCoordinator` 每 2 秒轮询。

**浏览器/PWA**

- 首次启动成功且启用 PWA 时，浏览器等待该会话的 READY 通知，最多 30 秒。由主线程处理通知和超时，打开前复核会话与退出状态。浏览器不再发送独立 HTTP 探测。
- `RuntimeSession.browser_url` 用于打开页面。对已识别项目，`browserLaunch.hostname` 与 `browserLaunch.port` 可覆盖浏览器目标，端口为 `-1` 时继承服务端口。双栈显式启用时自动主机使用 localhost 或按 `avoidLocalhost` 使用 IPv6 回环地址。
- 手动打开取消待执行的自动请求，使用运行会话的地址与 PWA 偏好。没有受管实例时，按当前路径识别项目和有效端口。服务端口覆盖值无效时提示检查配置，不打开其他地址。
- 普通模式直接使用默认浏览器。沉浸模式下，Luker 先尝试已配置且通过校验的 APPX，再尝试自动发现的 APPX，均未启动时再选 Edge 启动方式。
- Edge 只尝试一种方式。若配置了 `pwa_app_id`，在各配置文件的 `Web Applications` 下按完整 ID 或 `_crx_<ID>` 查找目录，先查 `Default` 再按名称查 `Profile*`。命中时使用对应配置文件及 `--app-id`，否则用 `Default` 和 `--app=<地址>`。SillyTavern 和未知项目跳过 APPX 和应用 ID，直接使用 `--app=<地址>`。
- 找不到 Edge 或无法创建 Edge 进程时直接回退默认浏览器。注册应用的启动页由系统或浏览器决定，`--app` 和默认浏览器使用传入地址。

**关闭/退出**

- `close_behavior`：`ask/tray/exit`；更新中阻止，托盘不可用不能隐藏。
- `exit()` 设置 `exiting`，后台停止探测和当前进程，经 `post_control` 投递 `finish_exit`。启动任务在管理器操作锁内、创建进程前复查退出标志，已进入创建步骤的进程由 `stop_all()` 等待并回收。
- 线程创建失败、初始化异常或主循环返回时，主线程通过 `shutdown()` 接手清理或等待后台回收完成。探测与进程只停止一次，随后清理 UI 泵和托盘，各项清理独立处理异常。

**版本检查/更新**

- 版本管理只面向 `@funnycups/luker`。SillyTavern 和无法识别的项目在本地返回提示，不请求远端。停服前从已确认的提交读取 `package.json`，切换、安装、SQLite 补装与恢复时重新核实目录身份。项目变化后停止写入并保留现场。
- 只有显式点击才访问 GitHub/`git fetch`；dirty、缺 npm、路径不匹配或 Git 失败均阻止更新。
- 版本检查和更新为 Git、代理重试和 npm 构造独立环境，排除宿主仓库的 `GIT_DIR`、工作区、索引、对象库及命令级配置覆盖。保留全局配置和协议限制。
- 本地展示和更新预检共用 Git 工作区状态。用 `status --porcelain=v2 --branch` 同时读取 HEAD、分支和已跟踪改动，分离头再核对引用和版本标签。仅展示时补查固定提交的短 SHA、日期和普通分支的标签。Git 查找范围止于项目目录，避免误选父仓库。
- 版本检查用 `rev-list --left-right --count` 比较两侧历史，两个渠道指向同一提交时复用结果。准备更新时仍独立核对远端引用和祖先关系，执行时重新读取工作区状态。
- 渠道准入沿用 Luker 的 `gitManageable` 规则。默认分支从 `origin/HEAD` 读取，缺失时按 `release` 处理，并与 GitHub 默认分支核对。自定义分支、没有有效版本标签的分离头以及无法确认属于默认分支历史的提交均禁止自动切换。
- 新检查会清除旧结果。停服前按路径、HEAD、分支和可用目标复核缓存，抓取指定的远端标签或分支，核实完整 40 位 SHA 和祖先关系。只有经确认的发行版可以回退。
- 发行版只接受 Luker 可识别的版本标签。核实本地标签解引用后的提交与远端和已确认的 SHA 一致，按 `refs/tags/<tag>` 分离检出。切换前与安装期间复核标签，保留同名冲突标签和本地分支。
- 最新提交渠道同时记录本地默认分支的位置及上游，校验远端跟踪引用和其他工作树占用情况。先在固定提交安装依赖，成功后再切回默认分支并用 `merge --ff-only` 快进。缺少分支时从该 SHA 创建，缺少上游时补齐对 `origin/<默认分支>` 的跟踪。标签已经指向最新提交时只接回分支。
- 接回前发现分支、上游或跟踪引用变化时保留现场。接回失败时禁止自动重启，需先核实当前提交与依赖状态。
- 更新 worker 检查目标端口和同目录 Node 实例。停服前只排除仍存活的受管 PID，切换、安装、SQLite 补装、回滚和重启时不排除任何 PID。检测到外部实例时保留现场，不代杀进程。
- `UpdatePlan` 固定原版本和目标。停服后不再抓取远端版本，切换前后核对 HEAD、分支和已跟踪改动。checkout 被拒绝时不回写文件，切换及回滚均保护忽略文件。
- 安装失败后仅在目标提交仍干净、原分支未移动且 npm 已退出时回滚，核对原提交后再恢复依赖。禁止强制重置。状态不明或恢复失败时不自动重启。
- npm 参数与 `Start.bat` 一致且仅给 npm 设置 `NODE_ENV=production`；原生模块缺失时执行相同 `storage:install-sqlite` 条件步骤。
- `UpdateCoordinator` 用序号丢弃过期结果；更新阶段完成回调走 `post_control`。
- 停服后在更新保护检查中重新读取项目身份和目标端口。切换或回滚后，只有启动参数所属项目和外部实例检查后重读的 `package.json` 都指向 Luker 才自动重启。原本未运行的实例保持停止。
- 更新重启和回滚恢复分别报告代码结果、进程创建和服务就绪。更新线程最多等待新会话的就绪事件 30 秒，期间检查退出、路径变化和实例失效。主线程交付成功前再次核对会话。超时保留进程并提示检查日志，回滚恢复就绪仍保留更新失败结论。

**日志管线**

- 存储和显示共用 `log/classify.py`。Luker 与 SillyTavern 的非本机监听安全错误优先于 `listening` 成功提示。允许覆盖安全设置的提示归为警告，后续正常监听不会清除最近错误。
- `LogStore` 3000 条/8 MB；`BoundedLogQueue` 5000 条/8 MB；取出队列时生成时间戳。
- 每轮最多 10 行，可见 100ms、隐藏 500ms、积压 10ms。恢复时从存储快照建立一次历史索引，只绘制当前页，每批最多新增 200 条并让出 1ms。期间新日志留在原有有界队列，随后由日志泵继续处理。
- 淘汰通知只在本轮日志泵内使用。隐藏时只更新有界存储并标记待重建，可见时同步移除已淘汰的预览与待搜索 ID，包括本轮内已被挤出的新日志。
- 搜索最多 5000 结果、250ms 防抖，实时日志保留结果与视口。隐藏时如有待执行的增量搜索，恢复后按最新快照重查。
- 单条日志超过 512 字符时 Text 只渲染有限前缀；`LogStore` 分配单调运行期 ID 并通知淘汰，完整原文按 ID 从当前存储读取，淘汰后不可导出。
- `log/window.py` 将 Text 显示限制为最多 300 条、128 KiB 的 UTF-8 预览。跨页定位先保留目标再填充前后文。加载前文时尽量保留旧首条，两条无法同页时前移至相邻记录。阅读历史时新日志不抢视口，回到最新时恢复跟随。
- 搜索按 ID 记录每条预览的首次命中，位置和长度按折叠大小写前的字符计算。只有 `LogDisplay` 负责从当前页换算 Tk 文本位置，包括正文前的时间分隔线和多行文本。实时搜索只为新命中增加高亮，翻页后按当前页恢复标签。
- 日志滚动位置在同一事件周期合并为最后一次；滚动条交给 Tk 正常绘制，不调用 `update_idletasks()` 抢跑全局布局。

**主题与窗口**

- `PRESET_THEMES` 分离颜色和元数据；`ui/theme_styles.py` 统一注册控件样式和调色板过渡，主窗口、设置页与托盘均原地换色，不销毁控件。
- 当前 4 套主题：`keji_orange`（克己橙）、`haji_purple`（哈基紫）、`dagong_white`（万象白）、`deepseek`（无忧蓝）；历史旧 ID 由 `LEGACY_THEME_ALIASES` 迁移。未发布阶段的 `jingfen_purple` 不保留兼容别名，按未知主题回退默认主题。
- 四套主题均有设置页主题卡图，以 200×200 逻辑像素显示。悬停时只改变颜色和海拔，图片与卡片尺寸不变。日志窗口已接入立绘面板和渲染逻辑，四套主题均未声明 `log_image`，因此面板隐藏，日志区占满全宽。立绘资产（3:4、圆角、左 16% 渐隐）保留。
- 日志窗口固定 960×640，设置窗口 600×720；跨屏使用 `refit_window_to_monitor()`。
- Tk `winfo_*`/Win32 坐标是物理像素；CTk 几何和 `CTkImage(size)` 是逻辑像素。立绘缓存包含 scale；负坐标用 `+-100` 绝对格式。
- CustomTkinter 负责控件圆角、语义色板和样式，`ui/window_utils.py` 通过 Win32 适配顶层窗口圆角和毛玻璃。按 ADR-16，浅色且不支持毛玻璃的主题（万象白）用 `ui/elevation.py` 绘制 Pillow 双层卡片阴影，其他主题使用表面色阶。手动关闭毛玻璃不切换阴影模式。
- 当前四套应用配色不等于系统 Light/Dark/System 模式；增加跟随系统外观属于独立配置与主题设计任务。

## 2.4 线程与状态

| 执行体 | 工作 | 与主线程通信 |
|---|---|---|
| Tk 主线程 / UI 泵 | 控件、托盘菜单的创建与显示、mainloop、执行 UI 回调 | 直接执行 / queue + coalesce + control |
| 日志读取 | 读 stdout | `BoundedLogQueue` |
| 就绪探测 | HTTP 探测 | 只 `post(refresh)` |
| 托盘线程 | 处理 Win32 消息和图标，右键时记录光标位置与前台窗口 | 经 `UiDispatcher.post()` 请求主线程更新并显示菜单 |
| 进程/更新/浏览器/退出 worker | 启停、Git/npm、打开、清理 | `post_ui` / `post_control` |
| 动画 | 淡入、渐变、呼吸灯 | Tk `after` / `StepTicker` |

普通队列 256 条、每 tick 最多 32 条、空闲 50ms；`post_control` 独立无界。后台线程不直接碰 Tk；进程/浏览器/更新/退出完成回调不能走会丢弃的普通队列。

状态归属：`config.py` 管配置，`LifecycleCoordinator` 管退出，`ProcessCoordinator` 管进程、会话与忙碌标志，`StatusCoordinator` 从当前会话计算三态，`UpdateCoordinator` 管缓存与序号，`LogController` 管日志管线，窗口和托盘各自管视觉状态。

[手册目录](README.md) · [文档地图](../README.md)
