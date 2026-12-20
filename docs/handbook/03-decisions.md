# 关键设计决策（ADR）

> `HB-03`，旧 §3。稳定决策；完整历史论证从 [`../devlog/INDEX.md`](../devlog/INDEX.md) 定位。

---

<a id="sec-3"></a>
## 3. 关键设计决策（ADR）

> 新决策追加 ADR；旧 ADR 不删除，标注“被 ADR-xx 取代”。详细背景见完整历史归档。

| ADR | 决策 | 原因/后果 | 不要做 | 证据 |
|---|---|---|---|---|
| <a id="adr-01"></a>ADR-01 | 用 `node server.js`，不通过 `Start.bat` | 需要传 `--browserLaunchEnabled false`；停止/日志可控 | 不要改回 `Start.bat` | `process/managers.py` / `_build_command()` |
| <a id="adr-02"></a>ADR-02 | Job Object + 单实例 | 防止强杀后 node 占端口；防止双启动器抢端口 | 不要移除 Job Object/只 terminate 父进程 | `process/job.py`、`single_instance.py` |
| <a id="adr-03"></a>ADR-03 | 后台线程统一经 `UiDispatcher` 回主线程 | Tk 非线程安全；完成回调不能丢 | 不要在后台直接碰 Tk/用普通队列投递完成回调；退出 `finish_exit` 也走 `post_control` | `ui/dispatch.py` |
| <a id="adr-04"></a>ADR-04 | 就绪=连续 2 次成功 + READY 粘滞 | 进程活≠服务可用；避免呼吸灯抖动 | 不要每次探测直接 apply | `services/readiness.py` |
| <a id="adr-05"></a>ADR-05 | 配置归一化/原子写入/BOM/端口缓存 | 手改配置、半截写入、每秒读盘 | 不要用 yaml 整体解析只取端口 | `config.py` |
| <a id="adr-06"></a>ADR-06 | 路径切换只在停止时进行 | 运行中热切换会中断/端口冲突 | 不要运行中替换 manager | `application/process_coordinator.py` / `ensure_manager()` |
| <a id="adr-07"></a>ADR-07 | 更新固定完整 SHA、dirty 检查、可回滚 | 防注入、防意外提交、半更新可恢复；已补 Start.bat 的 `storage:install-sqlite` 条件步骤 | 不要改 npm 参数/短 SHA/给 node 加 NODE_ENV | `services/version.py` / `apply_luker_update()` |
| <a id="adr-08"></a>ADR-08 | 移除 GCL | 无端口探测/健康检查/多实例，接受 Luker `Start.bat` 会重复启动 | 不要重新引入 | `b840bf1` |
| <a id="adr-09"></a>ADR-09 | 日志窗口固定尺寸；可缩放分支已删除 | 主题/立绘对尺寸敏感；跨屏仍适配 | 不要未经确认恢复拖拽缩放 | `ui/log_window.py` / `_init_window()`、`24bc343` |
| <a id="adr-10"></a>ADR-10 | 主题卡片悬停放大已回滚 | 残影修复成本高；现在只颜色过渡 | 不要加回 relwidth/图片放大 | `e9bc44f` |
| <a id="adr-11"></a>ADR-11 | 座右铭已移除 | 视觉迭代最终决策 | 不要加回 | `a7a1c68` |
| <a id="adr-12"></a>ADR-12 | 门禁只在本地 | Windows 托盘/Win32/DPI 需要 Windows 环境；提交只记录“本地执行” | 不要恢复远程 CI 并声称覆盖托盘 | `43476f0` |
| <a id="adr-13"></a>ADR-13 | CTk 私有接口隔离 + 版本锁 | 6.0 已实测；6.1 Text 接口可能变；已接受 `_canvas`/`_draw_engine`、`_get_textbox`、`_get_widget_scaling`、`ScalingTracker.get_window_dpi_scaling`/`window_dpi_scaling_dict`，全部集中在 `ui/ctk_adapter.py` | 不要新增分散的私有访问；集中到适配层 | `ui/ctk_adapter.py` |
| <a id="adr-14"></a>ADR-14 | 主题颜色与元数据分离 | 渐变只处理颜色，避免把 name/icon 当颜色 | 不要整个 `PRESET_THEMES` 传给渐变 | `theme.py` / `get_theme_colors()` |
| <a id="adr-15"></a>ADR-15 | 版本/打包一起验证，发布需确认 | 发布前必须同步 `APP_VERSION` 与 `version_info.txt` 并验证构建；未确认不得 bump、构建或打标签 | 不要未经确认 bump/构建/打标签 | `config.APP_VERSION` |
| <a id="adr-16"></a>ADR-16 | Material 采用海拔设计语言：浅色不透明主题用 Pillow 双层阴影，深色/毛玻璃主题用表面色阶；4 套主题、窗口尺寸与原地换色不变 | CTk 无 `box-shadow`；Pillow 已在依赖内；阴影层不能与整窗透明/毛玻璃混用；主题切换只换颜色，不能换几何 | 不要给深色/毛玻璃主题叠加黑色阴影；不要把 Material 做成第 5 套独立组件语言；不要新增 FAB 或打包 Roboto | `ui/elevation.py`、`ui/tokens.py`、`theme.theme_elevation_mode()` |
| <a id="adr-17"></a>ADR-17 | Windows 隐藏启动时用私有 stdin 的 EOF 通知服务正常退出，超时由进程管理器与独立 Job 回收 | Luker 和 SillyTavern 的异步清理监听 `SIGINT`，直接终止进程会跳过清理 | 不修改服务源码、添加监听端口或向共享控制台广播信号 | `process/shutdown.cjs`、`process/managers.py`、`process/job.py` |
| <a id="adr-18"></a>ADR-18 | 发行版按标签分离检出，最新提交在依赖安装成功后接回默认分支，只允许快进 | 保持 Luker 原生更新可用，安装失败时原分支指针未动，延续 ADR-07 的完整 SHA 与回滚保护 | 禁止强制改写分支、自动变基、覆盖其他上游或绕过工作树占用检查 | `services/version.py`、`tests/test_update_channels.py` |
| <a id="adr-19"></a>ADR-19 | 以根目录 `package.json` 的完整包名区分项目，只有 `@funnycups/luker` 使用 Luker 更新流程 | SillyTavern 共用启动入口，但更新源和 SQLite 安装能力不同。停服前校验目标提交的清单，执行时重新确认工作区身份 | 不凭目录名、启动脚本或历史配置授权更新，不为兼容项目复制一套进程管理器 | `project.py`、`services/version.py`、`tests/test_project.py` |

