import datetime
import tkinter as tk
import unittest

from luker_launcher.log.store import LogEntry
from luker_launcher.log.window import LogDisplayWindow, fold_long_log_text, preview_entry
from luker_launcher.ui.log_view.display import (
    LogDisplay,
    configure_log_tags,
    get_tag_for_line,
    measure_log_indent,
)
from luker_launcher.ui.log_view.search import LogSearch


class FakeTextbox:
    def __init__(self) -> None:
        self.tags = {}

    def tag_configure(self, tag: str, **options: object) -> None:
        self.tags[tag] = options


class FakeLabel:
    def configure(self, **options: object) -> None:
        self.text = options["text"]


class ConfigureLogTagsTests(unittest.TestCase):
    def test_maps_every_tag_to_theme_colors(self):
        textbox = FakeTextbox()
        colors = {
            'text_muted': '#111111',
            'info': '#222222',
            'success': '#333333',
            'error': '#444444',
            'warning': '#555555',
            'accent': '#666666',
            'text_dim': '#777777',
        }
        configure_log_tags(textbox, colors)
        self.assertEqual(
            {tag: options['foreground'] for tag, options in textbox.tags.items()},
            {
                'time': '#111111',
                'info': '#222222',
                'success': '#333333',
                'error': '#444444',
                'warn': '#555555',
                'accent': '#666666',
                'dim': '#777777',
                'separator': '#666666',
                'long_log': '#111111',
            },
        )
        self.assertFalse(textbox.tags['separator']['elide'])

    def test_body_tag_uses_timestamp_width_as_hanging_indent(self):
        textbox = FakeTextbox()
        colors = {
            'text': '#888888',
            'text_muted': '#111111',
            'info': '#222222',
            'success': '#333333',
            'error': '#444444',
            'warning': '#555555',
            'accent': '#666666',
            'text_dim': '#777777',
        }
        configure_log_tags(textbox, colors, body_indent=73)
        self.assertEqual(textbox.tags['body'], {'lmargin1': 0, 'lmargin2': 73})

    def test_measure_indent_returns_zero_for_non_tk_widget(self):
        self.assertEqual(measure_log_indent(object()), 0)


