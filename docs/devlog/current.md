# 当前开发日志（未归档）

<a id="devlog-current"></a>

> **文档类型**：只追加开发日志（当前窗口，日常写入目标）
> **唯一写入点**：本文件末尾的追加点
> **写作规范**：[`README.md`](README.md)（ID、词表、模板、轮转）
> **条目索引**：[`INDEX.md`](INDEX.md)
> **历史归档**：[`archive/README.md`](archive/README.md)
> **事实截止**：2026-12-07
>
> 本文件只保留尚未归档的 `DEV` 条目；已归档条目与分册范围见 [`INDEX.md`](INDEX.md)、[`archive/README.md`](archive/README.md)。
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

<a id="dev-20261206-21"></a>
#### DEV-20261206-21 | 精简文档台账并修正漂移记录

- 日期 / 提交：2026-12-06 / 随本次 docs 提交。
- 类型 / 状态 / 关联：docs / 已完成 / 文档系统审阅。
- 目标：减少当前事实、历史记录与手册之间的重复，修正会误导后续维护的编号和定位。
- 改动：`STATUS.md` 从 100 行收敛为 44 行，只保留当前事实、活跃 OPEN/TODO 与发布检查；完成记录交由 INDEX 和 archive/08 证据表承接。
- 改动：`current.md` 删除需逐次同步的归档清单；`devlog/README.md` 的 TODO 下一号修正为 39；LSN 模板与 ADR 中已漂移的源码行号修正为稳定模块/函数定位；基线合并规则与当前协议对齐。
- 校验：`check_docs.py` 的归档必需文件由 `ARCHIVE_COUNTS` 单源生成，新增追加点位置、同日连续编号及 OPEN/TODO 下一号防退化检查。
- 验证：`python docs/tools/check_docs.py` 输出 `docs structure: OK`；`check.bat` 通过（869 tests / 74%）。
- 风险/遗留：未改写任何冻结归档正文；历史快照保留当时语境。TODO-01 与 TODO-14 仍待确认。

<a id="dev-20261207-01"></a>
#### DEV-20261207-01 | 移除 ui-select 并同步远程 ai-gijika

- 日期 / 提交：2026-12-07 / 随本次 docs 提交推送至 `origin/ai-gijika`。
- 类型 / 状态 / 关联：chore / 已完成 / 分支收口、远程同步。
- 目标：在确认无独有提交后删除已合并的 `ui-select`，并把当前 `ai-gijika` 安全推送到远程。
- 改动：`git fetch origin --prune` 后确认 `origin/ai-gijika` 是 HEAD 祖先且无远程新提交；`ui-select` 是 HEAD 祖先、无远程同名分支，使用非强制 `git branch -d ui-select` 删除。
- 推送：`git push origin ai-gijika` 非强制快进更新远程，推送 20 个积压提交；本地 HEAD 与 `origin/ai-gijika` 一致，未推送标签。
- 验证：`python docs/tools/check_docs.py` 输出 `docs structure: OK`；`check.bat` 通过（869 tests / 74%）。
- 风险/遗留：仅同步分支，不发布、不 bump；TODO-01 与 TODO-14 仍待确认。

<a id="dev-20261207-02"></a>
#### DEV-20261207-02 | 发布 v5.0

