"""检查 Luker 更新渠道，准备并执行可回滚的更新计划。"""

import logging
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from luker_launcher.services import github, npm
from luker_launcher.services.version_models import (
    DEFAULT_BRANCH,
    BranchBase,
    LocalVersion,
    Relation,
    TargetInfo,
    UnsafeRecovery,
    UpdatePlan,
    UpdateResult,
    UpdateTarget,
    VersionCheck,
    VersionError,
    is_valid_commit_sha,
)

logger = logging.getLogger(__name__)

# 与 Luker src/util.js 的 gitManageable 判定一致。
VERSION_TAG = re.compile(r"v?[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?")
# 更新目标还需通过 updater.js 的校验，预发布标识中不能有空段。
RELEASE_TAG = re.compile(r"v?[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?")
GIT_TIMEOUT = 60
GIT_FETCH_TIMEOUT = 120
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _run(
    command: list[str],
    *,
    cwd: Path | None = None,
    timeout: int,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            cwd=str(cwd) if cwd is not None else None,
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


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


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


def _git(
    repo: Path,
    *args: str,
    timeout: int = GIT_TIMEOUT,
    network: bool = False,
) -> subprocess.CompletedProcess[str]:
    env = _git_env()
    result = _run(["git", "-C", str(repo), *args], timeout=timeout, env=env)
    if network and result.returncode != 0 and _looks_like_proxy_error(result.stderr):
        # 用户的 Git 代理失效时，仅对本次网络操作绕过代理，不修改全局配置
        env = _git_env()
        result = _run(
            ["git", "-c", "http.proxy=", "-c", "https.proxy=", "-C", str(repo), *args],
            timeout=timeout,
            env=env,
        )
    return result


def _git_output(repo: Path, *args: str, timeout: int = GIT_TIMEOUT, network: bool = False) -> str:
    result = _git(repo, *args, timeout=timeout, network=network)
    if result.returncode != 0:
        raise VersionError.command_failed("Git 操作失败", result.stderr or result.stdout)
    return result.stdout.strip()


def _is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    result = _git(repo, "merge-base", "--is-ancestor", ancestor, descendant)
    if result.returncode == 0:
        return True
    if result.returncode == 1:
        return False
    raise VersionError.command_failed("Git 比较提交失败", result.stderr or result.stdout)


def _count_commits(repo: Path, revision_range: str) -> int:
    try:
        return int(_git_output(repo, "rev-list", "--count", revision_range))
    except ValueError as error:
        raise VersionError("Git 提交数量格式异常") from error


def _relation(repo: Path, head: str, target: str) -> tuple[Relation, int, int]:
    if not head or not target:
        return "unknown", 0, 0
    if head == target:
        return "up_to_date", 0, 0
    try:
        if _is_ancestor(repo, target, head):
            return "ahead", _count_commits(repo, f"{target}..{head}"), 0
        if _is_ancestor(repo, head, target):
            return "behind", 0, _count_commits(repo, f"{head}..{target}")
    except VersionError:
        return "unknown", 0, 0
    return "diverged", 0, 0


def same_path(first: str, second: str) -> bool:
    try:
        return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))
    except OSError:
        return first == second


