"""沉浸应用和普通浏览器启动。仅 Luker 使用已注册的 APPX 和 Edge 应用。"""

import json
import logging
import os
import re
import subprocess
import time
from pathlib import Path
from threading import Lock

from luker_launcher.config import config
from luker_launcher.infrastructure import win32 as win32_api
from luker_launcher.project import ProjectProfile

logger = logging.getLogger(__name__)

# AppxManifest.xml 未声明 Application Id 时的默认值
DEFAULT_APPX_APP_ID = "App"

# PackageFamilyName 形如 Name_PublisherId，PublisherId 为 13 位字母数字。
# 白名单同时保证值可以安全嵌入 PowerShell 单引号字符串。
APPX_FAMILY_NAME_PATTERN = re.compile(r"^[A-Za-z0-9.-]+_[A-Za-z0-9]{13}$")

# 自动发现失败后的重试间隔；成功结果永久缓存，失败按此间隔退避
DISCOVERY_RETRY_SECONDS = 60
# PowerShell 查询超时，避免异常环境下无限挂起
POWERSHELL_TIMEOUT_SECONDS = 10

_discovered_appx: tuple[str, str] | None = None
# None 表示本次进程还没尝试过发现；不能用 0.0，否则开机不足 60 秒时
# time.monotonic() 会落在退避窗口内，首次发现会被跳过。
_discovery_checked_at: float | None = None
_discovery_lock = Lock()


def find_edge_path() -> str | None:
    """查找 Edge 浏览器可执行文件路径"""
    possible_paths = [
        # Edge 的系统级和用户级安装位置
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
    ]

    for path in possible_paths:
        if os.path.exists(path):
            return path

    return None


