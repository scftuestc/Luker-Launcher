# 当前状态与行动队列

> 事实截止：2026-12-04。本文件是当前事实、OPEN、TODO 的唯一来源；稳定知识查 [`../handbook/`](../handbook/README.md)，历史查 [`INDEX.md`](INDEX.md)。

## 1. 交接摘要

- **分支**：`new-ui`（自 `ai-gijika` `9015bf8` 新建）；本地提交 `e497ec3`…`5b9c00b`、`28464a6`、`dc10b9a`、`a1375bd`、`1b212aa` 和本条 docs 提交，未推送。`UI Design/` 保持未跟踪。
- **质量**：837 tests / 73% / `check.bat` pass；`APP_VERSION = 4.0`。
- **最近完成**：TODO-21…26 完成。按钮按压高光/焦点环与 Material 角色、主窗口与设置页海拔外壳、主题卡 hover E4 紧凑阴影、对话框/托盘形态、100/125/150% 与深浅切换验证；Snackbar 评估后不新增。证据见 `DEV-20261204-03`。
- **当前阻塞**：TODO-01 发布 4.1 仍需用户确认，和 `new-ui` 改造分开处理；下一步 TODO-27 完整验证矩阵，尚未开始。
- **Material 基础**：8/16/24/32 间距、4px 圆角、250ms 标准曲线、E1/E2/E4/E8 已登记；浅色不透明主题用 Pillow 阴影，深色/毛玻璃主题用表面色阶；`ElevatedSurface` 外层预留阴影边距，子控件放 `content`。
- **Material 接入**：主窗口 app bar/工具栏/状态卡/日志卡、设置页 section/主题卡/路径框、关闭对话框与托盘菜单已切换；主题卡 hover 用 E4 紧凑阴影（`shadow_scale`）；按钮按下混白 14%，焦点环 2px。
- **视觉现代化**：TODO-10/11 已完成。四张深浅色静态样稿与最终实现均已验证；标题/状态栏轻量化、单层细边界表面、统一圆角与线性图标。`new-ui` 在此基础上改为 Material 海拔语言，窗口尺寸、4 套主题 ID/颜色与立绘不变。
- **主题与解耦**：TODO-12/13 已完成。主窗口、设置页和托盘共享样式注册并原地换色；Lifecycle 对话框由组合根注入，架构测试禁止 UI/Tk 反向依赖。
- **视觉精简**：日志/立绘容器移除多余圆角与日志外层描边；日志和设置页滑块为 6px 宽、3px 圆角的细条，最长 64 逻辑像素并保持真实拖动范围；主题换色 64ms，窗口淡入淡出不变；浅色主题显示名改为“万象白”，ID 与配置不变。
- **下一步**：TODO-27 做 4 主题 × 毛玻璃 × 三档 DPI 截图与完整冒烟；TODO-28 收尾文档；发布相关动作仍先问用户。
- **产品边界**：不恢复旧立绘/配色、旧主题或色块预览；GCL、悬停放大、座右铭、日志窗口缩放见 ADR-08/10/11/09；`new-ui` 不新增第 5 套主题、不新增 FAB。
- **文档优化**：默认阅读改为按需加载；2026-11-15–29 的 5 条日志已迁入 `archive/04`，2026-11-30–12-01 的 8 条已迁入 `archive/05`，详见 `DEV-20261129-03`、`DEV-20261201-06`。
- **下一条日志**：`DEV-20261204-04`。ID 分配规则见 [`README.md`](README.md)。

## 2. 活跃 OPEN

| ID | 事项 | 影响 | 建议 | 处置 |
|---|---|---|---|---|
| OPEN-01 | `APP_VERSION` 仍 4.0 | 发布阻塞 | bump 4.1 + 构建验证；先问用户 | tracked as TODO-01 |
| OPEN-03 | 完整 PyInstaller 构建不在门禁 | 打包资源风险 | 发布前 `build.bat` + 启动检查 | 已接受；2026-11-29 手工通过 |
| OPEN-09 | 两个主 UI 文件仍约 1200 行 | 维护性 | 首轮提取完成；后续修改对应区域时按需继续 | 已接受 |
| OPEN-11 | 托盘 `stop()` 极端失败路径 | 退出残留风险 | 记录日志；实机极端验证 | 已接受 |

## 3. 行动队列

