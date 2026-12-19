# 测试与验证手册

> `HB-06`，旧 §8。当前测试数和覆盖率只记录在 [`../devlog/STATUS.md`](../devlog/STATUS.md)，本文件不复制易变计数。

<a id="sec-8"></a>

## 8.1 测试布局与门禁

`tests/` 按被测模块命名：进程/配置/版本、Coordinator、日志管线与搜索、UI/主题/DPI、托盘、打包和架构边界。新增代码在相邻测试文件补用例；`test_architecture.py` 和 `test_docs.py` 不是可选检查。

本机有 Git 时，`tests/test_update_channels.py` 使用临时仓库和本地文件协议验证标签检出、默认分支快进、上游、工作树占用、并发修改与安装失败恢复。GitHub 响应和 npm 安装由测试替身提供。

```bat
check.bat
```

顺序：`ruff format --check` → `ruff check` → `mypy` → coverage 运行 unittest → coverage report（门槛 65%）。失败返回非零；文档校验由 `tests/test_docs.py` 调用 `docs/tools/check_docs.py`。

`build.bat` 使用 `pyinstaller launcher.spec --noconfirm --distpath .`，失败返回非零且不打印 `Done!`。两个 bat 末尾有 `pause`；自动化提供输入或调用底层命令。`check.bat` 会写已忽略的 `.coverage`。

## 8.2 自动化覆盖之外

- 完整 PyInstaller 构建后的 `_MEIPASS` 资源读取和实际启动。
- 真实 Windows 高 DPI 设备观感、多显示器热插拔、托盘与 Explorer 重启。
- 真实 npm 更新、强杀进程后的 Job Object、托盘极端退出路径。

历史人工验证只证明当时结果，不替代发布前检查；验证记录从 `devlog/INDEX.md` 定位。

## 8.3 手工冒烟清单

使用临时目录和假 Luker，不改用户配置：

1. 窗口/托盘/日志/按钮/主题/设置。
   - 用假日志反复隐藏和恢复窗口。核对历史计数、搜索结果与当前页，清空后计数应归零。混合长中文、表情符号、多行文本和跨分钟日志，验证加载前文、跨页搜索、最近错误与回到最新的定位。
2. 假 Luker 启动/停止/重启/端口占用提示。
   - 本机有 Node 时，门禁用临时 `server.js` 验证提前停止、异步写入、末尾日志、自行退出、非零退出和超时强制回收。打包后还需确认预加载脚本可读，并验证重启前上一次写入已完成。
3. 关闭行为 ask/tray/exit 与记住选择。
4. 版本检查：无网络、非 Git、dirty、缺 npm、ahead/behind/diverged。
   - 在一次性 Git 副本验证目标引用变化、同提交换分支、切换时文件冲突及安装失败。检查原分支和 detached HEAD 两种恢复路径，确认并发修改和忽略文件保留。
   - 覆盖轻量与附注标签，检查分离头上的多个标签、无标签分离头、自定义分支及本地领先。模拟停服后或安装时标签漂移，禁止覆盖标签或误报更新成功。
   - 用假 Luker 验证同端口外部监听、同目录不同端口、停服后出现新实例。拒绝更新时不代杀外部进程，不继续切换或安装。
5. 100/125/150% 的日志窗口（四主题全宽日志区）、设置、托盘菜单。
6. 双屏不同 DPI 的窗口/设置/托盘位置与尺寸。
7. 托盘左键/双击/右键键盘导航/Explorer 恢复。
8. 正常退出、托盘不可用降级、更新中阻止。
   - 在旧进程清理中、切换目录接管前后分别请求退出，确认不会再次启动。用临时启动器进程验证异常退出后 Job 回收假服务和继承管道的后代。

## 8.4 测试数据规则

- 使用 `tempfile.TemporaryDirectory()` 或临时配置，不修改用户的 `launcher_config.json`。
- 假 Luker 在临时目录写 `Start.bat`、`server.js`，需要端口时写 `config.yaml`。
- UI 测试用 fake 控件，不创建真实 Tk 窗口。
- 批处理测试在临时目录放假 `python.bat`/`pyinstaller.bat`。
- 不断言易漂移的精确像素/截图，优先断言行为和尺寸关系。

[手册目录](README.md) · [文档地图](../README.md)
