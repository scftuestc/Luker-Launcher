"""版本服务、更新协调器和设置页共用的版本数据。"""

from dataclasses import replace

from luker_launcher.services.github import RemoteVersions
from luker_launcher.services.version_models import CommitInfo, LocalVersion, TargetInfo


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
        dirty=False,
        path_matches=True,
    )
    return replace(base, **overrides)


def remote_versions() -> RemoteVersions:
    return RemoteVersions(
        default_branch="release",
        release_tag="v2.8.0",
        release_published_at="2026-10-01",
        release_commit=CommitInfo("b" * 40, "2026-10-01"),
        latest_commit=CommitInfo("c" * 40, "2026-10-26"),
    )


def remote_targets() -> tuple[TargetInfo, TargetInfo]:
    """两个渠道均可更新，且指向不同提交，便于验证渠道选择。"""
    remote = remote_versions()
    release = TargetInfo(
        kind="release",
        label=remote.release_tag,
        tag=remote.release_tag,
        branch=None,
        published_at=remote.release_published_at,
        commit=remote.release_commit,
        relation="behind",
        ahead=0,
        behind=3,
        actionable=True,
        downgrade=False,
        status="有新发行版",
    )
    commit = replace(
        release,
        kind="commit",
        label="最新提交 ccccccc",
        tag=None,
        branch=remote.default_branch,
        published_at="",
        commit=remote.latest_commit,
        behind=2,
        status="有新提交",
    )
    return release, commit
