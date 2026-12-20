"""每次成功创建的受管进程独享的运行信息。"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event


def effective_server_port(configured: int | None) -> int | None:
    """启动预检、更新保护与运行地址采用相同的环境变量优先级。"""
    override = os.environ.get("LUKER_PORT", os.environ.get("SILLYTAVERN_PORT"))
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
    ready: Event = field(default_factory=Event, init=False, repr=False)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"
