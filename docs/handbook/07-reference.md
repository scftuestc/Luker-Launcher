# 术语与附录

> `HB-07`，旧 §9。DEV、版本和提交位置从 [`../devlog/INDEX.md`](../devlog/INDEX.md) 查询，不在此复制提交清单。

<a id="sec-9"></a>

## 9.1 术语

- **Coordinator**：只负责一类业务流程、通过构造函数注入依赖的对象。
- **组装根**：只创建对象、接线和启动主循环，不写业务细节。
- **UiDispatcher**：后台线程到 Tk 主线程的安全队列；完成回调走 control 队列。
- **ProjectProfile**：按 `package.json` 的 `name` 识别 `@funnycups/luker`、`sillytavern` 或未知项目。清单丢失、不可读或格式错误均按未知项目处理。
- **RuntimeSession**：一次成功启动的受管进程及其项目、探测地址、浏览器地址、PWA 偏好与就绪事件。进程退出后失效。
- **READY**：当前受管进程仍存活，且同一会话已连续两次收到 HTTP 响应。
- **Job Object**：Windows 内核对象；`KILL_ON_JOB_CLOSE` 随句柄关闭终止子进程。
- **GPG `G`**：`git log --format='%G?'` 输出 `G` 表示签名有效。
- **onefile / `_MEIPASS`**：PyInstaller 单文件运行时资源解压目录。
- **物理/逻辑像素**：150% 下 1 逻辑 = 1.5 物理；Tk `winfo_*` 物理，CTk 几何和 `CTkImage(size)` 逻辑。
- **P2/P3**：P2 发布前应修；P3 维护性/可延后。
- **DEV/ADR/LSN/OPEN/TODO**：文档 ID；分配规则见 [`../devlog/README.md`](../devlog/README.md)。
- **GCL**：v3.4 前的旧 `.bat` 启动方式，已移除；兼容测试不代表重新引入。
- **方案 A**：固定 960×640、无座右铭的日志窗口布局；日志区当前为全宽，立绘面板代码保留但四套主题都不启用。

## 9.2 配置 schema

| 键 | JSON 类型 | 读取缺省值 | 说明 |
|---|---|---|---|
| `luker_path` | string | 回退旧键，仍缺失时为 `None` | Luker 或 SillyTavern 根目录，需含 `Start.bat` + `server.js` |
| `sillytavern_path` | string | 无 | 旧版兼容，写入新键后清理 |
| `use_pwa_mode` | bool | `false` | 沉浸应用模式 |
| `blur_enabled` | bool | 偏好为 `true` | 万象白不启用毛玻璃，保留用户偏好 |
| `close_behavior` | string | `"ask"` | `ask`/`tray`/`exit` |
| `theme` | string | `"keji_orange"` | `keji_orange`/`haji_purple`/`dagong_white`/`deepseek`；历史旧 ID 自动迁移 |
| `pwa_app_id` | string | `None` | Edge PWA App ID（可选） |
| `pwa_appx_family_name` | string | `None` | APPX PackageFamilyName（可选） |

`None` 表示 Python 读取接口未取得值。[示例配置](../../launcher_config.example.json) 中的空字符串是占位符。加载时 [`Config._normalize()`](../../luker_launcher/config.py) 丢弃未知键和类型错误的值，只对路径及 PWA 字段去除首尾空白，并丢弃处理后的空值。`theme` 先映射历史别名再检查白名单，`close_behavior` 直接检查白名单，两者均不去除首尾空白。

[手册目录](README.md) · [文档地图](../README.md)
