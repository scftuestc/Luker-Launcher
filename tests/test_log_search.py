import datetime
import unittest

from luker_launcher.log.store import LogEntry
from luker_launcher.log.window import LogDisplayWindow
from luker_launcher.theme import mix_color
from luker_launcher.ui.log_view.search import MAX_SEARCH_RESULTS, LogSearch, SearchBar


class FakeText:
    def __init__(self) -> None:
        self.added = []
        self.raised = []
        self.tag_configs = []
        self.seen = []

    def tag_remove(self, *args) -> None:
        pass

    def tag_add(self, *args) -> None:
        self.added.append(args)

    def tag_raise(self, *args) -> None:
        self.raised.append(args)

    def tag_configure(self, tag: str, **kwargs) -> None:
        self.tag_configs.append((tag, kwargs))

    def see(self, *args) -> None:
        self.seen.append(args)


class FakeLabel:
    def __init__(self) -> None:
        self.text = ''

    def configure(self, **kwargs) -> None:
        self.text = kwargs.get('text', self.text)


class FakeNav:
    def pack_forget(self) -> None:
        pass


class FakeHint:
    def __init__(self) -> None:
        self.place_calls = []
        self.hidden = 0

    def place(self, **options: object) -> None:
        self.place_calls.append(options)

    def place_forget(self) -> None:
        self.hidden += 1


class FakeVar:
    def __init__(self, value: str = '') -> None:
        self.value = value

    def get(self) -> str:
        return self.value

    def set(self, value: str) -> None:
        self.value = value


COLORS = {
    'warning': '#ffffff',
    'accent': '#000000',
    'bg': '#111111',
    'card': '#222222',
    'text': '#333333',
    'text_muted': '#444444',
    'on_accent': '#eeeeee',
}


class LogSearchFixture:
    def __init__(self, count: int = 0) -> None:
        self.text = FakeText()
        self.label = FakeLabel()
        self.window = LogDisplayWindow()
        self.located = []
        self.search = self.make_search(count)

    def make_search(self, count: int) -> LogSearch:
        self.window.replay(
            [
                LogEntry(datetime.datetime.now(), f'line {index}', index + 1)
                for index in range(count)
            ]
        )
        return LogSearch(
            lambda: self.text,
            self.label,
            FakeNav(),
            lambda: COLORS,
            find_entries=self.window.search,
            match_entries=self.window.matches,
            locate=self.locate,
            get_position=self.get_position,
        )

    def locate(self, entry_id: int, column: int = 0):
        self.located.append(entry_id)
        if not self.window.center(entry_id):
            return None
        return self.get_position(entry_id, column)

    def get_position(self, entry_id: int, column: int = 0):
        if entry_id not in self.window.ids:
            return None
        line = self.window.ids.index(entry_id) + 1
        return f'{line}.{column + 5}', f'{line}.end'

    def add(self, text: str):
        entry = LogEntry(datetime.datetime.now(), text, self.window.total + 1)
        self.window.append([entry], [])
        return entry.id


