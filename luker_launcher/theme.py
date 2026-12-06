"""主题预设：颜色、显示名称与设置窗口使用的元数据。"""

import math
from typing import Literal

ThemeColorKey = Literal[
    'bg',
    'card',
    'card_hover',
    'border',
    'text',
    'text_dim',
    'text_muted',
    'accent',
    'on_accent',
    'success',
    'error',
    'warning',
    'info',
]
ElevationMode = Literal['shadow', 'tonal']

# COLORS 只承载颜色；name/short_name/icon 属于主题元数据，继续从 PRESET_THEMES 读取
THEME_COLOR_KEYS: tuple[ThemeColorKey, ...] = (
    'bg',
    'card',
    'card_hover',
    'border',
    'text',
    'text_dim',
    'text_muted',
    'accent',
    'on_accent',
    'success',
    'error',
    'warning',
    'info',
)

# icon 是 ui.icons 的单色回退图标（sun/moon/cloud/wave）；brand_icon 是设置页主题卡品牌图。
# log_image 仍受支持，但当前四套主题都不声明；立绘资产与渲染代码保留，待后续重新接入。
PRESET_THEMES: dict[str, dict[str, str]] = {
    'keji_orange': {
        'name': '克己橙',
        'short_name': '克己橙',
        'icon': 'sun',
        'brand_icon': 'luker_launcher/assets/claude/icon.png',
        'card_image': 'luker_launcher/assets/claude/card.png',
        'bg': '#12100e',
        'card': '#1b1714',
        'card_hover': '#261f1b',
        'border': '#4a2b21',
        'text': '#fff4ea',
        'text_dim': '#e2c6b4',
        'text_muted': '#a88876',
        'accent': '#f05020',
        'on_accent': '#1a0a05',
        'success': '#22c55e',
        'error': '#ef4444',
        'warning': '#fbbf24',
        'info': '#38bdf8',
    },
    'jingfen_purple': {
        'name': '哈基紫',
        'short_name': '哈基紫',
        'icon': 'moon',
        'brand_icon': 'luker_launcher/assets/gemini/icon.png',
        'card_image': 'luker_launcher/assets/gemini/card.png',
        'bg': '#13111c',
        'card': '#1a1625',
        'card_hover': '#252131',
        'border': '#3d3654',
        'text': '#f4f0ff',
        'text_dim': '#a599c9',
        'text_muted': '#7a6c9a',
        'accent': '#c084fc',
        'on_accent': '#ffffff',
        'success': '#4ade80',
        'error': '#f87171',
        'warning': '#fbbf24',
        'info': '#a78bfa',
    },
    'dagong_white': {
        'name': '万象白',
        'short_name': '万象白',
        'icon': 'cloud',
        'brand_icon': 'luker_launcher/assets/gpt/icon.png',
        'card_image': 'luker_launcher/assets/gpt/card.png',
        'bg': '#aeb3b9',
        'card': '#c9ced3',
        'card_hover': '#bcc2c8',
        'border': '#878e96',
        'text': '#171b1f',
        'text_dim': '#343b42',
        'text_muted': '#4f575f',
        'accent': '#475569',
        'on_accent': '#ffffff',
        'success': '#14532d',
        'error': '#991b1b',
        'warning': '#7c2d12',
        'info': '#1e40af',
    },
    'deepseek': {
        'name': 'DeepSeek 无忧蓝',
        'short_name': '无忧蓝',
        'icon': 'wave',
        'brand_icon': 'luker_launcher/assets/deepseek/icon.png',
        'card_image': 'luker_launcher/assets/deepseek/card.png',
        'bg': '#080f1d',
        'card': '#101c30',
        'card_hover': '#182845',
        'border': '#28446f',
        'text': '#eaf4ff',
        'text_dim': '#a9c7ee',
        'text_muted': '#6f92c4',
        'accent': '#2f63e6',
        'on_accent': '#ffffff',
        'success': '#2dd4bf',
        'error': '#fb7185',
        'warning': '#fbbf24',
        'info': '#60a5fa',
    },
}

DEFAULT_THEME = 'keji_orange'

# 万象白是唯一的浅色主题，毛玻璃会让文字发灰，不提供该效果
BLUR_DISABLED_THEMES = frozenset({'dagong_white'})


def theme_supports_blur(name: str) -> bool:
    """判断主题是否提供毛玻璃；未知主题按默认主题处理。"""
    effective = name if name in PRESET_THEMES else DEFAULT_THEME
    return effective not in BLUR_DISABLED_THEMES


# 旧版本保存的主题 ID -> 当前 ID；读取配置时迁移。
# 已删除的森林/玫瑰统一回落到哈基紫。
LEGACY_THEME_ALIASES: dict[str, str] = {
    'ocean_cyan': 'deepseek',
    'deep_blue': 'keji_orange',
    'summer': 'keji_orange',
    'rose_pink': 'jingfen_purple',
    'crimson': 'jingfen_purple',
    'purple_night': 'jingfen_purple',
    'forest_green': 'jingfen_purple',
    'cloud_gray': 'dagong_white',
    'warm_orange': 'dagong_white',
    'bright_white': 'dagong_white',
    'mist_gray': 'dagong_white',
}

