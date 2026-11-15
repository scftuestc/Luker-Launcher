import re
import unittest
from unittest.mock import patch

from luker_launcher.ui import dpi as dpi_module
from luker_launcher.ui import resizing
from luker_launcher.ui.dpi import MonitorInfo
from luker_launcher.ui.resizing import WindowResizer


class FakeEvent:
    def __init__(self, widget: object) -> None:
        self.widget = widget


class FakeWindow:
    """只实现 WindowResizer 用到的窗口接口。"""

    def __init__(self, width: int = 960, height: int = 640, x: int = 0, y: int = 0) -> None:
        self.width = width
        self.height = height
        self.x = x
        self.y = y
        self.viewable = True
        self.exists = True
        self.binds: dict[str, object] = {}
        self.bind_add: dict[str, str | None] = {}
        self.geometry_specs: list[str] = []
        self.minsize_args: tuple[int, int] | None = None
        self.maxsize_args: tuple[int, int] | None = None
        self.idle_calls = 0
        self.defer_idle = False
        self.idle_callbacks: list[object] = []

    def bind(self, sequence: str, callback: object, add: str | None = None) -> None:
        self.binds[sequence] = callback
        self.bind_add[sequence] = add

    def geometry(self, spec: str) -> None:
        match = re.fullmatch(r'(\d+)x(\d+)\+(-?\d+)\+(-?\d+)', spec)
        assert match is not None, spec
        self.geometry_specs.append(spec)
        self.width = int(match.group(1))
        self.height = int(match.group(2))
        self.x = int(match.group(3))
        self.y = int(match.group(4))

    def minsize(self, width: int, height: int) -> None:
        self.minsize_args = (width, height)

    def maxsize(self, width: int, height: int) -> None:
        self.maxsize_args = (width, height)

    def winfo_width(self) -> int:
        return self.width

    def winfo_height(self) -> int:
        return self.height

    def winfo_x(self) -> int:
        return self.x

    def winfo_y(self) -> int:
        return self.y

    def winfo_id(self) -> int:
        return 1

    def winfo_exists(self) -> bool:
        return self.exists

    def winfo_viewable(self) -> bool:
        return self.viewable

    def after_idle(self, callback: object) -> None:
        self.idle_calls += 1
        self.idle_callbacks.append(callback)
        if not self.defer_idle:
            callback()


class WindowResizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.monitor = MonitorInfo(0, 0, 1920, 1040, 96)
        for module in (resizing, dpi_module):
            monitor_patch = patch.object(
                module,
                'get_monitor_info',
                side_effect=lambda **_kwargs: self.monitor,
            )
            monitor_patch.start()
            self.addCleanup(monitor_patch.stop)
            scale_patch = patch.object(
                module,
                'sync_window_scaling',
                side_effect=lambda _window, scale: scale,
            )
            scale_patch.start()
            self.addCleanup(scale_patch.stop)

    def make_resizer(
        self,
        monitor: MonitorInfo | None = None,
    ) -> tuple[FakeWindow, WindowResizer]:
        if monitor is not None:
            self.monitor = monitor
        window = FakeWindow()
        resizer = WindowResizer(window)
        resizer.apply_initial_geometry()
        return window, resizer

    def test_initial_geometry_is_centered_and_locked(self):
        window, _ = self.make_resizer()

        self.assertEqual(window.geometry_specs[-1], '960x640+480+200')
        self.assertEqual(window.minsize_args, (960, 640))
        self.assertEqual(window.maxsize_args, (960, 640))

    def test_initial_geometry_supports_negative_monitor(self):
        window, _ = self.make_resizer(MonitorInfo(-1920, 0, 0, 1080, 96))

        self.assertEqual(window.geometry_specs[-1], '960x640+-1440+220')
        self.assertEqual((window.x, window.y), (-1440, 220))

    def test_initial_geometry_shrinks_on_small_high_dpi_screen(self):
        window, _ = self.make_resizer(MonitorInfo(0, 0, 1366, 728, 144))

        self.assertEqual(window.geometry_specs[-1], '878x453+24+24')
        self.assertEqual(window.minsize_args, (878, 453))
        self.assertEqual(window.maxsize_args, (878, 453))

    def test_binds_only_monitor_fit(self):
        window = FakeWindow()
        resizer = WindowResizer(window)

        resizer.bind_events()

        self.assertEqual(set(window.binds), {'<Configure>'})
        self.assertEqual(window.bind_add['<Configure>'], '+')

    def test_monitor_change_refits_and_clamps_position(self):
        window, resizer = self.make_resizer()
        window.x, window.y = 0, 0
        self.monitor = MonitorInfo(0, 0, 1366, 728, 144)

        resizer.fit_to_current_monitor()

        self.assertEqual(window.geometry_specs[-1], '878x453+8+8')
        self.assertEqual(window.minsize_args, (878, 453))
        self.assertEqual(window.maxsize_args, (878, 453))

    def test_restores_requested_size_after_small_monitor(self):
        window, resizer = self.make_resizer(MonitorInfo(0, 0, 1366, 728, 144))
        window.x, window.y = 0, 0
        self.monitor = MonitorInfo(0, 0, 1920, 1040, 96)

        resizer.fit_to_current_monitor()

        self.assertEqual(window.geometry_specs[-1], '960x640+8+8')
        self.assertEqual(window.minsize_args, (960, 640))
        self.assertEqual(window.maxsize_args, (960, 640))

    def test_same_monitor_does_not_touch_geometry(self):
        window, resizer = self.make_resizer()
        before = len(window.geometry_specs)

        resizer.fit_to_current_monitor()

        self.assertEqual(len(window.geometry_specs), before)

    def test_hidden_window_skips_monitor_fit(self):
        window, resizer = self.make_resizer()
        window.viewable = False
        before = len(window.geometry_specs)
        self.monitor = MonitorInfo(0, 0, 1366, 728, 144)

        resizer.fit_to_current_monitor()

        self.assertEqual(len(window.geometry_specs), before)

    def test_missing_window_skips_monitor_fit(self):
        window, resizer = self.make_resizer()
        window.exists = False
        before = len(window.geometry_specs)
        self.monitor = MonitorInfo(0, 0, 1366, 728, 144)

        resizer.fit_to_current_monitor()

        self.assertEqual(len(window.geometry_specs), before)

    def test_configure_coalesces_idle_fits(self):
        window, resizer = self.make_resizer()
        resizer.bind_events()
        configure = window.binds['<Configure>']
        window.defer_idle = True

        configure(FakeEvent(window))
        configure(FakeEvent(window))

        self.assertEqual(window.idle_calls, 1)
        self.assertEqual(len(window.idle_callbacks), 1)

        window.idle_callbacks.pop(0)()
        configure(FakeEvent(window))
        self.assertEqual(window.idle_calls, 2)

    def test_configure_only_reacts_to_root_window(self):
        window, resizer = self.make_resizer()
        resizer.bind_events()
        configure = window.binds['<Configure>']
        before = window.idle_calls

        configure(FakeEvent(object()))
        self.assertEqual(window.idle_calls, before)

        configure(FakeEvent(window))
        self.assertEqual(window.idle_calls, before + 1)


if __name__ == '__main__':
    unittest.main()