@unittest.skipUnless(tk.TkVersion >= 8.6, '需要 Tk Text 验证真实行号')
class LogDisplayTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.text = tk.Text(self.root)
        self.label = FakeLabel()
        self.display = LogDisplay(lambda: self.text, self.label)
        self.timestamp = datetime.datetime(2026, 1, 2, 3, 4, 5)

    def tearDown(self):
        self.root.destroy()

    def entry(self, entry_id: int, text: str):
        return preview_entry(LogEntry(self.timestamp, text, entry_id))

    def test_timestamp_and_body_share_the_hanging_indent_tag(self):
        self.display.append([self.entry(1, '[信息] hello')], auto_scroll=False, count=1)
        self.assertEqual(self.text.get('1.0', '1.end'), '[03:04:05] [信息] hello')
        self.assertEqual(self.text.tag_names('1.0'), ('time', 'body'))
        self.assertIn('body', self.text.tag_names('1.16'))
        self.assertEqual(self.display.entry_ids, [1])
        self.assertEqual(self.display.entry_lines, [1])

    def test_long_preview_preserves_reference_without_rendering_full_text(self):
        text = '中文🙂' * 300
        self.display.append([self.entry(1, text)], auto_scroll=False, count=1)
        self.assertNotIn(text, self.text.get('1.0', 'end'))
        self.assertIn('已折叠', self.text.get('1.0', 'end'))
        self.display.append([self.entry(2, 'short')], auto_scroll=False, count=2)
        self.assertEqual(self.display.last_folded_entry.text, text)
        self.assertEqual(tuple(map(str, self.text.tag_ranges('long_log'))), ('1.0', '1.721'))

    def test_sliding_window_preserves_overlapping_text_and_aligned_ids(self):
        self.display.append(
            [self.entry(i, f'line {i}') for i in range(3)], auto_scroll=False, count=3
        )
        self.text.tag_add('retained', '2.0', '4.0')
        self.display.apply_window(
            [self.entry(i, f'line {i}') for i in range(1, 4)], auto_scroll=False, count=3
        )
        self.assertEqual(tuple(map(str, self.text.tag_ranges('retained'))), ('1.0', '3.0'))
        self.assertEqual(self.display.entry_ids, [1, 2, 3])
        self.assertEqual(
            self.text.get('1.0', 'end'),
            '[03:04:05] line 1\n[03:04:05] line 2\n[03:04:05] line 3\n\n',
        )
        self.assertEqual(self.display.text_position(3), ('3.11', '3.end'))

    def test_replay_extends_the_page_without_reinserting_the_prefix(self):
        page = [self.entry(i, f'line {i}') for i in range(2701, 3001)]
        self.display.apply_window(page[:200], auto_scroll=True, count=3000)
        self.text.tag_add('retained', '1.11', '1.end')
        self.display.apply_window(page, auto_scroll=True, count=3000)
        self.assertIn('retained', self.text.tag_names('1.11'))
        self.assertEqual(self.text.get('1.0', 'end').count('line '), 300)
        self.assertEqual(self.label.text, '3000 条日志')

    def test_noncontiguous_page_replaces_only_bounded_window(self):
        self.display.append(
            [self.entry(i, f'line {i}') for i in range(5)], auto_scroll=False, count=5
        )
        self.display.apply_window([self.entry(10, 'new page')], auto_scroll=False, count=10)
        self.assertEqual(self.display.entry_ids, [10])
        self.assertEqual(self.display.display_bytes, len(b'new page'))
        self.assertEqual(self.text.get('1.0', '1.end'), '[03:04:05] new page')

    def test_time_separator_does_not_shift_log_id(self):
        self.display.append([self.entry(1, 'first')], auto_scroll=False, count=1)
        self.display.append([self.entry(2, 'second')], auto_scroll=False, count=2)
        self.timestamp += datetime.timedelta(minutes=1)
        self.display.append([self.entry(3, 'third')], auto_scroll=False, count=3)
        self.assertEqual(self.display.entry_lines, [1, 1, 3])
        position = self.display.text_position(3)
        self.assertEqual(position, ('5.11', '5.end'))
        self.assertEqual(self.text.get(*position), 'third')

    def test_prefix_removal_preserves_body_positions_and_next_separator(self):
        first = self.entry(1, 'old')
        self.timestamp += datetime.timedelta(minutes=1)
        second = self.entry(2, 'middle\ncontinued')
        self.display.append([first, second], auto_scroll=False, count=2)
        self.assertEqual(self.display.text_position(2), ('4.11', '4.end'))
        self.timestamp += datetime.timedelta(minutes=1)
        third = self.entry(3, 'new')
        self.display.apply_window([second, third], auto_scroll=False, count=3)
        self.assertIsNone(self.display.text_position(1))
        self.assertEqual(self.display.entry_lines, [2, 3])
        self.assertEqual(self.display.text_position(2), ('1.11', '1.end'))
        self.assertEqual(self.display.text_position(3), ('5.11', '5.end'))
        self.assertEqual(self.text.get(*self.display.text_position(3)), 'new')
        incremental = self.text.get('1.0', 'end')
        self.display.render([second, third], count=3)
        self.assertEqual(self.text.get('1.0', 'end'), incremental)

    def test_cross_page_search_selects_original_text_after_separator_and_emoji(self):
        window = LogDisplayWindow(max_entries=3)
        later = self.timestamp + datetime.timedelta(minutes=1)
        window.replay(
            [
                LogEntry(self.timestamp, 'first', 1),
                LogEntry(later, 'line 1\n🙂 Straße target', 2),
                *(LogEntry(later, 'other', i) for i in range(3, 7)),
            ]
        )
        self.display.render(window.page(), count=window.total)
        self.assertIsNone(self.display.text_position(2))

        def locate(entry_id, column):
            self.assertTrue(window.center(entry_id))
            self.display.render(window.page(), count=window.total)
            search.refresh_visible()
            return self.display.text_position(entry_id, column)

        colors = dict.fromkeys(
            ('card', 'text', 'accent', 'on_accent', 'warning', 'text_muted'), '#222222'
        )
        search = LogSearch(
            lambda: self.text,
            FakeLabel(),
            tk.Frame(self.root),
            lambda: colors,
            find_entries=window.search,
            locate=locate,
            get_position=self.display.text_position,
        )
        for query, expected in [
            ('target', 'target'),
            ('SS', 'ß'),
            ('🙂', '🙂'),
            ('STRASSE', 'Straße'),
        ]:
            with self.subTest(query=query):
                search.perform(query)
                for tag in ('search_highlight', 'search_current'):
                    self.assertEqual(self.text.get(*self.text.tag_ranges(tag)), expected)

    def test_reset_clears_full_log_reference_and_line_mapping(self):
        self.display.append([self.entry(1, '中文🙂' * 300)], auto_scroll=False, count=1)
        self.display.reset()
        self.assertEqual(self.display.count, 0)
        self.assertEqual(self.label.text, "0 条日志")
        self.assertIsNone(self.display.last_folded_entry)
        self.assertEqual(self.display.entry_ids, [])
        self.assertEqual(self.display.entry_lines, [])
        self.assertEqual(self.display.display_bytes, 0)


class LongLogFormattingTests(unittest.TestCase):
    def test_short_text_is_unchanged(self):
        self.assertEqual(fold_long_log_text('中文 short'), ('中文 short', 8, False))

    def test_long_text_preserves_preview_and_reports_original_length(self):
        text = '中文🙂' + ('payload' * 200)
        preview, length, folded = fold_long_log_text(text)
        self.assertTrue(folded)
        self.assertEqual(length, len(text))
        self.assertEqual(preview[:512], text[:512])
        self.assertIn(f'{len(text) - 512:,}', preview)
        self.assertLess(len(preview), len(text))


class LogTagTests(unittest.TestCase):
    def test_launcher_tag(self):
        self.assertEqual(get_tag_for_line('[启动器] 已最小化到系统托盘'), 'accent')


if __name__ == '__main__':
    unittest.main()
