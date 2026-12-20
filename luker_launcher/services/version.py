"""检查 Luker 更新渠道，准备并执行可回滚的更新计划。"""

import logging
import re
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from luker_launcher.paths import same_path
from luker_launcher.project import ProjectProfile, detect_project, parse_project
from luker_launcher.services import git, github, npm
from luker_launcher.services.version_models import (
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


def require_luker(repo: Path) -> None:
    """每次从工作区重读项目身份，保护更新操作和更新后的自动启动。"""
    project = detect_project(repo)
    if project is ProjectProfile.SILLYTAVERN:
        raise VersionError("当前目录为 SillyTavern，请使用该项目自己的更新方式")
    if project is not ProjectProfile.LUKER:
        raise VersionError("无法从 package.json 识别 Luker，已禁用版本更新")


def read_update_baseline(repo_path: str | None) -> LocalVersion:
    """停服前只读取更新所需的工作区基线，分离头还需核对版本标签。"""
    path = Path(repo_path) if repo_path else None
    git_available = shutil.which("git") is not None
    npm_available = npm.executable() is not None
    is_git_repo = bool(path is not None and path.is_dir() and (path / ".git").exists())
    local = LocalVersion(
        repo_path=str(path) if path is not None else "",
        git_available=git_available,
        npm_available=npm_available,
        is_git_repo=is_git_repo,
    )

    if not repo_path:
        return replace(local, error="未配置 Luker 路径")
    if path is None or not path.is_dir():
        return replace(local, error="Luker 路径不存在")
    try:
        require_luker(path)
        if not git_available:
            raise VersionError("未找到 Git，请先安装 Git")
        if not is_git_repo:
            raise VersionError("当前 Luker 目录不是 Git 仓库")
        head, branch, dirty = git.status(path)
        return replace(
            local,
            head=head,
            branch=branch,
            dirty=dirty,
            default_branch=git.default_branch(path),
            current_tag=git.tags_at(path, head) if branch == "HEAD" else None,
        )
    except VersionError as error:
        return replace(local, error=str(error))


def read_local_version(
    repo_path: str | None,
    running_path: str | None = None,
) -> LocalVersion:
    """在同一提交上补齐展示用的版本信息，不访问网络。"""
    local = read_update_baseline(repo_path)
    if running_path is not None and repo_path and not same_path(repo_path, running_path):
        local = replace(local, path_matches=False)
    if local.error:
        return local
    path = Path(local.repo_path)
    try:
        info = git.output(path, "log", "-1", "--format=%h%x00%cs", local.head, "--")
        short_head, _, date = info.partition("\0")
        tags = local.current_tag if local.branch == "HEAD" else git.tags_at(path, local.head)
    except VersionError as error:
        return replace(local, error=str(error))
    return replace(local, short_head=short_head, date=date, current_tag=tags)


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
    elif relation == "ahead":
        status = f"当前已包含最新发行版 {tag}（领先 {ahead} 个提交），更新会回退"
    elif relation == "behind":
        status = f"有新发行版 {tag} 可用，目前落后 {behind} 个提交"
    elif relation == "diverged":
        status = f"当前提交与最新发行版 {tag} 不在同一历史线"
    else:
        status = f"无法比较本地与最新发行版 {tag}"

    blockers = _blockers(local, remote.default_branch, git_error, relation)
    if not RELEASE_TAG.fullmatch(tag):
        blockers.append("发行版标签格式不受 Luker 支持")
    if branch_relation in ("ahead", "diverged", "unknown") and not git_error:
        blockers.append("当前提交未确认属于远端默认分支历史，已禁用发行版切换")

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
        actionable=relation in ("ahead", "behind") and not blockers,
        downgrade=relation == "ahead",
        status="；".join([status, *blockers]),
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
    reattach = relation == "up_to_date" and local.branch == "HEAD"
    if reattach:
        status = f"当前已是最新提交 {short}，可切回默认分支 {remote.default_branch}"
    elif relation == "up_to_date":
        status = f"已是最新提交 {short}"
    elif relation == "behind":
        status = f"有新提交可用，目前落后 {behind} 个提交"
    elif relation == "ahead":
        status = f"当前领先最新提交 {ahead} 个提交（存在本地提交），已禁用更新"
    elif relation == "diverged":
        status = "当前提交与远程分支分叉，无法自动更新"
    else:
        status = "无法比较本地与最新提交"

    blockers = _blockers(local, remote.default_branch, git_error, relation)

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
        actionable=(reattach or relation == "behind") and not blockers,
        downgrade=False,
        status="；".join([status, *blockers]),
    )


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
    path = Path(local.repo_path)
    try:
        git.fetch(path, "--tags", "--prune", "origin")
        if local.branch == "HEAD":
            # 本次 fetch 可能刚好补齐了当前提交的发行版标签。
            local = replace(local, current_tag=git.tags_at(path, local.head))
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

    release_status = git.relation(path, local.head, remote.release_commit.sha)
    commit_status = (
        release_status
        if remote.latest_commit.sha == remote.release_commit.sha
        else git.relation(path, local.head, remote.latest_commit.sha)
    )
    commit = _commit_target(local, remote, *commit_status, git_error)
    base = None
    if commit.actionable:
        try:
            base = git.check_fast_forward(path, local, remote.latest_commit.sha)
        except VersionError as error:
            commit = replace(commit, actionable=False, status=str(error))

    return VersionCheck(
        repo_path=local.repo_path,
        local=local,
        release=_release_target(
            local,
            remote,
            *release_status,
            git_error,
            branch_relation=commit_status[0],
        ),
        commit=commit,
        error=git_error,
        branch_base=base,
    )


