import unittest
from unittest.mock import patch

import customtkinter as ctk

from luker_launcher.ui.scrollbar import (
    BoundedScrollbar,
    bounded_thumb_geometry,
    thumb_center_to_fraction,
)
from luker_launcher.ui.tokens import (
    SCROLLBAR_CORNER_RADIUS,
    SCROLLBAR_THUMB_MAX_LENGTH,
    SCROLLBAR_WIDTH,
)


class ThumbGeometryTests(unittest.TestCase):
    def test_short_content_keeps_natural_thumb_length(self):
        self.assertEqual(bounded_thumb_geometry(0.0, 0.1, 400, 1.0), (0.0, 40.0))

    def test_long_content_caps_thumb_and_keeps_track_position(self):
        start, end = bounded_thumb_geometry(0.25, 0.95, 400, 1.0)
        self.assertAlmostEqual(start, 280.0)
        self.assertAlmostEqual(end, 344.0)

    def test_thumb_reaches_exact_track_bottom(self):
        self.assertEqual(bounded_thumb_geometry(0.6, 1.0, 400, 1.0), (336.0, 400.0))

    def test_length_is_scaled_and_minimum_is_preserved(self):
        self.assertEqual(bounded_thumb_geometry(0.0, 0.1, 600, 1.5), (0.0, 60.0))
        self.assertEqual(bounded_thumb_geometry(0.0, 0.3, 600, 1.5), (0.0, 96.0))
        self.assertEqual(bounded_thumb_geometry(0.0, 0.001, 100, 1.5), (0.0, 30.0))

    def test_invalid_or_complete_ranges_are_clamped(self):
        self.assertEqual(bounded_thumb_geometry(-0.2, 1.2, 400, 1.0), (0.0, 400.0))
        self.assertEqual(bounded_thumb_geometry(0.8, 0.2, 400, 1.0), (0.0, 20.0))
        self.assertEqual(bounded_thumb_geometry(0.0, 0.1, 0, 1.0), (0.0, 0.0))


class ThumbDragTests(unittest.TestCase):
    def test_thumb_center_maps_to_full_scroll_range(self):
        for expected, center in ((0.0, 48.0), (0.5, 200.0), (1.0, 352.0)):
            with self.subTest(expected=expected):
                self.assertAlmostEqual(thumb_center_to_fraction(center, 96, 400), expected)

    def test_center_is_clamped_outside_track(self):
        self.assertEqual(thumb_center_to_fraction(-10, 96, 400), 0.0)
        self.assertEqual(thumb_center_to_fraction(500, 96, 400), 1.0)

    def test_full_track_has_no_travel(self):
        self.assertEqual(thumb_center_to_fraction(200, 400, 400), 0.0)
        self.assertEqual(thumb_center_to_fraction(200, 96, 0), 0.0)


class FakeScrollbarAdapter:
    def __init__(self, scaling: float = 1.0) -> None:
        self.calls: list[object] = []
        self.scaling = scaling
        self.supported = True

    def pointer_fraction(self, pointer: float) -> float:
        return pointer / self.scaling / 400

    def track_length(self) -> float:
        return 400

    def widget_scaling(self) -> float:
        return self.scaling

    def draw_thumb(self, start: float, end: float, maximum_length: int) -> None:
        self.calls.append(('draw', start, end, maximum_length))

    def configure(self, **options: object) -> None:
        self.calls.append(('configure', options))


