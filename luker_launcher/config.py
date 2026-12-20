"""启动器配置读写与路径校验。"""

import contextlib
import json
import logging
import os
from collections.abc import Callable
from functools import cached_property
from pathlib import Path
from typing import Any

from luker_launcher.endpoints import DEFAULT_PORT as DEFAULT_PORT
from luker_launcher.endpoints import (
    ServerAddress,
    configured_port,
    read_address_fields,
    resolve_server,
)
from luker_launcher.paths import get_app_dir
from luker_launcher.project import ProjectProfile, detect_project
from luker_launcher.theme import (
    DEFAULT_THEME,
    LEGACY_THEME_ALIASES,
    PRESET_THEMES,
    theme_supports_blur,
)
from luker_launcher.theme import get_theme_colors as _get_theme_colors

logger = logging.getLogger(__name__)


# 修改版本号时同步更新 version_info.txt；tests/test_version.py 会校验一致性
APP_VERSION = "5.0"

# 点击日志窗口关闭按钮时的行为：每次询问 / 隐藏到托盘 / 退出程序
CLOSE_BEHAVIORS = ('ask', 'tray', 'exit')
DEFAULT_CLOSE_BEHAVIOR = 'ask'

# 配置文件允许的键和类型；读取时统一过滤，避免手改配置导致运行时类型错误
_STRING_KEYS = (
    "luker_path",
    "sillytavern_path",
    "pwa_app_id",
    "pwa_appx_family_name",
)
_BOOL_KEYS = ("use_pwa_mode", "blur_enabled")


def _is_regular_file(path: Path) -> bool:
    """判断路径是否为普通文件；不可访问或非法路径一律视为无效。"""
    try:
        return path.is_file()
    except (OSError, ValueError):
        return False


def _file_signature(path: Path) -> tuple[int, int] | None:
    """返回文件的 (mtime_ns, size)；不存在或不可访问时返回 None。"""
    try:
        stat = path.stat()
    except (OSError, ValueError):
        return None
    return stat.st_mtime_ns, stat.st_size


def _remove_callback[T](
    callbacks: list[Callable[[T], None]], callback: Callable[[T], None]
) -> None:
    with contextlib.suppress(ValueError):
        callbacks.remove(callback)


def _notify[T](callbacks: list[Callable[[T], None]], value: T, label: str) -> None:
    for callback in callbacks:
        try:
            callback(value)
        except Exception:
            logger.exception("%s回调执行失败", label)


