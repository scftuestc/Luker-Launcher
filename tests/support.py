"""Luker 和 SillyTavern 共用的测试环境。"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import patch


@contextmanager
def isolated_project_environment(**overrides: str) -> Iterator[None]:
    """隔离项目配置，保留 Node 等子进程需要的系统环境。"""
    with patch.dict(os.environ):
        for name in tuple(os.environ):
            if name.startswith(("LUKER_", "SILLYTAVERN_")):
                del os.environ[name]
        os.environ.update(overrides)
        yield
