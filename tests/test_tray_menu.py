import unittest
from types import SimpleNamespace
from unittest.mock import patch

from luker_launcher.services.readiness import LukerState
from luker_launcher.theme import LOGO_STOPPED_COLOR
from luker_launcher.tray import menu as tray_menu
from luker_launcher.tray.menu import TrayMenu
from tests.support.widgets import FakeWidget


class BlurChangeTests(unittest.TestCase):
    def test_blur_change_applies_when_window_exists(self):
        window = object.__new__(TrayMenu)
        window.winfo_exists = lambda: True
        calls = []
        window._setup_blur = lambda: calls.append(True)

        window._on_blur_change(False)

        self.assertEqual(calls, [True])

    def test_blur_change_ignored_when_window_destroyed(self):
        window = object.__new__(TrayMenu)
        window.winfo_exists = lambda: False
        calls = []
        window._setup_blur = lambda: calls.append(True)

        window._on_blur_change(False)

        self.assertEqual(calls, [])

    def test_setup_blur_reads_config(self):
        window = object.__new__(TrayMenu)
        window.COLORS = {'bg': '#112233'}
        fake_config = SimpleNamespace(blur_enabled=False)

        with (
            patch.object(tray_menu, 'config', fake_config),
            patch.object(tray_menu, 'sync_window_blur') as sync_mock,
        ):
            window._setup_blur()

        sync_mock.assert_called_once_with(
            window,
            '#112233',
            enabled=False,
            window_alpha=0.92,
            tint_alpha=0xEE,
            context='托盘菜单',
        )


class HideTests(unittest.TestCase):
    def test_hide_cancels_animation_and_mouse_poll(self):
        menu = object.__new__(TrayMenu)
        menu._menu_animation_id = 'anim'
        menu._menu_animation_active = True
        menu._mouse_poll_id = 'poll'
        canceled: list[object] = []
        menu.after_cancel = canceled.append
        withdrawn: list[bool] = []
        menu.withdraw = lambda: withdrawn.append(True)

        menu.hide()

        self.assertEqual(canceled, ['anim', 'poll'])
        self.assertIsNone(menu._menu_animation_id)
        self.assertIsNone(menu._mouse_poll_id)
        self.assertFalse(menu._menu_animation_active)
        self.assertEqual(withdrawn, [True])


class MenuLogoStateTests(unittest.TestCase):
    def make_menu(self, state: LukerState) -> TrayMenu:
        menu = object.__new__(TrayMenu)
        menu._luker_state = state
        menu._menu_logo_bars = [FakeWidget() for _ in range(4)]
        menu._menu_logo_gray = True
        menu._menu_animation_id = None
        menu._menu_animation_active = False
        menu._animation_phase = 0.0
        menu.winfo_viewable = lambda: True
        menu.after = lambda _delay, _callback: 'job'
        return menu

    def test_stopped_sets_gray_and_stops_animation(self):
        menu = self.make_menu(LukerState.STOPPED)
        menu._menu_logo_gray = False

        menu._animate_menu()

        for bar in menu._menu_logo_bars:
            self.assertEqual(bar.options['fg_color'], LOGO_STOPPED_COLOR)
        self.assertFalse(menu._menu_animation_active)
        self.assertIsNone(menu._menu_animation_id)

    def test_ready_animates_with_shared_glow_color(self):
        menu = self.make_menu(LukerState.READY)

        with patch.object(tray_menu, 'logo_bar_glow_color', return_value='#123456'):
            menu._start_menu_animation()

        for bar in menu._menu_logo_bars:
            self.assertEqual(bar.options['fg_color'], '#123456')
        self.assertEqual(menu._menu_animation_id, 'job')
        self.assertTrue(menu._menu_animation_active)

    def make_toggle_menu(self, state: LukerState) -> TrayMenu:
        menu = self.make_menu(state)
        menu.COLORS = {
            'text': '#666666',
            'text_dim': '#111111',
            'error': '#222222',
            'success': '#333333',
            'accent': '#444444',
            'text_muted': '#555555',
        }
        menu.menu_items = {'luker_toggle': {'btn': FakeWidget()}}
        menu.winfo_viewable = lambda: False
        self.enterContext(
            patch.object(tray_menu, 'menu_icon', lambda kind, color, **_kwargs: f'{kind}:{color}')
        )
        return menu

    def test_set_ready_updates_toggle_text_and_icon(self):
        menu = self.make_toggle_menu(LukerState.STOPPED)
        menu.set_luker_state(LukerState.READY)

        button = menu.menu_items['luker_toggle']['btn']
        self.assertEqual(button.options['text'], '停止 Luker')
        self.assertEqual(button.options['image'], 'stop:#666666')
        self.assertEqual(button.options['text_color'], '#222222')
        self.assertTrue(menu._is_running)

    def test_set_stopped_updates_toggle_text_and_icon(self):
        menu = self.make_toggle_menu(LukerState.READY)
        menu.set_luker_state(LukerState.STOPPED)

        button = menu.menu_items['luker_toggle']['btn']
        self.assertEqual(button.options['text'], '启动 Luker')
        self.assertEqual(button.options['image'], 'play:#666666')
        self.assertEqual(button.options['text_color'], '#333333')
        self.assertFalse(menu._is_running)

    def test_restart_button_follows_running_state(self):
        menu = self.make_toggle_menu(LukerState.READY)
        restart = FakeWidget()
        menu.menu_items['restart'] = {'btn': restart}

        menu.set_luker_state(LukerState.STOPPED)
        self.assertEqual(restart.options['state'], 'disabled')
        self.assertEqual(restart.options['image'], 'refresh:#555555')
        self.assertEqual(restart.options['text_color'], '#555555')
        self.assertEqual(restart.options['text_color_disabled'], '#555555')

        menu.set_luker_state(LukerState.READY)
        self.assertEqual(restart.options['state'], 'normal')
        self.assertEqual(restart.options['image'], 'refresh:#666666')
        self.assertEqual(restart.options['text_color'], '#444444')