def is_pwa_installed(app_id: str) -> bool:
    """通过 Edge 的 PWA 数据目录判断指定 App ID 是否已安装。"""
    edge_user_data = Path(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\User Data"))

    try:
        # 检查 Default 配置文件中的 Web Applications
        web_app_dir = edge_user_data / "Default" / "Web Applications"

        if web_app_dir.exists():
            for item in web_app_dir.iterdir():
                if item.is_dir() and app_id in item.name:
                    return True

        # 也检查其他可能的配置文件
        if edge_user_data.exists():
            for profile_dir in edge_user_data.iterdir():
                if profile_dir.is_dir() and profile_dir.name.startswith("Profile"):
                    web_app_dir = profile_dir / "Web Applications"
                    if web_app_dir.exists():
                        for item in web_app_dir.iterdir():
                            if item.is_dir() and app_id in item.name:
                                return True
    except OSError as e:
        # Edge 正在运行或配置目录受 ACL 限制时，直接回退到 --app 模式
        logger.warning("读取 Edge PWA 目录失败: %s", e)

    return False


def is_valid_appx_family_name(family_name: str) -> bool:
    """校验 APPX PackageFamilyName 的格式，避免拼接进 PowerShell 命令。"""
    return bool(APPX_FAMILY_NAME_PATTERN.fullmatch(family_name.strip()))


def is_appx_installed(family_name: str) -> bool:
    """通过 PowerShell 查询指定 APPX 包是否已安装。"""
    if not is_valid_appx_family_name(family_name):
        logger.warning("APPX 包族名格式无效: %r", family_name)
        return False

    package_name = family_name.strip().split('_', 1)[0]
    try:
        command = (
            f"Get-AppxPackage -Name '{package_name}' | "
            "Select-Object -ExpandProperty PackageFullName"
        )
        result = subprocess.run(
            ["powershell", "-Command", command],
            capture_output=True,
            text=True,
            timeout=POWERSHELL_TIMEOUT_SECONDS,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return bool(result.stdout.strip())
    except subprocess.TimeoutExpired:
        logger.warning("查询 APPX 包超时")
        return False
    except Exception:
        return False


def discover_luker_appx() -> tuple[str, str] | None:
    """扫描 127.0.0.1-* APPX 包，按 DisplayName 找到 Luker PWA。

    包名的哈希后缀由安装地址决定，无法直接拼出，所以枚举后读取 manifest。
    返回 (PackageFamilyName, ApplicationId)，未发现时返回 None。
    """
    global _discovered_appx, _discovery_checked_at
    if _discovered_appx:
        return _discovered_appx

    # 自动打开和手动打开可能同时触发，锁避免重复启动 PowerShell
    with _discovery_lock:
        if _discovered_appx:
            return _discovered_appx

        now = time.monotonic()
        if (
            _discovery_checked_at is not None
            and now - _discovery_checked_at < DISCOVERY_RETRY_SECONDS
        ):
            return None
        # 失败也从本次尝试开始退避，避免异常环境下反复查询
        _discovery_checked_at = now

        try:
            result = subprocess.run(
                [
                    "powershell",
                    "-Command",
                    "Get-AppxPackage -Name '127.0.0.1-*' | "
                    "Select-Object Name, PackageFamilyName, InstallLocation | "
                    "ConvertTo-Json -Compress",
                ],
                capture_output=True,
                text=True,
                timeout=POWERSHELL_TIMEOUT_SECONDS,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            output = result.stdout.strip()
            if not output:
                return None

            packages = json.loads(output)
            # 只有一个结果时 ConvertTo-Json 返回对象而非数组
            if isinstance(packages, dict):
                packages = [packages]

            for pkg in packages:
                install_location = pkg.get('InstallLocation')
                family_name = pkg.get('PackageFamilyName')
                if not install_location or not family_name:
                    continue

                manifest_path = Path(install_location) / "AppxManifest.xml"
                try:
                    manifest = manifest_path.read_text(encoding='utf-8')
                except Exception:
                    continue

                # 匹配 <DisplayName>Luker</DisplayName> 或 DisplayName="Luker"
                if not re.search(r'DisplayName[">]\s*Luker\s*[<"]', manifest, re.IGNORECASE):
                    continue

                app_id_match = re.search(r'<Application[^>]*\sId="([^"]+)"', manifest)
                app_id = app_id_match.group(1) if app_id_match else DEFAULT_APPX_APP_ID

                _discovered_appx = (family_name, app_id)
                logger.info("自动发现 Luker APPX 包: %s", family_name)
                return _discovered_appx

        except Exception as e:
            logger.warning("自动发现 APPX 包失败: %s", e)

        return None


def open_as_appx(family_name: str, app_id: str = DEFAULT_APPX_APP_ID) -> bool:
    """通过 shell:AppsFolder 启动已安装的 APPX PWA。"""
    # 格式: shell:AppsFolder\{PackageFamilyName}!{AppId}
    app_uri = f"shell:AppsFolder\\{family_name}!{app_id}"

    try:
        # ShellExecuteW 返回 > 32 表示启动成功；失败时交给调用方回退到其他方式
        result = win32_api.shell32.ShellExecuteW(None, "open", app_uri, None, None, 1)
        if result > 32:
            logger.info("通过 APPX 启动成功")
            return True
        logger.warning("APPX 启动失败，ShellExecute 返回 %s", result)
    except Exception as e:
        logger.warning("APPX 启动失败: %s", e)
    return False


def open_as_pwa(url: str | None = None) -> bool:
    """按 APPX → Edge --app-id → Edge --app 的顺序打开 Luker。"""
    if url is None:
        project, url = config.get_browser_target()
        if url is None:
            return False
        if project is not ProjectProfile.LUKER:
            return _open_edge_app(url)

    # 优先使用配置文件中手动指定的 APPX 包
    configured_family = config.pwa_appx_family_name
    if configured_family:
        family_name = configured_family.strip()
        if not is_valid_appx_family_name(family_name):
            logger.warning("配置的 APPX 包族名格式无效，已跳过: %s", configured_family)
        elif is_appx_installed(family_name):
            logger.info("使用配置文件中指定的 APPX 包")
            if open_as_appx(family_name):
                return True
            logger.warning("配置的 APPX 启动失败，尝试其他方式")
        else:
            logger.warning("配置的 APPX 包未安装: %s", configured_family)

    # 其次自动发现已安装的 Luker APPX 包
    discovered = discover_luker_appx()
    if discovered:
        family_name, app_id = discovered
        if open_as_appx(family_name, app_id):
            return True
        logger.warning("自动发现的 APPX 启动失败，尝试其他方式")

    return _open_edge_app(url, config.pwa_app_id)


def _open_edge_app(url: str, app_id: str | None = None) -> bool:
    edge_path = find_edge_path()
    if not edge_path:
        logger.warning("未找到 Edge 浏览器")
        return False

    if app_id and is_pwa_installed(app_id):
        target = f"--app-id={app_id}"
        logger.info("使用 --app-id 模式启动")
    else:
        target = f"--app={url}"
        logger.info("使用 --app 模式启动")

    try:
        subprocess.Popen(
            [edge_path, target, "--profile-directory=Default"],
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception as e:
        logger.warning("启动失败: %s", e)
        return False


def open_in_browser(
    url: str | None = None,
    prefer_pwa: bool = True,
    *,
    project: ProjectProfile = ProjectProfile.LUKER,
) -> bool:
    """按项目打开页面，沉浸窗口启动失败时回退默认浏览器。"""
    if url is None:
        project, url = config.get_browser_target()
        if url is None:
            return False

    if prefer_pwa:
        # 已注册的应用会使用自己的启动页，无法保证打开当前项目的 URL。
        launch = open_as_pwa if project is ProjectProfile.LUKER else _open_edge_app
        if launch(url):
            return True
        logger.info("回退到默认浏览器")

    import webbrowser

    try:
        opened = webbrowser.open(url)
    except Exception as e:
        logger.warning("浏览器启动失败: %s", e)
        return False
    if not opened:
        logger.warning("默认浏览器未能打开 %s 页面", project.display_name)
        return False
    return True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Edge 路径: %s", find_edge_path())
    logger.info("服务地址: %s", config.get_server_url())
    logger.info("正在启动...")
    open_in_browser()
