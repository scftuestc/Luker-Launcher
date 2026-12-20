# 术语与附录

> `HB-07`，旧 §9。DEV、版本和提交位置从 [`../devlog/INDEX.md`](../devlog/INDEX.md) 查询，不在此复制提交清单。

<a id="sec-9"></a>

## 9.1 术语

- **Coordinator**：只负责一类业务流程、通过构造函数注入依赖的对象。
- **组装根**：只创建对象、接线和启动主循环，不写业务细节。
- **UiDispatcher**：后台线程到 Tk 主线程的安全队列；完成回调走 control 队列。
- **ProjectProfile** 表示按包名识别的项目类型，包括 Luker、SillyTavern 和未知项目。
- **RuntimeSession** 保存一次受管启动的快照与就绪事件，进程退出后失效。
- **READY** 表示已确认当前会话的受管服务正在监听。项目识别、会话与就绪判定见[关键流程](02-architecture.md#runtime-flow)。
- **Job Object**：Windows 内核对象；`KILL_ON_JOB_CLOSE` 随句柄关闭终止子进程。
- **GPG `G`**：`git log --format='%G?'` 输出 `G` 表示签名有效。
- **onefile / `_MEIPASS`**：PyInstaller 单文件运行时资源解压目录。
- **物理/逻辑像素**：150% 下 1 逻辑 = 1.5 物理；Tk `winfo_*` 物理，CTk 几何和 `CTkImage(size)` 逻辑。
- **P2/P3**：P2 发布前应修；P3 维护性/可延后。
- **DEV/ADR/LSN/OPEN/TODO**：文档 ID；分配规则见 [`../devlog/README.md`](../devlog/README.md)。
- 旧日志中的 **GCL** 指已移除的 `.bat` 启动方式（[ADR-08](03-decisions.md#adr-08)），**方案 A** 指无座右铭的固定尺寸日志窗口，布局见[主题与窗口](02-architecture.md#theme-window)。

<a id="config-schema"></a>
## 9.2 配置 schema

| 键 | JSON 类型 | 读取缺省值 | 说明 |
|---|---|---|---|
| `luker_path` | string | 回退旧键，仍缺失时为 `None` | Luker 或 SillyTavern 根目录，需含 `Start.bat` + `server.js` |
| `sillytavern_path` | string | 无 | 旧版兼容，写入新键后清理 |
| `use_pwa_mode` | bool | `false` | 沉浸应用模式 |
| `blur_enabled` | bool | 偏好为 `true` | 万象白不启用毛玻璃，保留用户偏好 |
| `close_behavior` | string | `"ask"` | `ask`/`tray`/`exit` |
| `theme` | string | `"keji_orange"` | `keji_orange`（克己橙）、`haji_purple`（哈基紫）、`dagong_white`（万象白）、`deepseek`（无忧蓝） |
| `pwa_app_id` | string | `None` | Edge PWA App ID（可选） |
| `pwa_appx_family_name` | string | `None` | APPX PackageFamilyName（可选） |

`None` 表示 Python 读取接口未取得值。[示例配置](../../launcher_config.example.json) 中的空字符串是占位符。加载时 [`Config._normalize()`](../../luker_launcher/config.py) 丢弃未知键和类型错误的值，只对路径及 PWA 字符串去除首尾空白，并丢弃处理后的空值。

`theme` 先按 [`LEGACY_THEME_ALIASES`](../../luker_launcher/theme.py) 映射旧 ID，再检查白名单。未知 ID（包括 `jingfen_purple`）回退到默认主题。`close_behavior` 直接检查白名单，两者均不去除首尾空白。

[手册目录](README.md) · [文档地图](../README.md)
