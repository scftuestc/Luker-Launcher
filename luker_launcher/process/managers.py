"""Luker 子进程的启动、停止和日志读取。"""

import contextlib
import socket
import subprocess
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from threading import RLock, Thread, current_thread

import psutil

from luker_launcher.paths import resource_path
from luker_launcher.process.job import assign_to_job

GRACEFUL_TIMEOUT = 5
SHUTDOWN_HOOK = resource_path("luker_launcher/process/shutdown.cjs")

# 单次读取上限，避免子进程输出超长行时无限占用内存
MAX_LOG_CHUNK = 64 * 1024


class _ProcessManagerBase:
    """子进程生命周期的公共实现；子类只负责校验目标并构建启动命令。"""

    name = "进程"

    def __init__(self, target: Path, encoding: str = "utf-8") -> None:
        self.target = target
        self._encoding = encoding
        self.process: subprocess.Popen[str] | None = None
        self._log_thread: Thread | None = None
        self._job_thread: Thread | None = None
        self._children: set[psutil.Process] = set()  # 仅在无法加入 Job 时追踪
        self._op_lock = RLock()  # 串行化 start/stop/restart，避免并发操作同一进程
        self._log_callbacks: list[Callable[[str], None]] = []

    def _tag(self, level: str) -> str:
        """生成 [信息]、[错误] 等日志前缀。"""
        return f"[{level}]"

    def _startup_error(self) -> str | None:
        """启动前校验，返回错误信息；返回 None 表示可以启动。"""
        return None

    def _pre_start_error(self) -> str | None:
        """目标文件检查通过后的额外检查，例如端口是否已被占用。"""
        return None

    def _build_command(self) -> Sequence[str]:
        """返回启动命令参数列表。"""
        raise NotImplementedError

    def _startup_cwd(self) -> str:
        return str(self.target)

    @property
    def is_running(self) -> bool:
        return self.running_pid is not None

    @property
    def running_pid(self) -> int | None:
        process = self.process
        return process.pid if process is not None and process.poll() is None else None

    def add_log_callback(self, callback: Callable[[str], None]) -> None:
        self._log_callbacks.append(callback)

    def _emit_log(self, line: str) -> None:
        for callback in self._log_callbacks:
            with contextlib.suppress(Exception):
                callback(line)

    def _read_output(self, process: subprocess.Popen[str]) -> None:
        """排空退出日志，读线程独占 stdout，避免跨线程 close 卡在 readline。"""
        stdout = process.stdout
        if stdout is None:
            return

        try:
            while line := stdout.readline(MAX_LOG_CHUNK):
                self._emit_log(line.rstrip('\n\r'))
        except (OSError, ValueError) as e:
            self._emit_log(f"{self._tag('错误')} 读取输出失败: {e}")
        finally:
            with contextlib.suppress(OSError):
                stdout.close()

    def start(self) -> bool:
        with self._op_lock:
            if self.is_running:
                self._emit_log(f"{self._tag('信息')} {self.name} 已经在运行中")
                return True
            if self.process is not None and not self.stop():
                return False

            error = self._startup_error() or self._pre_start_error()
            if error:
                self._emit_log(f"{self._tag('错误')} {error}")
                return False

            try:
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE

                process = subprocess.Popen(
                    self._build_command(),
                    cwd=self._startup_cwd(),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                    startupinfo=startupinfo,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    encoding=self._encoding,
                    errors='replace',
                )

                # 强制结束启动器时由 Job Object 兜底清理子进程
                self.process = process
                self._job_thread = assign_to_job(process)
                if self._job_thread is None:
                    self._emit_log(
                        f"{self._tag('警告')} 无法将子进程加入 Job Object，"
                        f"强制退出时可能留下孤儿进程"
                    )

                reader = Thread(
                    target=self._read_output,
                    args=(process,),
                    daemon=True,
                    name=f"{type(self).__name__}LogReader",
                )
                reader.start()
                self._log_thread = reader

                self._emit_log(f"{self._tag('信息')} {self.name} 启动中...")
                return True

            except Exception as e:
                self._emit_log(f"{self._tag('错误')} 启动失败: {e}")
                if self.process is not None:
                    self.stop()
                return False

    def _snapshot_children(self, pid: int) -> bool:
        """没有 Job 时必须在父进程退出前取得后代身份。"""
        try:
            self._children.update(psutil.Process(pid).children(recursive=True))
        except psutil.NoSuchProcess:
            pass
        except (psutil.Error, OSError) as error:
            self._emit_log(f"[警告] 枚举子进程失败: {error}")
            return False
        return True

    def _reap_children(self) -> bool:
        for child in self._children:
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
            except (psutil.Error, OSError) as error:
                self._emit_log(f"[警告] 终止子进程失败: {error}")
        if self._children:
            _, alive = psutil.wait_procs(self._children, timeout=2)
            self._children = set(alive)
        return not self._children

    def _stop_parent(self, process: subprocess.Popen[str]) -> bool:
        """常规停止通过 EOF 触发服务清理。启动中途失败、尚无读线程时直接回收。"""
        pipe = process.stdin if self._log_thread is not None else None
        if pipe is not None:
            try:
                pipe.close()
                code = process.wait(timeout=GRACEFUL_TIMEOUT)
                if code:
                    self._emit_log(f"[警告] {self.name} 退出码为 {code}，请检查清理日志")
                return code == 0
            except subprocess.TimeoutExpired:
                self._emit_log(f"[警告] {self.name} 正常退出超时，将强制结束进程")
            except OSError as error:
                self._emit_log(f"[警告] 请求正常退出失败，将强制结束进程: {error}")
            if self._job_thread is None:
                self._snapshot_children(process.pid)  # 补查等待期间新建的后代

        process.kill()
        process.wait(timeout=3)
        return pipe is None

    def _finish_stop(self, process: subprocess.Popen[str]) -> bool:
        if process.stdin is not None:
            with contextlib.suppress(OSError):
                process.stdin.close()
        if self._log_thread is None and process.stdout is not None:
            # 日志线程未能启动，管道仍由调用方负责。
            process.stdout.close()
        for thread in (self._job_thread, self._log_thread):
            if thread is not None:
                if thread is not current_thread():
                    thread.join(timeout=1)
                if thread.is_alive():
                    self._emit_log(f"[警告] 等待 {thread.name} 结束超时")
                    return False
        self._job_thread = self._log_thread = None
        self.process = None
        return True

    def stop(self) -> bool:
        """仅在主进程、后代和日志线程均回收后允许重启。"""
        with self._op_lock:
            process = self.process
            if process is None:
                self._emit_log(f"[信息] {self.name} 未在运行")
                return True
            try:
                tree_ok = True
                cleanup_ok = True
                if process.poll() is None:
                    self._emit_log(f"[信息] 正在停止 {self.name} 进程 (PID: {process.pid})...")
                    if self._job_thread is None:
                        tree_ok = self._snapshot_children(process.pid)
                    cleanup_ok = self._stop_parent(process)

                if not self._reap_children() or not tree_ok:
                    self._emit_log(f"[警告] 无法确认 {self.name} 子进程已全部退出")
                    return False
                if not self._finish_stop(process):
                    return False
                if not cleanup_ok:
                    self._emit_log(f"[警告] {self.name} 已停止，未确认正常清理")
                    return False
                self._emit_log(f"[信息] {self.name} 已停止")
                return True
            except (OSError, psutil.Error, subprocess.TimeoutExpired) as error:
                # 保留本次运行的引用，允许重试。
                self._emit_log(f"[错误] 停止失败: {error}")
                return False

    def restart(self) -> bool:
        with self._op_lock:
            self._emit_log(f"{self._tag('信息')} 正在重启 {self.name}...")
            if not self.stop():
                self._emit_log(f"{self._tag('错误')} 停止失败，取消重启")
                return False
            time.sleep(1)
            return self.start()


