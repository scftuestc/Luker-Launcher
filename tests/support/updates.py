"""版本检查与更新执行共用的设置窗口和远端结果。"""

from luker_launcher.services.version_models import UpdateProgress, VersionCheck
from tests.support.versions import local_version, remote_targets


class FakeSettingsWindow:
    def __init__(self) -> None:
        self.alive = True
        self.check: VersionCheck | None = None
        self.progress: list[UpdateProgress] = []

    def is_alive(self) -> bool:
        return self.alive

    def set_version_check(self, check: VersionCheck) -> None:
        self.check = check

    def set_update_progress(self, progress: UpdateProgress) -> None:
        self.progress.append(progress)


def remote_check(*, error: str | None = None) -> VersionCheck:
    return VersionCheck("C:/Luker", local_version(), *remote_targets(), error=error)
