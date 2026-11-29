# 当前状态与行动队列

> 事实截止：2026-11-30。本文件是当前事实、OPEN、TODO 的唯一来源；稳定知识查 [`../handbook/`](../handbook/README.md)，历史查 [`INDEX.md`](INDEX.md)。

## 1. 交接摘要

- **分支**：`ai-gijika`；最后代码提交 `3d51bc5`。`origin/ai-gijika` 停在 `5d169c8`，本次归档 docs 提交未推送；工作区 clean。
- **质量**：769 tests / 74% / `check.bat` pass；`APP_VERSION = 4.0`。
- **最近完成**：DeepSeek/Claude 新立绘与克己橙配色，4 套主题、2×2 卡片、200×200 卡片立绘；根目录 exe 已重建；7 个本地提交已推送；已完成 DEV 日志迁入 `archive/04`。
- **当前阻塞**：TODO-01 发布 4.1 需用户确认。真实高 DPI、完整构建、npm/SQLite 更新已于 2026-11-15 验收，不要重复执行。
- **下一步**：按 TODO-07/08/09 的实际需求处理；发布相关动作先问用户。
- **产品边界**：不恢复旧立绘/配色、旧主题或色块预览；GCL、悬停放大、座右铭、日志窗口缩放见 ADR-08/10/11/09。
- **文档优化**：默认阅读改为按需加载；2026-11-15–29 的 5 条日志已迁入 `archive/04`，基础阅读约 162 行，详见 `DEV-20261129-03`。
- **下一条日志**：`DEV-20261130-02`。ID 分配规则见 [`README.md`](README.md)。

## 2. 活跃 OPEN

| ID | 事项 | 影响 | 建议 | 处置 |
|---|---|---|---|---|
| OPEN-01 | `APP_VERSION` 仍 4.0 | 发布阻塞 | bump 4.1 + 构建验证；先问用户 | tracked as TODO-01 |
| OPEN-03 | 完整 PyInstaller 构建不在门禁 | 打包资源风险 | 发布前 `build.bat` + 启动检查 | 已接受；2026-11-29 手工通过 |
| OPEN-07 | `clear_scroll_bindings` 清全局绑定 | 其他滚动区失效 | 保留单设置窗口不变量；CTk 升级后实例级解绑 | tracked as TODO-07 |
| OPEN-08 | `_ThemeCardHighlight` 自建动画状态机 | 重复实现 | 下次改动画时复用 `StepTicker` | tracked as TODO-08 |
| OPEN-09 | 两个主 UI 文件各约 1300 行 | 维护性 | 只在必然修改时小步提取 | tracked as TODO-09 |
| OPEN-11 | 托盘 `stop()` 极端失败路径 | 退出残留风险 | 记录日志；实机极端验证 | 已接受 |
| OPEN-12 | 当前主题只用 accent 边框 | 视觉取舍 | 需要时加小徽标；不是 bug | 取舍 |
| OPEN-13 | DeepSeek 素材/名称授权 | 合规风险 | 用户确认 | 待确认 |

## 3. 行动队列

| ID | 关联 | 优先级 | 任务与验收 | 依赖 | 状态 |
|---|---|---|---|---|---|
| TODO-01 | OPEN-01 | P1 | 发布 4.1：bump + 构建 + 100/125/150% 主题/立绘/日志/设置正常 | 用户确认 | 待确认 |
| TODO-07 | OPEN-07 | P3 | 滚动绑定实例级解绑：不影响其他滚动区，补测试 | CTk 方案 | 待开始 |
| TODO-08 | OPEN-08 | P3 | 复用 `StepTicker`：颜色过渡不变，减少状态机 | 无 | 待开始 |
| TODO-09 | OPEN-09 | P3 | 大 UI 文件按需小步提取：行为不变，先补测试 | 实际需求 | 待开始 |

已完成 TODO-02～06 的证据在 [`DEV-20261115-01`](archive/04-theme-art-acceptance-2026-11-29.md#dev-20261115-01)，不在此重复排队。

## 4. 发布检查

1. 用户确认发布与目标版本；同步 `config.APP_VERSION` 和 `version_info.txt`。
2. `check.bat`、`build.bat` 通过，检查 `_MEIPASS` 资源。
3. 按 [`06-testing.md`](../handbook/06-testing.md) 做 100/125/150% 和双屏冒烟；真实更新只用一次性副本。
4. 打标签/发布前再次确认；默认不推送。

## 5. 历史入口与勘误

- 已关闭事项、提交和版本历史从 [`INDEX.md`](INDEX.md) 定位，不在当前状态复制。
- 文档结构 6.0：默认按需阅读；2026-11-14 的 12 条旧日志已迁入 `archive/03`，正文与锚点保留。
- 2026-11-30 / 文档轮转 / `DEV-20261115-01…DEV-20261129-04` 已迁入 `archive/04`，正文冻结；只按迁移后目录调整相对链接。
- 历史 `§N` 映射见 [`../README.md#legacy-numbering`](../README.md#legacy-numbering)。
- 发现历史错误时在此追加一行“日期 / DEV 或文件 / 更正”，不修改冻结正文。

[文档地图](../README.md) · [日志规范](README.md) · [当前日志](current.md) · [条目索引](INDEX.md)
