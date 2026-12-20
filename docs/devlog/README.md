# 开发日志规范

Agent 工作协议见根 [`AGENTS.md`](../../AGENTS.md)。本文件只规定日志写入、ID 和归档轮转。

## 1. 写入规则

1. 从 [`STATUS.md`](STATUS.md) 确认当前事实，领取下一条 DEV ID；当天从 `01` 开始，不跳号、不复用。
2. 将新 DEV 写在 [`current.md`](current.md) 最后一条记录之后、末尾的 HTML 注释标记之前。保留该标记作为最后一个非空行。
3. 在 [`INDEX.md`](INDEX.md) 的“当前条目”追加一行，依次填 DEV ID、链接到正文锚点的简短主题、关联编号（无则填 `—`）。日期由 ID 表示，验证细节留在 DEV 正文。
4. 只有稳定知识变化时才改 `handbook/`；易变状态只写 `STATUS.md`。
5. 默认日志控制在 10～20 行：目标、改动、验证、风险/遗留。完整输出、哈希和一次性参数只在确有追溯价值时记录。
6. 文档随任务提交，签名和作者规则见根 `AGENTS.md`。

## 2. ID registry

| 前缀 | 正文位置 | 下一个 | 规则 |
|---|---|---|---|
| `DEV-YYYYMMDD-NN` | `current.md` | 见 `STATUS.md` | 按任务完成日分配 |
| `ADR-NN` | `handbook/03-decisions.md` | 见该文件 | 追加；取代时新增并标注 |
| `LSN-NN` | `handbook/05-lessons.md` | 见该文件 | 追加，不重排 |
| `OPEN-NN` | `STATUS.md` | `OPEN-14` | 未排期风险；排期后链接 TODO |
| `TODO-NN` | `STATUS.md` | `TODO-53` | 可执行任务；完成后移出活跃队列 |

更新 `STATUS.md` 的交接摘要和活跃 OPEN/TODO。风险排期后由 TODO 跟踪进度。关闭事项时从活跃表移除，在对应 DEV 正文保留证据，并将事项编号写入索引的关联列。不要在 `STATUS.md` 另列完成清单。

## 3. 简洁 DEV 模板

```markdown
<a id="dev-YYYYMMDD-NN"></a>
#### DEV-YYYYMMDD-NN | 一句话标题

- 日期 / 提交：YYYY-MM-DD / `abc1234`（未提交则写明）
- 类型 / 状态 / 关联：docs / 已完成 / TODO-xx
- 目标：解决了什么问题。
- 改动：`path`：具体变化；验证：`check.bat`，测试数/覆盖率。
- 风险/遗留：未完成事项；无则写“无”。
```

复杂任务可补充背景、手动验证和决策。证据不足时标 `[待验证]` 或 `[待确认]`，不要写成已完成。历史 DEV 的状态保持当时语境，当前事实以 `STATUS.md` 为准。

## 4. 轮转

当 [`current.md`](current.md) 累积约 80 条 DEV 时，优先按月份或主版本边界归档。保留最近一条和仍服务当前工作的记录。无需为少量条目单独分卷。

1. 将最早的一段连续记录整体移入下一卷 `archive/NN-<范围>-<主题>.md`。保留编号、锚点和标题，只修正因路径变化失效的链接。同一天跨卷继续编号。
2. 将对应索引行移到“已归档条目”末尾，更新链接。在[归档目录](archive/README.md)按序追加分册，文件名与链接目标一致，内容栏以“数字 条”开头。`00` 是旧手册快照，不参与 DEV 计数。
3. 运行 `python docs/tools/check_docs.py` 核对卷名、条数、日期、编号、索引和链接。校验器从归档目录读取分册清单，无需修改脚本。归档后正文冻结，勘误追加到 [`STATUS.md`](STATUS.md)。

[文档地图](../README.md) · [当前状态](STATUS.md) · [当前日志](current.md) · [归档导航](archive/README.md)
