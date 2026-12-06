import datetime
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from luker_launcher.log.store import LogEntry, LogStore
from luker_launcher.log.window import LogDisplayWindow
from luker_launcher.services.readiness import LukerState
from luker_launcher.theme import PRESET_THEMES
from luker_launcher.ui.log_window import LogWindow


class FakeOverlay:
    def __init__(self) -> None:
        self.placed = False
        self.lifts = 0

    def place(self, **_kwargs: object) -> None:
        self.placed = True

    def place_forget(self) -> None:
        self.placed = False

    def lift(self) -> None:
        self.lifts += 1


class FakeLabel:
    def __init__(self) -> None:
        self.options: dict[str, object] = {}

    def configure(self, **kwargs: object) -> None:
        self.options.update(kwargs)

    def winfo_manager(self) -> str:
        return ''

    def place(self, **_kwargs: object) -> None:
        pass

    def place_forget(self) -> None:
        pass

    def lift(self) -> None:
        pass


class FakeBanner:
    def __init__(self) -> None:
        self.options: dict[str, object] = {}
        self.manager = ""
        self.pack_calls = 0
        self.forget_calls = 0

    def configure(self, **kwargs: object) -> None:
        self.options.update(kwargs)

    def winfo_manager(self) -> str:
        return self.manager

    def pack(self, **_kwargs: object) -> None:
        self.manager = "pack"
        self.pack_calls += 1

    def pack_forget(self) -> None:
        self.manager = ""
        self.forget_calls += 1


class FakeDisplay:
    def __init__(self, count: int = 0, index: str | None = None) -> None:
        self.count = count
        self.last_error_index = index
        self.last_folded_entry: LogEntry | None = None


class FakeLogs:
    def __init__(self, error: LogEntry | None = None) -> None:
        self.last_error = error
        self.display = LogDisplayWindow()
        self._store = LogStore()

    def original(self, entry_id: int) -> LogEntry | None:
        return next((entry for entry in self._store.snapshot() if entry.id == entry_id), None)


