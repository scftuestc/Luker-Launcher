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

<!-- ===== 新开发日志追加点：请在本行之后追加下一条 DEV 记录（复制 README.md 模板） ===== -->
