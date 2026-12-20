import os
import shutil
import socket
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock

from luker_launcher.application.browser_coordinator import BrowserCoordinator
from luker_launcher.application.lifecycle_state import LifecycleState
from luker_launcher.application.process_coordinator import ProcessCoordinator
from luker_launcher.config import Config
from luker_launcher.endpoints import resolve_server
from luker_launcher.project import ProjectProfile
from luker_launcher.services.readiness import LukerReadinessMonitor
from tests.support import isolated_project_environment, prepare_node_project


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


class FakePoster:
    def __init__(self, *, accept: bool = True) -> None:
        self.accept = accept
        self.posted: list[tuple[object, object]] = []
        self.controls: list[object] = []

    def post(self, callback, coalesce_key=None):
        self.posted.append((callback, coalesce_key))
        return self.accept

    def post_control(self, callback):
        self.controls.append(callback)
        return self.accept

    def run_controls(self) -> None:
        while self.controls:
            self.controls.pop(0)()


class RecordingRunner:
    def __init__(self, *, started: bool = True) -> None:
        self.started = started
        self.workers: list[object] = []

    def run(self, func, *, name=None):
        self.workers.append(func)
        return self.started


class ImmediateRunner:
    def run(self, func, *, name=None):
        func()
        return True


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
    ) -> tuple[ProcessCoordinator, FakePoster, RecordingRunner, list[str], list[str]]:
        self.config = config or FakeConfig()
        self.poster = poster or FakePoster()
        self.runner = runner or RecordingRunner()
        self.logs: list[str] = []
        self.calls: list[str] = []
        self.lifecycle = lifecycle or LifecycleState()
        self.coordinator = ProcessCoordinator(
            config=self.config,
            task_runner=self.runner,
            post_ui=self.poster,
            log=self.logs.append,
            lifecycle=self.lifecycle,
            manager_factory=factory or FakeManagerFactory(manager or FakeManager()),
            on_finished=lambda: self.calls.append("finished"),
        )
        if manager is not None:
            self.coordinator.manager = manager
        return self.coordinator, self.poster, self.runner, self.logs, self.calls

    def test_ensure_manager_creates_and_configures(self):
        manager = FakeManager()
        factory = FakeManagerFactory(manager)
        coordinator, _, _, _, calls = self.make_coordinator(factory=factory)

        result = coordinator.ensure_manager()

        self.assertIs(result, manager)
        self.assertIs(coordinator.manager, manager)
        self.assertEqual(factory.calls, [("C:/Luker", True, 8000)])
        self.assertEqual(manager.log_callbacks, [coordinator.log])
        self.assertEqual(calls, [])

    def test_ensure_manager_reuses_case_insensitive_path(self):
        manager = FakeManager(path="C:/Luker")
        factory = FakeManagerFactory()
        coordinator, _, _, _, calls = self.make_coordinator(
            config=FakeConfig(luker_path="c:\\luker", use_pwa_mode=True, port=9000),
            factory=factory,
        )
        coordinator.manager = manager

        result = coordinator.ensure_manager()

        self.assertIs(result, manager)
        self.assertEqual(factory.calls, [])
        self.assertFalse(manager.let_luker_open_browser)
        self.assertEqual(manager.server_port, 9000)
        self.assertEqual(calls, [])

    def test_ensure_manager_returns_none_without_configured_path(self):
        coordinator, _, _, _, _ = self.make_coordinator(config=FakeConfig(luker_path=None))

        self.assertIsNone(coordinator.ensure_manager())

    def test_ensure_manager_keeps_running_manager_for_other_path(self):
        manager = FakeManager(path="C:/Old", running=True)
        factory = FakeManagerFactory()
        coordinator, _, _, _, _ = self.make_coordinator(
            config=FakeConfig(luker_path="C:/New"),
            factory=factory,
        )
        coordinator.manager = manager

        self.assertIs(coordinator.ensure_manager(), manager)
        self.assertEqual(factory.calls, [])

    def test_repeated_start_keeps_live_identity_address_and_preference(self):
        manager = FakeManager()
        coordinator, poster, _, _, _ = self.make_coordinator(
            manager=manager, runner=ImmediateRunner()
        )
        coordinator.start()
        poster.run_controls()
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
            poster.run_controls()
            self.assertIs(coordinator.current_session(), session)
            self.assertTrue(session.ready.is_set())
            self.assertFalse(session.use_pwa_mode)
            self.assertEqual(session.url, "http://127.0.0.1:8000")
            self.assertEqual(manager.server_port, 8000)
            self.assertTrue(manager.let_luker_open_browser)
        self.assertEqual(manager.events, ["start"])

    def test_same_pid_restart_uses_new_port_and_fresh_readiness(self):
        coordinator, poster, _, _, _ = self.make_coordinator(runner=ImmediateRunner())
        coordinator.start()
        poster.run_controls()
        old = coordinator.current_session()
        old.ready.set()
        self.config.port = 9000
        self.config.use_pwa_mode = True
        coordinator.restart()
        self.assertIsNone(coordinator.current_session())
        poster.run_controls()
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
        coordinator, poster, _, _, _ = self.make_coordinator(runner=ImmediateRunner())
        coordinator.start()
        poster.run_controls()
        self.assertEqual(coordinator.manager.server_port, 8101)
        self.assertEqual(coordinator.current_session().url, "http://127.0.0.1:8101")
        del os.environ["LUKER_PORT"]
        coordinator.restart()
        poster.run_controls()
        self.assertEqual(coordinator.current_session().port, 8102)
        os.environ["LUKER_PORT"] = "invalid"
        coordinator.restart()
        poster.run_controls()
        self.assertIsNone(coordinator.current_session())
        self.assertIn("端口", self.logs[-1])

    def test_stopped_manager_refreshes_project_and_port_on_same_path(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        package = root / "package.json"
        package.write_text('{"name":"sillytavern"}', encoding="utf-8")
        os.environ.update(LUKER_PORT="invalid", SILLYTAVERN_PORT="9100")
        coordinator, poster, _, _, _ = self.make_coordinator(
            config=FakeConfig(luker_path=str(root), port=9200),
            manager=FakeManager(path=str(root)),
            runner=ImmediateRunner(),
        )
        coordinator.start()
        poster.run_controls()
        session = coordinator.current_session()
        self.assertIs(session.project, ProjectProfile.SILLYTAVERN)
        self.assertEqual(session.port, 9100)
        self.assertEqual(coordinator.manager.server_port, 9100)
        del os.environ["SILLYTAVERN_PORT"]
        coordinator.restart()
        poster.run_controls()
        self.assertEqual(coordinator.current_session().port, 9200)

        package.write_text('{"name":"@funnycups/luker"}', encoding="utf-8")
        os.environ["LUKER_PORT"] = "9300"
        self.assertIs(coordinator.ensure_manager().project, ProjectProfile.SILLYTAVERN)
        coordinator.restart()
        poster.run_controls()
        self.assertIs(coordinator.current_session().project, ProjectProfile.LUKER)
        self.assertEqual(coordinator.current_session().port, 9300)

    def test_failed_launch_and_immediate_exit_publish_no_session(self):
        for result in (False, True):
            manager = FakeManager()
            manager.start = lambda result=result: result
            coordinator, poster, _, _, _ = self.make_coordinator(
                manager=manager, runner=ImmediateRunner()
            )
            coordinator.start()
            poster.run_controls()
            self.assertIsNone(coordinator.current_session())
            self.assertFalse(coordinator.busy)

    def test_start_publishes_session_and_finishes_on_control_channel(self):
        manager = FakeManager()
        coordinator, poster, runner, _, calls = self.make_coordinator(manager=manager)

        coordinator.start()

        self.assertIsNone(coordinator.current_session())
        self.assertTrue(coordinator.busy)
        self.assertEqual(len(runner.workers), 1)
        runner.workers[0]()
        self.assertEqual(manager.events, ["start"])
        self.assertEqual(len(poster.controls), 1)
        poster.run_controls()

        self.assertFalse(coordinator.busy)
        self.assertIn("finished", calls)

    def test_initial_callback_requires_success_and_runs_after_busy_clears(self):
        for success in (False, True):
            with self.subTest(success=success):
                coordinator, poster, runner, _, _ = self.make_coordinator(
                    manager=FakeManager(start_result=success)
                )
                results = []
                coordinator.start(on_started=lambda c=coordinator, out=results: out.append(c.busy))
                runner.workers[0]()
                self.assertEqual(results, [])
                poster.run_controls()
                self.assertEqual(results, [False] if success else [])
                self.assertFalse(coordinator.busy)

    def test_start_rejected_while_busy_or_exiting(self):
        manager = FakeManager()
        coordinator, _, runner, _, calls = self.make_coordinator(manager=manager)
        coordinator.busy = True

        coordinator.start()
        self.assertEqual(runner.workers, [])
        self.assertEqual(calls, [])

        coordinator.busy = False
        self.lifecycle.exiting = True
        coordinator.start()
        self.assertEqual(runner.workers, [])
        self.assertEqual(calls, [])

    def test_stop_does_not_reset_status(self):
        manager = FakeManager(running=True)
        coordinator, _, runner, _, calls = self.make_coordinator(manager=manager)

        coordinator.stop()

        self.assertEqual(calls, [])
        runner.workers[0]()
        self.assertEqual(manager.events, ["stop"])

    def test_restart_resets_readiness_only_after_old_process_exits(self):
        manager = FakeManager(running=True)
        coordinator, poster, runner, _, calls = self.make_coordinator(manager=manager)

        coordinator.restart()

        self.assertEqual(calls, [])
        runner.workers[0]()
        self.assertEqual(manager.events, ["stop"])
        self.assertTrue(coordinator.busy)
        poster.run_controls()
        self.assertIsNone(coordinator.current_session())
        self.assertTrue(coordinator.busy)
        runner.workers[1]()
        self.assertEqual(manager.events, ["stop", "start"])
        poster.run_controls()
        self.assertEqual(calls, ["finished"])
        self.assertFalse(coordinator.current_session().ready.is_set())
        self.assertFalse(coordinator.busy)

    def test_restart_switches_path_and_adopts_new_manager(self):
        old = FakeManager(path="C:/Old", running=True)
        new = FakeManager(path="C:/New")
        factory = FakeManagerFactory(new)
        coordinator, poster, runner, _, calls = self.make_coordinator(
            config=FakeConfig(luker_path="C:/New"),
            factory=factory,
        )
        coordinator.manager = old

        coordinator.restart()

        self.assertEqual(calls, [])
        runner.workers[0]()

        self.assertEqual(old.events, ["stop"])
        self.assertEqual(new.events, [])
        self.assertEqual(factory.calls, [])
        self.assertEqual(len(poster.controls), 1)
        self.assertIs(coordinator.manager, old)

        poster.run_controls()
        self.assertIs(coordinator.manager, new)
        self.assertEqual(factory.calls, [("C:/New", True, 8000)])
        self.assertEqual(new.events, [])
        self.assertIsNone(coordinator.current_session())
        runner.workers[1]()
        self.assertEqual(new.events, ["start"])
        self.assertEqual(coordinator.current_session().path, new.luker_path)
        poster.run_controls()
        self.assertFalse(coordinator.busy)

    def test_restart_path_stop_failure_cancels_switch(self):
        old = FakeManager(path="C:/Old", running=True, stop_result=False)
        factory = FakeManagerFactory()
        coordinator, poster, runner, logs, calls = self.make_coordinator(
            config=FakeConfig(luker_path="C:/New"),
            factory=factory,
        )
        coordinator.manager = old

        coordinator.restart()
        self.assertEqual(calls, [])
        runner.workers[0]()

        self.assertEqual(old.events, ["stop"])
        self.assertEqual(factory.calls, [])
        self.assertEqual(calls, [])
        self.assertIs(coordinator.manager, old)
        self.assertIn("旧 Luker 进程未停止", logs[-1])
        self.assertEqual(len(poster.controls), 1)
        poster.run_controls()
        self.assertFalse(coordinator.busy)

    def test_exit_while_stop_completion_is_queued_cancels_restart(self):
        for old_path in ("C:/Old", "C:/Luker"):
            with self.subTest(old_path=old_path):
                old = FakeManager(path=old_path, running=True)
                factory = FakeManagerFactory()
                coordinator, poster, runner, _, _ = self.make_coordinator(
                    manager=old, factory=factory
                )
                coordinator.restart()
                runner.workers[0]()
                self.lifecycle.exiting = True
                poster.run_controls()

                self.assertEqual(old.events, ["stop"])
                self.assertEqual(factory.calls, [])
                self.assertEqual(len(runner.workers), 1)
                self.assertIsNone(coordinator.current_session())
                self.assertIs(coordinator.manager, old)
                self.assertFalse(coordinator.busy)

    def test_rejected_control_does_not_start_unowned_process(self):
        old = FakeManager(path="C:/Old", running=True)
        factory = FakeManagerFactory()
        coordinator, _, runner, _, _ = self.make_coordinator(
            manager=old, poster=FakePoster(accept=False), factory=factory
        )
        coordinator.restart()
        runner.workers[0]()

        self.assertEqual(old.events, ["stop"])
        self.assertEqual(factory.calls, [])
        self.assertEqual(len(runner.workers), 1)
        self.assertFalse(coordinator.busy)

    def test_changed_path_while_stopping_cancels_restart(self):
        old = FakeManager(path="C:/Old", running=True)
        coordinator, poster, runner, logs, _ = self.make_coordinator(manager=old)
        coordinator.restart()
        runner.workers[0]()
        self.config.luker_path = "C:/Another"
        poster.run_controls()

        self.assertIn("路径已再次更改", logs[-1])
        self.assertIs(coordinator.manager, old)
        self.assertEqual(len(runner.workers), 1)
        self.assertFalse(coordinator.busy)

    def test_exit_after_adoption_stops_new_manager_and_cancels_queued_start(self):
        old = FakeManager(path="C:/Old", running=True)
        new = FakeManager(path="C:/Luker")
        factory = FakeManagerFactory(new)
        coordinator, poster, runner, _, _ = self.make_coordinator(manager=old, factory=factory)
        coordinator.restart()
        runner.workers[0]()
        poster.run_controls()
        self.assertIs(coordinator.manager, new)
        self.assertFalse(factory.is_exiting())

        self.lifecycle.exiting = True
        coordinator.stop_all()
        self.assertTrue(factory.is_exiting())
        runner.workers[1]()
        poster.run_controls()

        self.assertEqual(old.events, ["stop"])
        self.assertEqual(new.events, ["stop"])
        self.assertFalse(coordinator.busy)

    def test_start_queued_before_exit_never_runs(self):
        manager = FakeManager()
        coordinator, poster, runner, _, _ = self.make_coordinator(manager=manager)
        coordinator.start()
        self.lifecycle.exiting = True
        coordinator.stop_all()
        runner.workers[0]()
        poster.run_controls()
        self.assertEqual(manager.events, ["stop"])
        self.assertFalse(coordinator.busy)

    def test_action_failure_is_logged_and_finishes(self):
        manager = FakeManager()
        coordinator, poster, runner, logs, _ = self.make_coordinator(manager=manager)

        def action(_manager):
            raise RuntimeError("boom")

        with self.assertLogs("luker_launcher.application.process_coordinator", level="ERROR"):
            coordinator.run_action(action)
            runner.workers[0]()

        self.assertIn("[错误] 进程操作失败，请查看日志", logs)
        poster.run_controls()
        self.assertFalse(coordinator.busy)

    def test_thread_start_failure_resets_busy_and_calls_failure_callback(self):
        coordinator, _, _, _, _ = self.make_coordinator()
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
        coordinator, _, runner, _, _ = self.make_coordinator()

        self.assertTrue(coordinator.start_worker(lambda: None))

        self.assertTrue(coordinator.busy)
        self.assertEqual(len(runner.workers), 1)
        coordinator.finish_action()
        self.assertFalse(coordinator.busy)

    def test_busy_resets_when_ui_pump_is_inactive(self):
        manager = FakeManager()
        coordinator, _, runner, _, _ = self.make_coordinator(
            manager=manager,
            poster=FakePoster(accept=False),
        )

        coordinator.run_action(lambda _manager: True)
        runner.workers[0]()

        self.assertFalse(coordinator.busy)

    def test_action_uses_control_channel(self):
        manager = FakeManager()
        coordinator, poster, runner, _, _ = self.make_coordinator(manager=manager)

        coordinator.run_action(lambda _manager: True)
        runner.workers[0]()

        self.assertEqual(len(poster.controls), 1)

    def test_update_style_worker_clears_busy_with_immediate_runner(self):
        manager = FakeManager()
        coordinator, _, _, _, _ = self.make_coordinator(
            manager=manager,
            runner=ImmediateRunner(),
        )

        self.assertTrue(coordinator.start_worker(lambda: None))
        self.assertTrue(coordinator.busy)
        coordinator.finish_action()
        self.assertFalse(coordinator.busy)


@unittest.skipUnless(shutil.which("node"), "需要本机 Node 运行假服务")
class RuntimeIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(isolated_project_environment())
        prepare_node_project(self.root)
        shutil.copyfile(Path(__file__).parent / "fixtures/server.js", self.root / "server.js")
        # 同时绑定，确保配置和两种环境变量使用互不相同的临时端口。
        with ExitStack() as stack:
            sockets = [stack.enter_context(socket.socket()) for _ in range(3)]
            for sock in sockets:
                sock.bind(("127.0.0.1", 0))
            self.yaml_port, self.luker_port, self.legacy_port = [
                s.getsockname()[1] for s in sockets
            ]
        (self.root / "config.yaml").write_text(f"port: {self.yaml_port}\n", encoding="utf-8")
        self.config = Config(self.root / "launcher_config.json")
        self.config.luker_path = str(self.root)
        self.config.use_pwa_mode = True
        self.poster = FakePoster()
        self.logs = []
        self.open_browser = Mock()
        shared = dict(
            config=self.config,
            task_runner=ImmediateRunner(),
            post_ui=self.poster,
            log=self.logs.append,
            lifecycle=LifecycleState(),
        )
        self.process = ProcessCoordinator(**shared)
        self.addCleanup(self.process.stop_all)
        self.browser = BrowserCoordinator(
            **shared,
            process=self.process,
            open_browser=self.open_browser,
            schedule=Mock(),
        )
        self.monitor = LukerReadinessMonitor(
            self.process.current_session, lambda: None, interval=0.05
        )
        self.addCleanup(self.monitor.stop)
        self.monitor.start()

    def ready_session(self, project, port):
        self.poster.run_controls()
        session = self.process.current_session()
        self.assertIsNotNone(session, self.logs)
        self.assertIs(session.project, project)
        self.assertEqual(session.port, port)
        self.assertEqual(session.url, f"http://127.0.0.1:{port}")
        self.assertTrue(session.ready.wait(5), self.logs)
        return session

    def test_luker_cold_start_uses_yaml_and_stops_cleanly(self):
        self.process.start(on_started=self.browser.schedule_auto_open_if_needed)
        self.ready_session(ProjectProfile.LUKER, self.yaml_port)
        self.browser.on_state_change()
        self.poster.run_controls()
        self.open_browser.assert_called_once_with(
            f"http://127.0.0.1:{self.yaml_port}", prefer_pwa=True, project=ProjectProfile.LUKER
        )
        self.process.stop()
        self.poster.run_controls()
        self.assertIsNone(self.process.current_session())
        self.assertIn("stopped @funnycups/luker", self.logs)

    def test_luker_keeps_legacy_port_until_restart_with_own_override(self):
        os.environ["SILLYTAVERN_PORT"] = str(self.legacy_port)
        self.process.start(on_started=self.browser.schedule_auto_open_if_needed)
        old = self.ready_session(ProjectProfile.LUKER, self.legacy_port)
        os.environ["LUKER_PORT"] = str(self.luker_port)
        self.browser.on_state_change()
        self.poster.run_controls()
        self.open_browser.assert_called_once_with(
            f"http://127.0.0.1:{self.legacy_port}", prefer_pwa=True, project=ProjectProfile.LUKER
        )

        self.process.restart()
        new = self.ready_session(ProjectProfile.LUKER, self.luker_port)
        self.assertGreater(new.generation, old.generation)
        self.browser.on_state_change()
        self.open_browser.assert_called_once()
        self.browser.open()
        self.poster.run_controls()
        self.open_browser.assert_called_with(
            f"http://127.0.0.1:{self.luker_port}", prefer_pwa=True, project=ProjectProfile.LUKER
        )

    def test_sillytavern_browser_follows_live_session_until_restart(self):
        prepare_node_project(self.root, "sillytavern")
        os.environ.update(
            LUKER_PORT=str(self.luker_port),
            SILLYTAVERN_PORT=str(self.legacy_port),
            SILLYTAVERN_BROWSERLAUNCH_HOSTNAME="chat.example.invalid",
            SILLYTAVERN_BROWSERLAUNCH_PORT="8443",
        )
        self.process.start(on_started=self.browser.schedule_auto_open_if_needed)
        session = self.ready_session(ProjectProfile.SILLYTAVERN, self.legacy_port)
        del os.environ["SILLYTAVERN_BROWSERLAUNCH_HOSTNAME"]
        del os.environ["SILLYTAVERN_BROWSERLAUNCH_PORT"]
        prepare_node_project(self.root)
        self.browser.on_state_change()
        self.poster.run_controls()
        self.open_browser.assert_called_once_with(
            "http://chat.example.invalid:8443", prefer_pwa=True, project=ProjectProfile.SILLYTAVERN
        )
        self.browser.open()
        self.poster.run_controls()
        self.assertEqual(self.open_browser.call_count, 2)
        self.open_browser.assert_called_with(
            session.browser_url, prefer_pwa=True, project=ProjectProfile.SILLYTAVERN
        )
        self.process.restart()
        self.ready_session(ProjectProfile.LUKER, self.luker_port)
        self.browser.open()
        self.poster.run_controls()
        self.open_browser.assert_called_with(
            f"http://127.0.0.1:{self.luker_port}", prefer_pwa=True, project=ProjectProfile.LUKER
        )

    def test_existing_listener_does_not_trigger_auto_open_after_failed_start(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen()
            os.environ["LUKER_PORT"] = str(listener.getsockname()[1])
            self.process.start(on_started=self.browser.schedule_auto_open_if_needed)
            self.poster.run_controls()
            self.browser.on_state_change()
            self.assertIsNone(self.process.current_session())
            self.assertTrue(any("已被占用" in line for line in self.logs))
            self.assertFalse(self.browser.auto_pending)
            self.open_browser.assert_not_called()


if __name__ == "__main__":
    unittest.main()
