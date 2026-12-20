# 可复用组件目录

> `HB-04`，旧 §4。按“要做什么”查位置；详细职责以代码为准，包内路径省略 `luker_launcher/`。

<a id="sec-4"></a>

## 4.1 应用、配置与主题

| 需求 | 位置 / 入口 | 注意 |
|---|---|---|
| 后台一次性任务 | `application/task_runner.py` / `TaskRunner.run()` | 线程创建失败返回 `False`；worker 自行捕获异常 |
| 跨线程 UI | `ui/dispatch.py` / `post()`、`post_control()` | 完成回调用 control；状态/界面合并用普通队列 |
| 退出标志 | `application/lifecycle_state.py` | Lifecycle 写，其他只读 |
| 进程 / 就绪 / 浏览器 | `application/process_coordinator.py` / `status_coordinator.py` / `browser_coordinator.py` | 进程协调器发布存活会话。界面三态和首次自动打开共享同一就绪事件，手动打开取消自动请求 |
| 更新 / 生命周期 | `application/update_coordinator.py` / `lifecycle_coordinator.py` | 重启和恢复等待新会话就绪，退出时取消等待。关闭和幂等清理由生命周期协调器负责 |
| 跨协调器协议 | `application/protocols.py` | 不传整个 Launcher |
| 项目识别 | `project.py` / `detect_project()`、`parse_project()` | 工作区和目标提交使用相同的包名规则。启动文件存在只说明路径可选 |
| 配置 / 端口 / 路径校验 | `config.py` / `config`、`get_server_options()`、`is_valid_luker_path()` | `get_server_port()` 只读配置顶层 `port`，缺省为 8000。查询应用项目环境变量后的端口和地址用 `get_server_options(project)` |
| 地址解析 | `endpoints.py` / `resolve_server()`、`ServerAddress` | 启动前解析项目配置和环境变量。手动打开优先复用存活会话的浏览器地址与 PWA 偏好，仅无会话时按当前配置重新解析 |
| 主题颜色与运算 | `theme.py` / `get_theme_colors()`、`shade_color()`、`mix_color()`、`contrast_ratio()`、`readable_text_color()` | 渐变只用颜色副本，不自行解析 hex；语义色文字用可读变体 |
| 主题能力 / 旧 ID | `theme.py` / `theme_supports_blur()`、`theme_elevation_mode()`、`LEGACY_THEME_ALIASES` | 浅色且不支持毛玻璃的主题用 shadow（万象白），其余用 tonal |
| 主题样式注册 / 换色过渡 | `ui/theme_styles.py` / `ThemeStyleRegistry`、`ThemeTransition` | 按视图持有；配置只广播颜色，不导入 UI；控件原地更新 |
| 主题图片 | `ui/theme_assets.py` / `theme_brand_icon()`、`theme_card_image()`、`theme_log_image()` | 品牌图标为透明 PNG，设置页主题卡优先使用；四张卡图均为 1024×1024 RGBA、仅底部渐隐（克己橙/无忧蓝/哈基紫 30% smoothstep、万象白 20% 线性）；缺失回退单色 `theme_icon` / `None`；`theme_log_image()` 保留，四套主题当前未声明 `log_image` |
| 海拔阴影 | `ui/elevation.py` / `ShadowLayer`、`ElevatedSurface`、`tonal_surface_color()` | 外层预留阴影边距，子控件放进 `content`；主题卡用 `compact_shadow` 的 E4（单边 16px）；深色/毛玻璃用 E2/E4/E8 tonal 色阶，不叠黑阴影 |
| 程序 / 资源路径 | `paths.py` / `get_app_dir()`、`resource_path()` | 打包资源在 `_MEIPASS` |
| 视觉令牌 | `ui/tokens.py` | 尺寸、字号、圆角、动效优先复用；Material 8dp/4px/250ms/E1-E8 已登记 |

新增主题：颜色/元数据 → 旧 ID/毛玻璃/图片元数据 → 图片资源 → `launcher.spec` datas → 打包测试 → 设置页/日志窗口视觉验证。发布时 `config.APP_VERSION` 与 `version_info.txt` 同步，检查见 `STATUS.md`。

## 4.2 日志、进程与服务

