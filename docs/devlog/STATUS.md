# 当前状态与行动队列

> 事实截止：2026-12-07。本文件只记录当前事实与活跃 OPEN/TODO；稳定知识查 [`handbook/`](../handbook/README.md)，完成记录查 [`INDEX.md`](INDEX.md)。

## 1. 当前事实

- **分支**：当前 `ai-gijika`；`ui-select` 与 `new-ui` 均已删除。本次非强制推送后，本地 HEAD 与 `origin/ai-gijika` 同步。
- **质量**：869 tests / 74% / `ruff`+`mypy` 门禁通过；`APP_VERSION = 4.0`。
- **最近完成**：移除已合并的 `ui-select` 并将 `ai-gijika` 同步到远程；文档台账已收敛。证据见 [`DEV-20261207-01`](current.md#dev-20261207-01)、[`DEV-20261206-21`](current.md#dev-20261206-21)。
- **当前阻塞**：TODO-01 发布 4.1 与 TODO-14 系统明暗跟随仍需用户确认；卡图仅做 100% 截图，真实 125%/150% 复核留待发布验收。卡图最终规格见 `DEV-20261206-16`…`DEV-20261206-19`。
- **产品边界**：不恢复旧立绘/配色、旧主题或色块预览；GCL、悬停放大、座右铭、日志窗口缩放见 ADR-08/10/11/09。日志立绘当前不启用，资产与渲染代码保留。
- **工作区**：`UI Design/` 由 `.gitignore` 忽略；`launcher_config.json` 不得用于测试。验收 exe 仅保留在本地，不作为发布产物。
- **下一条日志**：`DEV-20261207-02`。ID 分配规则见 [`README.md`](README.md)。

## 2. 活跃 OPEN

| ID | 事项 | 影响 | 建议 | 处置 |
|---|---|---|---|---|
| OPEN-01 | `APP_VERSION` 仍 4.0 | 发布阻塞 | bump 4.1 + 构建验证；先问用户 | tracked as TODO-01 |
| OPEN-09 | 两个主 UI 文件仍较大 | 维护性 | 首轮提取完成；后续修改对应区域时按需继续 | 已接受 |

## 3. 行动队列

| ID | 关联 | 优先级 | 任务与验收 | 依赖 | 状态 |
|---|---|---|---|---|---|
| TODO-01 | OPEN-01 | P1 | 发布 4.1：bump + 构建 + 100/125/150% 主题/立绘/日志/设置正常 | 用户确认 | 待确认 |
| TODO-14 | — | P3 | 系统明暗跟随按需评估；Pillow 真阴影已由 Material 改造承接 | 产品确认 | 部分承接 |

已完成 TODO 统一查 [`archive/08` 的证据表](archive/08-ui-select-and-packaging-2026-12-06.md#completed-todos)，不在此重复维护。

## 4. 发布检查

1. 用户确认发布与目标版本；同步 `config.APP_VERSION` 和 `version_info.txt`。
2. `check.bat`、`build.bat` 通过，检查 `_MEIPASS` 资源。
3. 按 [`06-testing.md`](../handbook/06-testing.md) 做 100/125/150% 和双屏冒烟；真实更新只用一次性副本。
4. 打标签/发布前再次确认；默认不推送。

## 5. 历史入口与勘误

历史 DEV、版本和已完成事项从 [`INDEX.md`](INDEX.md) 定位；旧日志可能包含当时的路径、规则或状态，不能覆盖当前事实。历史 `§N` 映射见 [`../README.md#legacy-numbering`](../README.md#legacy-numbering)。

发现冻结正文错误时，在此追加“日期 / DEV 或文件 / 更正”，不修改冻结正文。

[文档地图](../README.md) · [日志规范](README.md) · [当前日志](current.md) · [条目索引](INDEX.md)
