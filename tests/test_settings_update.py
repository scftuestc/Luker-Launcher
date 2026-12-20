"""设置页版本选择、进度显示与更新回调。"""

import unittest
from dataclasses import replace
from typing import ClassVar
from unittest.mock import Mock, patch

from luker_launcher.services.version_models import (
    UpdateProgress,
    UpdateTarget,
)
from luker_launcher.theme import get_theme_colors
from luker_launcher.ui import settings_window
from luker_launcher.ui.buttons import button_colors
from luker_launcher.ui.settings_window import update_button_state_colors
from tests.support.settings import make_settings_window
from tests.support.updates import remote_check
from tests.support.versions import local_version, remote_targets

RELEASE, COMMIT = remote_targets()


class UpdateButtonStateColorTests(unittest.TestCase):
    colors: ClassVar[dict[str, str]] = {
        'text_dim': '#606060',
        'accent': '#a0a0a0',
        'border': '#404040',
    }

    def test_disabled_and_enabled_colors(self):
        self.assertEqual(
            update_button_state_colors(self.colors, 0),
            ('#606060', '#404040'),
        )
        self.assertEqual(
            update_button_state_colors(self.colors, 1),
            ('#a0a0a0', '#a0a0a0'),
        )

    def test_progress_is_clamped(self):
        self.assertEqual(
            update_button_state_colors(self.colors, -1),
            update_button_state_colors(self.colors, 0),
        )
        self.assertEqual(
            update_button_state_colors(self.colors, 2),
            update_button_state_colors(self.colors, 1),
        )


class InitialVersionTests(unittest.TestCase):
    def test_open_during_check_shows_cache_but_blocks_updates(self):
        window = make_settings_window(
            self,
            initial_version_check=remote_check(),
            initial_version_checking=True,
            on_check_luker_update=Mock(),
            on_apply_luker_update=Mock(),
        )
        self.assertIn("v2.8.0", window._release_summary.options["text"])
        self.assertEqual(window._version_status.options["text"], "正在检查更新...")
        self.assertEqual(window._check_button.options["state"], "disabled")
        self.assertEqual(window._update_button.options["state"], "disabled")