| 需求 | 位置 / 入口 | 注意 |
|---|---|---|
| 日志级别 / 有界历史 | `log/classify.py` / `log/store.py` | `LogStore` 3000 条/8 MB；单调 ID 与淘汰通知 |
| 队列 / 重放 / 控制器 | `log/pipeline.py` | 队列按条数和字节限制容量。重放只分批绘制当前页，实时日志排在同一队列中 |
| 有界显示窗口 | `log/window.py` | 按 300 条和 128 KiB 预览预算分页。`LogMatch` 保存稳定 ID、预览字符偏移和命中长度 |
| Text 渲染 / 搜索 | `ui/log_view/display.py` / `search.py` | 按当前文本块换算 Tk 位置，增量更新匹配项，换页时恢复当前命中和可见高亮 |
| Luker 与 SillyTavern 子进程 | `process/managers.py` / `LukerProcessManager` | 共用入口依赖预检、日志和停止流程，不自行 `Popen` node |
| 正常退出 | `process/shutdown.cjs` / `LukerProcessManager.stop()` | 仅主入口在注册 `SIGINT` 后消费专用管道的 EOF。由 `launcher.spec` 携带脚本 |
| 更新前外部实例检查 | `process/instances.py` / `external_instance_error()` | 后台只读检查 TCP 监听和同目录 `node server.js`。Luker 更新的端口覆盖按 `LUKER_PORT`、`SILLYTAVERN_PORT`、配置端口的顺序处理 |
| 子进程兜底 / 单实例 | `process/job.py` / `single_instance.py` | `KILL_ON_JOB_CLOSE`；单实例创建失败放行 |
| 运行实例 | `services/runtime.py` / `RuntimeSession` | 从 `ProcessCoordinator.current_session()` 获取存活实例。启动快照按对象身份区分，同一 PID 可跨代复用 |
| 就绪探测 | `services/readiness.py` | 同一会话连续两次收到回环目标的 HTTP 响应后置位 `ready`，包括 3xx、4xx、5xx。就绪保持到会话失效 |
| PWA / APPX | `services/browser.py` / `open_in_browser()` | 传入会话中的项目和地址，只有 Luker 使用注册应用。其他项目用 Edge 应用窗口或默认浏览器 |
| 版本数据与更新计划 | `services/version_models.py` | UI 和协调器共用不可变数据类型，目标使用完整 SHA，短 SHA 仅用于展示 |
| 远端版本 | `services/github.py` / `fetch_remote_versions()` | 查询 Luker 默认分支、最新发行版和分支最新提交，解析轻量及附注标签 |
| 依赖安装与恢复 | `services/npm.py` / `install()` | 安装和回滚恢复共用同一套参数，补装 SQLite 前重新确认工作区和实例状态，超时清理进程树 |
| 版本读取 / 检查 / 更新 | `services/version.py` | 本地读取无网络；停服前 `prepare_luker_update()` 复核目标，停服后 `apply_luker_update()` 按计划切换 |
| Git 命令与工作区 | `services/git.py` | 统一命令执行、代理重试、提交关系和分支校验。更新预检用 `version.read_update_baseline()`，展示用 `version.read_local_version()` |
| 路径比较 | `paths.py` / `same_path()` | 统一大小写/分隔符 |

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
| 立绘 | `ui/character_art.py` / `render_character()` | 保留源图，物理渲染、逻辑显示。`LogWindow._apply_theme_art()` 在主题缺少 `log_image` 时隐藏面板 |
| 关闭 / 路径对话框 | `ui/dialogs.py` | 复用记住选择、托盘降级、自动识别 |
| 托盘图标 / 菜单 | `tray/icon.py` / `tray/menu.py` | 消息循环在托盘线程；菜单复用键盘/焦点处理 |
| Win32 / 文件日志 / 异常钩子 | `infrastructure/win32.py` / `logging_setup.py` | 主要声明集中；日志不可写回退 `%TEMP%` |

## 4.4 测试工具

- 架构边界：`tests/test_architecture.py`；新增包或导入后必须运行。
- 应用组合：`tests/test_application_launcher_composition.py`；覆盖构造期回调和接线。
- UI：日志窗口见 `test_log_window_*.py`，设置窗口交互与显示器适配见 `test_settings_window.py`，版本选择和更新进度见 `test_settings_update.py`。
- 批处理/打包：`tests/test_packaging.py`，临时目录假命令，不运行真实打包。
- 假 Luker 或 SillyTavern 复用 [临时 Node 项目](06-testing.md#node-fixture) 的构造方法。仅创建启动文件会通过路径校验，缺少项目清单时仍是 `UNKNOWN`。
- `.zcode/smoke_*.py` 是可能不存在的本地工具，不是生产组件或事实源。

[手册目录](README.md) · [文档地图](../README.md)
