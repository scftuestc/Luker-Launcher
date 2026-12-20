import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from luker_launcher.application.browser_coordinator import BrowserCoordinator
from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.project import ProjectProfile
from luker_launcher.services.runtime import RuntimeSession
from tests.support.runners import FakePoster, RecordingRunner


class BrowserCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.session = RuntimeSession(1, Path('C:/Luker'), 123, 8000, True)
        self.current = self.session
        self.process = SimpleNamespace(current_session=lambda: self.current, busy=False)
        self.config = Mock(use_pwa_mode=False)
        self.config.get_browser_target.return_value = (
            ProjectProfile.LUKER,
            "http://127.0.0.1:9000",
        )
        self.poster = FakePoster()
        self.runner = RecordingRunner()
        self.now = 0
        self.opens = Mock()
        self.logs = []
        self.timers = []
        self.browser = BrowserCoordinator(
            process=self.process,
            config=self.config,
            task_runner=self.runner,
            post_ui=self.poster,
            log=self.logs.append,
            open_browser=self.opens,
            lifecycle=LifecycleState(),
            schedule=lambda delay, callback: self.timers.append((delay, callback)),
            clock=lambda: self.now,
        )

    def run_open(self):
        self.assertTrue(self.browser.busy)
        self.runner.workers[0]()
        self.assertEqual(len(self.poster.controls), 1)
        self.poster.run_controls()
        self.assertFalse(self.browser.busy)

    def test_manual_open_uses_live_session_before_ready(self):
        self.browser.open()
        self.run_open()
        self.opens.assert_called_once_with(
            self.session.url, prefer_pwa=True, project=ProjectProfile.LUKER
        )
        self.config.get_browser_target.assert_not_called()

    def test_manual_open_without_managed_session_keeps_configured_fallback(self):
        self.current = None
        self.browser.open()
        self.config.get_browser_target.return_value = (
            ProjectProfile.LUKER,
            "http://127.0.0.1:9999",
        )
        self.run_open()
        self.opens.assert_called_once_with(
            "http://127.0.0.1:9000", prefer_pwa=False, project=ProjectProfile.LUKER
        )

    def test_invalid_port_does_not_open_unrelated_service(self):
        self.current = None
        self.config.get_browser_target.return_value = (ProjectProfile.SILLYTAVERN, None)
        self.browser.open()
        self.assertIn("SillyTavern 端口", self.logs[-1])
        self.assertEqual(self.runner.workers, [])
        self.assertFalse(self.browser.busy)

    def test_manual_open_cancels_pending_auto(self):
        self.browser.schedule_auto_open_if_needed()
        self.assertTrue(self.browser.auto_pending)
        self.browser.open()
        self.run_open()
        self.session.ready.set()
        self.browser.on_state_change()
        self.assertFalse(self.browser.auto_pending)
        self.assertEqual(len(self.runner.workers), 1)
        self.assertEqual(self.logs, [])

    def test_manual_open_before_initial_completion_prevents_second_open(self):
        self.browser.open()
        self.run_open()
        self.session.ready.set()
        self.browser.schedule_auto_open_if_needed()
        self.assertEqual(len(self.runner.workers), 1)
        self.assertEqual(self.timers, [])

    def test_automatic_open_requires_shared_ready_event_and_runs_only_once(self):
        self.browser.schedule_auto_open_if_needed()
        self.assertEqual(self.timers[0][0], 30000)
        self.browser.on_state_change()
        self.assertEqual(self.runner.workers, [])
        self.session.ready.set()
        self.browser.on_state_change()
        self.run_open()
        self.browser.on_state_change()
        self.browser.schedule_auto_open_if_needed()
        self.now = 31
        self.timers[0][1]()
        self.assertEqual(len(self.runner.workers), 1)
        self.opens.assert_called_once_with(
            self.session.url, prefer_pwa=True, project=ProjectProfile.LUKER
        )
        self.assertIn("检测到 Luker 已启动", self.logs[0])
        self.assertEqual(len(self.logs), 1)
        self.config.get_browser_target.assert_not_called()

    def test_already_ready_before_initial_control_callback(self):
        self.session.ready.set()
        self.browser.schedule_auto_open_if_needed()
        self.run_open()
        self.opens.assert_called_once_with(
            self.session.url, prefer_pwa=True, project=ProjectProfile.LUKER
        )

    def test_busy_rejects_second_manual_open(self):
        self.browser.open()
        self.browser.open()
        self.assertEqual(len(self.runner.workers), 1)

    def test_no_auto_request_after_failed_start(self):
        self.current = None
        self.browser.schedule_auto_open_if_needed()
        self.assertFalse(self.browser.auto_pending)
        self.assertEqual(self.runner.workers, [])
        self.assertEqual(self.timers, [])

    def test_non_pwa_session_is_not_opened_even_when_settings_changed(self):
        self.config.use_pwa_mode = True
        self.current = RuntimeSession(1, self.session.path, 123, 8000, False)
        self.browser.schedule_auto_open_if_needed()
        self.assertFalse(self.browser.auto_pending)
        self.assertEqual(self.timers, [])

    def test_timeout_cancels_and_reports_once(self):
        self.browser.schedule_auto_open_if_needed()
        self.now = 30
        self.timers[0][1]()
        self.assertFalse(self.browser.auto_pending)
        self.session.ready.set()
        self.browser.on_state_change()
        self.assertEqual(self.runner.workers, [])
        self.assertIn("等待 Luker 启动超时", self.logs[0])

    def test_delayed_ready_notification_after_deadline_does_not_open(self):
        self.browser.schedule_auto_open_if_needed()
        self.now = 31
        self.session.ready.set()
        self.browser.on_state_change()
        self.assertEqual(self.runner.workers, [])

    def test_replaced_session_cannot_consume_pending_request(self):
        self.browser.schedule_auto_open_if_needed()
        self.session.ready.set()
        self.current = RuntimeSession(2, self.session.path, 123, 8000, True)
        self.current.ready.set()
        self.browser.on_state_change()
        self.assertFalse(self.browser.auto_pending)
        self.assertEqual(self.runner.workers, [])

    def test_stop_before_ready_cancels_without_timeout_message(self):
        self.browser.schedule_auto_open_if_needed()
        self.current = None
        self.now = 31
        self.timers[0][1]()
        self.assertFalse(self.browser.auto_pending)
        self.assertEqual(self.logs, [])

    def queue_auto_open(self):
        self.session.ready.set()
        self.browser.schedule_auto_open_if_needed()

    def assert_open_skipped(self):
        self.run_open()
        self.opens.assert_not_called()
        self.assertEqual(self.logs, [])

    def test_queued_auto_open_skips_replacement(self):
        self.queue_auto_open()
        self.current = RuntimeSession(2, self.session.path, 123, 8000, True)
        self.assert_open_skipped()

    def test_queued_auto_open_skips_stopping_instance(self):
        self.queue_auto_open()
        self.process.busy = True
        self.assert_open_skipped()

    def test_queued_auto_open_skips_exit(self):
        self.queue_auto_open()
        self.browser.lifecycle.exiting = True
        self.assert_open_skipped()

    def test_manual_open_skips_replaced_session(self):
        self.browser.open()
        self.current = None
        self.run_open()
        self.opens.assert_not_called()

    def test_exiting_rejects_open_and_clears_pending(self):
        self.browser.schedule_auto_open_if_needed()
        self.browser.lifecycle.exiting = True
        self.browser.on_state_change()
        self.browser.open()
        self.assertFalse(self.browser.auto_pending)
        self.assertEqual(self.runner.workers, [])

    def test_finish_resets_busy_when_ui_pump_is_inactive(self):
        self.poster.accept = False
        self.browser.open()
        self.runner.workers[0]()
        self.assertFalse(self.browser.busy)

    def test_thread_failure_resets_busy(self):
        self.runner.started = False
        with self.assertLogs("luker_launcher.application.browser_coordinator", level="ERROR"):
            self.browser.open()
        self.assertFalse(self.browser.busy)


if __name__ == "__main__":
    unittest.main()
