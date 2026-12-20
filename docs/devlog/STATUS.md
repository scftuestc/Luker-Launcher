# 当前状态与行动队列

> 事实截止：2026-12-20。本文件只记录当前事实与活跃 OPEN/TODO；稳定知识查 [手册](../handbook/README.md)，完成记录查 [索引](INDEX.md)。

## 1. 当前事实

- **分支**：当前 `ai-gijika`，从 v5.0 基线 `98628b6` 开发，未推送。`main` 保持该发布提交。
- **质量**：1003 tests / 79% / `ruff`+`mypy` 门禁通过；`APP_VERSION = 5.0`。
- **最近完成**：更正历史提交范围并登记冻结归档勘误。证据见 [`DEV-20261220-35`](current.md#dev-20261220-35)。
- **待确认**：TODO-14 系统明暗跟随；v5.0 仅完成 100% 截图复核，125%/150% 实机验收留待发布后补做。
- **产品边界**：不恢复旧立绘/配色、旧主题或色块预览；GCL、悬停放大、座右铭、日志窗口缩放见 ADR-08/10/11/09。日志立绘当前不启用，资产与渲染代码保留。
- **工作区**：`UI Design/` 由 `.gitignore` 忽略；`launcher_config.json` 不得用于测试。验收 exe 仅保留在本地，不作为发布产物。
- **下一条日志**：`DEV-20261220-36`。ID 分配规则见 [`README.md`](README.md)。

## 2. 活跃 OPEN

| ID | 事项 | 影响 | 建议 | 处置 |
|---|---|---|---|---|
| OPEN-09 | 两个主 UI 文件仍较大 | 维护性 | 首轮提取完成；后续修改对应区域时按需继续 | 已接受 |

OPEN-01 随 v5.0 发布关闭；证据见 [`DEV-20261207-02`](archive/10-v5-release-2026-12-07.md#dev-20261207-02)。

## 3. 行动队列

| ID | 关联 | 优先级 | 任务与验收 | 依赖 | 状态 |
|---|---|---|---|---|---|
| TODO-14 | — | P3 | 系统明暗跟随按需评估；Pillow 真阴影已由 Material 改造承接 | 产品确认 | 部分承接 |

TODO-51 已完成，见 [Git 查询与分支保护](current.md#dev-20261220-30)、[更新计划与快速测试](current.md#dev-20261220-31)。

TODO-50 已完成，见 [共享测试工具](current.md#dev-20261220-25)、[版本服务](current.md#dev-20261220-26)、[更新协调器](current.md#dev-20261220-27)、[日志与托盘](current.md#dev-20261220-28)、[设置窗口](current.md#dev-20261220-29)。

TODO-49 已完成，见 [断言](current.md#dev-20261220-21)、[架构检查](current.md#dev-20261220-22)、[日志分类](current.md#dev-20261220-23)、[PWA 配置文件](current.md#dev-20261220-24)。

TODO-48 已完成，见 [ESM 启停](current.md#dev-20261220-18)、[双环境地址兼容](current.md#dev-20261220-20)。

TODO-47 已完成，见 [仓库环境隔离](current.md#dev-20261220-14)、[就绪探测](current.md#dev-20261220-16)、[重启项目复核](current.md#dev-20261220-17)。

TODO-46 已完成，见 [配置隔离](current.md#dev-20261220-11)、[项目环境隔离](current.md#dev-20261220-12)、[完整检查](current.md#dev-20261220-13)。

TODO-45 已完成，见 [项目与更新边界](archive/12-runtime-version-project-2026-12-20.md#dev-20261220-07)、[启动检查](archive/12-runtime-version-project-2026-12-20.md#dev-20261220-08)、[运行会话与浏览器](archive/12-runtime-version-project-2026-12-20.md#dev-20261220-09)、[探测与访问地址](archive/12-runtime-version-project-2026-12-20.md#dev-20261220-10)。

TODO-44 已完成，见 [重复逻辑](archive/12-runtime-version-project-2026-12-20.md#dev-20261220-04)、[版本模块](archive/12-runtime-version-project-2026-12-20.md#dev-20261220-05)、[Git 查询](archive/12-runtime-version-project-2026-12-20.md#dev-20261220-06)。

TODO-43 已完成，见 [运行会话](archive/12-runtime-version-project-2026-12-20.md#dev-20261220-01)、[浏览器联动](archive/12-runtime-version-project-2026-12-20.md#dev-20261220-02)、[更新后就绪确认](archive/12-runtime-version-project-2026-12-20.md#dev-20261220-03)。

TODO-42 已完成，见 [单次重放](archive/11-update-process-log-2026-12-19.md#dev-20261219-10)、[隐藏期间的容量控制](archive/11-update-process-log-2026-12-19.md#dev-20261219-11)、[分页和搜索定位](archive/11-update-process-log-2026-12-19.md#dev-20261219-12)。

TODO-41 已完成，见 [渠道准入](archive/11-update-process-log-2026-12-19.md#dev-20261219-07)、[版本标签](archive/11-update-process-log-2026-12-19.md#dev-20261219-08)、[分支快进](archive/11-update-process-log-2026-12-19.md#dev-20261219-09)。

TODO-40 已完成，见 [进程树回收](archive/11-update-process-log-2026-12-19.md#dev-20261219-04)、[正常停服](archive/11-update-process-log-2026-12-19.md#dev-20261219-05)、[重启与退出](archive/11-update-process-log-2026-12-19.md#dev-20261219-06)。

TODO-39 已完成，见 [回滚保护](archive/11-update-process-log-2026-12-19.md#dev-20261219-01)、[过期目标](archive/11-update-process-log-2026-12-19.md#dev-20261219-02)、[外部实例](archive/11-update-process-log-2026-12-19.md#dev-20261219-03)。TODO-01 证据见 [`DEV-20261207-02`](archive/10-v5-release-2026-12-07.md#dev-20261207-02)，其余已完成 TODO 查 [`archive/08` 的证据表](archive/08-ui-select-and-packaging-2026-12-06.md#completed-todos)。

## 4. 发布检查

1. 确认 `ai-gijika` 开发测试完成，待合并提交已通过完整 `check.bat`。按 [`AGENTS.md`](../../AGENTS.md) 获得合并授权后，将 `ai-gijika` 快进合入 `main`。
2. 用户确认发布与目标版本后，在 `main` 同步 `config.APP_VERSION`、`version_info.txt` 和 README 的版本、下载链接、功能说明及开发版标注。
3. 对发布版本运行 `check.bat` 和 `build.bat`，检查 `_MEIPASS` 资源。
4. 按 [`06-testing.md`](../handbook/06-testing.md) 做 100/125/150% 和双屏冒烟。真实更新只用一次性副本。
5. 打标签或发布前再次确认，默认不推送。

## 5. 历史入口与勘误

历史 DEV、版本和已完成事项从 [`INDEX.md`](INDEX.md) 定位；旧日志可能包含当时的路径、规则或状态，不能覆盖当前事实。历史 `§N` 映射见 [`../README.md#legacy-numbering`](../README.md#legacy-numbering)。

发现冻结正文错误时，在此追加“日期 / DEV 或文件 / 更正”，不修改冻结正文。

<a id="git-errata"></a>
2026-12-20 / 归档 01、02 / v1.1 至 v3.4、v3.5 和 v4.0 共 14 条发布记录将首提交也计入了 `A..B`。Git 排除起点 A，直接查询会各少一条。原数量正确，复查请用 [版本坐标](INDEX.md#version-ranges) 的标签范围或 `A^..B`。例如 v3.5 用 `v3.4.1..v3.5`，共 16 条。

[文档地图](../README.md) · [日志规范](README.md) · [当前日志](current.md) · [条目索引](INDEX.md)
