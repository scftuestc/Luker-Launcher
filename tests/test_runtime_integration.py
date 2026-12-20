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
from luker_launcher.project import ProjectProfile
from luker_launcher.services.readiness import LukerReadinessMonitor
from tests.support.projects import isolated_project_environment, prepare_node_project
from tests.support.runners import FakePoster, ImmediateRunner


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
