"""在测试线程中控制后台任务和 UI 投递的执行时机。"""

from collections.abc import Callable


class RecordingRunner:
    def __init__(self, *, started: bool = True) -> None:
        self.started = started
        self.workers: list[Callable[[], None]] = []

    def run(self, func, *, name=None):
        self.workers.append(func)
        return self.started


class ImmediateRunner:
    def run(self, func, *, name=None):
        func()
        return True


class FakePoster:
    def __init__(self, *, accept: bool = True) -> None:
        self.accept = accept
        self.posted: list[tuple[Callable[[], None], object]] = []
        self.controls: list[Callable[[], None]] = []

    def post(self, callback, coalesce_key=None):
        if self.accept:
            self.posted.append((callback, coalesce_key))
        return self.accept

    def post_control(self, callback):
        if self.accept:
            self.controls.append(callback)
        return self.accept

    def run_controls(self) -> None:
        while self.controls:
            self.controls.pop(0)()
