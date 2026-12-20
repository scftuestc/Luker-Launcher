import io
import os
import subprocess
import tempfile
import unittest
import urllib.error
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from luker_launcher.paths import same_path
from luker_launcher.project import ProjectProfile
from luker_launcher.services import git, github, version
from luker_launcher.services import npm as npm_service
from luker_launcher.services.version_models import (
    CommitInfo,
    LocalVersion,
    UpdateTarget,
    VersionError,
)


def completed(
    returncode: int = 0,
    stdout: str = "",
    stderr: str = "",
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(["git"], returncode, stdout, stderr)


def commit_json(
    sha: str,
    *,
    date: str = "2026-10-01T00:00:00Z",
    message: str = "subject",
) -> dict:
    return {
        "sha": sha,
        "commit": {
            "committer": {"date": date},
            "message": message,
        },
    }


def local_version(**overrides) -> LocalVersion:
    base = LocalVersion(
        repo_path="C:/Luker",
        git_available=True,
        npm_available=True,
        is_git_repo=True,
        branch="release",
        head="a" * 40,
        short_head="aaaaaaa",
        date="2026-10-26",
        current_tag=None,
        dirty=False,
        path_matches=True,
    )
    return replace(base, **overrides)


def remote_versions() -> github.RemoteVersions:
    return github.RemoteVersions(
        default_branch="release",
        release_tag="v2.8.0",
        release_published_at="2026-10-01",
        release_commit=CommitInfo(
            sha="b" * 40,
            date="2026-10-01",
        ),
        latest_commit=CommitInfo(
            sha="c" * 40,
            date="2026-10-26",
        ),
    )


class FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit: int = -1) -> bytes:
        return self.payload


class CommitShaValidationTests(unittest.TestCase):
    def test_rejects_short_sha(self):
        with self.assertRaises(VersionError):
            github._commit_from_api(commit_json("abc"))

    def test_rejects_non_hex_sha(self):
        with self.assertRaises(VersionError):
            github._commit_from_api(commit_json("g" * 40))

    def test_accepts_full_sha(self):
        info = github._commit_from_api(commit_json("a" * 40))

        self.assertEqual(info.sha, "a" * 40)
        self.assertEqual(info.short_sha, "aaaaaaa")


class ShortShaTests(unittest.TestCase):
    def test_short_sha(self):
        self.assertEqual(CommitInfo("abcdef123456", "").short_sha, "abcdef1")
        self.assertEqual(CommitInfo("", "").short_sha, "")


class GitProxyFallbackTests(unittest.TestCase):
    def test_network_command_retries_without_proxy(self):
        first = completed(1, stderr="Failed to connect over proxy 127.0.0.1")
        second = completed(0, stdout="ok")
        with (
            patch.dict(os.environ, GIT_DIR="other", GIT_ALLOW_PROTOCOL="file"),
            patch.object(git, "_run", side_effect=[first, second]) as run,
        ):
            result = git.run(Path("C:/Luker"), "fetch", network=True)

        self.assertEqual(result.returncode, 0)
        self.assertEqual(run.call_count, 2)
        for attempt in run.call_args_list:
            env = attempt.kwargs["env"]
            self.assertIsNone(env.get("GIT_DIR"))
            self.assertEqual(env["GIT_ALLOW_PROTOCOL"], "file")
        second_command = run.call_args_list[1].args[0]
        self.assertIn("-c", second_command)
        self.assertIn("http.proxy=", second_command)
        self.assertIn("https.proxy=", second_command)

    def test_non_proxy_failure_is_not_retried(self):
        failure = completed(1, stderr="fatal: not a git repository")
        with patch.object(git, "_run", return_value=failure) as run:
            result = git.run(Path("C:/Luker"), "fetch", network=True)

        self.assertEqual(result.returncode, 1)
        run.assert_called_once()

    def test_local_command_does_not_retry(self):
        failure = completed(1, stderr="Failed to connect over proxy")
        with patch.object(git, "_run", return_value=failure) as run:
            git.run(Path("C:/Luker"), "status")

        run.assert_called_once()


