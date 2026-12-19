import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from luker_launcher.process import managers
from luker_launcher.process.managers import LukerProcessManager


class ProcessManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.luker_dir = Path(self.temp_dir.name)
        (self.luker_dir / "server.js").write_text("", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_luker_command_allows_browser_launch(self):
        manager = LukerProcessManager(str(self.luker_dir), let_luker_open_browser=True)
        self.assertEqual(manager._build_command(), ["node", "server.js"])

    def test_luker_command_disables_browser_launch(self):
        manager = LukerProcessManager(str(self.luker_dir), let_luker_open_browser=False)
        self.assertEqual(
            manager._build_command(),
            ["node", "server.js", "--browserLaunchEnabled", "false"],
        )

    def test_luker_requires_server_js(self):
        missing = Path(self.temp_dir.name) / "missing"
        manager = LukerProcessManager(str(missing))
        self.assertIn("server.js", manager._startup_error())

    def test_only_live_process_provides_pid_for_update(self):
        manager = LukerProcessManager(str(self.luker_dir))
        self.assertIsNone(manager.running_pid)
        manager.process = Mock(pid=987)
        manager.process.poll.side_effect = [None, 1]
        self.assertEqual(manager.running_pid, 987)
        self.assertIsNone(manager.running_pid)

    def test_occupied_port_blocks_start(self):
        logs = []
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(5)
            port = listener.getsockname()[1]

            manager = LukerProcessManager(str(self.luker_dir), server_port=port)
            manager.add_log_callback(logs.append)
            self.assertFalse(manager.start())

        self.assertTrue(any("端口" in line for line in logs))
        self.assertFalse(manager.is_running)

    def test_kill_process_tree_terminates_process(self):
        manager = LukerProcessManager(str(self.luker_dir))
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            self.assertTrue(manager._kill_process_tree(process.pid))
            process.wait(timeout=5)
            self.assertIsNotNone(process.poll())
        finally:
            if process.poll() is None:
                process.kill()

    def test_stop_terminates_running_process(self):
        manager = LukerProcessManager(str(self.luker_dir))
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        manager.process = process
        manager._running = True
        try:
            self.assertTrue(manager.stop())
            self.assertIsNone(manager.process)
            self.assertIsNotNone(process.poll())
        finally:
            if process.poll() is None:
                process.kill()

    def test_restart_cancelled_when_stop_fails(self):
        manager = LukerProcessManager(str(self.luker_dir))
        manager.stop = lambda: False
        manager.start = lambda: True
        self.assertFalse(manager.restart())

    def test_log_thread_start_failure_terminates_process(self):
        process = Mock()
        process.poll.return_value = None
        process.stdin = None
        process.stdout = None

        class BrokenThread:
            def __init__(self, *args, **kwargs):
                pass

            def start(self):
                raise RuntimeError("can't start new thread")

        manager = LukerProcessManager(str(self.luker_dir))
        logs: list[str] = []
        manager.add_log_callback(logs.append)

        with (
            patch.object(managers.subprocess, "Popen", return_value=process),
            patch.object(managers, "Thread", BrokenThread),
            patch.object(managers, "assign_to_job", return_value=True),
        ):
            self.assertFalse(manager.start())

        process.terminate.assert_called_once_with()
        process.kill.assert_called_once_with()
        self.assertIsNone(manager.process)
        self.assertFalse(manager.is_running)
        self.assertTrue(any("启动失败" in line for line in logs))


if __name__ == "__main__":
    unittest.main()
