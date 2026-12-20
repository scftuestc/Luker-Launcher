import unittest
from unittest.mock import patch

from luker_launcher.ui.log_window import LogWindow, auto_scroll_button_colors
from tests.support.widgets import FakeWidget


class AutoScrollTests(unittest.TestCase):
    def setUp(self):
        def icon(kind, color, size=16):
            return f'{kind}:{color}:{size}'

        self.enterContext(
            patch.multiple('luker_launcher.ui.log_window', toolbar_icon=icon, window_icon=icon)
        )

    def make_window(self, enabled: bool) -> LogWindow:
        window = object.__new__(LogWindow)
        window.COLORS = {
            'text': '#111111',
            'warning': '#222222',
            'text_muted': '#333333',
            'accent': '#444444',
            'card': '#555555',
            'border': '#666666',
            'text_dim': '#777777',
        }
        window._auto_scroll = enabled
        window.scroll_btn = FakeWidget()
        window._clear_btn = FakeWidget()
        window._count_icon = FakeWidget()
        window._min_btn = FakeWidget()
        window._close_btn = FakeWidget()
        return window

    def test_scroll_button_reflects_enabled_and_paused_states(self):
        for enabled, text, image, color in (
            (True, '自动滚动', 'scroll:#111111:16', '#444444'),
            (False, '已暂停', 'pause:#111111:16', '#222222'),
        ):
            with self.subTest(enabled=enabled):
                window = self.make_window(enabled)
                window._apply_auto_scroll_ui()

                expected = auto_scroll_button_colors(window.COLORS, enabled)
                expected.update(text=text, image=image, text_color=color)
                self.assertEqual(window.scroll_btn.options, expected)

    def test_enabled_and_paused_colors_differ(self):
        window = self.make_window(True)

        enabled = auto_scroll_button_colors(window.COLORS, True)
        paused = auto_scroll_button_colors(window.COLORS, False)

        self.assertNotEqual(enabled['text_color'], paused['text_color'])
        self.assertNotEqual(enabled['border_color'], paused['border_color'])
        self.assertNotEqual(enabled['hover_color'], paused['hover_color'])

    def test_toggle_switches_between_the_two_states(self):
        window = self.make_window(True)

        window._toggle_scroll()
        self.assertEqual(window.scroll_btn.options['text'], '已暂停')
        window._toggle_scroll()

        self.assertEqual(window.scroll_btn.options['text'], '自动滚动')
        self.assertTrue(window._auto_scroll)

    def test_refresh_rebuilds_remaining_toolbar_icons(self):
        window = self.make_window(True)

        window._refresh_toolbar_icons()

        self.assertEqual(window._clear_btn.options['image'], 'trash:#111111:16')
        self.assertEqual(window._count_icon.options['image'], 'log:#333333:16')
        self.assertEqual(window._min_btn.options['image'], 'minimize:#777777:16')
        self.assertEqual(window._close_btn.options['image'], 'close:#777777:16')
        self.assertEqual(window.scroll_btn.options['image'], 'scroll:#111111:16')

    def test_refresh_keeps_paused_warning_state(self):
        window = self.make_window(False)

        window._refresh_toolbar_icons()

        self.assertEqual(window.scroll_btn.options['text'], '已暂停')
        self.assertEqual(window.scroll_btn.options['text_color'], '#222222')
        self.assertEqual(window.scroll_btn.options['image'], 'pause:#111111:16')


if __name__ == '__main__':
    unittest.main()
