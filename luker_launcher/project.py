"""从项目根目录的 package.json 识别启动与更新能力。"""

import json
from enum import Enum
from pathlib import Path


class ProjectProfile(Enum):
    LUKER = "@funnycups/luker"
    SILLYTAVERN = "sillytavern"
    UNKNOWN = ""

    @property
    def display_name(self) -> str:
        if self is ProjectProfile.LUKER:
            return "Luker"
        if self is ProjectProfile.SILLYTAVERN:
            return "SillyTavern"
        return "未识别项目"


def parse_project(manifest: str) -> ProjectProfile:
    """只接受已知的完整包名，工作区与目标提交使用同一规则。"""
    try:
        data = json.loads(manifest.removeprefix("\ufeff"))
        if isinstance(data, dict) and isinstance(name := data.get("name"), str):
            return ProjectProfile(name)
    except (ValueError, RecursionError):
        pass
    return ProjectProfile.UNKNOWN


def detect_project(root: Path) -> ProjectProfile:
    try:
        return parse_project((root / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ProjectProfile.UNKNOWN
