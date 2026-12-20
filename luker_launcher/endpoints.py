"""读取两个项目共用的地址选项，区分本机服务探测和浏览器访问。"""

import os
import re
from dataclasses import dataclass
from ipaddress import IPv6Address

from luker_launcher.project import ProjectProfile

DEFAULT_PORT = 8000
_FIELDS = {
    "protocol": {"ipv4", "ipv6"},
    "ssl": {"enabled"},
    "browserLaunch": {"hostname", "port", "avoidLocalhost"},
}


def read_address_fields(text: str) -> dict[str, str]:
    """只读取默认配置使用的块式标量，不保留配置中的密钥等无关内容。"""
    fields: dict[str, str] = {}
    section = ""
    indent = 0
    for raw in text.splitlines():
        line = raw.partition("#")[0].rstrip()
        if not line:
            continue
        content = line.lstrip()
        key, _, value = content.partition(":")
        spaces = len(line) - len(content)
        value = value.strip()
        if not spaces:
            section = key if key in _FIELDS and not value else ""
            indent = 0
            if key != "port":
                continue
        elif section:
            indent = indent or spaces
            if spaces != indent or key not in _FIELDS[section]:
                continue
            key = f"{section}.{key}"
        else:
            continue
        if len(value) >= 2 and value[0] in ("'", '"') and value[0] == value[-1]:
            value = value[1:-1]
        fields[key] = value
    return fields


def _port(value: str) -> int | None:
    if value.isdecimal() and len(value) <= 5 and 1 <= (port := int(value)) <= 65535:
        return port
    return None


def configured_port(fields: dict[str, str]) -> int:
    return _port(fields.get("port", "")) or DEFAULT_PORT


def _override(project: ProjectProfile, key: str) -> str | None:
    compact = key.replace(".", "_").upper()
    names = [f"SILLYTAVERN_{compact}"]
    if project is not ProjectProfile.SILLYTAVERN:
        snake = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key).replace(".", "_").upper()
        names = [f"LUKER_{compact}", f"LUKER_{snake}", *names, f"SILLYTAVERN_{snake}"]
    for name in names:
        if name in os.environ:
            return os.environ[name]
    return None


def effective_server_port(
    configured: int | None, project: ProjectProfile = ProjectProfile.LUKER
) -> int | None:
    override = _override(project, "port")
    if override is not None:
        return _port(override.strip())
    return configured if configured is not None and 1 <= configured <= 65535 else None


def _browser_host(name: str, fallback: str) -> str:
    """仅接受主机名或 IP，拒绝 URL、路径、用户信息或内嵌端口。"""
    if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", name):
        return name
    if "%" in name:
        return fallback
    if name.startswith("[") and name.endswith("]"):
        name = name[1:-1]
    try:
        return f"[{IPv6Address(name)}]"
    except ValueError:
        return fallback


@dataclass(frozen=True, slots=True)
class ServerAddress:
    """探测只访问回环接口。浏览器可独立指定主机和端口。"""

    host: str = "127.0.0.1"
    scheme: str = "http"
    browser_host: str = "127.0.0.1"
    browser_port: int | None = None

    def probe_url(self, port: int) -> str:
        host = "[::1]" if self.host == "::1" else self.host
        return f"{self.scheme}://{host}:{port}"

    def browser_url(self, port: int) -> str:
        return f"{self.scheme}://{self.browser_host}:{self.browser_port or port}"


def resolve_server(
    fields: dict[str, str], project: ProjectProfile
) -> tuple[int | None, ServerAddress]:
    """文件内容可以缓存，环境变量在每次准备启动或手动打开时解析。"""
    port = effective_server_port(configured_port(fields), project)
    if project is ProjectProfile.UNKNOWN:
        return port, ServerAddress()

    def option(key: str, default: str) -> str:
        override = _override(project, key)
        return override.strip() if override is not None else fields.get(key, default)

    def enabled(key: str) -> bool:
        override = _override(project, key)
        if override is None:
            return fields.get(key, "false").lower() == "true"
        # 两个项目的 toBoolean 只特判 true/false，其余按原字符串是否非空判断。
        return bool(override) and override.strip().lower() != "false"

    ipv4 = option("protocol.ipv4", "true").lower() != "false"
    ipv6 = option("protocol.ipv6", "false").lower() == "true"
    host = "127.0.0.1" if ipv4 else "::1"
    scheme = "https" if enabled("ssl.enabled") else "http"
    browser = option("browserLaunch.hostname", "auto")
    local = "127.0.0.1" if ipv4 else "[::1]"
    if browser == "auto":
        browser = local
        if ipv4 and ipv6:
            browser = "[::1]" if enabled("browserLaunch.avoidLocalhost") else "localhost"
    return port, ServerAddress(
        host, scheme, _browser_host(browser, local), _port(option("browserLaunch.port", "-1"))
    )
