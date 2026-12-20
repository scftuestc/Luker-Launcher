# 可复用组件目录

> `HB-04`，旧 §4。包内路径省略 `luker_launcher/`。启停、就绪、浏览器回退、更新保护和日志容量见[关键流程](02-architecture.md#runtime-flow)。

<a id="sec-4"></a>

## 4.1 应用、配置与主题

| 需求 | 位置 / 入口 | 注意 |
|---|---|---|
| 后台一次性任务 | `application/task_runner.py` / `TaskRunner.run()` | 线程创建失败返回 `False`；worker 自行捕获异常 |
| 跨线程 UI | `ui/dispatch.py` / `post()`、`post_control()` | 完成回调用 control；状态/界面合并用普通队列 |
| 退出标志 | `application/lifecycle_state.py` | Lifecycle 写，其他只读 |
| 进程 / 就绪 / 浏览器 | `application/process_coordinator.py` / `status_coordinator.py` / `browser_coordinator.py` | 界面三态与自动打开共用会话的就绪事件 |
| 更新 / 生命周期 | `application/update_coordinator.py` / `lifecycle_coordinator.py` | 更新协调器管理检查结果与更新任务，生命周期协调器负责关闭和幂等清理 |
| 跨协调器协议 | `application/protocols.py` | 不传整个 Launcher |
| 项目识别 | `project.py` / `detect_project()`、`parse_project()` | 工作区和目标提交共用包名规则，路径校验不判定项目身份 |
| 配置 / 路径校验 | `config.py` / `config`、`is_valid_luker_path()` | `get_server_port()` 只读配置端口，应用项目环境变量时用 `get_server_options(project)` |
| 地址解析 | `endpoints.py` / `resolve_server()`、`ServerAddress` | 分别生成探测地址与浏览器地址，运行期间复用会话快照 |
| 主题颜色与运算 | `theme.py` / `get_theme_colors()`、`shade_color()`、`mix_color()`、`contrast_ratio()`、`readable_text_color()` | 渐变只用颜色副本，不自行解析 hex；语义色文字用可读变体 |
| 主题能力 / 旧 ID | `theme.py` / `theme_supports_blur()`、`theme_elevation_mode()`、`LEGACY_THEME_ALIASES` | 选用阴影或表面色阶的条件见[主题与窗口](02-architecture.md#theme-window) |
| 主题样式注册 / 换色过渡 | `ui/theme_styles.py` / `ThemeStyleRegistry`、`ThemeTransition` | 按视图持有，配置只广播颜色，不导入 UI |
| 主题图片 | `ui/theme_assets.py` / `theme_brand_icon()`、`theme_card_image()`、`theme_log_image()` | 缺失或损坏时返回 `None`，设置页品牌图标回退到单色 `theme_icon` |
| 海拔阴影 | `ui/elevation.py` / `ShadowLayer`、`ElevatedSurface`、`tonal_surface_color()` | 子控件放入 `content`，外层预留阴影边距。主题卡用 `compact_shadow`（E4 单边 16px），表面色阶用 E2/E4/E8 |
| 程序 / 资源路径 | `paths.py` / `get_app_dir()`、`resource_path()` | 打包资源在 `_MEIPASS` |
| 视觉令牌 | `ui/tokens.py` | 尺寸、字号、圆角、动效优先复用；Material 8dp/4px/250ms/E1-E8 已登记 |

<a id="theme-assets"></a>
### 主题资源

- 品牌图标用透明 PNG。四张设置页卡图均为 1024×1024 RGBA，按 200×200 逻辑像素显示。仅底部渐隐，克己橙、无忧蓝、哈基紫为 30% smoothstep，万象白为 20% 线性。
- 日志立绘采用 3:4 比例、圆角和左侧 16% 渐隐。
- 新增主题时登记颜色、元数据、旧 ID 映射及毛玻璃能力，将图片列入 [`launcher.spec`](../../launcher.spec) 的 `datas`，运行打包测试并检查设置页和日志窗口。

## 4.2 日志、进程与服务

| 需求 | 位置 / 入口 | 注意 |
|---|---|---|
| 日志级别 / 有界历史 | `log/classify.py` / `log/store.py` | `LogStore` 分配单调 ID 并通知淘汰 |
| 队列 / 重放 / 控制器 | `log/pipeline.py` | `BoundedLogQueue` 缓冲实时日志，`LogController` 协调重放 |
| 有界显示窗口 | `log/window.py` | `LogMatch` 保存稳定 ID、预览字符偏移和命中长度 |
| Text 渲染 / 搜索 | `ui/log_view/display.py` / `search.py` | 由 `LogDisplay` 换算 Tk 位置 |
| Luker 与 SillyTavern 子进程 | `process/managers.py` / `LukerProcessManager` | 共用入口依赖预检、日志和停止流程，不自行 `Popen` node |
| 正常退出 | `process/shutdown.cjs` / `LukerProcessManager.stop()` | 仅主入口在注册 `SIGINT` 后消费专用管道的 EOF。由 `launcher.spec` 携带脚本 |
| 更新前外部实例检查 | `process/instances.py` / `external_instance_error()` | 后台只读检查 TCP 监听和同目录 `node server.js` |
| 子进程兜底 / 单实例 | `process/job.py` / `single_instance.py` | `KILL_ON_JOB_CLOSE`；单实例创建失败放行 |
| 运行实例 | `services/runtime.py` / `RuntimeSession` | 从 `ProcessCoordinator.current_session()` 获取存活实例。启动快照按对象身份区分，同一 PID 可跨代复用 |
| 就绪探测 | `services/readiness.py` | 只探测当前会话的回环地址 |
| PWA / APPX | `services/browser.py` / `open_in_browser()` | 传入会话的项目与浏览器地址 |
| 版本数据与更新计划 | `services/version_models.py` | UI 和协调器共用不可变数据类型，目标使用完整 SHA，短 SHA 仅用于展示 |
| 远端版本 | `services/github.py` / `fetch_remote_versions()` | 查询 Luker 默认分支、最新发行版和分支最新提交，解析轻量及附注标签 |
| 依赖安装与恢复 | `services/npm.py` / `install()` | 安装和回滚恢复共用同一套参数，补装 SQLite 前重新确认工作区和实例状态，超时清理进程树 |
| 版本读取 / 检查 / 更新 | `services/version.py` | 本地读取无网络；停服前 `prepare_luker_update()` 复核目标，停服后 `apply_luker_update()` 按计划切换 |
| Git 命令与工作区 | `services/git.py` | 统一命令执行、代理重试、提交关系和分支校验。更新预检用 `version.read_update_baseline()`，展示用 `version.read_local_version()` |
| 路径比较 | `paths.py` / `same_path()` | 统一大小写/分隔符 |

<a id="ui-components"></a>
## 4.3 UI 与托盘

| 需求 | 位置 / 入口 | 注意 |
|---|---|---|
| 显示器 / 缩放 / 放置 | `ui/dpi.py` | 不自行调用 DPI Win32 API |
| 几何 / 跨屏重排 | `ui/dpi.py` / `format_geometry()`、`refit_window_to_monitor()` | 负坐标 `+-100`；两窗口共用重排 |
| 固定窗口定尺 | `ui/resizing.py` / `WindowResizer` | 仅固定尺寸，不恢复拖拽缩放 |
| 动画 / 调色板渐变 | `ui/motion.py` / `StepTicker`、`WindowFade`、`fade_palette()`、`standard_decelerate()` | generation 取消；`WindowFade` 只改 alpha；主题换色独立使用 64ms，不改窗口淡入淡出；Material 标准曲线 250ms |
| 设置页滚动 / 全局绑定清理 | `ui/scrollable_frame.py` / `_TrackedScrollableFrame`、`remove_binding_script()` | 只删除自身 `bind_all` 脚本行，不影响其他滚动区；内部滚动条通过适配层替换；换色时需重配 `fg_color` 才会刷新内部画布背景 |
| 日志 / 设置页滑块 | `ui/scrollbar.py` / `BoundedScrollbar` | 透明轨道，6px 细条、3px 圆角，滑块最长 64 逻辑像素；真实内容比例与视觉比例分离 |
| 主题卡片交互 | `ui/theme_cards.py` / `bind_click_recursive()`、`bind_hover_recursive()`、`theme_card_hover_colors()`、`_ThemeCardHighlight` | 悬停时改变颜色，海拔由 E1 升至 E4，按主题显示阴影或表面色阶。图片和卡片尺寸保持不变，颜色动画使用 250ms 标准曲线 |
| 日志尺寸 / 文案格式 | `ui/log_view/metrics.py`、`formatting.py` | 纯函数；不依赖窗口状态 |
| 毛玻璃 / 圆角 / 拖动 | `ui/window_utils.py` | 失败只记日志；所有子控件绑拖动 |
| 字体 / 按钮 / 图标 | `ui/window_utils.py` / `buttons.py` / `icons.py` | 复用字体回退、按钮角色和运行时绘制；`make_button()` 附带按压高光与焦点环；重配按钮描边或文字色时用 `apply_button_style()`，保持焦点环并记录失焦后应恢复的描边 |
| 平滑开关 / CTk 私有接口 | `ui/switch.py` / `ctk_adapter.py` | 私有访问集中在适配层；`CtkButtonPressAdapter` 处理按压高光，`clear_geometry_manager_call()` 防止缩放后隐藏控件复现 |
| 立绘 | `ui/character_art.py` / `render_character()` | 保留源图，物理渲染、逻辑显示。面板显隐由 `LogWindow._apply_theme_art()` 管理 |
| 关闭 / 路径对话框 | `ui/dialogs.py` | 复用记住选择、托盘降级、自动识别 |
| 托盘图标 / 菜单 | `tray/icon.py` / `tray/menu.py` | 消息循环在托盘线程；菜单复用键盘/焦点处理 |
| Win32 / 文件日志 / 异常钩子 | `infrastructure/win32.py` / `logging_setup.py` | 主要声明集中；日志不可写回退 `%TEMP%` |

## 4.4 测试工具

按[测试手册](06-testing.md#sec-8)选择用例，双项目启停复用[临时 Node 项目](06-testing.md#node-fixture)。新增包或导入后须运行[架构测试](../../tests/test_architecture.py)，构造期回调与接线见[应用组合测试](../../tests/test_application_launcher_composition.py)。

[手册目录](README.md) · [文档地图](../README.md)
