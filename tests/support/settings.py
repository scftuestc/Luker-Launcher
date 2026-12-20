"""使用真实设置窗口初始化和版本区渲染，替换 Tk 与本机环境。"""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from luker_launcher.theme import get_theme_colors
from luker_launcher.ui import settings_window
from luker_launcher.ui.dpi import MonitorInfo
from luker_launcher.ui.settings_window import SettingsWindow
from tests.support.widgets import FakeWidget


class StringVar:
    def __init__(self, *, master, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class Control(FakeWidget):
    def __init__(self, *args, **options):
        super().__init__()
        self.options.update(options)

    def pack(self, **options):
        pass

    def pack_propagate(self, enabled):
        pass

    def invoke(self):
        if self.options.get("state") == "disabled":
            raise AssertionError("控件已禁用")
        if "variable" in self.options:
            self.options["variable"].set(self.options["value"])
        self.options["command"]()


def make_settings_window(case: TestCase, **callbacks) -> SettingsWindow:
    """保留版本区按钮、单选项和状态文字的实际接线，不创建图形窗口。"""
    config = Mock(
        theme_name="keji_orange", blur_enabled=False, close_behavior="ask", luker_path=None
    )
    config.get_theme_colors.return_value = get_theme_colors(config.theme_name)
    case.enterContext(patch.object(settings_window.ctk.CTkToplevel, "__init__", return_value=None))
    case.enterContext(patch.object(settings_window.tk, "StringVar", StringVar))
    case.enterContext(
        patch.multiple(
            settings_window,
            config=config,
            ctk=SimpleNamespace(
                CTkFrame=Control, CTkLabel=Control, CTkRadioButton=Control, CTkFont=dict
            ),
            make_button=Control,
            menu_icon=Mock(),
            section_icon=Mock(),
            ElevatedSurface=Mock(),
            get_ui_font=Mock(return_value="Segoe UI"),
            get_monitor_info=Mock(return_value=MonitorInfo(0, 0, 1920, 1040, 96)),
            sync_window_scaling=Mock(return_value=1.0),
            discard_window_scaling=Mock(),
            apply_window_rounding=Mock(),
        )
    )
    case.enterContext(
        patch.multiple(
            SettingsWindow,
            _build_ui=lambda window: window._build_luker_section(window),
            title=Mock(),
            resizable=Mock(),
            geometry=Mock(),
            overrideredirect=Mock(),
            attributes=Mock(),
            configure=Mock(),
            bind=Mock(),
            after=Mock(),
            after_cancel=Mock(),
            update=Mock(),
        )
    )
    return SettingsWindow(Mock(), **callbacks)