| ID | 关联 | 优先级 | 任务与验收 | 依赖 | 状态 |
|---|---|---|---|---|---|
| TODO-01 | OPEN-01 | P1 | 发布 4.1：bump + 构建 + 100/125/150% 主题/立绘/日志/设置正常 | 用户确认 | 待确认 |
| TODO-14 | — | P3 | 系统明暗跟随按需评估；阴影目标已由 `new-ui` 的 Pillow 真阴影承接，不再限制为“伪阴影” | 产品确认 | 部分承接 |
| TODO-16 | new-ui / Phase 0 | P0 | 阴影可行性验证：临时 Tk 窗口渲染 E1/E2/E4/E8 双层阴影，覆盖 100/125/150% 与 `dagong_white` 背景；确认无裁切、残影、主题切换残留；产出主窗口/设置页静态样稿和 go/no-go。失败则降级表面色阶并回写 STATUS | 无 | 已完成 |
| TODO-17 | ADR-16 / HB-02 / HB-04 | P0 | 固化设计决策：新增 ADR-16（全局 Material 海拔；Pillow 真阴影仅浅色不透明主题；深色主题表面色阶；4 套主题不变；无 FAB；Snackbar 仅真实反馈；系统字体）；更新 HB-02 旧“无阴影”约束并标注取代；`check_docs.py` 通过 | TODO-16 | 已完成 |
| TODO-18 | tokens / motion | P0 | 基础令牌：新增 8/16/24/32 间距、4px 圆角、250ms 标准减速曲线、E1/E2/E4/E8 常量；保留旧 token 兼容；更新 `test_ui_tokens.py`、`test_ui_motion.py` | TODO-16 | 已完成 |
| TODO-19 | theme metadata | P0 | 主题海拔与语义色：新增 `theme_elevation_mode()`（浅色不透明=shadow，深色=tonal）；新增 `contrast_ratio()`/`readable_text_color()` 可读变体；4 套主题颜色不变；更新 `test_theme.py` | TODO-18 | 已完成 |
| TODO-20 | `ui/elevation.py` | P0 | 实现 Pillow 双层阴影、按逻辑尺寸×DPI 缓存、`ShadowLayer`/`ElevatedSurface` 跟随 `<Configure>`、换主题更新底色、shadow/tonal 显隐；新增 `test_elevation.py` 覆盖缓存键、尺寸、模式切换 | TODO-18、TODO-19 | 已完成 |
| TODO-21 | buttons / press | P0 | 按压高光近似：按下混白 14%、松开还原；8 个按钮角色统一 4px/Material 语义，保留 `make_button`/`button_colors` API；新增/更新测试 | TODO-18 | 已完成 |
| TODO-22 | log_window | P1 | 主窗口外壳：56px app bar、56px 工具栏、状态卡/日志卡海拔、搜索框 2px 聚焦边+浅色外环；主操作留在状态卡，不新增 FAB；窗口尺寸、三态、日志行为不变 | TODO-20、TODO-21 | 已完成 |
| TODO-23 | settings_window | P1 | 设置页：section 海拔 1（4px、16px 内边距、24px 间距）；主题卡 4px、hover E4 紧凑阴影；路径行 outlined field；开关/单选/更新区/footer 统一角色；切换无残影 | TODO-20、TODO-21 | 已完成 |
| TODO-24 | dialogs / tray | P2 | 对话框与托盘：关闭确认框 24px 内边距、4px 圆角、40px 按钮；托盘菜单圆角/分隔/选中态对齐；键盘焦点、Esc、方向键行为不变 | TODO-23 | 已完成 |
| TODO-25 | snackbar | P2 | Snackbar 评估：更新结果/路径保存/主题切换均由现有内联标签或即时视觉反馈承载，没有可撤销动作；结论：不新增 Snackbar | TODO-22 | 已完成 |
| TODO-26 | interaction polish | P1 | 交互收口：主题卡 hover E4 紧凑阴影、按钮按压高光/2px 焦点环、250ms 标准曲线；保留主题换色 64ms、窗口淡入 128ms；无残影、无布局位移 | TODO-22、TODO-23 | 已完成 |
| TODO-27 | test matrix | P1 | 验证矩阵：新增/更新单测；4 主题 × 毛玻璃开/关 × 100/125/150% 截图；主题切换、搜索、日志滚动、托盘、关闭对话框冒烟；`check.bat` 通过，覆盖率不低于 65% | TODO-22…26 | 待开始 |
| TODO-28 | docs / release | P1 | 文档与交付：追加 DEV、更新 STATUS/INDEX、必要时更新 HB；`check_docs.py`；未确认不 bump/build/tag；`UI Design/` 是否入库单独确认 | TODO-27 | 待开始 |

