"""运行时绘制的界面图标，避免依赖字体符号。"""

from collections.abc import Callable
from functools import lru_cache
from typing import Literal

import customtkinter as ctk
from PIL import Image, ImageDraw

from luker_launcher.ui.tokens import ICON_MENU, ICON_RENDER, ICON_THEME, ICON_TOOLBAR

TransportIcon = Literal['play', 'stop']
MenuIcon = Literal['window', 'play', 'stop', 'refresh', 'globe', 'settings', 'power', 'folder']
ThemeIcon = Literal['sun', 'moon', 'cloud', 'wave']
ToolbarIcon = Literal['search', 'trash', 'scroll', 'pause', 'log']
WindowIcon = Literal['minimize', 'close']
SectionIcon = Literal['settings', 'theme', 'globe', 'close_behavior', 'folder']
THEME_ICON_KINDS: tuple[ThemeIcon, ...] = ('sun', 'moon', 'cloud', 'wave')

# 图标按 24x24 的 viewBox 设计，绘制时放大后缩放，保证小尺寸下边缘平滑
VIEWBOX = 24
SUPERSAMPLE = 4

IconPoint = Callable[[float, float], tuple[float, float]]


def _icon_context(
    size: int,
) -> tuple[Image.Image, ImageDraw.ImageDraw, IconPoint, int, float]:
    """创建超采样画布、坐标换算、描边宽度和缩放比例。"""
    scale = SUPERSAMPLE * size / VIEWBOX
    canvas = Image.new('RGBA', (size * SUPERSAMPLE, size * SUPERSAMPLE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    def point(x: float, y: float) -> tuple[float, float]:
        return x * scale, y * scale

    return canvas, draw, point, max(1, round(2.0 * scale)), scale


def _finish_icon(canvas: Image.Image, size: int) -> Image.Image:
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


@lru_cache(maxsize=16)
def render_transport_icon(kind: TransportIcon, color: str, size: int = ICON_RENDER) -> Image.Image:
    """绘制播放/停止图标，返回透明背景的 RGBA 图像。"""
    canvas, draw, point, _stroke, scale = _icon_context(size)

    if kind == 'play':
        draw.polygon([point(8.5, 5), point(20, 12), point(8.5, 19)], fill=color)
    else:
        draw.rounded_rectangle(
            [*point(7, 7), *point(17, 17)],
            radius=2.5 * scale,
            fill=color,
        )

    return _finish_icon(canvas, size)


def transport_icon(kind: TransportIcon, color: str, size: int = ICON_TOOLBAR) -> ctk.CTkImage:
    """返回可直接用于 CTkButton 的图标，size 为逻辑像素。"""
    image = render_transport_icon(kind, color)
    return ctk.CTkImage(light_image=image, size=(size, size))


@lru_cache(maxsize=64)
def _render_menu_icon_cached(kind: MenuIcon, color: str, size: int) -> Image.Image:
    canvas, draw, point, stroke, scale = _icon_context(size)

    if kind == 'play':
        draw.polygon([point(7.5, 4.5), point(20.5, 12), point(7.5, 19.5)], fill=color)
    elif kind == 'stop':
        draw.rounded_rectangle(
            [*point(6, 6), *point(18, 18)],
            radius=3 * scale,
            fill=color,
        )
    elif kind == 'window':
        draw.rounded_rectangle(
            [*point(3, 4), *point(21, 20)],
            radius=2.5 * scale,
            outline=color,
            width=stroke,
        )
        draw.line([*point(3, 9.5), *point(21, 9.5)], fill=color, width=stroke)
    elif kind == 'folder':
        draw.line(
            [point(3, 6), point(9, 6), point(11, 8.5), point(21, 8.5)],
            fill=color,
            width=stroke,
            joint='curve',
        )
        draw.rounded_rectangle(
            [*point(3, 6), *point(21, 20)],
            radius=2 * scale,
            outline=color,
            width=stroke,
        )
    elif kind == 'refresh':
        draw.arc(
            [*point(4.5, 4.5), *point(19.5, 19.5)],
            start=40,
            end=320,
            fill=color,
            width=stroke,
        )
        draw.polygon([point(17.5, 3.5), point(21.5, 7.5), point(16.5, 8.5)], fill=color)
    elif kind == 'globe':
        draw.ellipse(
            [*point(3.5, 3.5), *point(20.5, 20.5)],
            outline=color,
            width=stroke,
        )
        draw.line([*point(3.5, 12), *point(20.5, 12)], fill=color, width=stroke)
        draw.ellipse(
            [*point(8.5, 3.5), *point(15.5, 20.5)],
            outline=color,
            width=max(1, stroke - 1),
        )
    elif kind == 'settings':
        for y, knob in ((6.5, 8.5), (12, 16), (17.5, 10)):
            draw.line([*point(3.5, y), *point(20.5, y)], fill=color, width=stroke)
            radius = 2.1
            draw.ellipse(
                [*point(knob - radius, y - radius), *point(knob + radius, y + radius)],
                fill=color,
            )
    else:  # power
        draw.arc(
            [*point(4.5, 5.5), *point(19.5, 20.5)],
            start=300,
            end=240,
            fill=color,
            width=stroke,
        )
        draw.line([*point(12, 2.5), *point(12, 11)], fill=color, width=stroke)

    return _finish_icon(canvas, size)


def render_menu_icon(kind: MenuIcon, color: str, size: int = ICON_RENDER) -> Image.Image:
    """绘制托盘菜单使用的单色图标，返回透明背景的 RGBA 图像。"""
    return _render_menu_icon_cached(kind, color, size)


def menu_icon(kind: MenuIcon, color: str, size: int = ICON_MENU) -> ctk.CTkImage:
    """返回可直接用于 CTkButton 的单色图标，size 为逻辑像素。"""
    image = render_menu_icon(kind, color)
    return ctk.CTkImage(light_image=image, size=(size, size))


@lru_cache(maxsize=32)
def _render_theme_icon_cached(kind: str, color: str, size: int) -> Image.Image:
    canvas, draw, point, stroke, _scale = _icon_context(size)

    if kind == 'moon':
        mask = Image.new('L', canvas.size, 0)
        mask_draw = ImageDraw.Draw(mask)
        mask_draw.ellipse([*point(3.5, 2.5), *point(20.5, 19.5)], fill=255)
        mask_draw.ellipse([*point(9.5, 0), *point(25.5, 16)], fill=0)
        moon = Image.new('RGBA', canvas.size, color)
        moon.putalpha(mask)
        canvas.alpha_composite(moon)
        draw.ellipse([*point(16.5, 4), *point(18.5, 6)], fill=color)
    elif kind == 'cloud':
        draw.arc(
            [*point(2.5, 9.5), *point(11.5, 19.5)], start=180, end=360, fill=color, width=stroke
        )
        draw.arc(
            [*point(6.5, 4.5), *point(17.5, 16.5)], start=180, end=360, fill=color, width=stroke
        )
        draw.arc(
            [*point(12.5, 9.5), *point(21.5, 19.5)], start=180, end=360, fill=color, width=stroke
        )
        draw.line([point(4.5, 18.5), point(19.5, 18.5)], fill=color, width=stroke)
    elif kind == 'wave':
        for top in (9.5, 15):
            draw.line(
                [
                    point(2.5, top),
                    point(6, top - 3),
                    point(9.5, top),
                    point(13, top - 3),
                    point(16.5, top),
                    point(21.5, top - 3),
                ],
                fill=color,
                width=stroke,
                joint='curve',
            )
    else:  # sun
        draw.ellipse([*point(7.5, 7.5), *point(16.5, 16.5)], outline=color, width=stroke)
        for dx, dy in (
            (0, -1),
            (0, 1),
            (-1, 0),
            (1, 0),
            (-0.7, -0.7),
            (0.7, -0.7),
            (-0.7, 0.7),
            (0.7, 0.7),
        ):
            draw.line(
                [point(12 + dx * 6.5, 12 + dy * 6.5), point(12 + dx * 9, 12 + dy * 9)],
                fill=color,
                width=stroke,
            )

    return _finish_icon(canvas, size)


def render_theme_icon(kind: str, color: str, size: int = ICON_RENDER) -> Image.Image:
    """绘制主题卡片使用的单色图标，返回透明背景的 RGBA 图像。"""
    return _render_theme_icon_cached(kind, color, size)


def theme_icon(kind: str, color: str, size: int = ICON_THEME) -> ctk.CTkImage:
    """返回可直接用于 CTkLabel 的主题图标，size 为逻辑像素。"""
    image = render_theme_icon(kind, color)
    return ctk.CTkImage(light_image=image, size=(size, size))


@lru_cache(maxsize=32)
def _render_toolbar_icon_cached(kind: str, color: str, size: int) -> Image.Image:
    canvas, draw, point, stroke, scale = _icon_context(size)

    if kind == 'trash':
        draw.line([point(4, 6.5), point(20, 6.5)], fill=color, width=stroke)
        draw.line([point(9, 3.5), point(9, 6.5)], fill=color, width=stroke)
        draw.line([point(15, 3.5), point(15, 6.5)], fill=color, width=stroke)
        draw.line([point(9, 3.5), point(15, 3.5)], fill=color, width=stroke)
        draw.rounded_rectangle(
            [*point(6, 6.5), *point(18, 21)],
            radius=2 * scale,
            outline=color,
            width=stroke,
        )
        draw.line([point(10, 10), point(10, 17.5)], fill=color, width=stroke)
        draw.line([point(14, 10), point(14, 17.5)], fill=color, width=stroke)
    elif kind == 'scroll':
        draw.line([point(12, 3.5), point(12, 15.5)], fill=color, width=stroke)
        draw.line([point(7, 10.5), point(12, 15.5), point(17, 10.5)], fill=color, width=stroke)
        draw.line([point(6, 19), point(18, 19)], fill=color, width=stroke)
        draw.line([point(8.5, 22), point(15.5, 22)], fill=color, width=stroke)
    elif kind == 'log':
        draw.rounded_rectangle(
            [*point(4, 3), *point(20, 21)],
            radius=2 * scale,
            outline=color,
            width=stroke,
        )
        for y in (8, 12, 16):
            draw.line([point(8, y), point(16, y)], fill=color, width=stroke)
    elif kind == 'pause':
        draw.rounded_rectangle(
            [*point(7, 4), *point(10.5, 20)],
            radius=1.5 * scale,
            fill=color,
        )
        draw.rounded_rectangle(
            [*point(13.5, 4), *point(17, 20)],
            radius=1.5 * scale,
            fill=color,
        )
    else:  # search
        draw.ellipse([*point(3.5, 3.5), *point(15.5, 15.5)], outline=color, width=stroke)
        draw.line([point(14, 14), point(21, 21)], fill=color, width=stroke)

    return _finish_icon(canvas, size)


def render_toolbar_icon(kind: str, color: str, size: int = ICON_RENDER) -> Image.Image:
    """绘制日志工具栏使用的单色图标，返回透明背景的 RGBA 图像。"""
    return _render_toolbar_icon_cached(kind, color, size)


def toolbar_icon(kind: str, color: str, size: int = ICON_TOOLBAR) -> ctk.CTkImage:
    """返回可直接用于 CTkButton/CTkLabel 的工具栏图标。"""
    image = render_toolbar_icon(kind, color)
    return ctk.CTkImage(light_image=image, size=(size, size))


@lru_cache(maxsize=32)
def _render_section_icon_cached(kind: SectionIcon, color: str, size: int) -> Image.Image:
    canvas, draw, point, stroke, scale = _icon_context(size)
    if kind == 'settings':
        image = render_menu_icon('settings', color)
    elif kind == 'globe':
        image = render_menu_icon('globe', color)
    elif kind == 'folder':
        image = render_menu_icon('folder', color)
    elif kind == 'theme':
        for y, width in ((6, 10), (12, 16), (18, 10)):
            draw.line(
                [point(12 - width / 2, y), point(12 + width / 2, y)],
                fill=color,
                width=stroke,
            )
        draw.rounded_rectangle(
            [*point(4, 3), *point(20, 21)], radius=3 * scale, outline=color, width=stroke
        )
        return _finish_icon(canvas, size)
    else:
        draw.rounded_rectangle(
            [*point(7, 3), *point(20, 21)], radius=2 * scale, outline=color, width=stroke
        )
        draw.line([point(3, 12), point(11, 12)], fill=color, width=stroke)
        draw.line([point(8, 9), point(11, 12), point(8, 15)], fill=color, width=stroke)
        return _finish_icon(canvas, size)
    canvas = Image.new('RGBA', image.size, (0, 0, 0, 0))
    canvas.alpha_composite(image)
    return canvas


def render_section_icon(kind: SectionIcon, color: str, size: int = ICON_RENDER) -> Image.Image:
    """绘制设置分区图标，返回透明背景的 RGBA 图像。"""
    return _render_section_icon_cached(kind, color, size)


def section_icon(kind: SectionIcon, color: str, size: int = ICON_THEME) -> ctk.CTkImage:
    """返回可直接用于 CTkLabel 的设置分区图标。"""
    image = render_section_icon(kind, color)
    return ctk.CTkImage(light_image=image, size=(size, size))


@lru_cache(maxsize=16)
def _render_window_icon_cached(kind: WindowIcon, color: str, size: int) -> Image.Image:
    canvas, draw, point, stroke, _scale = _icon_context(size)
    if kind == 'minimize':
        draw.line([point(6, 12), point(18, 12)], fill=color, width=stroke)
    else:
        draw.line([point(7, 7), point(17, 17)], fill=color, width=stroke)
        draw.line([point(17, 7), point(7, 17)], fill=color, width=stroke)
    return _finish_icon(canvas, size)


def render_window_icon(kind: WindowIcon, color: str, size: int = ICON_RENDER) -> Image.Image:
    """绘制窗口控制图标，返回透明背景的 RGBA 图像。"""
    return _render_window_icon_cached(kind, color, size)


def window_icon(kind: WindowIcon, color: str, size: int = ICON_TOOLBAR) -> ctk.CTkImage:
    """返回可直接用于 CTkButton 的窗口控制图标。"""
    image = render_window_icon(kind, color)
    return ctk.CTkImage(light_image=image, size=(size, size))
