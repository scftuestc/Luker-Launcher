import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.application.process_coordinator import ProcessCoordinator
from luker_launcher.application.update_coordinator import UpdateCoordinator
from luker_launcher.endpoints import ServerAddress
from luker_launcher.project import ProjectProfile
from luker_launcher.services import git, version
from luker_launcher.services.runtime import RuntimeSession
from luker_launcher.services.version_models import (
    CommitInfo,
    LocalVersion,
    TargetInfo,
    UpdateProgress,
    UpdateResult,
    UpdateTarget,
    VersionCheck,
)

TARGET = UpdateTarget(
    kind="release",
    label="v2.8.0",
    sha="b" * 40,
    tag="v2.8.0",
)


class FakeConfig:
    def __init__(self, luker_path: str | None = "C:/Luker") -> None:
        self.luker_path = luker_path


class FakeManager:
    def __init__(
        self,
        path: str = "C:/Luker",
        running: bool = True,
        stop_result: bool = True,
        start_result: bool = True,
    ) -> None:
        self.luker_path = Path(path)
        self.project = ProjectProfile.LUKER
        self.server_port = 8000
        self.running_pid = 123 if running else None
        self.is_running = running
        self.stop_result = stop_result
        self.start_result = start_result
        self.events: list[str] = []

    def stop(self) -> bool:
        self.events.append("stop")
        if self.stop_result:
            self.is_running = False
            self.running_pid = None
        return self.stop_result

    def start(self) -> bool:
        self.events.append("start")
        if self.start_result:
            self.is_running = True
            self.running_pid = 456
        return self.start_result


class FakeProcess:
    def __init__(self, manager=None) -> None:
        self.manager = manager
        self.busy = False
        self.workers: list[object] = []
        self.finish_calls = 0
        self.start_failure = False
        self.session = None
        self.new_port = 8000
        self.on_start = lambda session: session.ready.set()

    def ensure_manager(self):
        return self.manager

    def refresh_stopped_options(self, manager):
        if manager.is_running:
            raise AssertionError("不得改写存活实例")
        manager.server_port = self.new_port

    def current_session(self):
        return self.session if self.manager.is_running else None

    def start_manager(self, manager):
        if not manager.start() or not manager.running_pid:
            return None
        self.session = RuntimeSession(
            2, manager.luker_path, manager.running_pid, manager.server_port, False
        )
        self.on_start(self.session)
        return self.session

    def start_worker(self, worker, *, on_failure=None, context="进程操作"):
        self.busy = True
        self.workers.append(worker)
        if self.start_failure:
            self.busy = False
            if on_failure is not None:
                on_failure()
            return False
        return True

    def finish_action(self) -> None:
        self.finish_calls += 1
        self.busy = False


class FakeSettingsWindow:
    def __init__(self) -> None:
        self.alive = True
        self.check: VersionCheck | None = None
        self.progress: list[UpdateProgress] = []

    def is_alive(self) -> bool:
        return self.alive

    def set_version_check(self, check: VersionCheck) -> None:
        self.check = check

    def set_update_progress(self, progress: UpdateProgress) -> None:
        self.progress.append(progress)


class FakePoster:
    def __init__(self) -> None:
        self.posted: list[tuple[object, object]] = []
        self.controls: list[object] = []

    def post(self, callback, coalesce_key=None):
        self.posted.append((callback, coalesce_key))
        return True

    def post_control(self, callback):
        self.controls.append(callback)
        return True

    def run_controls(self) -> None:
        while self.controls:
            self.controls.pop(0)()


class FakeRunner:
    def __init__(self, *, started: bool = True) -> None:
        self.started = started
        self.workers: list[object] = []

    def run(self, func, *, name=None):
        self.workers.append(func)
        return self.started


