"""Git 命令、工作区状态和分支历史。只在指定仓库内操作。"""

import os
import subprocess
from pathlib import Path

from luker_launcher.paths import same_path
from luker_launcher.services.version_models import (
    DEFAULT_BRANCH,
    BranchBase,
    LocalVersion,
    Relation,
    VersionError,
    is_valid_commit_sha,
)

GIT_TIMEOUT = 60
GIT_FETCH_TIMEOUT = 120
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# 参照 git rev-parse --local-env-vars。保留全局配置、代理和协议限制。
_REPOSITORY_ENV = {
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_IMPLICIT_WORK_TREE",
    "GIT_COMMON_DIR",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_GRAFT_FILE",
    "GIT_SHALLOW_FILE",
    "GIT_REPLACE_REF_BASE",
    "GIT_NAMESPACE",
    "GIT_PREFIX",
    "GIT_CONFIG",
    "GIT_CONFIG_PARAMETERS",
    "GIT_CONFIG_COUNT",
}


def repository_environment() -> dict[str, str]:
    """Git 和 npm 子进程不能继承启动器所在仓库的工作区或索引。"""
    return {
        name: value
        for name, value in os.environ.items()
        if name not in _REPOSITORY_ENV
        and not name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
    }


def _run(
    command: list[str],
    *,
    timeout: int,
    env: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
            env=env,
            check=False,
        )
    except FileNotFoundError as error:
        raise VersionError(f"未找到 {command[0]}，请先安装") from error
    except subprocess.TimeoutExpired as error:
        raise VersionError(f"{command[0]} 操作超时") from error
    except OSError as error:
        raise VersionError(f"执行 {command[0]} 失败：{error}") from error


def _looks_like_proxy_error(stderr: str) -> bool:
    text = stderr.lower()
    markers = (
        "proxy",
        "could not connect",
        "failed to connect",
        "connection refused",
        "couldn't connect",
    )
    return any(marker in text for marker in markers)


def run(
    repo: Path,
    *args: str,
    timeout: int = GIT_TIMEOUT,
    network: bool = False,
) -> subprocess.CompletedProcess[str]:
    # 子目录的 .git 损坏或消失时，禁止 Git 向上寻找另一份工作区。
    env = repository_environment()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_CEILING_DIRECTORIES"] = str(repo.absolute().parent)
    result = _run(["git", "-C", str(repo), *args], timeout=timeout, env=env)
    if network and result.returncode != 0 and _looks_like_proxy_error(result.stderr):
        # 用户的 Git 代理失效时，仅对本次网络操作绕过代理，不修改全局配置
        result = _run(
            ["git", "-c", "http.proxy=", "-c", "https.proxy=", "-C", str(repo), *args],
            timeout=timeout,
            env=env,
        )
    return result


def output(repo: Path, *args: str, timeout: int = GIT_TIMEOUT, network: bool = False) -> str:
    result = run(repo, *args, timeout=timeout, network=network)
    if result.returncode != 0:
        raise VersionError.command_failed("Git 操作失败", result.stderr or result.stdout)
    return result.stdout.strip()


def fetch(repo: Path, *args: str) -> None:
    output(repo, "fetch", *args, timeout=GIT_FETCH_TIMEOUT, network=True)


def is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    result = run(repo, "merge-base", "--is-ancestor", ancestor, descendant)
    if result.returncode == 0:
        return True
    if result.returncode == 1:
        return False
    raise VersionError.command_failed("Git 比较提交失败", result.stderr or result.stdout)


def relation(repo: Path, head: str, target: str) -> tuple[Relation, int, int]:
    """一次统计两侧独有的提交数。执行更新前仍需单独验证祖先关系。"""
    if not head or not target:
        return "unknown", 0, 0
    if head == target:
        return "up_to_date", 0, 0
    try:
        counts = output(repo, "rev-list", "--left-right", "--count", f"{head}...{target}", "--")
        ahead, behind = map(int, counts.split())
    except (VersionError, ValueError):
        return "unknown", 0, 0
    if ahead < 0 or behind < 0 or ahead == behind == 0:
        return "unknown", 0, 0
    if ahead and behind:
        return "diverged", 0, 0
    return ("ahead" if ahead else "behind"), ahead, behind