class LogWindowStateTests(unittest.TestCase):
    def make_window(
        self,
        *,
        count: int = 0,
        state: LukerState = LukerState.STOPPED,
        replaying: bool = False,
        error: LogEntry | None = None,
        index: str | None = None,
    ) -> LogWindow:
        window = object.__new__(LogWindow)
        window.COLORS = PRESET_THEMES["keji_orange"]
        window._luker_state = state
        window._replaying = replaying
        window._display = FakeDisplay(count, index)
        window._logs = FakeLogs(error)
        window._overlay = FakeOverlay()
        window._overlay_title = FakeLabel()
        window._overlay_detail = FakeLabel()
        window._overlay_job = None
        window._error_banner = FakeBanner()
        window._error_label = FakeLabel()
        window._error_reveal_job = None
        window._full_log_banner = FakeBanner()
        window._full_log_label = FakeLabel()
        window._full_log = None
        window._new_logs_button = FakeLabel()
        window._log_scroll_job = None
        window._log_scroll_range = None
        window.log_text = object()
        window.jobs: list[tuple[int, object]] = []
        window.cancelled: list[str] = []
        window.after = lambda delay, callback: (
            window.jobs.append((delay, callback)),
            "job",
        )[1]
        window.after_cancel = window.cancelled.append
        return window

    def test_stopped_empty_state_shows_start_hint(self):
        window = self.make_window()

        window._update_log_state()

        self.assertTrue(window._overlay.placed)
        self.assertEqual(window._overlay_title.options["text"], "还没有日志")
        self.assertIn("开始", window._overlay_detail.options["text"])

    def test_starting_empty_state_shows_starting_text(self):
        window = self.make_window(state=LukerState.STARTING)

        window._update_log_state()

        self.assertEqual(window._overlay_title.options["text"], "正在启动 Luker…")

    def test_replay_shows_loading_after_delay(self):
        window = self.make_window(replaying=True)

        window._update_log_state()

        self.assertFalse(window._overlay.placed)
        self.assertEqual(window.jobs[0][0], 120)
        window.jobs[0][1]()
        self.assertTrue(window._overlay.placed)
        self.assertEqual(window._overlay_title.options["text"], "正在加载日志…")

    def test_replay_with_entries_hides_overlay(self):
        window = self.make_window(count=1, replaying=True)

        window._update_log_state()

        self.assertFalse(window._overlay.placed)

    def test_error_banner_shows_then_hides(self):
        error = LogEntry(datetime.datetime.now(), "[错误] 启动失败")
        window = self.make_window(count=1, error=error, index="1.0")

        window._update_log_state()
        self.assertEqual(window._error_banner.manager, "pack")
        self.assertTrue(str(window._error_label.options["text"]).startswith("最近错误 ·"))

        window._display.count = 0
        window._update_log_state()
        self.assertEqual(window._error_banner.manager, "")

    def test_full_log_banner_tracks_the_folded_entry_not_last_error(self):
        old_error = LogEntry(datetime.datetime.now(), '[错误] earlier')
        folded = LogEntry(datetime.datetime.now(), '[信息] ' + '中文🙂' * 300)
        window = self.make_window(count=2, error=old_error)
        window._logs.display.append([folded], [])
        window._logs._store.append(folded.text, folded.timestamp)
        folded = window._logs._store.snapshot()[-1]
        window._logs.display.replay([folded])
        window._logs.last_error = old_error

        window._update_full_log_banner()

        self.assertIs(window._full_log, folded)
        self.assertEqual(window._full_log_banner.manager, 'pack')
        self.assertIn(f'{len(folded.text):,}', window._full_log_label.options['text'])

    def test_full_log_banner_hides_when_folded_entry_is_trimmed(self):
        window = self.make_window(count=1)
        entry = LogEntry(datetime.datetime.now(), 'long' * 200)
        window._logs.display.append([entry], [])
        window._update_full_log_banner()

        window._logs.display.append([], [entry.id])
        window._update_full_log_banner()

        window._display.last_folded_entry = None
        window._update_full_log_banner()

        self.assertIsNone(window._full_log)
        self.assertEqual(window._full_log_banner.manager, '')

    def test_full_log_is_only_written_after_user_chooses_a_path(self):
        entry = LogEntry(
            datetime.datetime(2026, 12, 6, 12, 0, 0),
            '[信息] 中文🙂\ncomplete line',
        )
        window = self.make_window()
        window._full_log = entry
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'complete.txt'
            with (
                patch(
                    'luker_launcher.ui.log_window.filedialog.asksaveasfilename',
                    return_value='',
                ) as choose,
                patch('luker_launcher.ui.log_window.messagebox.showinfo') as info,
            ):
                window._view_full_log()
                self.assertFalse(target.exists())

                choose.return_value = str(target)
                window._view_full_log()
                info.assert_called_once()
            self.assertEqual(
                target.read_text(encoding='utf-8'),
                '[2026-12-06 12:00:00] [信息] 中文🙂\ncomplete line\n',
            )

    def test_full_log_write_failure_does_not_claim_success(self):
        window = self.make_window()
        window._full_log = LogEntry(datetime.datetime.now(), '完整日志')
        with (
            patch(
                'luker_launcher.ui.log_window.filedialog.asksaveasfilename',
                return_value='unused.txt',
            ),
            patch.object(Path, 'write_text', side_effect=OSError('read only')),
            patch('luker_launcher.ui.log_window.messagebox.showerror') as error,
            patch('luker_launcher.ui.log_window.messagebox.showinfo') as info,
        ):
            window._view_full_log()

        error.assert_called_once()
        info.assert_not_called()

    def test_clear_reset_removes_full_log_banner(self):
        window = self.make_window()
        entry = LogEntry(datetime.datetime.now(), 'long' * 200)
        window._full_log = entry
        window._logs.display.append([entry], [])
        text = type(
            'Text',
            (),
            {
                'configure': lambda *_args, **_kwargs: None,
                'delete': lambda *_args: None,
            },
        )()
        window.search = type('Search', (), {'reset': lambda _self: None})()
        window._get_textbox = lambda: text
        window._display.reset = lambda: setattr(window._display, 'last_folded_entry', None)
        window._logs.display.reset()

        window._reset_log_display()

        self.assertIsNone(window._full_log)
        self.assertEqual(window._full_log_banner.manager, '')

    def test_replay_state_callback_updates_flag(self):
        window = self.make_window()
        window._on_replay_state_change(True)
        self.assertTrue(window._replaying)
        window._on_replay_state_change(False)
        self.assertFalse(window._replaying)


if __name__ == "__main__":
    unittest.main()
