"""日志窗口的文案与颜色格式化函数。"""

from __future__ import annotations

from luker_launcher.services.readiness import LukerState
from luker_launcher.theme import mix_color
from luker_launcher.ui.buttons import button_colors


def auto_scroll_button_colors(colors: dict[str, str], enabled: bool) -> dict[str, object]:
    """返回自动滚动按钮在启用/暂停时的描边、文字和悬停颜色。"""
    key = 'accent' if enabled else 'warning'
    options = button_colors('outline', colors)
    options.update(
        hover_color=mix_color(colors['card'], colors[key], 0.12),
        text_color=colors[key],
        border_color=mix_color(colors['border'], colors[key], 0.55),
    )
    return options


def empty_log_text(state: LukerState) -> tuple[str, str]:
    """返回日志区空状态的主标题和说明。"""
    if state is LukerState.STARTING:
        return "正在启动 Luker…", "等待服务就绪，日志马上出现。"
    if state is LukerState.READY:
        return "暂无日志输出", "Luker 正在运行，新日志会显示在这里。"
    return "还没有日志", "点击「开始」运行 Luker，日志会显示在这里。"


def truncate_log_text(text: str, limit: int = 56) -> str:
    """把错误行压成单行并截断，避免横幅把窗口撑宽。"""
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: max(1, limit - 1)].rstrip() + "…"


def fold_long_log_text(text: str, limit: int = 512) -> tuple[str, int, bool]:
    """限制单条日志的 Text 渲染长度，原文由存储层保留。"""
    if len(text) <= limit:
        return text, len(text), False
    omitted = len(text) - limit
    preview = f'{text[:limit]} … [此条日志过长，已折叠 {omitted:,} 字符；请查看原文]'
    return preview, len(text), True


def error_banner_colors(colors: dict[str, str]) -> dict[str, str]:
    """错误横幅的混合底色和描边；文字色由绑定单独处理。"""
    return {
        'fg_color': mix_color(colors['card'], colors['error'], 0.10),
        'border_color': mix_color(colors['border'], colors['error'], 0.45),
    }