def status(repo: Path) -> tuple[str, str, bool]:
    """同一次 status 读取完整提交号、分支和已跟踪文件的改动。"""
    raw = output(
        repo, "status", "--porcelain=v2", "--branch", "--untracked-files=no", "--no-ahead-behind"
    )
    head = branch = ""
    dirty = False
    for line in raw.splitlines():
        if line.startswith("# branch.oid "):
            head = line.removeprefix("# branch.oid ")
        elif line.startswith("# branch.head "):
            branch = line.removeprefix("# branch.head ")
        elif not line.startswith("# "):
            dirty = True
    if not is_valid_commit_sha(head) or not branch or branch in ("(unknown)", "HEAD"):
        raise VersionError("无法确认当前 Git 提交或分支，请检查仓库")
    if branch == "(detached)":
        # 同名本地分支也会输出 (detached)，不能误认成分离头。
        if output(repo, "rev-parse", "--symbolic-full-name", "HEAD") != "HEAD":
            raise VersionError("无法确认分离的 HEAD，请检查当前分支")
        branch = "HEAD"
    return head, branch, dirty


def verify_checkout(repo: Path, head: str, branch: str) -> None:
    actual_head, actual_branch, dirty = status(repo)
    if dirty:
        raise VersionError("检测到未提交的修改，已保留工作区")
    if (actual_head, actual_branch) != (head, branch):
        raise VersionError("当前提交或分支已变化，请重新检查更新")


def tags_at(repo: Path, head: str) -> str | None:
    return ", ".join(output(repo, "tag", "--points-at", head).splitlines()) or None


def default_branch(repo: Path) -> str:
    """沿用 Luker 对 origin/HEAD 缺失的处理，不改写本地远端配置。"""
    try:
        ref = output(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    except VersionError:
        return DEFAULT_BRANCH
    return ref.removeprefix("origin/") or DEFAULT_BRANCH


def branch_base(repo: Path, name: str, target_sha: str) -> BranchBase:
    """一次读取两个精确引用，避免将同名前缀的子分支误当默认分支。"""
    local_ref = f"refs/heads/{name}"
    origin_ref = f"refs/remotes/origin/{name}"
    rows = output(
        repo,
        "for-each-ref",
        "--format=%(refname)%00%(objectname)%00%(upstream)%00%(worktreepath)%00%(symref)",
        local_ref,
        origin_ref,
    )
    base = BranchBase(None, False)
    remote_head = None
    for row in rows.splitlines():
        ref, head, upstream, worktree, symbolic = row.split("\0")
        if ref == origin_ref:
            remote_head = head
        elif ref == local_ref:
            if symbolic or (upstream and upstream != origin_ref):
                raise VersionError(f"默认分支 {name} 指向其他引用或上游，已保留原状")
            if worktree and not same_path(worktree, str(repo)):
                raise VersionError(f"默认分支 {name} 正由其他工作树使用")
            base = BranchBase(head, bool(upstream))
    if remote_head != target_sha:
        raise VersionError(f"远端跟踪分支 origin/{name} 与目标不一致，请重新检查更新")
    return base


def check_fast_forward(repo: Path, local: LocalVersion, target_sha: str) -> BranchBase:
    base = branch_base(repo, local.default_branch, target_sha)
    # 已比较当前 HEAD 与目标。分离头下的本地默认分支可能停在另一个提交。
    if (
        base.head
        and base.head not in (local.head, target_sha)
        and not is_ancestor(repo, base.head, target_sha)
    ):
        raise VersionError(f"本地 {local.default_branch} 有额外提交或已分叉，无法快进")
    return base