def _rollback(
    repo: Path, original: LocalVersion, target_sha: str, ensure_idle: Callable[[], None]
) -> None:
    """只有干净的目标提交可以回退。保留外部修改，绝不强制移动分支。"""
    git.verify_checkout(repo, target_sha, "HEAD")
    if original.branch != "HEAD":
        ref = f"refs/heads/{original.branch}"
        if git.output(repo, "rev-parse", "--verify", ref) != original.head:
            raise VersionError("原分支已移动，已保留工作区")
    ensure_idle()
    if original.branch == "HEAD":
        git.output(repo, "checkout", "--no-overwrite-ignore", "--detach", original.head)
    else:
        git.output(repo, "switch", "--no-overwrite-ignore", "--no-guess", original.branch)


def _release_ref(target: UpdateTarget) -> str:
    if not target.tag or not RELEASE_TAG.fullmatch(target.tag):
        raise VersionError("发行版标签格式不受 Luker 支持，请重新检查更新")
    return f"refs/tags/{target.tag}"


def _verify_tag(repo: Path, target: UpdateTarget) -> str:
    """解引用附注标签。禁止同名本地标签和已确认的远端提交不一致。"""
    ref = _release_ref(target)
    try:
        commit = git.output(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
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
    git.output(repo, "check-ref-format", ref)
    git.fetch(repo, "--no-tags", "origin", ref)
    if git.output(repo, "rev-parse", "--verify", "FETCH_HEAD^{commit}") != target.sha:
        raise VersionError("远端目标已变化，请重新检查更新")
    if target.kind == "release":
        _verify_tag(repo, target)
    # 在停服前确认即将安装的提交，不能仅凭当前目录或远端标签授权。
    manifest = git.output(repo, "cat-file", "blob", f"{target.sha}:package.json")
    if parse_project(manifest) is not ProjectProfile.LUKER:
        raise VersionError("目标提交的 package.json 不属于 Luker，已取消更新")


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
    require_luker(repo)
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
        if not git.is_ancestor(repo, local.head, tip.commit.sha):
            raise VersionError(stale)
    before, after = (target.sha, local.head) if downgrade else (local.head, target.sha)
    if not git.is_ancestor(repo, before, after):
        raise VersionError(stale)
    base = None
    if target.kind == "commit":
        base = git.check_fast_forward(repo, local, target.sha)
        if base != check.branch_base:
            raise VersionError("本地默认分支已变化，请重新检查更新")
    git.verify_checkout(repo, local.head, local.branch)
    require_luker(repo)
    return UpdatePlan(local, target, base)


def _verify_branch_base(repo: Path, plan: UpdatePlan) -> BranchBase:
    name = plan.original.default_branch
    if plan.target.branch != name or git.default_branch(repo) != name:
        raise VersionError("默认分支已变化，请重新检查更新")
    base = git.branch_base(repo, name, plan.target.sha)
    if base != plan.branch_base:
        raise VersionError("本地默认分支已变化，已保留现场")
    return base


def _attach_branch(repo: Path, plan: UpdatePlan, ensure_idle: Callable[[], None]) -> None:
    """依赖安装成功后再移动默认分支，安装失败时无需回退任何分支指针。"""
    name = plan.original.default_branch
    sha = plan.target.sha
    git.verify_checkout(repo, sha, "HEAD")
    base = _verify_branch_base(repo, plan)
    ensure_idle()
    switch = ("switch", "--no-overwrite-ignore", "--no-guess")
    if base.head is None:
        git.output(repo, *switch, "--no-track", "-c", name, sha)
    else:
        git.output(repo, *switch, name)
        if base.head != sha:
            git.verify_checkout(repo, base.head, name)
            ensure_idle()
            git.output(repo, "merge", "--ff-only", "--no-autostash", "--no-overwrite-ignore", sha)
    git.verify_checkout(repo, sha, name)
    if not base.tracked:
        # 仅补齐缺失的上游，绝不替换用户指定的其他跟踪关系。
        if git.branch_base(repo, name, sha) != BranchBase(sha, False):
            raise VersionError("默认分支或上游已变化，已保留现场")
        ensure_idle()
        git.output(repo, "branch", f"--set-upstream-to=refs/remotes/origin/{name}", name)
    if (
        git.branch_base(repo, name, sha) != BranchBase(sha, True)
        or git.default_branch(repo) != name
    ):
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

    def verify_access() -> None:
        ensure_idle()
        require_luker(repo)

    def install(head: str, branch: str, *, restoring: bool = False) -> None:
        def verify() -> None:
            try:
                git.verify_checkout(repo, head, branch)
                if not restoring and target.kind == "release":
                    _verify_tag(repo, target)
                verify_access()
            except VersionError as error:
                # 外部实例或并发改动不能按普通安装失败处理，否则回滚还会写入。
                raise UnsafeRecovery(str(error)) from error

        verify()
        npm.install(repo, before_storage=verify)
        verify()

    stage("switching", f"正在切换到 {target.label}...")
    try:
        git.verify_checkout(repo, local.head, local.branch)
        verify_access()
        if target.kind == "release":
            ref = _verify_tag(repo, target)
        else:
            _verify_branch_base(repo, plan)
            ref = target.sha
    except VersionError as error:
        return UpdateResult(False, False, str(error), manual_recovery=True)

    try:
        if code_changed:
            git.output(repo, "checkout", "--no-overwrite-ignore", "--detach", ref)
    except VersionError as error:
        # checkout 拒绝切换时不应写回任何文件。部分切换或工作区有改动时禁止重启。
        try:
            git.verify_checkout(repo, local.head, local.branch)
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
            _rollback(repo, local, target.sha, verify_access)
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
            _attach_branch(repo, plan, verify_access)
        except VersionError as error:
            return UpdateResult(
                False,
                False,
                f"接回默认分支失败：{error}，请手动检查",
                code_changed=code_changed,
                manual_recovery=True,
            )
    message = f"已更新到 {target.label}"
    stage("done", message)
    return UpdateResult(True, False, message, code_changed=code_changed)