class Config:
    """launcher_config.json 的读写与主题/毛玻璃/关闭行为变更通知。"""

    CONFIG_FILE = "launcher_config.json"

    def __init__(self, config_path: Path | None = None) -> None:
        self.config_path = (
            Path(config_path) if config_path is not None else get_app_dir() / self.CONFIG_FILE
        )
        self._load_error: str | None = None
        # 一次替换整份缓存，避免不同项目的文件签名和解析结果错配。
        self._address_cache: tuple[str, tuple[int, int] | None, dict[str, str]] | None = None
        self._port_warning_key: tuple[str, type[BaseException]] | None = None
        self._theme_change_callbacks: list[Callable[[dict[str, str]], None]] = []
        self._blur_change_callbacks: list[Callable[[bool], None]] = []
        self._close_behavior_callbacks: list[Callable[[str], None]] = []

    @cached_property
    def _config(self) -> dict[str, Any]:
        """首次使用时读取一次，导入模块和创建实例均不访问用户配置。"""
        if not self.config_path.exists():
            return {}

        try:
            # utf-8-sig 同时接受普通 UTF-8 和带 BOM 的文件
            with open(self.config_path, encoding='utf-8-sig') as f:
                data = json.load(f)
        except (OSError, UnicodeError, json.JSONDecodeError) as e:
            self._load_error = f"读取配置失败，使用默认配置: {e}"
            return {}

        if not isinstance(data, dict):
            self._load_error = "配置文件内容不是对象，使用默认配置"
            return {}

        return self._normalize(data)

    @property
    def load_error(self) -> str | None:
        """返回尚未上报的配置读取错误。"""
        _ = self._config  # 启动时可能先检查读取错误，再访问其他属性。
        return self._load_error

    def report_load_error(self) -> bool:
        """在日志系统初始化后补报配置读取错误；只输出一次。"""
        error = self.load_error
        if error is None:
            return False
        self._load_error = None
        logger.warning("%s", error)
        return True

    @staticmethod
    def _normalize(data: dict[str, Any]) -> dict[str, Any]:
        """只保留已知键，并丢弃类型不正确的值。"""
        normalized: dict[str, Any] = {}

        for key in _STRING_KEYS:
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                normalized[key] = value.strip()

        for key in _BOOL_KEYS:
            value = data.get(key)
            if isinstance(value, bool):
                normalized[key] = value

        theme = data.get('theme')
        if isinstance(theme, str):
            theme = LEGACY_THEME_ALIASES.get(theme, theme)
            if theme in PRESET_THEMES:
                normalized['theme'] = theme

        close_behavior = data.get('close_behavior')
        if isinstance(close_behavior, str) and close_behavior in CLOSE_BEHAVIORS:
            normalized['close_behavior'] = close_behavior

        return normalized

    def _save_config(self) -> bool:
        """原子写入配置，避免写到一半崩溃时留下损坏的 JSON。"""
        temp_path = self.config_path.with_name(self.config_path.name + ".tmp")
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(temp_path, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_path, self.config_path)
            return True
        except (OSError, UnicodeError) as e:
            logger.error("保存配置失败: %s", e)
            with contextlib.suppress(OSError):
                temp_path.unlink(missing_ok=True)
            return False

    def add_theme_change_callback(self, callback: Callable[[dict[str, str]], None]) -> None:
        self._theme_change_callbacks.append(callback)

    def remove_theme_change_callback(self, callback: Callable[[dict[str, str]], None]) -> None:
        _remove_callback(self._theme_change_callbacks, callback)

    def add_blur_change_callback(self, callback: Callable[[bool], None]) -> None:
        self._blur_change_callbacks.append(callback)

    def remove_blur_change_callback(self, callback: Callable[[bool], None]) -> None:
        _remove_callback(self._blur_change_callbacks, callback)

    def add_close_behavior_change_callback(self, callback: Callable[[str], None]) -> None:
        self._close_behavior_callbacks.append(callback)

    def remove_close_behavior_change_callback(self, callback: Callable[[str], None]) -> None:
        _remove_callback(self._close_behavior_callbacks, callback)

    @property
    def theme_name(self) -> str:
        name = self._config.get('theme', DEFAULT_THEME)
        return LEGACY_THEME_ALIASES.get(name, name)

    @theme_name.setter
    def theme_name(self, name: str) -> None:
        name = LEGACY_THEME_ALIASES.get(name, name)
        if name in PRESET_THEMES:
            self._config['theme'] = name
            self._save_config()
            _notify(self._theme_change_callbacks, self.get_theme_colors(), "主题")

    def get_theme_colors(self) -> dict[str, str]:
        return _get_theme_colors(self.theme_name)

    @property
    def use_pwa_mode(self) -> bool:
        """是否使用沉浸应用模式（PWA）打开浏览器（标题栏颜色跟随 Luker 主题）"""
        return bool(self._config.get('use_pwa_mode', False))

    @use_pwa_mode.setter
    def use_pwa_mode(self, value: bool) -> None:
        self._config['use_pwa_mode'] = bool(value)
        self._save_config()

    @property
    def blur_available(self) -> bool:
        """当前主题是否提供毛玻璃效果。"""
        return theme_supports_blur(self.theme_name)

    @property
    def blur_preferred(self) -> bool:
        """用户保存的毛玻璃偏好；不随当前主题是否支持而改变。"""
        return bool(self._config.get('blur_enabled', True))

    @property
    def blur_enabled(self) -> bool:
        """是否启用窗口毛玻璃与半透明效果；万象白主题固定关闭。"""
        return self.blur_available and self.blur_preferred

    @blur_enabled.setter
    def blur_enabled(self, value: bool) -> None:
        self._config['blur_enabled'] = bool(value)
        self._save_config()
        _notify(self._blur_change_callbacks, self.blur_enabled, "毛玻璃配置")

    @property
    def close_behavior(self) -> str:
        """点击日志窗口关闭按钮时的行为：ask / tray / exit。"""
        value = self._config.get('close_behavior', DEFAULT_CLOSE_BEHAVIOR)
        return value if value in CLOSE_BEHAVIORS else DEFAULT_CLOSE_BEHAVIOR

    @close_behavior.setter
    def close_behavior(self, value: str) -> None:
        if value not in CLOSE_BEHAVIORS:
            return
        self._config['close_behavior'] = value
        self._save_config()
        _notify(self._close_behavior_callbacks, self.close_behavior, "关闭窗口行为")

    @property
    def pwa_app_id(self) -> str | None:
        """Edge PWA 应用 ID（可选，用于 --app-id 启动模式）

        在安装 Luker PWA 的 Edge 配置文件（如 Default 或 Profile 1）下查看
        %LOCALAPPDATA%\\Microsoft\\Edge\\User Data\\<配置文件>\\Web Applications。
        若应用目录名带有 _crx_ 前缀，填写前缀后的应用 ID。
        """
        return self._config.get('pwa_app_id')

    @pwa_app_id.setter
    def pwa_app_id(self, value: str) -> None:
        self._config['pwa_app_id'] = value
        self._save_config()

    @property
    def pwa_appx_family_name(self) -> str | None:
        """已安装 Luker PWA 的 APPX PackageFamilyName（可选）

        形如 "127.0.0.1-XXXXXXXX_xxxxxxxxxxxxx"。
        可通过 PowerShell 命令 Get-AppxPackage -Name '127.0.0.1-*' 查询。
        不配置时会自动按 DisplayName 发现已安装的 Luker PWA。
        """
        return self._config.get('pwa_appx_family_name')

    @pwa_appx_family_name.setter
    def pwa_appx_family_name(self, value: str) -> None:
        self._config['pwa_appx_family_name'] = value
        self._save_config()

    @property
    def luker_path(self) -> str | None:
        path = self._config.get('luker_path')
        if path:
            return path
        # 兼容旧版 SillyTavern 启动器遗留下来的配置文件
        return self._config.get('sillytavern_path')

    @luker_path.setter
    def luker_path(self, path: str) -> None:
        self._config['luker_path'] = path
        # 写入新键后清理旧键，避免歧义
        self._config.pop('sillytavern_path', None)
        self._save_config()

    def _address_fields(self) -> dict[str, str]:
        path = self.luker_path
        if not path:
            return {}
        config_yaml = Path(path) / "config.yaml"
        cache_path = os.path.abspath(config_yaml)
        signature = _file_signature(config_yaml)
        cached = self._address_cache
        if cached and cached[:2] == (cache_path, signature):
            return cached[2]
        try:
            fields = read_address_fields(config_yaml.read_text(encoding="utf-8-sig"))
            self._port_warning_key = None
        except (OSError, UnicodeError, ValueError) as error:
            fields = {}
            warning_key = (cache_path, type(error))
            if self._port_warning_key != warning_key:
                self._port_warning_key = warning_key
                logger.warning("读取项目 config.yaml 失败，使用默认地址和端口: %s", error)
        self._address_cache = (cache_path, signature, fields)
        return fields

    def get_server_port(self) -> int:
        """仅返回配置文件顶层端口，不使用环境变量或浏览器端口。"""
        return configured_port(self._address_fields())

    def get_server_options(self, project: ProjectProfile) -> tuple[int | None, ServerAddress]:
        return resolve_server(self._address_fields(), project)

    def get_browser_target(self) -> tuple[ProjectProfile, str | None]:
        """没有受管实例时，按当前项目的配置和环境变量打开。"""
        path = self.luker_path
        project = detect_project(Path(path)) if path else ProjectProfile.UNKNOWN
        port, address = self.get_server_options(project)
        return project, address.browser_url(port) if port is not None else None

    def get_server_url(self) -> str | None:
        return self.get_browser_target()[1]

    def is_valid_luker_path(self, path: str | None) -> bool:
        if not path:
            return False
        p = Path(path)
        start_bat = p / "Start.bat"
        server_js = p / "server.js"
        return _is_regular_file(start_bat) and _is_regular_file(server_js)


config = Config()