class NativeBindingTests(unittest.TestCase):
    def make_menu(self) -> TrayMenu:
        menu = object.__new__(TrayMenu)
        menu.winfo_id = lambda: 10
        return menu

    def test_set_no_activate_sets_toolwindow_and_noactivate(self):
        menu = self.make_menu()

        with patch.object(tray_menu.win32_api, 'user32') as user32:
            user32.GetParent.return_value = 20
            user32.GetWindowLongW.return_value = TrayMenu.WS_EX_TOOLWINDOW
            menu._set_no_activate(True)

        user32.GetParent.assert_called_once_with(10)
        user32.GetWindowLongW.assert_called_once_with(20, TrayMenu.GWL_EXSTYLE)
        user32.SetWindowLongW.assert_called_once_with(
            20,
            TrayMenu.GWL_EXSTYLE,
            TrayMenu.WS_EX_TOOLWINDOW | TrayMenu.WS_EX_NOACTIVATE,
        )

    def test_set_no_activate_can_enable_activation(self):
        menu = self.make_menu()

        with patch.object(tray_menu.win32_api, 'user32') as user32:
            user32.GetParent.return_value = 20
            user32.GetWindowLongW.return_value = (
                TrayMenu.WS_EX_TOOLWINDOW | TrayMenu.WS_EX_NOACTIVATE
            )
            menu._set_no_activate(False)

        user32.SetWindowLongW.assert_called_once_with(
            20,
            TrayMenu.GWL_EXSTYLE,
            TrayMenu.WS_EX_TOOLWINDOW,
        )

    def test_foreground_handle_is_read_through_declared_binding(self):
        menu = self.make_menu()

        with patch.object(tray_menu.win32_api, 'user32') as user32:
            user32.GetForegroundWindow.return_value = 0x123456789
            self.assertEqual(menu._get_foreground(), 0x123456789)

    def test_set_foreground_attaches_to_foreground_thread(self):
        menu = self.make_menu()

        with (
            patch.object(tray_menu.win32_api, 'user32') as user32,
            patch.object(tray_menu.win32_api, 'kernel32') as kernel32,
        ):
            user32.GetForegroundWindow.side_effect = [111, 222]
            user32.GetWindowThreadProcessId.return_value = 333
            kernel32.GetCurrentThreadId.return_value = 444
            user32.AttachThreadInput.return_value = 1
            user32.SetForegroundWindow.return_value = 1

            self.assertTrue(menu._set_foreground(999))

        user32.GetWindowThreadProcessId.assert_called_once_with(222, None)
        user32.AttachThreadInput.assert_any_call(444, 333, True)
        user32.AttachThreadInput.assert_any_call(444, 333, False)
        user32.SetForegroundWindow.assert_called_once_with(999)

    def test_set_foreground_skips_work_when_already_foreground(self):
        menu = self.make_menu()

        with patch.object(tray_menu.win32_api, 'user32') as user32:
            user32.GetForegroundWindow.return_value = 999
            self.assertTrue(menu._set_foreground(999))

        user32.SetForegroundWindow.assert_not_called()

    def test_restore_foreground_checks_window_state(self):
        menu = self.make_menu()
        menu._previous_foreground = 555
        restored: list[int] = []
        menu._set_foreground = restored.append

        with patch.object(tray_menu.win32_api, 'user32') as user32:
            user32.IsWindow.return_value = 1
            user32.IsWindowVisible.return_value = 1
            menu._restore_foreground()

        user32.IsWindow.assert_called_once_with(555)
        user32.IsWindowVisible.assert_called_once_with(555)
        self.assertEqual(restored, [555])
        self.assertEqual(menu._previous_foreground, 0)


if __name__ == '__main__':
    unittest.main()
