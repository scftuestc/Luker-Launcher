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

<a id="dev-20261206-20"></a>
#### DEV-20261206-20 | 归档 12-06 卡图日志并合并 ui-select 到 ai-gijika

- 日期 / 提交：2026-12-06 / 随本次 docs 提交并快进合并（`ui-select` → `ai-gijika`）。
- 类型 / 状态 / 关联：docs / 已完成 / 文档轮转、分支收口。
- 目标：把已完成的 12-06 主题卡图迭代记录移出当前窗口，并将 `ui-select` 安全并入 `ai-gijika`。
- 改动：新增 `archive/09-theme-card-art-2026-12-06.md`，原样迁入 `DEV-20261206-11`…`DEV-20261206-19` 共 9 条；`current.md` 只保留本条。
- 改动：`INDEX.md` 归档表 71→80 条、当前表 9→1 条；`archive/README.md` 与 `check_docs.py` 登记 09 分册及 9 条计数。
- 合并：`ai-gijika` 是 `ui-select` 的祖先，使用 `git merge --ff-only` 快进（14 个提交：13 个分支提交 + 本条 docs 提交），无冲突、无额外合并提交；`ui-select` 分支保留在同一提交。
- 验证：`python docs/tools/check_docs.py` 输出 `docs structure: OK`；`check.bat` 通过（869 tests / 74%）。
- 风险/遗留：`ai-gijika` 本地领先 `origin/ai-gijika` 18 个提交，按约束未推送；TODO-01 发布与 TODO-14 系统明暗跟随仍待确认。

<!-- ===== 新开发日志追加点：请在本行之后追加下一条 DEV 记录（复制 README.md 模板） ===== -->
