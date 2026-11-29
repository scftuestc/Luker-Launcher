# 当前开发日志（未归档）

<a id="devlog-current"></a>

> **文档类型**：只追加开发日志（当前窗口，日常写入目标）
> **唯一写入点**：本文件末尾的追加点
> **写作规范**：[`README.md`](README.md)（ID、词表、模板、轮转）
> **条目索引**：[`INDEX.md`](INDEX.md)
> **历史归档**：[`archive/README.md`](archive/README.md)
> **事实截止**：2026-11-29
>
> 本文件只保留尚未归档的 `DEV` 条目；已归档条目见 [`INDEX.md`](INDEX.md)，2026-11-14 的 12 条旧日志在 `archive/03`。
> 历史 `§N` 对照见 [`../README.md#legacy-numbering`](../README.md#legacy-numbering)。

---

<a id="dev-20261115-01"></a>
#### DEV-20261115-01 | 完成构建、真实更新与跨屏重排验收

| 字段 | 值 |
|---|---|
| 日期 | 2026-11-15 |
| 分支 | ai-gijika |
| 提交 | `24bc343`（代码）+ 本条 docs 提交 |
| 类型 | test / refactor / chore |
| 状态 | 已完成 |
| 关联 | TODO-02–06、OPEN-02/03/04/05/06、ADR-09、HB-04 |
| 证据等级 | [已验证] |

**目标/背景**

- 用户确认 TODO-02 已在真实 125%/150% 设备实测无问题，可验收。
- 继续完成 TODO-03 完整构建冒烟、TODO-04 真实 npm 更新、TODO-05 固定窗口最终决策、TODO-06 跨屏重排去重。

**改动**

- `ui/resizing.py`：`WindowResizer` 改为固定尺寸窗口专用；删除 `resizable` 参数、边缘拖拽/光标、`EDGE_GRAB_PIXELS` 及对应 8 项测试。
- `ui/dpi.py`：新增 `refit_window_to_monitor()`，统一显示器签名判断、缩放同步、`plan_window_placement(anchor="clamp")` 和 `geometry()`。
- `ui/settings_window.py`、`ui/log_window.py`：跨屏适配改用共享函数；日志窗口构造不再传 `resizable=False`。
- `tests/test_dpi.py` 新增 3 项重排测试；`tests/test_ui_resizing.py` 收敛为 11 项固定窗口测试；`tests/test_settings_window.py` 改测共享函数。
- 未改 `launcher_config.json`、用户真实 Luker、npm 参数、窗口尺寸策略。

**验证**

- `check.bat`：通过，**767 tests / 74%**；ruff format/check、mypy 通过。
- TODO-02：用户真实 125%/150% 设备实测无异常，验收通过。
- TODO-03：`build.bat` 退出 0，exe 21,080,494 字节；`pyi-archive_viewer` 确认 `icon.ico`、`card.png`、`character.png`；隔离目录 + 假 Luker 启动，`node server.js` 正常，日志无资源加载错误/traceback；验证后恢复原根 exe，构建件保留在 `.zcode/build/todo03/`。
- TODO-04：一次性合成 Luker 副本上执行真实 Git/npm（npm 11.19.0）：成功更新到 v2 并补装 `better_sqlite3.node`；目标 v3 的损坏 `package.json` 触发失败后回滚到 v1，依赖恢复且原生模块重新生成。用户主安装未触碰。
- TODO-05/06：定向 94 项测试通过；固定窗口最小/最大尺寸锁定、跨屏重排、设置窗口重排均覆盖。
- 代码提交 `24bc343`：GPG `G`，作者 `Yaoyao <jiayinyao24@outlook.com>`，无 AI 署名。

**决策/风险**

- TODO-05 按用户既有“固定日志窗口”决策执行：删除可缩放分支，不恢复拖拽缩放（ADR-09）。
- 完整 PyInstaller 构建仍不在自动门禁（OPEN-03 保持已接受）；本次为发布前手工验证。
- TODO-04 使用真实 git/npm 但非用户真实 Luker 安装；真实主安装更新仍需用户自行操作或另行授权。
- 本轮未推送远程、未打标签、未 bump、未发布。

**遗留/下一步**

- TODO-01：发布 4.1 仍需用户确认；确认后才 bump/build/tag。
- TODO-07/08/09 仍待开始。
- 下一条 `DEV-20261115-02`。

<a id="dev-20261129-01"></a>
#### DEV-20261129-01 | 主题精简为 4 套并放大主题卡片

| 字段 | 值 |
|---|---|
| 日期 | 2026-11-29 |
| 分支 | ai-gijika |
| 提交 | `4070e58`（代码）+ 本条 docs 提交 |
| 类型 | feat |
| 状态 | 已完成 |
| 关联 | 用户需求、HB-02、HB-04、HB-06、HB-07 |
| 证据等级 | [已验证] |

**目标/背景**

- 用户确认：删除森林、玫瑰两套主题；`summer/purple_night/mist_gray` 的内部 ID 和显示名全部改为克己橙/精分紫/打工白；删除主题的旧配置统一回落到精分紫；非图片主题不再显示色块；只放大设置页卡片立绘，不改日志窗口立绘。
- 新名称对应未来 AI 智能体素材；本次不新增素材或占位图。

**改动**

- `theme.py`：`PRESET_THEMES` 从 6 套减为 4 套（`keji_orange`、`jingfen_purple`、`dagong_white`、`deepseek`），颜色值不变；`DEFAULT_THEME='keji_orange'`；`BLUR_DISABLED_THEMES={'dagong_white'}`。
- `theme.py`：`LEGACY_THEME_ALIASES` 覆盖全部旧 ID；`deep_blue/summer→keji_orange`，`purple_night/forest_green/crimson/rose_pink→jingfen_purple`，`mist_gray/cloud_gray/warm_orange/bright_white→dagong_white`。
- `theme.py`：删除 `THEME_SWATCH_KEYS`、`theme_swatch_colors()` 及色块类型；卡片不再有非图片主题的色块预览。
- `ui/tokens.py`：新增 `THEME_CARD_COLUMNS=2`；卡片高度 168→248，预览区 106→200，立绘 100→200；移除 `SWATCH_HEIGHT`、`RADIUS_SWATCH`。
- `ui/settings_window.py`：主题卡改为 2 列 × 2 行；无 `card_image` 时留空；删除 `_build_theme_swatches()`。
- `ui/icons.py`：删除仅森林/玫瑰使用的 `tree`、`rose` 图标分支与类型。
- `README.md`、`docs/handbook/01/02/04/06/07`：同步主题名称、ID、迁移、测试数量与卡片尺寸。

**验证**

- `check.bat`：通过，**768 tests / 74%**；ruff format/check、mypy 通过。
- 定向测试 205 项通过；新增主题集合/名称/迁移/卡片令牌断言，删除色块测试。
- 临时配置打开真实设置窗口截图（`600×720`）：2×2 卡片，克己橙/精分紫/打工白/无忧蓝名称正确；DeepSeek 立绘 200×200，其余留空；选中边框、点击切换正常。
- PyInstaller：用户关闭占用的启动器后，`build.bat` 退出 0，根目录 exe 21,082,143 字节，SHA256 `7f6cc387ce94a4324a62b6de83136f6738d7e5a6632756b8d4014279ac539bc1`；此前同一代码在 `.zcode/build/theme-cards/` 也构建成功。
- `pyi-archive_viewer` 确认 `icon.ico`、`card.png`、`character.png` 已打包。
- 隔离目录 + 假 Luker 启动新 exe：进程存活，日志仅启动/DPI 信息，无资源加载错误或 traceback；主窗口按设计隐藏到托盘。
- 代码提交 `4070e58`：GPG `G`，作者 `Yaoyao <jiayinyao24@outlook.com>`，无 AI 署名。

**决策/风险**

- 内部 ID 使用拼音 slug（`keji_orange`/`jingfen_purple`/`dagong_white`），与显示名一一对应；旧 ID 全部走迁移。
- 删除主题统一回落精分紫；`rose_pink` 不再经过 `crimson` 二次映射。
- 200% DPI 下 200 逻辑像素立绘约 400 物理像素，现有 320×320 `card.png` 会轻微放大；100/125/150% 清晰。后续素材建议 1:1 且不小于 640×640。
- 根目录 exe 已用新构建替换；旧 exe 备份在 `.zcode/backup/theme-cards/`。
- 本轮未推送、未打标签、未 bump、未发布。

**遗留/下一步**

- 用户运行根目录新 exe 检查主题卡效果。
- TODO-01 发布 4.1 仍需用户确认；TODO-07/08/09 待开始。
- 下一条 `DEV-20261129-02`。

<a id="dev-20261129-02"></a>
#### DEV-20261129-02 | 更新 DeepSeek/Claude 立绘并适配克己橙配色

| 字段 | 值 |
|---|---|
| 日期 | 2026-11-29 |
| 分支 | ai-gijika |
| 提交 | `3d51bc5`（代码/资产）+ 本条 docs 提交 |
| 类型 | feat |
| 状态 | 已完成 |
| 关联 | 用户需求、HB-02、HB-04、HB-06 |
| 证据等级 | [已验证] |

**目标/背景**

- 用户提供 DeepSeek、Claude 各两张 3840×3840 立绘：`zt.png` 用于主题卡片，`rz.png` 用于日志窗口右侧立绘。
- DeepSeek 卡片/日志立绘替换；Claude 新增主题图片；克己橙主题颜色适配 Claude 的橙红/近黑/奶白。
- 用户确认：无原生透明版，由开发侧去背景；日志图裁 3:4；两套卡片图都加 5% 透明边缘淡出。

**改动**

- 资产预处理：DeepSeek `zt/rz`、Claude `zt` 为 RGB 棋盘格背景，按 HSV 背景键控去背并做 1px 边缘收缩/羽化；Claude `rz` 保留原 alpha。
- 卡片：1024×1024 RGBA，四边 5% 线性 alpha 淡出；日志：中心裁 3:4 后 1056×1408 RGBA，3% 圆角。
- 输出：覆盖 `assets/deepseek/card.png`、`assets/deepseek/character.png`；新增 `assets/claude/card.png`、`assets/claude/character.png`。
- `theme.py`：`keji_orange` 增加 `card_image`/`log_image`；配色改为 `bg #12100e`、`card #1b1714`、`card_hover #261f1b`、`border #4a2b21`、`text #fff4ea`、`text_dim #e2c6b4`、`text_muted #a88876`、`accent #f05020`、`on_accent #1a0a05`、`warning #fbbf24`。
- `launcher.spec`：加入 Claude 两张图片；`test_packaging.py`、`test_paths.py`、`test_theme.py`、`test_theme_assets.py` 同步。

**验证**

- `check.bat`：通过，**769 tests / 74%**；ruff format/check、mypy 通过。
- 素材测试：两套卡片 1024×1024、日志 1056×1408、RGBA；卡片四边 alpha 中点 ≤16、中心 >200；日志四角 ≤8、中心 >200。
- 临时配置截图（100%）：设置页两套卡片均显示新立绘，无棋盘格/灰底；日志窗口无忧蓝、克己橙均正常显示右侧立绘，左渐隐和圆角正常。
- CTk 缩放 125%/150% 截图：克己橙卡片、文字、边框无重叠/裁切；真实设备仍由用户验收。
- `build.bat` 退出 0，根目录 exe 24,789,391 字节，SHA256 `47f6e11c1637f8c949571a6b9cdd718c90223ede11c811ce2814ac6ea18ad327`。
- `pyi-archive_viewer` 确认 4 张 PNG 均已打包；隔离目录 + 假 Luker 以克己橙启动，进程存活，日志无资源加载错误或 traceback。
- 代码/资产提交 `3d51bc5`：GPG `G`，作者 `Yaoyao <jiayinyao24@outlook.com>`，无 AI 署名。

**决策/风险**

- 删除的棋盘格区域由 HSV 背景键控生成 alpha；原始素材仍保留在忽略的 `AI-gijika/`，未修改。
- 日志图中心裁 3:4 会裁掉左右各约 12.5%，以换取填满右侧面板；后续素材最好直接按 3:4 构图。
- 卡片/日志源图保留较高分辨率；200% DPI 下仍有足够像素，后续新素材建议不小于 1024×1024 / 1056×1408。
- 本轮未推送、未打标签、未 bump、未发布。

**遗留/下一步**

- 用户运行根目录新 exe 验收两套主题。
- TODO-01 发布 4.1 仍需用户确认；TODO-07/08/09 待开始。
- 下一条 `DEV-20261129-03`。

---

> 下一条日志 ID 从 [`STATUS.md`](STATUS.md) 领取；追加后更新交接摘要和 [`INDEX.md`](INDEX.md)。
>
> **追加点（本行之后）**：

<a id="dev-20261129-03"></a>
#### DEV-20261129-03 | 精简默认阅读链并去重文档体系

- 日期 / 提交：2026-11-29 / 随本次 docs 提交。
- 类型 / 状态 / 关联：docs / 已完成 / 文档结构 6.0。
- 目标：减少重复规则和无关历史对 Agent 上下文的占用，不牺牲历史追溯。
- 改动：`AGENTS.md` 改为按任务选读；`STATUS.md` 只保留当前事实、活跃 OPEN/TODO。
- 改动：压缩入口、架构、组件、测试和附录；版本坐标集中到 `INDEX.md`，易变状态只留 STATUS。
- 归档：DEV-20261114-02…13 原样迁入 `archive/03-docs-workflow-2026-11-14.md`，保留 12 个 ID/锚点，只适配相对链接。
- 校验器：支持归档三级/四级标题，归档总数由分册计数求和，下一条 DEV 只由 STATUS 登记。
- 验证：`python docs/tools/check_docs.py` OK；`check.bat` 769 tests / 74%，ruff/mypy 通过。
- 效果：AGENTS + STATUS + 最新 DEV 约 162 行，较原默认阅读约 960 行减少约 83%。
- 风险/遗留：无生产代码变化；默认阅读量下降依赖后续继续遵守按需阅读和简洁 DEV 规则。

---

> 下一条日志 ID 从 [`STATUS.md`](STATUS.md) 领取；追加后更新交接摘要和 [`INDEX.md`](INDEX.md)。
>
> **追加点（本行之后）**：

<a id="dev-20261129-04"></a>
#### DEV-20261129-04 | 同步 7 个本地提交到远程

- 日期 / 提交：2026-11-29 / `edcc72d`（推送范围 `dc89ef8..edcc72d`）+ 本条 docs 提交。
- 类型 / 状态 / 关联：chore / 已完成 / 用户验收通过后的推送请求。
- 目标：exe 本地验收通过后，把主题精简、立绘更新和文档优化共 7 个提交同步到 `origin/ai-gijika`。
- 改动：仅 Git 推送与文档状态更新，无代码/资产变化。
- 验证：`git push` 成功，`dc89ef8..edcc72d ai-gijika -> ai-gijika`；`git fetch` 后 `origin/ai-gijika...HEAD` 为 `0 0`，远程 HEAD 与本地一致；工作区 clean；7 个提交 GPG `G`，作者仅 `Yaoyao <jiayinyao24@outlook.com>`。
- 风险/遗留：未打标签、未发布、未 bump，`APP_VERSION` 仍 4.0；TODO-01 发布 4.1 待用户确认。

---

> 下一条日志 ID 从 [`STATUS.md`](STATUS.md) 领取；追加后更新交接摘要和 [`INDEX.md`](INDEX.md)。
>
> **追加点（本行之后）**：

<!-- ===== 新开发日志追加点：请在本行之后追加下一条 DEV 记录（复制 README.md 模板） ===== -->
