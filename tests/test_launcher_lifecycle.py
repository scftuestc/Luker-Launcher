import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from luker_launcher.application import launcher as launcher_app
from luker_launcher.application.launcher import LukerLauncher
from luker_launcher.application.lifecycle_state import LifecycleState


class LauncherShutdownTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.object(launcher_app, "ensure_luker_path_configured", return_value=True)
        )
        app = self.launcher = LukerLauncher()
        app.log_window = Mock()
        app.tray_icon = Mock()
        app._create_log_window = Mock()
        app._create_tray_icon = Mock()
        app._create_tray_menu = Mock()
        app._process.ensure_manager = Mock()
        app._process.start = Mock()
        app._process.stop_all = Mock()
        app._status.start = Mock()
        app._status.stop = Mock()

    def assert_shutdown(self):
        app = self.launcher
        app._process.start.assert_called_once_with(
            on_started=app._browser.schedule_auto_open_if_needed
        )
        self.assertTrue(app._lifecycle.exiting)
        self.assertFalse(app._running)
        app._process.stop_all.assert_called_once_with()
        app._status.stop.assert_called_once_with()
        self.assertFalse(app._ui.active)
        app.tray_icon.stop.assert_called_once_with()

    def test_unexpected_mainloop_return_stops_process(self):
        self.launcher.run()

        self.assert_shutdown()

    def test_mainloop_error_stops_process_and_propagates(self):
        self.launcher.log_window.mainloop.side_effect = tk.TclError("mainloop")

        with self.assertRaisesRegex(tk.TclError, "mainloop"):
            self.launcher.run()

        self.assert_shutdown()

    def test_startup_error_after_process_start_still_stops_process(self):
        self.launcher.log_window.hide.side_effect = RuntimeError("startup")

        with self.assertRaisesRegex(RuntimeError, "startup"):
            self.launcher.run()

        self.launcher.log_window.mainloop.assert_not_called()
        self.assert_shutdown()


class FakeWindow:
    def __init__(self, exists: bool = True, raises: bool = False) -> None:
        self.exists = exists
        self.raises = raises
        self.calls: list[tuple[int, object]] = []
        self.quit_called = False

    def winfo_exists(self) -> bool:
        if self.raises:
            raise tk.TclError("destroyed")
        return self.exists

    def after(self, delay: int, callback: object) -> str:
        self.calls.append((delay, callback))
        return "job"

    def quit(self) -> None:
        self.quit_called = True


class UiScheduleTests(unittest.TestCase):
    @staticmethod
    def make_launcher(window: FakeWindow | None) -> LukerLauncher:
        launcher = object.__new__(LukerLauncher)
        launcher.log_window = window
        return launcher

    def test_schedules_on_existing_window(self):
        window = FakeWindow()
        launcher = self.make_launcher(window)

        def callback() -> None:
            pass

        launcher._schedule_ui(50, callback)

        self.assertEqual(window.calls, [(50, callback)])

    def test_skips_missing_window(self):
        launcher = self.make_launcher(None)

        launcher._schedule_ui(50, lambda: None)

        self.assertIsNone(launcher.log_window)

    def test_skips_destroyed_window(self):
        window = FakeWindow(exists=False)
        launcher = self.make_launcher(window)

        launcher._schedule_ui(50, lambda: None)

        self.assertEqual(window.calls, [])

    def test_tcl_error_is_ignored(self):
        window = FakeWindow(raises=True)
        launcher = self.make_launcher(window)

        launcher._schedule_ui(50, lambda: None)

        self.assertEqual(window.calls, [])


class TrayMenuRequestTests(unittest.TestCase):
    def test_reads_foreground_handle_before_posting_ui(self):
        launcher = object.__new__(LukerLauncher)
        launcher._lifecycle = LifecycleState()
        launcher._show_tray_menu = Mock()
        posted: list[tuple[object, object]] = []
        launcher._post_ui = lambda callback, key=None: posted.append((callback, key)) or True

        with patch.object(launcher_app.win32_api, 'user32') as user32:
            user32.GetForegroundWindow.return_value = 1234
            launcher._on_show_menu(10, 20)

        user32.GetForegroundWindow.assert_called_once_with()
        self.assertEqual(len(posted), 1)
        self.assertEqual(posted[0][1], launcher_app.UI_KEY_TRAY_MENU)
        posted[0][0]()
        launcher._show_tray_menu.assert_called_once_with(10, 20, 1234)


class TrayFailureCloseTests(unittest.TestCase):
    def test_tray_failure_keeps_confirmation_and_updates_copy(self):
        launcher = object.__new__(LukerLauncher)
        logs: list[str] = []
        started: list[bool] = []
        launcher._on_log = logs.append
        launcher._browser = Mock()
        launcher._process = type(
            "FakeProcess",
            (),
            {"start": lambda self, **kwargs: started.append(True)},
        )()

        class FakeWindow:
            def __init__(self) -> None:
                self.tray_available = True
                self.shown = False
                self.on_hide_callback = 'hide-sentinel'
                self.on_exit_callback = 'exit-sentinel'

            def set_tray_available(self, value: bool) -> None:
                self.tray_available = value

            def show(self) -> None:
                self.shown = True

        window = FakeWindow()
        launcher.log_window = window

        launcher._start_first_run(False)

        self.assertEqual(started, [True])
        self.assertFalse(window.tray_available)
        self.assertTrue(window.shown)
        self.assertEqual(window.on_hide_callback, 'hide-sentinel')
        self.assertEqual(window.on_exit_callback, 'exit-sentinel')
        self.assertIn("询问是否退出", logs[-1])


if __name__ == "__main__":
    unittest.main()
