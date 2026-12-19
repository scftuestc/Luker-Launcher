import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import psutil

from luker_launcher.process.instances import external_instance_error

REPO = Path.cwd() / "Fake Luker"
PORT = 8000


def listener(pid, port=PORT, ip="127.0.0.1", status=psutil.CONN_LISTEN):
    return SimpleNamespace(pid=pid, laddr=SimpleNamespace(ip=ip, port=port), status=status)


def node(pid, *args, cwd=REPO):
    process = Mock(pid=pid, info={"name": "node.exe"})
    process.cmdline.return_value = ["node", *args]
    process.cwd.return_value = str(cwd)
    return process


class ExternalInstanceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("LUKER_PORT", None)
        os.environ.pop("SILLYTAVERN_PORT", None)
        self.connections = self.enterContext(
            patch.object(psutil, "net_connections", return_value=[])
        )
        self.processes = self.enterContext(patch.object(psutil, "process_iter", return_value=[]))

    def test_environment_overrides_yaml_with_luker_first(self):
        self.connections.return_value = [listener(123, 8111), listener(456, 8222)]
        os.environ["SILLYTAVERN_PORT"] = "8111"
        self.assertIn("PID 123", external_instance_error(REPO, PORT))
        os.environ["LUKER_PORT"] = "8222"
        self.assertIn("PID 456", external_instance_error(REPO, PORT))
        os.environ["LUKER_PORT"] = "unknown"
        self.assertIn("无法确认", external_instance_error(REPO, PORT))

    def test_external_listener_blocks_even_if_managed_process_also_listens(self):
        self.connections.return_value = [listener(123), listener(456, ip="::")]
        message = external_instance_error(REPO, PORT, managed_pid=123)
        self.assertIn("8000", message)
        self.assertIn("PID 456", message)
        self.connections.assert_called_once_with(kind="tcp")

    def test_missing_listener_pid_is_not_an_unmanaged_exemption(self):
        for pid in (None, 0):
            with self.subTest(pid=pid):
                self.connections.return_value = [listener(pid)]
                self.assertIn("无法确认", external_instance_error(REPO, PORT, managed_pid=pid))

    def test_only_live_managed_pid_is_exempt(self):
        self.connections.return_value = [listener(123), listener(123, ip="::1")]
        self.processes.return_value = [node(123, "server.js")]
        self.assertIsNone(external_instance_error(REPO, PORT, managed_pid=123))
        self.assertIn("PID 123", external_instance_error(REPO, PORT))

    def test_unrelated_listeners_and_scripts_are_ignored(self):
        self.connections.return_value = [listener(2, 8001), listener(3, status="TIME_WAIT")]
        electron = Mock(pid=4, info={"name": "electron.exe"})
        self.processes.return_value = [
            electron,
            node(5, "server.js", cwd=REPO.parent / "another"),
            node(6, "worker.js", "server.js"),
            node(7, str(REPO / "other" / "server.js")),
            node(8, "other/server.js"),
            node(9, "--version"),
        ]
        self.assertIsNone(external_instance_error(REPO, PORT))
        electron.cmdline.assert_not_called()

    def test_other_port_and_relative_path_after_chdir(self):
        self.processes.return_value = [
            node(123, "server.js"),
            node(456, "--inspect", "Fake Luker/server.js", "--port", "9000"),
        ]
        self.assertIn("PID 456", external_instance_error(REPO, PORT, managed_pid=123))

    def test_absolute_entry_works_without_cwd_access(self):
        process = node(123, "-r", "bootstrap.js", str(REPO / "server.js"))
        self.processes.return_value = [process]
        self.assertIn("PID 123", external_instance_error(REPO, PORT))
        process.cwd.assert_not_called()

    def test_disappearing_or_unreadable_node_does_not_hide_later_match(self):
        gone = node(1)
        gone.cmdline.side_effect = psutil.NoSuchProcess(1)
        private = node(2)
        private.cmdline.side_effect = psutil.AccessDenied(2)
        self.processes.return_value = [gone, private, node(3, "server.js")]
        self.assertIn("PID 3", external_instance_error(REPO, PORT))

    def test_unreadable_relative_entry_directory_blocks_update(self):
        process = node(123, "server.js")
        process.cwd.side_effect = psutil.AccessDenied(123)
        self.processes.return_value = [process]
        self.assertIn("无法确认", external_instance_error(REPO, PORT))

    def test_enumeration_errors_block_update(self):
        for query in (self.connections, self.processes):
            with self.subTest(query=query):
                query.side_effect = OSError("denied")
                self.assertIn("无法确认", external_instance_error(REPO, PORT))
                query.side_effect = None


if __name__ == "__main__":
    unittest.main()
