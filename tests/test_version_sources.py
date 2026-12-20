"""Git 命令与 GitHub 版本来源的离线测试。"""

import io
import os
import subprocess
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from luker_launcher.services import git, github
from luker_launcher.services.version_models import CommitInfo, VersionError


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

    def test_missing_origin_head_uses_luker_fallback(self):
        with patch.object(git, "output", side_effect=VersionError("missing")):
            self.assertEqual(git.default_branch(Path("repo")), "release")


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


class GithubJsonTests(unittest.TestCase):
    def test_reads_json_and_sets_headers(self):
        with patch.object(
            github.urllib.request,
            "urlopen",
            return_value=io.BytesIO(b'{"default_branch": "release"}'),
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
            return_value=io.BytesIO(b'[{"sha": "abc"}]'),
        ):
            data = github._github_json_list("/commits")

        self.assertEqual(data[0]["sha"], "abc")

    def test_http_errors_explain_the_cause(self):
        for code, message in ((403, "请求受限"), (404, "找不到")):
            error = urllib.error.HTTPError("https://api.github.com", code, "", {}, io.BytesIO())
            with (
                self.subTest(code=code),
                patch.object(github.urllib.request, "urlopen", side_effect=error),
                self.assertRaisesRegex(VersionError, message),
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
                return_value=io.BytesIO(b"not json"),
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


if __name__ == "__main__":
    unittest.main()
