"""设置窗口的配置联动、主题保留、托盘入口和显示器适配。"""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, PropertyMock, call, patch

from luker_launcher.application import launcher as launcher_app
from luker_launcher.application.launcher import LukerLauncher
from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.services.readiness import LukerState
from luker_launcher.services.version_models import VersionCheck
from luker_launcher.theme import get_theme_colors
from luker_launcher.ui import dpi as dpi_module
from luker_launcher.ui import settings_window
from luker_launcher.ui.dpi import MonitorInfo
from tests.support.settings import make_settings_window
from tests.support.versions import local_version


class SettingsInteractionTests(unittest.TestCase):
    def setUp(self):
        self.window = make_settings_window(self)
        self.config = settings_window.config

    def test_toggle_writes_config_and_repaints(self):
        window = self.window
        window.blur_switch = Mock()
        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                window.update.reset_mock()
                window.blur_switch.get.return_value = int(enabled)
                window._on_blur_toggle()
                self.assertIs(self.config.blur_enabled, enabled)
                window.update.assert_called_once_with()

    def test_blur_change_updates_switch_and_reapplies_blur(self):
        window = self.window
        window.blur_switch = Mock()
        changed = self.config.add_blur_change_callback.call_args.args[0]
        with patch.object(window, "_setup_blur") as apply:
            changed(True)
            window.blur_switch.select.assert_called_once_with()
            changed(False)
            window.blur_switch.deselect.assert_called_once_with()
            self.assertEqual(apply.call_count, 2)

    def test_blur_change_without_switch_still_applies(self):
        with patch.object(self.window, "_setup_blur") as apply:
            self.window._on_blur_change(True)
            apply.assert_called_once_with()

    def test_close_behavior_selection_writes_config(self):
        for value in ("tray", "exit", "ask"):
            with self.subTest(value=value):
                self.window._on_close_behavior_change(value)
                self.assertEqual(self.config.close_behavior, value)

    def test_config_callback_updates_close_behavior(self):
        changed = self.config.add_close_behavior_change_callback.call_args.args[0]
        changed("tray")
        self.assertEqual(self.window._close_behavior_var.get(), "tray")

    def test_config_callback_without_variable_is_ignored(self):
        variable = self.window._close_behavior_var
        del self.window._close_behavior_var
        self.window._on_close_behavior_config_change("exit")
        self.assertEqual(variable.get(), "ask")

    def test_destroy_cancels_highlights_and_pending_fades(self):
        window = self.window
        first, second = Mock(), Mock()
        window._theme_highlights = [first, second]
        window._update_button_job = "fade"
        blur_job = window._blur_job

        window._on_destroy(SimpleNamespace(widget=window))

        first.cancel.assert_called_once_with()
        second.cancel.assert_called_once_with()
        self.assertEqual(window._theme_highlights, [])
        window.after_cancel.assert_has_calls([call("fade"), call(blur_job)], any_order=True)
        self.assertIsNone(window._update_button_job)
        self.assertIsNone(window._blur_job)

    def test_destroy_unregisters_and_ignores_late_config_callbacks(self):
        window = self.window
        blur = self.config.add_blur_change_callback.call_args.args[0]
        close = self.config.add_close_behavior_change_callback.call_args.args[0]
        window._on_destroy(SimpleNamespace(widget=window))
        self.config.remove_blur_change_callback.assert_called_once_with(blur)
        self.config.remove_close_behavior_change_callback.assert_called_once_with(close)
        with patch.object(window, "_setup_blur") as apply:
            blur(False)
            close("exit")
            apply.assert_not_called()
            self.assertEqual(window._close_behavior_var.get(), "ask")

    def test_setup_blur_is_skipped_after_destroy(self):
        window = self.window
        window._on_destroy(SimpleNamespace(widget=window))
        with patch.object(settings_window, "sync_window_blur") as sync:
            window._setup_blur()
        sync.assert_not_called()
        self.assertIsNone(window._blur_job)

    def test_only_a_different_preset_writes_the_theme(self):
        theme = PropertyMock(return_value="keji_orange")
        with patch.object(type(self.config), "theme_name", theme, create=True):
            self.window._select_theme("keji_orange")
            self.window._select_theme("not-a-theme")
            self.window._select_theme("dagong_white")
        writes = [item.args for item in theme.call_args_list if item.args]
        self.assertEqual(writes, [("dagong_white",)])

    def test_configure_events_are_coalesced(self):
        window = self.window
        scheduled = []
        window.after_idle = scheduled.append
        event = SimpleNamespace(widget=window)
        with patch.object(window, "_fit_to_current_monitor") as fit:
            window._on_configure(event)
            window._on_configure(event)
            self.assertEqual(len(scheduled), 1)
            scheduled.pop()()
            fit.assert_called_once_with()
            window._on_configure(event)
            self.assertEqual(len(scheduled), 1)

    def test_theme_change_uses_shared_transition(self):
        window = self.window
        changed = self.config.add_theme_change_callback.call_args.args[0]
        current = window.COLORS
        with patch.object(window._theme_transition, "start") as start:
            changed({"bg": "#111111"})
            changed({"bg": "#222222"})
            self.assertEqual(
                start.call_args_list,
                [
                    call(current, {"bg": "#111111"}),
                    call(current, {"bg": "#222222"}),
                ],
            )

    def test_color_frame_preserves_widgets_and_selected_channel(self):
        window = self.window
        path, channel, update = window.path_label, window._commit_radio, window._update_button
        channel.invoke()
        colors = get_theme_colors("dagong_white")

        window._apply_theme_colors(colors)

        self.assertIs(window.path_label, path)
        self.assertIs(window._commit_radio, channel)
        self.assertIs(window._update_button, update)
        self.assertEqual(window._update_channel_var.get(), "commit")
        self.assertIs(window.COLORS, colors)
        window.configure.assert_called_with(fg_color=colors["bg"])
        self.assertEqual(path.options["text_color"], colors["text_muted"])
        self.assertEqual(window._version_status.options["text_color"], colors["text_muted"])
        self.assertEqual(update.options["border_color"], colors["border"])

    def test_pwa_description_is_useful(self):
        self.assertNotIn("打开浏览器时将使用 PWA 模式", settings_window.PWA_DESCRIPTION)
        self.assertIn("PWA", settings_window.PWA_DESCRIPTION)
        self.assertIn("Edge", settings_window.PWA_DESCRIPTION)
        self.assertIn("\n", settings_window.PWA_DESCRIPTION)

    def test_theme_refresh_repaints_internal_background(self):
        frame = Mock()

        settings_window.apply_scroll_frame_palette(
            frame,
            {'border': '#112233', 'accent': '#445566'},
        )

        frame.configure.assert_called_once_with(
            fg_color='transparent',
            scrollbar_button_color='#112233',
            scrollbar_button_hover_color='#445566',
        )