**补充说明**：

- ADR-12 的“Windows 环境原因”是 `[推断]`；提交 `43476f0` 只写“门禁改为只在本地执行”。
- ADR-10 的“修复成本高”是根据回滚结果 `[推断]`；事实是悬停放大已回滚。
- ADR-16 部分取代 `02-architecture.md` 中“不为阴影引入整窗透明或图片重绘”的旧约束：允许在不透明浅色主题上绘制卡片阴影图，仍禁止整窗透明。

**现行实现补注**（保留原决策，以下说明适用于当前实现）

- ADR-01 和 ADR-17 共同约束启动方式。实际命令为 `node --require <shutdown.cjs> server.js`，沉浸模式另加 `--browserLaunchEnabled false`。
- ADR-04 的探测成功指收到回环目标的 HTTP 响应，包含 3xx、4xx 和 5xx。就绪表示服务已监听。
- ADR-10 与 LSN-19 记录了回滚悬停放大时的效果。采用 ADR-16 后，主题卡片悬停时颜色变化，海拔从 E1 升至 E4，移出时回到 E1。仍禁止缩放图片和卡片。整窗透明限制针对阴影实现，既有毛玻璃效果保留。
- ADR-13 中的 CTk 私有属性应为 `_textbox`。`LogWindow._get_textbox()` 是本项目的包装方法，通过 `ctk_adapter.get_textbox()` 访问该属性。

> 新 ADR 追加到表末；下一条 `ADR-20`。模板：`| ADR-20 | 决策 | 原因/后果 | 不要做 | 证据 |`；被取代时新增 ADR 并写“取代 ADR-xx”。

---

[手册目录](README.md) · [文档总入口](../README.md) · [当前状态](../devlog/STATUS.md)