class BoundedScrollbarTests(unittest.TestCase):
    def make_scrollbar(self, scaling: float = 1.0) -> BoundedScrollbar:
        scrollbar = object.__new__(BoundedScrollbar)
        fake = FakeScrollbarAdapter(scaling)
        scrollbar._adapter = fake
        scrollbar._maximum_thumb_length = 96
        scrollbar._minimum_thumb_length = 20
        scrollbar._start_value = 0.25
        scrollbar._end_value = 0.95
        scrollbar._motion_center_offset = 0.0
        scrollbar._command = lambda *args: fake.calls.append(('yview', *args))
        return scrollbar

    def test_draw_caps_only_visual_range_and_preserves_content_fraction(self):
        scrollbar = self.make_scrollbar()

        scrollbar.set(0.25, 0.95)

        self.assertEqual(scrollbar.get(), (0.25, 0.95))
        self.assertEqual(
            scrollbar._adapter.calls,
            [('draw', 0.6333333333333332, 0.8733333333333332, 96)],
        )

    def test_drag_uses_capped_thumb_travel(self):
        scrollbar = self.make_scrollbar()
        scrollbar.set(0.0, 0.5)

        scrollbar._on_motion(type('Event', (), {'y': 200})())

        self.assertAlmostEqual(scrollbar.get()[0], 0.5)
        self.assertAlmostEqual(scrollbar.get()[1], 1.0)
        self.assertEqual(
            scrollbar._adapter.calls[-1],
            ('yview', 'moveto', scrollbar.get()[0]),
        )

    def test_scaled_pointer_uses_physical_thumb_geometry(self):
        scrollbar = self.make_scrollbar(1.5)
        scrollbar.set(0.0, 0.6)

        scrollbar._on_motion(type('Event', (), {'y': 72})())

        self.assertEqual(scrollbar.get()[0], 0.0)
        self.assertEqual(scrollbar.get()[1], 0.6)

    def test_click_on_track_centers_thumb_on_pointer(self):
        scrollbar = self.make_scrollbar()
        scrollbar.set(0.0, 0.5)

        scrollbar._clicked(type('Event', (), {'y': 300})())

        self.assertEqual(scrollbar._adapter.calls[-1], ('yview', 'moveto', 0.8289473684210527))

    def test_click_on_thumb_keeps_grab_offset(self):
        scrollbar = self.make_scrollbar()
        scrollbar.set(0.0, 0.5)
        event = type('Event', (), {'y': 50})()

        scrollbar._clicked_scrollbar(event)
        self.assertAlmostEqual(scrollbar._motion_center_offset, -0.005)

        scrollbar._on_motion(event)
        self.assertEqual(scrollbar.get(), (0.0, 0.5))

    def test_constructor_initializes_grab_offset_before_first_click(self):
        with (
            patch.object(ctk.CTkScrollbar, '__init__', lambda self, *args, **kwargs: None),
            patch.object(BoundedScrollbar, 'cget', return_value=20),
            patch.object(BoundedScrollbar, '_draw'),
            patch('luker_launcher.ui.scrollbar.CtkScrollbarAdapter', lambda _self: None),
        ):
            scrollbar = BoundedScrollbar(object())

        self.assertEqual(scrollbar._motion_center_offset, 0.0)

    def test_default_style_is_thin_rounded_and_capped(self):
        captured: dict[str, object] = {}

        def record_init(_self: object, *_args: object, **kwargs: object) -> None:
            captured.update(kwargs)

        with (
            patch.object(ctk.CTkScrollbar, '__init__', record_init),
            patch.object(BoundedScrollbar, 'cget', return_value=20),
            patch.object(BoundedScrollbar, '_draw'),
            patch('luker_launcher.ui.scrollbar.CtkScrollbarAdapter', lambda _self: None),
        ):
            scrollbar = BoundedScrollbar(object())

        self.assertEqual(SCROLLBAR_WIDTH, 6)
        self.assertEqual(SCROLLBAR_CORNER_RADIUS, 3)
        self.assertEqual(SCROLLBAR_THUMB_MAX_LENGTH, 64)
        self.assertEqual(captured['width'], SCROLLBAR_WIDTH)
        self.assertEqual(captured['corner_radius'], SCROLLBAR_CORNER_RADIUS)
        self.assertEqual(captured['border_spacing'], 0)
        self.assertEqual(scrollbar._maximum_thumb_length, SCROLLBAR_THUMB_MAX_LENGTH)

    def test_style_updates_are_forwarded_without_changing_position(self):
        scrollbar = self.make_scrollbar()

        with patch.object(ctk.CTkScrollbar, 'configure') as configure:
            scrollbar.configure(fg_color='transparent', button_color='new')

        configure.assert_called_once_with(
            require_redraw=False,
            fg_color='transparent',
            button_color='new',
        )
        self.assertEqual(scrollbar.get(), (0.25, 0.95))


if __name__ == '__main__':
    unittest.main()
