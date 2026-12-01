import tkinter as tk
import unittest
from unittest.mock import patch

from luker_launcher.ui import ctk_adapter


class FakeScalingTracker:
    def __init__(self) -> None:
        self.window_dpi_scaling_dict: dict[object, float] = {}
        self.updated: list[object] = []

    @classmethod
    def get_window_dpi_scaling(cls, _window):
        return 1.25

    def update_scaling_callbacks_for_window(self, window) -> None:
        self.updated.append(window)


class CtkAdapterTests(unittest.TestCase):
    def test_get_textbox_returns_inner_text_widget(self):
        class Widget:
            _textbox = object()

        self.assertIs(ctk_adapter.get_textbox(Widget()), Widget._textbox)

    def test_get_widget_scaling_returns_scale(self):
        class Widget:
            def _get_widget_scaling(self):
                return 1.5

        self.assertEqual(ctk_adapter.get_widget_scaling(Widget()), 1.5)

    def test_get_widget_scaling_falls_back_without_private_method(self):
        self.assertEqual(ctk_adapter.get_widget_scaling(object()), 1.0)

    def test_get_widget_scaling_falls_back_on_tcl_error(self):
        class Widget:
            def _get_widget_scaling(self):
                raise tk.TclError("bad")

        self.assertEqual(ctk_adapter.get_widget_scaling(Widget()), 1.0)

    def test_get_widget_scaling_falls_back_on_non_positive(self):
        class Widget:
            def _get_widget_scaling(self):
                return 0

        self.assertEqual(ctk_adapter.get_widget_scaling(Widget()), 1.0)

    def test_get_window_dpi_scaling_uses_tracker(self):
        with patch.object(ctk_adapter.ctk, "ScalingTracker", FakeScalingTracker()):
            self.assertEqual(ctk_adapter.get_window_dpi_scaling(object()), 1.25)

    def test_window_scaling_cache_updates_once(self):
        tracker = FakeScalingTracker()
        window = object()
        with patch.object(ctk_adapter.ctk, "ScalingTracker", tracker):
            self.assertTrue(ctk_adapter.set_window_scaling_cache(window, 1.5))
            self.assertFalse(ctk_adapter.set_window_scaling_cache(window, 1.5))

        self.assertEqual(tracker.window_dpi_scaling_dict[window], 1.5)
        self.assertEqual(tracker.updated, [window])

    def test_window_scaling_cache_discard(self):
        tracker = FakeScalingTracker()
        window = object()
        tracker.window_dpi_scaling_dict[window] = 1.5
        with patch.object(ctk_adapter.ctk, "ScalingTracker", tracker):
            ctk_adapter.discard_window_scaling_cache(window)

        self.assertNotIn(window, tracker.window_dpi_scaling_dict)


class FakeCanvas:
    def __init__(self) -> None:
        self.items: list[tuple[str, str, dict[str, str]]] = []
        self.background: str | None = None
        self.updated = 0

    def itemconfig(self, tag: str, **options: str) -> None:
        self.items.append((tag, options['fill'], options['outline']))

    def configure(self, **options: str) -> None:
        self.background = options.get('bg', self.background)

    def update_idletasks(self) -> None:
        self.updated += 1


class FakeScrollbarWidget:
    _canvas: FakeCanvas
    _current_height = 404
    _current_width = 10
    _border_spacing = 4
    _hover = True
    _hover_state = False
    _corner_radius = 0
    _orientation = 'vertical'
    _fg_color = 'transparent'
    _bg_color = 'background'
    _button_color = 'button'
    _button_hover_color = 'hover'
    _start_value = 0.2
    _end_value = 0.7
    _minimum_pixel_length = 20

    def _apply_widget_scaling(self, value: float) -> float:
        return value * 1.5

    def _get_widget_scaling(self) -> float:
        return 1.5

    def _apply_appearance_mode(self, color: str) -> str:
        return color


class ScrollbarAdapterTests(unittest.TestCase):
    def make_adapter(self):
        widget = FakeScrollbarWidget()
        widget._canvas = FakeCanvas()
        widget._draw_engine = type('DrawEngine', (), {})()
        widget._draw_engine.draw_rounded_scrollbar = lambda *args: True
        return ctk_adapter.CtkScrollbarAdapter(widget), widget

    def test_physical_track_and_pointer_share_dpi_units(self):
        adapter, _widget = self.make_adapter()

        self.assertEqual(adapter.track_length(), 594.0)
        self.assertEqual(adapter.widget_scaling(), 1.5)
        self.assertEqual(adapter.pointer_fraction(303.0), 0.5)

    def test_visual_draw_restores_content_range_and_refreshes_transparent_track(self):
        adapter, widget = self.make_adapter()

        adapter.draw_thumb(0.1, 0.3, maximum_length=96)

        self.assertEqual((widget._start_value, widget._end_value), (0.2, 0.7))
        self.assertEqual(widget._minimum_pixel_length, 96)
        self.assertEqual(widget._canvas.background, 'background')
        self.assertEqual(
            widget._canvas.items,
            [('scrollbar_parts', 'button', 'button'), ('border_parts', 'background', 'background')],
        )
        self.assertEqual(widget._canvas.updated, 1)

    def test_hover_and_colored_track_use_their_own_colors(self):
        adapter, widget = self.make_adapter()
        widget._hover_state = True
        widget._fg_color = 'track'

        adapter.draw_thumb(0.0, 0.2, maximum_length=96)

        self.assertEqual(widget._canvas.background, 'track')
        self.assertEqual(widget._canvas.items[0], ('scrollbar_parts', 'hover', 'hover'))
        self.assertEqual(widget._canvas.items[1], ('border_parts', 'track', 'track'))

    def test_missing_or_nonvertical_adapter_leaves_native_drawing_alone(self):
        adapter, widget = self.make_adapter()
        widget._orientation = 'horizontal'
        adapter.draw_thumb(0.0, 0.2, maximum_length=96)
        self.assertEqual(widget._minimum_pixel_length, 20)
        self.assertFalse(ctk_adapter.CtkScrollbarAdapter(object()).supported)


if __name__ == "__main__":
    unittest.main()