def _default_branch(repo: Path) -> str:
    """沿用 Luker 对 origin/HEAD 缺失的处理，不改写本地远端配置。"""
    try:
        ref = _git_output(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    except VersionError:
        return DEFAULT_BRANCH
    return ref.removeprefix("origin/") or DEFAULT_BRANCH


def read_local_version(
    repo_path: str | None,
    running_path: str | None = None,
) -> LocalVersion:
    """读取本地 Luker 的 Git 信息；不访问网络。"""
    path = Path(repo_path) if repo_path else None
    git_available = shutil.which("git") is not None
    npm_available = npm.executable() is not None
    is_git_repo = bool(path is not None and path.is_dir() and (path / ".git").exists())
    path_matches = running_path is None or not repo_path or same_path(repo_path, running_path)
    local = LocalVersion(
        repo_path=str(path) if path is not None else "",
        git_available=git_available,
        npm_available=npm_available,
        is_git_repo=is_git_repo,
        path_matches=path_matches,
    )

    if not repo_path:
        return replace(local, error="未配置 Luker 路径")
    if path is None or not path.is_dir():
        return replace(local, error="Luker 路径不存在")
    if not git_available:
        return replace(local, error="未找到 Git，请先安装 Git")
    if not is_git_repo:
        return replace(local, error="当前 Luker 目录不是 Git 仓库")

    try:
        head = _git_output(path, "rev-parse", "HEAD")
        short_head = _git_output(path, "rev-parse", "--short", "HEAD")
        try:
            describe = _git_output(path, "describe", "--tags", "--always", "--dirty")
        except VersionError:
            describe = short_head
        branch = _git_output(path, "rev-parse", "--abbrev-ref", "HEAD")
        date = _git_output(path, "log", "-1", "--format=%ci")[:10]
        subject = _git_output(path, "log", "-1", "--format=%s")
        tags = _git_output(path, "tag", "--points-at", "HEAD").splitlines()
        status = _git_output(path, "status", "--porcelain", "--untracked-files=no")
    except VersionError as error:
        return replace(local, error=str(error))

    return replace(
        local,
        describe=describe,
        branch=branch,
        head=head,
        short_head=short_head,
        date=date,
        subject=subject,
        current_tag=", ".join(tags) if tags else None,
        default_branch=_default_branch(path),
        dirty=bool(status.strip()),
    )


def _channel_error(local: LocalVersion, default_branch: str) -> str | None:
    if not default_branch or default_branch == "HEAD" or default_branch.startswith("-"):
        return "默认分支名称无效，请重新检查更新"
    if local.default_branch != default_branch:
        return f"本地默认分支与 GitHub 不一致，请核对 origin/HEAD 和 {default_branch}"
    if local.branch == default_branch:
        return None
    if local.branch != "HEAD":
        return f"当前为自定义分支 {local.branch}，请先切回默认分支 {default_branch}"
    # Git 引用名不含空格，逐个判断同一提交上的多个标签。
    if not any(VERSION_TAG.fullmatch(tag) for tag in (local.current_tag or "").split(", ")):
        return f"当前分离的 HEAD 没有有效版本标签，请先切回默认分支 {default_branch}"
    return None


def _blockers(
    local: LocalVersion, default_branch: str, git_error: str | None, relation: Relation
) -> list[str]:
    blockers: list[str] = []
    if reason := _channel_error(local, default_branch):
        blockers.append(reason)
    if local.dirty:
        blockers.append("工作区有未提交的修改")
    if not local.npm_available:
        blockers.append("未找到 npm，无法安装依赖")
    if not local.path_matches:
        blockers.append("Luker 路径已更改，请先重启应用新路径")
    if git_error:
        blockers.append("Git 更新失败")
    if relation == "unknown" and not git_error:
        blockers.append("无法比较本地与目标提交")
    return blockers


def _release_target(
    local: LocalVersion,
    remote: github.RemoteVersions,
    relation: Relation,
    ahead: int,
    behind: int,
    git_error: str | None,
    *,
    branch_relation: Relation,
) -> TargetInfo:
    tag = remote.release_tag
    if relation == "up_to_date":
        status = f"已是最新发行版 {tag}"
        base_actionable = False
    elif relation == "ahead":
        status = f"当前已包含最新发行版 {tag}（领先 {ahead} 个提交），更新会回退"
        base_actionable = True
    elif relation == "behind":
        status = f"有新发行版 {tag} 可用，目前落后 {behind} 个提交"
        base_actionable = True
    elif relation == "diverged":
        status = f"当前提交与最新发行版 {tag} 不在同一历史线"
        base_actionable = False
    else:
        status = f"无法比较本地与最新发行版 {tag}"
        base_actionable = False

    blockers = _blockers(local, remote.default_branch, git_error, relation)
    if not RELEASE_TAG.fullmatch(tag):
        blockers.append("发行版标签格式不受 Luker 支持")
    if branch_relation in ("ahead", "diverged", "unknown") and not git_error:
        blockers.append("当前提交未确认属于远端默认分支历史，已禁用发行版切换")
    if blockers:
        status = f"{status}；{'；'.join(blockers)}"

    return TargetInfo(
        kind="release",
        label=tag,
        tag=tag,
        branch=None,
        published_at=remote.release_published_at,
        commit=remote.release_commit,
        relation=relation,
        ahead=ahead,
        behind=behind,
        actionable=base_actionable and not blockers,
        downgrade=relation == "ahead",
        status=status,
    )


def _commit_target(
    local: LocalVersion,
    remote: github.RemoteVersions,
    relation: Relation,
    ahead: int,
    behind: int,
    git_error: str | None,
) -> TargetInfo:
    short = remote.latest_commit.short_sha
    if relation == "up_to_date" and local.branch == "HEAD":
        status = f"当前已是最新提交 {short}，可切回默认分支 {remote.default_branch}"
        base_actionable = True
    elif relation == "up_to_date":
        status = f"已是最新提交 {short}"
        base_actionable = False
    elif relation == "behind":
        status = f"有新提交可用，目前落后 {behind} 个提交"
        base_actionable = True
    elif relation == "ahead":
        status = f"当前领先最新提交 {ahead} 个提交（存在本地提交），已禁用更新"
        base_actionable = False
    elif relation == "diverged":
        status = "当前提交与远程分支分叉，无法自动更新"
        base_actionable = False
    else:
        status = "无法比较本地与最新提交"
        base_actionable = False

    blockers = _blockers(local, remote.default_branch, git_error, relation)
    if blockers:
        status = f"{status}；{'；'.join(blockers)}"

    return TargetInfo(
        kind="commit",
        label=f"默认分支 {remote.default_branch} 的最新提交 {short}",
        tag=None,
        branch=remote.default_branch,
        published_at="",
        commit=remote.latest_commit,
        relation=relation,
        ahead=ahead,
        behind=behind,
        actionable=base_actionable and not blockers,
        downgrade=False,
        status=status,
    )


def _branch_base(repo: Path, name: str, target_sha: str) -> BranchBase:
    """一次读取两个精确引用，避免将同名前缀的子分支误当默认分支。"""
    local_ref = f"refs/heads/{name}"
    origin_ref = f"refs/remotes/origin/{name}"
    rows = _git_output(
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


def _check_fast_forward(repo: Path, local: LocalVersion, target_sha: str) -> BranchBase:
    base = _branch_base(repo, local.default_branch, target_sha)
    # 已比较当前 HEAD 与目标。分离头下的本地默认分支可能停在另一个提交。
    if (
        base.head
        and base.head not in (local.head, target_sha)
        and not _is_ancestor(repo, base.head, target_sha)
    ):
        raise VersionError(f"本地 {local.default_branch} 有额外提交或已分叉，无法快进")
    return base


def check_luker_versions(
    repo_path: str | None,
    running_path: str | None = None,
) -> VersionCheck:
    """检查本地版本、最新发行版和最新提交；不修改工作区。"""
    local = read_local_version(repo_path, running_path)
    if not local.is_git_repo or not local.git_available or local.error:
        return VersionCheck(
            repo_path=local.repo_path,
            local=local,
            release=None,
            commit=None,
            error=local.error,
        )

    git_error: str | None = None
    path = Path(repo_path)  # type: ignore[arg-type]
    try:
        _git_output(
            path,
            "fetch",
            "--tags",
            "--prune",
            "origin",
            timeout=GIT_FETCH_TIMEOUT,
            network=True,
        )
        if local.branch == "HEAD":
            # 本次 fetch 可能刚好补齐了当前提交的发行版标签。
            tags = _git_output(path, "tag", "--points-at", local.head).splitlines()
            local = replace(local, current_tag=", ".join(tags) or None)
    except VersionError as error:
        git_error = str(error)

    try:
        remote = github.fetch_remote_versions()
    except VersionError as error:
        message = str(error)
        if git_error:
            message = f"{message}；{git_error}"
        return VersionCheck(
            repo_path=local.repo_path,
            local=local,
            release=None,
            commit=None,
            error=message,
        )

    release_relation, release_ahead, release_behind = _relation(
        path, local.head, remote.release_commit.sha
    )
    commit_relation, commit_ahead, commit_behind = _relation(
        path, local.head, remote.latest_commit.sha
    )
    commit = _commit_target(local, remote, commit_relation, commit_ahead, commit_behind, git_error)
    base = None
    if commit.actionable:
        try:
            base = _check_fast_forward(path, local, remote.latest_commit.sha)
        except VersionError as error:
            commit = replace(commit, actionable=False, status=str(error))

    return VersionCheck(
        repo_path=local.repo_path,
        local=local,
        release=_release_target(
            local,
            remote,
            release_relation,
            release_ahead,
            release_behind,
            git_error,
            branch_relation=commit_relation,
        ),
        commit=commit,
        error=git_error,
        branch_base=base,
    )


def _verify_checkout(repo: Path, head: str, branch: str) -> None:
    """一次读取 HEAD、分支和已跟踪文件状态，拒绝在基线变化后继续写入。"""
    status = _git_output(repo, "status", "--porcelain=v2", "--branch", "--untracked-files=no")
    lines = status.splitlines()
    if any(not line.startswith("# ") for line in lines):
        raise VersionError("检测到未提交的修改，已保留工作区")
    expected = "(detached)" if branch == "HEAD" else branch
    if f"# branch.oid {head}" not in lines or f"# branch.head {expected}" not in lines:
        raise VersionError("当前提交或分支已变化，请重新检查更新")


def _rollback(
    repo: Path, original: LocalVersion, target_sha: str, ensure_idle: Callable[[], None]
) -> None:
    """只有干净的目标提交可以回退。保留外部修改，绝不强制移动分支。"""
    _verify_checkout(repo, target_sha, "HEAD")
    if original.branch != "HEAD":
        ref = f"refs/heads/{original.branch}"
        if _git_output(repo, "rev-parse", "--verify", ref) != original.head:
            raise VersionError("原分支已移动，已保留工作区")
    ensure_idle()
    if original.branch == "HEAD":
        _git_output(repo, "checkout", "--no-overwrite-ignore", "--detach", original.head)
    else:
        _git_output(repo, "switch", "--no-overwrite-ignore", "--no-guess", original.branch)


def _release_ref(target: UpdateTarget) -> str:
    if not target.tag or not RELEASE_TAG.fullmatch(target.tag):
        raise VersionError("发行版标签格式不受 Luker 支持，请重新检查更新")
    return f"refs/tags/{target.tag}"


def _verify_tag(repo: Path, target: UpdateTarget) -> str:
    """解引用附注标签。禁止同名本地标签和已确认的远端提交不一致。"""
    ref = _release_ref(target)
    try:
        commit = _git_output(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
    except VersionError as error:
        raise VersionError(f"无法读取本地标签 {target.tag}，请重新检查更新") from error
    if commit != target.sha:
        raise VersionError(f"本地标签 {target.tag} 已变化，已保留现场，请重新检查更新")
    return ref


def _verify_remote_target(repo: Path, target: UpdateTarget) -> None:
    # 只抓取确定的远端引用，避免把已删除的本地残留标签或旧对象当成更新目标。
    if target.kind == "release":
        ref = _release_ref(target)
    elif target.branch:
        ref = f"refs/heads/{target.branch}"
    else:
        raise VersionError("缺少目标分支，请重新检查更新")
    _git_output(repo, "check-ref-format", ref)
    _git_output(repo, "fetch", "--no-tags", "origin", ref, timeout=GIT_FETCH_TIMEOUT, network=True)
    if _git_output(repo, "rev-parse", "--verify", "FETCH_HEAD^{commit}") != target.sha:
        raise VersionError("远端目标已变化，请重新检查更新")
    if target.kind == "release":
        _verify_tag(repo, target)


def prepare_luker_update(
    local: LocalVersion, check: VersionCheck | None, target: UpdateTarget
) -> UpdatePlan:
    """停服前验证缓存、目标引用和升级方向。只允许已明确提示的发行版降级。"""
    if not is_valid_commit_sha(target.sha):
        raise VersionError("更新目标提交号格式无效")
    if local.error:
        raise VersionError(local.error)
    if not local.is_git_repo or not local.git_available:
        raise VersionError("当前 Luker 目录无法使用 Git")
    if not local.npm_available:
        raise VersionError("未找到 npm，无法安装依赖")
    if local.dirty:
        raise VersionError("检测到未提交的修改，已取消更新")

    stale = "版本或更新目标已变化，请重新检查更新"
    if (
        check is None
        or check.error
        or not same_path(check.repo_path, local.repo_path)
        or (check.local.head, check.local.branch) != (local.head, local.branch)
    ):
        raise VersionError(stale)
    selected = check.release if target.kind == "release" else check.commit
    if (
        selected is None
        or not selected.actionable
        or selected.kind != target.kind
        or selected.commit.sha != target.sha
        or selected.tag != target.tag
        or selected.branch != target.branch
    ):
        raise VersionError(stale)

    tip = check.commit
    if tip is None or not tip.branch or not is_valid_commit_sha(tip.commit.sha):
        raise VersionError(stale)
    if reason := _channel_error(local, tip.branch):
        raise VersionError(reason)
    if tip.relation not in ("behind", "up_to_date"):
        raise VersionError("当前提交未确认属于远端默认分支历史，请重新检查更新")

    repo = Path(local.repo_path)
    _verify_remote_target(repo, target)
    reattach = target.kind == "commit" and local.branch == "HEAD"
    if local.head == target.sha and not reattach:
        raise VersionError(stale)
    downgrade = target.kind == "release" and selected.downgrade
    if downgrade:
        # 领先发行版不等于本地提交。仅允许从官方默认分支历史回退。
        _verify_remote_target(
            repo, UpdateTarget("commit", tip.label, tip.commit.sha, branch=tip.branch)
        )
        if not _is_ancestor(repo, local.head, tip.commit.sha):
            raise VersionError(stale)
    before, after = (target.sha, local.head) if downgrade else (local.head, target.sha)
    if not _is_ancestor(repo, before, after):
        raise VersionError(stale)
    base = None
    if target.kind == "commit":
        base = _check_fast_forward(repo, local, target.sha)
        if base != check.branch_base:
            raise VersionError("本地默认分支已变化，请重新检查更新")
    _verify_checkout(repo, local.head, local.branch)
    return UpdatePlan(local, target, base)


def _verify_branch_base(repo: Path, plan: UpdatePlan) -> BranchBase:
    name = plan.original.default_branch
    if plan.target.branch != name or _default_branch(repo) != name:
        raise VersionError("默认分支已变化，请重新检查更新")
    base = _branch_base(repo, name, plan.target.sha)
    if base != plan.branch_base:
        raise VersionError("本地默认分支已变化，已保留现场")
    return base


def _attach_branch(repo: Path, plan: UpdatePlan, ensure_idle: Callable[[], None]) -> None:
    """依赖安装成功后再移动默认分支，安装失败时无需回退任何分支指针。"""
    name = plan.original.default_branch
    sha = plan.target.sha
    _verify_checkout(repo, sha, "HEAD")
    base = _verify_branch_base(repo, plan)
    ensure_idle()
    switch = ("switch", "--no-overwrite-ignore", "--no-guess")
    if base.head is None:
        _git_output(repo, *switch, "--no-track", "-c", name, sha)
    else:
        _git_output(repo, *switch, name)
        if base.head != sha:
            _verify_checkout(repo, base.head, name)
            ensure_idle()
            _git_output(repo, "merge", "--ff-only", "--no-autostash", "--no-overwrite-ignore", sha)
    _verify_checkout(repo, sha, name)
    if not base.tracked:
        # 仅补齐缺失的上游，绝不替换用户指定的其他跟踪关系。
        if _branch_base(repo, name, sha) != BranchBase(sha, False):
            raise VersionError("默认分支或上游已变化，已保留现场")
        ensure_idle()
        _git_output(repo, "branch", f"--set-upstream-to=refs/remotes/origin/{name}", name)
    if _branch_base(repo, name, sha) != BranchBase(sha, True) or _default_branch(repo) != name:
        raise VersionError("默认分支跟踪状态异常，请手动检查")


def apply_luker_update(
    plan: UpdatePlan,
    *,
    ensure_idle: Callable[[], None],
    on_stage: Callable[[str, str], None] | None = None,
) -> UpdateResult:
    """停服后只执行已准备的固定提交，不再联网选择版本。"""
    local, target = plan.original, plan.target
    repo = Path(local.repo_path)
    code_changed = local.head != target.sha
    if not is_valid_commit_sha(target.sha):
        return UpdateResult(False, False, "更新目标提交号格式无效", manual_recovery=True)

    def stage(name: str, message: str) -> None:
        if on_stage is not None:
            try:
                on_stage(name, message)
            except Exception:
                logger.debug("版本更新阶段回调失败", exc_info=True)

    def install(head: str, branch: str, *, restoring: bool = False) -> None:
        def verify() -> None:
            try:
                _verify_checkout(repo, head, branch)
                if not restoring and target.kind == "release":
                    _verify_tag(repo, target)
                ensure_idle()
            except VersionError as error:
                # 外部实例或并发改动不能按普通安装失败处理，否则回滚还会写入。
                raise UnsafeRecovery(str(error)) from error

        verify()
        npm.install(repo, before_storage=verify)
        verify()

    stage("switching", f"正在切换到 {target.label}...")
    try:
        _verify_checkout(repo, local.head, local.branch)
        ensure_idle()
        if target.kind == "release":
            ref = _verify_tag(repo, target)
        else:
            _verify_branch_base(repo, plan)
            ref = target.sha
    except VersionError as error:
        return UpdateResult(False, False, str(error), manual_recovery=True)

    try:
        if code_changed:
            _git_output(repo, "checkout", "--no-overwrite-ignore", "--detach", ref)
    except VersionError as error:
        # checkout 拒绝切换时不应写回任何文件。部分切换或工作区有改动时禁止重启。
        try:
            _verify_checkout(repo, local.head, local.branch)
        except VersionError as state_error:
            return UpdateResult(
                False, False, f"{error}；{state_error}，请手动检查", manual_recovery=True
            )
        return UpdateResult(False, False, str(error))

    try:
        if code_changed:
            stage("installing", "正在安装依赖（可能需要几分钟）...")
            install(target.sha, "HEAD")
    except UnsafeRecovery as error:
        return UpdateResult(False, False, f"{error}，请手动检查", code_changed=True)
    except VersionError as error:
        try:
            _rollback(repo, local, target.sha, ensure_idle)
        except VersionError as rollback_error:
            return UpdateResult(
                False,
                False,
                f"{error}；自动回滚失败：{rollback_error}，请手动检查",
                code_changed=True,
            )
        try:
            install(local.head, local.branch, restoring=True)
        except VersionError as recovery_error:
            logger.exception("回滚后恢复 Luker 依赖失败")
            return UpdateResult(
                False,
                True,
                f"{error}；已回滚到原版本，原版本依赖恢复失败：{recovery_error}",
                code_changed=True,
                dependencies_restored=False,
            )
        return UpdateResult(
            False,
            True,
            f"{error}；已回滚到原版本，原版本依赖已恢复",
            code_changed=True,
            dependencies_restored=True,
        )

    if target.kind == "commit":
        stage("switching", f"正在接回默认分支 {target.branch}...")
        try:
            _attach_branch(repo, plan, ensure_idle)
        except VersionError as error:
            return UpdateResult(
                False,
                False,
                f"接回默认分支失败：{error}，请手动检查",
                code_changed=code_changed,
                manual_recovery=True,
            )
    stage("done", f"已更新到 {target.label}")
    return UpdateResult(True, False, f"已更新到 {target.label}", code_changed=code_changed)
