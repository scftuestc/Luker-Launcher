"""版本检查、结果投递和路径缓存。"""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.application.update_coordinator import UpdateCoordinator
from luker_launcher.services.version_models import VersionCheck
from tests.support.runners import FakePoster, RecordingRunner
from tests.support.updates import FakeSettingsWindow, remote_check
from tests.support.versions import local_version


class UpdateCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.window = FakeSettingsWindow()
        self.poster = FakePoster()
        self.runner = RecordingRunner()
        self.logs: list[str] = []
        self.config = SimpleNamespace(luker_path="C:/Luker")
        manager = SimpleNamespace(luker_path=Path("C:/Luker"), is_running=True)
        self.lifecycle = LifecycleState()
        self.local_only = VersionCheck("C:/Luker", local_version(), None, None)
        self.check_versions = Mock(return_value=self.local_only)
        self.read_local = Mock(return_value=local_version())
        self.coordinator = UpdateCoordinator(
            config=self.config,
            process=SimpleNamespace(manager=manager),
            task_runner=self.runner,
            post_ui=self.poster,
            log=self.logs.append,
            lifecycle=self.lifecycle,
            settings_provider=lambda: self.window,
            check_versions=self.check_versions,
            read_local=self.read_local,
        )

    def test_check_runs_worker_and_delivers_result(self):
        self.assertTrue(self.coordinator.request_check())
        self.assertTrue(self.coordinator.checking)
        self.check_versions.assert_not_called()
        self.runner.workers[0]()

        self.check_versions.assert_called_once_with("C:/Luker", running_path=str(Path("C:/Luker")))
        self.assertFalse(self.coordinator.checking)
        self.assertEqual(len(self.poster.controls), 1)
        self.assertIsNone(self.window.check)
        self.poster.run_controls()
        self.assertIs(self.window.check, self.check_versions.return_value)

    def test_check_without_settings_window_returns_false(self):
        self.window = None
        self.assertFalse(self.coordinator.request_check())

    def test_check_rejected_when_busy_updating_or_exiting(self):
        self.coordinator.checking = True
        self.assertFalse(self.coordinator.request_check())

        self.coordinator.checking = False
        self.coordinator.updating = True
        self.assertFalse(self.coordinator.request_check())

        self.coordinator.updating = False
        self.lifecycle.exiting = True
        self.assertFalse(self.coordinator.request_check())
        self.assertEqual(self.runner.workers, [])

    def test_check_exception_becomes_error_result(self):
        self.check_versions.side_effect = RuntimeError("boom")

        self.assertTrue(self.coordinator.request_check())
        with self.assertLogs("luker_launcher.application.update_coordinator", level="ERROR"):
            self.runner.workers[0]()
        self.poster.run_controls()

        self.read_local.assert_called_once_with("C:/Luker", running_path=str(Path("C:/Luker")))
        self.assertIsNotNone(self.window.check)
        self.assertIn("检查版本失败", self.window.check.error)
        self.assertFalse(self.coordinator.checking)

    def test_check_logs_release_and_commit_summary(self):
        self.check_versions.return_value = remote_check()
        self.coordinator.request_check()
        self.runner.workers[0]()

        joined = "\n".join(self.logs)
        self.assertIn("正在检查 Luker 版本", joined)
        self.assertIn(f"当前版本：提交 {'a' * 40} · 2026-10-26", joined)
        self.assertIn(f"最新发行版：v2.8.0 · 发布于 2026-10-01 · 提交 {'b' * 40}", joined)
        self.assertIn(f"最新提交：2026-10-26 · {'c' * 40}", joined)

    def test_check_logs_error_without_targets(self):
        self.check_versions.return_value = VersionCheck(
            "C:/Luker", local_version(), None, None, error="api failed"
        )
        self.coordinator.request_check()
        self.runner.workers[0]()
        self.assertIn("[错误] api failed", self.logs)

    def test_check_logs_warning_when_fetch_fails_with_targets(self):
        self.check_versions.return_value = remote_check(error="fetch failed")
        self.coordinator.request_check()
        self.runner.workers[0]()
        self.assertIn("[警告] fetch failed", self.logs)

    def test_successful_check_is_cached(self):
        self.check_versions.return_value = remote_check()
        self.coordinator.request_check()
        self.runner.workers[0]()
        self.poster.run_controls()
        self.assertIs(self.coordinator.version_check_cache, self.check_versions.return_value)

    def test_error_without_targets_is_not_cached(self):
        self.coordinator.version_check_cache = remote_check()
        result = VersionCheck("C:/Luker", local_version(), None, None, error="api failed")
        self.coordinator.version_check_seq = 1

        self.coordinator.deliver_check(result, 1)

        self.assertIsNone(self.coordinator.version_check_cache)
        self.assertIs(self.window.check, result)

    def test_new_request_invalidates_cached_choices_immediately(self):
        self.coordinator.version_check_cache = remote_check()
        self.assertTrue(self.coordinator.request_check())
        self.assertIsNone(self.coordinator.current_check())

    def test_closed_window_still_caches_result(self):
        result = remote_check()
        self.window = None
        self.coordinator.version_check_seq = 1

        self.coordinator.deliver_check(result, 1)

        self.assertIs(self.coordinator.version_check_cache, result)

    def test_stale_result_is_ignored(self):
        self.coordinator.version_check_seq = 2
        self.coordinator.deliver_check(remote_check(), 1)
        self.assertIsNone(self.coordinator.version_check_cache)
        self.assertIsNone(self.window.check)

    def test_result_for_other_path_is_ignored(self):
        self.config.luker_path = "D:/Other"
        self.coordinator.version_check_seq = 1
        self.coordinator.deliver_check(remote_check(), 1)
        self.assertIsNone(self.coordinator.version_check_cache)
        self.assertIsNone(self.window.check)

    def test_current_check_returns_cached_result_for_same_path(self):
        self.coordinator.version_check_cache = self.local_only
        self.assertIs(self.coordinator.current_check(), self.local_only)
        self.assertIs(self.coordinator.version_check_cache, self.local_only)

    def test_current_check_drops_cache_when_path_changes_or_is_missing(self):
        for path in ("D:/Other", None):
            with self.subTest(path=path):
                self.coordinator.version_check_cache = self.local_only
                self.config.luker_path = path
                self.assertIsNone(self.coordinator.current_check())
                self.assertIsNone(self.coordinator.version_check_cache)

    def test_path_change_invalidates_cache_and_check(self):
        self.coordinator.checking = True
        self.coordinator.version_check_cache = self.local_only
        self.coordinator.version_check_seq = 1

        self.coordinator.path_changed()

        self.assertFalse(self.coordinator.checking)
        self.assertIsNone(self.coordinator.version_check_cache)
        self.assertEqual(self.coordinator.version_check_seq, 2)

    def test_thread_failure_resets_checking(self):
        self.runner.started = False
        with self.assertLogs("luker_launcher.application.update_coordinator", level="ERROR"):
            self.assertFalse(self.coordinator.request_check())
        self.assertFalse(self.coordinator.checking)


if __name__ == "__main__":
    unittest.main()