def local_version(**overrides) -> LocalVersion:
    base = LocalVersion(
        repo_path="C:/Luker",
        git_available=True,
        npm_available=True,
        is_git_repo=True,
        branch="release",
        head="a" * 40,
        short_head="aaaaaaa",
        date="2026-10-26",
        dirty=False,
        path_matches=True,
    )
    return base if not overrides else LocalVersion(**{**base.__dict__, **overrides})


def remote_targets() -> tuple[TargetInfo, TargetInfo]:
    release = TargetInfo(
        kind="release",
        label="v2.8.0",
        tag="v2.8.0",
        branch=None,
        published_at="2026-10-01",
        commit=CommitInfo(
            sha="b" * 40,
            date="2026-10-01",
        ),
        relation="behind",
        ahead=0,
        behind=3,
        actionable=True,
        downgrade=False,
        status="有新发行版",
    )
    commit = TargetInfo(
        kind="commit",
        label="最新提交 ccccccc",
        tag=None,
        branch="release",
        published_at="",
        commit=CommitInfo(
            sha="c" * 40,
            date="2026-10-26",
        ),
        relation="behind",
        ahead=0,
        behind=2,
        actionable=True,
        downgrade=False,
        status="有新提交",
    )
    return release, commit


class UpdateCoordinatorTests(unittest.TestCase):
    def make_coordinator(self):
        self.window = FakeSettingsWindow()
        self.poster = FakePoster()
        self.runner = FakeRunner()
        self.logs: list[str] = []
        self.checks: list[tuple[str | None, str | None]] = []
        self.local_reads: list[tuple[str | None, str | None]] = []
        self.process = FakeProcess(FakeManager())
        self.config = FakeConfig()
        self.lifecycle = LifecycleState()

        def check_versions(repo_path, *, running_path=None):
            self.checks.append((repo_path, running_path))
            return VersionCheck(
                repo_path="C:/Luker",
                local=local_version(),
                release=None,
                commit=None,
            )

        def read_local(repo_path, *, running_path=None):
            self.local_reads.append((repo_path, running_path))
            return local_version(repo_path=repo_path or "C:/Luker")

        self.coordinator = UpdateCoordinator(
            config=self.config,
            process=self.process,
            task_runner=self.runner,
            post_ui=self.poster,
            log=self.logs.append,
            lifecycle=self.lifecycle,
            settings_provider=lambda: self.window,
            check_versions=check_versions,
            read_local=read_local,
        )
        return self.coordinator

    def test_check_runs_worker_and_delivers_result(self):
        coordinator = self.make_coordinator()
        result = VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=None,
            commit=None,
        )

        def check_versions(repo_path, *, running_path=None):
            self.checks.append((repo_path, running_path))
            return result

        coordinator.check_versions = check_versions

        self.assertTrue(coordinator.request_check())
        self.assertTrue(coordinator.checking)
        self.assertEqual(self.checks, [])
        self.runner.workers[0]()

        self.assertEqual(self.checks, [("C:/Luker", str(Path("C:/Luker")))])
        self.assertFalse(coordinator.checking)
        self.assertEqual(len(self.poster.controls), 1)
        self.poster.run_controls()

        self.assertIs(self.window.check, result)

    def test_check_without_settings_window_returns_false(self):
        coordinator = self.make_coordinator()
        self.window = None

        self.assertFalse(coordinator.request_check())

    def test_check_rejected_when_busy_updating_or_exiting(self):
        coordinator = self.make_coordinator()
        coordinator.checking = True
        self.assertFalse(coordinator.request_check())

        coordinator.checking = False
        coordinator.updating = True
        self.assertFalse(coordinator.request_check())

        coordinator.updating = False
        self.lifecycle.exiting = True
        self.assertFalse(coordinator.request_check())

    def test_check_exception_becomes_error_result(self):
        coordinator = self.make_coordinator()

        def failing(*args, **kwargs):
            raise RuntimeError("boom")

        coordinator.check_versions = failing

        self.assertTrue(coordinator.request_check())
        with self.assertLogs("luker_launcher.application.update_coordinator", level="ERROR"):
            self.runner.workers[0]()
        self.poster.run_controls()

        self.assertEqual(self.local_reads, [("C:/Luker", str(Path("C:/Luker")))])
        self.assertIsNotNone(self.window.check)
        self.assertIn("检查版本失败", self.window.check.error)
        self.assertFalse(coordinator.checking)

    def test_check_logs_release_and_commit_summary(self):
        coordinator = self.make_coordinator()
        release, commit = remote_targets()
        coordinator.check_versions = lambda *args, **kwargs: VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=release,
            commit=commit,
        )

        coordinator.request_check()
        self.runner.workers[0]()

        joined = "\n".join(self.logs)
        self.assertIn("正在检查 Luker 版本", joined)
        self.assertIn(f"当前版本：提交 {'a' * 40} · 2026-10-26", joined)
        self.assertIn(f"最新发行版：v2.8.0 · 发布于 2026-10-01 · 提交 {'b' * 40}", joined)
        self.assertIn(f"最新提交：2026-10-26 · {'c' * 40}", joined)

    def test_check_logs_error_without_targets(self):
        coordinator = self.make_coordinator()
        coordinator.check_versions = lambda *args, **kwargs: VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=None,
            commit=None,
            error="api failed",
        )

        coordinator.request_check()
        self.runner.workers[0]()

        self.assertIn("[错误] api failed", self.logs)

    def test_check_logs_warning_when_fetch_fails_with_targets(self):
        coordinator = self.make_coordinator()
        release, commit = remote_targets()
        coordinator.check_versions = lambda *args, **kwargs: VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=release,
            commit=commit,
            error="fetch failed",
        )

        coordinator.request_check()
        self.runner.workers[0]()

        self.assertIn("[警告] fetch failed", self.logs)

    def test_successful_check_is_cached(self):
        coordinator = self.make_coordinator()
        release, commit = remote_targets()
        result = VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=release,
            commit=commit,
        )
        coordinator.check_versions = lambda *args, **kwargs: result

        coordinator.request_check()
        self.runner.workers[0]()
        self.poster.run_controls()

        self.assertIs(coordinator.version_check_cache, result)

    def test_error_without_targets_is_not_cached(self):
        coordinator = self.make_coordinator()
        coordinator.version_check_cache = VersionCheck(
            "C:/Luker", local_version(), *remote_targets()
        )
        result = VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=None,
            commit=None,
            error="api failed",
        )
        coordinator.version_check_seq = 1

        coordinator.deliver_check(result, 1)

        self.assertIsNone(coordinator.version_check_cache)
        self.assertIs(self.window.check, result)

    def test_new_request_invalidates_cached_choices_immediately(self):
        coordinator = self.make_coordinator()
        coordinator.version_check_cache = VersionCheck(
            "C:/Luker", local_version(), *remote_targets()
        )
        self.assertTrue(coordinator.request_check())
        self.assertIsNone(coordinator.current_check())

    def test_closed_window_still_caches_result(self):
        coordinator = self.make_coordinator()
        release, commit = remote_targets()
        result = VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=release,
            commit=commit,
        )
        self.window = None
        coordinator.version_check_seq = 1

        coordinator.deliver_check(result, 1)

        self.assertIs(coordinator.version_check_cache, result)

    def test_stale_result_is_ignored(self):
        coordinator = self.make_coordinator()
        release, commit = remote_targets()
        result = VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=release,
            commit=commit,
        )
        coordinator.version_check_seq = 2

        coordinator.deliver_check(result, 1)

        self.assertIsNone(coordinator.version_check_cache)
        self.assertIsNone(self.window.check)

    def test_result_for_other_path_is_ignored(self):
        coordinator = self.make_coordinator()
        self.config.luker_path = "D:/Other"
        release, commit = remote_targets()
        result = VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=release,
            commit=commit,
        )
        coordinator.version_check_seq = 1

        coordinator.deliver_check(result, 1)

        self.assertIsNone(coordinator.version_check_cache)
        self.assertIsNone(self.window.check)

    def test_current_check_returns_cached_result_for_same_path(self):
        coordinator = self.make_coordinator()
        result = VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=None,
            commit=None,
        )
        coordinator.version_check_cache = result

        self.assertIs(coordinator.current_check(), result)
        self.assertIs(coordinator.version_check_cache, result)

    def test_current_check_drops_cache_for_other_path(self):
        coordinator = self.make_coordinator()
        coordinator.version_check_cache = VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=None,
            commit=None,
        )
        self.config.luker_path = "D:/Other"

        self.assertIsNone(coordinator.current_check())
        self.assertIsNone(coordinator.version_check_cache)

    def test_current_check_drops_cache_without_configured_path(self):
        coordinator = self.make_coordinator()
        coordinator.version_check_cache = VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=None,
            commit=None,
        )
        self.config.luker_path = None

        self.assertIsNone(coordinator.current_check())
        self.assertIsNone(coordinator.version_check_cache)

    def test_path_change_invalidates_cache_and_check(self):
        coordinator = self.make_coordinator()
        coordinator.checking = True
        coordinator.version_check_cache = VersionCheck(
            repo_path="C:/Luker",
            local=local_version(),
            release=None,
            commit=None,
        )
        coordinator.version_check_seq = 1

        coordinator.path_changed()

        self.assertFalse(coordinator.checking)
        self.assertIsNone(coordinator.version_check_cache)
        self.assertEqual(coordinator.version_check_seq, 2)

    def test_thread_failure_resets_checking(self):
        coordinator = self.make_coordinator()
        self.runner.started = False

        with self.assertLogs("luker_launcher.application.update_coordinator", level="ERROR"):
            self.assertFalse(coordinator.request_check())

        self.assertFalse(coordinator.checking)


