# 当前状态与行动队列

> 事实截止 2026-12-20。稳定知识见 [手册](../handbook/README.md)。

## 1. 当前事实

- **分支**：当前 `main`；已快进合入 `ai-gijika`（发布前提交 `ced7690`），本次发布后与 `origin/main` 同步。
- **质量**：1020 tests / 79% / `ruff`+`mypy` 门禁通过；`APP_VERSION = 5.1`。
- **最近完成**：精简用户视角的根 README 并发布 v5.1，可从 [Releases](https://github.com/scftuestc/Luker-Launcher/releases/tag/v5.1) 直接下载。证据见 [`DEV-20261220-46`](current.md#dev-20261220-46)、[`DEV-20261220-47`](current.md#dev-20261220-47)。
- **待确认**：TODO-52 v5.0/v5.1 的 125%/150% 实机验收；TODO-14 系统明暗跟随。
- **产品边界**：不恢复旧立绘/配色、旧主题或色块预览；GCL、悬停放大、座右铭、日志窗口缩放见 ADR-08/10/11/09。日志立绘当前不启用，资产与渲染代码保留。
- **工作区**：`UI Design/` 由 `.gitignore` 忽略；`launcher_config.json` 不得用于测试。验收 exe 仅保留在本地，不作为发布产物。

## 2. 活跃 OPEN

| ID | 事项 | 影响 | 建议 | 处置 |
|---|---|---|---|---|
| OPEN-09 | 两个主 UI 文件仍较大 | 维护性 | 首轮提取完成；后续修改对应区域时按需继续 | 已接受 |
| OPEN-14 | [长中文日志自动滚动耗时](current.md#dev-20261220-45) | 不可见 Tk 控件启用布局后，跟随时每批 10 行约 41 ms | 在可见日志窗口持续追加折叠长行，分别复核跟随末尾和暂停跟随时的交互延迟 | 待实测 |

## 3. 行动队列

| ID | 关联 | 优先级 | 任务与验收 | 依赖 | 状态 |
|---|---|---|---|---|---|
| TODO-52 | [v5.0 发布遗留](archive/10-v5-release-2026-12-07.md#dev-20261207-02) | P2 | v5.0 仅复核了 100% 截图，v5.1 仅做隔离启动与退出验收。按[实机清单](../handbook/06-testing.md#dpi-acceptance)补测 125% 和 150% 下四主题的日志窗口、设置页与托盘菜单。两档均通过且有 DEV 记录后关闭。 | Windows 实机、v5.0/v5.1 发布版 | 待实测 |
| TODO-14 | — | P3 | 系统明暗跟随按需评估；Pillow 真阴影已由 Material 改造承接 | 产品确认 | 部分承接 |

<a id="release-check"></a>
## 4. 发布检查

1. 确认 `ai-gijika` 开发测试完成，待合并提交已通过完整 `check.bat`。按 [`AGENTS.md`](../../AGENTS.md) 获得合并授权后，将 `ai-gijika` 快进合入 `main`。
2. 用户确认发布与目标版本后，在 `main` 同步 `config.APP_VERSION`、`version_info.txt` 和 README 的版本、下载链接、功能说明及开发版标注。
3. 对发布版本运行 `check.bat` 和 `build.bat`，检查 `_MEIPASS` 资源。
4. 按[手工冒烟清单](../handbook/06-testing.md#manual-smoke)验收本次构建，覆盖 100%/125%/150% 和双屏。真实更新只用一次性副本。
5. 打标签或发布前再次确认，默认不推送。

## 5. 历史入口与勘误

已完成事项和版本见 [索引](INDEX.md)。旧记录中的规则与现行协议冲突时，遵循 [AGENTS.md](../../AGENTS.md)。旧章节见 [编号映射](../README.md#legacy-numbering)。

<a id="git-errata"></a>
2026-12-20 / 归档 01、02 / v1.1 至 v3.4、v3.5 和 v4.0 共 14 条发布记录将首提交也计入了 `A..B`。Git 排除起点 A，直接查询会各少一条。原数量正确，复查请用 [版本坐标](INDEX.md#version-ranges) 的标签范围或 `A^..B`。例如 v3.5 用 `v3.4.1..v3.5`，共 16 条。

[文档地图](../README.md) · [日志规范](README.md) · [当前日志](current.md) · [条目索引](INDEX.md)
