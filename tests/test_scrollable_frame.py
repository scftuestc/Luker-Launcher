import unittest
from unittest.mock import patch

import customtkinter as ctk

from luker_launcher.ui.scrollable_frame import _TrackedScrollableFrame, remove_binding_script


class ScrollFrameScrollbarTests(unittest.TestCase):
    def test_replaces_vertical_scrollbar_and_preserves_canvas_command(self):
        from luker_launcher.ui import ctk_adapter

        frame = object.__new__(_TrackedScrollableFrame)
        canvas = type('Canvas', (), {})()
        canvas.configure_calls = []
        canvas.yview = lambda: None
        canvas.configure = lambda **kwargs: canvas.configure_calls.append(kwargs)
        frame._parent_canvas = canvas
        frame._scrollbar = type('OldScrollbar', (), {})()
        frame._scrollbar.master = object()
        frame._scrollbar.grid_info = lambda: {'row': 1, 'column': 1, 'sticky': 'nsew'}
        frame._scrollbar.cget = lambda key: f'old-{key}'
        old_scrollbar = frame._scrollbar
        old_scrollbar.destroyed = False
        old_scrollbar.destroy = lambda: setattr(old_scrollbar, 'destroyed', True)
        created = []

        class NewScrollbar:
            def __init__(self, _parent: object, **kwargs: object) -> None:
                self.kwargs = kwargs
                self.grid_options = None
                created.append(self)

            def grid(self, **kwargs: object) -> None:
                self.grid_options = kwargs

            def set(self, first: float, last: float) -> None:
                pass

        replacement = ctk_adapter.replace_vertical_scrollbar(
            frame,
            NewScrollbar,
            corner_radius=0,
        )

        self.assertIs(frame._scrollbar, replacement)
        self.assertIs(created[0], replacement)
        self.assertEqual(canvas.configure_calls, [{'yscrollcommand': replacement.set}])
        self.assertEqual(replacement.kwargs['orientation'], 'vertical')
        self.assertEqual(replacement.kwargs['corner_radius'], 0)
        self.assertEqual(replacement.kwargs['button_color'], 'old-button_color')
        self.assertEqual(replacement.grid_options['sticky'], 'nsew')
        self.assertTrue(old_scrollbar.destroyed)


class ScrollBindingTests(unittest.TestCase):
    def test_removes_only_own_callback_line(self):
        script = 'if {"[111 %W]" == "break"} break\nif {"[222 %W]" == "break"} break'

        updated = remove_binding_script(script, '111')

        self.assertEqual(updated, 'if {"[222 %W]" == "break"} break')

    def test_keeps_script_when_callback_is_absent(self):
        script = 'if {"[222 %W]" == "break"} break'

        self.assertEqual(remove_binding_script(script, '111'), script)

    def test_empty_script_is_unchanged(self):
        self.assertEqual(remove_binding_script('', '111'), '')


class FakeTk:
    def __init__(self, scripts: dict[str, str] | None = None) -> None:
        self.scripts = dict(scripts or {})
        self.calls: list[tuple[str, ...]] = []

    def call(self, *args: str) -> str:
        self.calls.append(args)
        if len(args) == 3:
            return self.scripts.get(args[2], '')
        if len(args) == 4:
            self.scripts[args[2]] = args[3]
            return ''
        raise AssertionError(args)


def make_frame(
    scripts: dict[str, str] | None = None,
    bindings: list[tuple[str, str]] | None = None,
) -> _TrackedScrollableFrame:
    frame = object.__new__(_TrackedScrollableFrame)
    frame.tk = FakeTk(scripts)
    frame._global_bindings = list(bindings or [])
    return frame


class ScrollFrameCleanupTests(unittest.TestCase):
    def test_removes_only_own_binding_and_keeps_others(self):
        script = 'if {"[111 %W]" == "break"} break\nif {"[222 %W]" == "break"} break'
        frame = make_frame({'<MouseWheel>': script}, [('<MouseWheel>', '111')])

        frame.cleanup_scroll_bindings()

        self.assertEqual(
            frame.tk.scripts['<MouseWheel>'],
            'if {"[222 %W]" == "break"} break',
        )
        self.assertEqual(frame._global_bindings, [])

    def test_keeps_script_when_funcid_is_absent(self):
        script = 'if {"[222 %W]" == "break"} break'
        frame = make_frame({'<MouseWheel>': script}, [('<MouseWheel>', '111')])

        frame.cleanup_scroll_bindings()

        self.assertEqual(frame.tk.scripts['<MouseWheel>'], script)

    def test_destroy_cleans_bindings_before_super(self):
        script = 'if {"[111 %W]" == "break"} break\nif {"[222 %W]" == "break"} break'
        frame = make_frame({'<MouseWheel>': script}, [('<MouseWheel>', '111')])

        with patch.object(ctk.CTkScrollableFrame, 'destroy', lambda self: None):
            frame.destroy()

        self.assertEqual(
            frame.tk.scripts['<MouseWheel>'],
            'if {"[222 %W]" == "break"} break',
        )

    def test_cleanup_is_idempotent(self):
        frame = make_frame({'<MouseWheel>': ''}, [('<MouseWheel>', '111')])
        frame.cleanup_scroll_bindings()
        calls = len(frame.tk.calls)

        frame.cleanup_scroll_bindings()

        self.assertEqual(len(frame.tk.calls), calls)
