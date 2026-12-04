import unittest
from collections.abc import Callable
from typing import ClassVar

from luker_launcher.ui.elevation import ELEVATION_1, ELEVATION_4
from luker_launcher.ui.theme_cards import (
    _ThemeCardHighlight,
    bind_click_recursive,
    bind_hover_recursive,
    theme_card_hover_colors,
)
from luker_launcher.ui.tokens import MOTION_MATERIAL_STEPS


class ClickWidget:
    def __init__(self, children: list["ClickWidget"] | None = None) -> None:
        self.children = children or []
        self.bindings: list[tuple[str, object]] = []

    def bind(self, sequence: str, callback: object) -> None:
        self.bindings.append((sequence, callback))

    def winfo_children(self) -> list["ClickWidget"]:
        return self.children


class ClickBindingTests(unittest.TestCase):
    def test_binds_widget_and_all_descendants(self):
        leaf = ClickWidget()
        middle = ClickWidget([leaf])
        root = ClickWidget([middle])

        def on_click(_event: object) -> None:
            pass

        bind_click_recursive(root, on_click)

        for widget in (root, middle, leaf):
            self.assertEqual(widget.bindings, [('<Button-1>', on_click)])


class HoverWidget:
    def __init__(self, children: list["HoverWidget"] | None = None) -> None:
        self.children = children or []
        self.bindings: list[tuple[str, object, str | None]] = []

    def bind(self, sequence: str, callback: object, add: str | None = None) -> None:
        self.bindings.append((sequence, callback, add))

    def winfo_children(self) -> list["HoverWidget"]:
        return self.children


class HoverBindingTests(unittest.TestCase):
    def test_binds_enter_and_leave_on_all_descendants(self):
        leaf = HoverWidget()
        middle = HoverWidget([leaf])
        root = HoverWidget([middle])

        def on_enter(_event: object) -> None:
            pass

        def on_leave(_event: object) -> None:
            pass

        bind_hover_recursive(root, on_enter, on_leave)

        for widget in (root, middle, leaf):
            self.assertEqual(
                widget.bindings,
                [('<Enter>', on_enter, '+'), ('<Leave>', on_leave, '+')],
            )


class ThemeCardHoverColorTests(unittest.TestCase):
    colors: ClassVar[dict[str, str]] = {
        'card': '#101010',
        'card_hover': '#202020',
        'accent': '#303030',
        'border': '#404040',
    }

    def test_unselected_card_animates_fill_and_border(self):
        self.assertEqual(
            theme_card_hover_colors(self.colors, False, 0),
            ('#101010', '#404040'),
        )
        self.assertEqual(
            theme_card_hover_colors(self.colors, False, 1),
            ('#202020', '#303030'),
        )

    def test_selected_card_keeps_accent_border(self):
        self.assertEqual(
            theme_card_hover_colors(self.colors, True, 0),
            ('#101010', '#303030'),
        )
        self.assertEqual(
            theme_card_hover_colors(self.colors, True, 1),
            ('#202020', '#303030'),
        )

    def test_progress_is_clamped(self):
        self.assertEqual(
            theme_card_hover_colors(self.colors, False, -1),
            theme_card_hover_colors(self.colors, False, 0),
        )
        self.assertEqual(
            theme_card_hover_colors(self.colors, False, 2),
            theme_card_hover_colors(self.colors, False, 1),
        )


class FakeHoverWindow:
    def __init__(self) -> None:
        self._destroyed = False
        self.jobs: dict[str, Callable[[], None]] = {}
        self.delays: dict[str, int] = {}
        self.cancelled: list[str] = []
        self._next_job = 0

    def after(self, delay: int, callback: Callable[..., None], *args: object) -> str:
        self._next_job += 1
        job = f'job{self._next_job}'
        self.jobs[job] = lambda: callback(*args)
        self.delays[job] = delay
        return job

    def after_idle(self, callback: Callable[..., None], *args: object) -> str:
        return self.after(0, callback, *args)

    def after_cancel(self, job: str) -> None:
        self.cancelled.append(job)
        self.jobs.pop(job, None)

    def winfo_exists(self) -> bool:
        return True


class FakeHighlightCard:
    def __init__(self) -> None:
        self.options: dict[str, object] = {}
        self.place_calls = 0

    def configure(self, **options: object) -> None:
        self.options.update(options)

    def place_configure(self, **options: object) -> None:
        self.place_calls += 1


