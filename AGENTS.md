# Luker Launcher Agent 工作说明

本文件是工作协议，不是架构事实源。文档地图见 [`docs/README.md`](docs/README.md)。

## 1. 按需阅读，不通读仓库文档

每次任务先读 [`docs/devlog/STATUS.md`](docs/devlog/STATUS.md)，再读 `docs/devlog/current.md` 最后一条 DEV 的“目标/改动/遗留”。只读研究到此为止，不写日志。

修改代码前按任务选读；不需要的文件不要打开：

| 任务 | 必读 |
|---|---|
| 新功能、新组件 | `docs/handbook/04-components.md`；涉及既有设计时读 `03-decisions.md` |
| 架构、启动、进程、线程 | `02-architecture.md` + `03-decisions.md` |
| UI、主题、立绘 | `02-architecture.md` 对应小节 + `04-components.md`；排障加 `05-lessons.md` |
| 测试、发布 | `06-testing.md` + `STATUS.md` 发布检查 |
| 配置、术语 | `07-reference.md` |
| 查 DEV/历史提交 | `docs/devlog/INDEX.md` 定位后只读目标条目 |
| 查 ADR/LSN | 直接读 `03-decisions.md` / `05-lessons.md` |

`docs/README.md`、两个目录 README 供人或 Agent 查路，不是每次任务必读。不要从头读取 `current.md` 或 `archive/`。旧日志中的 `§N` 按 `docs/README.md#legacy-numbering` 映射。

## 2. 工作与提交约束

- 所有开发、测试和开发文档维护都在 `ai-gijika` 进行。开发完成且待合并提交通过完整 `check.bat` 后，经用户授权才能将 `ai-gijika` 快进合入 `main`。`main` 仅用于正式发布准备、构建、验收和发布。
- 不改变 UI 行为、npm 参数、配置格式、窗口尺寸策略，除非任务明确要求。
- 不修改用户的 `launcher_config.json`；测试/冒烟用临时目录或假 Luker。
- 优先复用现有组件；不推翻 ADR，需要推翻时新增 ADR 并标注取代关系。
- 不把架构抽取和包文件搬家混在一个大提交里。
- 不恢复 GCL、主题卡片悬停放大、座右铭或日志窗口拖拽缩放（ADR-08/10/11/09）。
- 作者/提交者仅 `Yaoyao <jiayinyao24@outlook.com>`；提交必须 GPG 签名且 `%G?` 为 `G`。
- 不加 `Co-authored-by`、`Signed-off-by` 或 AI/GPT 署名。
- 不推送、不打标签、不发布，除非用户明确要求。发布/打包按 `STATUS.md` 检查，未确认不 bump/build/tag。

## 3. 完成标准

1. 跑 `check.bat`；文档结构变化时跑 `python docs/tools/check_docs.py`。
2. 按 `docs/devlog/README.md` 领取 ID，在 `docs/devlog/current.md` 末尾的追加标记前写入一条简洁 DEV。记录改动、验证、风险和下一步，不复制完整命令输出。
3. 更新 `STATUS.md` 的当前事实、OPEN/TODO；在 `INDEX.md` 添加 DEV 导航行。
4. 只有稳定知识变化时才改 `handbook/`。当前分支、远程同步、测试数等易变状态只写 `STATUS.md`，不写入手册。
5. 已冻结的归档正文只读；需要更正时在 `STATUS.md` 的“历史入口与勘误”追加。本轮迁移形成的归档同样冻结。

## 4. 最终回报

1. 改动文件。
2. 验证命令与结果（测试数/覆盖率）。
3. 未完成项与风险。
4. 新增 DEV ID；STATUS/INDEX 是否更新。
5. 是否修改 handbook，以及原因。

---

最后更新：2026-12-20。