class UpdateUiTests(unittest.TestCase):
    def setUp(self):
        self.check = Mock(return_value=True)
        self.apply = Mock(return_value=True)
        self.path_changed = Mock()
        self.confirm = self.enterContext(
            patch.object(settings_window.messagebox, "askyesno", return_value=True)
        )
        self.window = make_settings_window(
            self,
            on_check_luker_update=self.check,
            on_apply_luker_update=self.apply,
            on_luker_path_changed=self.path_changed,
        )

    def test_before_check_no_target_is_actionable(self):
        window = self.window
        self.assertEqual(window._version_status.options["text"], "")
        self.assertEqual(window._update_button.options["text"], "更新")
        self.assertEqual(window._update_button.options["state"], "disabled")
        self.assertIs(window._version_status.options["font"], window._status_font)

    def test_channel_change_rerenders_without_check_or_apply(self):
        window = self.window
        window.set_version_check(remote_check())
        self.assertEqual(window._update_button.options["text"], "更新到 v2.8.0")
        window._commit_radio.invoke()
        self.assertEqual(window._update_button.options["text"], "更新到最新提交")
        window._release_radio.invoke()
        self.assertEqual(window._update_button.options["text"], "更新到 v2.8.0")
        self.check.assert_not_called()
        self.apply.assert_not_called()

    def test_button_label_availability_and_emphasis_follow_selected_target(self):
        window = self.window
        downgrade = replace(RELEASE, relation="ahead", ahead=75, behind=0, downgrade=True)
        latest = replace(RELEASE, relation="up_to_date", behind=0, actionable=False)
        blocked = replace(COMMIT, relation="ahead", ahead=2, behind=0, actionable=False)
        for target, label, emphasized in (
            (RELEASE, "更新到 v2.8.0", True),
            (COMMIT, "更新到最新提交", True),
            (downgrade, "回退到 v2.8.0", True),
            (latest, "已是最新", False),
            (blocked, "当前不可更新", False),
        ):
            with self.subTest(label=label):
                window.set_version_check(replace(remote_check(), **{target.kind: target}))
                radio = window._commit_radio if target.kind == "commit" else window._release_radio
                radio.invoke()
                self.assertEqual(window._update_button.options["text"], label)
                self.assertEqual(
                    window._update_button.options["state"],
                    "normal" if target.actionable else "disabled",
                )
                font = window._status_font_bold if emphasized else window._status_font
                self.assertIs(window._version_status.options["font"], font)

    def test_check_update_sets_loading_and_calls_callback(self):
        window = self.window
        window.set_update_progress(UpdateProgress("done", "更新完成", "success", False))
        window._check_button.invoke()
        self.check.assert_called_once_with()
        self.assertEqual(window._check_button.options["text"], "检查中...")
        self.assertEqual(window._version_status.options["text"], "正在检查更新...")
        self.assertEqual(window.path_button.options["state"], "disabled")
        self.assertIsNone(window._update_progress)

    def test_check_update_rejection_resets_state(self):
        self.check.return_value = False
        self.window._check_button.invoke()
        self.assertEqual(self.window._check_button.options["state"], "normal")
        self.assertEqual(
            self.window._version_status.options["text_color"], self.window.COLORS["warning"]
        )

    def test_apply_update_confirms_and_passes_target(self):
        window = self.window
        window.set_version_check(remote_check())
        window._update_button.invoke()
        self.confirm.assert_called_once()
        self.apply.assert_called_once_with(
            UpdateTarget(kind="release", label="v2.8.0", sha="b" * 40, tag="v2.8.0"),
        )
        self.assertEqual(window._update_button.options["state"], "disabled")
        self.assertEqual(window._update_progress.stage, "preparing")

    def test_apply_commit_passes_full_sha_and_branch(self):
        self.window.set_version_check(remote_check())
        self.window._commit_radio.invoke()
        self.window._update_button.invoke()
        self.apply.assert_called_once_with(
            UpdateTarget(kind="commit", label="最新提交 ccccccc", sha="c" * 40, branch="release")
        )

    def test_reattach_confirmation_describes_same_commit_without_install(self):
        window = self.window
        current = replace(COMMIT, relation="up_to_date", behind=0)
        window.set_version_check(replace(remote_check(), commit=current))
        window._commit_radio.invoke()
        self.confirm.return_value = False
        window._update_button.invoke()
        message = self.confirm.call_args.args[1]
        self.assertIn("默认分支 release", message)
        self.assertIn("无需重装依赖", message)
        self.apply.assert_not_called()

    def test_cancel_downgrade_warns_about_rollback_and_skips_backend(self):
        self.confirm.return_value = False
        downgrade = replace(RELEASE, relation="ahead", ahead=75, behind=0, downgrade=True)
        self.window.set_version_check(replace(remote_check(), release=downgrade))
        self.window._update_button.invoke()
        message = self.confirm.call_args.args[1]
        self.assertIn("领先 75 个提交", message)
        self.assertIn("回退代码到 v2.8.0", message)
        self.apply.assert_not_called()
        self.assertEqual(self.window._update_button.options["state"], "normal")

    def test_apply_update_rejection_resets_busy(self):
        self.apply.return_value = False
        self.window.set_version_check(remote_check())
        self.window._update_button.invoke()
        self.assertEqual(self.window._update_button.options["state"], "normal")
        self.assertEqual(
            self.window._version_status.options["text_color"], self.window.COLORS["warning"]
        )

    def test_set_version_check_clears_loading(self):
        window = self.window
        window._check_button.invoke()
        window.set_version_check(remote_check())
        self.assertEqual(window._check_button.options["state"], "normal")
        self.assertEqual(window._version_status.options["text"], RELEASE.status)
        self.assertEqual(window._update_button.options["state"], "normal")

    def test_final_progress_clears_stale_target(self):
        window = self.window
        window.set_version_check(remote_check())
        window.set_update_progress(UpdateProgress("done", "更新完成", "success", False))
        self.assertIsNone(window._version_check)
        self.assertEqual(window._update_button.options["state"], "disabled")
        self.assertEqual(window._check_button.options["state"], "normal")
        self.assertEqual(window._version_status.options["text"], "更新完成")
        self.assertEqual(window._version_status.options["text_color"], window.COLORS["success"])

    def test_intermediate_progress_keeps_target(self):
        window = self.window
        check = remote_check()
        window.set_version_check(check)
        window.set_update_progress(UpdateProgress("stopping", "停止中"))
        self.assertIs(window._version_check, check)
        self.assertEqual(window._version_status.options["text"], "停止中")
        self.assertEqual(window._update_button.options["state"], "disabled")

    def test_select_path_clears_version_state(self):
        window = self.window

        def during_check(parent):
            parent._check_button.invoke()
            return "D:/New"

        def during_update(parent):
            parent.set_update_progress(UpdateProgress("stopping", "停止中"))
            return "D:/New"

        # 路径对话框打开时，旧路径的检查或更新可能仍改变窗口状态。
        for select in (during_check, during_update):
            with self.subTest(select=select.__name__):
                window.set_version_check(remote_check())
                self.path_changed.reset_mock()
                with patch.object(settings_window, "select_luker_path", side_effect=select):
                    window.path_button.invoke()
                self.assertEqual(window.path_label.options["text"], "D:/New")
                self.path_changed.assert_called_once_with()
                self.assertEqual(window._current_label.options["text"], "当前版本：尚未检查")
                self.assertEqual(window._version_status.options["text"], "")
                self.assertEqual(window._check_button.options["state"], "normal")
                self.assertEqual(window._update_button.options["state"], "disabled")

    def test_current_text_includes_local_version_and_warnings(self):
        local = local_version(dirty=True, path_matches=False)
        self.window.set_version_check(replace(remote_check(), local=local))
        text = self.window._current_label.options["text"]
        self.assertIn("当前版本：提交 aaaaaaa · 2026-10-26", text)
        self.assertIn("未提交", text)
        self.assertIn("路径已更改", text)

    def test_current_text_shows_current_tag(self):
        local = local_version(current_tag="v2.8.0")
        self.window.set_version_check(replace(remote_check(), local=local))
        self.assertEqual(
            self.window._current_label.options["text"],
            "当前版本：Tag v2.8.0 · 提交 aaaaaaa · 2026-10-26",
        )

    def test_summary_text_shows_requested_version_fields(self):
        self.window.set_version_check(remote_check())
        self.assertEqual(
            self.window._release_summary.options["text"],
            "v2.8.0 · 发布于 2026-10-01 · 提交 bbbbbbb",
        )
        self.assertEqual(self.window._commit_summary.options["text"], "提交于 2026-10-26 · ccccccc")

    def test_luker_section_applies_each_update_button_role_once(self):
        window = self.window
        colors = get_theme_colors("dagong_white")
        with (
            patch.object(window._check_button, "configure") as check,
            patch.object(window._update_button, "configure") as update,
        ):
            window._styles.apply(colors)
        check.assert_called_once_with(**button_colors("secondary", colors))
        update.assert_called_once_with(**button_colors("outline", colors))


if __name__ == "__main__":
    unittest.main()