- 日期 / 提交：2026-12-07 / 随本次 release 提交（`main`）。
- 类型 / 状态 / 关联：release / 已完成 / TODO-01、OPEN-01。
- 目标：完成 TODO-01，将版本提升到 5.0，并把当前 `main` 构建为可在 Release 页面直接下载的正式版本。
- 合并：`main` 从 `fc06d38` 快进至 `ai-gijika` 的 `46c6c95`，无冲突；发布前本地 `main` 相对 `origin/main` 领先 105 个提交。
- 改动：`APP_VERSION` 与 `version_info.txt` 更新为 `5.0` / `5.0.0.0`；README 增加 v5.0 下载、版本对比入口和三条简洁亮点。
- 构建：PyInstaller 6.22.2 生成 `Luker-Launcher.exe`，26,605,867 bytes，FileVersion/ProductVersion 均为 5.0.0.0，SHA-256 `6ab93b26bf69cb251ece45fe7c42bcf56c3971812c0fd3c03a033432d7d82ed1`。
- 验证：隔离目录 + 假 Luker 启动 10 秒，HTTP 200、日志出现 `Luker Launcher v5.0 启动`、无 traceback；退出后 1803 端口释放。
- 发布：签名标签 `v5.0` 推送后发布 GitHub Release，上传 `Luker-Launcher.exe`；说明包含 [v4.0 → v5.0 对比](https://github.com/scftuestc/Luker-Launcher/compare/v4.0...v5.0) 入口。
- 验证：`check.bat` 通过（869 tests / 74%）；`python docs/tools/check_docs.py` 通过。
- 风险/遗留：TODO-14 待产品确认；exe 未做代码签名，Windows SmartScreen 可能提示；125%/150% 实机验收留待发布后补做。

<a id="dev-20261219-01"></a>
#### DEV-20261219-01 | 保护更新回滚期间的本地修改

- 日期 / 提交：2026-12-19 / 随本批修复提交（`ai-gijika`）。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-39。
- 目标：避免 checkout 被拒绝或安装失败后覆盖用户新修改。
- 改动：`services/version.py` 移除强制重置，双向保护忽略文件，核对原分支指向、HEAD 和工作区。npm 未确认退出时禁止再写入，协调器对不确定状态禁用自动重启。
- 验证：隔离副本 `check.bat` 通过（872 tests / 74%），`python docs/tools/check_docs.py` 通过。本地 Git 临时副本验证分支及 detached 恢复、切换前和安装中编辑、忽略文件冲突 5 项，npm 使用模拟。
- 风险/遗留：未运行真实 npm。下一批处理过期更新目标。

<a id="dev-20261219-02"></a>
#### DEV-20261219-02 | 停服前复核 Luker 更新目标与本地基线

- 日期 / 提交：2026-12-19 / 随本批修复提交（`ai-gijika`）。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-39。
- 目标：拒绝失效缓存、过期远端引用及未经确认的降级。
- 改动：检查开始即清空旧缓存。`prepare_luker_update()` 比对路径、HEAD、分支及可用目标，抓取指定引用并复核 SHA 与祖先关系，`UpdatePlan` 将已核对的基线传给停服后的切换步骤。
- 验证：隔离副本 `check.bat` 通过（882 tests / 74%），`python docs/tools/check_docs.py` 通过。一次性 Git 副本验证分支和带注释标签、同提交换分支、远端目标不符及第一批保护，共 7 项。
- 风险/遗留：更新仅锁定核验时的 SHA。后续检查外部实例。

<a id="dev-20261219-03"></a>
#### DEV-20261219-03 | 阻止更新仍在运行的外部 Luker 实例

- 日期 / 提交：2026-12-19 / 随本批修复提交（`ai-gijika`）。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-39。
- 目标：保护启动器未接管的服务，阻止切换、安装或回滚写入正在使用的目录。
- 改动：`process/instances.py` 核对双栈监听 PID 和 Node 入口路径，停服后取消 PID 豁免。协调器和版本服务在写入、补装、恢复与重启前复查，切换路径时取消后续操作。
- 验证：隔离副本 `check.bat` 通过（903 tests / 74%），`python docs/tools/check_docs.py` 通过。临时 Node 服务验证端口、路径、自管 PID 和退出放行。一次性 Git 副本通过 9 项场景，包含端口冲突、更新成功与回滚。npm 使用模拟。
- 风险/遗留：进程检查存在时间窗口，不同端口且入口不可读或非标准的进程可能漏检。未执行真实 npm 或发布。

<a id="dev-20261219-04"></a>
#### DEV-20261219-04 | 按运行实例回收进程树与日志管道

- 日期 / 提交：2026-12-19 / 随本批修复提交（`ai-gijika`）。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-40。
- 目标：避免父进程退出后后代继续占用管道，限制停止等待时间。
- 改动：每次启动分配独立 Job，监视线程随父进程退出关闭句柄。降级时记录后代并验证回收。读线程持续读至 EOF，回收失败保留引用供重试。
- 验证：隔离副本 `check.bat` 通过（905 tests / 75%），`python docs/tools/check_docs.py` 通过。假服务退出后，继承 stdout 的后代随 Job 退出。另覆盖 Job 分配失败、读线程卡住和重试。
- 风险/遗留：无法加入 Job 时，快照无法覆盖采样后产生的后代。下一批接入服务端退出清理。

<a id="dev-20261219-05"></a>
#### DEV-20261219-05 | 触发 Luker 与 SillyTavern 的正常退出清理

- 日期 / 提交：2026-12-19 / 随本批修复提交（`ai-gijika`）。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-40。
- 目标：让隐藏窗口启动的 Node 有机会写完备份、统计及插件数据。
- 改动：预加载退出脚本，在专用 stdin 关闭时触发入口的 SIGINT 处理。停止等待 5 秒，超时强制回收。清理失败暂停本次自动重启或更新，打包清单加入脚本。
- 验证：隔离副本 `check.bat` 通过（910 tests / 75%），`python docs/tools/check_docs.py` 通过。临时 Node 服务覆盖提前停止、异步写入及大段末尾日志、自然退出、非零退出和超时。
- 风险/遗留：未对真实数据目录运行服务或构建 exe。下一批处理退出与重启的竞争。

<a id="dev-20261219-06"></a>
#### DEV-20261219-06 | 统一重启接管与退出清理

- 日期 / 提交：2026-12-19 / 随本批修复提交（`ai-gijika`）。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-40。
- 目标：避免退出过程中拉起新实例，并在主循环异常时回收服务。
- 改动：统一同路径和跨目录重启。停服成功后主线程复核路径、重置探测并接管，创建进程前在操作锁内检查退出。退出线程和主循环兜底共用一次清理。
- 验证：隔离副本 `check.bat` 通过（917 tests / 75%），`python docs/tools/check_docs.py` 通过。临时 ES 模块服务连续运行 4 次，逐次写完数据并回收后代。临时启动器异常结束后 Job 回收两个 Node 进程。提取两端退出回调并模拟依赖，验证正常清理和 Luker 备份失败返回 1。
- 风险/遗留：未运行完整生产服务、真实插件或打包程序。发布前复查打包脚本加载和托盘退出。

<a id="dev-20261219-07"></a>
#### DEV-20261219-07 | 按 Luker 原生渠道规则检查更新资格

- 日期 / 提交：2026-12-19 / 随本批修复提交（`ai-gijika`）。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-41。
- 目标：避免在自定义分支、无版本标签的分离头或本地私有提交上切换版本。
- 改动：对齐 origin/HEAD 回退规则和版本标签识别，检查后刷新分离头标签。停服前复核渠道，确认回退时另核实当前提交属于远端默认分支历史。
- 验证：隔离副本 `check.bat` 通过（923 tests / 75%），`python docs/tools/check_docs.py` 通过。覆盖多个标签、默认分支不一致、领先和分叉、回退前祖先关系变化。
- 风险/遗留：旧启动器遗留的无标签分离头需手动切回默认分支。后续分别处理标签检出和分支快进。

<a id="dev-20261219-08"></a>
#### DEV-20261219-08 | 按已验证的发行版标签检出 Luker

- 日期 / 提交：2026-12-19 / 随本批修复提交（`ai-gijika`）。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-41。
- 目标：让正式版更新保留 Luker 可识别的版本标签。
- 改动：按原生标签格式限制发行版目标，校验本地标签解引用后的完整 SHA，按完整标签引用分离检出。停服后和依赖安装期间复核标签。
- 验证：隔离副本 `check.bat` 通过（928 tests / 75%），`python docs/tools/check_docs.py` 通过。覆盖无效标签、本地和远端标签不一致、停服后及安装期间标签变化。
- 风险/遗留：同名冲突不会被自动修复。下一批处理默认分支接回和快进。

<a id="dev-20261219-09"></a>
#### DEV-20261219-09 | 最新提交接回并安全快进 Luker 默认分支

- 日期 / 提交：2026-12-19 / 随本批修复提交（`ai-gijika`）。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-41、ADR-18。
- 目标：更新到最新提交后保留原生更新能力，安装失败时保护原分支。
- 改动：记录并复核默认分支位置、上游和工作树占用。安装成功后接回并快进分支，缺失时创建并跟踪 origin。同提交切回跳过 npm，确认文案同步说明。
- 验证：隔离副本 `check.bat` 通过（942 tests / 76%），`python docs/tools/check_docs.py` 通过。临时 Git 仓库验证检出、快进、拒绝覆盖和回滚。只读核对本机 Luker 标签与默认分支历史。
- 风险/遗留：GitHub 和 npm 由测试模拟，未对真实安装执行更新。接回分支时如遇并发改动，保留现场并要求人工检查。

<a id="dev-20261219-10"></a>
#### DEV-20261219-10 | 日志重放只建一次历史索引并分批绘制当前页

- 日期 / 提交：2026-12-19 / 随本批修复提交（`ai-gijika`）。
- 类型 / 状态 / 关联：fix / 已完成 / TODO-42。
- 目标：消除反复显示日志窗口后的重复计数和搜索结果。
- 改动：移除重放快照副本、尾队列及隐式绘制回调。实时日志留在有界输入队列，重放只扩展当前页。清空时同步归零计数和标签。
- 验证：隔离副本 `check.bat` 通过（945 tests / 76%），`python docs/tools/check_docs.py` 通过。覆盖连续三次刷新、3000 条历史、真实 Tk 文本复用、重放期间入队和清空。
- 风险/遗留：隐藏期间的淘汰通知累积及分页定位留待后两批处理。

<!-- ===== 新开发日志追加点：请在本行之后追加下一条 DEV 记录（复制 README.md 模板） ===== -->
