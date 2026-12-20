"""Luker 本地版本读取及发行版、默认分支更新资格。"""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from luker_launcher.paths import same_path
from luker_launcher.services import git, github, version
from luker_launcher.services.version_models import BranchBase, VersionError
from tests.support.versions import local_version, remote_versions


class ReadLocalVersionTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Luker"
        self.repo.mkdir()
        (self.repo / ".git").mkdir()
        (self.repo / "package.json").write_text('{"name":"@funnycups/luker"}', encoding="utf-8")
        tools = {"git": "git", "npm": "npm", "npm.cmd": "npm"}
        self.enterContext(patch.object(version.shutil, "which", side_effect=tools.get))

    HEAD = "a" * 40
    STATUS = ("status", "--porcelain=v2", "--branch", "--untracked-files=no", "--no-ahead-behind")
    DEFAULT = ("symbolic-ref", "--short", "refs/remotes/origin/HEAD")

    def read(self, *, branch="release", dirty=False, baseline=False, running_path=None):
        status = f"# branch.oid {self.HEAD}\n# branch.head {branch}\n# branch.ab +? -?"
        if dirty:
            status += "\n1 .M file.txt"
        outputs = {
            self.STATUS: status,
            self.DEFAULT: "origin/release",
            ("rev-parse", "--symbolic-full-name", "HEAD"): "HEAD",
            ("log", "-1", "--format=%h%x00%cs", self.HEAD, "--"): "aaaaaaaaa\x002026-10-26",
            ("tag", "--points-at", self.HEAD): "v2.8.0\nnote" if branch == "(detached)" else "",
        }
        with patch.object(git, "output", side_effect=lambda _repo, *args: outputs[args]) as output:
            if baseline:
                local = version.read_update_baseline(str(self.repo))
            else:
                local = version.read_local_version(str(self.repo), running_path=running_path)
        return local, [call.args[1:] for call in output.call_args_list]

    def test_reads_valid_repository(self):
        local, commands = self.read()
        self.assertEqual(len(commands), 4)
        self.assertTrue(local.is_git_repo)
        self.assertEqual(local.branch, "release")
        self.assertEqual(local.default_branch, "release")
        self.assertEqual(local.head, self.HEAD)
        self.assertEqual(local.short_head, "aaaaaaaaa")
        self.assertEqual(local.date, "2026-10-26")
        self.assertIsNone(local.current_tag)
        self.assertFalse(local.dirty)

    def test_update_baseline_skips_display_fields_and_tags_on_branch(self):
        local, commands = self.read(baseline=True)
        self.assertEqual(commands, [self.STATUS, self.DEFAULT])
        self.assertEqual((local.head, local.branch), (self.HEAD, "release"))
        self.assertEqual((local.short_head, local.date), ("", ""))

    def test_dirty_and_current_tag(self):
        local, commands = self.read(branch="(detached)", dirty=True)
        self.assertTrue(local.dirty)
        self.assertEqual(local.current_tag, "v2.8.0, note")
        self.assertEqual(local.branch, "HEAD")
        self.assertEqual(len(commands), 5)
        baseline, commands = self.read(branch="(detached)", dirty=True, baseline=True)
        self.assertEqual(baseline.current_tag, local.current_tag)
        self.assertTrue(baseline.dirty)
        self.assertNotIn("log", [c[0] for c in commands])

    def test_missing_or_invalid_status_headers_block_read_and_checkout(self):
        for status in ("", f"# branch.oid {self.HEAD}", "# branch.oid abc\n# branch.head release"):
            with (
                self.subTest(status=status),
                patch.object(git, "output", return_value=status),
            ):
                self.assertTrue(version.read_local_version(str(self.repo)).error)
                with self.assertRaises(VersionError):
                    git.verify_checkout(self.repo, self.HEAD, "release")

    def test_missing_path(self):
        local = version.read_local_version(str(self.repo / "missing"))
        self.assertFalse(local.is_git_repo)
        self.assertIn("不存在", local.error)

    def test_non_git_directory(self):
        (self.repo / ".git").rmdir()
        local = version.read_local_version(str(self.repo))
        self.assertFalse(local.is_git_repo)
        self.assertIn("不是 Git 仓库", local.error)

    def test_git_missing(self):
        with patch.object(version.shutil, "which", return_value=None):
            local = version.read_local_version(str(self.repo))

        self.assertFalse(local.git_available)
        self.assertIn("未找到 Git", local.error)

    def test_path_mismatch(self):
        local, _ = self.read(running_path=str(self.repo / "other"))
        self.assertIsNone(local.error)
        self.assertFalse(local.path_matches)


