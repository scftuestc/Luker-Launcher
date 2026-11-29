# Luker Launcher 开发文档

本目录是长期维护的开发文档区；Agent 工作规则以根 [`AGENTS.md`](../AGENTS.md) 为唯一来源。

## 1. 文档地图

| 类别 | 位置 | 内容 | 加载方式 |
|---|---|---|---|
| 当前工作 | [`devlog/STATUS.md`](devlog/STATUS.md) | 当前事实、活跃 OPEN/TODO、发布与历史入口 | 每次任务 |
| 稳定知识 | [`handbook/`](handbook/README.md) | 架构、决策、组件、经验、测试、术语 | 按任务选分册/小节 |
| 最近记录 | [`devlog/current.md`](devlog/current.md) | 未归档 DEV | 默认只读最后一条 |
| 历史检索 | [`devlog/INDEX.md`](devlog/INDEX.md) | DEV 与版本坐标 | 明确查历史时 |
| 冻结历史 | [`devlog/archive/`](devlog/archive/README.md) | 详细日志、旧手册快照 | 定位后只读目标条目 |

写作格式、ID 分配和轮转规则见 [`devlog/README.md`](devlog/README.md)。

## 2. 手册导航

| 编号 | 文件 | 内容 |
|---|---|---|
| HB-01 | [`01-baseline.md`](handbook/01-baseline.md) | 产品、运行环境与长期约束 |
| HB-02 | [`02-architecture.md`](handbook/02-architecture.md) | 分层、流程、线程与状态 |
| HB-03 | [`03-decisions.md`](handbook/03-decisions.md) | ADR 与不可轻易推翻的决策 |
| HB-04 | [`04-components.md`](handbook/04-components.md) | 按需求查现成组件 |
| HB-05 | [`05-lessons.md`](handbook/05-lessons.md) | LSN：问题、根因与修复 |
| HB-06 | [`06-testing.md`](handbook/06-testing.md) | 门禁、人工冒烟与测试数据 |
| HB-07 | [`07-reference.md`](handbook/07-reference.md) | 术语与配置 schema |

## 3. 事实边界

1. 代码、测试、根 `README.md` 是产品行为的最终依据。
2. `handbook/` 记录当前稳定知识，不记录分支同步和测试计数等易变状态。
3. `devlog/STATUS.md` 是当前事实、OPEN、TODO 的唯一来源。
4. DEV 和 archive 是历史记录；旧路径、旧规则、旧状态不能覆盖当前事实。
5. `.zcode/` 是本地工作区，不随仓库分发，不是事实源。

<a id="legacy-numbering"></a>
## 4. 旧章节映射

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

文档改动随任务提交；作者仅 Yaoyao，GPG 签名，无 AI 署名；不推送、不打标签、不发布，除非用户明确要求。
