"""每次成功创建的受管进程独享的运行信息。"""

from dataclasses import dataclass, field
from pathlib import Path
from threading import Event

from luker_launcher.endpoints import ServerAddress
from luker_launcher.project import ProjectProfile


@dataclass(frozen=True, eq=False, slots=True)
class RuntimeSession:
    """一次启动的快照。即使系统复用 PID，旧探测也只能唤醒旧实例。"""

    generation: int
    path: Path
    pid: int
    port: int
    use_pwa_mode: bool
    project: ProjectProfile = ProjectProfile.LUKER
    address: ServerAddress = field(default_factory=ServerAddress)
    ready: Event = field(default_factory=Event, init=False, repr=False)

    @property
    def url(self) -> str:
        return self.address.probe_url(self.port)

    @property
    def browser_url(self) -> str:
        return self.address.browser_url(self.port)
