import os
import tempfile
import unittest
from pathlib import Path

from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.application.process_coordinator import ProcessCoordinator
from luker_launcher.endpoints import resolve_server
from luker_launcher.project import ProjectProfile
from tests.support.projects import isolated_project_environment
from tests.support.runners import FakePoster, ImmediateRunner, RecordingRunner


class FakeConfig:
    def __init__(
        self,
        *,
        luker_path: str | None = "C:/Luker",
        use_pwa_mode: bool = False,
        port: int = 8000,
    ) -> None:
        self.luker_path = luker_path
        self.use_pwa_mode = use_pwa_mode
        self.port = port

    def get_server_options(self, project):
        return resolve_server({"port": str(self.port)}, project)


class FakeManager:
    def __init__(
        self,
        *,
        path: str = "C:/Luker",
        running: bool = False,
        stop_result: bool = True,
        start_result: bool = True,
    ) -> None:
        self.luker_path = Path(path)
        self.is_running = running
        self.stop_result = stop_result
        self.start_result = start_result
        self.events: list[str] = []
        self.log_callbacks: list[object] = []
        self.let_luker_open_browser = True
        self.server_port = None

    @property
    def running_pid(self):
        return 123 if self.is_running else None

    def add_log_callback(self, callback) -> None:
        self.log_callbacks.append(callback)

    def start(self) -> bool:
        self.events.append("start")
        if self.start_result:
            self.is_running = True
        return self.start_result

    def stop(self) -> bool:
        self.events.append("stop")
        if self.stop_result:
            self.is_running = False
        return self.stop_result


class FakeManagerFactory:
    def __init__(self, *managers: FakeManager) -> None:
        self.managers = list(managers)
        self.calls: list[tuple[str, bool, int]] = []

    def __call__(self, path, *, let_luker_open_browser, server_port, is_exiting, project, address):
        self.is_exiting = is_exiting
        self.calls.append((str(path), let_luker_open_browser, server_port))
        manager = self.managers.pop(0)
        manager.project = project
        manager.address = address
        manager.server_port = server_port
        manager.let_luker_open_browser = let_luker_open_browser
        return manager


class ProcessCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(isolated_project_environment())

    def make_coordinator(
        self,
        *,
        config: FakeConfig | None = None,
        manager: FakeManager | None = None,
        runner=None,
        poster: FakePoster | None = None,
        factory: FakeManagerFactory | None = None,
        lifecycle: LifecycleState | None = None,
    ) -> ProcessCoordinator:
        self.config = config or FakeConfig()
        self.poster = poster or FakePoster()
        self.runner = runner or RecordingRunner()
        self.logs: list[str] = []
        self.calls: list[str] = []
        self.lifecycle = lifecycle or LifecycleState()
        coordinator = ProcessCoordinator(
            config=self.config,
            task_runner=self.runner,
            post_ui=self.poster,
            log=self.logs.append,
            lifecycle=self.lifecycle,
            manager_factory=factory or FakeManagerFactory(manager or FakeManager()),
            on_finished=lambda: self.calls.append("finished"),
        )
        if manager is not None:
            coordinator.manager = manager
        return coordinator

    def test_ensure_manager_creates_and_configures(self):
        manager = FakeManager()
        factory = FakeManagerFactory(manager)
        coordinator = self.make_coordinator(factory=factory)

        result = coordinator.ensure_manager()

        self.assertIs(result, manager)
        self.assertIs(coordinator.manager, manager)
        self.assertEqual(factory.calls, [("C:/Luker", True, 8000)])
        self.assertEqual(manager.log_callbacks, [coordinator.log])
        self.assertEqual(self.calls, [])

    def test_ensure_manager_reuses_case_insensitive_path(self):
        manager = FakeManager(path="C:/Luker")
        factory = FakeManagerFactory()
        coordinator = self.make_coordinator(
            config=FakeConfig(luker_path="c:\\luker", use_pwa_mode=True, port=9000),
            factory=factory,
        )
        coordinator.manager = manager

        result = coordinator.ensure_manager()

        self.assertIs(result, manager)
        self.assertEqual(factory.calls, [])
        self.assertFalse(manager.let_luker_open_browser)
        self.assertEqual(manager.server_port, 9000)
        self.assertEqual(self.calls, [])

    def test_ensure_manager_returns_none_without_configured_path(self):
        coordinator = self.make_coordinator(config=FakeConfig(luker_path=None))

        self.assertIsNone(coordinator.ensure_manager())

    def test_ensure_manager_keeps_running_manager_for_other_path(self):
        manager = FakeManager(path="C:/Old", running=True)
        factory = FakeManagerFactory()
        coordinator = self.make_coordinator(
            config=FakeConfig(luker_path="C:/New"),
            factory=factory,
        )
        coordinator.manager = manager

        self.assertIs(coordinator.ensure_manager(), manager)
        self.assertEqual(factory.calls, [])

    def test_repeated_start_keeps_live_identity_address_and_preference(self):
        manager = FakeManager()
        coordinator = self.make_coordinator(manager=manager, runner=ImmediateRunner())
        coordinator.start()
        self.poster.run_controls()
        session = coordinator.current_session()
        self.assertEqual(session.pid, 123)
        self.assertEqual(session.path, Path("C:/Luker"))
        self.assertEqual(session.generation, 1)
        session.ready.set()
        self.config.port = 9000
        self.config.use_pwa_mode = True
        for path in ("C:/Luker", "C:/Other"):
            self.config.luker_path = path
            coordinator.start()
            self.poster.run_controls()
            self.assertIs(coordinator.current_session(), session)
            self.assertTrue(session.ready.is_set())
            self.assertFalse(session.use_pwa_mode)
            self.assertEqual(session.url, "http://127.0.0.1:8000")
            self.assertEqual(manager.server_port, 8000)
            self.assertTrue(manager.let_luker_open_browser)
        self.assertEqual(manager.events, ["start"])

    def test_same_pid_restart_uses_new_port_and_fresh_readiness(self):
        coordinator = self.make_coordinator(runner=ImmediateRunner())
        coordinator.start()
        self.poster.run_controls()
        old = coordinator.current_session()
        old.ready.set()
        self.config.port = 9000
        self.config.use_pwa_mode = True
        coordinator.restart()
        self.assertIsNone(coordinator.current_session())
        self.poster.run_controls()
        current = coordinator.current_session()
        self.assertEqual(current.generation, old.generation + 1)
        self.assertEqual(current.pid, old.pid)
        self.assertEqual(current.port, 9000)
        self.assertTrue(current.use_pwa_mode)
        self.assertFalse(current.ready.is_set())
        coordinator.manager.is_running = False
        self.assertIsNone(coordinator.current_session())

    def test_environment_isolation_restores_host_settings(self):
        os.environ.update(LUKER_BROWSERLAUNCH_PORT="8999", SILLYTAVERN_SSL_ENABLED="true")
        path = os.environ.get("PATH")
        with isolated_project_environment():
            self.assertEqual(os.environ.get("PATH"), path)
            for project in (ProjectProfile.LUKER, ProjectProfile.SILLYTAVERN):
                port, address = resolve_server({}, project)
                self.assertEqual(address.browser_url(port), "http://127.0.0.1:8000")
        self.assertEqual(os.environ["LUKER_BROWSERLAUNCH_PORT"], "8999")
        self.assertEqual(os.environ["SILLYTAVERN_SSL_ENABLED"], "true")

    def test_environment_override_is_shared_by_preflight_and_session(self):
        os.environ.update(LUKER_PORT="8101", SILLYTAVERN_PORT="8102")
        coordinator = self.make_coordinator(runner=ImmediateRunner())
        coordinator.start()
        self.poster.run_controls()
        self.assertEqual(coordinator.manager.server_port, 8101)
        self.assertEqual(coordinator.current_session().url, "http://127.0.0.1:8101")
        del os.environ["LUKER_PORT"]
        coordinator.restart()
        self.poster.run_controls()
        self.assertEqual(coordinator.current_session().port, 8102)
        os.environ["LUKER_PORT"] = "invalid"
        coordinator.restart()
        self.poster.run_controls()
        self.assertIsNone(coordinator.current_session())
        self.assertIn("端口", self.logs[-1])

    def test_stopped_manager_refreshes_project_and_port_on_same_path(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        package = root / "package.json"
        package.write_text('{"name":"sillytavern"}', encoding="utf-8")
        os.environ.update(LUKER_PORT="invalid", SILLYTAVERN_PORT="9100")
        coordinator = self.make_coordinator(
            config=FakeConfig(luker_path=str(root), port=9200),
            manager=FakeManager(path=str(root)),
            runner=ImmediateRunner(),
        )
        coordinator.start()
        self.poster.run_controls()
        session = coordinator.current_session()
        self.assertIs(session.project, ProjectProfile.SILLYTAVERN)
        self.assertEqual(session.port, 9100)
        self.assertEqual(coordinator.manager.server_port, 9100)
        del os.environ["SILLYTAVERN_PORT"]
        coordinator.restart()
        self.poster.run_controls()
        self.assertEqual(coordinator.current_session().port, 9200)

        package.write_text('{"name":"@funnycups/luker"}', encoding="utf-8")
        os.environ["LUKER_PORT"] = "9300"
        self.assertIs(coordinator.ensure_manager().project, ProjectProfile.SILLYTAVERN)
        coordinator.restart()
        self.poster.run_controls()
        self.assertIs(coordinator.current_session().project, ProjectProfile.LUKER)
        self.assertEqual(coordinator.current_session().port, 9300)

    def test_failed_launch_and_immediate_exit_publish_no_session(self):
        for result in (False, True):
            manager = FakeManager()
            manager.start = lambda result=result: result
            coordinator = self.make_coordinator(manager=manager, runner=ImmediateRunner())
            coordinator.start()
            self.poster.run_controls()
            self.assertIsNone(coordinator.current_session())
            self.assertFalse(coordinator.busy)

    def test_start_publishes_session_and_finishes_on_control_channel(self):
        manager = FakeManager()
        coordinator = self.make_coordinator(manager=manager)

        coordinator.start()

        self.assertIsNone(coordinator.current_session())
        self.assertTrue(coordinator.busy)
        self.assertEqual(len(self.runner.workers), 1)
        self.runner.workers[0]()
        self.assertEqual(manager.events, ["start"])
        self.assertEqual(len(self.poster.controls), 1)
        self.poster.run_controls()

        self.assertFalse(coordinator.busy)
        self.assertIn("finished", self.calls)

    def test_initial_callback_requires_success_and_runs_after_busy_clears(self):
        for success in (False, True):
            with self.subTest(success=success):
                coordinator = self.make_coordinator(manager=FakeManager(start_result=success))
                results = []
                coordinator.start(on_started=lambda c=coordinator, out=results: out.append(c.busy))
                self.runner.workers[0]()
                self.assertEqual(results, [])
                self.poster.run_controls()
                self.assertEqual(results, [False] if success else [])
                self.assertFalse(coordinator.busy)

    def test_start_rejected_while_busy_or_exiting(self):
        manager = FakeManager()
        coordinator = self.make_coordinator(manager=manager)
        coordinator.busy = True

        coordinator.start()
        self.assertEqual(self.runner.workers, [])
        self.assertEqual(self.calls, [])

        coordinator.busy = False
        self.lifecycle.exiting = True
        coordinator.start()
        self.assertEqual(self.runner.workers, [])
        self.assertEqual(self.calls, [])

    def test_stop_does_not_reset_status(self):
        manager = FakeManager(running=True)
        coordinator = self.make_coordinator(manager=manager)

        coordinator.stop()

        self.assertEqual(self.calls, [])
        self.runner.workers[0]()
        self.assertEqual(manager.events, ["stop"])

    def test_restart_resets_readiness_only_after_old_process_exits(self):
        manager = FakeManager(running=True)
        coordinator = self.make_coordinator(manager=manager)

        coordinator.restart()

        self.assertEqual(self.calls, [])
        self.runner.workers[0]()
        self.assertEqual(manager.events, ["stop"])
        self.assertTrue(coordinator.busy)
        self.poster.run_controls()
        self.assertIsNone(coordinator.current_session())
        self.assertTrue(coordinator.busy)
        self.runner.workers[1]()
        self.assertEqual(manager.events, ["stop", "start"])
        self.poster.run_controls()
        self.assertEqual(self.calls, ["finished"])
        self.assertFalse(coordinator.current_session().ready.is_set())
        self.assertFalse(coordinator.busy)

    def test_restart_switches_path_and_adopts_new_manager(self):
        old = FakeManager(path="C:/Old", running=True)
        new = FakeManager(path="C:/New")
        factory = FakeManagerFactory(new)
        coordinator = self.make_coordinator(
            config=FakeConfig(luker_path="C:/New"),
            factory=factory,
        )
        coordinator.manager = old

        coordinator.restart()

        self.assertEqual(self.calls, [])
        self.runner.workers[0]()

        self.assertEqual(old.events, ["stop"])
        self.assertEqual(new.events, [])
        self.assertEqual(factory.calls, [])
        self.assertEqual(len(self.poster.controls), 1)
        self.assertIs(coordinator.manager, old)

        self.poster.run_controls()
        self.assertIs(coordinator.manager, new)
        self.assertEqual(factory.calls, [("C:/New", True, 8000)])
        self.assertEqual(new.events, [])
        self.assertIsNone(coordinator.current_session())
        self.runner.workers[1]()
        self.assertEqual(new.events, ["start"])
        self.assertEqual(coordinator.current_session().path, new.luker_path)
        self.poster.run_controls()
        self.assertFalse(coordinator.busy)

    def test_restart_path_stop_failure_cancels_switch(self):
        old = FakeManager(path="C:/Old", running=True, stop_result=False)
        factory = FakeManagerFactory()
        coordinator = self.make_coordinator(
            config=FakeConfig(luker_path="C:/New"),
            factory=factory,
        )
        coordinator.manager = old

        coordinator.restart()
        self.assertEqual(self.calls, [])
        self.runner.workers[0]()

        self.assertEqual(old.events, ["stop"])
        self.assertEqual(factory.calls, [])
        self.assertEqual(self.calls, [])
        self.assertIs(coordinator.manager, old)
        self.assertIn("旧 Luker 进程未停止", self.logs[-1])
        self.assertEqual(len(self.poster.controls), 1)
        self.poster.run_controls()
        self.assertFalse(coordinator.busy)

    def test_exit_while_stop_completion_is_queued_cancels_restart(self):
        for old_path in ("C:/Old", "C:/Luker"):
            with self.subTest(old_path=old_path):
                old = FakeManager(path=old_path, running=True)
                factory = FakeManagerFactory()
                coordinator = self.make_coordinator(manager=old, factory=factory)
                coordinator.restart()
                self.runner.workers[0]()
                self.lifecycle.exiting = True
                self.poster.run_controls()

                self.assertEqual(old.events, ["stop"])
                self.assertEqual(factory.calls, [])
                self.assertEqual(len(self.runner.workers), 1)
                self.assertIsNone(coordinator.current_session())
                self.assertIs(coordinator.manager, old)
                self.assertFalse(coordinator.busy)

    def test_rejected_control_does_not_start_unowned_process(self):
        old = FakeManager(path="C:/Old", running=True)
        factory = FakeManagerFactory()
        coordinator = self.make_coordinator(
            manager=old, poster=FakePoster(accept=False), factory=factory
        )
        coordinator.restart()
        self.runner.workers[0]()

        self.assertEqual(old.events, ["stop"])
        self.assertEqual(factory.calls, [])
        self.assertEqual(len(self.runner.workers), 1)
        self.assertFalse(coordinator.busy)

    def test_changed_path_while_stopping_cancels_restart(self):
        old = FakeManager(path="C:/Old", running=True)
        coordinator = self.make_coordinator(manager=old)
        coordinator.restart()
        self.runner.workers[0]()
        self.config.luker_path = "C:/Another"
        self.poster.run_controls()

        self.assertIn("路径已再次更改", self.logs[-1])
        self.assertIs(coordinator.manager, old)
        self.assertEqual(len(self.runner.workers), 1)
        self.assertFalse(coordinator.busy)

    def test_exit_after_adoption_stops_new_manager_and_cancels_queued_start(self):
        old = FakeManager(path="C:/Old", running=True)
        new = FakeManager(path="C:/Luker")
        factory = FakeManagerFactory(new)
        coordinator = self.make_coordinator(manager=old, factory=factory)
        coordinator.restart()
        self.runner.workers[0]()
        self.poster.run_controls()
        self.assertIs(coordinator.manager, new)
        self.assertFalse(factory.is_exiting())

        self.lifecycle.exiting = True
        coordinator.stop_all()
        self.assertTrue(factory.is_exiting())
        self.runner.workers[1]()
        self.poster.run_controls()

        self.assertEqual(old.events, ["stop"])
        self.assertEqual(new.events, ["stop"])
        self.assertFalse(coordinator.busy)

    def test_start_queued_before_exit_never_runs(self):
        manager = FakeManager()
        coordinator = self.make_coordinator(manager=manager)
        coordinator.start()
        self.lifecycle.exiting = True
        coordinator.stop_all()
        self.runner.workers[0]()
        self.poster.run_controls()
        self.assertEqual(manager.events, ["stop"])
        self.assertFalse(coordinator.busy)

    def test_action_failure_is_logged_and_finishes(self):
        manager = FakeManager()
        coordinator = self.make_coordinator(manager=manager)

        def action(_manager):
            raise RuntimeError("boom")

        with self.assertLogs("luker_launcher.application.process_coordinator", level="ERROR"):
            coordinator.run_action(action)
            self.runner.workers[0]()

        self.assertIn("[错误] 进程操作失败，请查看日志", self.logs)
        self.poster.run_controls()
        self.assertFalse(coordinator.busy)

    def test_thread_start_failure_resets_busy_and_calls_failure_callback(self):
        coordinator = self.make_coordinator()
        failures: list[str] = []
        self.runner.started = False

        with self.assertLogs("luker_launcher.application.process_coordinator", level="ERROR"):
            started = coordinator.start_worker(
                lambda: None,
                on_failure=lambda: failures.append("failed"),
                context="测试",
            )

        self.assertFalse(started)
        self.assertFalse(coordinator.busy)
        self.assertEqual(failures, ["failed"])

    def test_success_keeps_busy_until_finish(self):
        coordinator = self.make_coordinator()

        self.assertTrue(coordinator.start_worker(lambda: None))

        self.assertTrue(coordinator.busy)
        self.assertEqual(len(self.runner.workers), 1)
        coordinator.finish_action()
        self.assertFalse(coordinator.busy)

    def test_busy_resets_when_ui_pump_is_inactive(self):
        manager = FakeManager()
        coordinator = self.make_coordinator(
            manager=manager,
            poster=FakePoster(accept=False),
        )

        coordinator.run_action(lambda _manager: True)
        self.runner.workers[0]()

        self.assertFalse(coordinator.busy)

    def test_action_uses_control_channel(self):
        manager = FakeManager()
        coordinator = self.make_coordinator(manager=manager)

        coordinator.run_action(lambda _manager: True)
        self.runner.workers[0]()

        self.assertEqual(len(self.poster.controls), 1)

    def test_update_style_worker_clears_busy_with_immediate_runner(self):
        manager = FakeManager()
        coordinator = self.make_coordinator(
            manager=manager,
            runner=ImmediateRunner(),
        )

        self.assertTrue(coordinator.start_worker(lambda: None))
        self.assertTrue(coordinator.busy)
        coordinator.finish_action()
        self.assertFalse(coordinator.busy)


if __name__ == "__main__":
    unittest.main()