class FakeSurface:
    def __init__(self) -> None:
        self.levels: list[int] = []
        self.fills: list[str] = []

    def set_elevation(self, level: int) -> None:
        self.levels.append(level)

    def set_fill_color(self, color: str) -> None:
        self.fills.append(color)


class ThemeCardHighlightTests(unittest.TestCase):
    colors: ClassVar[dict[str, str]] = {
        'card': '#101010',
        'card_hover': '#202020',
        'accent': '#303030',
        'border': '#404040',
    }

    def make_highlight(self) -> tuple[_ThemeCardHighlight, FakeHoverWindow, FakeHighlightCard]:
        window = FakeHoverWindow()
        card = FakeHighlightCard()
        return _ThemeCardHighlight(window, card, self.colors, False), window, card  # type: ignore[arg-type]

    @staticmethod
    def drain(window: FakeHoverWindow) -> None:
        while window.jobs:
            job = next(iter(window.jobs))
            callback = window.jobs.pop(job)
            callback()

    def test_enter_animates_colors_without_geometry(self):
        highlight, window, card = self.make_highlight()

        highlight.enter()

        first_job = next(iter(window.jobs))
        self.assertEqual(window.delays[first_job], 0)
        self.drain(window)
        self.assertEqual(highlight.progress, MOTION_MATERIAL_STEPS)
        self.assertEqual(
            card.options,
            dict(
                zip(
                    ('fg_color', 'border_color'),
                    theme_card_hover_colors(self.colors, False, 1),
                    strict=True,
                )
            ),
        )
        self.assertEqual(card.place_calls, 0)
        last_delay = max(window.delays.values(), default=0)
        self.assertEqual(last_delay, 16)

    def test_hover_raises_and_lowers_surface_elevation(self):
        window = FakeHoverWindow()
        card = FakeHighlightCard()
        surface = FakeSurface()
        highlight = _ThemeCardHighlight(
            window,  # type: ignore[arg-type]
            card,
            self.colors,
            False,
            surface=surface,  # type: ignore[arg-type]
        )

        highlight.enter()
        highlight.leave()

        self.assertEqual(surface.levels, [ELEVATION_4, ELEVATION_1])
        self.drain(window)

    def test_surface_owns_the_animated_fill(self):
        window = FakeHoverWindow()
        card = FakeHighlightCard()
        surface = FakeSurface()
        highlight = _ThemeCardHighlight(
            window,  # type: ignore[arg-type]
            card,
            self.colors,
            False,
            surface=surface,  # type: ignore[arg-type]
        )

        highlight.enter()
        self.drain(window)

        expected_fill, expected_border = theme_card_hover_colors(self.colors, False, 1)
        self.assertEqual(surface.fills[-1], expected_fill)
        self.assertEqual(card.options, {'border_color': expected_border})

    def test_leave_returns_to_idle_colors(self):
        highlight, window, card = self.make_highlight()
        highlight.progress = MOTION_MATERIAL_STEPS

        highlight.leave()
        self.drain(window)

        self.assertEqual(highlight.progress, 0)
        self.assertEqual(
            card.options,
            {'fg_color': self.colors['card'], 'border_color': self.colors['border']},
        )
        self.assertEqual(card.place_calls, 0)

    def test_selection_changes_without_resetting_hover_animation(self):
        highlight, _window, card = self.make_highlight()
        highlight.enter()
        ticker = highlight._ticker
        progress = highlight.progress

        highlight.set_selected(True)

        self.assertIs(highlight._ticker, ticker)
        self.assertEqual(highlight.progress, progress)
        self.assertEqual(highlight.target, MOTION_MATERIAL_STEPS)
        self.assertEqual(card.options['border_color'], self.colors['accent'])
        self.assertEqual(card.place_calls, 0)

    def test_leave_midway_reverses_from_current_progress(self):
        highlight, window, _card = self.make_highlight()
        highlight.enter()
        for _ in range(3):
            job = next(iter(window.jobs))
            window.jobs.pop(job)()
        self.assertGreater(highlight.progress, 0)

        highlight.leave()
        self.drain(window)

        self.assertEqual(highlight.progress, 0)
        self.assertEqual(highlight.target, 0)
