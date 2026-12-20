"""更新预检、停服、恢复与自动重启。"""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.application.process_coordinator import ProcessCoordinator
from luker_launcher.application.update_coordinator import UpdateCoordinator
from luker_launcher.endpoints import ServerAddress
from luker_launcher.project import ProjectProfile
from luker_launcher.services import git, version
from luker_launcher.services.version_models import UpdateProgress, UpdateResult, UpdateTarget
from tests.support.runners import FakePoster, RecordingRunner
from tests.support.updates import FakeSettingsWindow, remote_check
from tests.support.versions import local_version

TARGET = UpdateTarget(kind="release", label="v2.8.0", sha="b" * 40, tag="v2.8.0")


class FakeManager:
    def __init__(self, path: str, running: bool) -> None:
        self.luker_path = Path(path)
        self.project = ProjectProfile.LUKER
        self.server_port = 8000
        self.running_pid = 123 if running else None
        self.stop_result = True
        self.start_result = True
        self.events: list[str] = []

    @property
    def is_running(self) -> bool:
        return self.running_pid is not None

    def stop(self) -> bool:
        self.events.append("stop")
        if self.stop_result:
            self.running_pid = None
        return self.stop_result

    def start(self) -> bool:
        self.events.append("start")
        if self.start_result:
            self.running_pid = 456
        return self.start_result


class ControlledProcessCoordinator(ProcessCoordinator):
    """使用实际的进程协调器，由测试控制新会话的就绪时机。"""

    def on_start(self, session):
        session.ready.set()

    def start_manager(self, manager):
        session = super().start_manager(manager)
        if session is not None:
            self.on_start(session)
        return session