class SearchIdTests(unittest.TestCase):
    def test_full_history_search_locates_entry_outside_current_text(self):
        fixture = LogSearchFixture(600)
        fixture.search.perform('line 0')
        self.assertEqual(fixture.search.results, [(1, 0, 6)])
        self.assertIn(1, fixture.window.ids)
        self.assertEqual(fixture.located, [1])
        self.assertEqual(fixture.text.seen, [('1.5',)])
        self.assertEqual(fixture.label.text, '1/1')

    def test_incremental_search_preserves_current_item_and_viewport(self):
        fixture = LogSearchFixture(2)
        fixture.search.perform('line')
        fixture.search.current_index = 1
        fixture.text.seen.clear()
        new_id = fixture.add('line new')
        fixture.search.append([new_id])
        self.assertEqual(fixture.search.current_index, 1)
        self.assertEqual(fixture.search.results, [(1, 0, 4), (2, 0, 4), (new_id, 0, 4)])
        self.assertEqual(fixture.text.seen, [])
        self.assertEqual(fixture.label.text, '2/3')

    def test_only_visible_results_receive_highlight_tags(self):
        fixture = LogSearchFixture(600)
        fixture.search.perform('line')
        self.assertEqual(len(fixture.search.results), 600)
        self.assertEqual(len(fixture.text.added), 301)
        self.assertNotIn(('search_highlight', '1.0', '1.0+4c'), fixture.text.added)

    def test_evicted_results_are_removed_without_losing_query(self):
        fixture = LogSearchFixture(4)
        fixture.search.perform('line')
        fixture.search.next()
        fixture.search.evict([1, 2])
        self.assertEqual(fixture.search.results, [(3, 0, 4), (4, 0, 4)])
        self.assertEqual(fixture.search.query, 'line')
        self.assertEqual(fixture.label.text, '1/2')
        self.assertIsNone(fixture.locate(9999))

    def test_repaint_restores_current_tag_without_scrolling(self):
        fixture = LogSearchFixture(3)
        fixture.search.perform('line')
        fixture.search.next()
        fixture.text.added.clear()
        fixture.text.seen.clear()
        fixture.search.refresh_visible()
        self.assertIn(('search_current', '2.5', '2.5+4c'), fixture.text.added)
        self.assertEqual(fixture.text.seen, [])

    def test_incremental_search_tags_only_new_matches_and_current(self):
        fixture = LogSearchFixture(3)
        fixture.search.perform('line', preserve_current=True)
        self.assertTrue(fixture.window.following)
        fixture.text.added.clear()
        new_id = fixture.add('line 4')
        fixture.search.append([new_id])
        self.assertEqual(
            [tag[0] for tag in fixture.text.added], ['search_highlight', 'search_current']
        )
        fixture.text.added.clear()
        fixture.search.evict([1])
        self.assertEqual([tag[0] for tag in fixture.text.added], ['search_current'])

    def test_navigation_wraps_and_uses_stable_ids(self):
        fixture = LogSearchFixture(400)
        fixture.search.perform('line')
        fixture.search.prev()
        self.assertEqual(fixture.search.results[fixture.search.current_index][0], 400)
        fixture.search.next()
        self.assertEqual(fixture.search.results[fixture.search.current_index][0], 1)

    def test_empty_result_disables_navigation(self):
        fixture = LogSearchFixture(2)
        fixture.search.perform('missing')
        self.assertEqual(fixture.search.results, [])
        self.assertEqual(fixture.search.current_index, -1)
        self.assertEqual(fixture.label.text, '0/0')

    def test_refresh_colors_keeps_results_and_uses_theme(self):
        fixture = LogSearchFixture(2)
        fixture.search.perform('line')
        fixture.text.tag_configs.clear()
        fixture.search.refresh_colors()
        self.assertEqual(len(fixture.search.results), 2)
        self.assertEqual(
            fixture.text.tag_configs[0][1]['background'], mix_color('#222222', '#ffffff', 0.5)
        )

    def test_clear_state_clears_results(self):
        fixture = LogSearchFixture(2)
        fixture.search.perform('line')
        fixture.search.clear_state()
        self.assertEqual(fixture.search.results, [])
        self.assertEqual(fixture.search.query, '')
        self.assertEqual(fixture.label.text, '')

    def test_result_limit_is_capped(self):
        fixture = LogSearchFixture(MAX_SEARCH_RESULTS + 1)
        fixture.search.perform('line')
        self.assertEqual(len(fixture.search.results), MAX_SEARCH_RESULTS)
        self.assertTrue(fixture.search.truncated)


class SearchHintTests(unittest.TestCase):
    def make_bar(self, value: str = '', focused: bool = False) -> SearchBar:
        bar = object.__new__(SearchBar)
        bar._focused = focused
        bar.var = FakeVar(value)
        bar.entry = object()
        bar.hint = FakeHint()
        bar._get_scaling = lambda: 1.0
        bar._apply_focus_style = lambda: None
        return bar

    def test_empty_and_unfocused_shows_hint_over_entry(self):
        bar = self.make_bar()
        bar._update_hint()
        self.assertEqual(bar.hint.hidden, 0)
        self.assertEqual(bar.hint.place_calls[0]['x'], 6)

    def test_non_empty_text_hides_hint(self):
        bar = self.make_bar('luker')
        bar._update_hint()
        self.assertEqual(bar.hint.hidden, 1)

    def test_focus_handlers_toggle_hint(self):
        bar = self.make_bar()
        bar._on_focus_in()
        self.assertTrue(bar.focused)
        bar._on_focus_out()
        self.assertFalse(bar.focused)


if __name__ == '__main__':
    unittest.main()