class UpdateExecutionTests(unittest.TestCase):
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
        self.runner = FakeRunner()
        self.logs: list[str] = []
        self.reads: list[str] = []
        self.applies: list[tuple[str, UpdateTarget]] = []
        self.manager = FakeManager(path=manager_path, running=running)
        self.process = FakeProcess(self.manager)
        self.config = FakeConfig()
        self.lifecycle = LifecycleState()
        self.local = local or local_version()
        self.result = result or UpdateResult(True, False, "updated", True)

        def read_local(path, **_kwargs):
            self.reads.append(path)
            return self.local

        def apply_update(plan, *, ensure_idle, on_stage=None):
            ensure_idle()
            self.applies.append((str(Path(plan.original.repo_path)), plan.target))
            if on_stage is not None:
                on_stage("installing", "installing")
                if self.result.success:
                    on_stage("done", self.result.message)
            return self.result

        self.coordinator = UpdateCoordinator(
            config=self.config,
            process=self.process,
            task_runner=self.runner,
            post_ui=self.poster,
            log=self.logs.append,
            lifecycle=self.lifecycle,
            settings_provider=lambda: self.window,
            read_baseline=read_local,
            apply_update=apply_update,
        )
        self.coordinator.version_check_cache = VersionCheck(
            "C:/Luker", local_version(), *remote_targets()
        )
        self.project = self.enterContext(
            patch.object(version, "detect_project", return_value=ProjectProfile.LUKER)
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
        return self.coordinator

    def run_worker(self) -> None:
        self.process.workers[0]()
        self.poster.run_controls()

    def test_update_stops_applies_and_restarts(self):
        coordinator = self.make_coordinator()

        self.assertTrue(coordinator.apply_update_target(TARGET))

        self.assertEqual(self.reads, [])
        self.run_worker()

        self.assertEqual(self.manager.events, ["stop", "start"])
        self.assertEqual(self.applies, [(str(self.manager.luker_path), TARGET)])
        self.assertFalse(coordinator.updating)
        self.assertFalse(self.process.busy)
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
        self.assertEqual(self.process.session.pid, 456)
        self.assertEqual(self.poster.posted, [])

    def test_reports_created_process_before_waiting_for_session_readiness(self):
        coordinator = self.make_coordinator()
        observed = []

        def start(session):
            def ready(_timeout):
                self.poster.run_controls()
                progress = self.window.progress[-1]
                observed.append((progress.stage, progress.busy, progress.message))
                session.ready.set()

            session.ready.wait = ready

        self.process.on_start = start
        coordinator.apply_update_target(TARGET)
        self.run_worker()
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
                coordinator = self.make_coordinator()
                self.manager.start_result = spawn
                self.process.on_start = lambda _session: self.manager.stop()
                coordinator.apply_update_target(TARGET)
                self.run_worker()
                final = self.window.progress[-1]
                self.assertEqual(final.level, "error")
                self.assertIn("updated", final.message)
                self.assertIn("已退出" if spawn else "启动失败", final.message)
                self.assertFalse(any("已重启" in log for log in self.logs))
                self.assertFalse(self.process.busy)

    def test_exited_after_ready_before_ui_delivery_is_not_a_success(self):
        coordinator = self.make_coordinator()
        coordinator.apply_update_target(TARGET)
        self.process.workers[0]()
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
                            self.process.session = RuntimeSession(
                                3, session.path, session.pid, session.port, False
                            )
                        session.ready.set()

                    session.ready.wait = invalidate

                self.process.on_start = start
                coordinator.apply_update_target(TARGET)
                self.run_worker()
                self.assertIn(reason, self.window.progress[-1].message)
                self.assertEqual(self.window.progress[-1].stage, "error")
                self.assertFalse(coordinator.updating)
                self.assertFalse(self.process.busy)

    def test_timeout_preserves_live_process_and_code_result_including_recovery(self):
        for result in (UpdateResult(True, False, 'updated'), UpdateResult(False, True, 'restored')):
            with (
                self.subTest(result=result),
                patch("luker_launcher.application.update_coordinator.RESTART_READY_TIMEOUT", 0),
            ):
                coordinator = self.make_coordinator(result=result)
                self.process.on_start = lambda _session: None
                coordinator.apply_update_target(TARGET)
                self.run_worker()
                final = self.window.progress[-1]
                self.assertEqual(final.stage, "error")
                self.assertIn(result.message, final.message)
                self.assertIn("等待服务就绪超时", final.message)
                self.assertNotIn("手动启动", final.message)
                self.assertEqual(self.manager.events, ["stop", "start"])
                self.assertTrue(self.manager.is_running)
                self.assertFalse(self.process.busy)

    def test_new_port_is_checked_only_after_stop_and_used_on_restart(self):
        coordinator = self.make_coordinator()
        self.process.new_port = 9000
        coordinator.apply_update_target(TARGET)
        self.run_worker()
        self.assertEqual(
            [c.args[1] for c in self.external.call_args_list], [8000, 8000, 9000, 9000]
        )
        self.assertEqual(self.process.session.port, 9000)

    def test_cache_required_before_stopping(self):
        coordinator = self.make_coordinator()
        coordinator.version_check_cache = None
        coordinator.apply_update_target(TARGET)
        self.run_worker()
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
        self.assertEqual(self.reads, [])
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])
        self.assertIn("外部 Luker", self.window.progress[-1].message)
        self.assertFalse(coordinator.updating)
        self.assertFalse(self.process.busy)

    def test_external_instance_during_fetch_preserves_managed_process(self):
        coordinator = self.make_coordinator()
        self.external.side_effect = [None, "端口占用"]
        coordinator.apply_update_target(TARGET)
        self.run_worker()
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])
        self.assertEqual([call.args[2] for call in self.external.call_args_list], [123, 123])

    def test_old_pid_not_exempt_after_stop(self):
        coordinator = self.make_coordinator()
        self.external.side_effect = [None, None, "外部实例"]
        coordinator.apply_update_target(TARGET)
        self.run_worker()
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
                coordinator = self.make_coordinator(result=result)
                self.external.side_effect = [None, None, None, "外部实例"]
                coordinator.apply_update_target(TARGET)
                self.run_worker()
                self.assertEqual(self.manager.events, ["stop"])
                self.assertEqual(len(self.applies), 1)
                self.assertIn("外部实例", self.window.progress[-1].message)

    def test_project_change_blocks_restart_after_update_or_recovery(self):
        for result, replacement in (
            (UpdateResult(True, False, "updated", True), ProjectProfile.SILLYTAVERN),
            (UpdateResult(False, True, "restored", True), ProjectProfile.UNKNOWN),
        ):
            with self.subTest(result=result):
                coordinator = self.make_coordinator(result=result)
                self.config.use_pwa_mode = False
                self.config.get_server_options = lambda _: (8000, ServerAddress())
                process = ProcessCoordinator(
                    config=self.config,
                    task_runner=self.runner,
                    post_ui=self.poster,
                    log=self.logs.append,
                    lifecycle=self.lifecycle,
                )
                coordinator.process = process
                process.manager = self.manager
                self.manager.start_result = False  # 若回归，避免等待就绪超时

                # 即使随后又读到 Luker，也不能用其他项目的启动参数。
                def detect(_path, replacement=replacement):
                    return replacement if self.applies else ProjectProfile.LUKER

                with patch("luker_launcher.application.process_coordinator.detect_project", detect):
                    self.assertTrue(coordinator.apply_update_target(TARGET))
                    self.runner.workers[0]()
                    self.poster.run_controls()
                self.assertIs(self.manager.project, replacement)
                self.assertEqual(self.manager.events, ["stop"])
                self.assertIsNone(process.current_session())
                self.assertFalse(process.busy)
                final = self.window.progress[-1]
                self.assertEqual(final.level, "error")
                self.assertIn(result.message, final.message)
                self.assertIn("未自动启动", final.message)

    def test_manifest_changed_during_final_instance_check_blocks_restart(self):
        coordinator = self.make_coordinator()

        def check(*_args):
            if self.applies:
                self.project.return_value = ProjectProfile.SILLYTAVERN

        self.external.side_effect = check
        coordinator.apply_update_target(TARGET)
        self.run_worker()
        self.assertEqual(self.manager.events, ["stop"])
        self.assertIn("updated", self.window.progress[-1].message)
        self.assertIn("未自动启动", self.window.progress[-1].message)

    def test_path_changed_during_final_instance_check_keeps_update_result(self):
        coordinator = self.make_coordinator()

        def check(*_args):
            if self.external.call_count == 4:
                coordinator.path_changed()

        self.external.side_effect = check
        coordinator.apply_update_target(TARGET)
        self.run_worker()
        self.assertEqual(self.manager.events, ["stop"])
        self.assertIn("updated", self.window.progress[-1].message)
        self.assertIn("路径已更改", self.window.progress[-1].message)

    def test_changed_path_during_install_prevents_restart(self):
        coordinator = self.make_coordinator()

        def switch_path(*args, **kwargs):
            coordinator.path_changed()
            return self.result

        coordinator.apply_update = switch_path
        coordinator.apply_update_target(TARGET)
        self.run_worker()
        self.assertEqual(self.manager.events, ["stop"])
        self.assertIn("路径已更改", self.window.progress[-1].message)

    def test_head_or_branch_change_invalidates_choice_before_stopping(self):
        for local in (local_version(head="d" * 40), local_version(branch="other")):
            with self.subTest(local=local):
                coordinator = self.make_coordinator(local=local)
                coordinator.apply_update_target(TARGET)
                self.run_worker()
                self.remote.assert_not_called()
                self.assertEqual(self.manager.events, [])
                self.assertEqual(self.applies, [])

    def test_fetch_failure_leaves_original_process_running(self):
        coordinator = self.make_coordinator()
        self.remote.side_effect = version.VersionError("fetch failed")
        coordinator.apply_update_target(TARGET)
        self.run_worker()
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])
        self.assertIn("fetch failed", self.window.progress[-1].message)

    def test_replaced_project_during_fetch_cancels_before_stop(self):
        coordinator = self.make_coordinator()
        self.project.side_effect = [ProjectProfile.LUKER, ProjectProfile.SILLYTAVERN]
        coordinator.apply_update_target(TARGET)
        self.run_worker()
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])
        self.assertIn("SillyTavern", self.window.progress[-1].message)

    def test_path_change_during_fetch_cancels_before_stop(self):
        coordinator = self.make_coordinator()
        self.remote.side_effect = lambda *_: coordinator.path_changed()
        coordinator.apply_update_target(TARGET)
        self.run_worker()
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.applies, [])

    def test_start_exception_after_update_reports_manual_start(self):
        coordinator = self.make_coordinator()

        def failing_start() -> bool:
            self.manager.events.append("start")
            raise OSError("boom")

        self.manager.start = failing_start

        with self.assertLogs("luker_launcher.application.update_coordinator", level="ERROR"):
            coordinator.apply_update_target(TARGET)
            self.run_worker()

        self.assertEqual(self.manager.events, ["stop", "start"])
        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("Luker 启动异常", self.window.progress[-1].message)
        self.assertIn("请手动启动", self.window.progress[-1].message)
        self.assertFalse(coordinator.updating)

    def test_rollback_start_exception_reports_manual_start(self):
        coordinator = self.make_coordinator(result=UpdateResult(False, True, "failed", True))

        def failing_start() -> bool:
            self.manager.events.append("start")
            raise OSError("boom")

        self.manager.start = failing_start

        with self.assertLogs("luker_launcher.application.update_coordinator", level="ERROR"):
            coordinator.apply_update_target(TARGET)
            self.run_worker()

        self.assertEqual(self.manager.events, ["stop", "start"])
        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("原版本启动异常", self.window.progress[-1].message)
        self.assertFalse(coordinator.updating)

    def test_stop_failure_cancels_update(self):
        coordinator = self.make_coordinator()
        self.manager.stop_result = False

        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, ["stop"])
        self.assertEqual(self.applies, [])
        self.assertIsNone(self.process.session)
        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("未能完全停止", self.window.progress[-1].message)
        self.assertEqual(self.logs.count(f"[错误] {self.window.progress[-1].message}"), 1)
        self.assertFalse(coordinator.updating)

    def test_unexpected_update_failure_reports_once_and_releases_action(self):
        coordinator = self.make_coordinator()
        coordinator.apply_update = Mock(side_effect=OSError("boom"))
        coordinator.apply_update_target(TARGET)
        with self.assertLogs("luker_launcher.application.update_coordinator", level="ERROR"):
            self.run_worker()
        message = "更新 Luker 失败：boom"
        self.assertEqual(self.window.progress[-1], UpdateProgress("error", message, "error", False))
        self.assertEqual(self.logs.count(f"[错误] {message}"), 1)
        self.assertFalse(coordinator.updating)
        self.assertFalse(self.process.busy)

    def test_stopped_luker_is_not_started_after_update(self):
        coordinator = self.make_coordinator(running=False)

        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, [])
        self.assertIn("未自动启动", self.window.progress[-1].message)
        self.assertEqual(self.window.progress[-1].level, "success")

    def test_rolled_back_update_restarts_old_version(self):
        coordinator = self.make_coordinator(
            result=UpdateResult(False, True, "failed", True, dependencies_restored=True)
        )

        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, ["stop", "start"])
        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("failed", self.window.progress[-1].message)
        self.assertIn("原版本已恢复运行并就绪", self.window.progress[-1].message)

    def test_failed_dependency_recovery_does_not_start_luker(self):
        coordinator = self.make_coordinator(
            result=UpdateResult(False, True, "依赖恢复失败", True, dependencies_restored=False)
        )

        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, ["stop"])
        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("依赖恢复失败", self.window.progress[-1].message)
        self.assertIn("未自动启动", self.window.progress[-1].message)
        self.assertFalse(coordinator.updating)
        self.assertFalse(self.process.busy)

    def test_failed_rollback_does_not_start_half_updated_luker(self):
        coordinator = self.make_coordinator(result=UpdateResult(False, False, "failed", True))

        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, ["stop"])
        self.assertIn("未自动启动", self.window.progress[-1].message)

    def test_unknown_checkout_state_blocks_automatic_restart(self):
        coordinator = self.make_coordinator(
            result=UpdateResult(False, False, "工作区已变化", manual_recovery=True)
        )
        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, ["stop"])
        self.assertIn("未自动启动", self.window.progress[-1].message)

    def test_update_failure_before_code_change_restarts_old_version(self):
        coordinator = self.make_coordinator(
            result=UpdateResult(False, False, "fetch failed", False)
        )

        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, ["stop", "start"])
        self.assertIn("fetch failed", self.window.progress[-1].message)

    def test_update_is_rejected_when_process_is_busy(self):
        coordinator = self.make_coordinator()
        self.process.busy = True

        self.assertFalse(coordinator.apply_update_target(TARGET))
        self.assertEqual(self.process.workers, [])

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

    def test_preflight_git_checks_run_in_worker(self):
        coordinator = self.make_coordinator(local=local_version(dirty=True))

        self.assertTrue(coordinator.apply_update_target(TARGET))
        self.assertEqual(self.reads, [])
        self.assertEqual(self.manager.events, [])

        self.run_worker()

        self.assertTrue(self.reads)
        self.assertEqual(self.manager.events, [])
        self.assertIn("未提交", self.window.progress[-1].message)
        self.assertFalse(coordinator.updating)

    def test_dirty_worktree_is_rejected_before_stopping(self):
        coordinator = self.make_coordinator(local=local_version(dirty=True))

        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, [])
        self.assertIn("未提交", self.window.progress[-1].message)
        self.assertFalse(coordinator.updating)

    def test_missing_npm_is_rejected_before_stopping(self):
        coordinator = self.make_coordinator(local=local_version(npm_available=False))

        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, [])
        self.assertIn("未找到 npm", self.window.progress[-1].message)

    def test_local_version_error_is_reported(self):
        coordinator = self.make_coordinator(local=local_version(error="git failed"))

        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, [])
        self.assertIn("git failed", self.window.progress[-1].message)

    def test_closed_settings_window_does_not_break_update(self):
        coordinator = self.make_coordinator()
        self.window.alive = False

        coordinator.apply_update_target(TARGET)
        self.run_worker()

        self.assertEqual(self.manager.events, ["stop", "start"])
        self.assertFalse(coordinator.updating)

    def test_update_thread_failure_reports_error(self):
        coordinator = self.make_coordinator()
        self.process.start_failure = True

        self.assertFalse(coordinator.apply_update_target(TARGET))
        self.poster.run_controls()

        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("无法启动更新线程", self.window.progress[-1].message)
        self.assertFalse(coordinator.updating)

    def test_update_without_settings_window_returns_false(self):
        coordinator = self.make_coordinator()
        self.window = None

        self.assertFalse(coordinator.apply_update_target(TARGET))
        self.assertEqual(self.process.workers, [])

    def test_update_without_manager_reports_error(self):
        coordinator = self.make_coordinator()
        self.process.manager = None

        self.assertFalse(coordinator.apply_update_target(TARGET))
        self.poster.run_controls()

        self.assertEqual(self.window.progress[-1].level, "error")
        self.assertIn("未配置 Luker 路径", self.window.progress[-1].message)


if __name__ == "__main__":
    unittest.main()
