"""隔离 Luker 和 SillyTavern 的环境变量，创建临时 Node 项目。"""

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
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


def install_entry_packages(root: Path, *packages: str) -> None:
    for package in packages:
        directory = root / "node_modules" / package
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "package.json").write_text("{}", encoding="utf-8")


def prepare_node_project(root: Path, name: str = "@funnycups/luker") -> None:
    """创建最小 ESM 项目骨架，server.js 由各场景提供。"""
    (root / "Start.bat").touch()
    (root / "package.json").write_text(
        json.dumps({"name": name, "type": "module"}), encoding="utf-8"
    )
    install_entry_packages(root, "yargs", "ip-regex", "env-paths")
