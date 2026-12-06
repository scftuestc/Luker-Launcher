# 当前开发日志（未归档）

<a id="devlog-current"></a>

> **文档类型**：只追加开发日志（当前窗口，日常写入目标）
> **唯一写入点**：本文件末尾的追加点
> **写作规范**：[`README.md`](README.md)（ID、词表、模板、轮转）
> **条目索引**：[`INDEX.md`](INDEX.md)
> **历史归档**：[`archive/README.md`](archive/README.md)
> **事实截止**：2026-12-06
>
> 本文件只保留尚未归档的 `DEV` 条目；已归档条目见 [`INDEX.md`](INDEX.md)，2026-11-14 的 12 条在 `archive/03`，2026-11-15–29 的 5 条在 `archive/04`，2026-11-30–12-01 的 8 条在 `archive/05`，2026-12-01–12-04 的 8 条在 `archive/06`，2026-12-05 的 5 条在 `archive/07`，2026-12-06 的 10 条在 `archive/08`。
> 历史 `§N` 对照见 [`../README.md#legacy-numbering`](../README.md#legacy-numbering)。

---

> 下一条日志 ID 从 [`STATUS.md`](STATUS.md) 领取；追加后更新交接摘要和 [`INDEX.md`](INDEX.md)。
>
> **追加点（本行之后）**：

<a id="dev-20261206-11"></a>
#### DEV-20261206-11 | 归档 12-06 DEV 与已完成 TODO

- 日期 / 提交：2026-12-06 / 随本次 docs 提交（`ui-select`）。
- 类型 / 状态 / 关联：docs / 已完成 / 文档轮转。
- 目标：把当前窗口的 10 条已完成 DEV 与已完成 TODO 证据移出日常台账，只保留活跃事项和当前事实。
- 改动：新增 `archive/08-ui-select-and-packaging-2026-12-06.md`，原样迁入 `DEV-20261206-01`…`DEV-20261206-10` 共 10 条；分册追加“已完成 TODO 证据”台账，覆盖 TODO-02…13、15…38；`current.md` 只保留本条。
- 改动：`INDEX.md` 归档表 61→71 条、当前表 10→1 条；`archive/README.md` 与 `check_docs.py` 登记 08 分册及 10 条计数；`STATUS.md` 的已完成 TODO 长行改为指向新分册。
- 验证：`python docs/tools/check_docs.py` 输出 `docs structure: OK`；`check.bat` 通过（868 tests / 74%）。
- 风险/遗留：归档正文冻结；TODO-01 与 TODO-14 仍活跃。未改代码、配置、手册、版本或发布状态。

<a id="dev-20261206-12"></a>
#### DEV-20261206-12 | 更换克己橙主题卡图并修正卡图渐隐

- 日期 / 提交：2026-12-06 / 随本次 feat 提交（`ui-select`）。
- 类型 / 状态 / 关联：feat / 已完成 / 用户直接需求。
- 目标：用 `AI-gijika/Claude/20.png` 替换克己橙主题卡图；确认万象白与哈基紫的边缘过渡是否一致。
- 改动：源图 3840×3840 RGBA 以 LANCZOS 缩放为 1024×1024，四边 5% 线性 alpha 渐隐后写入 `assets/claude/card.png`；人物构图和配色未改。
- 修正：检查发现先前生成的 `gpt`、`gemini` 与新克己橙卡图掩码只形成约 1% 近硬边；已改为真正的 5% 线性掩码并重新生成这三张，`deepseek` 原卡图已符合规格，保持不变。
- 测试：新增外圈 2.5% 不得出现全不透明像素的防退化断言；四主题卡图仍为 1024×1024 RGBA、边缘 alpha=0。
- 验证：真实 Tk 设置页截图确认克己橙新卡图正常显示，万象白/哈基紫边缘为透明渐隐，无棋盘格或裁切。
- 验证：`check.bat` 通过（**869 tests / 74%**），`python docs/tools/check_docs.py` 通过。
- 风险/遗留：只做 100% 设置页截图，未做真实 125%/150% 跨屏复核；未 bump、未构建、未推送。

<!-- ===== 新开发日志追加点：请在本行之后追加下一条 DEV 记录（复制 README.md 模板） ===== -->
