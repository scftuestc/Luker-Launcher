# 当前开发日志（未归档）

<a id="devlog-current"></a>

> **文档类型**：只追加开发日志（当前窗口，日常写入目标）
> **唯一写入点**：本文件末尾的追加点
> **写作规范**：[`README.md`](README.md)（ID、词表、模板、轮转）
> **条目索引**：[`INDEX.md`](INDEX.md)
> **历史归档**：[`archive/README.md`](archive/README.md)
> **事实截止**：2026-12-01
>
> 本文件只保留尚未归档的 `DEV` 条目；已归档条目见 [`INDEX.md`](INDEX.md)，2026-11-14 的 12 条在 `archive/03`，2026-11-15–29 的 5 条在 `archive/04`。
> 历史 `§N` 对照见 [`../README.md#legacy-numbering`](../README.md#legacy-numbering)。

---

> 下一条日志 ID 从 [`STATUS.md`](STATUS.md) 领取；追加后更新交接摘要和 [`INDEX.md`](INDEX.md)。
>
> **追加点（本行之后）**：

<a id="dev-20261130-01"></a>
#### DEV-20261130-01 | 归档已完成的主题与验收日志

- 日期 / 提交：2026-11-30 / 随本次 docs 提交。
- 类型 / 状态 / 关联：docs / 已完成 / 文档轮转、DEV-20261115-01…DEV-20261129-04。
- 目标：远程推送验收通过后，把已完成的 5 条 DEV 从当前窗口迁入归档，保持 ID/锚点可追溯。
- 改动：新增 `archive/04-theme-art-acceptance-2026-11-29.md`，原样迁入 5 条 DEV（构建/更新/DPI 验收、主题精简、立绘配色、文档优化、远程同步）。
- 改动：`current.md` 只留本条；`INDEX.md` 归档表增至 40 条并同步当前表；`archive/README.md` 增加 04 分册。
- 改动：`check_docs.py` 登记 04 分册及 5 条计数；`STATUS.md` 更新事实截止、同步状态、下一条 ID 与历史勘误。
- 验证：`python docs/tools/check_docs.py` OK；`check.bat` 通过，ruff/mypy/单测与覆盖率门槛均过。
- 风险/遗留：归档正文冻结，不再改写；本次归档提交未推送，`origin/ai-gijika` 仍在 `5d169c8`。

---

> 下一条日志 ID 从 [`STATUS.md`](STATUS.md) 领取；追加后更新交接摘要和 [`INDEX.md`](INDEX.md)。
>
> **追加点（本行之后）**：

<a id="dev-20261130-02"></a>
#### DEV-20261130-02 | 完成滚动绑定实例级清理与悬停动画复用

- 日期 / 提交：2026-11-30 / `8627207`（代码）+ 本条 docs 提交。
- 类型 / 状态 / 关联：refactor / 已完成 / TODO-07、TODO-08、OPEN-07、OPEN-08、OPEN-12。
- 目标：设置页关闭/重建时不再清空 root 全局滚动绑定；主题卡片悬停改用共享 `StepTicker`，减少自建状态机。
- 改动：`ui/settings_window.py` 新增 `remove_binding_script()` 与 `_TrackedScrollableFrame`，记录 CTk `bind_all` 返回的 Tcl 命令名，`destroy()` 前只删除自身脚本行；删除 `clear_scroll_bindings()` 和单设置窗口不变量。
- 改动：`_ThemeCardHighlight` 改为持有 `StepTicker`，按剩余步数从当前进度过渡到目标；窗口用 `_theme_highlights` 统一取消，删除 `_theme_hover_jobs`、手写 `_tick` 与延时调度。
- 验证：`check.bat` 通过，**772 tests / 74%**；ruff format/check、mypy 通过；新增滚动脚本保护、悬停反向与取消测试。
- 验证：真实 Tk 冒烟（设置窗口重建/关闭）自身 5 条全局绑定全部移除，其他测试绑定保留；卡片悬停 0→6→0 正常。
- 风险/遗留：仍依赖 CTk 6.0 的 `bind_all` 调用形态，升级 CTk 后回归 `_TrackedScrollableFrame`；本次代码提交未推送。

---

> 下一条日志 ID 从 [`STATUS.md`](STATUS.md) 领取；追加后更新交接摘要和 [`INDEX.md`](INDEX.md)。
>
> **追加点（本行之后）**：

<a id="dev-20261130-03"></a>
#### DEV-20261130-03 | 完成大 UI 文件首轮小步提取

- 日期 / 提交：2026-11-30 / `fde99a5`、`7c3b34a`、`9e91b58`、`8fc4852`（测试/代码）+ 本条 docs 提交。
- 类型 / 状态 / 关联：refactor / 已完成 / TODO-09、OPEN-09。
- 目标：在不改变 UI 行为的前提下，把两个大窗口文件里的低耦合辅助代码迁到独立模块；先补滚动绑定行为测试。
- 改动：新增 `ui/scrollable_frame.py`（`remove_binding_script()`、`_TrackedScrollableFrame`）与 `tests/test_scrollable_frame.py`。
- 改动：新增 `ui/theme_cards.py`（递归绑定、悬停配色、`_ThemeCardHighlight`）与 `tests/test_theme_cards.py`；窗口参数改为 `tk.Misc`，避免循环导入。
- 改动：新增 `ui/log_view/metrics.py`（立绘尺寸/滚动条/缩放）与 `formatting.py`（自动滚动配色、空状态文案、错误截断与横幅配色）；`log_window` 调用点不变。
- 验证：`check.bat` 通过，**776 tests / 74%**；ruff/mypy、`check_docs.py` 通过；真实 Tk 冒烟（滚动绑定清理、设置页悬停 0→6→0）通过。
- 效果：`settings_window.py` 1343→1216 行，`log_window.py` 1292→1231 行；未改 UI、窗口尺寸、配置或动画参数。
- 风险/遗留：两个窗口类本身未拆，OPEN-09 保留为后续按需；本轮提交未推送。

---

> 下一条日志 ID 从 [`STATUS.md`](STATUS.md) 领取；追加后更新交接摘要和 [`INDEX.md`](INDEX.md)。
>
> **追加点（本行之后）**：

<a id="dev-20261201-01"></a>
#### DEV-20261201-01 | 完成 UI 现代化样稿与视觉样式收敛

- 日期 / 提交：2026-12-01 / 随本次 feat/docs 提交。
- 类型 / 状态 / 关联：feat / 已完成 / TODO-10、TODO-11。
- 目标：用真实窗口深浅色样稿明确视觉方向，减少容器堆叠、字体符号混用和不一致圆角。
- 样稿：本地 `.zcode/smoke/ui-modernization/` 保留主窗口/设置窗口 × 无忧蓝/打工白四张对照、草案与最终实现；使用临时 Config，未启动真实 Luker。
- 改动：主窗口标题/状态栏改透明轻表面，日志外框使用单层细边界；设置页标题与主题区复用统一分区和线性图标。
- 改动：新增 `section_icon()` / `window_icon()`、日志和文件夹图标；大圆角 14→12、主按钮 12→10；主题色、立绘、窗口尺寸与业务行为不变。
- 验证：`check.bat` **780 tests / 74%**；ruff/mypy、文档校验通过；新增图标/窗口图标刷新测试。
- 验证：100/125/150% 深浅色主窗口、设置首页和底部截图无重叠/裁切；日志搜索、自动滚动、设置重建与实际主题切换冒烟通过。
- 风险/遗留：本地截图工具退出时仍有 CTk 全局 after 清理警告，截图成功；真实设备观感和毛玻璃开启效果由用户验收。TODO-12/13/14 未实施，未构建或发布。

<a id="dev-20261201-02"></a>
#### DEV-20261201-02 | 统一主题样式注册并保留视图状态

- 日期 / 提交：2026-12-01 / `2284a58`。
- 类型 / 状态 / 关联：refactor / 已完成 / TODO-12。
- 目标：设置页换色不再销毁重建；统一主窗口、设置页和托盘菜单的样式注册与过渡。
- 改动：新增 `ui/theme_styles.py`，复用语义色键、按钮角色与 `StepTicker`；透明子控件背景通过公开接口同步。
- 改动：设置页、托盘原地换色；开关保留动画进度，主题卡保留悬停状态；毛玻璃可用性与只读偏好分开，不改配置 schema。
- 验证：`check.bat` **786 tests / 74%**；新增共享过渡、状态保持、开关和主题卡测试。
- 验证：真实 Tk 深→浅→深切换保留控件身份、滚动位置、搜索结果/频道；托盘菜单项和键盘选中保留；100/125/150% 截图已生成。
- 风险/遗留：未改主题色值、视觉布局和 Win32 毛玻璃；真实设备观感由用户验收；本地截图工具退出仍有 CTk after 警告。

<a id="dev-20261201-03"></a>
#### DEV-20261201-03 | 收口生命周期对话框依赖

- 日期 / 提交：2026-12-01 / `8e66e54`。
- 类型 / 状态 / 关联：refactor / 已完成 / TODO-13。
- 目标：LifecycleCoordinator 不直接依赖 UI/Tk，由组合根显式接入对话框。
- 改动：`close_dialog`、`messagebox_api` 改为必需依赖；`ui` 使用只含 `stop()` 的协议；`LukerLauncher` 注入真实实现。
- 验证：40 项生命周期/组合/架构相关测试通过；新增禁止 Lifecycle 导入 UI/Tk/CTk 的架构测试与真实接线断言。
- 验证：最终 `check.bat` **787 tests / 74%**，ruff/mypy 通过；对话框文案、记住选择、系统回退与退出顺序未改。
- 风险/遗留：无；TODO-14 未实施，未推送、构建或发布。

<a id="dev-20261201-04"></a>
#### DEV-20261201-04 | 精简日志边界并加快主题换色

- 日期 / 提交：2026-12-01 / `2533430`、`54d466f`、`a6ac7df`、`bd5f85d`、`ccd8eae` + 本条 docs 提交。
- 类型 / 状态 / 关联：feat / 已完成 / 用户确认的滚动条、边框、过渡与主题名称调整。
- 目标：减少日志/立绘与滚动条的多余圆角边框，缩短过长滑块与主题换色过渡；打工白仅显示名改为万象白。
- 改动：日志外层去描边，日志/立绘容器改直角；保留原图、左渐隐、容器尺寸和立绘显示策略。
- 改动：新增 `ui/scrollbar.py`，日志/设置页滑块最长 96 逻辑像素、最短 20 像素；真实比例与视觉比例分离，拖动按实际行程换算。私有绘制与内部滚动条替换集中在 `ctk_adapter.py`。
- 改动：调色板过渡使用独立 64ms/4 帧参数；窗口透明淡入淡出不变。`dagong_white` 显示名改为“万象白”，旧 ID 迁移、持久化与毛玻璃规则不变。
- 验证：`check.bat` **808 tests / 74%**，ruff/mypy 通过；`check_docs.py` OK。真实 Tk 验证日志/设置页首中尾拖动、滚到底、换色位置保持和关闭绑定清理；100/125/150% 深浅色截图已检查。
- 风险/遗留：64ms 是调色板动画参数，首次整窗换色仍有同步布局/刷新开销；本地截图退出仍有 CTk after 警告。未构建/发布/推送，实际观感待用户验收。

<!-- ===== 新开发日志追加点：请在本行之后追加下一条 DEV 记录（复制 README.md 模板） ===== -->
