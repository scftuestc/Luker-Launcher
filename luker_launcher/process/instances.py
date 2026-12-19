"""更新前只读核对 TCP 监听者和目标目录中的外部 Node 实例。"""

import os
from pathlib import Path

import psutil


def _runs_server(process: psutil.Process, server: Path) -> bool:
    try:
        args = process.cmdline()
    except psutil.AccessDenied:
        # 其他用户的 Node 可能不可读。目标端口已单独检查，不据此阻断无关项目。
        return False

    # 只检查入口文件，避免把其他脚本接收的 server.js 参数误认为服务。
    options = iter(args[1:])
    for arg in options:
        if arg in ("-r", "--require", "--import", "--loader"):
            next(options, None)
        elif not arg.startswith("-"):
            break
    else:
        return False
    entry = Path(arg)
    if entry.name.casefold() != "server.js":
        return False
    if not entry.is_absolute():
        cwd = Path(process.cwd()).resolve()
        # Luker 启动后会 chdir 到项目根目录，原始相对路径可能已经失效。
        if cwd == server.parent and entry.parent.name.casefold() == cwd.name.casefold():
            return True
        entry = cwd / entry
    return entry.resolve() == server


def external_instance_error(
    repo: Path, port: int | None, managed_pid: int | None = None
) -> str | None:
    """仅排除启动器仍持有的进程，无法确认监听者时阻止更新。"""
    # Luker 的环境变量优先级高于 config.yaml。这里只解析更新保护所需的端口。
    override = os.environ.get("LUKER_PORT", os.environ.get("SILLYTAVERN_PORT"))
    if override is not None:
        value = override.strip()
        port = int(value) if value.isdecimal() and len(value) <= 5 else None
    if port is None or not 1 <= port <= 65535:
        return "无法确认 Luker 端口，请检查端口设置后再更新"
    try:
        for conn in psutil.net_connections(kind="tcp"):
            if conn.status != psutil.CONN_LISTEN or conn.laddr.port != port:
                continue
            if managed_pid and conn.pid == managed_pid:
                continue
            owner = f"PID {conn.pid}" if conn.pid else "无法确认进程"
            return f"端口 {port} 已被占用（{owner}），请先确认并停止外部服务后再更新"

        # 同一目录可能通过命令行指定了其他端口，也可能尚未开始监听。
        server = (repo / "server.js").resolve()
        for process in psutil.process_iter(["name"]):
            if process.pid == managed_pid:
                continue
            if (process.info["name"] or "").casefold() not in ("node", "node.exe"):
                continue
            try:
                if _runs_server(process, server):
                    return f"此目录有外部 Luker 实例（PID {process.pid}），请先停止后再更新"
            except psutil.NoSuchProcess:
                continue
    except (psutil.Error, OSError) as error:
        return f"无法确认 Luker 实例状态，请检查权限后重试：{error}"
    return None
