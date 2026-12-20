"""用临时 Git 仓库验证更新渠道。仅模拟 GitHub 和 npm。"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from luker_launcher.services import git as git_service
from luker_launcher.services import github, version
from luker_launcher.services import npm as npm_service
from luker_launcher.services.version_models import (
    CommitInfo,
    UpdatePlan,
    UpdateTarget,
    VersionError,
)


def git(repo, *args):
    return subprocess.check_output(
        ["git", "-C", str(repo), *args],
        text=True,
        encoding="utf-8",
        stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=15,
    ).strip()


@unittest.skipUnless(shutil.which("git"), "需要本机 Git")
class UpdateChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory(prefix="git channels ")))
        cls.enterClassContext(patch.dict(os.environ))
        for name in list(os.environ):
            if name.startswith("GIT_"):
                del os.environ[name]
        os.environ.update(
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=str(root / "empty.gitconfig"),
            GIT_ALLOW_PROTOCOL="file",
            GIT_AUTHOR_NAME="Yaoyao",
            GIT_AUTHOR_EMAIL="jiayinyao24@outlook.com",
            GIT_COMMITTER_NAME="Yaoyao",
            GIT_COMMITTER_EMAIL="jiayinyao24@outlook.com",
        )
        origin = root / "origin"
        origin.mkdir()
        git(origin, "init", "--template=", "-b", "release")
        (origin / "Start.bat").touch()
        (origin / "package.json").write_text('{"name":"@funnycups/luker"}', encoding="utf-8")

        def revision(tag, *parents):
            (origin / "server.js").write_text(tag, encoding="utf-8")
            git(origin, "add", ".")
            tree = git(origin, "write-tree")
            sha = git(origin, "commit-tree", tree, *parents, "-m", tag)
            git(origin, "tag", "-a", "--no-sign", tag, "-m", tag, sha)
            return sha, tree

        cls.old, cls.old_tree = revision("v1.0.0")
        (origin / "new-file.txt").write_text("from upstream", encoding="utf-8")
        cls.tip, _ = revision("v1.1.0", "-p", cls.old)
        git(origin, "update-ref", "refs/heads/release", cls.tip)

        # 每个用例从已检出旧发行版、尚无本地默认分支的副本开始。
        cls.template = root / "template"
        cls.template.mkdir()
        # 不向每个工作副本复制 Git 自带的示例钩子。
        git(cls.template, "init", "--template=", "-b", "fixture")
        git(cls.template, "remote", "add", "origin", str(origin))
        git(cls.template, "fetch", "--tags", "origin")
        git(cls.template, "remote", "set-head", "origin", "release")
        git(cls.template, "switch", "--detach", "v1.0.0")

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = shutil.copytree(self.template, root / "Luker")
        commit = CommitInfo(self.tip, "")
        remote = github.RemoteVersions("release", "v1.1.0", "", commit, commit)
        self.enterContext(patch.object(github, "fetch_remote_versions", return_value=remote))
        self.enterContext(patch.object(npm_service, "executable", return_value="npm"))
        self.npm = self.enterContext(patch.object(npm_service, "install"))

    def check(self, *, release=False):
        check = version.check_luker_versions(str(self.repo))
        self.assertIsNone(check.error)
        choice = check.release if release else check.commit
        target = UpdateTarget(
            choice.kind, choice.label, choice.commit.sha, choice.tag, choice.branch
        )
        return check, target

    def prepare(self, *, release=False):
        check, target = self.check(release=release)
        return version.prepare_luker_update(check.local, check, target)

    def post_stop_plan(self):
        """仅测试停服后的异常路径。读真实工作区和分支，省去重复的远端检查与抓取。"""
        local = version.read_update_baseline(str(self.repo))
        self.assertIsNone(local.error)
        self.assertEqual(local.head, self.old)
        self.assertFalse(local.dirty)
        base = git_service.check_fast_forward(self.repo, local, self.tip)
        target = UpdateTarget("commit", "最新提交", self.tip, branch="release")
        return UpdatePlan(local, target, base)

    def apply(self, plan):
        return version.apply_luker_update(plan, ensure_idle=lambda: None)

    def assert_release_branch(self, head, upstream=""):
        state = git(
            self.repo,
            "for-each-ref",
            "--format=%(HEAD):%(objectname):%(upstream)",
            "refs/heads/release",
        )
        self.assertEqual(state, f"*:{head}:{upstream}")

    def assert_attached(self):
        result = self.apply(self.prepare())
        self.assertTrue(result.success, result.message)
        self.assert_release_branch(self.tip, "refs/remotes/origin/release")
        self.assertEqual((self.repo / "server.js").read_text(), "v1.1.0")

    def assert_detached_with_release(self, release_head):
        heads = git(self.repo, "rev-parse", "HEAD", "refs/heads/release")
        self.assertEqual(heads.splitlines(), [self.old, release_head])
        self.assertEqual(git(self.repo, "branch", "--show-current"), "")
        self.npm.assert_not_called()

    def private_commit(self, parent):
        return git(self.repo, "commit-tree", self.old_tree, "-p", parent, "-m", "private")

    def test_same_path_replaced_after_check_cannot_fetch_again(self):
        check, target = self.check()
        (self.repo / "package.json").write_text('{"name":"sillytavern"}', encoding="utf-8")
        with (
            patch.object(git_service, "fetch") as fetch,
            self.assertRaisesRegex(VersionError, "SillyTavern"),
        ):
            version.prepare_luker_update(check.local, check, target)
        fetch.assert_not_called()
        self.npm.assert_not_called()

    def test_project_changed_after_stop_cannot_checkout(self):
        plan = self.post_stop_plan()

        def replace_project():
            (self.repo / "package.json").write_text('{"name":"another"}', encoding="utf-8")

        result = version.apply_luker_update(plan, ensure_idle=replace_project)
        self.assertFalse(result.success)
        self.assertTrue(result.manual_recovery)
        self.assertIn("package.json", result.message)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.old)
        self.npm.assert_not_called()

    def test_branch_baseline_skips_display_fields_and_ignores_untracked_files(self):
        git(self.repo, "switch", "-c", "release")
        (self.repo / "untracked.txt").touch()
        baseline = version.read_update_baseline(str(self.repo))
        self.assertIsNone(baseline.error)
        self.assertEqual((baseline.head, baseline.branch), (self.old, "release"))
        self.assertFalse(baseline.dirty)
        self.assertEqual((baseline.short_head, baseline.date, baseline.current_tag), ("", "", None))

        local = version.read_local_version(str(self.repo))
        self.assertIsNone(local.error)
        self.assertFalse(local.dirty)
        self.assertEqual(local.short_head, git(self.repo, "rev-parse", "--short", "HEAD"))
        self.assertRegex(local.date, r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(local.current_tag, "v1.0.0")

        (self.repo / "server.js").write_text("modified", encoding="utf-8")
        self.assertTrue(version.read_update_baseline(str(self.repo)).dirty)
        self.assertTrue(version.read_local_version(str(self.repo)).dirty)

    def test_detached_baseline_keeps_all_tags_and_origin_default_branch(self):
        git(self.repo, "tag", "extra")
        git(self.repo, "update-ref", "refs/remotes/origin/stable", self.tip)
        git(self.repo, "remote", "set-head", "origin", "stable")
        for read in (version.read_update_baseline, version.read_local_version):
            with self.subTest(read=read.__name__):
                local = read(str(self.repo))
                self.assertIsNone(local.error)
                self.assertEqual((local.head, local.branch), (self.old, "HEAD"))
                self.assertEqual(local.default_branch, "stable")
                self.assertCountEqual(local.current_tag.split(", "), ["extra", "v1.0.0"])

    def test_empty_git_directory_does_not_select_parent_repository(self):
        child = self.repo / "子目录 Luker"
        (child / ".git").mkdir(parents=True)
        shutil.copyfile(self.repo / "package.json", child / "package.json")
        self.assertTrue(version.read_local_version(str(child)).error)

    def test_inherited_git_paths_cannot_redirect_an_update(self):
        other = shutil.copytree(self.template, self.repo.parent / "Other")
        git(other, "switch", "-c", "other")
        other_git = other / ".git"
        with patch.dict(
            os.environ,
            GIT_DIR=str(other_git),
            GIT_WORK_TREE=str(other),
            GIT_COMMON_DIR=str(other_git),
            GIT_INDEX_FILE=str(other_git / "index"),
            GIT_OBJECT_DIRECTORY=str(other_git / "objects"),
        ):
            plan = self.prepare(release=True)
            self.assertEqual((plan.original.head, plan.original.branch), (self.old, "HEAD"))
            result = self.apply(plan)
            self.assertTrue(result.success, result.message)
            self.assertEqual(os.environ["GIT_DIR"], str(other_git))

        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.tip)
        self.assertEqual((self.repo / "server.js").read_text(), "v1.1.0")
        self.assertEqual(
            git(other, "status", "--porcelain=v2", "--branch").splitlines(),
            [f"# branch.oid {self.old}", "# branch.head other"],
        )

    def test_unborn_branch_has_no_update_baseline(self):
        empty = self.repo.parent / "empty"
        empty.mkdir()
        git(empty, "init", "--template=", "-b", "release")
        shutil.copyfile(self.repo / "package.json", empty / "package.json")
        self.assertTrue(version.read_local_version(str(empty)).error)

    def test_branch_named_detached_is_not_a_detached_head(self):
        git(self.repo, "switch", "-c", "(detached)")
        local = version.read_update_baseline(str(self.repo))
        self.assertTrue(local.error or local.branch == "(detached)")

    def test_release_detaches_at_annotated_tag_without_moving_default_branch(self):
        git(self.repo, "switch", "-c", "release")
        result = self.apply(self.prepare(release=True))
        self.assertTrue(result.success, result.message)
        self.assertEqual(git(self.repo, "branch", "--show-current"), "")
        refs = git(
            self.repo, "rev-parse", "HEAD", "refs/tags/v1.1.0^{commit}", "refs/heads/release"
        )
        self.assertEqual(refs.splitlines(), [self.tip, self.tip, self.old])

    def test_fast_forward_checked_out_default_branch(self):
        git(self.repo, "switch", "-c", "release")
        self.assert_attached()
        self.npm.assert_called_once()

    def test_reattach_and_fast_forward_existing_branch(self):
        git(self.repo, "branch", "release")
        self.assert_attached()

    def test_create_missing_tracking_branch(self):
        self.assert_attached()

    def test_reattach_tagged_head_at_identical_commit(self):
        git(self.repo, "switch", "--detach", "v1.1.0")
        git(self.repo, "branch", "release")
        self.assert_attached()
        self.npm.assert_not_called()

    def test_ahead_or_diverged_local_branch_survives(self):
        local = version.read_update_baseline(str(self.repo))
        self.assertIsNone(local.error)
        for parent in (self.tip, self.old):
            with self.subTest(parent=parent):
                private = self.private_commit(parent)
                git(self.repo, "update-ref", "refs/heads/release", private)
                with self.assertRaisesRegex(VersionError, "额外提交或已分叉"):
                    git_service.check_fast_forward(self.repo, local, self.tip)
                self.assert_detached_with_release(private)

    def test_other_upstream_is_not_replaced(self):
        git(self.repo, "branch", "other")
        git(self.repo, "branch", "--track", "release", "other")
        check, target = self.check()
        self.assertFalse(check.commit.actionable)
        self.assertIn("其他引用或上游", check.commit.status)
        self.assertTrue(check.release.actionable)
        with self.assertRaisesRegex(VersionError, "更新目标已变化"):
            version.prepare_luker_update(check.local, check, target)
        self.assert_detached_with_release(self.old)
        self.assertEqual(git(self.repo, "rev-parse", "--abbrev-ref", "release@{u}"), "other")

    def test_branch_in_another_worktree_is_not_moved(self):
        git(self.repo, "worktree", "add", "-b", "release", str(self.repo.parent / "other"))
        local = version.read_update_baseline(str(self.repo))
        self.assertIsNone(local.error)
        with self.assertRaisesRegex(VersionError, "其他工作树"):
            git_service.check_fast_forward(self.repo, local, self.tip)
        self.assert_detached_with_release(self.old)

    def test_branch_created_between_check_and_stop_invalidates_selection(self):
        check, target = self.check()
        self.assertTrue(check.commit.actionable)
        git(self.repo, "branch", "release")
        with self.assertRaisesRegex(VersionError, "默认分支已变化"):
            version.prepare_luker_update(check.local, check, target)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.old)
        self.npm.assert_not_called()

    def test_branch_moved_during_stop_cancels_checkout(self):
        git(self.repo, "branch", "release")
        plan = self.post_stop_plan()
        self.assertEqual(plan.branch_base.head, self.old)
        git(self.repo, "update-ref", "refs/heads/release", self.tip)
        result = self.apply(plan)
        self.assertTrue(result.manual_recovery)
        self.assertIn("默认分支已变化", result.message)
        self.assert_detached_with_release(self.tip)

    def test_ignored_file_collision_cancels_before_install(self):
        git(self.repo, "switch", "-c", "release")
        conflict = self.repo / "new-file.txt"
        conflict.write_text("user data", encoding="utf-8")
        exclude = self.repo / ".git/info/exclude"
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text("new-file.txt\n", encoding="utf-8")
        result = self.apply(self.post_stop_plan())
        self.assertFalse(result.success)
        self.assertFalse(result.rolled_back)
        self.assertFalse(result.manual_recovery)
        self.assertEqual(conflict.read_text(encoding="utf-8"), "user data")
        self.assert_release_branch(self.old)
        self.npm.assert_not_called()

    def test_failed_install_preserves_original_branch_and_files(self):
        git(self.repo, "switch", "-c", "release")
        self.npm.side_effect = [VersionError("npm failed"), None]
        result = self.apply(self.post_stop_plan())
        self.assertFalse(result.success)
        self.assertTrue(result.rolled_back, result.message)
        self.assertTrue(result.dependencies_restored)
        self.assertEqual(self.npm.call_count, 2)
        self.assert_release_branch(self.old)
        self.assertEqual((self.repo / "server.js").read_text(), "v1.0.0")
        self.assertFalse((self.repo / "new-file.txt").exists())

    def test_branch_changed_during_install_is_not_overwritten(self):
        git(self.repo, "switch", "-c", "release")
        other = self.private_commit(self.old)
        self.npm.side_effect = lambda *_args, **_kw: git(
            self.repo, "update-ref", "refs/heads/release", other
        )
        result = self.apply(self.post_stop_plan())
        self.assertFalse(result.success)
        self.assertFalse(result.rolled_back)
        self.npm.assert_called_once()
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/release"), other)
