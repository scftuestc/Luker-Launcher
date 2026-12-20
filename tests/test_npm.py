"""Luker 依赖安装、SQLite 补装与超时回收。"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from luker_launcher.services import npm
from luker_launcher.services.version_models import UnsafeRecovery, VersionError


class RunNpmTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.executable = self.enterContext(patch.object(npm, "executable", return_value="npm.cmd"))
        self.popen = self.enterContext(patch.object(subprocess, "Popen"))
        self.process = self.popen.return_value
        self.process.pid = 4242
        self.process.returncode = 0
        self.process.communicate.return_value = ("", "")
        self.guard = Mock()

    def install(self):
        npm.install(self.repo, before_storage=self.guard)

    def test_storage_install_rechecks_exclusive_access(self):
        self.guard.side_effect = VersionError("外部实例")
        with self.assertRaisesRegex(VersionError, "外部实例"):
            self.install()
        self.popen.assert_called_once()
        self.guard.assert_called_once_with()

    def test_install_args_match_release_start_bat(self):
        self.install()
        command = self.popen.call_args_list[0].args[0]
        self.assertEqual(
            command[1:],
            [
                "install",
                "--no-save",
                "--no-audit",
                "--no-fund",
                "--loglevel=error",
                "--no-progress",
                "--omit=dev",
                "--ignore-scripts",
            ],
        )

    def test_uses_resolved_npm_path(self):
        executable = "C:/Program Files/nodejs/npm.CMD"
        self.executable.return_value = executable
        self.install()

        self.assertEqual(self.popen.call_count, 2)
        install = self.popen.call_args_list[0].args[0]
        self.assertEqual(install[1], "install")
        self.assertIn("--omit=dev", install)
        self.assertIn("--ignore-scripts", install)
        for call in self.popen.call_args_list:
            command = call.args[0]
            self.assertEqual(command[0], executable)
            self.assertNotIn("cmd", [part.lower() for part in command])
            self.assertEqual(Path(call.kwargs["cwd"]), self.repo)

    def test_sets_production_node_env_for_npm_install(self):
        with patch.dict(os.environ, LUKER_TEST_SENTINEL="1", GIT_WORK_TREE="other"):
            self.install()

        self.assertEqual(self.popen.call_count, 2)
        for call in self.popen.call_args_list:
            env = call.kwargs["env"]
            self.assertEqual(env["NODE_ENV"], "production")
            self.assertEqual(env["LUKER_TEST_SENTINEL"], "1")
            self.assertIsNone(env.get("GIT_WORK_TREE"))

    def test_failure_raises(self):
        self.process.returncode = 1
        self.process.communicate.return_value = ("", "boom")
        with self.assertRaisesRegex(VersionError, "npm install 失败.*boom"):
            self.install()
        self.popen.assert_called_once()
        self.guard.assert_not_called()

    def test_runs_storage_install_when_native_module_missing(self):
        self.install()
        self.guard.assert_called_once_with()
        self.assertEqual(self.popen.call_count, 2)
        install, storage = self.popen.call_args_list
        self.assertEqual(install.args[0][1], "install")
        self.assertEqual(storage.args[0][1:], ["run", "storage:install-sqlite"])
        self.assertEqual(storage.kwargs["env"]["NODE_ENV"], "production")

    def test_skips_storage_install_when_native_module_present(self):
        # 独立使用 Luker Start.bat 约定的路径，避免与被测常量一起漂移。
        native = self.repo / "node_modules/better-sqlite3/build/Release/better_sqlite3.node"
        native.parent.mkdir(parents=True)
        native.touch()
        self.install()

        self.popen.assert_called_once()
        self.assertEqual(self.popen.call_args.args[0][1], "install")
        self.guard.assert_not_called()

    def test_storage_install_failure_raises(self):
        failed = Mock(returncode=1)
        failed.communicate.return_value = ("", "sqlite boom")
        self.popen.side_effect = [self.process, failed]
        with self.assertRaisesRegex(VersionError, "SQLite 存储扩展安装失败.*sqlite boom"):
            self.install()

    def test_timeout_kills_process_tree(self):
        self.process.communicate.side_effect = [subprocess.TimeoutExpired("npm", 1), ("", "")]
        with (
            patch.object(npm, "_terminate_process_tree", return_value=True) as terminate,
            self.assertRaisesRegex(VersionError, "超时"),
        ):
            self.install()

        terminate.assert_called_once_with(self.process.pid)
        self.assertEqual(self.process.communicate.call_count, 2)

    def test_missing_npm_raises(self):
        self.executable.return_value = None
        with self.assertRaisesRegex(VersionError, "未找到 npm"):
            self.install()
        self.popen.assert_not_called()

    def test_popen_missing_raises(self):
        self.popen.side_effect = FileNotFoundError("missing")
        with self.assertRaisesRegex(VersionError, "未找到 npm"):
            self.install()


class NpmTerminationTests(unittest.TestCase):
    def test_terminate_process_tree_uses_taskkill(self):
        with (
            patch.object(npm.shutil, "which", return_value="C:/Windows/System32/taskkill.exe"),
            patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run,
            patch.object(npm.psutil, "Process") as fallback,
        ):
            self.assertTrue(npm._terminate_process_tree(1234))

        fallback.assert_not_called()
        command = run.call_args.args[0]
        self.assertIn("/T", command)
        self.assertIn("/F", command)
        self.assertIn("1234", command)

    def test_unconfirmed_process_tree_stop_requires_manual_recovery(self):
        process = Mock(pid=4242)
        process.communicate.side_effect = [subprocess.TimeoutExpired("npm", 1), ("", "")]
        with (
            patch.object(subprocess, "Popen", return_value=process),
            patch.object(npm.shutil, "which", return_value=None),
            patch.object(npm.psutil, "Process") as parent,
            patch.object(npm.psutil, "wait_procs", return_value=([], [parent.return_value])),
            self.assertRaisesRegex(UnsafeRecovery, "无法确认"),
        ):
            parent.return_value.children.return_value = []
            npm._run_npm_process(["npm"], Path("C:/Luker"))


@unittest.skipUnless(npm.executable(), "需要本机 npm")
class OfflineNpmTests(unittest.TestCase):
    def test_install_local_dependency_and_run_only_storage_script(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="offline npm ")))
        self.enterContext(patch.dict(os.environ))
        for name in list(os.environ):
            if name.upper().startswith(("NPM_", "NODE_", "GIT_")):
                del os.environ[name]
        os.environ.update(
            NPM_CONFIG_OFFLINE="true",
            NPM_CONFIG_UPDATE_NOTIFIER="false",
            NPM_CONFIG_CACHE=str(root / "cache"),
            NPM_CONFIG_USERCONFIG=str(root / "user.npmrc"),
            NPM_CONFIG_GLOBALCONFIG=str(root / "global.npmrc"),
            GIT_ALLOW_PROTOCOL="file",
        )
        repo = root / "Luker"
        package = repo / "fixture"
        package.mkdir(parents=True)
        (package / "package.json").write_text('{"name":"fixture","version":"1.0.0"}')
        manifest = {
            "name": "@funnycups/luker",
            "dependencies": {"fixture": "file:./fixture"},
            "scripts": {
                "postinstall": "node -e \"process.exit(1)\"",
                "storage:install-sqlite": "node storage.cjs",
            },
        }
        (repo / "package.json").write_text(json.dumps(manifest))
        (repo / "storage.cjs").write_text(
            "require('node:fs').writeFileSync('storage.txt', process.env.NODE_ENV)"
        )
        marker = repo / "storage.txt"

        def before_storage():
            self.assertTrue((repo / "node_modules/fixture/package.json").is_file())
            self.assertFalse(marker.exists())

        guard = Mock(side_effect=before_storage)
        npm.install(repo, before_storage=guard)
        guard.assert_called_once_with()
        self.assertEqual(marker.read_text(), "production")
        self.assertEqual(json.loads((repo / "package.json").read_text()), manifest)


if __name__ == "__main__":
    unittest.main()