# 启动器 logo 的四条竖条基础颜色；动画按亮度在基色与暗色之间摆动
LOGO_BAR_RGB = (
    (0xFF, 0x6B, 0x6B),
    (0xFE, 0xCA, 0x57),
    (0x48, 0xDB, 0xFB),
    (0x2E, 0xCC, 0x71),
)
LOGO_BAR_COLORS = tuple(f'#{r:02x}{g:02x}{b:02x}' for r, g, b in LOGO_BAR_RGB)
# Luker 未就绪/停止时 logo 的统一灰色，与系统托盘图标一致
LOGO_STOPPED_COLOR = '#6e7681'
# 系统托盘图标专用：运行中的外圈绿色和内层深色底
TRAY_ACTIVE_COLOR = '#3fb950'
TRAY_ICON_BG = '#161b22'
# 日志窗口与托盘菜单共用同一套呼吸节奏：约 1.67 秒一个完整周期
LOGO_GLOW_STEP = 0.03
LOGO_GLOW_INTERVAL_MS = 50


def logo_bar_brightness(
    index: int,
    phase: float,
    *,
    center: float = 0.7,
    amplitude: float = 0.3,
) -> float:
    """返回第 index 根 logo 竖条在给定相位下的亮度系数。"""
    bar_phase = (phase + index * 0.25) % 1.0
    return center + amplitude * math.sin(bar_phase * 2 * math.pi)


def logo_bar_glow_color(index: int, phase: float) -> str:
    """返回 Luker logo 第 index 根柱在给定相位下的呼吸颜色。

    亮度在 0.4 到 1.0 之间摆动：暗部与亮部差距足够大，
    4px 宽的竖条也能看出呼吸，而不是在两组非常接近的颜色间微调。
    """
    brightness = logo_bar_brightness(index, phase)
    return shade_color(LOGO_BAR_COLORS[index], brightness)


def _parse_hex_color(color: str) -> tuple[int, int, int] | None:
    """解析 #RRGGBB；格式或取值非法时返回 None。"""
    if len(color) != 7 or not color.startswith('#'):
        return None
    try:
        red, green, blue = (int(color[index : index + 2], 16) for index in (1, 3, 5))
    except ValueError:
        return None
    return red, green, blue


def relative_luminance(color: str) -> float | None:
    """返回 #RRGGBB 的相对亮度；非法颜色返回 None。"""
    rgb = _parse_hex_color(color)
    if rgb is None:
        return None
    channels = (channel / 255 for channel in rgb)
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def is_light_color(color: str) -> bool:
    """判断 #RRGGBB 是否应按浅色窗口处理；用于选择模糊方式。

    阈值取 0.4 而不是 0.5：中灰背景配深色文字仍属于浅色界面，使用
    blur-behind 可避免 acrylic 的亮色 tint 把文字和卡片整体冲淡。
    """
    luminance = relative_luminance(color)
    return luminance is not None and luminance > 0.4


def contrast_ratio(foreground: str, background: str) -> float:
    """按 WCAG 2.x 计算对比度；非法颜色返回 0。"""
    foreground_luminance = relative_luminance(foreground)
    background_luminance = relative_luminance(background)
    if foreground_luminance is None or background_luminance is None:
        return 0.0
    lighter = max(foreground_luminance, background_luminance)
    darker = min(foreground_luminance, background_luminance)
    return (lighter + 0.05) / (darker + 0.05)


def theme_elevation_mode(name: str) -> ElevationMode:
    """返回主题的海拔表达方式。

    浅色且关闭毛玻璃的主题用 Pillow 阴影；其余主题用表面色阶，
    避免阴影层与半透明窗口背景互相污染。
    """
    effective = name if name in PRESET_THEMES else DEFAULT_THEME
    theme = PRESET_THEMES[effective]
    if is_light_color(theme['bg']) and not theme_supports_blur(effective):
        return 'shadow'
    return 'tonal'


def get_theme_colors(name: str) -> dict[str, str]:
    """返回主题颜色副本；主题名无效时使用默认主题。

    只返回颜色键，避免动画渐变期间把 name/short_name/icon 当作颜色处理。
    """
    theme = PRESET_THEMES.get(name, PRESET_THEMES[DEFAULT_THEME])
    return {key: theme[key] for key in THEME_COLOR_KEYS}


def shade_color(color: str, factor: float) -> str:
    """按比例调暗或调亮 #RRGGBB；factor 小于 1 调暗，大于 1 调亮。"""
    rgb = _parse_hex_color(color)
    if rgb is None:
        return color
    channels = (max(0, min(255, round(channel * factor))) for channel in rgb)
    return '#{:02x}{:02x}{:02x}'.format(*channels)


def mix_color(base: str, overlay: str, ratio: float) -> str:
    """按 ratio 把 overlay 混入 base，返回 #rrggbb；用于柔和的悬停底色。"""
    base_rgb = _parse_hex_color(base)
    overlay_rgb = _parse_hex_color(overlay)
    if base_rgb is None or overlay_rgb is None:
        return base

    factor = max(0.0, min(1.0, ratio))
    channels = (
        round(start + (end - start) * factor)
        for start, end in zip(base_rgb, overlay_rgb, strict=True)
    )
    return '#{:02x}{:02x}{:02x}'.format(*channels)


def readable_text_color(color: str, background: str, minimum: float = 4.5) -> str:
    """把语义色调整到可读对比度；已达标时原样返回。

    浅色背景向黑色压暗，深色背景向白色提亮；最多混合 20 档。
    """
    if contrast_ratio(color, background) >= minimum:
        return color
    target = '#000000' if is_light_color(background) else '#ffffff'
    for step in range(1, 21):
        candidate = mix_color(color, target, step / 20)
        if contrast_ratio(candidate, background) >= minimum:
            return candidate
    return target