class LukerProcessManager(_ProcessManagerBase):
    """管理 Luker（node server.js）子进程。"""

    name = "Luker"

    def __init__(
        self,
        luker_path: str,
        let_luker_open_browser: bool = True,
        server_port: int | None = None,
    ) -> None:
        super().__init__(Path(luker_path), encoding="utf-8")
        self.luker_path = self.target
        # 为 False 时向 Luker 传 --browserLaunchEnabled false，
        # 由启动器自己打开 PWA，避免弹出两个浏览器窗口
        self.let_luker_open_browser = let_luker_open_browser
        self.server_port = server_port

    def _startup_error(self) -> str | None:
        server_js = self.luker_path / "server.js"
        if not server_js.exists():
            return f"未找到 server.js: {server_js}"
        return None

    def _pre_start_error(self) -> str | None:
        """端口被占用时阻止重复启动。"""
        if self.server_port and self._is_port_in_use(self.server_port):
            return f"端口 {self.server_port} 已被占用，可能已有 Luker 在运行；请先关闭它再启动"
        return None

    @staticmethod
    def _is_port_in_use(port: int) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            return False

    def _build_command(self) -> Sequence[str]:
        # 预加载参数置于入口之前，保持服务端 argv 和浏览器选项不变。
        cmd = ["node", "--require", str(SHUTDOWN_HOOK), "server.js"]
        if not self.let_luker_open_browser:
            cmd.extend(["--browserLaunchEnabled", "false"])
        return cmd