已完成 TODO-02～06 的证据在 [`DEV-20261115-01`](archive/04-theme-art-acceptance-2026-11-29.md#dev-20261115-01)，TODO-07/08 在 [`DEV-20261130-02`](archive/05-ui-modernization-and-refactor-2026-12-01.md#dev-20261130-02)，TODO-09 在 [`DEV-20261130-03`](archive/05-ui-modernization-and-refactor-2026-12-01.md#dev-20261130-03)，TODO-16…20 在 [`DEV-20261204-02`](current.md#dev-20261204-02)，TODO-21…26 在 [`DEV-20261204-03`](current.md#dev-20261204-03)，不在此重复排队。

### 3.1 new-ui 改造基线（方案 B）

- 分支 `new-ui`，自 `ai-gijika` `9015bf8`；只改全局结构，不加第 5 套主题。
- 阴影：Pillow 双层真阴影，仅浅色不透明主题（`dagong_white`）；深色主题用表面色阶。
- 按钮：按压高光近似，不做真涟漪、不做 0.98 缩放。
- FAB/Snackbar：不新增 FAB；Snackbar 仅在存在真实反馈点时接入。
- 字体：微软雅黑 UI/Segoe UI，不打包 Roboto。
- 不变：窗口尺寸、UI 行为、配置格式、npm 参数、4 套主题 ID/颜色、立绘。
- 验收门：TODO-16 阴影验证通过后才进入 TODO-20；失败则降级为表面色阶并回写 STATUS。

## 4. 发布检查

1. 用户确认发布与目标版本；同步 `config.APP_VERSION` 和 `version_info.txt`。
2. `check.bat`、`build.bat` 通过，检查 `_MEIPASS` 资源。
3. 按 [`06-testing.md`](../handbook/06-testing.md) 做 100/125/150% 和双屏冒烟；真实更新只用一次性副本。
4. 打标签/发布前再次确认；默认不推送。

## 5. 历史入口与勘误

- 已关闭事项、提交和版本历史从 [`INDEX.md`](INDEX.md) 定位，不在当前状态复制。
- 2026-12-04 / new-ui / 自 `ai-gijika` `9015bf8` 新建分支，登记 TODO-16…28；方案 B 基线见 §3.1。
- 2026-12-04 / TODO-16…20 / 已完成：阴影验证、Material 令牌、主题海拔/可读色、Pillow 阴影层与 ADR-16/HB 更新；证据见 `DEV-20261204-02`。
- 2026-12-04 / TODO-21…26 / 已完成：按钮按压高光/焦点环、主窗口与设置页海拔、主题卡 hover E4、对话框/托盘、Snackbar 评估不新增；证据见 `DEV-20261204-03`。
- 2026-12-04 / TODO-14 / 部分承接：阴影目标改为 `new-ui` 的 Pillow 真阴影；系统明暗跟随仍待产品确认。
- 文档结构 6.0：默认按需阅读；2026-11-14 的 12 条旧日志已迁入 `archive/03`，正文与锚点保留。
- 2026-11-30 / 文档轮转 / `DEV-20261115-01…DEV-20261129-04` 已迁入 `archive/04`，正文冻结；只按迁移后目录调整相对链接。
- 2026-12-01 / 文档轮转 / `DEV-20261130-01…DEV-20261201-05` 已迁入 `archive/05`，正文冻结；当前窗口只留 `DEV-20261201-06`。
- 2026-12-01 / 主题切换残留边框 / 已定位：设置页 `CTkScrollableFrame` 内部画布的 `bg` 只在 `fg_color` 变更时刷新；换色回调只更新滚动条颜色，浅/深互切后卡片间隙露出旧主题横条。修复方案待用户确认（TODO-15）。
- 2026-12-01 / TODO-15 / 已完成：设置页换色回调补充 `fg_color="transparent"`，刷新滚动容器内部内容框与画布背景；100%/150% 深浅互切截图无残留横条。证据见 `DEV-20261201-07`。
- 2026-12-01 / OPEN-13 / 已关闭：用户确认 DeepSeek 素材与名称授权，无待办。
- 2026-12-01 / 同步 / `5d169c8..d6b9b2e` 的 24 个提交已推送；随后的 docs 提交同步推送，远程与本地一致。证据见 `DEV-20261201-08`。
- 2026-11-30 / OPEN-07/08/12 / 已关闭：07/08 由 `DEV-20261130-02` 解决，12 属产品取舍、无待办。
- 2026-12-01 / TODO-12/13 / 已完成：共享样式注册与设置页/托盘原地换色；Lifecycle UI 依赖收口。证据见 `DEV-20261201-02`、`DEV-20261201-03`。
- 2026-12-01 / TODO-10/11 / 已完成：四张深浅色样稿、视觉样式收敛、100/125/150% 临时配置截图与交互冒烟；证据见 `DEV-20261201-01`。
- 2026-11-30 / TODO-09 / 首轮小步提取完成（`DEV-20261130-03`）；两个窗口类未拆，OPEN-09 保留按需。
- 历史 `§N` 映射见 [`../README.md#legacy-numbering`](../README.md#legacy-numbering)。
- 发现历史错误时在此追加一行“日期 / DEV 或文件 / 更正”，不修改冻结正文。

[文档地图](../README.md) · [日志规范](README.md) · [当前日志](current.md) · [条目索引](INDEX.md)
