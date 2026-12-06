import datetime
import unittest
from unittest.mock import patch

from luker_launcher.log.store import LogEntry
from luker_launcher.ui.log_view.display import (
    LogDisplay,
    configure_log_tags,
    get_tag_for_line,
    measure_log_indent,
)
from luker_launcher.ui.log_view.formatting import fold_long_log_text


class FakeTextbox:
    def __init__(self) -> None:
        self.tags: dict[str, dict[str, object]] = {}

    def tag_configure(self, tag: str, **options: object) -> None:
        self.tags[tag] = options


class FakeInsertText:
    def __init__(self) -> None:
        self.parts: list[tuple[str, tuple[tuple[str, ...], ...]]] = []
        self.tagged: list[tuple[str, str, str]] = []

    def index(self, _index: str) -> str:
        return "1.0"

    def insert(self, _index: str, text: str, *tags: tuple[str, ...]) -> None:
        self.parts.append((text, tags))

    def tag_add(self, *args: str) -> None:
        self.tagged.append(args)


class FakeLabel:
    def configure(self, **_options: object) -> None:
        pass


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
        self.assertTrue(textbox.tags['long_log']['underline'])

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


class InsertEntryTests(unittest.TestCase):
    def test_timestamp_and_body_share_the_hanging_indent_tag(self):
        textbox = FakeInsertText()
        display = LogDisplay(lambda: textbox, FakeLabel())

        display._insert_entry(
            textbox,
            "[信息] hello",
            datetime.datetime(2026, 1, 2, 3, 4, 5),
        )

        self.assertEqual(
            textbox.parts,
            [
                ("[03:04:05] ", (("time", "body"),)),
                ("[信息] hello\n", (("info", "body"),)),
            ],
        )


class LongLogDisplayTests(unittest.TestCase):
    def test_short_text_is_unchanged(self):
        self.assertEqual(fold_long_log_text('中文 short'), ('中文 short', 8, False))

    def test_long_text_preserves_preview_and_reports_original_length(self):
        text = '中文🙂' + ('payload' * 200)
        preview, length, folded = fold_long_log_text(text)

        self.assertTrue(folded)
        self.assertEqual(length, len(text))
        self.assertEqual(preview[:512], text[:512])
        self.assertIn(f'{len(text) - 512:,}', preview)
        self.assertIn('请查看原文', preview)
        self.assertLess(len(preview), len(text))

    def test_preview_does_not_include_full_long_body(self):
        textbox = FakeInsertText()
        display = LogDisplay(lambda: textbox, FakeLabel())
        text = '中文🙂' * 300

        display._insert_entry(textbox, text, datetime.datetime(2026, 1, 2, 3, 4, 5))

        inserted = textbox.parts[1][0]
        self.assertNotIn(text, inserted)
        self.assertIn('已折叠', inserted)
        self.assertEqual(display.last_folded_entry.text, text)
        self.assertEqual(display.last_folded_index, '1.0')
        self.assertEqual(textbox.tagged, [('long_log', '1.0 linestart', '1.0 lineend')])

    def test_removed_long_log_cannot_be_exported(self):
        text = FakeInsertText()
        display = LogDisplay(lambda: text, FakeLabel())
        display.last_folded_index = '1.0'
        display.last_folded_entry = LogEntry(datetime.datetime.now(), 'long')
        display.entry_lines.append(1)
        display.entry_bytes.append(4)
        display.bytes = 4
        text.configure = lambda **_options: None
        text.delete = lambda *_args: None

        with patch('luker_launcher.ui.log_view.display.MAX_LOG_ENTRIES', 0):
            display.trim()

        self.assertIsNone(display.last_folded_entry)
        self.assertIsNone(display.last_folded_index)

    def test_reset_clears_full_log_reference(self):
        display = LogDisplay(lambda: FakeInsertText(), FakeLabel())
        display.last_folded_entry = LogEntry(datetime.datetime.now(), 'long')
        display.last_folded_index = '10.0'

        display.reset()

        self.assertIsNone(display.last_folded_entry)
        self.assertIsNone(display.last_folded_index)


class LogTagTests(unittest.TestCase):
    def test_launcher_tag(self):
        self.assertEqual(
            get_tag_for_line("[启动器] 已最小化到系统托盘"),
            "accent",
        )


if __name__ == "__main__":
    unittest.main()
