"""每次成功创建的受管进程独享的运行信息。"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event

from luker_launcher.project import ProjectProfile


def effective_server_port(
    configured: int | None,
    project: ProjectProfile = ProjectProfile.LUKER,
) -> int | None:
    """SillyTavern 只读自己的覆盖值，其他目录延续 Luker 的端口优先级。"""
    override = os.environ.get("SILLYTAVERN_PORT")
    if project is not ProjectProfile.SILLYTAVERN:
        override = os.environ.get("LUKER_PORT", override)
    if override is not None:
        value = override.strip()
        configured = int(value) if value.isdecimal() and len(value) <= 5 else None
    return configured if configured is not None and 1 <= configured <= 65535 else None


@dataclass(frozen=True, eq=False, slots=True)
class RuntimeSession:
    """一次启动的快照。即使系统复用 PID，旧探测也只能唤醒旧实例。"""

    generation: int
    path: Path
    pid: int
    port: int
    use_pwa_mode: bool
    project: ProjectProfile = ProjectProfile.LUKER
    ready: Event = field(default_factory=Event, init=False, repr=False)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"
