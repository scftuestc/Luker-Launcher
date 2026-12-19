import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

import psutil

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

    def test_job_reaps_descendant_inheriting_stdout_on_natural_exit(self):
        manager = LukerProcessManager(str(self.luker_dir))
        # 等待父进程收到输入，确保创建子进程前已加入 Job。
        script = (
            "import subprocess,sys; input(); "
            "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(15)']); "
            "print(p.pid,flush=True); input()"
        )
        ready = Event()
        descendants = []

        def on_log(line):
            if line.isdecimal():
                descendants.append(psutil.Process(int(line)))
                ready.set()

        manager.add_log_callback(on_log)
        with patch.object(manager, "_build_command", return_value=[sys.executable, "-c", script]):
            self.assertTrue(manager.start())
        self.addCleanup(manager.stop)
        self.assertIsNotNone(manager._job_thread)
        process = manager.process
        process.stdin.write("spawn\n")
        self.assertTrue(ready.wait(5))
        process.stdin.write("exit\n")
        self.assertEqual(process.wait(5), 0)
        descendants[0].wait(3)
        self.assertTrue(manager.stop())
        self.assertTrue(process.stdout.closed)

    def test_blocked_reader_cannot_block_stop_or_allow_restart(self):
        manager = LukerProcessManager(str(self.luker_dir))
        process = manager.process = Mock()
        process.poll.return_value = 0
        reader = manager._log_thread = Mock()
        reader.is_alive.return_value = True
        self.assertFalse(manager.restart())
        reader.join.assert_called_once_with(timeout=1)
        process.stdout.close.assert_not_called()
        self.assertIs(manager.process, process)
        reader.is_alive.return_value = False
        self.assertTrue(manager.stop())

    def test_unconfirmed_parent_exit_keeps_reference_for_retry(self):
        manager = LukerProcessManager(str(self.luker_dir))
        process = manager.process = Mock()
        manager._job_thread = Mock()
        process.poll.return_value = None
        process.wait.side_effect = subprocess.TimeoutExpired("node", 3)
        self.assertFalse(manager.stop())
        self.assertIs(manager.process, process)
        process.kill.assert_called_once()

    def test_fallback_keeps_surviving_child_for_retry(self):
        manager = LukerProcessManager(str(self.luker_dir))
        process = manager.process = Mock()
        process.poll.side_effect = [None, 0]
        child = Mock()
        with (
            patch.object(managers.psutil, "Process") as parent,
            patch.object(managers.psutil, "wait_procs", side_effect=[([], [child]), ([child], [])]),
        ):
            parent.return_value.children.return_value = [child]
            self.assertFalse(manager.stop())
            self.assertTrue(manager.stop())
        self.assertEqual(child.kill.call_count, 2)
        self.assertIsNone(manager.process)

    def test_stop_terminates_running_process(self):
        manager = LukerProcessManager(str(self.luker_dir))
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        manager.process = process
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
            patch.object(managers, "assign_to_job", return_value=None),
            patch.object(managers.psutil, "Process") as parent,
        ):
            parent.return_value.children.return_value = []
            self.assertFalse(manager.start())

        process.kill.assert_called_once_with()
        self.assertIsNone(manager.process)
        self.assertFalse(manager.is_running)
        self.assertTrue(any("启动失败" in line for line in logs))


if __name__ == "__main__":
    unittest.main()