class CheckVersionsTests(unittest.TestCase):
    def setUp(self):
        self.local = self.enterContext(
            patch.object(version, "read_local_version", return_value=local_version())
        )
        self.remote = self.enterContext(
            patch.object(github, "fetch_remote_versions", return_value=remote_versions())
        )
        self.output = self.enterContext(patch.object(git, "output", return_value=""))
        self.compare = self.enterContext(
            patch.object(git, "relation", return_value=("behind", 0, 2))
        )
        self.enterContext(
            patch.object(git, "check_fast_forward", return_value=BranchBase(None, False))
        )

    def test_invalid_release_tag_only_blocks_release_channel(self):
        for tag in ("latest", "v1.2.3-x.", "V1.2.3", "v1.2.3+build", "v2.0.0/other"):
            with self.subTest(tag=tag):
                self.remote.return_value = replace(remote_versions(), release_tag=tag)
                check = version.check_luker_versions("C:/Luker")
                self.assertFalse(check.release.actionable)
                self.assertIn("标签格式", check.release.status)
                self.assertTrue(check.commit.actionable)

    def test_same_release_and_tip_compare_only_once(self):
        remote = remote_versions()
        self.remote.return_value = replace(remote, latest_commit=remote.release_commit)
        check = version.check_luker_versions("C:/Luker")
        self.compare.assert_called_once()
        self.assertEqual((check.release.behind, check.commit.behind), (2, 2))

    def test_local_blockers_disable_both_channels(self):
        for overrides, reason in (
            ({"dirty": True}, "未提交"),
            ({"npm_available": False}, "npm"),
            ({"path_matches": False}, "路径"),
            ({"branch": "custom", "current_tag": "v2.9.0"}, "自定义分支"),
            ({"default_branch": "stable"}, "origin/HEAD"),
            ({"branch": "HEAD"}, "版本标签"),
            ({"branch": "HEAD", "current_tag": "snapshot, v3.1"}, "版本标签"),
        ):
            with self.subTest(**overrides):
                self.local.return_value = local_version(**overrides)
                self.output.return_value = self.local.return_value.current_tag or ""
                check = version.check_luker_versions("C:/Luker")
                for target in (check.release, check.commit):
                    self.assertFalse(target.actionable, target.kind)
                    self.assertIn(reason, target.status, target.kind)

    def test_fetch_can_supply_missing_version_tag_on_detached_head(self):
        self.local.return_value = local_version(branch="HEAD")
        self.output.side_effect = ["", "note\nv2.7.0-rc.1"]
        check = version.check_luker_versions("C:/Luker")
        self.assertTrue(check.release.actionable)
        self.assertTrue(check.commit.actionable)

    def test_local_commits_block_even_an_explicit_release_downgrade(self):
        for relation in ("ahead", "diverged", "unknown"):
            with self.subTest(relation=relation):
                self.compare.side_effect = [("ahead", 3, 0), (relation, 1, 0)]
                check = version.check_luker_versions("C:/Luker")
                self.assertFalse(check.commit.actionable)
                self.assertFalse(check.release.actionable)
                self.assertIn("默认分支历史", check.release.status)

    def test_release_ahead_and_commit_behind(self):
        self.compare.side_effect = [("ahead", 75, 0), ("behind", 0, 77)]
        check = version.check_luker_versions("C:/Luker")

        self.assertIsNotNone(check.release)
        self.assertIsNotNone(check.commit)
        self.assertTrue(check.release.actionable)
        self.assertTrue(check.release.downgrade)
        self.assertIn("领先 75", check.release.status)
        self.assertIn("回退", check.release.status)
        self.assertTrue(check.commit.actionable)
        self.assertIn("落后 77", check.commit.status)
        self.assertEqual(check.release.tag, "v2.8.0")
        self.assertEqual(check.release.published_at, "2026-10-01")
        self.assertEqual(check.release.commit.sha, "b" * 40)
        self.assertEqual(check.commit.commit.date, "2026-10-26")

    def test_up_to_date_targets_are_not_actionable(self):
        self.compare.side_effect = [("up_to_date", 0, 0)] * 2
        check = version.check_luker_versions("C:/Luker")
        self.assertFalse(check.release.actionable)
        self.assertIn("已是最新发行版", check.release.status)
        self.assertFalse(check.commit.actionable)
        self.assertIn("已是最新提交", check.commit.status)

    def test_commit_ahead_is_not_actionable(self):
        self.compare.side_effect = [("behind", 0, 2), ("ahead", 3, 0)]
        check = version.check_luker_versions("C:/Luker")
        self.assertFalse(check.commit.actionable)
        self.assertIn("当前领先", check.commit.status)

    def test_fetch_failure_still_returns_remote_info(self):
        self.output.side_effect = VersionError("git fetch failed")
        self.compare.return_value = ("unknown", 0, 0)
        check = version.check_luker_versions("C:/Luker")
        self.assertEqual(check.error, "git fetch failed")
        self.assertFalse(check.release.actionable)
        self.assertIn("Git 更新失败", check.release.status)

    def test_api_failure_returns_error_without_targets(self):
        self.remote.side_effect = VersionError("api failed")
        check = version.check_luker_versions("C:/Luker")
        self.assertIsNone(check.release)
        self.assertIsNone(check.commit)
        self.assertEqual(check.error, "api failed")

    def test_local_error_skips_remote_checks(self):
        self.local.return_value = local_version(is_git_repo=False, error="not a repo")
        check = version.check_luker_versions("C:/Luker")
        self.output.assert_not_called()
        self.remote.assert_not_called()
        self.assertEqual(check.error, "not a repo")


class SamePathTests(unittest.TestCase):
    def test_same_path_with_mixed_separators(self):
        self.assertTrue(same_path("C:/Luker", "C:\\Luker"))

    def test_different_paths(self):
        self.assertFalse(same_path("C:/Luker", "C:/Other"))


if __name__ == "__main__":
    unittest.main()