class GitOutputTests(unittest.TestCase):
    def test_strips_output(self):
        with patch.object(git, "run", return_value=completed(stdout=" value \n")):
            self.assertEqual(git.output(Path("C:/Luker"), "status"), "value")

    def test_failure_raises_readable_error(self):
        with (
            patch.object(git, "run", return_value=completed(1, stderr="boom")),
            self.assertRaisesRegex(VersionError, "boom"),
        ):
            git.output(Path("C:/Luker"), "status")


class RelationTests(unittest.TestCase):
    HEAD = "a" * 40
    TARGET = "b" * 40

    def test_missing_commit_is_unknown(self):
        self.assertEqual(git.relation(Path("repo"), self.HEAD, ""), ("unknown", 0, 0))

    def compare(self, counts):
        repo = Path("C:/Luker")
        with patch.object(git, "output", return_value=counts) as output:
            result = git.relation(repo, self.HEAD, self.TARGET)
        output.assert_called_once_with(
            repo, "rev-list", "--left-right", "--count", f"{self.HEAD}...{self.TARGET}", "--"
        )
        return result

    def test_current_ahead(self):
        self.assertEqual(self.compare("3\t0"), ("ahead", 3, 0))

    def test_current_behind(self):
        self.assertEqual(self.compare("0\t4"), ("behind", 0, 4))

    def test_diverged(self):
        self.assertEqual(self.compare("1\t2"), ("diverged", 0, 0))

    def test_unknown_on_git_error(self):
        with patch.object(git, "output", side_effect=VersionError("boom")):
            self.assertEqual(
                git.relation(Path("C:/Luker"), self.HEAD, self.TARGET), ("unknown", 0, 0)
            )

    def test_invalid_counts_dont_authorize_updates(self):
        for counts in ("", "bad", "3", "0 1 2", "-1 0", "0 0"):
            with self.subTest(counts=counts):
                self.assertEqual(self.compare(counts), ("unknown", 0, 0))

    def test_identical_commits_skip_git(self):
        with patch.object(git, "output") as output:
            self.assertEqual(git.relation(Path("repo"), self.HEAD, self.HEAD), ("up_to_date", 0, 0))
        output.assert_not_called()


class GithubJsonTests(unittest.TestCase):
    def test_reads_json_and_sets_headers(self):
        with patch.object(
            github.urllib.request,
            "urlopen",
            return_value=FakeResponse(b'{"default_branch": "release"}'),
        ) as urlopen:
            data = github._github_json("/repos")

        self.assertEqual(data["default_branch"], "release")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), "Luker-Launcher")
        self.assertEqual(request.get_header("Accept"), "application/vnd.github+json")

    def test_reads_list_payload(self):
        with patch.object(
            github.urllib.request,
            "urlopen",
            return_value=FakeResponse(b'[{"sha": "abc"}]'),
        ):
            data = github._github_json_list("/commits")

        self.assertEqual(data[0]["sha"], "abc")

    def test_rate_limit_error(self):
        error = urllib.error.HTTPError("https://api.github.com", 403, "rate", {}, io.BytesIO(b""))
        with (
            patch.object(github.urllib.request, "urlopen", side_effect=error),
            self.assertRaisesRegex(VersionError, "请求受限"),
        ):
            github._github_json("/repos")

    def test_not_found_error(self):
        error = urllib.error.HTTPError(
            "https://api.github.com", 404, "missing", {}, io.BytesIO(b"")
        )
        with (
            patch.object(github.urllib.request, "urlopen", side_effect=error),
            self.assertRaisesRegex(VersionError, "找不到"),
        ):
            github._github_json("/repos")

    def test_network_error(self):
        with (
            patch.object(
                github.urllib.request,
                "urlopen",
                side_effect=urllib.error.URLError("refused"),
            ),
            self.assertRaisesRegex(VersionError, "无法连接 GitHub"),
        ):
            github._github_json("/repos")

    def test_invalid_json(self):
        with (
            patch.object(
                github.urllib.request,
                "urlopen",
                return_value=FakeResponse(b"not json"),
            ),
            self.assertRaisesRegex(VersionError, "无法解析"),
        ):
            github._github_json("/repos")


