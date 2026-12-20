"""版本检查与更新共用的数据类型和错误。"""

import re
from dataclasses import dataclass
from typing import Literal

DEFAULT_BRANCH = "release"
COMMIT_SHA_PATTERN = re.compile(r"^[0-9a-fA-F]{40}$")


def is_valid_commit_sha(value: object) -> bool:
    """判断值是否为完整的 40 位十六进制提交号。"""
    return isinstance(value, str) and COMMIT_SHA_PATTERN.fullmatch(value) is not None


Relation = Literal["up_to_date", "ahead", "behind", "diverged", "unknown"]
TargetKind = Literal["release", "commit"]
ProgressLevel = Literal["info", "success", "warning", "error"]


class VersionError(Exception):
    """可转换为界面提示的版本检查/更新错误。"""

    @classmethod
    def command_failed(cls, message: str, output: str) -> "VersionError":
        detail = " ".join(output.split())
        if len(detail) > 300:
            detail = detail[:300] + "..."
        return cls(f"{message}：{detail}" if detail else message)


class UnsafeRecovery(VersionError):
    """无法确定可安全继续写入或重启，保留工作区等待人工检查。"""


@dataclass(frozen=True)
class CommitInfo:
    sha: str
    date: str

    @property
    def short_sha(self) -> str:
        return self.sha[:7]


@dataclass(frozen=True)
class TargetInfo:
    kind: TargetKind
    label: str
    tag: str | None
    branch: str | None
    published_at: str
    commit: CommitInfo
    relation: Relation
    ahead: int
    behind: int
    actionable: bool
    downgrade: bool
    status: str


@dataclass(frozen=True)
class LocalVersion:
    repo_path: str
    git_available: bool
    npm_available: bool
    is_git_repo: bool
    describe: str = ""
    branch: str = ""
    head: str = ""
    short_head: str = ""
    date: str = ""
    subject: str = ""
    current_tag: str | None = None
    dirty: bool = False
    path_matches: bool = True
    error: str | None = None
    default_branch: str = DEFAULT_BRANCH


@dataclass(frozen=True)
class BranchBase:
    """当前分支可能是分离头，另外记录本地默认分支是否存在及其跟踪状态。"""

    head: str | None
    tracked: bool


@dataclass(frozen=True)
class VersionCheck:
    repo_path: str
    local: LocalVersion
    release: TargetInfo | None
    commit: TargetInfo | None
    error: str | None = None
    branch_base: BranchBase | None = None


@dataclass(frozen=True)
class UpdateTarget:
    kind: TargetKind
    label: str
    sha: str
    tag: str | None = None
    branch: str | None = None


@dataclass(frozen=True)
class UpdatePlan:
    """用户确认的目标和停服前复核过的工作区基线。"""

    original: LocalVersion
    target: UpdateTarget
    branch_base: BranchBase | None = None


@dataclass(frozen=True)
class UpdateProgress:
    stage: str
    message: str
    level: ProgressLevel = "info"
    busy: bool = True


@dataclass(frozen=True)
class UpdateResult:
    success: bool
    rolled_back: bool
    message: str
    code_changed: bool = False
    # None 表示没有执行依赖恢复。
    dependencies_restored: bool | None = None
    manual_recovery: bool = False