class SettingsWindowTests(unittest.TestCase):
    def setUp(self):
        self.create = self.enterContext(patch.object(launcher_app, "SettingsWindow"))
        self.create.return_value.is_alive.return_value = True
        self.launcher = launcher = object.__new__(LukerLauncher)
        launcher._lifecycle = LifecycleState()
        launcher._update = Mock(checking=False)
        launcher._update.current_check.return_value = None
        launcher.log_window = Mock()
        launcher.settings_window = None
        launcher._tray_anchor = (100, 200)

    def test_open_passes_cached_check_to_new_window(self):
        launcher = self.launcher
        cached = VersionCheck("C:/Luker", local_version(), None, None)
        launcher._update.current_check.return_value = cached
        launcher._update.checking = True

        launcher._open_settings_window()

        self.assertIs(self.create.call_args.kwargs["initial_version_check"], cached)
        self.assertTrue(self.create.call_args.kwargs["initial_version_checking"])

    def test_open_uses_tray_anchor_and_reuses_alive_window_without_cache(self):
        launcher = self.launcher
        launcher._open_settings_window()
        launcher._open_settings_window()

        self.create.assert_called_once_with(
            launcher.log_window,
            anchor_point=(100, 200),
            on_close=launcher._on_settings_closed,
            on_check_luker_update=launcher._update.request_check,
            on_apply_luker_update=launcher._update.apply_update_target,
            on_luker_path_changed=launcher._update.path_changed,
            initial_version_check=None,
            initial_version_checking=False,
        )
        self.assertIs(launcher.settings_window, self.create.return_value)
        self.assertEqual(launcher.settings_window.focus_force.call_count, 2)

    def test_closed_window_is_recreated(self):
        launcher = self.launcher
        first, second = Mock(), Mock()
        self.create.side_effect = [first, second]
        launcher._open_settings_window()
        first.is_alive.return_value = False
        launcher._tray_anchor = (300, 400)
        launcher._open_settings_window()

        self.assertIs(launcher.settings_window, second)
        self.assertEqual(self.create.call_args.kwargs["anchor_point"], (300, 400))

    def test_close_callback_clears_reference(self):
        self.launcher._open_settings_window()
        self.create.call_args.kwargs["on_close"]()
        self.assertIsNone(self.launcher.settings_window)

    def test_exiting_does_not_open_window(self):
        self.launcher._lifecycle.exiting = True
        self.launcher._open_settings_window()
        self.create.assert_not_called()

    def test_show_tray_menu_stores_anchor(self):
        launcher = self.launcher
        launcher.tray_menu = Mock()
        launcher.log_window.is_visible.return_value = False
        launcher._status = Mock()
        launcher._status.current_state.return_value = LukerState.READY

        launcher._show_tray_menu(12, 34)
        launcher._open_settings_window()

        launcher.tray_menu.show_at.assert_called_once_with(12, 34, 0)
        self.assertEqual(self.create.call_args.kwargs["anchor_point"], (12, 34))


class SettingsMonitorFitTests(unittest.TestCase):
    def setUp(self):
        self.window = window = make_settings_window(self)
        window.winfo_exists = lambda: True
        window.winfo_id = lambda: 1
        window.winfo_x = lambda: 1800
        window.winfo_y = lambda: 900
        window.geometry = Mock()
        window.minsize = Mock()
        window.maxsize = Mock()

    def test_refits_only_when_monitor_signature_changes(self):
        window = self.window
        monitor = MonitorInfo(0, 0, 1366, 728, 144)
        with (
            patch.object(dpi_module, "get_monitor_info", return_value=monitor),
            patch.object(dpi_module, "sync_window_scaling", return_value=1.5) as sync,
        ):
            window._fit_to_current_monitor()

        sync.assert_called_once()
        window.geometry.assert_called_once_with("600x464+458+24")
        window.minsize.assert_not_called()
        window.maxsize.assert_not_called()
        self.assertEqual(window._monitor_signature, monitor.signature())

    def test_same_monitor_is_a_noop(self):
        window = self.window
        monitor = MonitorInfo(0, 0, 1920, 1040, 96)
        with (
            patch.object(dpi_module, "get_monitor_info", return_value=monitor),
            patch.object(dpi_module, "sync_window_scaling") as sync,
        ):
            window._fit_to_current_monitor()

        sync.assert_not_called()
        window.geometry.assert_not_called()


if __name__ == "__main__":
    unittest.main()