class FetchRemoteVersionsTests(unittest.TestCase):
    def test_annotated_tag_resolves_release_commit(self):
        release_commit = commit_json("b" * 40, message="release commit")
        latest_commit = commit_json("c" * 40, message="latest commit")
        responses = {
            "": {"default_branch": "release"},
            "/releases/latest": {
                "tag_name": "v2.8.0",
                "published_at": "2026-10-01T07:42:14Z",
            },
            "/git/ref/tags/v2.8.0": {"object": {"type": "tag", "sha": "tagsha"}},
            "/git/tags/tagsha": {"object": {"sha": "b" * 40}},
            f"/commits/{'b' * 40}": release_commit,
            "/commits?per_page=1&sha=release": [latest_commit],
        }

        with patch.object(github, "_github_payload", side_effect=responses.__getitem__):
            remote = github.fetch_remote_versions()

        self.assertEqual(remote.default_branch, "release")
        self.assertEqual(remote.release_tag, "v2.8.0")
        self.assertEqual(remote.release_published_at, "2026-10-01")
        self.assertEqual(remote.release_commit.sha, "b" * 40)
        self.assertEqual(remote.latest_commit.sha, "c" * 40)

    def test_lightweight_tag_uses_commit(self):
        responses = {
            "": {"default_branch": "release"},
            "/releases/latest": {"tag_name": "v2.8.0", "published_at": "2026-10-01"},
            "/git/ref/tags/v2.8.0": {"object": {"type": "commit", "sha": "b" * 40}},
            f"/commits/{'b' * 40}": commit_json("b" * 40),
            "/commits?per_page=1&sha=release": [commit_json("c" * 40)],
        }

        with patch.object(github, "_github_payload", side_effect=responses.__getitem__):
            remote = github.fetch_remote_versions()

        self.assertEqual(remote.release_commit.sha, "b" * 40)

    def test_missing_release_tag(self):
        with (
            patch.object(
                github,
                "_github_payload",
                side_effect=lambda path: {"default_branch": "release"} if path == "" else {},
            ),
            self.assertRaisesRegex(VersionError, "发行版"),
        ):
            github.fetch_remote_versions()


class ReadLocalVersionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "Luker"
        self.repo.mkdir()
        (self.repo / ".git").mkdir()
        (self.repo / "package.json").write_text('{"name":"@funnycups/luker"}', encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def which(name: str) -> str | None:
        if name == "git":
            return "git"
        if name in ("npm", "npm.cmd"):
            return "npm"
        return None

    HEAD = "a" * 40
    STATUS = ("status", "--porcelain=v2", "--branch", "--untracked-files=no", "--no-ahead-behind")
    DEFAULT = ("symbolic-ref", "--short", "refs/remotes/origin/HEAD")

    def read(self, *, branch="release", dirty=False, baseline=False):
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
        read = version.read_update_baseline if baseline else version.read_local_version
        with (
            patch.object(version.shutil, "which", side_effect=self.which),
            patch.object(git, "output", side_effect=lambda _repo, *args: outputs[args]) as output,
        ):
            local = read(str(self.repo))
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
                patch.object(version.shutil, "which", side_effect=self.which),
                patch.object(git, "output", return_value=status),
            ):
                self.assertTrue(version.read_local_version(str(self.repo)).error)
                with self.assertRaises(VersionError):
                    git.verify_checkout(self.repo, self.HEAD, "release")

    def test_missing_path(self):
        with patch.object(version.shutil, "which", side_effect=self.which):
            local = version.read_local_version("C:/missing/Luker")

        self.assertFalse(local.is_git_repo)
        self.assertIn("不存在", local.error)

    def test_non_git_directory(self):
        (self.repo / ".git").rmdir()
        with patch.object(version.shutil, "which", side_effect=self.which):
            local = version.read_local_version(str(self.repo))

        self.assertFalse(local.is_git_repo)
        self.assertIn("不是 Git 仓库", local.error)

    def test_git_missing(self):
        with patch.object(version.shutil, "which", return_value=None):
            local = version.read_local_version(str(self.repo))

        self.assertFalse(local.git_available)
        self.assertIn("未找到 Git", local.error)

    def test_path_mismatch(self):
        with (
            patch.object(version.shutil, "which", side_effect=self.which),
            patch.object(git, "output", side_effect=lambda *_args, **_kwargs: ""),
        ):
            local = version.read_local_version(str(self.repo), running_path="C:/Other")

        self.assertFalse(local.path_matches)


class CheckVersionsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.object(git, "check_fast_forward", return_value=version.BranchBase(None, False))
        )

    def test_invalid_release_tag_only_blocks_release_channel(self):
        for tag in ("latest", "v1.2.3-x.", "V1.2.3", "v1.2.3+build", "v2.0.0/other"):
            with (
                self.subTest(tag=tag),
                patch.object(version, "read_local_version", return_value=local_version()),
                patch.object(git, "output", return_value=""),
                patch.object(
                    github,
                    "fetch_remote_versions",
                    return_value=replace(remote_versions(), release_tag=tag),
                ),
                patch.object(git, "relation", return_value=("behind", 0, 1)),
            ):
                check = version.check_luker_versions("C:/Luker")
                self.assertFalse(check.release.actionable)
                self.assertIn("标签格式", check.release.status)
                self.assertTrue(check.commit.actionable)

    def test_same_release_and_tip_compare_only_once(self):
        remote = remote_versions()
        remote = replace(remote, latest_commit=remote.release_commit)
        with (
            patch.object(version, "read_local_version", return_value=local_version()),
            patch.object(git, "output", return_value=""),
            patch.object(github, "fetch_remote_versions", return_value=remote),
            patch.object(git, "relation", return_value=("behind", 0, 2)) as compare,
        ):
            check = version.check_luker_versions("C:/Luker")
        compare.assert_called_once()
        self.assertEqual((check.release.behind, check.commit.behind), (2, 2))

    def test_missing_origin_head_uses_luker_fallback(self):
        with patch.object(git, "output", side_effect=VersionError("missing")):
            self.assertEqual(git.default_branch(Path("repo")), "release")

    def test_only_default_branch_or_tagged_detached_head_is_manageable(self):
        for local, reason in (
            (local_version(branch="custom", current_tag="v2.9.0"), "自定义分支"),
            (local_version(default_branch="stable"), "origin/HEAD"),
            (local_version(branch="HEAD"), "版本标签"),
            (local_version(branch="HEAD", current_tag="snapshot, v3.1"), "版本标签"),
        ):
            with (
                self.subTest(local=local),
                patch.object(version, "read_local_version", return_value=local),
                patch.object(git, "output", return_value=local.current_tag or ""),
                patch.object(github, "fetch_remote_versions", return_value=remote_versions()),
                patch.object(git, "relation", return_value=("behind", 0, 2)),
            ):
                check = version.check_luker_versions(local.repo_path)
                for target in (check.release, check.commit):
                    self.assertFalse(target.actionable)
                    self.assertIn(reason, target.status)

    def test_fetch_can_supply_missing_version_tag_on_detached_head(self):
        local = local_version(branch="HEAD")
        with (
            patch.object(version, "read_local_version", return_value=local),
            patch.object(git, "output", side_effect=["", "note\nv2.7.0-rc.1"]),
            patch.object(github, "fetch_remote_versions", return_value=remote_versions()),
            patch.object(git, "relation", return_value=("behind", 0, 2)),
        ):
            check = version.check_luker_versions(local.repo_path)
        self.assertTrue(check.release.actionable)
        self.assertTrue(check.commit.actionable)

    def test_local_commits_block_even_an_explicit_release_downgrade(self):
        for relation in ("ahead", "diverged", "unknown"):
            with (
                self.subTest(relation=relation),
                patch.object(version, "read_local_version", return_value=local_version()),
                patch.object(git, "output", return_value=""),
                patch.object(github, "fetch_remote_versions", return_value=remote_versions()),
                patch.object(git, "relation", side_effect=[("ahead", 3, 0), (relation, 1, 0)]),
            ):
                check = version.check_luker_versions("C:/Luker")
                self.assertFalse(check.commit.actionable)
                self.assertFalse(check.release.actionable)
                self.assertIn("默认分支历史", check.release.status)

    def test_release_ahead_and_commit_behind(self):
        with (
            patch.object(version, "read_local_version", return_value=local_version()),
            patch.object(git, "output", return_value=""),
            patch.object(github, "fetch_remote_versions", return_value=remote_versions()),
            patch.object(
                git,
                "relation",
                side_effect=[("ahead", 75, 0), ("behind", 0, 77)],
            ),
        ):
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
        with (
            patch.object(version, "read_local_version", return_value=local_version()),
            patch.object(git, "output", return_value=""),
            patch.object(github, "fetch_remote_versions", return_value=remote_versions()),
            patch.object(
                git,
                "relation",
                side_effect=[("up_to_date", 0, 0), ("up_to_date", 0, 0)],
            ),
        ):
            check = version.check_luker_versions("C:/Luker")

        self.assertFalse(check.release.actionable)
        self.assertIn("已是最新发行版", check.release.status)
        self.assertFalse(check.commit.actionable)
        self.assertIn("已是最新提交", check.commit.status)

    def test_commit_ahead_is_not_actionable(self):
        with (
            patch.object(version, "read_local_version", return_value=local_version()),
            patch.object(git, "output", return_value=""),
            patch.object(github, "fetch_remote_versions", return_value=remote_versions()),
            patch.object(
                git,
                "relation",
                side_effect=[("behind", 0, 2), ("ahead", 3, 0)],
            ),
        ):
            check = version.check_luker_versions("C:/Luker")

        self.assertFalse(check.commit.actionable)
        self.assertIn("当前领先", check.commit.status)

    def test_local_blockers_disable_updates(self):
        dirty = local_version(dirty=True)
        with (
            patch.object(version, "read_local_version", return_value=dirty),
            patch.object(git, "output", return_value=""),
            patch.object(github, "fetch_remote_versions", return_value=remote_versions()),
            patch.object(git, "relation", return_value=("behind", 0, 1)),
        ):
            check = version.check_luker_versions("C:/Luker")

        self.assertFalse(check.release.actionable)
        self.assertFalse(check.commit.actionable)
        self.assertIn("未提交", check.release.status)

    def test_missing_npm_disables_updates(self):
        no_npm = local_version(npm_available=False)
        with (
            patch.object(version, "read_local_version", return_value=no_npm),
            patch.object(git, "output", return_value=""),
            patch.object(github, "fetch_remote_versions", return_value=remote_versions()),
            patch.object(git, "relation", return_value=("behind", 0, 1)),
        ):
            check = version.check_luker_versions("C:/Luker")

        self.assertFalse(check.commit.actionable)
        self.assertIn("npm", check.commit.status)

    def test_path_mismatch_disables_updates(self):
        mismatch = local_version(path_matches=False)
        with (
            patch.object(version, "read_local_version", return_value=mismatch),
            patch.object(git, "output", return_value=""),
            patch.object(github, "fetch_remote_versions", return_value=remote_versions()),
            patch.object(git, "relation", return_value=("behind", 0, 1)),
        ):
            check = version.check_luker_versions("C:/Luker")

        self.assertFalse(check.release.actionable)
        self.assertIn("路径", check.release.status)

    def test_fetch_failure_still_returns_remote_info(self):
        with (
            patch.object(version, "read_local_version", return_value=local_version()),
            patch.object(
                git,
                "output",
                side_effect=VersionError("git fetch failed"),
            ),
            patch.object(github, "fetch_remote_versions", return_value=remote_versions()),
            patch.object(git, "relation", return_value=("unknown", 0, 0)),
        ):
            check = version.check_luker_versions("C:/Luker")

        self.assertEqual(check.error, "git fetch failed")
        self.assertFalse(check.release.actionable)
        self.assertIn("Git 更新失败", check.release.status)

    def test_api_failure_returns_error_without_targets(self):
        with (
            patch.object(version, "read_local_version", return_value=local_version()),
            patch.object(git, "output", return_value=""),
            patch.object(
                github,
                "fetch_remote_versions",
                side_effect=VersionError("api failed"),
            ),
        ):
            check = version.check_luker_versions("C:/Luker")

        self.assertIsNone(check.release)
        self.assertIsNone(check.commit)
        self.assertEqual(check.error, "api failed")

    def test_local_error_skips_remote_checks(self):
        broken = local_version(is_git_repo=False, error="not a repo")
        with (
            patch.object(version, "read_local_version", return_value=broken),
            patch.object(github, "fetch_remote_versions") as remote,
        ):
            check = version.check_luker_versions("C:/Luker")

        remote.assert_not_called()
        self.assertEqual(check.error, "not a repo")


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
        self.npm = self.enterContext(patch.object(npm_service, "install"))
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

    def prepare(self, target=None, *, downgrade=False, actionable=True):
        remote = remote_versions()
        release = version._release_target(
            self.original,
            remote,
            "ahead" if downgrade else "behind",
            1,
            1,
            None,
            branch_relation="behind",
        )
        check = version.VersionCheck(
            self.original.repo_path,
            self.original,
            replace(release, actionable=actionable),
            version._commit_target(self.original, remote, "behind", 0, 1, None),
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

    def test_checkout_rejection_leaves_original_alone(self):
        def reject(repo, *args, **kwargs):
            if args[0] == "checkout":
                raise VersionError("checkout failed")
            return self.git(repo, *args, **kwargs)

        with patch.object(git, "output", side_effect=reject):
            result = self.apply()
        self.assertFalse(result.success)
        self.assertFalse(result.rolled_back)
        self.assertFalse(result.code_changed)
        self.assertFalse(result.manual_recovery)
        self.assertIn("checkout failed", result.message)
        self.assertFalse(any(call[0] in ("switch", "reset") for call in self.calls))
        self.npm.assert_not_called()

    def test_checkout_rejection_with_new_edits_never_resets(self):
        def reject(repo, *args, **kwargs):
            if args[0] == "checkout":
                self.dirty = True
                raise VersionError("checkout failed")
            return self.git(repo, *args, **kwargs)

        with patch.object(git, "output", side_effect=reject):
            result = self.apply()
        self.assertTrue(result.manual_recovery)
        self.assertFalse(any(call[0] in ("switch", "reset") for call in self.calls))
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
        self.assertFalse(any(call[0] == "checkout" for call in self.calls))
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
                self.assertFalse(
                    any(call[0] in ("checkout", "switch", "reset") for call in self.calls)
                )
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
        self.assertFalse(any(call[0] == "reset" for call in self.calls))

    def test_detached_head_restored_without_moving_a_branch(self):
        self.branch = "(detached)"
        self.npm.side_effect = [VersionError("npm failed"), None]
        self.original = local_version(branch="HEAD", current_tag="v2.7.0")
        result = self.apply()
        self.assertTrue(result.rolled_back)
        self.assertEqual((self.head, self.branch), (self.OLD_HEAD, "(detached)"))
        self.assertFalse(any(call[0] in ("reset", "switch") for call in self.calls))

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
        self.assertFalse(any(call[0] in ("reset", "switch") for call in self.calls))
        self.npm.assert_called_once()

    def test_edits_during_npm_prevent_rollback_and_reinstall(self):
        def edit(_repo, **_kwargs):
            self.dirty = True
            raise VersionError("npm failed")

        self.npm.side_effect = edit
        result = self.apply()
        self.assertFalse(result.rolled_back)
        self.assertIn("未提交", result.message)
        self.assertFalse(any(call[0] in ("reset", "switch") for call in self.calls))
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
        self.assertFalse(any(call[0] == "checkout" for call in self.calls))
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

    def test_dirty_worktree_is_rejected_before_git(self):
        self.original = local_version(dirty=True)
        with self.assertRaisesRegex(VersionError, "未提交"):
            self.prepare()
        self.assertEqual(self.calls, [])

    def test_missing_npm_is_rejected_before_git(self):
        self.original = local_version(npm_available=False)
        with self.assertRaisesRegex(VersionError, "npm"):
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
        self.assertFalse(any(call[0] == "checkout" for call in self.calls))

    def test_local_tag_mismatch_blocks_before_stop(self):
        self.tag_sha = "c" * 40
        with self.assertRaisesRegex(VersionError, "本地标签"):
            self.prepare()
        self.assertFalse(any(call[0] in ("tag", "checkout") for call in self.calls))

    def test_tag_rechecked_after_stop_before_checkout(self):
        plan = self.prepare()
        self.tag_sha = self.OLD_HEAD
        result = version.apply_luker_update(plan, ensure_idle=self.ensure_idle)
        self.assertTrue(result.manual_recovery)
        self.assertIn("本地标签", result.message)
        self.assertFalse(any(call[0] == "checkout" for call in self.calls))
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
        self.assertFalse(any(call[0] == "checkout" for call in self.calls))
        self.npm.assert_not_called()


class FakeNpmProcess:
    def __init__(
        self,
        returncode: int = 0,
        stdout: str = "",
        stderr: str = "",
        *,
        timeout_once: bool = False,
    ) -> None:
        self.pid = 4242
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.timeout_once = timeout_once
        self.communicate_calls = 0
        self.killed = False

    def communicate(self, timeout: int | None = None):
        self.communicate_calls += 1
        if self.timeout_once and self.communicate_calls == 1:
            raise subprocess.TimeoutExpired(["npm"], timeout)
        return self.stdout, self.stderr

    def kill(self) -> None:
        self.killed = True


class RunNpmTests(unittest.TestCase):
    def test_storage_install_rechecks_exclusive_access(self):
        guard = Mock(side_effect=VersionError("外部实例"))
        with (
            patch.object(npm_service, "executable", return_value="npm.cmd"),
            patch.object(npm_service, "_needs_storage_install", return_value=True),
            patch.object(npm_service, "_run_npm_process", return_value=completed()) as run,
            self.assertRaisesRegex(VersionError, "外部实例"),
        ):
            npm_service.install(Path("C:/Luker"), before_storage=guard)
        run.assert_called_once()
        guard.assert_called_once()

    def test_install_args_match_release_start_bat(self):
        self.assertEqual(
            npm_service.NPM_INSTALL_ARGS,
            (
                "install",
                "--no-save",
                "--no-audit",
                "--no-fund",
                "--loglevel=error",
                "--no-progress",
                "--omit=dev",
                "--ignore-scripts",
            ),
        )

    def test_uses_resolved_npm_path(self):
        process = FakeNpmProcess()
        npm = "C:/Program Files/nodejs/npm.CMD"
        with (
            patch.object(npm_service, "executable", return_value=npm),
            patch.object(npm_service, "_needs_storage_install", return_value=False),
            patch.object(npm_service.subprocess, "Popen", return_value=process) as popen,
        ):
            npm_service.install(Path("C:/Luker"), before_storage=Mock())

        command = popen.call_args.args[0]
        self.assertEqual(command[0], npm)
        self.assertEqual(command[1], "install")
        self.assertNotIn("cmd", [part.lower() for part in command])
        self.assertIn("--omit=dev", command)
        self.assertIn("--ignore-scripts", command)
        self.assertEqual(Path(popen.call_args.kwargs["cwd"]), Path("C:/Luker"))

    def test_sets_production_node_env_for_npm_install(self):
        process = FakeNpmProcess()
        with (
            patch.dict(os.environ, LUKER_TEST_SENTINEL="1", GIT_WORK_TREE="other"),
            patch.object(npm_service, "executable", return_value="npm.cmd"),
            patch.object(npm_service, "_needs_storage_install", return_value=False),
            patch.object(npm_service.subprocess, "Popen", return_value=process) as popen,
        ):
            npm_service.install(Path("C:/Luker"), before_storage=Mock())

        env = popen.call_args.kwargs["env"]
        self.assertEqual(env["NODE_ENV"], "production")
        self.assertEqual(env["LUKER_TEST_SENTINEL"], "1")
        self.assertIsNone(env.get("GIT_WORK_TREE"))

    def test_failure_raises(self):
        process = FakeNpmProcess(returncode=1, stderr="boom")
        with (
            patch.object(npm_service, "executable", return_value="npm.cmd"),
            patch.object(npm_service.subprocess, "Popen", return_value=process),
            self.assertRaisesRegex(VersionError, "npm install 失败"),
        ):
            npm_service.install(Path("C:/Luker"), before_storage=Mock())

    def test_needs_storage_install_checks_native_module_path(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            self.assertTrue(npm_service._needs_storage_install(repo))
            native = repo / npm_service.SQLITE_NATIVE_PATH
            native.parent.mkdir(parents=True)
            native.write_bytes(b"")
            self.assertFalse(npm_service._needs_storage_install(repo))

    def test_runs_storage_install_when_native_module_missing(self):
        with (
            patch.object(npm_service, "executable", return_value="npm.cmd"),
            patch.object(npm_service, "_needs_storage_install", return_value=True),
            patch.object(
                npm_service,
                "_run_npm_process",
                side_effect=[completed(), completed()],
            ) as run,
        ):
            npm_service.install(Path("C:/Luker"), before_storage=Mock())

        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0].args[0][1], "install")
        self.assertEqual(
            run.call_args_list[1].args[0][1:],
            ["run", "storage:install-sqlite"],
        )
        self.assertEqual(run.call_args_list[1].kwargs["env"]["NODE_ENV"], "production")

    def test_skips_storage_install_when_native_module_present(self):
        with (
            patch.object(npm_service, "executable", return_value="npm.cmd"),
            patch.object(npm_service, "_needs_storage_install", return_value=False),
            patch.object(npm_service, "_run_npm_process", return_value=completed()) as run,
        ):
            npm_service.install(Path("C:/Luker"), before_storage=Mock())

        run.assert_called_once()

    def test_storage_install_failure_raises(self):
        with (
            patch.object(npm_service, "executable", return_value="npm.cmd"),
            patch.object(npm_service, "_needs_storage_install", return_value=True),
            patch.object(
                npm_service,
                "_run_npm_process",
                side_effect=[
                    completed(),
                    completed(returncode=1, stderr="sqlite boom"),
                ],
            ),
            self.assertRaisesRegex(VersionError, "SQLite 存储扩展安装失败"),
        ):
            npm_service.install(Path("C:/Luker"), before_storage=Mock())

    def test_timeout_kills_process_tree(self):
        process = FakeNpmProcess(timeout_once=True)
        with (
            patch.object(npm_service, "executable", return_value="npm.cmd"),
            patch.object(npm_service.subprocess, "Popen", return_value=process),
            patch.object(npm_service, "_terminate_process_tree") as terminate,
            self.assertRaisesRegex(VersionError, "超时"),
        ):
            npm_service.install(Path("C:/Luker"), before_storage=Mock())

        terminate.assert_called_once_with(process.pid)
        self.assertEqual(process.communicate_calls, 2)

    def test_terminate_process_tree_uses_taskkill(self):
        with (
            patch.object(
                npm_service.shutil,
                "which",
                return_value="C:/Windows/System32/taskkill.exe",
            ),
            patch.object(npm_service.subprocess, "run", return_value=completed()) as run,
        ):
            npm_service._terminate_process_tree(1234)

        command = run.call_args.args[0]
        self.assertIn("/T", command)
        self.assertIn("/F", command)
        self.assertIn("1234", command)

    def test_missing_npm_raises(self):
        with (
            patch.object(npm_service, "executable", return_value=None),
            self.assertRaisesRegex(VersionError, "未找到 npm"),
        ):
            npm_service.install(Path("C:/Luker"), before_storage=Mock())

    def test_popen_missing_raises(self):
        with (
            patch.object(npm_service, "executable", return_value="npm.cmd"),
            patch.object(
                npm_service.subprocess,
                "Popen",
                side_effect=FileNotFoundError("missing"),
            ),
            self.assertRaisesRegex(VersionError, "未找到 npm"),
        ):
            npm_service.install(Path("C:/Luker"), before_storage=Mock())


class NpmTerminationTests(unittest.TestCase):
    def test_unconfirmed_process_tree_stop_requires_manual_recovery(self):
        process = FakeNpmProcess(timeout_once=True)
        with (
            patch.object(npm_service.subprocess, "Popen", return_value=process),
            patch.object(npm_service.shutil, "which", return_value=None),
            patch.object(npm_service.psutil, "Process") as parent,
            patch.object(
                npm_service.psutil, "wait_procs", return_value=([], [parent.return_value])
            ),
            self.assertRaisesRegex(npm_service.UnsafeRecovery, "无法确认"),
        ):
            npm_service._run_npm_process(["npm"], Path("C:/Luker"))


class SamePathTests(unittest.TestCase):
    def test_same_path_with_mixed_separators(self):
        self.assertTrue(same_path("C:/Luker", "C:\\Luker"))

    def test_different_paths(self):
        self.assertFalse(same_path("C:/Luker", "C:/Other"))


if __name__ == "__main__":
    unittest.main()
