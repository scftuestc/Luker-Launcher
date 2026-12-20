import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

import psutil

from luker_launcher.endpoints import resolve_server
from luker_launcher.process import managers
from luker_launcher.process.managers import LukerProcessManager
from luker_launcher.project import ProjectProfile
from tests.support import isolated_project_environment


def install_entry_packages(root: Path, *packages: str) -> None:
    for package in packages:
        directory = root / "node_modules" / package
        directory.mkdir(parents=True)
        (directory / "package.json").write_text("{}", encoding="utf-8")


class ProcessManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.luker_dir = Path(self.temp_dir.name)
        (self.luker_dir / "server.js").write_text("", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_luker_command_allows_browser_launch(self):
        manager = LukerProcessManager(str(self.luker_dir), let_luker_open_browser=True)
        self.assertEqual(
            manager._build_command(),
            ["node", "--require", str(managers.SHUTDOWN_HOOK), "server.js"],
        )

    def test_luker_command_disables_browser_launch(self):
        manager = LukerProcessManager(str(self.luker_dir), let_luker_open_browser=False)
        self.assertEqual(
            manager._build_command(),
            [
                "node",
                "--require",
                str(managers.SHUTDOWN_HOOK),
                "server.js",
                "--browserLaunchEnabled",
                "false",
            ],
        )

    def test_luker_requires_server_js(self):
        missing = Path(self.temp_dir.name) / "missing"
        manager = LukerProcessManager(str(missing))
        self.assertIn("server.js", manager._startup_error())

    def test_known_projects_report_missing_dependencies_without_running_node_or_npm(self):
        for project in (ProjectProfile.LUKER, ProjectProfile.SILLYTAVERN):
            with self.subTest(project=project):
                (self.luker_dir / "package.json").write_text(
                    f'{{"name": "{project.value}"}}', encoding="utf-8"
                )
                manager = LukerProcessManager(str(self.luker_dir))
                logs = []
                manager.add_log_callback(logs.append)
                with patch.object(managers.subprocess, "Popen") as popen:
                    self.assertFalse(manager.start())
                    popen.assert_not_called()
                self.assertIn(project.display_name, logs[-1])
                self.assertIn("yargs", logs[-1])
                self.assertIn("Start.bat", logs[-1])
                self.assertIn("关闭", logs[-1])

    def test_retry_recognizes_repaired_and_hoisted_packages_without_requiring_sqlite(self):
        root = self.luker_dir / "workspace"
        root.mkdir()
        (root / "server.js").touch()
        install_entry_packages(root, "yargs")
        install_entry_packages(self.luker_dir, "env-paths")
        manager = LukerProcessManager(str(root), project=ProjectProfile.LUKER)
        error = manager._startup_error()
        self.assertIn("ip-regex", error)
        self.assertNotIn("yargs", error)
        self.assertNotIn("env-paths", error)
        install_entry_packages(root, "ip-regex")
        self.assertIsNone(manager._startup_error())

    def test_unrecognized_project_keeps_original_launch_checks(self):
        (self.luker_dir / "package.json").write_text('{"name":"local-server"}', encoding="utf-8")
        manager = LukerProcessManager(str(self.luker_dir))
        self.assertIsNone(manager._startup_error())

    @isolated_project_environment()
    def test_ipv6_port_check_does_not_use_browser_override(self):
        project = ProjectProfile.SILLYTAVERN
        port, address = resolve_server(
            {
                "protocol.ipv4": "false",
                "protocol.ipv6": "true",
                "browserLaunch.port": "9100",
                "ssl.enabled": "true",
                "port": "8123",
            },
            project,
        )
        manager = LukerProcessManager(
            str(self.luker_dir), project=project, server_port=port, address=address
        )
        with patch.object(socket, "create_connection") as connect:
            self.assertIn("8123", manager._startup_error())
        connect.assert_called_once_with(("::1", 8123), timeout=0.5)
        self.assertEqual(address.probe_url(port), "https://[::1]:8123")
        self.assertEqual(address.browser_url(port), "https://[::1]:9100")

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

    def test_blocked_reader_cannot_block_stop_or_allow_new_start(self):
        manager = LukerProcessManager(str(self.luker_dir))
        process = manager.process = Mock()
        process.poll.return_value = 0
        reader = manager._log_thread = Mock()
        reader.is_alive.return_value = True
        self.assertFalse(manager.start())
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

    def test_exit_during_preflight_prevents_popen(self):
        exiting = Event()
        manager = LukerProcessManager(str(self.luker_dir), is_exiting=exiting.is_set)
        with (
            patch.object(manager, "_startup_error", side_effect=exiting.set),
            patch.object(managers.subprocess, "Popen") as popen,
        ):
            self.assertFalse(manager.start())
            popen.assert_not_called()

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


@unittest.skipUnless(shutil.which("node"), "需要本机 Node 运行假服务")
class NodeShutdownTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(isolated_project_environment())
        temp = tempfile.TemporaryDirectory(prefix="launcher node ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manager = LukerProcessManager(temp.name, let_luker_open_browser=False)
        self.addCleanup(self.manager.stop)
        self.logs = []
        self.ready = Event()

        def record(line):
            self.logs.append(line)
            if line == "ready":
                self.ready.set()

        self.manager.add_log_callback(record)

    def launch(self, source, *, wait=True):
        (self.root / "server.js").write_text(source, encoding="utf-8")
        self.assertTrue(self.manager.start(), self.logs)
        if wait:
            self.assertTrue(self.ready.wait(5), self.logs)
        return self.manager.process

    def test_stop_waits_for_async_flush_and_drains_output(self):
        process = self.launch("""
            const fs = require('node:fs');
            process.on('SIGINT', async () => {
                await new Promise(resolve => setTimeout(resolve, 50));
                fs.writeFileSync('flushed', process.argv.slice(2).join(' '));
                const output = 'x'.repeat(256 * 1024) + '\\nflushed\\n';
                process.stdout.write(output, () => process.exit());
            });
            setInterval(() => {}, 1000);
            console.log('ready');
        """)
        self.assertTrue(self.manager.stop(), self.logs[-1])
        self.assertEqual(process.returncode, 0)
        self.assertEqual((self.root / "flushed").read_text(), "--browserLaunchEnabled false")
        self.assertIn("flushed", self.logs)
        self.assertTrue(process.stdout.closed)

    def test_sillytavern_uses_same_browser_flag_logs_and_graceful_shutdown(self):
        self.manager.project = ProjectProfile.SILLYTAVERN
        install_entry_packages(self.root, "yargs", "ip-regex", "env-paths")
        process = self.launch("""
            console.log(process.argv.slice(2).join(' '));
            process.on('SIGINT', () => {
                process.stdout.write('stopped\\n', () => process.exit());
            });
            setInterval(() => {}, 1000);
            console.log('ready');
        """)
        self.assertTrue(self.manager.stop(), self.logs)
        self.assertEqual(process.returncode, 0)
        self.assertIn("--browserLaunchEnabled false", self.logs)
        self.assertIn("stopped", self.logs)
        self.assertIn("[信息] SillyTavern 启动中...", self.logs)
        self.assertIn("[信息] SillyTavern 已停止", self.logs)

    def test_early_stop_is_delivered_when_handler_is_installed(self):
        self.launch(
            """
            setTimeout(() => {
                process.on('SIGINT', () => {
                    require('node:fs').writeFileSync('early', 'ok');
                    process.exit();
                });
                setInterval(() => {}, 1000);
            }, 100);
        """,
            wait=False,
        )
        self.assertTrue(self.manager.stop(), self.logs)
        self.assertTrue((self.root / "early").exists())

    def test_pipe_does_not_keep_server_alive(self):
        process = self.launch("process.on('SIGINT', () => {});", wait=False)
        self.assertEqual(process.wait(timeout=5), 0)
        self.assertTrue(self.manager.stop())

    def test_nonzero_exit_does_not_authorize_restart(self):
        process = self.launch("""
            process.on('SIGINT', () => process.exit(1));
            setInterval(() => {}, 1000);
            console.log('ready');
        """)
        self.assertFalse(self.manager.stop())
        self.assertEqual(process.returncode, 1)
        self.assertIsNone(self.manager.process)
        self.assertTrue(any("退出码为 1" in line for line in self.logs))

    def test_unresponsive_service_is_forced_down_and_reported(self):
        process = self.launch("""
            process.on('SIGINT', () => {});
            setInterval(() => {}, 1000);
            console.log('ready');
        """)
        with patch.object(managers, "GRACEFUL_TIMEOUT", 0.15):
            self.assertFalse(self.manager.stop())
        self.assertIsNotNone(process.poll())
        self.assertIsNone(self.manager.process)
        self.assertTrue(any("强制结束" in line for line in self.logs))


if __name__ == "__main__":
    unittest.main()
