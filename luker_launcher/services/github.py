"""从 GitHub API 读取 Luker 默认分支、最新发行版和最新提交。"""

import contextlib
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from luker_launcher.services.version_models import (
    DEFAULT_BRANCH,
    CommitInfo,
    VersionError,
    is_valid_commit_sha,
)

LUKER_REPO = "funnycups/Luker"
API_ROOT = f"https://api.github.com/repos/{LUKER_REPO}"
USER_AGENT = "Luker-Launcher"
GITHUB_TIMEOUT = 8
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class RemoteVersions:
    default_branch: str
    release_tag: str
    release_published_at: str
    release_commit: CommitInfo
    latest_commit: CommitInfo


def _commit_from_api(data: object) -> CommitInfo:
    if not isinstance(data, dict):
        raise VersionError("GitHub 提交数据格式异常")
    try:
        sha = data["sha"]
        if not is_valid_commit_sha(sha):
            raise ValueError
        commit = data["commit"]
        if not isinstance(commit, dict):
            raise TypeError
        date = str(commit["committer"]["date"])[:10]
    except (KeyError, TypeError, ValueError) as error:
        raise VersionError("GitHub 提交数据格式异常") from error
    return CommitInfo(sha=sha, date=date)


def _github_payload(path: str) -> Any:
    request = urllib.request.Request(
        API_ROOT + path,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=GITHUB_TIMEOUT) as response:
            payload = response.read(MAX_RESPONSE_BYTES)
    except urllib.error.HTTPError as error:
        with contextlib.suppress(Exception):
            error.close()
        if error.code in (403, 429):
            raise VersionError("GitHub API 请求受限，请稍后再试") from error
        if error.code == 404:
            raise VersionError("GitHub 上找不到 Luker 的版本信息") from error
        raise VersionError(f"GitHub API 返回 {error.code}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise VersionError(f"无法连接 GitHub：{error}") from error

    try:
        return json.loads(payload)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise VersionError("GitHub API 返回了无法解析的数据") from error


def _github_json(path: str) -> dict[str, Any]:
    data = _github_payload(path)
    if not isinstance(data, dict):
        raise VersionError("GitHub API 返回了意外的数据结构")
    return data


def _github_json_list(path: str) -> list[Any]:
    data = _github_payload(path)
    if not isinstance(data, list):
        raise VersionError("GitHub API 返回了意外的数据结构")
    return data


def fetch_remote_versions() -> RemoteVersions:
    repo_data = _github_json("")
    default_branch = repo_data.get("default_branch") or DEFAULT_BRANCH
    if not isinstance(default_branch, str):
        raise VersionError("GitHub 仓库信息缺少默认分支")

    release_data = _github_json("/releases/latest")
    release_tag = release_data.get("tag_name")
    if not isinstance(release_tag, str) or not release_tag:
        raise VersionError("GitHub 上没有可用的 Luker 发行版")
    published_at = str(release_data.get("published_at") or "")[:10]

    encoded_tag = urllib.parse.quote(release_tag, safe="")
    ref_data = _github_json(f"/git/ref/tags/{encoded_tag}")
    ref_object = ref_data.get("object")
    if not isinstance(ref_object, dict):
        raise VersionError("GitHub 标签数据格式异常")
    object_type = ref_object.get("type")
    object_sha = ref_object.get("sha")
    if not isinstance(object_sha, str):
        raise VersionError("GitHub 标签数据缺少提交")

    if object_type == "tag":
        tag_data = _github_json(f"/git/tags/{object_sha}")
        tag_target = tag_data.get("object")
        if not isinstance(tag_target, dict):
            raise VersionError("GitHub 标签目标格式异常")
        release_commit_sha = tag_target.get("sha")
        if not isinstance(release_commit_sha, str):
            raise VersionError("GitHub 标签没有指向有效提交")
    else:
        release_commit_sha = object_sha

    release_commit = _commit_from_api(_github_json(f"/commits/{release_commit_sha}"))

    encoded_branch = urllib.parse.quote(default_branch, safe="")
    latest_data = _github_json_list(f"/commits?per_page=1&sha={encoded_branch}")
    if not latest_data:
        raise VersionError("GitHub 上没有可用的 Luker 提交")
    latest_commit = _commit_from_api(latest_data[0])

    return RemoteVersions(
        default_branch=default_branch,
        release_tag=release_tag,
        release_published_at=published_at,
        release_commit=release_commit,
        latest_commit=latest_commit,
    )
