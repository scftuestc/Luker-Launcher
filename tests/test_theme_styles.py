import unittest
from typing import ClassVar
from unittest.mock import patch

from luker_launcher.theme import get_theme_colors
from luker_launcher.ui.buttons import button_colors
from luker_launcher.ui.theme_styles import ThemeStyleRegistry, ThemeTransition
from luker_launcher.ui.tokens import MOTION_FADE_INTERVAL_MS, MOTION_THEME_FADE_MS


class FakeWidget:
    def __init__(self) -> None:
        self.options: dict[str, object] = {}

    def configure(self, **options: object) -> None:
        self.options.update(options)


class FakeTicker:
    instances: ClassVar[list['FakeTicker']] = []

    def __init__(self, _widget: object, **kwargs: object) -> None:
        self.on_step = kwargs['on_step']
        self.on_done = kwargs['on_done']
        self.steps = kwargs['steps']
        self.interval_ms = kwargs['interval_ms']
        self.running = False
        self.cancel_calls = 0
        type(self).instances.append(self)

    def start(self) -> None:
        self.running = True
        self.on_step(0.5)

    def cancel(self) -> None:
        self.cancel_calls += 1
        self.running = False


class ThemeStyleRegistryTests(unittest.TestCase):
    def test_applies_bindings_buttons_and_derived_styles(self):
        registry = ThemeStyleRegistry()
        surface, button, derived = FakeWidget(), FakeWidget(), FakeWidget()
        registry.bind(surface, fg_color='card')
        registry.register_button(button, 'secondary')
        registry.register(lambda palette: derived.configure(text_color=palette['text']))
        colors = get_theme_colors('deepseek')

        registry.apply(colors)

        self.assertEqual(surface.options['fg_color'], colors['card'])
        self.assertEqual(button.options, button_colors('secondary', colors))
        self.assertEqual(derived.options['text_color'], colors['text'])


class ThemeTransitionTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeTicker.instances.clear()

    def test_palette_uses_fast_theme_duration_not_window_fade(self):
        transition = ThemeTransition(object(), apply_frame=lambda _: None, finish=lambda: None)

        with patch('luker_launcher.ui.theme_styles.StepTicker', FakeTicker):
            transition.start(get_theme_colors('deepseek'), get_theme_colors('dagong_white'))

        ticker = FakeTicker.instances[-1]
        self.assertEqual(ticker.steps, MOTION_THEME_FADE_MS // MOTION_FADE_INTERVAL_MS)
        self.assertEqual(ticker.steps, 4)
        self.assertEqual(ticker.interval_ms, MOTION_FADE_INTERVAL_MS)

    def test_latest_target_wins_and_exact_endpoint_finishes_once(self):
        frames: list[dict[str, str]] = []
        finished: list[bool] = []
        transition = ThemeTransition(
            object(),
            apply_frame=frames.append,
            finish=lambda: finished.append(True),
        )
        first = get_theme_colors('deepseek')
        second = get_theme_colors('dagong_white')
        third = get_theme_colors('keji_orange')

        with patch('luker_launcher.ui.theme_styles.StepTicker', FakeTicker):
            transition.start(first, second)
            previous = FakeTicker.instances[-1]
            transition.start(frames[-1], third)
            current = FakeTicker.instances[-1]
            self.assertGreater(previous.cancel_calls, 0)
            current.on_step(1.0)
            current.on_done()

        self.assertEqual(frames[-1], third)
        self.assertEqual(finished, [True])

    def test_cancel_stops_pending_transition(self):
        transition = ThemeTransition(object(), apply_frame=lambda _: None, finish=lambda: None)
        with patch('luker_launcher.ui.theme_styles.StepTicker', FakeTicker):
            transition.start(get_theme_colors('deepseek'), get_theme_colors('dagong_white'))
            ticker = FakeTicker.instances[-1]
            transition.cancel()
        self.assertGreater(ticker.cancel_calls, 0)
        self.assertFalse(transition.running)


if __name__ == '__main__':
    unittest.main()