class UpdateExecutionTests(unittest.TestCase):
    def setUp(self):
        self.project = self.enterContext(
            patch.object(version, "detect_project", return_value=ProjectProfile.LUKER)
        )
        self.process_project = self.enterContext(
            patch(
                "luker_launcher.application.process_coordinator.detect_project",
                return_value=ProjectProfile.LUKER,
            )
        )
        self.remote = self.enterContext(patch.object(version, "_verify_remote_target"))
        self.external = self.enterContext(
            patch(
                "luker_launcher.application.update_coordinator.external_instance_error",
                return_value=None,
            )
        )
        self.enterContext(patch.object(git, "is_ancestor", return_value=True))
        self.enterContext(patch.object(git, "verify_checkout"))

    def make_coordinator(
        self,
        *,
        running: bool = True,
        manager_path: str = "C:/Luker",
        local=None,
        result: UpdateResult | None = None,
    ) -> UpdateCoordinator:
        self.window = FakeSettingsWindow()
        self.poster = FakePoster()
        self.runner = RecordingRunner()
        self.logs: list[str] = []
        self.read_baseline = Mock(return_value=local or local_version())
        self.applies: list[tuple[str, UpdateTarget]] = []
        self.manager = FakeManager(manager_path, running)
        self.config = SimpleNamespace(
            luker_path="C:/Luker",
            use_pwa_mode=False,
            get_server_options=Mock(return_value=(8000, ServerAddress())),
        )
        self.lifecycle = LifecycleState()
        self.result = result or UpdateResult(True, False, "updated", True)

        def apply_update(plan, *, ensure_idle, on_stage=None):
            ensure_idle()
            self.applies.append((str(Path(plan.original.repo_path)), plan.target))
            if on_stage is not None:
                on_stage("installing", "installing")
                if self.result.success:
                    on_stage("done", self.result.message)
            return self.result

        shared = dict(
            config=self.config,
            task_runner=self.runner,
            post_ui=self.poster,
            log=self.logs.append,
            lifecycle=self.lifecycle,
        )
        self.process = ControlledProcessCoordinator(**shared)
        self.process.manager = self.manager
        self.coordinator = UpdateCoordinator(
            **shared,
            process=self.process,
            settings_provider=lambda: self.window,
            read_baseline=self.read_baseline,
            apply_update=apply_update,
        )
        self.coordinator.version_check_cache = remote_check()
        return self.coordinator

    def run_worker(self) -> None:
        self.assertTrue(self.coordinator.updating)
        self.assertTrue(self.process.busy)
        self.assertEqual(len(self.runner.workers), 1)
        self.runner.workers[0]()
        # 更新线程结束时仍需等待 UI 接收完成通知，才可接受新进程操作。
        self.assertTrue(self.process.busy)
        self.poster.run_controls()
        self.assertFalse(self.coordinator.updating)
        self.assertFalse(self.process.busy)

    def run_update(self) -> None:
        self.assertTrue(self.coordinator.apply_update_target(TARGET))
        self.run_worker()

    def test_update_stops_applies_and_restarts(self):
        coordinator = self.make_coordinator()

        self.assertTrue(coordinator.apply_update_target(TARGET))

        self.read_baseline.assert_not_called()
        self.run_worker()

        self.assertEqual(self.manager.events, ["stop", "start"])
        self.assertEqual(self.applies, [(str(self.manager.luker_path), TARGET)])
        self.assertEqual(
            [progress.stage for progress in self.window.progress],
            [
                "checking",
                "fetching",
                "stopping",
                "installing",
                "done",
                "restarting",
                "waiting",
                "done",
            ],
        )
        # 代码切换完成时仍在更新中，只有重启就绪后才能解除忙碌。
        self.assertTrue(all(progress.busy for progress in self.window.progress[:-1]))
        self.assertFalse(self.window.progress[-1].busy)
        self.assertIsNone(coordinator.version_check_cache)
        self.assertEqual(self.logs.count("[启动器] updated；Luker 已重启并就绪"), 1)
        self.assertEqual(self.process.current_session().pid, 456)
        self.assertEqual(self.poster.posted, [])

    def test_reports_created_process_before_waiting_for_session_readiness(self):
        self.make_coordinator()
        observed = []

        def start(session):
            def ready(_timeout):
                self.poster.run_controls()
                progress = self.window.progress[-1]
                observed.append((progress.stage, progress.busy, progress.message))
                session.ready.set()

            session.ready.wait = ready

        self.process.on_start = start
        self.run_update()
        self.assertEqual(len(observed), 1)
        stage, busy, message = observed[0]
        self.assertEqual(stage, "waiting")
        self.assertTrue(busy)
        self.assertIn("updated", message)
        self.assertIn("PID 456", message)
        self.assertIn("等待服务就绪", message)
        self.assertEqual(self.window.progress[-1].stage, "done")
        self.assertIn("已重启并就绪", self.window.progress[-1].message)

    def test_immediate_process_exit_and_spawn_failure_never_report_restarted(self):
        for spawn in (False, True):
            with self.subTest(spawn=spawn):
                self.make_coordinator()
                self.manager.start_result = spawn
                self.process.on_start = lambda _session: self.manager.stop()
                self.run_update()
                final = self.window.progress[-1]
                self.assertEqual(final.level, "error")
                self.assertIn("updated", final.message)
                self.assertIn("已退出" if spawn else "启动失败", final.message)
                self.assertFalse(any("已重启" in log for log in self.logs))

    def test_exited_after_ready_before_ui_delivery_is_not_a_success(self):
        coordinator = self.make_coordinator()
        coordinator.apply_update_target(TARGET)
        self.runner.workers[0]()
        self.manager.stop()
        self.poster.run_controls()
        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("已退出", self.window.progress[-1].message)
        self.assertFalse(any("已重启" in log for log in self.logs))

    def test_wait_aborts_on_shutdown_path_change_or_reused_pid(self):
        for reason in ("退出", "路径已更改", "实例已切换"):
            with self.subTest(reason=reason):
                coordinator = self.make_coordinator()

                def start(session, reason=reason, coordinator=coordinator):
                    def invalidate(_timeout):
                        if reason == "退出":
                            self.lifecycle.exiting = True
                        elif reason == "路径已更改":
                            coordinator.path_changed()
                        else:
                            # 假进程每次启动均获得 PID 456，重启只改变会话身份。
                            self.manager.stop()
                            self.process.start_manager(self.manager)
                        session.ready.set()

                    session.ready.wait = invalidate

                self.process.on_start = start
                self.run_update()
                self.assertIn(reason, self.window.progress[-1].message)
                self.assertEqual(self.window.progress[-1].stage, "error")
                if reason == "实例已切换":
                    self.assertEqual(self.process.current_session().pid, 456)

    def test_timeout_preserves_live_process_and_code_result_including_recovery(self):
        for result in (UpdateResult(True, False, 'updated'), UpdateResult(False, True, 'restored')):
            with (
                self.subTest(result=result),
                patch("luker_launcher.application.update_coordinator.RESTART_READY_TIMEOUT", 0),
            ):
                self.make_coordinator(result=result)
                self.process.on_start = lambda _session: None
                self.run_update()
                final = self.window.progress[-1]
                self.assertEqual(final.stage, "error")
                self.assertIn(result.message, final.message)
                self.assertIn("等待服务就绪超时", final.message)
                self.assertNotIn("手动启动", final.message)
                self.assertEqual(self.manager.events, ["stop", "start"])
                self.assertTrue(self.manager.is_running)

    def test_new_port_is_checked_only_after_stop_and_used_on_restart(self):
        self.make_coordinator()
        self.config.get_server_options.return_value = (9000, ServerAddress())
        self.run_update()
        self.assertEqual(
            [c.args[1] for c in self.external.call_args_list], [8000, 8000, 9000, 9000]
        )
        self.assertEqual(self.process.current_session().port, 9000)

    def test_cache_required_before_stopping(self):
        coordinator = self.make_coordinator()
        coordinator.version_check_cache = None
        self.run_update()
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])
        self.remote.assert_not_called()
        self.assertIn("重新检查", self.window.progress[-1].message)

    def test_unmanaged_server_prevents_update_before_git_or_stop(self):
        coordinator = self.make_coordinator(running=False)
        self.external.return_value = "请先停止外部 Luker"
        coordinator.apply_update_target(TARGET)
        self.external.assert_not_called()
        self.run_worker()
        self.external.assert_called_once_with(self.manager.luker_path, 8000, None)
        self.read_baseline.assert_not_called()
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])
        self.assertIn("外部 Luker", self.window.progress[-1].message)

    def test_external_instance_during_fetch_preserves_managed_process(self):
        self.make_coordinator()
        self.external.side_effect = [None, "端口占用"]
        self.run_update()
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])
        self.assertEqual([call.args[2] for call in self.external.call_args_list], [123, 123])

    def test_old_pid_not_exempt_after_stop(self):
        self.make_coordinator()
        self.external.side_effect = [None, None, "外部实例"]
        self.run_update()
        self.assertEqual(self.manager.events, ["stop"])
        self.assertEqual(self.applies, [])
        self.assertIsNone(self.external.call_args.args[2])
        self.assertIn("外部实例", self.window.progress[-1].message)

    def test_recheck_before_restart_including_recovery(self):
        for result in (
            UpdateResult(True, False, "done"),
            UpdateResult(False, True, "restored", True),
        ):
            with self.subTest(result=result):
                self.make_coordinator(result=result)
                self.external.side_effect = lambda *_: "外部实例" if self.applies else None
                self.run_update()
                self.assertEqual(self.manager.events, ["stop"])
                self.assertEqual(len(self.applies), 1)
                self.assertIn("外部实例", self.window.progress[-1].message)

    def test_project_change_blocks_restart_after_update_or_recovery(self):
        for result, replacement in (
            (UpdateResult(True, False, "updated", True), ProjectProfile.SILLYTAVERN),
            (UpdateResult(False, True, "restored", True), ProjectProfile.UNKNOWN),
        ):
            with self.subTest(result=result):
                self.make_coordinator(result=result)

                # 即使随后又读到 Luker，也不能用其他项目的启动参数。
                def detect(_path, replacement=replacement):
                    return replacement if self.applies else ProjectProfile.LUKER

                self.process_project.side_effect = detect
                self.run_update()
                self.assertIs(self.manager.project, replacement)
                self.assertEqual(self.manager.events, ["stop"])
                self.assertIsNone(self.process.current_session())
                final = self.window.progress[-1]
                self.assertEqual(final.level, "error")
                self.assertIn(result.message, final.message)
                self.assertIn("未自动启动", final.message)

    def test_manifest_changed_during_final_instance_check_blocks_restart(self):
        self.make_coordinator()

        def check(*_args):
            if self.applies:
                self.project.return_value = ProjectProfile.SILLYTAVERN

        self.external.side_effect = check
        self.run_update()
        self.assertEqual(self.manager.events, ["stop"])
        self.assertIn("updated", self.window.progress[-1].message)
        self.assertIn("未自动启动", self.window.progress[-1].message)

    def test_path_changed_during_final_instance_check_keeps_update_result(self):
        coordinator = self.make_coordinator()

        def check(*_args):
            if self.applies:
                coordinator.path_changed()

        self.external.side_effect = check
        self.run_update()
        self.assertEqual(self.manager.events, ["stop"])
        self.assertIn("updated", self.window.progress[-1].message)
        self.assertIn("路径已更改", self.window.progress[-1].message)

    def test_changed_path_during_install_prevents_restart(self):
        coordinator = self.make_coordinator()

        def switch_path(*args, **kwargs):
            coordinator.path_changed()
            return self.result

        coordinator.apply_update = switch_path
        self.run_update()
        self.assertEqual(self.manager.events, ["stop"])
        self.assertIn("路径已更改", self.window.progress[-1].message)

    def test_head_or_branch_change_invalidates_choice_before_stopping(self):
        for local in (local_version(head="d" * 40), local_version(branch="other")):
            with self.subTest(local=local):
                self.make_coordinator(local=local)
                self.run_update()
                self.remote.assert_not_called()
                self.assertEqual(self.manager.events, [])
                self.assertEqual(self.applies, [])

    def test_fetch_failure_leaves_original_process_running(self):
        self.make_coordinator()
        self.remote.side_effect = version.VersionError("fetch failed")
        self.run_update()
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])
        self.assertIn("fetch failed", self.window.progress[-1].message)

    def test_replaced_project_during_fetch_cancels_before_stop(self):
        self.make_coordinator()
        self.project.side_effect = [ProjectProfile.LUKER, ProjectProfile.SILLYTAVERN]
        self.run_update()
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])
        self.assertIn("SillyTavern", self.window.progress[-1].message)

    def test_path_change_during_fetch_cancels_before_stop(self):
        coordinator = self.make_coordinator()
        self.remote.side_effect = lambda *_: coordinator.path_changed()
        self.run_update()
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])

    def test_start_exception_after_update_or_rollback_reports_manual_start(self):
        def failing_start() -> bool:
            self.manager.events.append("start")
            raise OSError("boom")

        for result, reason in (
            (UpdateResult(True, False, "updated", True), "Luker 启动异常"),
            (UpdateResult(False, True, "failed", True), "原版本启动异常"),
        ):
            with self.subTest(reason=reason):
                self.make_coordinator(result=result)
                self.manager.start = failing_start
                with self.assertLogs(
                    "luker_launcher.application.update_coordinator", level="ERROR"
                ):
                    self.run_update()
                self.assertEqual(self.manager.events, ["stop", "start"])
                final = self.window.progress[-1]
                self.assertEqual(final.level, "error")
                self.assertIn(reason, final.message)
                self.assertIn("请手动启动", final.message)

    def test_stop_failure_cancels_update(self):
        self.make_coordinator()
        self.manager.stop_result = False

        self.run_update()

        self.assertEqual(self.manager.events, ["stop"])
        self.assertEqual(self.applies, [])
        self.assertIsNone(self.process.current_session())
        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("未能完全停止", self.window.progress[-1].message)
        self.assertEqual(self.logs.count(f"[错误] {self.window.progress[-1].message}"), 1)

    def test_unexpected_update_failure_reports_once_and_releases_action(self):
        coordinator = self.make_coordinator()
        coordinator.apply_update = Mock(side_effect=OSError("boom"))
        coordinator.apply_update_target(TARGET)
        with self.assertLogs("luker_launcher.application.update_coordinator", level="ERROR"):
            self.run_worker()
        message = "更新 Luker 失败：boom"
        self.assertEqual(self.window.progress[-1], UpdateProgress("error", message, "error", False))
        self.assertEqual(self.logs.count(f"[错误] {message}"), 1)

    def test_stopped_luker_is_not_started_after_update(self):
        self.make_coordinator(running=False)

        self.run_update()

        self.assertEqual(self.manager.events, [])
        self.assertIn("未自动启动", self.window.progress[-1].message)
        self.assertEqual(self.window.progress[-1].level, "success")

    def test_rollback_or_failure_before_code_change_restarts_old_version(self):
        for result in (
            UpdateResult(False, True, "failed", True, dependencies_restored=True),
            UpdateResult(False, False, "fetch failed", False),
        ):
            with self.subTest(result=result):
                self.make_coordinator(result=result)
                self.run_update()
                self.assertEqual(self.manager.events, ["stop", "start"])
                final = self.window.progress[-1]
                self.assertEqual(final.level, "error")
                self.assertIn(result.message, final.message)
                self.assertIn("原版本已恢复运行并就绪", final.message)

    def test_unsafe_recovery_blocks_automatic_restart(self):
        for result in (
            UpdateResult(False, True, "依赖恢复失败", True, dependencies_restored=False),
            UpdateResult(False, False, "回滚失败", True),
            UpdateResult(False, False, "工作区已变化", manual_recovery=True),
        ):
            with self.subTest(reason=result.message):
                self.make_coordinator(result=result)
                self.run_update()
                self.assertEqual(self.manager.events, ["stop"])
                final = self.window.progress[-1]
                self.assertEqual(final.level, "error")
                self.assertIn(result.message, final.message)
                self.assertIn("未自动启动", final.message)

    def test_update_is_rejected_when_process_is_busy(self):
        coordinator = self.make_coordinator()
        self.process.busy = True

        self.assertFalse(coordinator.apply_update_target(TARGET))
        self.assertEqual(self.runner.workers, [])

    def test_update_is_rejected_while_checking_or_updating(self):
        coordinator = self.make_coordinator()
        coordinator.checking = True
        self.assertFalse(coordinator.apply_update_target(TARGET))

        coordinator.checking = False
        coordinator.updating = True
        self.assertFalse(coordinator.apply_update_target(TARGET))

        coordinator.updating = False
        self.lifecycle.exiting = True
        self.assertFalse(coordinator.apply_update_target(TARGET))

    def test_update_is_rejected_when_path_changed_while_running(self):
        coordinator = self.make_coordinator(manager_path="C:/Old")

        self.assertFalse(coordinator.apply_update_target(TARGET))
        self.poster.run_controls()

        self.assertEqual(self.manager.events, [])
        self.assertIn("路径已更改", self.window.progress[-1].message)

    def test_preflight_in_worker_rejects_invalid_baseline_before_stopping(self):
        for local, reason in (
            (local_version(dirty=True), "未提交"),
            (local_version(npm_available=False), "未找到 npm"),
            (local_version(error="git failed"), "git failed"),
        ):
            with self.subTest(reason=reason):
                coordinator = self.make_coordinator(local=local)
                self.assertTrue(coordinator.apply_update_target(TARGET))
                self.read_baseline.assert_not_called()
                self.assertEqual(self.manager.events, [])

                self.run_worker()

                self.read_baseline.assert_called_once_with(str(self.manager.luker_path))
                self.remote.assert_not_called()
                self.assertEqual(self.manager.events, [])
                self.assertEqual(self.applies, [])
                self.assertIn(reason, self.window.progress[-1].message)

    def test_closed_settings_window_does_not_break_update(self):
        self.make_coordinator()
        self.window.alive = False

        self.run_update()

        self.assertEqual(self.manager.events, ["stop", "start"])

    def test_update_thread_failure_reports_error(self):
        coordinator = self.make_coordinator()
        self.runner.started = False

        with self.assertLogs("luker_launcher.application.process_coordinator", level="ERROR"):
            self.assertFalse(coordinator.apply_update_target(TARGET))
        self.poster.run_controls()

        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("无法启动更新线程", self.window.progress[-1].message)
        self.assertFalse(coordinator.updating)

    def test_update_without_settings_window_returns_false(self):
        coordinator = self.make_coordinator()
        self.window = None

        self.assertFalse(coordinator.apply_update_target(TARGET))
        self.assertEqual(self.runner.workers, [])

    def test_update_without_manager_reports_error(self):
        coordinator = self.make_coordinator()
        self.config.luker_path = None
        self.process.manager = None

        self.assertFalse(coordinator.apply_update_target(TARGET))
        self.poster.run_controls()

        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("未配置 Luker 路径", self.window.progress[-1].message)


if __name__ == "__main__":
    unittest.main()
