# 当前开发日志（未归档）

<a id="devlog-current"></a>

> **文档类型**：只追加开发日志（当前窗口，日常写入目标）
> **唯一写入点**：本文件末尾的追加点
> **写作规范**：[`README.md`](README.md)（ID、词表、模板、轮转）
> **条目索引**：[`INDEX.md`](INDEX.md)
> **历史归档**：[`archive/README.md`](archive/README.md)
> **事实截止**：2026-12-01
>
> 本文件只保留尚未归档的 `DEV` 条目；已归档条目见 [`INDEX.md`](INDEX.md)，2026-11-14 的 12 条在 `archive/03`，2026-11-15–29 的 5 条在 `archive/04`，2026-11-30–12-01 的 8 条在 `archive/05`。
> 历史 `§N` 对照见 [`../README.md#legacy-numbering`](../README.md#legacy-numbering)。

---

> 下一条日志 ID 从 [`STATUS.md`](STATUS.md) 领取；追加后更新交接摘要和 [`INDEX.md`](INDEX.md)。
>
> **追加点（本行之后）**：

<a id="dev-20261201-06"></a>
#### DEV-20261201-06 | 归档 UI 现代化与视觉精简日志

- 日期 / 提交：2026-12-01 / 随本次 docs 提交。
- 类型 / 状态 / 关联：docs / 已完成 / 文档轮转、DEV-20261130-01…DEV-20261201-05。
- 目标：视觉精简验收通过后，把当前窗口的 8 条已完成 DEV 迁入归档，保持 ID/锚点可追溯。
- 改动：新增 `archive/05-ui-modernization-and-refactor-2026-12-01.md`，原样迁入 8 条 DEV（归档轮转、滚动绑定、大文件提取、视觉样式、主题注册、Lifecycle、日志边界、细圆角滚动条）。
- 改动：`current.md` 只留本条；`INDEX.md` 归档表增至 48 条并同步当前表；`archive/README.md` 增加 05 分册；`check_docs.py` 登记 05 分册及计数；`STATUS.md` 更新事实截止、同步状态与下一条 ID。
- 验证：`python docs/tools/check_docs.py` OK；`check.bat` 通过（809 tests / 74%，无代码改动）。
- 风险/遗留：归档正文冻结；主题切换残留边框已定位原因，修复待用户确认（TODO-15）。

<a id="dev-20261201-07"></a>
#### DEV-20261201-07 | 修复主题切换残留底色并关闭素材授权

- 日期 / 提交：2026-12-01 / `6365888`（代码）+ 本条 docs 提交。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-15、OPEN-13。
- 目标：浅色↔深色互切后，设置页滚动容器在卡片间隙残留旧主题横条；同时关闭用户已确认的 DeepSeek 素材/名称授权事项。
- 改动：`ui/settings_window.py` 新增 `apply_scroll_frame_palette()`，换色回调在更新滚动条颜色时一并配置 `fg_color="transparent"`，触发 `CTkScrollableFrame` 刷新内部内容框与画布背景。
- 改动：`tests/test_settings_window.py` 新增 `ScrollFramePaletteTests`，锁定换色配置必须包含 `fg_color="transparent"`；`STATUS.md` 移除 TODO-15、关闭 OPEN-13。
- 验证：`check.bat` **810 tests / 74%**，ruff/mypy、`check_docs.py` 通过。
- 验证：真实 Tk 临时配置在 100%/150% 下深→万象白→深互切，滚动容器画布与内容框背景均等于新主题 `bg`；截图无残留横条，滚动位置可继续移动。
- 风险/遗留：未构建 exe；修复覆盖设置页（当前唯一 `CTkScrollableFrame` 使用点），日志窗口与主窗口路径未改。

<a id="dev-20261201-08"></a>
#### DEV-20261201-08 | 同步 24 个本地提交到远程

- 日期 / 提交：2026-12-01 / `d6b9b2e`（推送范围 `5d169c8..d6b9b2e`）+ 本条 docs 提交。
- 类型 / 状态 / 关联：chore / 已完成 / 用户推送请求。
- 目标：把归档轮转、主题换色修复、视觉精简与文档更新共 24 个本地提交同步到 `origin/ai-gijika`。
- 改动：仅 Git 推送与文档状态更新，无代码/资产变化。
- 验证：`git push` 成功，`5d169c8..d6b9b2e ai-gijika -> ai-gijika`；推送前 24 个提交 GPG 均为 `G`，作者/提交者仅 `Yaoyao <jiayinyao24@outlook.com>`。
- 验证：推送后 `origin/ai-gijika` 与本地 HEAD 一致；本条 docs 提交随后推送，最终远程与本地一致、工作区 clean。
- 风险/遗留：未打标签、未发布、未 bump，`APP_VERSION` 仍 4.0；TODO-01 发布 4.1 待用户确认。

<a id="dev-20261204-01"></a>
#### DEV-20261204-01 | 建立 new-ui 分支并登记 Material 改造 TODO

- 日期 / 提交：2026-12-04 / 未提交（待用户审阅）。
- 类型 / 状态 / 关联：docs / 已完成 / TODO-16…28、TODO-14、ADR-16（待新增）。
- 目标：按方案 B 建立 `new-ui` 分支，固化 Pillow 真阴影、按压高光、无 FAB、系统字体四项取舍，把 Material 改造拆成可执行 TODO，暂不写实现代码。
- 改动：自 `ai-gijika` `9015bf8` 新建 `new-ui`；`STATUS.md` 增加 TODO-16…28 与 §3.1 基线，更新交接摘要、TODO-14、下一条 DEV。
- 改动：`current.md` 追加本条；`INDEX.md` 当前条目增加导航行（3→4 条）。
- 验证：`check.bat` 通过（810 tests / 74%，ruff/mypy 无问题）；`python docs/tools/check_docs.py` 输出 `docs structure: OK`。
- 风险/遗留：TODO-16 阴影验证是 Gate，失败需降级表面色阶；`new-ui` 未推送；`UI Design/` 仍未跟踪。

<a id="dev-20261204-02"></a>
#### DEV-20261204-02 | 完成 Material 基础：令牌、海拔与阴影层

- 日期 / 提交：2026-12-04 / `4ab6806`、`0475378`、`6b528ab` + 本条 docs 提交。
- 类型 / 状态 / 关联：feat / 已完成 / TODO-16…20、ADR-16。
- 目标：在不新增主题、不改变窗口尺寸的前提下，落地 Material 方案 B 的基础层，为 TODO-21 之后的按钮、主窗口和设置页改造提供可复用组件。
- 改动：`ui/tokens.py` 新增 8/16/24/32 间距、4px 圆角、250ms 标准曲线和 E1/E2/E4/E8；`ui/motion.py` 新增 `cubic_bezier()`/`standard_decelerate()`。
- 改动：`theme.py` 新增 `theme_elevation_mode()`（万象白=shadow，其余=tonal）、`contrast_ratio()`、`readable_text_color()`；4 套主题色值不变。
- 改动：新增 `ui/elevation.py`：Pillow 双层阴影、DPI 缓存、`ShadowLayer` 和 `ElevatedSurface`；外层预留阴影边距，子控件放 `content`，避免父容器裁剪。新增 `tests/test_elevation.py`。
- 改动：新增 ADR-16，更新 `HB-02` 主题/窗口约束与 `HB-04` 组件目录；`STATUS.md` 关闭 TODO-16…20。
- 验证：`check.bat` 通过，**829 tests / 74%**；`python docs/tools/check_docs.py` 输出 `docs structure: OK`。
- 验证：TODO-16 在 100/125/150% 下渲染 E1/E2/E4/E8 与主窗口/设置页样稿，阴影对齐、无裁切；万象白深浅切换后阴影周围无残留。截图在 `.zcode/smoke/new_ui_material/`（未跟踪）。
- 风险/遗留：尚未接入现有窗口（TODO-22/23）；深色/毛玻璃主题只走表面色阶；E4 悬停需要预留更大边距，接入主题卡时需统一 reserve；未构建 exe。

<a id="dev-20261204-03"></a>
#### DEV-20261204-03 | 接入 Material 主窗口、设置页与按钮交互

- 日期 / 提交：2026-12-04 / `28464a6`、`dc10b9a`、`a1375bd`、`1b212aa` + 本条 docs 提交。
- 类型 / 状态 / 关联：feat / 已完成 / TODO-21…26。
- 目标：在不新增主题、不改变窗口尺寸与业务行为的前提下，把 Material 海拔、4px 圆角、按钮按压高光/焦点环和 250ms 标准曲线接入现有主窗口、设置页、对话框与托盘。
- 改动：`ui/buttons.py` 统一 8 个按钮角色为 4px、contained/outlined/text 语义；新增按压混白 14% 和 2px 焦点环；`ctk_adapter.py` 新增 `CtkButtonPressAdapter` 与 `clear_geometry_manager_call()`。
- 改动：主窗口标题栏/工具栏 56px，状态卡和日志卡改用 `ElevatedSurface`；搜索框 2px 描边 + 浅色外环；设置页 section 海拔 1、主题卡 4px 且 hover E4 紧凑阴影、路径行 outlined、footer/按钮统一角色。
- 改动：关闭对话框改 24px 内边距、20px 标题、40px 按钮；托盘菜单圆角 4px。设置窗口补 `_present()`，避免 150% 下 CTkToplevel 停留在 withdrawn。
- 改动：修复隐藏控件在 DPI 缩放后重新 grid 的问题（角色立绘面板、日志滚动条），清理 CTk 记录的 grid 参数。
- 改动：Snackbar 评估结论为不新增——更新结果由内联状态标签承载，路径保存和主题切换已有即时视觉反馈，没有可撤销动作。
- 验证：`check.bat` 通过，**837 tests / 73%**；`python docs/tools/check_docs.py` 输出 `docs structure: OK`。
- 验证：主窗口/设置页在 100/125/150%、万象白/克己橙、深浅互切截图无残影；主题卡 hover、搜索聚焦、托盘键盘选择、关闭对话框冒烟通过。截图在 `.zcode/smoke/new_ui_actual/`（未跟踪）。
- 风险/遗留：主题卡受 600px 设置页宽度限制，E4 阴影用 `shadow_scale=0.45` 紧凑渲染；深色/毛玻璃主题仍只走表面色阶；焦点环在聚焦期间换主题会回落到角色描边；未构建 exe。

<a id="dev-20261204-04"></a>
#### DEV-20261204-04 | 完成 Material 验证矩阵与验收 exe

- 日期 / 提交：2026-12-04 / `5497a2e` + 本条 docs 提交。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-27、TODO-14、ADR-16。
- 目标：修复主题卡紧凑 E4 与深色/毛玻璃主题没有海拔反馈两项遗留，再完成 4 主题 × 毛玻璃 × 三档 DPI 的验证矩阵，并产出可手工验收的 `new-ui` exe。
- 改动：`ui/elevation.py` 新增 `COMPACT_SHADOW_PASSES`：E4 保留原 alpha，只把偏移/模糊压到 4/10 与 3/6，单边 margin 仍为 16px（150% 为 23px）；不再用 `shadow_scale=0.45` 把整层阴影等比变淡。
- 改动：新增 `TONAL_ELEVATION_RATIO` 与 `tonal_surface_color()`（E1 0%、E2 3%、E4 5%、E8 9%，深色向白、浅色向黑混合）；`ElevatedSurface.set_elevation()` 在 tonal 模式重算表面色；主题卡动画改走 `set_fill_color()`，深色/毛玻璃 hover 现在同时有色阶和 E4 海拔。
- 改动：`ui/settings_window.py` 主题卡改用 `compact_shadow=True`，几何不变；`tests/test_elevation.py`、`tests/test_theme_cards.py` 增加 compact/tonal 与 surface 填色断言。
- 验证：`ruff format --check`、`ruff check`、`mypy` 通过；`coverage run -m unittest discover -s tests -q` **845 tests / 73%**，高于 65% 门禁。
- 验证：TODO-27 矩阵 24 个场景（4 主题 × 毛玻璃开/关 × 100/125/150%）全部产出，共 96 张截图，无失败；`dagong_white` 毛玻璃开关按能力回落为关闭。截图在 `.zcode/smoke/todo27/`（未跟踪），总览为 `contact_sheet.png`。
- 验证：交互冒烟通过——万象白→克己橙换色后两窗口 `bg` 均为 `#12100e`；搜索 `needle` 得到 `1/1` 且导航可见；日志滚动到底 `yview=[0.846, 1.0]`；托盘菜单 6 项、键盘选中 `window`；关闭对话框可显示并由取消回调关闭。
- 验证：构建 `Luker-Launcher-new-ui.exe`（24,825,220 bytes，SHA256 `CAB40CE0…986019`，文件版本 4.0.0.0）；隔离临时目录启动 6 秒保持运行，`launcher.log` 记录 v4.0 与 Per-Monitor DPI，终止后无残留进程。
- 风险/遗留：exe 仍按 `APP_VERSION=4.0` 构建，未 bump、未签名、未发布；`Luker-Launcher-new-ui.exe` 被 `.gitignore` 的 `*.exe` 忽略，只作本地验收。TODO-28 的最终文档/交付与是否入库 `UI Design/` 仍待用户确认。

<a id="dev-20261204-05"></a>
#### DEV-20261204-05 | 登记业务与 UI 审查 TODO

- 日期 / 提交：2026-12-04 / 未提交。
- 类型 / 状态 / 关联：docs / 已完成 / TODO-29…34。
- 目标：将只读审查中确认的问题和用户确认的验收范围纳入当前行动队列。
- 改动：`STATUS.md` 登记更新失败恢复、按钮焦点环、截图人工验收、减弱动效现状验证、重复样式登记及重复状态清理；保留 TODO-28，不将未确认的维护整理列入队列。
- 验证：`python docs/tools/check_docs.py`；本次仅文档变更，未运行代码测试。
- 风险/遗留：减弱动效仅验证现状，结论后再决定是否实现；截图人工验收发现问题时另列修复任务。

<a id="dev-20261205-01"></a>
#### DEV-20261205-01 | 修复更新失败恢复与按钮焦点换色

- 日期 / 提交：2026-12-05 / 未提交。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-29、TODO-30。
- 目标：避免更新前置失败误触回滚和依赖重装，避免按钮换主题后丢失焦点环或失焦恢复旧色。
- 改动：`services/version.py` 按失败阶段回滚，区分代码与依赖恢复结果；`UpdateCoordinator` 在任一必要恢复失败时禁止自动重启。
- 改动：按钮角色换色及状态配色共用 `apply_button_style()`；聚焦时保留焦点环，失焦恢复最新描边。HB-02/04 更新对应契约。
- 验证：更新恢复、按钮焦点与相关窗口回归测试通过；`check.bat` **852 tests / 73%**；`python docs/tools/check_docs.py` 通过。
- 风险/遗留：使用模拟 Git/npm 与假控件验证，未执行真实 Luker 更新或实机焦点验收；TODO-31…34 不变。

<a id="dev-20261205-02"></a>
#### DEV-20261205-02 | 完成代表场景视觉验收并忽略本地设计稿

- 日期 / 提交：2026-12-05 / 随本批提交。
- 类型 / 状态 / 关联：docs / 已完成 / TODO-31、TODO-28（仅设计稿归属）。
- 目标：逐张确认截图观感，区分实机与模拟 DPI；设计稿不入库。
- 改动：`.gitignore` 忽略 `UI Design/`，截图留在本地 `.zcode/smoke/todo31/`。
- 验证：用户逐张确认五张截图通过：实机 100% 万象白搜索聚焦及主题卡悬停、无忧蓝主题卡 tonal 悬停；模拟 125% 无忧蓝毛玻璃日志与立绘、模拟 150% 精分紫设置页底部。未发现需单列的视觉修复。
- 风险/遗留：这是对代表场景的目视验收，不替代真实 125%/150% 或跨屏发布冒烟；TODO-28 其余交付事项保持待开始。

<a id="dev-20261205-03"></a>
#### DEV-20261205-03 | 清理按钮重复登记与路径重启重复重置

- 日期 / 提交：2026-12-05 / 随本批提交。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-33、TODO-34。
- 目标：去掉已确认的重复调用，不改变设置页换色或进程切换行为。
- 改动：检查更新和更新按钮各登记一次；路径重启沿用 `restart()` 入口的一次就绪重置，保留停止失败中止、管理器接管和退出保护。
- 验证：定向测试 23 项通过；`check.bat` 853 tests / 74%；文档结构检查通过。
- 风险/遗留：进程切换由假管理器验证，未重启真实 Luker；TODO-32 仍待实测。

<a id="dev-20261205-04"></a>
#### DEV-20261205-04 | 验证 Windows 减弱动效下的实际表现

- 日期 / 提交：2026-12-05 / 随本批提交。
- 类型 / 状态 / 关联：docs / 已完成 / TODO-32。
- 目标：实测系统动画开关会不会停掉现有 Tk/CTk 界面动效；本轮只验证，不实现适配。
- 复现：Windows build 26300；在「辅助功能 → 视觉效果」手动开、关「动画效果」，两次均新开临时配置的无忧蓝毛玻璃日志窗。依次检查运行三态、精分紫主题卡悬停、沉浸应用模式开关、切到精分紫；本地 `.zcode/smoke/todo32/probe.py on|off` 用 `SPI_GETCLIENTAREAANIMATION` 读回偏好并采样控件属性，证据为 `on.json` / `off.json`。
- 结果：关闭时仍采到整窗淡入的中间 alpha、运行点与 logo 的中间颜色、主题渐变中间色、悬停中间帧、开关滑块中间位置。三态文字仍可区分，开关逻辑值与悬停 E4 立即生效。未测试系统管理的窗口动画、托盘的独立动效或其他 Windows 版本。
- 遗留：是否跟随系统偏好另行决定；若实施，装饰动效可直接到终态，仍应保留运行三态、焦点、悬停层级、开关结果及加载/错误反馈。

<a id="dev-20261205-05"></a>
#### DEV-20261205-05 | 完成 Material 界面分支交付收尾

- 日期 / 提交：2026-12-05 / 随本批提交。
- 类型 / 状态 / 关联：docs / 已完成 / TODO-28。
- 目标：收齐验收记录，将 `new-ui` 的签名提交快进合入 `ai-gijika`，以 `origin/ai-gijika` 为交付目标。
- 改动：关闭 TODO-28，更新 STATUS 和 INDEX。设计稿、截图与验收 exe 仅保留在本地；本批不改代码或手册。
- 验证：`check.bat` 通过（853 tests / 74%）；`python docs/tools/check_docs.py` 与 `git diff --check` 通过。截图矩阵、人工验收和动效验证分别见 DEV-20261204-04、DEV-20261205-02、DEV-20261205-04。
- 风险/遗留：现有验收 exe 先于本批构建，不代表最终提交；本次不 bump、不重新构建、不打标签、不发布。TODO-01 仍需确认，模拟 DPI 不替代真实高 DPI 与跨屏发布冒烟。

<!-- ===== 新开发日志追加点：请在本行之后追加下一条 DEV 记录（复制 README.md 模板） ===== -->
