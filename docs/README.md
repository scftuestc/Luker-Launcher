# Luker Launcher 开发文档

Agent 工作规则见根 [`AGENTS.md`](../AGENTS.md)。

## 1. 文档地图

| 类别 | 位置 | 内容 | 加载方式 |
|---|---|---|---|
| 当前工作 | [`devlog/STATUS.md`](devlog/STATUS.md) | 当前事实、活跃 OPEN/TODO、发布与历史入口 | 每次任务 |
| 稳定知识 | [`handbook/`](handbook/README.md) | 架构、决策、组件、经验、测试、术语 | 按任务选分册/小节 |
| 最近记录 | [`devlog/current.md`](devlog/current.md) | 未归档 DEV | 默认只读最后一条 |
| 历史检索 | [`devlog/INDEX.md`](devlog/INDEX.md) | DEV 与版本坐标 | 明确查历史时 |
| 冻结历史 | [`devlog/archive/`](devlog/archive/README.md) | 详细日志、旧手册快照 | 定位后只读目标条目 |

写作格式、ID 分配和轮转规则见 [`devlog/README.md`](devlog/README.md)。

## 2. 事实边界

1. 代码、测试、根 `README.md` 是产品行为的最终依据。
2. `handbook/` 记录当前稳定知识，不记录分支同步和测试计数等易变状态。
3. `devlog/STATUS.md` 是当前事实、OPEN、TODO 的唯一来源。
4. DEV 和 archive 是历史记录；旧路径、旧规则、旧状态不能覆盖当前事实。
5. `.zcode/` 是本地工作区，不随仓库分发，不是事实源。

<a id="legacy-numbering"></a>
## 3. 旧章节映射

历史日志中的 `§N` / `§N.M` 指 2026-11-14 拆分前的单文件手册：

| 旧章节 | 现在的位置 |
|---|---|
| `§0` 文档规范 | 根 `AGENTS.md` + `devlog/README.md` |
| `§1` 项目基线 | `handbook/01-baseline.md` |
| `§2` 当前架构 | `handbook/02-architecture.md` |
| `§3` ADR | `handbook/03-decisions.md` |
| `§4` 组件 | `handbook/04-components.md` |
| `§5` LSN | `handbook/05-lessons.md` |
| `§6` OPEN | `devlog/STATUS.md` |
| `§7` TODO | `devlog/STATUS.md` |
| `§8` 测试 | `handbook/06-testing.md` |
| `§9` 附录 | `handbook/07-reference.md` |
| `§10` 开发日志 | `devlog/current.md` + `devlog/INDEX.md` |
