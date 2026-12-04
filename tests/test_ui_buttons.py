import unittest
from collections.abc import Callable

from luker_launcher.theme import (
    PRESET_THEMES,
    get_theme_colors,
    mix_color,
    readable_text_color,
)
from luker_launcher.ui.buttons import apply_button_style, attach_focus_ring, button_colors
from luker_launcher.ui.theme_styles import ThemeStyleRegistry


class ButtonColorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.colors = get_theme_colors('keji_orange')

    def test_primary_uses_accent_fill_and_lightens_on_hover(self):
        self.assertEqual(
            button_colors('primary', self.colors),
            {
                'fg_color': self.colors['accent'],
                'hover_color': mix_color(self.colors['accent'], '#ffffff', 0.12),
                'text_color': self.colors['on_accent'],
                'border_width': 0,
            },
        )

    def test_secondary_uses_tonal_fill_without_border(self):
        self.assertEqual(
            button_colors('secondary', self.colors),
            {
                'fg_color': mix_color(self.colors['card'], self.colors['accent'], 0.10),
                'hover_color': mix_color(self.colors['card'], self.colors['accent'], 0.18),
                'text_color': self.colors['accent'],
                'text_color_disabled': self.colors['text_muted'],
                'border_width': 0,
            },
        )

    def test_outline_is_unfilled_with_accent_text(self):
        self.assertEqual(
            button_colors('outline', self.colors),
            {
                'fg_color': 'transparent',
                'hover_color': mix_color(self.colors['card'], self.colors['accent'], 0.10),
                'text_color': self.colors['accent'],
                'text_color_disabled': self.colors['text_muted'],
                'border_width': 1,
                'border_color': mix_color(self.colors['border'], self.colors['accent'], 0.45),
            },
        )

    def test_danger_outline_uses_readable_error_text(self):
        self.assertEqual(
            button_colors('danger_outline', self.colors),
            {
                'fg_color': 'transparent',
                'hover_color': mix_color(self.colors['card'], self.colors['error'], 0.10),
                'text_color': readable_text_color(
                    self.colors['error'],
                    self.colors['card'],
                ),
                'text_color_disabled': self.colors['text_muted'],
                'border_width': 1,
                'border_color': mix_color(self.colors['border'], self.colors['error'], 0.45),
            },
        )

    def test_ghost_is_transparent_with_neutral_hover(self):
        self.assertEqual(
            button_colors('ghost', self.colors),
            {
                'fg_color': 'transparent',
                'hover_color': mix_color(self.colors['card'], self.colors['text'], 0.08),
                'text_color': self.colors['text_dim'],
                'text_color_disabled': self.colors['text_muted'],
                'border_width': 0,
            },
        )

    def test_danger_ghost_uses_soft_red_hover(self):
        self.assertEqual(
            button_colors('danger_ghost', self.colors),
            {
                'fg_color': 'transparent',
                'hover_color': mix_color(self.colors['card'], self.colors['error'], 0.10),
                'text_color': self.colors['text_dim'],
                'text_color_disabled': self.colors['text_muted'],
                'border_width': 0,
            },
        )

    def test_danger_uses_error_fill(self):
        self.assertEqual(
            button_colors('danger', self.colors),
            {
                'fg_color': self.colors['error'],
                'hover_color': mix_color(self.colors['error'], '#ffffff', 0.10),
                'text_color': self.colors['bg'],
                'border_width': 0,
            },
        )

    def test_menu_uses_body_text(self):
        self.assertEqual(
            button_colors('menu', self.colors),
            {
                'fg_color': 'transparent',
                'hover_color': self.colors['card_hover'],
                'text_color': self.colors['text'],
                'border_width': 0,
            },
        )

    def test_every_theme_has_visible_fill_and_hover(self):
        for name in PRESET_THEMES:
            with self.subTest(theme=name):
                colors = get_theme_colors(name)
                self.assertNotEqual(
                    button_colors('primary', colors)['fg_color'],
                    button_colors('primary', colors)['hover_color'],
                )
                self.assertNotEqual(
                    button_colors('secondary', colors)['fg_color'],
                    button_colors('secondary', colors)['hover_color'],
                )


class FakeButton:
    def __init__(self, **options: object) -> None:
        self.options = {'border_color': '#123456', **options}
        self.bindings: dict[str, Callable[[], None]] = {}

    def bind(self, event: str, callback: Callable[[], None]) -> None:
        self.bindings[event] = callback

    def cget(self, key: str) -> object:
        return self.options[key]

    def configure(self, **options: object) -> None:
        self.options.update(options)


class ButtonFocusRingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.old = get_theme_colors('keji_orange')
        self.new = get_theme_colors('dagong_white')

    def test_focused_button_keeps_ring_then_restores_new_role_border(self):
        old_style = button_colors('outline', self.old)
        new_style = button_colors('outline', self.new)
        button = FakeButton(**old_style)
        attach_focus_ring(button)
        registry = ThemeStyleRegistry()
        registry.register_button(button, 'outline')

        button.bindings['<FocusIn>']()
        self.assertEqual(button.cget('border_color'), old_style['text_color'])
        registry.apply(self.new)
        self.assertEqual(button.cget('border_width'), 2)
        self.assertEqual(button.cget('border_color'), new_style['text_color'])

        button.bindings['<FocusOut>']()
        self.assertEqual(button.options, new_style)
        self.assertNotEqual(button.cget('border_color'), old_style['border_color'])

    def test_recolor_before_focus_preserves_default_border_of_borderless_role(self):
        button = FakeButton(**button_colors('ghost', self.old))
        attach_focus_ring(button)
        new_style = button_colors('ghost', self.new)

        apply_button_style(button, **new_style)
        button.bindings['<FocusIn>']()
        self.assertEqual(button.cget('border_color'), new_style['text_color'])
        button.bindings['<FocusOut>']()
        self.assertEqual(button.cget('border_width'), 0)
        self.assertEqual(button.cget('border_color'), '#123456')

    def test_partial_style_update_keeps_ring_and_restores_latest_border(self):
        button = FakeButton(**button_colors('outline', self.old))
        attach_focus_ring(button)
        button.bindings['<FocusIn>']()

        apply_button_style(button, text_color='#123abc', border_color='#abcdef')
        self.assertEqual(button.cget('border_color'), '#123abc')
        button.bindings['<FocusOut>']()
        self.assertEqual(button.cget('border_width'), 1)
        self.assertEqual(button.cget('border_color'), '#abcdef')


if __name__ == '__main__':
    unittest.main()
