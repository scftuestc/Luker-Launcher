# Luker Launcher 架构手册

本目录只保存稳定知识。Agent 的按需阅读顺序见根 [`AGENTS.md`](../../AGENTS.md)，当前状态见 [`../devlog/STATUS.md`](../devlog/STATUS.md)。

| 编号 | 分册 | 何时阅读 |
|---|---|---|
| HB-01 | [`01-baseline.md`](01-baseline.md) | 产品、环境、长期约束 |
| HB-02 | [`02-architecture.md`](02-architecture.md) | 架构、启动、线程、关键流程 |
| HB-03 | [`03-decisions.md`](03-decisions.md) | 设计前查 ADR |
| HB-04 | [`04-components.md`](04-components.md) | 开发前查可复用组件 |
| HB-05 | [`05-lessons.md`](05-lessons.md) | 排障时按现象查 LSN |
| HB-06 | [`06-testing.md`](06-testing.md) | 测试、人工验证、发布 |
| HB-07 | [`07-reference.md`](07-reference.md) | 术语、配置 schema |

更新规则：只在稳定事实变化时修改；ADR/LSN 只追加，被取代时新增 ADR 并标注关系。当前分支、远程同步、工作区、测试数/覆盖率等易变状态只写 `STATUS.md`。历史 `§N` 映射见 [`../README.md#legacy-numbering`](../README.md#legacy-numbering)。
