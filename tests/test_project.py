import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from luker_launcher.project import ProjectProfile, detect_project
from luker_launcher.services import git, github, npm, version


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Luker"
        self.root.mkdir()
        self.manifest = self.root / "package.json"

    def test_exact_name_and_bom_without_path_cache(self):
        self.manifest.write_text('{"name":"@funnycups/luker"}', encoding="utf-8-sig")
        self.assertIs(detect_project(self.root), ProjectProfile.LUKER)
        self.manifest.write_text('{"name":"sillytavern"}', encoding="utf-8")
        self.assertIs(detect_project(self.root), ProjectProfile.SILLYTAVERN)

    def test_unknown_manifest_has_no_luker_capabilities(self):
        self.assertIs(detect_project(self.root), ProjectProfile.UNKNOWN)
        for data in (
            b"{}",
            b"[]",
            b"{",
            b"\xff",
            b'{"name":1}',
            b'{"name":"@funnycups/luker-fork"}',
        ):
            with self.subTest(data=data):
                self.manifest.write_bytes(data)
                self.assertIs(detect_project(self.root), ProjectProfile.UNKNOWN)

    def test_no_luker_requests_or_updates_for_other_projects(self):
        (self.root / ".git").mkdir()
        (self.root / "Start.bat").touch()
        (self.root / "server.js").touch()
        for name, reason in (("sillytavern", "SillyTavern"), ("luker", "package.json")):
            self.manifest.write_text('{"name":"' + name + '"}', encoding="utf-8")
            with (
                self.subTest(name=name),
                patch.object(git, "run") as command,
                patch.object(github, "fetch_remote_versions") as remote,
                patch.object(npm, "install") as install,
            ):
                check = version.check_luker_versions(str(self.root))
                self.assertIn(reason, check.error)
                self.assertIsNone(check.release)
                self.assertIsNone(check.commit)
                command.assert_not_called()
                remote.assert_not_called()
                install.assert_not_called()
