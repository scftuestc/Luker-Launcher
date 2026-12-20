"""按 Luker Start.bat 安装依赖，管理 npm 进程树和条件补装。"""

import contextlib
import logging
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import psutil

from luker_launcher.services.git import repository_environment
from luker_launcher.services.version_models import UnsafeRecovery, VersionError

logger = logging.getLogger(__name__)
NPM_TIMEOUT = 600
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
NPM_INSTALL_ARGS = (
    "install",
    "--no-save",
    "--no-audit",
    "--no-fund",
    "--loglevel=error",
    "--no-progress",
    "--omit=dev",
    "--ignore-scripts",
)
STORAGE_INSTALL_ARGS = ("run", "storage:install-sqlite")
SQLITE_NATIVE_PATH = (
    Path("node_modules") / "better-sqlite3" / "build" / "Release" / "better_sqlite3.node"
)


def executable() -> str | None:
    return shutil.which("npm") or shutil.which("npm.cmd")


def _terminate_process_tree(pid: int) -> bool:
    """超时后强制结束 npm 及其 Node 子进程，避免残留进程继续改 node_modules。"""
    taskkill = shutil.which("taskkill")
    if taskkill is not None:
        try:
            result = subprocess.run(
                [taskkill, "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                creationflags=CREATE_NO_WINDOW,
                check=False,
            )
            if result.returncode == 0:
                return True
        except (OSError, subprocess.TimeoutExpired):
            logger.debug("taskkill 终止 npm 进程树失败", exc_info=True)

    # taskkill 不可用或失败时，用 psutil 兜底清理整棵进程树
    try:
        parent = psutil.Process(pid)
        children = parent.children(recursive=True)
        for child in children:
            with contextlib.suppress(psutil.Error):
                child.kill()
        with contextlib.suppress(psutil.Error):
            parent.kill()
        _, alive = psutil.wait_procs([*children, parent], timeout=5)
        return not alive
    except psutil.Error:
        logger.debug("psutil 终止 npm 进程树失败", exc_info=True)
        return False


def _run_npm_process(
    command: list[str],
    repo: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    try:
        process = subprocess.Popen(
            command,
            cwd=str(repo),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
        )
    except FileNotFoundError as error:
        raise VersionError("未找到 npm，无法安装依赖") from error
    except OSError as error:
        raise VersionError(f"执行 npm 失败：{error}") from error

    try:
        stdout, stderr = process.communicate(timeout=NPM_TIMEOUT)
    except (subprocess.TimeoutExpired, OSError) as error:
        stopped = _terminate_process_tree(process.pid)
        try:
            process.communicate(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            stopped = False
            with contextlib.suppress(OSError):
                process.kill()
            with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                process.communicate(timeout=5)
        reason = (
            f"npm 超时（{NPM_TIMEOUT // 60} 分钟）"
            if isinstance(error, subprocess.TimeoutExpired)
            else f"执行 npm 失败：{error}"
        )
        if not stopped:
            raise UnsafeRecovery(f"{reason}，无法确认 npm 及其子进程已退出") from error
        raise VersionError(f"{reason}，已终止 npm 及其子进程") from error

    return subprocess.CompletedProcess(
        command,
        process.returncode if process.returncode is not None else -1,
        stdout,
        stderr,
    )


def _needs_storage_install(repo: Path) -> bool:
    """Start.bat 只在 better-sqlite3 原生模块缺失时补装存储扩展。"""
    return not (repo / SQLITE_NATIVE_PATH).is_file()


def install(repo: Path, *, before_storage: Callable[[], None]) -> None:
    npm = executable()
    if npm is None:
        raise VersionError("未找到 npm，无法安装依赖")
    # 只给 npm 设置生产环境，保持启动 Node 时的环境不变。
    env = repository_environment()
    env["NODE_ENV"] = "production"

    def run_step(args: tuple[str, ...], failure: str) -> None:
        result = _run_npm_process([npm, *args], repo, env=env)
        if result.returncode != 0:
            raise VersionError.command_failed(failure, result.stderr or result.stdout)

    run_step(NPM_INSTALL_ARGS, "npm install 失败")
    if _needs_storage_install(repo):
        before_storage()
        run_step(STORAGE_INSTALL_ARGS, "SQLite 存储扩展安装失败")
