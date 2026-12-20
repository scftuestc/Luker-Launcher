"""Luker 更新计划、检出、安装与回滚保护。"""

import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from luker_launcher.project import ProjectProfile
from luker_launcher.services import git, npm, version
from luker_launcher.services.version_models import UpdateTarget, VersionError
from tests.support.versions import local_version, remote_targets


class ApplyUpdateTests(unittest.TestCase):
    TARGET = UpdateTarget(
        kind="release",
        label="v2.8.0",
        sha="b" * 40,
        tag="v2.8.0",
    )
    OLD_HEAD = "a" * 40

    def setUp(self):
        self.project = self.enterContext(
            patch.object(version, "detect_project", return_value=ProjectProfile.LUKER)
        )
        self.head = self.OLD_HEAD
        self.branch = "release"
        self.old_branch_tip = self.OLD_HEAD
        self.dirty = False
        self.calls = []
        self.stages = []
        self.npm = self.enterContext(patch.object(npm, "install"))
        self.ensure_idle = Mock()
        self.original = local_version()
        self.remote_sha = self.TARGET.sha
        self.tag_sha = self.TARGET.sha
        self.ancestor = self.enterContext(patch.object(git, "is_ancestor", return_value=True))
        self.enterContext(patch.object(git, "output", side_effect=self.git))

    def git(self, _repo, *args, **_kwargs):
        self.calls.append(args)
        if args[0] == "status":
            return f"# branch.oid {self.head}\n# branch.head {self.branch}" + (
                "\n1 .M tracked" if self.dirty else ""
            )
        if args[0] == "cat-file":
            return '{"name":"@funnycups/luker"}'
        if args[0] == "checkout":
            self.head = self.tag_sha if args[-1] == "refs/tags/v2.8.0" else args[-1]
            self.branch = "(detached)"
        if args[0] == "switch":
            self.head, self.branch = self.old_branch_tip, args[-1]
        if args == ("rev-parse", "--symbolic-full-name", "HEAD"):
            return "HEAD"
        if args == ("rev-parse", "--verify", "refs/heads/release"):
            return self.old_branch_tip
        if args == ("rev-parse", "--verify", "FETCH_HEAD^{commit}"):
            return self.remote_sha
        if args == ("rev-parse", "--verify", "refs/tags/v2.8.0^{commit}"):
            return self.tag_sha
        return ""

    def assert_no_commands(self, *commands):
        self.assertEqual([args for args in self.calls if args[0] in commands], [])

    def prepare(self, target=None, *, downgrade=False, actionable=True):
        release, commit = remote_targets()
        if downgrade:
            release = replace(release, relation="ahead", ahead=1, behind=0, downgrade=True)
        check = version.VersionCheck(
            self.original.repo_path,
            self.original,
            replace(release, actionable=actionable),
            commit,
        )
        return version.prepare_luker_update(self.original, check, target or self.TARGET)

    def apply(self):
        return version.apply_luker_update(
            self.prepare(),
            ensure_idle=self.ensure_idle,
            on_stage=lambda stage, _message: self.stages.append(stage),
        )

    def test_different_target_project_is_rejected_before_stop(self):
        def different_target(repo, *args, **kwargs):
            if args[0] == "cat-file":
                self.assertEqual(args[1:], ("blob", f"{self.TARGET.sha}:package.json"))
                return '{"name":"sillytavern"}'
            return self.git(repo, *args, **kwargs)

        with (
            patch.object(git, "output", side_effect=different_target),
            self.assertRaisesRegex(VersionError, "目标提交"),
        ):
            self.prepare()
        self.npm.assert_not_called()

    def test_project_change_during_install_blocks_storage_and_rollback(self):
        def replace_project(_repo, *, before_storage):
            self.project.return_value = ProjectProfile.SILLYTAVERN
            before_storage()
            self.fail("不应继续补装 SQLite")

        self.npm.side_effect = replace_project
        result = self.apply()
        self.assertFalse(result.success)
        self.assertFalse(result.rolled_back)
        self.assertIn("SillyTavern", result.message)
        self.npm.assert_called_once()
        self.assertEqual([c[0] for c in self.calls].count("checkout"), 1)

    def test_successful_update(self):
        result = self.apply()
        self.assertTrue(result.success)
        self.assertFalse(result.rolled_back)
        self.assertIn(
            ("checkout", "--no-overwrite-ignore", "--detach", "refs/tags/v2.8.0"), self.calls
        )
        self.assertIn(("fetch", "--no-tags", "origin", "refs/tags/v2.8.0"), self.calls)
        self.npm.assert_called_once()
        self.assertEqual(self.stages, ["switching", "installing", "done"])

    def test_checkout_rejection_preserves_original_and_concurrent_edits(self):
        for dirty in (False, True):
            with self.subTest(dirty=dirty):

                def reject(repo, *args, dirty=dirty, **kwargs):
                    if args[0] == "checkout":
                        self.dirty = dirty
                        raise VersionError("checkout failed")
                    return self.git(repo, *args, **kwargs)

                self.dirty = False
                self.calls.clear()
                with patch.object(git, "output", side_effect=reject):
                    result = self.apply()
                self.assertFalse(result.success)
                self.assertFalse(result.rolled_back)
                self.assertFalse(result.code_changed)
                self.assertEqual(result.manual_recovery, dirty)
                self.assertIn("checkout failed", result.message)
                self.assert_no_commands("switch", "reset")
                self.npm.assert_not_called()

    def test_changes_during_fetch_block_checkout(self):
        def edit(repo, *args, **kwargs):
            if args[0] == "fetch":
                self.dirty = True
            return self.git(repo, *args, **kwargs)

        with (
            patch.object(git, "output", side_effect=edit),
            self.assertRaisesRegex(VersionError, "未提交"),
        ):
            self.apply()
        self.assert_no_commands("checkout")
        self.npm.assert_not_called()

    def test_fetch_or_missing_commit_does_not_rollback_or_install(self):
        for command in ("fetch", "rev-parse"):
            with self.subTest(command=command):

                def fail(repo, *args, _command=command, **kwargs):
                    if args[0] == _command:
                        raise VersionError("target unavailable")
                    return self.git(repo, *args, **kwargs)

                with (
                    patch.object(git, "output", side_effect=fail),
                    self.assertRaisesRegex(VersionError, "target unavailable"),
                ):
                    self.apply()
                self.assert_no_commands("checkout", "switch", "reset")
                self.npm.assert_not_called()

    def test_npm_failure_rolls_back_and_retries_install(self):
        self.npm.side_effect = [VersionError("npm failed"), None]
        result = self.apply()
        self.assertFalse(result.success)
        self.assertTrue(result.rolled_back)
        self.assertIs(result.dependencies_restored, True)
        self.assertIn("npm failed", result.message)
        self.assertIn("原版本依赖已恢复", result.message)
        self.assertEqual(self.npm.call_count, 2)
        self.assertEqual((self.head, self.branch), (self.OLD_HEAD, "release"))
        self.assert_no_commands("reset")

    def test_detached_head_restored_without_moving_a_branch(self):
        self.branch = "(detached)"
        self.npm.side_effect = [VersionError("npm failed"), None]
        self.original = local_version(branch="HEAD", current_tag="v2.7.0")
        result = self.apply()
        self.assertTrue(result.rolled_back)
        self.assertEqual((self.head, self.branch), (self.OLD_HEAD, "(detached)"))
        self.assert_no_commands("reset", "switch")

    def test_dependency_recovery_failure_is_reported_separately(self):
        self.npm.side_effect = [VersionError("npm failed"), VersionError("recovery failed")]
        with self.assertLogs(version.logger, level="ERROR"):
            result = self.apply()
        self.assertEqual(self.npm.call_count, 2)
        self.assertFalse(result.success)
        self.assertTrue(result.rolled_back)
        self.assertIs(result.dependencies_restored, False)
        self.assertIn("原版本依赖恢复失败", result.message)

    def test_rollback_refuses_moved_branch(self):
        self.old_branch_tip = "c" * 40
        self.npm.side_effect = VersionError("npm failed")
        result = self.apply()
        self.assertFalse(result.rolled_back)
        self.assertIn("原分支已移动", result.message)
        self.assert_no_commands("reset", "switch")
        self.npm.assert_called_once()

    def test_edits_during_npm_prevent_rollback_and_reinstall(self):
        def edit(_repo, **_kwargs):
            self.dirty = True
            raise VersionError("npm failed")

        self.npm.side_effect = edit
        result = self.apply()
        self.assertFalse(result.rolled_back)
        self.assertIn("未提交", result.message)
        self.assert_no_commands("reset", "switch")
        self.npm.assert_called_once()

    def test_unconfirmed_npm_exit_blocks_rollback(self):
        self.npm.side_effect = version.UnsafeRecovery("npm still running")
        result = self.apply()
        self.assertTrue(result.code_changed)
        self.assertFalse(result.rolled_back)
        self.assertIn("npm still running", result.message)
        self.npm.assert_called_once()

    def test_external_process_before_checkout_prevents_all_writes(self):
        self.ensure_idle.side_effect = VersionError("外部实例")
        result = self.apply()
        self.assertTrue(result.manual_recovery)
        self.assert_no_commands("checkout")
        self.npm.assert_not_called()

    def test_external_process_after_checkout_prevents_install_and_rollback(self):
        self.ensure_idle.side_effect = [None, VersionError("外部实例")]
        result = self.apply()
        self.assertTrue(result.code_changed)
        self.assertFalse(result.rolled_back)
        self.assertEqual(self.head, self.TARGET.sha)
        self.npm.assert_not_called()

    def test_external_process_on_npm_failure_prevents_rollback(self):
        self.ensure_idle.side_effect = [None, None, VersionError("外部实例")]
        self.npm.side_effect = VersionError("npm failed")
        result = self.apply()
        self.assertIn("外部实例", result.message)
        self.assertFalse(result.rolled_back)
        self.assertEqual(self.head, self.TARGET.sha)
        self.npm.assert_called_once()

    def test_dirty_before_sqlite_install_blocks_further_writes(self):
        def install(_repo, *, before_storage):
            self.dirty = True
            before_storage()
            self.fail("不应执行 SQLite 补装")

        self.npm.side_effect = install
        result = self.apply()
        self.assertIn("未提交", result.message)
        self.assertFalse(result.rolled_back)
        self.npm.assert_called_once()

    def test_invalid_target_sha_is_rejected_before_git(self):
        with self.assertRaisesRegex(VersionError, "提交号"):
            self.prepare(replace(self.TARGET, sha="--upload-pack=evil"))
        self.assertEqual(self.calls, [])

    def test_local_blockers_are_rejected_before_git(self):
        for local, reason in (
            (local_version(dirty=True), "未提交"),
            (local_version(npm_available=False), "npm"),
        ):
            with self.subTest(reason=reason):
                self.original = local
                with self.assertRaisesRegex(VersionError, reason):
                    self.prepare()
                self.assertEqual(self.calls, [])

    def test_stale_or_disabled_choice_is_rejected(self):
        for target in (replace(self.TARGET, tag="other"), replace(self.TARGET, sha="c" * 40)):
            with self.subTest(target=target), self.assertRaisesRegex(VersionError, "重新检查"):
                self.prepare(target)
        with self.assertRaisesRegex(VersionError, "重新检查"):
            self.prepare(actionable=False)
        self.assertEqual(self.calls, [])

    def test_moved_release_tag_is_rejected_even_if_old_object_exists(self):
        self.remote_sha = "c" * 40
        with self.assertRaisesRegex(VersionError, "远端目标已变化"):
            self.apply()
        self.assert_no_commands("checkout")

    def test_local_tag_mismatch_blocks_before_stop(self):
        self.tag_sha = "c" * 40
        with self.assertRaisesRegex(VersionError, "本地标签"):
            self.prepare()
        self.assert_no_commands("tag", "checkout")

    def test_tag_rechecked_after_stop_before_checkout(self):
        plan = self.prepare()
        self.tag_sha = self.OLD_HEAD
        result = version.apply_luker_update(plan, ensure_idle=self.ensure_idle)
        self.assertTrue(result.manual_recovery)
        self.assertIn("本地标签", result.message)
        self.assert_no_commands("checkout")
        self.npm.assert_not_called()

    def test_moved_tag_during_install_blocks_success_and_restart(self):
        def move_tag(*_args, **_kwargs):
            self.tag_sha = self.OLD_HEAD

        self.npm.side_effect = move_tag
        result = self.apply()
        self.assertFalse(result.success)
        self.assertTrue(result.code_changed)
        self.assertFalse(result.rolled_back)
        self.assertIn("本地标签", result.message)
        self.npm.assert_called_once()

    def test_invalid_release_tag_rejected_before_fetch(self):
        with self.assertRaisesRegex(VersionError, "标签格式"):
            version._verify_remote_target(
                Path(self.original.repo_path), replace(self.TARGET, tag="refs/heads/release")
            )
        self.assertEqual(self.calls, [])

    def test_commit_channel_ref_and_direction_must_match(self):
        target = UpdateTarget("commit", "tip", "c" * 40, branch="release")
        self.remote_sha = target.sha
        self.ancestor.return_value = False
        with self.assertRaisesRegex(VersionError, "重新检查"):
            self.prepare(target)
        self.assertIn(("fetch", "--no-tags", "origin", "refs/heads/release"), self.calls)
        self.ancestor.assert_called_once_with(
            Path(self.original.repo_path), self.OLD_HEAD, target.sha
        )

    def test_explicit_release_downgrade_verifies_reverse_ancestry(self):
        with patch.object(version, "_verify_remote_target") as verify:
            self.prepare(downgrade=True)
        self.assertEqual(verify.call_args.args[1].branch, "release")
        self.assertEqual(
            [args.args[1:] for args in self.ancestor.call_args_list],
            [(self.OLD_HEAD, "c" * 40), (self.TARGET.sha, self.OLD_HEAD)],
        )

    def test_downgrade_refuses_private_commit_after_check(self):
        self.ancestor.return_value = False
        with (
            patch.object(version, "_verify_remote_target"),
            self.assertRaisesRegex(VersionError, "重新检查"),
        ):
            self.prepare(downgrade=True)
        self.npm.assert_not_called()

    def test_prepare_rechecks_channel_even_if_actionable_was_cached(self):
        for branch in ("HEAD", "custom"):
            self.original = local_version(branch=branch)
            with self.subTest(branch=branch), self.assertRaisesRegex(VersionError, "默认分支"):
                self.prepare()
        self.assertEqual(self.calls, [])

    def test_post_stop_branch_change_cancels_before_checkout(self):
        plan = self.prepare()
        self.branch = "other"
        result = version.apply_luker_update(plan, ensure_idle=self.ensure_idle)
        self.assertTrue(result.manual_recovery)
        self.assert_no_commands("checkout")
        self.npm.assert_not_called()


if __name__ == "__main__":
    unittest.main()
